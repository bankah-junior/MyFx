"""
Execution page - place market/pending orders with optional SL/TP and
risk-based sizing on one or several accounts, and manage open positions and
pending orders across the accounts you choose to view.

Every order is checked by each account's broker (mt5.order_check) in a review
dialog before anything is sent.
"""
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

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
    try:
        return OrderExecutor.get_positions(*_login(account_id))
    except Exception as e:
        logger.warning(f"Positions for account {account_id} unavailable: {e}")
        return []


@st.cache_data(ttl=3, show_spinner=False)
def live_pending(account_id: int):
    try:
        return OrderExecutor.get_pending(*_login(account_id))
    except Exception as e:
        logger.warning(f"Pending orders for account {account_id} unavailable: {e}")
        return []


def _clear_caches() -> None:
    for fn in (live_status, live_quote, live_positions, live_pending):
        fn.clear()


def _refresh_journal(account_ids) -> None:
    for account_id in set(account_ids):
        try:
            TradeService.sync_trades(account_id, *_login(account_id), days_back=7)
        except Exception as e:  # journal refresh is best-effort
            logger.warning(f"Journal sync after trade failed for {account_id}: {e}")


def _after_action(account_id: int, result: Dict[str, Any], success_text: str) -> None:
    """Refresh caches + journal, and leave a message for the next run"""
    _clear_caches()
    if result.get("ok"):
        _refresh_journal([account_id])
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
def render_status(accounts) -> Dict[int, Dict[str, Any]]:
    """Live account figures; one row per account when several are viewed"""
    statuses = {a.id: live_status(a.id) for a in accounts}
    multi = len(accounts) > 1
    for a in accounts:
        for problem in statuses[a.id].get("problems", []):
            st.warning(f"**{market.short_label(a)}**: {problem}" if multi else problem, icon="⚠️")

    if not multi:
        status = statuses[accounts[0].id]
        if "balance" in status:
            cur = status["currency"]
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Balance", f"{status['balance']:,.2f} {cur}")
            c2.metric("Equity", f"{status['equity']:,.2f} {cur}",
                      f"{status['profit']:+,.2f}" if status["profit"] else None)
            c3.metric("Free margin", f"{status['margin_free']:,.2f} {cur}")
            c4.metric("Margin level", f"{status['margin_level']:,.0f}%" if status["margin_level"] else "—")
            c5.metric("Leverage", f"1:{status['leverage']}", "Hedging" if status["hedging"] else "Netting",
                      delta_color="off")
        return statuses

    rows = []
    for a in accounts:
        s = statuses[a.id]
        rows.append({
            "Account": market.short_label(a),
            "Ready": "✅ ready" if s.get("ok") else "⚠️ see warning",
            "Currency": s.get("currency", a.currency or ""),
            "Balance": s.get("balance"),
            "Equity": s.get("equity"),
            "Floating P/L": s.get("profit"),
            "Free margin": s.get("margin_free"),
            "Margin level %": s.get("margin_level") or None,
            "Leverage": f"1:{s['leverage']}" if s.get("leverage") else "",
        })
    money = st.column_config.NumberColumn(format="%,.2f")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
        "Balance": money, "Equity": money, "Free margin": money,
        "Floating P/L": st.column_config.NumberColumn(format="%+,.2f"),
        "Margin level %": st.column_config.NumberColumn(format="%,.0f"),
    })
    return statuses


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


def choose_targets(accounts) -> List[Any]:
    """Which of the viewed accounts receive the order"""
    if len(accounts) == 1:
        return accounts
    by_id = {a.id: a for a in accounts}
    key = "exec_targets"
    if key in st.session_state:
        st.session_state[key] = [i for i in st.session_state[key] if i in by_id]
        kwargs = {}
    else:
        kwargs = {"default": [accounts[0].id]}
    chosen = st.multiselect(
        "Send order to", list(by_id), format_func=lambda i: market.account_label(by_id[i]), key=key,
        placeholder="Choose the account(s) to trade",
        help="One account, or several to place the same order on each. Risk-based sizing is worked out "
             "per account from its own equity.", **kwargs)
    return [by_id[i] for i in chosen]


