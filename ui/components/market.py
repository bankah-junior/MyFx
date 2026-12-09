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


def short_label(account: Account) -> str:
    """Compact name for chart legends and table columns"""
    company = (account.company or account.broker_id or "").split(" ")[0]
    return f"{company} {account.account_number}".strip()


def account_color(account_id: int) -> str:
    """Fixed colour per account (by its position among all accounts, never by rank)"""
    from ui.components import viz
    ids = sorted(a.id for a in AccountRepository.get_all())
    index = ids.index(account_id) if account_id in ids else len(ids)
    return viz.SERIES[index % len(viz.SERIES)]


def accounts_picker(key: str, label: str = "Accounts", help: Optional[str] = None) -> List[Account]:
    """Multi-account selector; remembers the choice across pages"""
    accounts = AccountRepository.get_all()
    if not accounts:
        st.warning("⚠️ No accounts connected. Add one from 💼 Accounts → Quick Connect.")
        return []
    by_id = {a.id: a for a in accounts}
    if key in st.session_state:
        st.session_state[key] = [i for i in st.session_state[key] if i in by_id]
        kwargs = {}
    else:
        remembered = [i for i in st.session_state.get("active_account_ids", []) if i in by_id]
        kwargs = {"default": remembered or list(by_id)}
    chosen = st.multiselect(label, list(by_id), format_func=lambda i: account_label(by_id[i]), key=key,
                            placeholder="Choose one or more accounts",
                            help=help or "Pick one account for its full view, or several to compare them", **kwargs)
    st.session_state.active_account_ids = chosen
    if chosen:
        st.session_state.active_account_id = chosen[0]
    return [by_id[i] for i in chosen]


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


SYMBOL_ALIASES = [
    {"GOLD", "XAUUSD"},
    {"SILVER", "XAGUSD"},
    {"US30", "DJ30", "WS30", "DOW30", "US30CASH"},
    {"NAS100", "US100", "USTEC", "NDX100", "US100CASH"},
    {"SPX500", "US500", "SP500", "US500CASH"},
    {"GER40", "DE40", "GER30", "DAX40"},
    {"UK100", "FTSE100"},
    {"USOIL", "WTI", "XTIUSD", "OILCASH"},
    {"UKOIL", "BRENT", "XBRUSD"},
]


def _core(name: str) -> str:
    return "".join(ch for ch in name.upper() if ch.isalnum())


def resolve_symbol(account: Account, symbol: str) -> Optional[str]:
    """
    The same instrument under this account's broker naming: exact match,
    then known aliases (GOLD = XAUUSD …), then broker suffixes (EURUSD.m, EURUSDm).
    """
    available = symbol_list(account)["all"]
    if symbol in available:
        return symbol
    wanted = {_core(symbol)}
    for group in SYMBOL_ALIASES:
        if wanted & group:
            wanted |= group
    by_core = {}
    for name in available:
        by_core.setdefault(_core(name), name)
    for core in wanted:
        if core in by_core:
            return by_core[core]
    # Broker decorations: EURUSDm, EURUSD.pro, EURUSD-ECN, EURUSD#, mEURUSD.
    # The extra part must be a separator or lower-case, so GOLDEUR never passes for GOLD.
    def decorated(name: str, base: str) -> bool:
        upper = name.upper()
        if upper.startswith(base):
            rest = name[len(base):]
            return bool(rest) and len(rest) <= 5 and (rest[0] in ".#-_+!" or rest.islower())
        if upper.endswith(base):
            head = name[:-len(base)]
            return len(head) <= 2 and (head.islower() or head[-1] in ".#-_")
        return False

    candidates = [name for name in available if any(decorated(name, w) for w in wanted)]
    return min(candidates, key=len) if candidates else None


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
