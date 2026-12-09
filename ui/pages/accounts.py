"""
Account Management page - one-click MT5 detection, plus manual entry, sync and stats
"""
import streamlit as st
from datetime import datetime
from services.account_service import AccountService
from services.trade_service import TradeService
from core.account import AccountRepository
from core.mt5_discovery import scan_terminals, launch_terminal, terminal_label, DetectedAccount
from ui.components.mt5_watcher import clear_mt5_watch
from utils.logging import setup_logging

logger = setup_logging(__name__)

MODE_BADGE = {
    "DEMO": ("Demo", "blue"),
    "CONTEST": ("Contest", "violet"),
    "REAL": ("Live", "red"),
}

HISTORY_OPTIONS = {"Don't import": 0, "30 days": 30, "90 days": 90, "6 months": 180, "1 year": 365}


def _compact(value: float) -> str:
    """Short money figure for narrow cards: 330,687.92 -> 330.7K"""
    for threshold, divisor, suffix in ((1e9, 1e9, "B"), (1e6, 1e6, "M"), (1e4, 1e3, "K")):
        if abs(value) >= threshold:
            return f"{value / divisor:,.1f}{suffix}"
    return f"{value:,.2f}"


def _mode_badge(mode_label: str) -> None:
    label, color = MODE_BADGE.get(mode_label, (mode_label or "Unknown", "gray"))
    st.badge(label, color=color)


def _run_scan() -> None:
    with st.spinner("🔍 Looking for running MT5 terminals..."):
        st.session_state.mt5_scan = scan_terminals()
        st.session_state.mt5_scan_time = datetime.now()
    clear_mt5_watch()


# =========================
# QUICK CONNECT
# =========================
def render_detected_account(detected: DetectedAccount, import_days: int) -> None:
    """Card for one account found in a running terminal"""
    existing = AccountRepository.get_by_login(detected.login)

    with st.container(border=True):
        head, badge = st.columns([5, 1])
        with head:
            st.markdown(f"#### 🏦 {detected.company or detected.terminal_name}")
            st.caption(
                f"{detected.name} · Login **{detected.login}** · {detected.server} · "
                f"{'🟢 connected' if detected.connected else '🔴 terminal offline'}"
            )
        with badge:
            _mode_badge(detected.mode_label)

        m1, m2, m3 = st.columns(3)
        m1.metric(f"Balance ({detected.currency})", _compact(detected.balance), help=f"{detected.balance:,.2f}")
        m2.metric("Equity", _compact(detected.equity), help=f"{detected.equity:,.2f}")
        m3.metric("Leverage", f"1:{detected.leverage}")

        if detected.is_real:
            st.warning("Live account: orders placed from this app use real money.", icon="⚠️")

        key = f"{detected.login}_{abs(hash(detected.terminal_path))}"
        if existing and existing.is_terminal_linked:
            st.success(f"In your journal and linked to **{detected.terminal_name}**.", icon="✅")
            label, help_text = "🔄 Refresh balance & sync trades", "Update balance and pull new trades"
        elif existing:
            st.info(
                "Already in your journal. Link it to this terminal so it never asks for a password again.",
                icon="🔗",
            )
            label, help_text = "🔗 Link to terminal & sync", "Remember this terminal for passwordless access"
        else:
            label, help_text = "➕ Add to journal", "Save this account; no password needed"

        if st.button(label, key=f"link_{key}", type="primary", help=help_text, width="stretch"):
            with st.spinner("Saving account" + (" and importing trades..." if import_days else "...")):
                account, created, imported = AccountService.link_detected_account(detected, import_days)
            if not account:
                st.error("Could not save this account. Check the logs for details.")
                return
            clear_mt5_watch()
            parts = [f"Account **{account.account_number}** {'added' if created else 'updated'}"]
            if import_days:
                parts.append(f"{imported} new trade(s) imported from the last {import_days} days")
            st.session_state.quick_connect_flash = " · ".join(parts)
            st.session_state.quick_connect_celebrate = created
            st.rerun()