def _size(mode: str, spec: Dict[str, Any], equity: float, entry: float, sl: Optional[float],
          lots: float, pct: float, amount: float) -> float:
    """Volume for one account under the chosen sizing mode"""
    if mode == "Lots":
        return lots
    if not sl:
        return 0.0
    pip_value = spec["tick_value"] / spec["tick_size"] if spec["tick_size"] else 0
    args = (entry, sl, pip_value, spec["volume_step"], spec["volume_min"], spec["volume_max"])
    if mode == "Risk % of equity":
        return RiskManager.calculate_position_size_by_risk(equity, pct, *args)
    return RiskManager.calculate_position_size_by_amount(amount, *args)


def render_order_form(accounts, statuses: Dict[int, Dict[str, Any]]) -> None:
    apply_prefill()
    note = st.session_state.pop("exec_note", None)
    if note:
        st.info(note, icon="🎯")

    targets = choose_targets(accounts)
    if not targets:
        st.info("Choose at least one account to send the order to.")
        return
    primary = targets[0]

    c1, c2, c3 = st.columns([3, 2, 3], vertical_alignment="bottom")
    with c1:
        symbol = market.symbol_picker(primary, key="exec_symbol")
    with c2:
        side = _segmented("Side", ["BUY", "SELL"], "BUY", "exec_side")
    with c3:
        kind = _segmented("Order type", list(KINDS), "MARKET", "exec_kind", format_func=str.capitalize)

    atr_tf = st.session_state.get("exec_atr_tf", "M15")
    quote = live_quote(primary.id, symbol, atr_tf)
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

    live_quote_panel(primary.id, symbol, atr_tf, fmt)
    if len(targets) > 1:
        st.caption(f"Prices shown are from {market.short_label(primary)}. Each account's own broker price is "
                   "used when the order is checked and sent.")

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
    v1, v2 = st.columns([2, 3], vertical_alignment="bottom")
    with v1:
        size_mode = _segmented("Position size", SIZE_MODES, "Lots", "exec_size_mode")
    vol_text = f"{spec['volume_step']:g}"
    vol_decimals = len(vol_text.split(".")[1]) if "." in vol_text else 0
    lots = pct = amount = 0.0
    per_account = " per account" if len(targets) > 1 else ""
    with v2:
        if size_mode == "Lots":
            lots = st.number_input(
                f"Volume{per_account} (lots · min {spec['volume_min']:g}, step {spec['volume_step']:g})",
                min_value=0.0, value=max(spec["volume_min"], 0.01), step=spec["volume_step"],
                format=f"%.{max(2, vol_decimals)}f", key="exec_volume")
        elif not sl:
            st.warning("Risk-based sizing needs a stop loss.")
        elif size_mode == "Risk % of equity":
            pct = st.number_input(f"Risk{per_account} (% of its equity)", 0.05, 20.0, 1.0, 0.25, key="exec_risk_pct")
        else:
            amount = st.number_input(f"Risk amount{per_account} (account currency)", 1.0, value=100.0, step=10.0,
                                     key="exec_risk_amt")

    with st.expander("Advanced"):
        a1, a2 = st.columns(2)
        comment = a1.text_input("Comment (max 31 characters, shown in MT5)", key="exec_comment", max_chars=31)
        deviation = a2.number_input("Max slippage (points, market orders)", 0, 1000, 20, 5, key="exec_deviation")

    # ---- one ticket per target account, sized with that account's equity and symbol specs
    plans = []
    for a in targets:
        status = statuses.get(a.id) or {}
        equity = status.get("equity", a.equity)
        currency = status.get("currency", a.currency or "")
        a_symbol = symbol if a.id == primary.id else market.resolve_symbol(a, symbol)
        if not a_symbol:
            plans.append({"account": a, "symbol": "", "currency": currency,
                          "error": f"This broker doesn't offer {symbol}"})
            continue
        q = quote if a.id == primary.id else live_quote(a.id, a_symbol, atr_tf)
        if not q.get("ok"):
            plans.append({"account": a, "symbol": a_symbol, "error": q.get("message", "No price"),
                          "currency": currency})
            continue
        a_spec = q["spec"]
        volume = _size(size_mode, a_spec, equity, entry, sl, lots, pct, amount)
        pip_value = a_spec["tick_value"] / a_spec["tick_size"] if a_spec["tick_size"] else 0
        plans.append({
            "account": a, "symbol": a_symbol, "currency": currency, "equity": equity, "volume": volume,
            "risk": RiskManager.money_at_risk(volume, entry, sl, pip_value) if sl and volume else None,
            "reward": RiskManager.money_at_risk(volume, entry, tp, pip_value) if tp and volume else None,
            "ticket": OrderTicket(a_symbol, side, volume, kind, entry if kind != "MARKET" else 0.0, sl, tp,
                                  comment, int(deviation)),
        })

    # ---- preview
    st.divider()
    p1, p2, p3, p4, p5, p6 = st.columns(6)
    p1.metric("Order", f"{side} {kind.lower()}")
    p3.metric("Entry", ("≈ " if kind == "MARKET" else "") + fmt % entry)
    p4.metric("Stop loss", fmt % sl if sl else "none")
    p5.metric("Take profit", fmt % tp if tp else "none")
    ready = [p for p in plans if "ticket" in p]
    if len(targets) == 1 and ready:
        p = ready[0]
        p2.metric("Volume", f"{p['volume']:g} lots")
        if p["risk"] is not None:
            p6.metric("Risk", f"{p['risk']:,.2f} {p['currency']}",
                      f"{p['risk'] / p['equity']:.2%} of equity" if p["equity"] else None, delta_color="off")
        else:
            p6.metric("Risk", "unlimited" if p["volume"] else "—", help="No stop loss set")
        if p["reward"] is not None and p["risk"]:
            st.caption(f"Target pays {p['reward']:,.2f} {p['currency']} · "
                       f"reward:risk {p['reward'] / p['risk']:.2f} : 1")
    else:
        p2.metric("Accounts", len(targets))
        total_risk = sum(p["risk"] or 0 for p in ready)
        p6.metric("Risk", "per account" if sl else "unlimited", help="See the table below")
        st.dataframe(pd.DataFrame([{
            "Account": market.short_label(p["account"]),
            "Symbol": p.get("symbol", ""),
            "Volume (lots)": p.get("volume"),
            "Risk": p.get("risk"),
            "Risk % equity": (p["risk"] / p["equity"] * 100) if p.get("risk") and p.get("equity") else None,
            "Reward": p.get("reward"),
            "Currency": p["currency"],
            "Note": p.get("error", ""),
        } for p in plans]), hide_index=True, width="stretch", column_config={
            "Risk": st.column_config.NumberColumn(format="%,.2f"),
            "Reward": st.column_config.NumberColumn(format="%,.2f"),
            "Risk % equity": st.column_config.NumberColumn(format="%.2f%%"),
        })
        if total_risk and len({p["currency"] for p in ready}) == 1:
            st.caption(f"Combined risk if every stop is hit: {total_risk:,.2f} {ready[0]['currency']}")

    can_send = bool(ready) and all(p["volume"] > 0 for p in ready)
    b1, b2, _ = st.columns([1.3, 1, 3])
    label = "🔍 Review & send" if len(targets) == 1 else f"🔍 Review & send to {len(targets)} accounts"
    if b1.button(label, type="primary", width="stretch", disabled=not can_send):
        review_dialog(plans)
    if b2.button("↺ Reset form", width="stretch"):
        for key in [k for k in st.session_state
                    if str(k).startswith("exec_") and k not in ("exec_symbol", "exec_accounts", "exec_targets")]:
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


