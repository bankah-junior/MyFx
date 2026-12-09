"""
Execution page - place market/pending orders with optional SL/TP and
risk-based sizing, and manage open positions and pending orders.

Every order is checked by the broker (mt5.order_check) in a review dialog
before anything is sent.
"""
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st

from execution.order_executor import KINDS, OrderExecutor, OrderTicket
from execution.risk_manager import RiskManager
from services.account_service import AccountService
from services.trade_service import TradeService
from ui.components import market
from utils.logging import setup_logging

logger = setup_logging(__name__)

SL_MODES = ["None", "Price", "Points", "ATR ×"]
TP_MODES = ["None", "Price", "Points", "R multiple"]
SIZE_MODES = ["Lots", "Risk % of equity", "Risk amount"]
ATR_FRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]
STATUS_ICON = {"executed": "✅ executed", "pending": "⏳ pending", "failed": "❌ failed", "cancelled": "🚫 cancelled"}


# =========================
# CACHED MT5 READS (cleared after every action)
# =========================
def _creds(account_id: int) -> Optional[Dict[str, Any]]:
    return AccountService.get_credentials(account_id)


def _login(account_id: int):
    c = _creds(account_id) or {}
    return c.get("login"), c.get("password"), c.get("server")


@st.cache_data(ttl=3, show_spinner=False)
def live_status(account_id: int) -> Dict[str, Any]:
    return OrderExecutor.get_trading_status(*_login(account_id))


@st.cache_data(ttl=2, show_spinner=False)
def live_quote(account_id: int, symbol: str, atr_tf: str) -> Dict[str, Any]:
    return OrderExecutor.get_quote(symbol, *_login(account_id), atr_timeframe=atr_tf)


@st.cache_data(ttl=3, show_spinner=False)
def live_positions(account_id: int):
    return OrderExecutor.get_positions(*_login(account_id))


@st.cache_data(ttl=3, show_spinner=False)
def live_pending(account_id: int):
    return OrderExecutor.get_pending(*_login(account_id))


def _after_action(account_id: int, result: Dict[str, Any], success_text: str) -> None:
    """Refresh caches + journal, and leave a message for the next run"""
    for fn in (live_status, live_quote, live_positions, live_pending):
        fn.clear()
    if result.get("ok"):
        try:
            TradeService.sync_trades(account_id, *_login(account_id), days_back=7)
        except Exception as e:  # journal refresh is best-effort
            logger.warning(f"Journal sync after trade failed: {e}")
        st.session_state.exec_flash = ("success", success_text)
    else:
        st.session_state.exec_flash = ("error", result.get("message", "Request failed"))


def _segmented(label, options, default, key, **kw):
    """segmented_control that doesn't warn when session state already holds its value"""
    if key in st.session_state and st.session_state[key] not in options:
        del st.session_state[key]
    if key not in st.session_state:
        kw["default"] = default
    return st.segmented_control(label, options, key=key, **kw) or default


def show_flash() -> None:
    flash = st.session_state.pop("exec_flash", None)
    if flash:
        kind, text = flash
        (st.success if kind == "success" else st.error)(text, icon="✅" if kind == "success" else "❌")


# =========================
# HEADER
# =========================
def render_status(account) -> Optional[Dict[str, Any]]:
    status = live_status(account.id)
    for problem in status.get("problems", []):
        st.warning(problem, icon="⚠️")
    if "balance" not in status:
        return None
    cur = status["currency"]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Balance", f"{status['balance']:,.2f} {cur}")
    c2.metric("Equity", f"{status['equity']:,.2f} {cur}", f"{status['profit']:+,.2f}" if status["profit"] else None)
    c3.metric("Free margin", f"{status['margin_free']:,.2f} {cur}")
    c4.metric("Margin level", f"{status['margin_level']:,.0f}%" if status["margin_level"] else "—")
    c5.metric("Leverage", f"1:{status['leverage']}", "Hedging" if status["hedging"] else "Netting",
              delta_color="off")
    return status


# =========================
# NEW ORDER
# =========================
def apply_prefill() -> None:
    """Values sent from Analysis/Signals ("Trade it") pre-fill the form once"""
    p = st.session_state.pop("exec_prefill", None)
    if not p:
        return
    st.session_state.exec_symbol = p["symbol"]
    st.session_state.exec_side = p["side"]
    st.session_state.exec_kind = "MARKET"
    if p.get("sl"):
        st.session_state.exec_sl_mode = "Price"
        st.session_state.exec_sl_price = float(p["sl"])
    if p.get("tp"):
        st.session_state.exec_tp_mode = "Price"
        st.session_state.exec_tp_price = float(p["tp"])
    st.session_state.exec_seed_for = (p["symbol"], p["side"], "MARKET")
    st.session_state.exec_note = f"Pre-filled from a {p['side']} signal on {p['symbol']}: review before sending."


