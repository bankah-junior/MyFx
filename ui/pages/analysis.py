"""
Analysis page - live multi-panel chart with selectable indicators and a
per-indicator readout.
"""
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from core.account import AccountRepository
from services.indicator_service import INDICATORS, OVERLAYS, PANELS, IndicatorService, TIMEFRAMES
from services.signal_service import SignalService
from services.trade_service import TradeService
from ui.components import market, viz
from ui.components.charts import build_analysis_chart
from ui.components.market import send_to_execution

BAR_CHOICES = [100, 200, 300, 500, 1000, 2000]
LIVE_SECONDS = {"M1": 5, "M5": 10, "M15": 15, "M30": 30, "H1": 30, "H4": 60, "D1": 60, "W1": 120, "MN": 300}
DEFAULT_OVERLAYS = ["bb"]
DEFAULT_PANELS = ["rsi", "macd", "stoch"]
VERDICT = {1: "🟢 Bullish", 0: "⚪ Neutral", -1: "🔴 Bearish"}


@st.cache_data(ttl=4, show_spinner=False)
def fetch_bars(account_id: int, symbol: str, timeframe: str, bars: int) -> pd.DataFrame:
    """Short-lived cache: repeated reruns within a few seconds reuse the data"""
    from services.account_service import AccountService
    creds = AccountService.get_credentials(account_id)
    if not creds:
        return pd.DataFrame()
    df = IndicatorService.get_ohlc_data(symbol, timeframe, bars, creds["login"], creds["password"], creds["server"])
    return df if df is not None else pd.DataFrame()


def _parse_periods(text: str) -> List[int]:
    periods = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit() and 1 < int(part) <= 500:
            periods.append(int(part))
    return periods[:4]


def render_controls(account) -> Dict[str, Any]:
    c1, c2, c3 = st.columns([3, 4, 1.4], vertical_alignment="bottom")
    with c1:
        symbol = market.symbol_picker(account, key="analysis_symbol")
    with c2:
        timeframe = st.segmented_control("Timeframe", list(TIMEFRAMES), default="H1", key="analysis_tf") or "H1"
    with c3:
        bars = st.selectbox("Bars", BAR_CHOICES, index=2, key="analysis_bars")

    c1, c2, c3 = st.columns([3, 3, 2], vertical_alignment="bottom")
    with c1:
        overlays = st.multiselect(
            "On price", [k for k in OVERLAYS if k not in ("sma", "ema")], default=DEFAULT_OVERLAYS,
            format_func=lambda k: INDICATORS[k].name, key="analysis_overlays",
        )
    with c2:
        panels = st.multiselect(
            "Panels", PANELS, default=DEFAULT_PANELS, format_func=lambda k: INDICATORS[k].name,
            key="analysis_panels", max_selections=5,
        )
    with c3:
        t1, t2 = st.columns(2)
        live = t1.toggle("Live", key="analysis_live",
                         help=f"Refresh automatically (every {LIVE_SECONDS[timeframe]}s on {timeframe})")
        show_trades = t2.toggle("My trades", value=True, key="analysis_trades",
                                help="Mark your journal entries and exits on the chart")

    trade_accounts = [account.id]
    others = AccountRepository.get_all()
    p1, p2 = st.columns([1, 3], vertical_alignment="center")
    if show_trades and len(others) > 1:
        by_id = {a.id: a for a in others}
        trade_accounts = p2.multiselect(
            "Mark trades from", list(by_id), default=list(by_id), key="analysis_trade_accounts",
            format_func=lambda i: market.short_label(by_id[i]), label_visibility="collapsed",
            placeholder="Mark trades from…",
            help="Show entries and exits from one or several accounts (matched across broker symbol names)")

    params: Dict[str, Dict[str, Any]] = {}
    with p1.popover("⚙️ Indicator settings", width="content"):
        m1, m2 = st.columns(2)
        ema_text = m1.text_input("EMA periods", "20, 50", key="analysis_ema")
        sma_text = m2.text_input("SMA periods", "200", key="analysis_sma")
        for key in overlays + panels:
            ind = INDICATORS[key]
            if not ind.params:
                continue
            st.caption(f"**{ind.name}**: {ind.description}")
            cols = st.columns(len(ind.params))
            params[key] = {}
            for col, (name, default) in zip(cols, ind.params.items()):
                step = 0.01 if isinstance(default, float) and default < 1 else 0.5 if isinstance(default, float) else 1
                params[key][name] = col.number_input(name, value=default, step=step, key=f"analysis_p_{key}_{name}")

    specs_overlay: List[Tuple[str, Dict[str, Any]]] = (
        [("ema", {"period": p}) for p in _parse_periods(ema_text)]
        + [("sma", {"period": p}) for p in _parse_periods(sma_text)]
        + [(k, params.get(k, {})) for k in overlays]
    )
    return {
        "symbol": symbol, "timeframe": timeframe, "bars": bars, "live": live, "show_trades": show_trades,
        "trade_accounts": trade_accounts,
        "overlays": specs_overlay, "panels": [(k, params.get(k, {})) for k in panels], "params": params,
    }