def _title(ticket: OrderTicket, volume: Optional[float] = None) -> str:
    kind = "" if ticket.kind == "MARKET" else ticket.kind.lower() + " "
    return f"{ticket.side} {kind}{(volume if volume is not None else ticket.volume):g} {ticket.symbol}"


def _group_title(items) -> str:
    """'BUY XAUUSD / GOLD' for one order placed under each broker's symbol name"""
    tickets = [c["ticket"] for c in items if c.get("ticket")]
    t = tickets[0]
    kind = "" if t.kind == "MARKET" else t.kind.lower() + " "
    symbols = " / ".join(dict.fromkeys(x.symbol for x in tickets))
    return f"{t.side} {kind}{symbols}"


def _signature(plans) -> tuple:
    return tuple((p["account"].id, p.get("ticket")) for p in plans)


@st.dialog("Review order", width="large")
def review_dialog(plans: List[Dict[str, Any]]) -> None:
    result_key = "exec_dialog_result"
    sent = st.session_state.get(result_key)
    if sent and sent.get("signature") == _signature(plans):
        _show_send_results(sent["results"])
        if st.button("Close", type="primary", width="stretch"):
            st.session_state.pop(result_key, None)
            st.rerun()
        return

    with st.spinner("Asking each broker to check the order..."):
        checks = []
        for p in plans:
            if "ticket" not in p:
                checks.append({**p, "check": {"ok": False, "message": p.get("error", "No price")}})
            else:
                checks.append({**p, "check": OrderExecutor.check_order(p["ticket"], *_login(p["account"].id))})
    passed = [c for c in checks if c["check"].get("ok")]

    if len(checks) == 1:
        if not _show_single_check(checks[0]):
            return
    else:
        _show_multi_check(checks)
        if not passed:
            st.caption("Nothing was sent. Close this, adjust the order and review again.")
            return

    title = _title(checks[0]["ticket"], passed[0]["check"]["volume"]) if len(checks) == 1 else \
        f"{_group_title(passed)} on {len(passed)} account{'s' if len(passed) > 1 else ''}"
    c1, c2 = st.columns(2)
    if c1.button(f"✅ Send {title}", type="primary", width="stretch"):
        results = []
        with st.spinner("Sending to MT5..."):
            for c in passed:
                aid = c["account"].id
                result = OrderExecutor.send_order(aid, c["ticket"], *_login(aid))
                results.append({"account": c["account"], "ticket_obj": c["ticket"], "result": result})
        _clear_caches()
        _refresh_journal([r["account"].id for r in results if r["result"].get("ok")])
        ok = [r for r in results if r["result"].get("ok")]
        if len(ok) == len(results):
            st.session_state.exec_flash = ("success", f"{title}: sent" if len(results) > 1 else
                                           f"{title} {'placed' if c['ticket'].kind != 'MARKET' else 'filled'} · "
                                           f"ticket #{ok[0]['result'].get('ticket')}")
        else:
            st.session_state.exec_flash = ("error", f"{len(ok)} of {len(results)} orders went through. "
                                                    "See the order log for the reasons.")
        st.session_state[result_key] = {"signature": _signature(plans), "results": results}
        st.rerun(scope="fragment")
    if c2.button("Cancel", width="stretch"):
        st.rerun()