def seed_prices(symbol: str, side: str, kind: str, bid: float, ask: float, atr: Optional[float], digits: int):
    """Sensible starting prices whenever symbol/side/type changes"""
    combo = (symbol, side, kind)
    if st.session_state.get("exec_seed_for") == combo:
        return
    st.session_state.exec_seed_for = combo
    buy = side == "BUY"
    step = atr or (ask - bid) * 10 or ask * 0.002
    market_price = ask if buy else bid
    if kind == "LIMIT":
        entry = market_price - step if buy else market_price + step
    elif kind == "STOP":
        entry = market_price + step if buy else market_price - step
    else:
        entry = market_price
    st.session_state.exec_price = round(entry, digits)
    st.session_state.exec_sl_price = round(entry - 1.5 * step if buy else entry + 1.5 * step, digits)
    st.session_state.exec_tp_price = round(entry + 3 * step if buy else entry - 3 * step, digits)


def render_order_form(account, status: Optional[Dict[str, Any]]) -> None:
    apply_prefill()
    note = st.session_state.pop("exec_note", None)
    if note:
        st.info(note, icon="🎯")

    c1, c2, c3 = st.columns([3, 2, 3], vertical_alignment="bottom")
    with c1:
        symbol = market.symbol_picker(account, key="exec_symbol")
    with c2:
        side = _segmented("Side", ["BUY", "SELL"], "BUY", "exec_side")
    with c3:
        kind = _segmented("Order type", list(KINDS), "MARKET", "exec_kind",
                                    format_func=str.capitalize)

    atr_tf = st.session_state.get("exec_atr_tf", "M15")
    quote = live_quote(account.id, symbol, atr_tf)
    if not quote.get("ok"):
        st.error(quote.get("message", "No price"))
        return
    spec = quote["spec"]
    digits, point = spec["digits"], spec["point"]
    fmt = f"%.{digits}f"
    price_step = float(f"{point * 10:.{digits}f}") or point
    bid, ask, atr = quote["bid"], quote["ask"], quote["atr"]
    buy = side == "BUY"
    seed_prices(symbol, side, kind, bid, ask, atr, digits)

    live_quote_panel(account.id, symbol, atr_tf, fmt)

    # ---- entry
    if kind == "MARKET":
        entry = ask if buy else bid
    else:
        hint = ("below" if buy else "above") if kind == "LIMIT" else ("above" if buy else "below")
        entry = st.number_input(f"Entry price ({side} {kind.lower()} goes {hint} the market)",
                                min_value=0.0, step=price_step, format=fmt, key="exec_price")

    # ---- stop loss / take profit
    s1, s2 = st.columns(2)
    with s1:
        sl_mode = _segmented("Stop loss", SL_MODES, "None", "exec_sl_mode")
        sl = None
        if sl_mode == "Price":
            sl = st.number_input("SL price", min_value=0.0, step=price_step, format=fmt, key="exec_sl_price")
        elif sl_mode == "Points":
            pts = st.number_input("SL distance (points)", min_value=1, value=500 if digits <= 3 else 200,
                                  step=10, key="exec_sl_points", help=f"1 point = {point:g}")
            sl = RiskManager.stop_from_distance(entry, pts * point, buy)
        elif sl_mode == "ATR ×":
            a1, a2 = st.columns(2)
            mult = a1.number_input("ATR multiple", 0.25, 10.0, 1.5, 0.25, key="exec_sl_atr")
            a2.selectbox("ATR timeframe", ATR_FRAMES, index=ATR_FRAMES.index(atr_tf), key="exec_atr_tf")
            if atr:
                sl = RiskManager.stop_from_distance(entry, atr * mult, buy)
                st.caption(f"ATR(14) {atr_tf} = {fmt % atr} → stop {fmt % (atr * mult)} away")
            else:
                st.warning("ATR unavailable for this symbol/timeframe.")
        if sl:
            sl = round(sl, digits)
    with s2:
        tp_mode = _segmented("Take profit", TP_MODES, "None", "exec_tp_mode")
        tp = None
        if tp_mode == "Price":
            tp = st.number_input("TP price", min_value=0.0, step=price_step, format=fmt, key="exec_tp_price")
        elif tp_mode == "Points":
            pts = st.number_input("TP distance (points)", min_value=1, value=1000 if digits <= 3 else 400,
                                  step=10, key="exec_tp_points", help=f"1 point = {point:g}")
            tp = RiskManager.target_from_distance(entry, pts * point, buy)
        elif tp_mode == "R multiple":
            r = st.number_input("Reward : risk", 0.25, 20.0, 2.0, 0.25, key="exec_tp_r")
            if sl:
                tp = RiskManager.calculate_take_profit(entry, r, buy, sl)
            else:
                st.warning("Set a stop loss to use an R multiple.")
        if tp:
            tp = round(tp, digits)

    # ---- size
    pip_value = spec["tick_value"] / spec["tick_size"] if spec["tick_size"] else 0
    v1, v2 = st.columns([2, 3], vertical_alignment="bottom")
    with v1:
        size_mode = _segmented("Position size", SIZE_MODES, "Lots", "exec_size_mode")
    equity = status["equity"] if status else account.equity
    currency = status["currency"] if status else (account.currency or "")
    vol_decimals = len(f"{spec['volume_step']:g}".split(".")[1]) if "." in f"{spec['volume_step']:g}" else 0
    with v2:
        if size_mode == "Lots":
            volume = st.number_input(
                f"Volume (lots · min {spec['volume_min']:g}, step {spec['volume_step']:g})",
                min_value=0.0, value=max(spec["volume_min"], 0.01), step=spec["volume_step"],
                format=f"%.{max(2, vol_decimals)}f", key="exec_volume")
        elif not sl:
            st.warning("Risk-based sizing needs a stop loss.")
            volume = 0.0
        elif size_mode == "Risk % of equity":
            pct = st.number_input("Risk per trade (%)", 0.05, 20.0, 1.0, 0.25, key="exec_risk_pct")
            volume = RiskManager.calculate_position_size_by_risk(
                equity, pct, entry, sl, pip_value, spec["volume_step"], spec["volume_min"], spec["volume_max"])
        else:
            amount = st.number_input(f"Risk amount ({currency})", 1.0, value=100.0, step=10.0, key="exec_risk_amt")
            volume = RiskManager.calculate_position_size_by_amount(
                amount, entry, sl, pip_value, spec["volume_step"], spec["volume_min"], spec["volume_max"])

    with st.expander("Advanced"):
        a1, a2 = st.columns(2)
        comment = a1.text_input("Comment (max 31 characters, shown in MT5)", key="exec_comment", max_chars=31)
        deviation = a2.number_input("Max slippage (points, market orders)", 0, 1000, 20, 5, key="exec_deviation")

    # ---- preview
    risk_money = RiskManager.money_at_risk(volume, entry, sl, pip_value) if sl and volume else None
    reward_money = RiskManager.money_at_risk(volume, entry, tp, pip_value) if tp and volume else None
    st.divider()
    p1, p2, p3, p4, p5, p6 = st.columns(6)
    p1.metric("Order", f"{side} {kind.lower()}")
    p2.metric("Volume", f"{volume:g} lots")
    p3.metric("Entry", ("≈ " if kind == "MARKET" else "") + fmt % entry)
    p4.metric("Stop loss", fmt % sl if sl else "none")
    p5.metric("Take profit", fmt % tp if tp else "none")
    if risk_money is not None:
        p6.metric("Risk", f"{risk_money:,.2f} {currency}",
                  f"{risk_money / equity:.2%} of equity" if equity else None, delta_color="off")
    else:
        p6.metric("Risk", "unlimited" if volume else "—", help="No stop loss set")
    if reward_money is not None and risk_money:
        st.caption(f"Target pays {reward_money:,.2f} {currency} · reward:risk {reward_money / risk_money:.2f} : 1")

    ticket = OrderTicket(symbol, side, volume, kind, entry if kind != "MARKET" else 0.0, sl, tp, comment,
                         int(deviation))
    b1, b2, _ = st.columns([1.3, 1, 3])
    if b1.button("🔍 Review & send", type="primary", width="stretch", disabled=volume <= 0):
        review_dialog(account.id, ticket, currency)
    if b2.button("↺ Reset form", width="stretch"):
        for key in [k for k in st.session_state if str(k).startswith("exec_") and k != "exec_symbol"]:
            del st.session_state[key]
        st.rerun()


