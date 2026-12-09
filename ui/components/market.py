"""
Shared UI helpers for pages that talk to MT5: account picker, credentials,
symbol list.
"""
from typing import Any, Dict, List, Optional

import streamlit as st

from core.account import Account, AccountRepository
from services.account_service import AccountService
from services.indicator_service import IndicatorService

FALLBACK_SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "GOLD"]


def account_label(account: Account) -> str:
    parts = [account.account_number, account.company or account.broker_id]
    if account.mode_label:
        parts.append(account.mode_label)
    return " · ".join(p for p in parts if p)


def account_picker(key: str, label: str = "Account") -> Optional[Account]:
    """Account selectbox; remembers the choice across pages"""
    accounts = AccountRepository.get_all()
    if not accounts:
        st.warning("⚠️ No accounts connected. Add one from 💼 Accounts → Quick Connect.")
        return None
    by_id = {a.id: a for a in accounts}
    ids = list(by_id)
    if key in st.session_state and st.session_state[key] not in by_id:
        del st.session_state[key]
    remembered = st.session_state.get("active_account_id")
    kwargs = {} if key in st.session_state else {"index": ids.index(remembered) if remembered in by_id else 0}
    account_id = st.selectbox(label, ids, format_func=lambda i: account_label(by_id[i]), key=key, **kwargs)
    st.session_state.active_account_id = account_id
    return by_id[account_id]


def credentials(account: Account) -> Optional[Dict[str, Any]]:
    creds = AccountService.get_credentials(account.id)
    if not creds:
        st.error("This account has no MT5 login on record. Re-add it from 💼 Accounts → Quick Connect.")
    return creds


@st.cache_data(ttl=600, show_spinner=False)
def _symbols(account_id: int, login: int, server: str, has_password: bool) -> Dict[str, Any]:
    creds = AccountService.get_credentials(account_id) or {}
    return IndicatorService.get_market_snapshot(login=login, password=creds.get("password"), server=server)


def symbol_list(account: Account) -> Dict[str, Any]:
    """Symbols offered by the account's broker (Market Watch first)"""
    creds = AccountService.get_credentials(account.id)
    if not creds:
        return {"visible": FALLBACK_SYMBOLS, "all": FALLBACK_SYMBOLS, "digits": {}, "descriptions": {}}
    snap = _symbols(account.id, creds["login"], creds["server"], bool(creds["password"]))
    if not snap or not snap.get("all"):
        return {"visible": FALLBACK_SYMBOLS, "all": FALLBACK_SYMBOLS, "digits": {}, "descriptions": {}}
    return snap


def symbol_picker(account: Account, key: str, default: Optional[str] = None,
                  label: str = "Symbol") -> str:
    """Searchable symbol selectbox: Market Watch symbols first, then the rest"""
    snap = symbol_list(account)
    visible = snap["visible"] or snap["all"]
    options: List[str] = visible + [s for s in snap["all"] if s not in set(visible)]
    preferred = default or st.session_state.get(key) or st.session_state.get("last_symbol")
    if preferred not in options:
        preferred = next((s for s in ("GOLD", "XAUUSD", "EURUSD") if s in options), options[0])
    descriptions = snap.get("descriptions", {})
    # If the value was set through session state (e.g. "Send to Execution"),
    # let that drive the widget; passing an index too would trigger a warning.
    kwargs = {} if st.session_state.get(key) in options else {"index": options.index(preferred)}
    if key in st.session_state and st.session_state[key] not in options:
        del st.session_state[key]
    symbol = st.selectbox(
        label, options, key=key,
        format_func=lambda s: f"{s} · {descriptions[s]}" if descriptions.get(s) else s,
        help="Type to search. Market Watch symbols are listed first.",
        **kwargs,
    )
    st.session_state.last_symbol = symbol
    return symbol


def send_to_execution(symbol: str, side: str, plan: Optional[Dict[str, float]] = None) -> None:
    """Callback: prefill the Execution page with a trade idea and switch to it"""
    st.session_state.exec_prefill = {
        "symbol": symbol,
        "side": side,
        "sl": plan["stop_loss"] if plan else None,
        "tp": plan["take_profit"] if plan else None,
    }
    st.session_state.navigation = "⚡ Execution"


def price_format(account: Account, symbol: str) -> str:
    digits = symbol_list(account).get("digits", {}).get(symbol, 5)
    return f"%.{digits}f"