def _show_single_check(c: Dict[str, Any]) -> bool:
    check, ticket, currency = c["check"], c["ticket"], c["currency"]
    st.subheader(_title(ticket, check.get("volume")))
    if not check.get("ok"):
        for err in check.get("errors") or [check.get("message", "Rejected")]:
            st.error(err, icon="⛔")
        st.caption("Nothing was sent. Close this, adjust the order and review again.")
        return False
    f = f".{check['spec']['digits']}f"
    c1, c2, c3 = st.columns(3)
    c1.metric("Entry", ("≈ " if ticket.kind == "MARKET" else "") + format(check["entry"], f))
    c2.metric("Stop loss", format(check["sl"], f) if check["sl"] else "none")
    c3.metric("Take profit", format(check["tp"], f) if check["tp"] else "none")
    c1, c2, c3 = st.columns(3)
    margin_label = "Margin (on fill)" if check.get("margin_on_fill") else "Margin required"
    c1.metric(margin_label, f"{check['margin']:,.2f} {currency}" if check.get("margin") is not None else "—")
    c2.metric("Loss at SL", f"{check['loss_at_sl']:,.2f} {currency}" if check.get("loss_at_sl") is not None
              else "no stop")
    c3.metric("Profit at TP", f"{check['profit_at_tp']:,.2f} {currency}" if check.get("profit_at_tp") is not None
              else "no target")
    if ticket.kind == "MARKET":
        st.caption(f"Fills at the market price when sent (now bid {format(check['bid'], f)} / ask "
                   f"{format(check['ask'], f)}), within {ticket.deviation} points of slippage.")
    st.success("Broker check passed: this order is valid and there's enough margin.", icon="✅")
    return True


