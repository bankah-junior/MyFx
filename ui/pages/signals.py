"""
Signals page - multi-indicator signals, multi-timeframe matrix, watchlist
scanner and history.
"""
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from database.db import db_manager
from services.indicator_service import INDICATORS, TIMEFRAMES
from services.signal_service import DEFAULT_GROUP_WEIGHTS, SignalService
from ui.components import market
from utils.logging import setup_logging

logger = setup_logging(__name__)

SIGNAL_ICON = {"BUY": "🟢", "SELL": "🔴", "HOLD": "⚪"}
VERDICT = {1: "🟢 Bullish", 0: "⚪ Neutral", -1: "🔴 Bearish"}
MTF_FRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]


def render_settings() -> Dict[str, Any]:
    """Engine options shared by every tab"""
    with st.expander("⚙️ Signal engine settings"):
        c1, c2, c3 = st.columns(3)
        adaptive = c1.toggle("Adapt to market regime", value=True, key="sig_adaptive",
                             help="Trending (ADX ≥ 25): trend indicators count more. "
                                  "Ranging (ADX < 20): oscillators count more.")
        threshold = c2.slider("Signal threshold", 0.05, 0.6, 0.2, 0.05, key="sig_threshold",
                              help="How far the score must lean before calling BUY/SELL")
        bars = c3.selectbox("Bars analysed", [200, 300, 500, 1000], index=1, key="sig_bars")

        st.caption("Weight of each indicator family")
        cols = st.columns(len(DEFAULT_GROUP_WEIGHTS))
        weights = {
            group: col.slider(group, 0.0, 2.0, default, 0.25, key=f"sig_w_{group}")
            for col, (group, default) in zip(cols, DEFAULT_GROUP_WEIGHTS.items())
        }

        c1, c2, c3 = st.columns(3)
        atr_mult = c1.number_input("Stop = ATR ×", 0.5, 5.0, 1.5, 0.25, key="sig_atr_mult")
        reward = c2.number_input("Reward : risk", 0.5, 10.0, 2.0, 0.5, key="sig_rr")
        voters = c3.multiselect(
            "Indicators voting", [k for k, i in INDICATORS.items() if i.vote],
            default=[k for k, i in INDICATORS.items() if i.vote],
            format_func=lambda k: INDICATORS[k].name, key="sig_voters",
        )
    return {"adaptive": adaptive, "threshold": threshold, "group_weights": weights,
            "atr_mult": atr_mult, "reward_ratio": reward, "keys": voters or None, "bars": bars}


def _options(settings: Dict[str, Any]) -> Dict[str, Any]:
    return {k: settings[k] for k in ("adaptive", "threshold", "group_weights", "atr_mult", "reward_ratio", "keys")}


def _serializable(result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "timeframe": result.get("timeframe"),
        "score": result["score"],
        "regime": result["regime"],
        "price": result["price"],
        "adx": result["adx"],
        "atr": result["atr"],
        "plan": result["plan"],
        "votes": [{"name": v["name"], "vote": v["vote"], "reason": v["reason"]} for v in result["votes"]],
    }