def live_quote_panel(account_id: int, symbol: str, atr_tf: str, fmt: str) -> None:
    @st.fragment(run_every=2)
    def panel():
        q = live_quote(account_id, symbol, atr_tf)
        if not q.get("ok"):
            st.caption(q.get("message", ""))
            return
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Bid (sell)", fmt % q["bid"])
        c2.metric("Ask (buy)", fmt % q["ask"])
        c3.metric("Spread", f"{q['spread']} pts")
        c4.metric(f"ATR(14) {atr_tf}", fmt % q["atr"] if q["atr"] else "—")
    panel()


@st.dialog("Review order", width="large")
def review_dialog(account_id: int, ticket: OrderTicket, currency: str) -> None:
    result_key = "exec_dialog_result"
    sent = st.session_state.get(result_key)
    if sent and sent.get("ticket_obj") == ticket:
        _show_send_result(sent["result"], ticket)
        if st.button("Close", type="primary", width="stretch"):
            st.session_state.pop(result_key, None)
            st.rerun()
        return

    with st.spinner("Asking the broker to check the order..."):
        check = OrderExecutor.check_order(ticket, *_login(account_id))

    title = f"{ticket.side} {'' if ticket.kind == 'MARKET' else ticket.kind.lower() + ' '}{check.get('volume', ticket.volume):g} {ticket.symbol}"
    st.subheader(title)
    if not check.get("ok"):
        for err in check.get("errors") or [check.get("message", "Rejected")]:
            st.error(err, icon="⛔")
        st.caption("Nothing was sent. Close this, adjust the order and review again.")
        return

    digits = check["spec"]["digits"]
    f = f".{digits}f"
    c1, c2, c3 = st.columns(3)
    c1.metric("Entry", ("≈ " if ticket.kind == "MARKET" else "") + format(check["entry"], f))
    c2.metric("Stop loss", format(check["sl"], f) if check["sl"] else "none")
    c3.metric("Take profit", format(check["tp"], f) if check["tp"] else "none")
    c1, c2, c3 = st.columns(3)
    margin_label = "Margin (on fill)" if check.get("margin_on_fill") else "Margin required"
    c1.metric(margin_label, f"{check['margin']:,.2f} {currency}" if check.get("margin") is not None else "—")
    c2.metric("Loss at SL", f"{check['loss_at_sl']:,.2f} {currency}" if check.get("loss_at_sl") is not None else "no stop")
    c3.metric("Profit at TP", f"{check['profit_at_tp']:,.2f} {currency}" if check.get("profit_at_tp") is not None else "no target")
    if ticket.kind == "MARKET":
        st.caption(f"Fills at the market price when sent (now bid {format(check['bid'], f)} / ask "
                   f"{format(check['ask'], f)}), within {ticket.deviation} points of slippage.")
    st.success("Broker check passed: this order is valid and there's enough margin.", icon="✅")

    c1, c2 = st.columns(2)
    if c1.button(f"✅ Send {title}", type="primary", width="stretch"):
        with st.spinner("Sending to MT5..."):
            result = OrderExecutor.send_order(account_id, ticket, *_login(account_id))
        verb = "placed" if ticket.kind != "MARKET" else "filled"
        _after_action(account_id, result,
                      f"{title} {verb} at {format(result.get('price') or 0, f)} · ticket #{result.get('ticket')}")
        st.session_state[result_key] = {"ticket_obj": ticket, "result": result}
        st.rerun(scope="fragment")
    if c2.button("Cancel", width="stretch"):
        st.rerun()