def render_quick_connect() -> None:
    """One-click account detection from running MT5 terminals"""
    st.subheader("⚡ Quick Connect")
    st.caption(
        "Open MetaTrader 5, log into your account, and it shows up here. "
        "No typing, and no password is stored: the app reuses the login MT5 already remembers."
    )

    flash = st.session_state.pop("quick_connect_flash", None)
    if flash:
        st.success(flash, icon="🎉")
        if st.session_state.pop("quick_connect_celebrate", False):
            st.balloons()

    c1, c2, c3 = st.columns([2, 2, 2], vertical_alignment="bottom")
    with c1:
        detect = st.button("🔍 Detect from MT5", type="primary", width="stretch")
    with c2:
        history_choice = st.selectbox(
            "Trade history to import",
            options=list(HISTORY_OPTIONS.keys()),
            index=2,
            help="Trade history to pull in when you add or refresh an account",
        )
    # Detect automatically the first time the page opens, and whenever asked
    if detect or "mt5_scan" not in st.session_state:
        _run_scan()

    with c3:
        st.caption(f"Last checked {st.session_state.mt5_scan_time.strftime('%H:%M:%S')}")

    scan = st.session_state.mt5_scan
    import_days = HISTORY_OPTIONS[history_choice]

    if scan.accounts:
        for detected in scan.accounts:
            render_detected_account(detected, import_days)

    for path in scan.unreadable:
        st.info(
            f"**{terminal_label(path)}** is running but no account is logged in. "
            "Log in inside MT5, then click Detect.",
            icon="🔑",
        )

    if scan.not_running:
        with st.container(border=True):
            st.markdown("**Installed terminals that aren't open**")
            st.caption("Open one, log in, then click Detect.")
            cols = st.columns(min(len(scan.not_running), 3))
            for i, path in enumerate(scan.not_running):
                with cols[i % len(cols)]:
                    if st.button(f"🚀 Open {terminal_label(path)}", key=f"launch_{i}", width="stretch"):
                        if launch_terminal(path):
                            st.toast(f"Opening {terminal_label(path)}. Log in, then click Detect.", icon="🚀")
                        else:
                            st.error(f"Couldn't start {terminal_label(path)}.")

    if not scan.accounts and not scan.unreadable and not scan.not_running:
        st.warning(
            "No MetaTrader 5 terminal found on this computer. Install MT5 from your broker, "
            "log in, then click Detect, or use manual entry below.",
            icon="🔎",
        )

    with st.expander("✍️ Manual entry (advanced)"):
        render_add_account_form()


def render_add_account_form():
    """Manual account entry, for terminals the detector can't see"""
    st.caption(
        "Only needed if detection can't see your terminal. "
        "Leave the password blank if MT5 already saved it."
    )

    with st.form("add_account_form"):
        col1, col2 = st.columns(2)

        with col1:
            broker_id = st.text_input("Broker", value="", placeholder="e.g., XM, XTB, Pepperstone")
            login = st.number_input("MT5 Login", value=None, min_value=1, step=1, placeholder="e.g., 12345678")

        with col2:
            server = st.text_input("MT5 Server", placeholder="e.g., XMGlobal-MT5 7")
            password = st.text_input(
                "MT5 Password (optional)",
                type="password",
                placeholder="Blank = use password saved in MT5",
            )

        save_credentials = st.checkbox(
            "💾 Save password (encrypted) for later use",
            value=False,
            help="Only applies if you typed a password",
        )

        submitted = st.form_submit_button("🔐 Connect Account", type="primary", width='stretch')

        if submitted:
            if not login or not server:
                st.error("❌ Login and server are required")
                return False

            with st.spinner("🔍 Connecting to MT5..."):
                try:
                    account = AccountService.add_account(
                        broker_id=broker_id or server.split("-")[0],
                        account_number=str(int(login)),
                        server=server,
                        login=int(login),
                        password=password or None,
                        save_credentials=save_credentials
                    )

                    if account:
                        st.success(f"✅ Account {account.account_number} connected!")
                        clear_mt5_watch()
                        logger.info(f"Account {account.account_number} added manually")
                        return True
                    st.error(
                        "❌ Couldn't connect. Check login and server. If you left the password "
                        "blank, log into this account in MT5 once with 'Save password' ticked."
                    )
                    return False

                except Exception as e:
                    st.error(f"❌ Connection error: {str(e)}")
                    logger.error(f"Account connection exception: {e}")
                    return False

    return False