# =========================
# SINGLE SIGNAL
# =========================
def render_signal_tab(account, settings) -> None:
    c1, c2, c3 = st.columns([3, 4, 1.4], vertical_alignment="bottom")
    with c1:
        symbol = market.symbol_picker(account, key="sig_symbol")
    with c2:
        timeframe = st.segmented_control("Timeframe", list(TIMEFRAMES), default="H1", key="sig_tf") or "H1"
    with c3:
        go = st.button("🎯 Analyze", type="primary", width="stretch")

    if go:
        creds = market.credentials(account)
        if not creds:
            return
        with st.spinner(f"Analyzing {symbol} on {timeframe}..."):
            result = SignalService.analyze_symbol(symbol, timeframe, creds["login"], creds["password"],
                                                  creds["server"], bars=settings["bars"], **_options(settings))
        if not result:
            st.error(f"No data for {symbol} on {timeframe}. Make sure MT5 is open and the symbol is tradable.")
            st.session_state.pop("signal_result", None)
            return
        st.session_state.signal_result = result

    result = st.session_state.get("signal_result")
    if not result:
        st.info("Pick a symbol and timeframe, then click **Analyze**.")
        return

    fmt = market.price_format(account, result["symbol"])
    signal = result["signal"]
    st.subheader(f"{SIGNAL_ICON[signal]} {signal} · {result['symbol']} {result['timeframe']}")
    st.caption(f"Bar {result['time']:%Y-%m-%d %H:%M} (server time)")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Score", f"{result['score']:+.2f}", help="-1 all bearish … +1 all bullish")
    c2.metric("Confidence", f"{result['confidence']:.0%}")
    c3.metric("Votes", f"{result['bulls']}▲ {result['bears']}▼ {result['neutral']}–")
    c4.metric("Regime", result["regime"].capitalize(),
              help=f"ADX {result['adx']:.1f}" if result["adx"] else None)
    c5.metric("Price", fmt % result["price"])

    plan = result["plan"]
    if plan:
        c1, c2, c3 = st.columns(3)
        c1.metric("Entry ≈", fmt % plan["entry"])
        c2.metric("Stop loss", fmt % plan["stop_loss"],
                  help=f"{settings['atr_mult']} × ATR ({fmt % plan['atr']}) from entry")
        c3.metric("Take profit", fmt % plan["take_profit"], help=f"{settings['reward_ratio']}:1 reward to risk")

    votes = pd.DataFrame([
        {"Indicator": v["name"], "Group": v["group"], "Reading": VERDICT[v["vote"]], "Why": v["reason"]}
        for v in result["votes"]
    ])
    st.dataframe(votes, hide_index=True, width="stretch")

    c1, c2, _ = st.columns([1, 1, 2])
    if c1.button("💾 Save to history", width="stretch"):
        try:
            signal_id = SignalService.save_signal(account.id, result["symbol"], signal,
                                                  result["confidence"], _serializable(result))
            st.toast(f"Signal saved (#{signal_id})", icon="💾")
        except Exception as e:
            st.error(f"Couldn't save the signal: {e}")
    if signal in ("BUY", "SELL"):
        c2.button(f"⚡ Trade it", type="primary", width="stretch",
                  on_click=market.send_to_execution, args=(result["symbol"], signal, plan),
                  help="Open Execution with symbol, side, stop and target filled in")


# =========================
# MULTI-TIMEFRAME
# =========================
def render_mtf_tab(account, settings) -> None:
    c1, c2, c3 = st.columns([3, 4, 1.4], vertical_alignment="bottom")
    with c1:
        symbol = market.symbol_picker(account, key="mtf_symbol")
    with c2:
        frames = st.multiselect("Timeframes", list(TIMEFRAMES), default=MTF_FRAMES, key="mtf_frames")
    with c3:
        go = st.button("🧭 Compare", type="primary", width="stretch")

    if go and frames:
        creds = market.credentials(account)
        if not creds:
            return
        with st.spinner(f"Analyzing {symbol} on {len(frames)} timeframes..."):
            st.session_state.mtf_result = SignalService.analyze_many(
                [symbol], frames, creds["login"], creds["password"], creds["server"],
                bars=settings["bars"], **_options(settings))

    results = st.session_state.get("mtf_result")
    if not results:
        st.info("Compare one symbol across timeframes to see whether they agree.")
        return

    ok = [r for r in results if "error" not in r]
    if not ok:
        st.error("No data returned. Make sure MT5 is open and the symbol is tradable.")
        return

    avg = sum(r["score"] for r in ok) / len(ok)
    agree = max(sum(r["signal"] == "BUY" for r in ok), sum(r["signal"] == "SELL" for r in ok))
    bias = "BUY" if avg >= settings["threshold"] else "SELL" if avg <= -settings["threshold"] else "HOLD"
    c1, c2, c3 = st.columns(3)
    c1.metric("Overall bias", f"{SIGNAL_ICON[bias]} {bias}", help="Average score across the timeframes")
    c2.metric("Average score", f"{avg:+.2f}")
    c3.metric("Alignment", f"{agree}/{len(ok)} agree")

    rows = []
    for r in results:
        if "error" in r:
            rows.append({"Timeframe": r["timeframe"], "Signal": "—", "Score": None, "Regime": "no data"})
            continue
        rows.append({
            "Timeframe": r["timeframe"],
            "Signal": f"{SIGNAL_ICON[r['signal']]} {r['signal']}",
            "Score": r["score"],
            "Votes": f"{r['bulls']}▲ {r['bears']}▼",
            "Regime": r["regime"],
            "ADX": round(r["adx"], 1) if r["adx"] else None,
            "Top reasons": "; ".join(f"{v['name']}: {v['reason']}" for v in r["votes"] if v["vote"] != 0)[:160],
        })
    st.dataframe(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        column_config={"Score": st.column_config.ProgressColumn(format="%+.2f", min_value=-1, max_value=1)},
    )