def _show_send_result(result: Dict[str, Any], ticket: OrderTicket) -> None:
    if result.get("ok"):
        f = f".{result.get('spec', {}).get('digits', 5)}f"
        st.success(f"{'Order placed' if ticket.kind != 'MARKET' else 'Filled'}: ticket #{result.get('ticket')} · "
                   f"{result.get('volume'):g} lots at {format(result.get('price') or 0, f)}", icon="✅")
        st.caption("Your trade journal has been refreshed.")
    else:
        st.error(result.get("message", "Rejected"), icon="❌")


# =========================
# OPEN POSITIONS
# =========================
def render_positions(account) -> None:
    c1, c2 = st.columns([4, 1])
    if c2.button("🔄 Refresh", key="pos_refresh", width="stretch"):
        live_positions.clear()
    positions = live_positions(account.id)
    if not positions:
        st.info("No open positions.")
        return

    total = sum(p["profit"] + p["swap"] for p in positions)
    c1.markdown(f"**{len(positions)} open** · floating P/L **{total:+,.2f}**")

    df = pd.DataFrame([{
        "Ticket": p["ticket"], "Symbol": p["symbol"], "Side": p["side"], "Volume": p["volume"],
        "Open price": p["price_open"], "Current": p["price_current"],
        "SL": p["sl"] or None, "TP": p["tp"] or None, "Swap": p["swap"], "Profit": p["profit"],
        "Opened": p["time"],
    } for p in positions])
    selection = st.dataframe(
        df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="pos_table",
        column_config={
            "Profit": st.column_config.NumberColumn(format="%+,.2f"),
            "Swap": st.column_config.NumberColumn(format="%+,.2f"),
            "Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
        },
    )
    rows = selection.selection.rows if selection else []
    if not rows:
        st.caption("Select a position to close it or change its stop loss / take profit.")
    else:
        manage_position(account, positions[rows[0]])

    st.divider()
    with st.popover("⛔ Close all positions"):
        st.write(f"Close all **{len(positions)}** positions at market (floating P/L {total:+,.2f})?")
        if st.button("Yes, close everything", type="primary", key="close_all_yes"):
            results = OrderExecutor.close_all(account.id, None, *_login(account.id))
            failed = [r for r in results if not r.get("ok")]
            _after_action(account.id, {"ok": not failed, "message": "; ".join(
                f"#{r['ticket']}: {r['message']}" for r in failed)},
                f"Closed {len(results) - len(failed)} of {len(results)} positions")
            st.rerun()