def _show_multi_check(checks: List[Dict[str, Any]]) -> None:
    first = next((c for c in checks if c.get("ticket")), None)
    if first:
        st.subheader(f"{_group_title(checks)} on {len(checks)} accounts")
    rows = []
    for c in checks:
        chk = c["check"]
        f = f".{chk['spec']['digits']}f" if chk.get("spec") else ".5f"
        rows.append({
            "Account": market.short_label(c["account"]),
            "Symbol": c.get("symbol", ""),
            "Check": "✅ passed" if chk.get("ok") else f"⛔ {chk.get('message', 'Rejected')}",
            "Volume": chk.get("volume"),
            "Entry": format(chk["entry"], f) if chk.get("entry") else "",
            "Margin": chk.get("margin"),
            "Loss at SL": chk.get("loss_at_sl"),
            "Profit at TP": chk.get("profit_at_tp"),
            "Currency": c["currency"],
        })
    money = st.column_config.NumberColumn(format="%,.2f")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"Margin": money, "Loss at SL": money, "Profit at TP": money})
    passed = sum(1 for c in checks if c["check"].get("ok"))
    if passed == len(checks):
        st.success("Every broker check passed.", icon="✅")
    elif passed:
        st.warning(f"{len(checks) - passed} account(s) failed the check and will be skipped. "
                   f"Sending goes to the {passed} that passed.", icon="⚠️")


def _show_send_results(results: List[Dict[str, Any]]) -> None:
    for r in results:
        res, ticket = r["result"], r["ticket_obj"]
        who = market.short_label(r["account"])
        if res.get("ok"):
            f = f".{res.get('spec', {}).get('digits', 5)}f"
            st.success(f"**{who}**: {'order placed' if ticket.kind != 'MARKET' else 'filled'} · "
                       f"ticket #{res.get('ticket')} · {res.get('volume'):g} lots at "
                       f"{format(res.get('price') or 0, f)}", icon="✅")
        else:
            st.error(f"**{who}**: {res.get('message', 'Rejected')}", icon="❌")
    if any(r["result"].get("ok") for r in results):
        st.caption("Your trade journal has been refreshed.")


# =========================
# OPEN POSITIONS
# =========================
def _collect(accounts, fetch) -> List[Dict[str, Any]]:
    rows = []
    for a in accounts:
        for item in fetch(a.id) or []:
            rows.append({**item, "account_id": a.id, "account_name": market.short_label(a)})
    return rows


def render_positions(accounts) -> None:
    multi = len(accounts) > 1
    c1, c2 = st.columns([4, 1])
    if c2.button("🔄 Refresh", key="pos_refresh", width="stretch"):
        live_positions.clear()
    positions = _collect(accounts, live_positions)
    if not positions:
        st.info("No open positions" + (" on the selected accounts." if multi else "."))
        return

    total = sum(p["profit"] + p["swap"] for p in positions)
    currencies = {a.currency for a in accounts}
    floating = f" · floating P/L **{total:+,.2f}**" if len(currencies) == 1 else ""
    c1.markdown(f"**{len(positions)} open**{floating}")

    df = pd.DataFrame([{
        **({"Account": p["account_name"]} if multi else {}),
        "Ticket": p["ticket"], "Symbol": p["symbol"], "Side": p["side"], "Volume": p["volume"],
        "Open price": p["price_open"], "Current": p["price_current"],
        "SL": p["sl"] or None, "TP": p["tp"] or None, "Swap": p["swap"], "Profit": p["profit"],
        "Opened": p["time"],
    } for p in positions])
    selection = st.dataframe(
        df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="pos_table",
        column_config={
            "Ticket": st.column_config.NumberColumn(format="%d"),
            "Profit": st.column_config.NumberColumn(format="%+,.2f"),
            "Swap": st.column_config.NumberColumn(format="%+,.2f"),
            "Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
        },
    )
    rows = selection.selection.rows if selection else []
    if not rows or rows[0] >= len(positions):
        st.caption("Select a position to close it or change its stop loss / take profit.")
    else:
        manage_position(positions[rows[0]], multi)

    st.divider()
    scope = f" on {len(accounts)} accounts" if multi else ""
    with st.popover(f"⛔ Close all positions{scope}"):
        st.write(f"Close all **{len(positions)}** positions{scope} at market?")
        if st.button("Yes, close everything", type="primary", key="close_all_yes"):
            results = []
            for a in accounts:
                results += [{**r, "account": a} for r in OrderExecutor.close_all(a.id, None, *_login(a.id))]
            failed = [r for r in results if not r.get("ok")]
            _clear_caches()
            _refresh_journal([a.id for a in accounts])
            if failed:
                st.session_state.exec_flash = ("error", "; ".join(
                    f"{market.short_label(r['account'])} #{r['ticket']}: {r['message']}" for r in failed))
            else:
                st.session_state.exec_flash = ("success", f"Closed {len(results)} position(s)")
            st.rerun()