def render_snapshot(df: pd.DataFrame, fmt: str) -> None:
    last, prev = df.iloc[-1], df.iloc[-2]
    change = last["close"] - prev["close"]
    atr = IndicatorService.compute(df, "atr")["ATR"].iloc[-1]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Last close", fmt % last["close"], f"{change:+.{fmt[2:-1]}f} ({change / prev['close']:+.2%})")
    c2.metric("Bar high / low", f"{fmt % last['high']} / {fmt % last['low']}")
    c3.metric("ATR (14)", fmt % atr, help="Average true range: typical bar size")
    c4.metric("Spread", f"{int(last['spread'])} pts")
    c5.metric("Bar time", last["time"].strftime("%m-%d %H:%M"), help="MT5 server time")


def render_readout(df: pd.DataFrame, cfg: Dict[str, Any], fmt: str) -> None:
    # Every voting indicator weighs in, whether or not it is drawn
    result = SignalService.analyze_frame(df)
    signal = result["signal"]
    icon = {"BUY": "🟢", "SELL": "🔴", "HOLD": "⚪"}[signal]

    st.subheader("Indicator readout")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Combined signal", f"{icon} {signal}", help="Weighted vote of every indicator below")
    c2.metric("Score", f"{result['score']:+.2f}", help="-1 (all bearish) to +1 (all bullish)")
    c3.metric("Votes", f"{result['bulls']}▲ {result['bears']}▼ {result['neutral']}–")
    adx = f"ADX {result['adx']:.0f}" if result["adx"] else ""
    c4.metric("Market regime", result["regime"].capitalize(), help=f"{adx}: trend weights adapt to the regime")

    votes = pd.DataFrame([
        {"Indicator": v["name"], "Group": v["group"], "Reading": VERDICT[v["vote"]], "Why": v["reason"]}
        for v in result["votes"]
    ])
    st.dataframe(votes, hide_index=True, width="stretch")

    plan = result["plan"]
    if plan:
        st.caption(
            f"ATR plan for a {signal}: entry ≈ {fmt % plan['entry']}, stop {fmt % plan['stop_loss']}, "
            f"target {fmt % plan['take_profit']} (1.5 × ATR risk, 2:1 reward)"
        )
        if st.button(
            f"⚡ Send {signal} {cfg['symbol']} to Execution", type="primary",
            on_click=send_to_execution, args=(cfg["symbol"], signal, plan),
        ):
            st.rerun(scope="app")  # a click inside the live fragment only reruns the fragment


def render_chart(account, cfg: Dict[str, Any]) -> None:
    df = fetch_bars(account.id, cfg["symbol"], cfg["timeframe"], cfg["bars"])
    if df.empty or len(df) < 30:
        st.error(f"No data for {cfg['symbol']} on {cfg['timeframe']}. Make sure MT5 is open and logged in, "
                 "and that the symbol is tradable on this account.")
        return

    fmt = market.price_format(account, cfg["symbol"])
    digits = int(fmt[2:-1])
    render_snapshot(df, fmt)

    trades, names = None, None
    if cfg["show_trades"]:
        trades = []
        for account_id in cfg["trade_accounts"]:
            other = AccountRepository.get_by_id(account_id)
            symbol = cfg["symbol"] if account_id == account.id else market.resolve_symbol(other, cfg["symbol"])
            if other and symbol:
                trades += TradeService.get_trades_by_symbol(account_id, symbol)
        names = {i: market.short_label(AccountRepository.get_by_id(i)) for i in cfg["trade_accounts"]} \
            if len(cfg["trade_accounts"]) > 1 else None
    fig = build_analysis_chart(df, cfg["symbol"], cfg["overlays"], cfg["panels"], digits, trades, names=names)
    st.plotly_chart(fig, theme=None, width="stretch", key="analysis_chart")
    if cfg["live"]:
        st.caption(f"🔴 Live · updated {pd.Timestamp.now().strftime('%H:%M:%S')}")

    render_readout(df, cfg, fmt)


def main():
    """Technical Analysis page"""
    st.title("📈 Technical Analysis")

    account = market.account_picker("analysis_account")
    if not account:
        return

    cfg = render_controls(account)
    st.divider()

    if cfg["live"]:
        st.fragment(run_every=LIVE_SECONDS[cfg["timeframe"]])(render_chart)(account, cfg)
    else:
        render_chart(account, cfg)


if __name__ == "__main__":
    main()