def manage_position(account, p: Dict[str, Any]) -> None:
    fmt = f"%.{p['digits']}f"
    step = float(f"{10 ** -p['digits'] * 10:.{p['digits']}f}")
    st.markdown(f"**#{p['ticket']} · {p['side']} {p['volume']:g} {p['symbol']}** opened at {fmt % p['price_open']}, "
                f"P/L {p['profit']:+,.2f}")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Close**")
        vol = st.number_input("Volume to close (lots)", 0.0, float(p["volume"]), float(p["volume"]),
                              key=f"close_vol_{p['ticket']}")
        label = "Close position" if vol >= p["volume"] else f"Close {vol:g} of {p['volume']:g} lots"
        if st.button(f"✖ {label}", type="primary", key=f"close_{p['ticket']}", disabled=vol <= 0):
            result = OrderExecutor.close_position(account.id, p["ticket"], vol, *_login(account.id))
            _after_action(account.id, result, f"#{p['ticket']} closed {vol:g} lots at {result.get('price')}")
            st.rerun()
    with c2, st.container(border=True):
        st.markdown("**Stop loss / take profit** (0 removes it)")
        s1, s2 = st.columns(2)
        sl = s1.number_input("SL", 0.0, value=float(p["sl"]), step=step, format=fmt, key=f"mod_sl_{p['ticket']}")
        tp = s2.number_input("TP", 0.0, value=float(p["tp"]), step=step, format=fmt, key=f"mod_tp_{p['ticket']}")
        b1, b2 = st.columns(2)
        if b1.button("Update SL/TP", key=f"mod_{p['ticket']}", width="stretch"):
            result = OrderExecutor.modify_position(p["ticket"], sl or None, tp or None, *_login(account.id))
            _after_action(account.id, result, f"#{p['ticket']} SL/TP updated")
            st.rerun()
        in_profit = (p["side"] == "BUY" and p["price_current"] > p["price_open"]) or \
                    (p["side"] == "SELL" and p["price_current"] < p["price_open"])
        if b2.button("Move SL to break-even", key=f"be_{p['ticket']}", width="stretch", disabled=not in_profit,
                     help="Only when the position is in profit"):
            result = OrderExecutor.modify_position(p["ticket"], p["price_open"], p["tp"] or None, *_login(account.id))
            _after_action(account.id, result, f"#{p['ticket']} stop moved to break-even")
            st.rerun()