# =========================
# CONNECTED ACCOUNTS
# =========================
def render_connected_accounts():
    """Display and manage connected accounts"""
    st.subheader("💼 Connected Accounts")

    accounts = AccountRepository.get_all()

    if not accounts:
        st.info("📝 No accounts yet. Use **Quick Connect** to add one in a click.")
        return

    for account in accounts:
        mode = f" · {account.mode_label}" if account.mode_label else ""
        with st.expander(
            f"**{account.account_number}** · {account.company or account.broker_id}{mode} · "
            f"{account.balance:,.2f} {account.currency or ''}",
            expanded=False
        ):
            col1, col2, col3 = st.columns([2, 1, 1])

            with col1:
                if account.account_name:
                    st.write(f"**Name**: {account.account_name}")
                st.write(f"**Broker**: {account.company or account.broker_id}")
                st.write(f"**Server**: {account.server}")
                st.write(f"**Status**: {account.status.upper()}")
                st.write(f"**Leverage**: 1:{account.leverage}")
                if account.is_terminal_linked:
                    st.write(f"**Access**: 🔗 Linked to MT5 terminal (no password needed)")
                elif account.password_encrypted:
                    st.write("**Access**: 🔐 Saved encrypted password")
                else:
                    st.write("**Access**: Uses MT5's saved login")

                if account.last_sync:
                    last_sync = datetime.fromisoformat(account.last_sync) if isinstance(account.last_sync, str) else account.last_sync
                    st.write(f"**Last Sync**: {last_sync.strftime('%Y-%m-%d %H:%M:%S')}")

            with col2:
                st.metric("Balance", f"{account.balance:,.2f}")
                st.metric("Equity", f"{account.equity:,.2f}")

            with col3:
                st.metric("Margin", f"{account.margin:,.2f}")
                margin_pct = (account.margin / account.equity * 100) if account.equity > 0 else 0
                st.metric("Used %", f"{margin_pct:.1f}%")

            st.divider()

            col_sync, col_toggle, col_remove = st.columns(3)

            with col_sync:
                if st.button("🔄 Sync Balance", key=f"sync_{account.id}"):
                    with st.spinner("Syncing balance..."):
                        if AccountService.refresh_balance(account.id):
                            st.toast("Balance updated", icon="✅")
                            st.rerun()
                        else:
                            st.error(
                                "Couldn't reach this account. Make sure its MT5 terminal is open and logged in."
                            )

            with col_toggle:
                new_status = "active" if account.status == "inactive" else "inactive"
                if st.button(
                    f"{'✅ Deactivate' if account.status == 'active' else '❌ Activate'}",
                    key=f"toggle_{account.id}"
                ):
                    AccountService.update_account_status(account.id, new_status)
                    st.success(f"Account set to {new_status}")
                    st.session_state.refresh_accounts = True
                    st.rerun()

            with col_remove:
                if st.button("🗑️ Remove", key=f"remove_{account.id}"):
                    if AccountService.remove_account(account.id):
                        st.success("Account removed")
                        clear_mt5_watch()
                        st.session_state.refresh_accounts = True
                        st.rerun()
                    else:
                        st.error("Failed to remove account")


