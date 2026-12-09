"""
Sidebar MT5 watcher - shows which account MT5 is logged into and offers to add
it to the journal in one click when it isn't there yet.
"""
import streamlit as st

from core.account import AccountRepository
from core.mt5_discovery import DetectedAccount, find_running_terminals, read_terminal_account
from utils.logging import setup_logging

logger = setup_logging(__name__)

WATCH_TTL_SECONDS = 60


@st.cache_data(ttl=WATCH_TTL_SECONDS, show_spinner=False)
def _watch_running_accounts() -> list:
    """Accounts in running terminals (only attaches to terminals already open)"""
    accounts = []
    for path in find_running_terminals():
        detected = read_terminal_account(path)
        if detected:
            accounts.append(detected)
    return accounts


def clear_mt5_watch() -> None:
    """Forget the cached sidebar check so the next run looks again"""
    _watch_running_accounts.clear()


def _render_new_account(detected: DetectedAccount) -> None:
    st.warning(
        f"🆕 MT5 is logged into **{detected.login}** ({detected.broker_id}, {detected.mode_label.lower()}), "
        "which isn't in your journal.",
    )
    if st.button("➕ Add it (imports 90 days)", key=f"watch_add_{detected.login}", width="stretch"):
        from services.account_service import AccountService
        with st.spinner("Adding account..."):
            account, _, imported = AccountService.link_detected_account(detected, import_days=90)
        clear_mt5_watch()
        if account:
            st.session_state.quick_connect_flash = (
                f"Account **{account.account_number}** added · {imported} trade(s) imported"
            )
            st.session_state.quick_connect_celebrate = True
            st.rerun()
        else:
            st.error("Couldn't add the account. Check the logs.")


def render_mt5_watcher() -> None:
    """Small MT5 status block for the sidebar"""
    try:
        detected_accounts = _watch_running_accounts()
    except Exception as e:
        logger.error(f"MT5 watcher failed: {e}")
        detected_accounts = []

    header, refresh = st.columns([4, 1])
    header.markdown("**MT5 link**")
    if refresh.button("↻", key="mt5_watch_refresh", help="Check MT5 again"):
        clear_mt5_watch()
        st.rerun()

    if not detected_accounts:
        st.caption("⚪ MT5 isn't running. Open it and your account appears here.")
        return

    for detected in detected_accounts:
        if AccountRepository.get_by_login(detected.login):
            dot = "🟢" if detected.connected else "🟠"
            st.caption(f"{dot} {detected.login} · {detected.broker_id} · {detected.mode_label.lower()}")
        else:
            _render_new_account(detected)