def manage_position(p: Dict[str, Any], multi: bool) -> None:
    account_id = p["account_id"]
    fmt = f"%.{p['digits']}f"
    step = float(f"{10 ** -p['digits'] * 10:.{p['digits']}f}")
    who = f"{p['account_name']} · " if multi else ""
    st.markdown(f"**{who}#{p['ticket']} · {p['side']} {p['volume']:g} {p['symbol']}** opened at "
                f"{fmt % p['price_open']}, P/L {p['profit']:+,.2f}")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Close**")
        vol = st.number_input("Volume to close (lots)", 0.0, float(p["volume"]), float(p["volume"]),
                              key=f"close_vol_{p['ticket']}")
        label = "Close position" if vol >= p["volume"] else f"Close {vol:g} of {p['volume']:g} lots"
        if st.button(f"✖ {label}", type="primary", key=f"close_{p['ticket']}", disabled=vol <= 0):
            result = OrderExecutor.close_position(account_id, p["ticket"], vol, *_login(account_id))
            _after_action(account_id, result, f"#{p['ticket']} closed {vol:g} lots at {result.get('price')}")
            st.rerun()
    with c2, st.container(border=True):
        st.markdown("**Stop loss / take profit** (0 removes it)")
        s1, s2 = st.columns(2)
        sl = s1.number_input("SL", 0.0, value=float(p["sl"]), step=step, format=fmt, key=f"mod_sl_{p['ticket']}")
        tp = s2.number_input("TP", 0.0, value=float(p["tp"]), step=step, format=fmt, key=f"mod_tp_{p['ticket']}")
        b1, b2 = st.columns(2)
        if b1.button("Update SL/TP", key=f"mod_{p['ticket']}", width="stretch"):
            result = OrderExecutor.modify_position(p["ticket"], sl or None, tp or None, *_login(account_id))
            _after_action(account_id, result, f"#{p['ticket']} SL/TP updated")
            st.rerun()
        in_profit = (p["side"] == "BUY" and p["price_current"] > p["price_open"]) or \
                    (p["side"] == "SELL" and p["price_current"] < p["price_open"])
        if b2.button("Move SL to break-even", key=f"be_{p['ticket']}", width="stretch", disabled=not in_profit,
                     help="Only when the position is in profit"):
            result = OrderExecutor.modify_position(p["ticket"], p["price_open"], p["tp"] or None, *_login(account_id))
            _after_action(account_id, result, f"#{p['ticket']} stop moved to break-even")
            st.rerun()


