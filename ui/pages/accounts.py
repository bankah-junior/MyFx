"""
Account Management page - Add, remove, sync, and manage MT5 accounts
"""
import streamlit as st
from datetime import datetime
from services.account_service import AccountService
from core.account import AccountRepository
from utils.logging import setup_logging

logger = setup_logging(__name__)

def render_add_account_form():
    """Render form to add new MT5 account"""
    st.subheader("➕ Connect New MT5 Account")
    
    with st.form("add_account_form"):
        col1, col2 = st.columns(2)
        
        with col1:
            broker_id = st.text_input(
                "Broker ID",
                value="XTB",
                placeholder="e.g., XTB, Pepperstone, FXCM",
                help="Your broker identifier"
            )
            
            account_number = st.text_input(
                "MT5 Account Number",
                placeholder="e.g., 123456789",
                help="Your 9-digit MT5 account number"
            )
            
            server = st.text_input(
                "MT5 Server",
                value="XTBGlobal-Demo",
                placeholder="e.g., XTBGlobal-Demo, XTBGlobal-Real",
                help="MT5 server address (check in MT5 terminal)"
            )
        
        with col2:
            login = st.number_input(
                "MT5 Login",
                value=1,
                min_value=1,
                help="Your MT5 login number"
            )
            
            password = st.text_input(
                "MT5 Password",
                type="password",
                placeholder="Enter your MT5 password",
                help="Your MT5 account password"
            )
            
            # Add spacing
            st.write("")
        
        # Form submit button
        submitted = st.form_submit_button(
            "🔐 Connect Account",
            type="primary",
            use_container_width=True
        )
        
        if submitted:
            # Validate inputs
            if not account_number or not str(login) or not password:
                st.error("❌ Please fill in all required fields")
                return False
            
            if not account_number.isdigit():
                st.error("❌ Account number must be numeric")
                return False
            
            if len(account_number) < 5:
                st.error("❌ Account number should be at least 5 digits")
                return False
            
            # Show progress
            with st.spinner("🔍 Connecting to MT5..."):
                try:
                    # Add account
                    account = AccountService.add_account(
                        broker_id=broker_id,
                        account_number=account_number,
                        server=server,
                        login=int(login),
                        password=password
                    )
                    
                    if account:
                        st.success(f"✅ Account {account_number} connected successfully!")
                        st.balloons()
                        logger.info(f"Account {account_number} added successfully")
                        
                        # Display account details
                        st.json({
                            "Account Number": account.account_number,
                            "Broker": account.broker_id,
                            "Server": account.server,
                            "Status": account.status,
                            "Balance": f"${account.balance:,.2f}",
                            "Equity": f"${account.equity:,.2f}",
                            "Leverage": f"1:{account.leverage}",
                        })
                        
                        # Force refresh
                        st.session_state.refresh_accounts = True
                        return True
                    else:
                        st.error("❌ Failed to connect to MT5. Check your credentials.")
                        logger.error("MT5 connection failed")
                        return False
                
                except Exception as e:
                    st.error(f"❌ Connection error: {str(e)}")
                    logger.error(f"Account connection exception: {e}")
                    return False
    
    return False

def render_connected_accounts():
    """Display and manage connected accounts"""
    st.subheader("💼 Connected Accounts")
    
    accounts = AccountRepository.get_all()
    
    if not accounts:
        st.info("📝 No accounts connected yet. Add your first account above!")
        return
    
    # Display accounts
    for account in accounts:
        with st.expander(
            f"**{account.account_number}** - {account.server} - ${account.balance:,.2f}",
            expanded=False
        ):
            col1, col2, col3 = st.columns([2, 1, 1])
            
            # Account details
            with col1:
                st.write(f"**Broker**: {account.broker_id}")
                st.write(f"**Server**: {account.server}")
                st.write(f"**Status**: {account.status.upper()}")
                st.write(f"**Leverage**: 1:{account.leverage}")
                
                if account.last_sync:
                    last_sync = datetime.fromisoformat(account.last_sync) if isinstance(account.last_sync, str) else account.last_sync
                    st.write(f"**Last Sync**: {last_sync.strftime('%Y-%m-%d %H:%M:%S')}")
            
            # Account metrics
            with col2:
                st.metric("Balance", f"${account.balance:,.2f}")
                st.metric("Equity", f"${account.equity:,.2f}")
            
            with col3:
                st.metric("Margin", f"${account.margin:,.2f}")
                margin_pct = (account.margin / account.equity * 100) if account.equity > 0 else 0
                st.metric("Used %", f"{margin_pct:.1f}%")
            
            st.divider()
            
            # Action buttons
            col_sync, col_toggle, col_remove = st.columns(3)
            
            with col_sync:
                if st.button("🔄 Sync Balance", key=f"sync_{account.id}"):
                    with st.spinner("Syncing balance..."):
                        try:
                            # Need to get credentials - will prompt user
                            st.info("⚠️ Sync requires MT5 credentials. Use 'Update Credentials' first.")
                        except Exception as e:
                            st.error(f"Sync failed: {str(e)}")
            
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
                        st.session_state.refresh_accounts = True
                        st.rerun()
                    else:
                        st.error("Failed to remove account")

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
        st.metric(
            "Total Accounts",
            len(accounts),
            help="Number of connected accounts"
        )
    
    with col2:
        st.metric(
            "Total Balance",
            f"${total_balance:,.2f}",
            help="Sum of all account balances"
        )
    
    with col3:
        st.metric(
            "Total Equity",
            f"${total_equity:,.2f}",
            delta=f"${total_profit:,.2f}",
            delta_color="normal" if total_profit >= 0 else "inverse",
            help="Sum of all account equities"
        )
    
    with col4:
        st.metric(
            "Total Margin",
            f"${total_margin:,.2f}",
            help="Total margin used across accounts"
        )

def main():
    """Account Management page"""
    st.title("💼 Account Management")
    
    # Initialize session state
    if "refresh_accounts" not in st.session_state:
        st.session_state.refresh_accounts = False
    
    # Tabs for organization
    tab1, tab2, tab3 = st.tabs(["Connect Account", "View Accounts", "Statistics"])
    
    with tab1:
        render_add_account_form()
    
    with tab2:
        render_connected_accounts()
    
    with tab3:
        render_account_statistics()

if __name__ == "__main__":
    main()