# =========================
# SYNC TRADES
# =========================
def _sync_one(account, days_back: int, password_override: str = "") -> int:
    creds = AccountService.get_credentials(account.id)
    if not creds:
        raise RuntimeError("no MT5 login on record; re-add it with Quick Connect")
    return TradeService.sync_trades(
        account_id=account.id,
        login=creds["login"],
        password=password_override or creds["password"],
        server=creds["server"],
        days_back=days_back,
    )


def render_sync_trades_section():
    """Sync trade history from MT5 using each account's saved login"""
    st.subheader("🔄 Sync Trade History")

    accounts = AccountRepository.get_all()

    if not accounts:
        st.info("📝 No accounts yet. Use **Quick Connect** to add one in a click.")
        return

    days_back = st.slider(
        "Days of History", min_value=7, max_value=365, value=90, step=7,
        help="How many days of trade history to fetch"
    )

    col_one, col_all = st.columns(2)

    with col_one:
        account_options = {f"{a.account_number} · {a.company or a.broker_id}": a for a in accounts}
        selected_label = st.selectbox(
            "Account", options=list(account_options.keys()), key="sync_account_selector"
        )
        selected_account = account_options[selected_label]

        with st.expander("🔑 Use a different password (rarely needed)"):
            password_override = st.text_input(
                "MT5 Password", type="password", key="sync_password",
                help="Only if MT5 hasn't saved this account's password",
            )

        if st.button("🔄 Sync This Account", type="primary", width="stretch"):
            with st.spinner(f"Syncing {selected_account.account_number}..."):
                try:
                    count = _sync_one(selected_account, days_back, password_override)
                    if count > 0:
                        st.success(f"✅ Synced {count} new trades. See them on the **Trades** page.")
                    else:
                        st.info("ℹ️ No new trades found. If you expected some, check that the "
                                "account's MT5 terminal is open and logged in.")
                except Exception as e:
                    st.error(f"❌ Sync failed: {e}")
                    logger.error(f"Trade sync exception: {e}")

    with col_all:
        active = [a for a in accounts if a.status == "active"]
        st.write(f"**All active accounts** ({len(active)})")
        st.caption("Pull new trades and balances for every active account in one go.")
        if st.button("⚡ Sync Everything", width="stretch", disabled=not active):
            progress = st.progress(0.0)
            for i, account in enumerate(active, start=1):
                try:
                    count = _sync_one(account, days_back)
                    AccountService.refresh_balance(account.id)
                    st.write(f"✅ {account.account_number}: {count} new trade(s)")
                except Exception as e:
                    st.write(f"❌ {account.account_number}: {e}")
                progress.progress(i / len(active))


# =========================
# STATISTICS
# =========================
def render_account_statistics():
    """Display statistics across all accounts"""
    st.subheader("📊 All Accounts Summary")

    accounts = AccountRepository.get_all()

    if not accounts:
        return

    total_balance = sum(a.balance for a in accounts)
    total_equity = sum(a.equity for a in accounts)
    total_margin = sum(a.margin for a in accounts)
    total_profit = total_equity - total_balance

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Total Accounts", len(accounts), help="Number of connected accounts")

    with col2:
        st.metric("Total Balance", f"${total_balance:,.2f}", help="Sum of all account balances")

    with col3:
        st.metric(
            "Total Equity",
            f"${total_equity:,.2f}",
            delta=f"${total_profit:,.2f}",
            delta_color="normal" if total_profit >= 0 else "inverse",
            help="Sum of all account equities"
        )

    with col4:
        st.metric("Total Margin", f"${total_margin:,.2f}", help="Total margin used across accounts")


def main():
    """Account Management page"""
    st.title("💼 Account Management")

    if "refresh_accounts" not in st.session_state:
        st.session_state.refresh_accounts = False

    tab1, tab2, tab3, tab4 = st.tabs(["⚡ Quick Connect", "View Accounts", "Sync Trades", "Statistics"])

    with tab1:
        render_quick_connect()

    with tab2:
        render_connected_accounts()

    with tab3:
        render_sync_trades_section()

    with tab4:
        render_account_statistics()

if __name__ == "__main__":
    main()