# =========================
# PENDING ORDERS
# =========================
def render_pending(accounts) -> None:
    multi = len(accounts) > 1
    c1, c2 = st.columns([4, 1])
    if c2.button("🔄 Refresh", key="pend_refresh", width="stretch"):
        live_pending.clear()
    orders = _collect(accounts, live_pending)
    if not orders:
        st.info("No pending orders" + (" on the selected accounts." if multi else "."))
        return
    c1.markdown(f"**{len(orders)} pending order{'s' if len(orders) != 1 else ''}**")

    df = pd.DataFrame([{
        **({"Account": o["account_name"]} if multi else {}),
        "Ticket": o["ticket"], "Symbol": o["symbol"], "Type": o["kind"], "Volume": o["volume_current"],
        "Entry": o["price_open"], "Current": o["price_current"], "SL": o["sl"] or None, "TP": o["tp"] or None,
        "Placed": o["time"],
    } for o in orders])
    selection = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                             key="pend_table", column_config={
                                 "Ticket": st.column_config.NumberColumn(format="%d"),
                                 "Placed": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
    rows = selection.selection.rows if selection else []
    if not rows or rows[0] >= len(orders):
        st.caption("Select an order to cancel or modify it.")
        return

    o = orders[rows[0]]
    account_id = o["account_id"]
    fmt = f"%.{o['digits']}f"
    step = float(f"{10 ** -o['digits'] * 10:.{o['digits']}f}")
    who = f"{o['account_name']} · " if multi else ""
    st.markdown(f"**{who}#{o['ticket']} · {o['kind']} {o['volume_current']:g} {o['symbol']}** at "
                f"{fmt % o['price_open']}")
    c1, c2, c3, c4 = st.columns(4, vertical_alignment="bottom")
    price = c1.number_input("Entry", 0.0, value=float(o["price_open"]), step=step, format=fmt, key=f"pe_{o['ticket']}")
    sl = c2.number_input("SL (0 = none)", 0.0, value=float(o["sl"]), step=step, format=fmt, key=f"ps_{o['ticket']}")
    tp = c3.number_input("TP (0 = none)", 0.0, value=float(o["tp"]), step=step, format=fmt, key=f"pt_{o['ticket']}")
    if c4.button("Update order", key=f"pm_{o['ticket']}", width="stretch"):
        result = OrderExecutor.modify_pending(o["ticket"], price, sl or None, tp or None, *_login(account_id))
        _after_action(account_id, result, f"Order #{o['ticket']} updated")
        st.rerun()
    if st.button(f"🗑 Cancel order #{o['ticket']}", key=f"pc_{o['ticket']}"):
        result = OrderExecutor.cancel_pending(o["ticket"], *_login(account_id))
        _after_action(account_id, result, f"Order #{o['ticket']} cancelled")
        st.rerun()


# =========================
# ORDER LOG
# =========================
def render_order_history(accounts) -> None:
    multi = len(accounts) > 1
    orders = []
    for a in accounts:
        orders += [{**o, "account_name": market.short_label(a)} for o in OrderExecutor.get_order_history(a.id, 500)]
    if not orders:
        st.info("No orders sent from this app yet.")
        return
    orders.sort(key=lambda o: (o["created_at"], o["id"]), reverse=True)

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
            **({"Account": o["account_name"]} if multi else {}),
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

    accounts = market.accounts_picker(
        "exec_accounts", label="Accounts",
        help="Accounts to view (status, positions, pending orders, log). "
             "You choose which of them receive a new order in the order form.")
    if not accounts:
        if AccountService.get_all_accounts():
            st.info("Choose at least one account.")
        return
    missing = [a for a in accounts if not _creds(a.id)]
    for a in missing:
        st.error(f"{market.short_label(a)} has no MT5 login on record. Re-link it from 💼 Accounts → Quick Connect.")
    accounts = [a for a in accounts if a not in missing]
    if not accounts:
        return

    show_flash()
    statuses = render_status(accounts)

    n_pos = sum(len(live_positions(a.id) or []) for a in accounts)
    n_pend = sum(len(live_pending(a.id) or []) for a in accounts)
    tab1, tab2, tab3, tab4 = st.tabs(["📝 New order", f"📂 Positions ({n_pos})", f"⏳ Pending ({n_pend})",
                                      "📜 Order log"])
    with tab1:
        render_order_form(accounts, statuses)
    with tab2:
        render_positions(accounts)
    with tab3:
        render_pending(accounts)
    with tab4:
        render_order_history(accounts)


if __name__ == "__main__":
    main()