# =========================
# PENDING ORDERS
# =========================
def render_pending(account) -> None:
    c1, c2 = st.columns([4, 1])
    if c2.button("🔄 Refresh", key="pend_refresh", width="stretch"):
        live_pending.clear()
    orders = live_pending(account.id)
    if not orders:
        st.info("No pending orders.")
        return
    c1.markdown(f"**{len(orders)} pending order{'s' if len(orders) != 1 else ''}**")

    df = pd.DataFrame([{
        "Ticket": o["ticket"], "Symbol": o["symbol"], "Type": o["kind"], "Volume": o["volume_current"],
        "Entry": o["price_open"], "Current": o["price_current"], "SL": o["sl"] or None, "TP": o["tp"] or None,
        "Placed": o["time"],
    } for o in orders])
    selection = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                             key="pend_table",
                             column_config={"Placed": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
    rows = selection.selection.rows if selection else []
    if not rows:
        st.caption("Select an order to cancel or modify it.")
        return

    o = orders[rows[0]]
    fmt = f"%.{o['digits']}f"
    step = float(f"{10 ** -o['digits'] * 10:.{o['digits']}f}")
    st.markdown(f"**#{o['ticket']} · {o['kind']} {o['volume_current']:g} {o['symbol']}** at {fmt % o['price_open']}")
    c1, c2, c3, c4 = st.columns(4, vertical_alignment="bottom")
    price = c1.number_input("Entry", 0.0, value=float(o["price_open"]), step=step, format=fmt, key=f"pe_{o['ticket']}")
    sl = c2.number_input("SL (0 = none)", 0.0, value=float(o["sl"]), step=step, format=fmt, key=f"ps_{o['ticket']}")
    tp = c3.number_input("TP (0 = none)", 0.0, value=float(o["tp"]), step=step, format=fmt, key=f"pt_{o['ticket']}")
    if c4.button("Update order", key=f"pm_{o['ticket']}", width="stretch"):
        result = OrderExecutor.modify_pending(o["ticket"], price, sl or None, tp or None, *_login(account.id))
        _after_action(account.id, result, f"Order #{o['ticket']} updated")
        st.rerun()
    if st.button(f"🗑 Cancel order #{o['ticket']}", key=f"pc_{o['ticket']}"):
        result = OrderExecutor.cancel_pending(o["ticket"], *_login(account.id))
        _after_action(account.id, result, f"Order #{o['ticket']} cancelled")
        st.rerun()


# =========================
# ORDER LOG
# =========================
def render_order_history(account) -> None:
    orders = OrderExecutor.get_order_history(account.id, limit=500)
    if not orders:
        st.info("No orders sent from this app yet.")
        return

    c1, c2, c3 = st.columns(3)
    statuses = c1.multiselect("Status", list(STATUS_ICON), default=list(STATUS_ICON), key="hist_status",
                              format_func=lambda s: STATUS_ICON[s])
    days = c2.selectbox("Period", [1, 7, 30, 90, 365, 3650], index=2, key="hist_days",
                        format_func=lambda d: "All time" if d == 3650 else f"Last {d} day{'s' if d > 1 else ''}")
    symbol = c3.text_input("Symbol contains", key="hist_symbol_filter").upper().strip()

    cutoff = datetime.utcnow() - timedelta(days=days)
    rows = []
    for o in orders:
        created = pd.Timestamp(o["created_at"])  # SQLite CURRENT_TIMESTAMP is UTC
        if o["status"] not in statuses or created.to_pydatetime() < cutoff:
            continue
        if symbol and symbol not in o["symbol"]:
            continue
        rows.append({
            "Time (UTC)": created, "Symbol": o["symbol"], "Type": o["order_type"], "Volume": o["volume"],
            "Price": o["price"] or None, "Status": STATUS_ICON.get(o["status"], o["status"]),
            "Ticket": o["mt5_ticket"], "Message": o["error_message"] or "",
        })
    if not rows:
        st.info("No orders match the filters.")
        return

    df = pd.DataFrame(rows)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Orders", len(df))
    c2.metric("Executed", int(df["Status"].str.contains("executed").sum()))
    c3.metric("Pending", int(df["Status"].str.contains("pending").sum()))
    c4.metric("Failed", int(df["Status"].str.contains("failed").sum()))
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "Time (UTC)": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss"),
        "Ticket": st.column_config.NumberColumn(format="%d"),
    })


def main():
    """Execution page"""
    st.title("⚡ Order Execution")

    account = market.account_picker("exec_account")
    if not account:
        return
    if not _creds(account.id):
        st.error("This account has no MT5 login on record. Re-link it from 💼 Accounts → Quick Connect.")
        return

    show_flash()
    status = render_status(account)

    n_pos = len(live_positions(account.id) or [])
    n_pend = len(live_pending(account.id) or [])
    tab1, tab2, tab3, tab4 = st.tabs(["📝 New order", f"📂 Positions ({n_pos})", f"⏳ Pending ({n_pend})",
                                      "📜 Order log"])
    with tab1:
        render_order_form(account, status)
    with tab2:
        render_positions(account)
    with tab3:
        render_pending(account)
    with tab4:
        render_order_history(account)


if __name__ == "__main__":
    main()