# =========================
# SCANNER
# =========================
def render_scanner_tab(account, settings) -> None:
    snap = market.symbol_list(account)
    watch_default = snap["visible"][:8] if snap["visible"] else snap["all"][:8]
    c1, c2, c3 = st.columns([4, 3, 1.4], vertical_alignment="bottom")
    with c1:
        symbols = st.multiselect("Watchlist", snap["all"], default=watch_default, key="scan_symbols",
                                 help="Defaults to your MT5 Market Watch")
    with c2:
        timeframe = st.segmented_control("Timeframe", list(TIMEFRAMES), default="M15", key="scan_tf") or "M15"
    with c3:
        go = st.button("🔎 Scan", type="primary", width="stretch")

    if go and symbols:
        creds = market.credentials(account)
        if not creds:
            return
        with st.spinner(f"Scanning {len(symbols)} symbols on {timeframe}... "
                        "(the first scan of a symbol can take a few seconds while MT5 downloads history)"):
            st.session_state.scan_result = SignalService.analyze_many(
                symbols, [timeframe], creds["login"], creds["password"], creds["server"],
                bars=settings["bars"], **_options(settings))

    results = st.session_state.get("scan_result")
    if not results:
        st.info("Scan your watchlist to find the strongest setups right now.")
        return

    ok = sorted((r for r in results if "error" not in r), key=lambda r: abs(r["score"]), reverse=True)
    missing = [r["symbol"] for r in results if "error" in r]
    rows = [{
        "Symbol": r["symbol"],
        "Signal": f"{SIGNAL_ICON[r['signal']]} {r['signal']}",
        "Score": r["score"],
        "Confidence": r["confidence"],
        "Votes": f"{r['bulls']}▲ {r['bears']}▼",
        "Regime": r["regime"],
    } for r in ok]
    st.dataframe(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        column_config={
            "Score": st.column_config.ProgressColumn(format="%+.2f", min_value=-1, max_value=1),
            "Confidence": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=1),
        },
    )
    if missing:
        st.caption(f"No data for: {', '.join(missing)}")

    actionable = [r for r in ok if r["signal"] in ("BUY", "SELL")]
    if actionable:
        st.caption("Send a setup to Execution:")
        cols = st.columns(min(len(actionable), 4))
        for col, r in zip(cols, actionable[:4]):
            col.button(f"{SIGNAL_ICON[r['signal']]} {r['signal']} {r['symbol']}", width="stretch",
                       key=f"scan_send_{r['symbol']}", on_click=market.send_to_execution,
                       args=(r["symbol"], r["signal"], r["plan"]))


# =========================
# HISTORY
# =========================
def render_signal_history(account) -> None:
    from core.account import AccountRepository
    all_accounts = {a.id: a for a in AccountRepository.get_all()}
    c1, c2 = st.columns([2, 3])
    symbol_filter = c1.text_input("Filter by symbol", placeholder="All symbols", key="hist_symbol").upper().strip()
    chosen = c2.multiselect("Accounts", list(all_accounts), default=[account.id], key="hist_accounts",
                            format_func=lambda i: market.short_label(all_accounts[i]),
                            placeholder="All accounts")

    query = "SELECT * FROM signals WHERE 1=1"
    params: List[Any] = []
    if symbol_filter:
        query += " AND symbol = ?"
        params.append(symbol_filter)
    if chosen:
        query += f" AND account_id IN ({','.join('?' * len(chosen))})"
        params.extend(chosen)
    query += " ORDER BY created_at DESC LIMIT 200"

    with db_manager.get_connection() as conn:
        rows = conn.execute(query, params).fetchall()

    if not rows:
        st.info("No saved signals yet. Analyze a symbol and click **Save to history**.")
        return

    df = pd.DataFrame([{
        "ID": r["id"],
        **({"Account": market.short_label(all_accounts[r["account_id"]])
            if r["account_id"] in all_accounts else "?"} if len(chosen) != 1 else {}),
        "Saved": pd.Timestamp(r["created_at"]),
        "Symbol": r["symbol"],
        "Signal": f"{SIGNAL_ICON.get(r['signal_type'], '')} {r['signal_type']}",
        "Confidence": r["confidence"],
        "Executed": bool(r["executed"]),
    } for r in rows])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Saved signals", len(df))
    c2.metric("BUY", int((df["Signal"].str.contains("BUY")).sum()))
    c3.metric("SELL", int((df["Signal"].str.contains("SELL")).sum()))
    c4.metric("Avg confidence", f"{df['Confidence'].mean():.0%}")

    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "Saved": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss"),
        "Confidence": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=1),
    })


def main():
    """Signals page"""
    st.title("🎯 Trading Signals")

    account = market.account_picker("signals_account")
    if not account:
        return
    settings = render_settings()

    tab1, tab2, tab3, tab4 = st.tabs(["🎯 Signal", "🧭 Multi-timeframe", "🔎 Scanner", "📜 History"])
    with tab1:
        render_signal_tab(account, settings)
    with tab2:
        render_mtf_tab(account, settings)
    with tab3:
        render_scanner_tab(account, settings)
    with tab4:
        render_signal_history(account)


if __name__ == "__main__":
    main()
