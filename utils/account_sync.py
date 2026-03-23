"""
Account sync utilities - Handle balance/equity syncing from MT5
"""
import streamlit as st
from typing import Optional, Tuple
from core.mt5_client import mt5_client
from core.account import AccountRepository
from utils.logging import setup_logging

logger = setup_logging(__name__)

class AccountSyncManager:
    """Manages account synchronization with MT5"""
    
    @staticmethod
    def get_credentials_from_user() -> Optional[dict]:
        """Prompt user for MT5 credentials"""
        st.info("📝 Enter your MT5 credentials to sync account balance")
        
        col1, col2 = st.columns(2)
        with col1:
            login = st.number_input("MT5 Login", value=0, min_value=1)
        with col2:
            password = st.text_input("MT5 Password", type="password")
        
        server = st.text_input("MT5 Server")
        
        if login and password and server:
            return {
                'login': login,
                'password': password,
                'server': server
            }
        return None
    
    @staticmethod
    def sync_account_balance(account_id: int, login: int, password: str, 
                            server: str) -> Tuple[bool, str]:
        """
        Sync account balance and equity from MT5
        
        Args:
            account_id: Database account ID
            login: MT5 login
            password: MT5 password
            server: MT5 server
        
        Returns:
            Tuple of (success: bool, message: str)
        """
        try:
            # Get account from database
            account = AccountRepository.get_by_id(account_id)
            if not account:
                return False, "Account not found in database"
            
            # Connect to MT5
            if not mt5_client.initialize(login, password, server):
                logger.error(f"MT5 initialization failed for account {account_id}")
                return False, "Failed to connect to MT5. Check your credentials."
            
            try:
                # Get account info from MT5
                account_info = mt5_client.get_account_info()
                if not account_info:
                    logger.error(f"Failed to get account info for {account_id}")
                    return False, "Failed to retrieve account information from MT5"
                
                # Update account data
                account.balance = account_info.get("balance", account.balance)
                account.equity = account_info.get("equity", account.equity)
                account.margin = account_info.get("margin", account.margin)
                account.margin_free = account_info.get("margin_free", account.margin_free)
                account.leverage = account_info.get("leverage", account.leverage)
                
                # Save to database
                if account.update():
                    logger.info(f"Account {account.account_number} synced successfully")
                    return True, f"✅ Sync successful\nBalance: ${account.balance:,.2f}\nEquity: ${account.equity:,.2f}"
                else:
                    logger.error(f"Failed to update account {account_id} in database")
                    return False, "Failed to save account data to database"
            
            finally:
                mt5_client.shutdown()
        
        except Exception as e:
            logger.error(f"Account sync exception: {e}")
            return False, f"Sync error: {str(e)}"
    
    @staticmethod
    def validate_connection(login: int, password: str, server: str) -> Tuple[bool, str]:
        """
        Test MT5 connection without syncing
        
        Args:
            login: MT5 login
            password: MT5 password
            server: MT5 server
        
        Returns:
            Tuple of (connected: bool, message: str)
        """
        try:
            if not mt5_client.initialize(login, password, server):
                logger.warning(f"Connection test failed for login {login}")
                return False, "❌ Connection failed. Check credentials and server."
            
            try:
                account_info = mt5_client.get_account_info()
                if account_info:
                    msg = f"""
✅ Connection successful!
Account: {account_info.get('login')}
Server: {account_info.get('server')}
Balance: ${account_info.get('balance', 0):,.2f}
Equity: ${account_info.get('equity', 0):,.2f}
                    """
                    logger.info(f"Connection test passed for login {login}")
                    return True, msg
                else:
                    logger.warning(f"No account info for login {login}")
                    return False, "⚠️ Connected but couldn't retrieve account info"
            
            finally:
                mt5_client.shutdown()
        
        except Exception as e:
            logger.error(f"Connection test exception: {e}")
            return False, f"❌ Error: {str(e)}"

def sync_account_in_streamlit(account_id: int, account_name: str) -> bool:
    """
    Helper to sync account in Streamlit UI
    
    Args:
        account_id: Database account ID
        account_name: Display name for error messages
    
    Returns:
        Success status
    """
    st.write("### Enter Credentials to Sync")
    
    col1, col2 = st.columns(2)
    with col1:
        login = st.number_input("MT5 Login", value=0, min_value=1, key=f"sync_login_{account_id}")
        server = st.text_input("MT5 Server", key=f"sync_server_{account_id}")
    
    with col2:
        password = st.text_input("MT5 Password", type="password", key=f"sync_pass_{account_id}")
        st.write("")  # Spacing
    
    if st.button("🔄 Sync Now", key=f"sync_btn_{account_id}"):
        if not login or not password or not server:
            st.error("❌ Please fill in all fields")
            return False
        
        with st.spinner("Syncing..."):
            success, message = AccountSyncManager.sync_account_balance(
                account_id, login, password, server
            )
            
            if success:
                st.success(message)
                return True
            else:
                st.error(message)
                return False
    
    return False

def test_connection_in_streamlit() -> bool:
    """
    Helper to test MT5 connection in Streamlit UI
    
    Returns:
        Success status
    """
    st.write("### Test MT5 Connection")
    
    col1, col2 = st.columns(2)
    with col1:
        login = st.number_input("MT5 Login", value=0, min_value=1)
        password = st.text_input("MT5 Password", type="password")
    
    with col2:
        server = st.text_input("MT5 Server", placeholder="e.g., XTBGlobal-Demo")
        st.write("")  # Spacing
    
    if st.button("🔐 Test Connection"):
        if not login or not password or not server:
            st.error("❌ Please fill in all fields")
            return False
        
        with st.spinner("Testing connection..."):
            success, message = AccountSyncManager.validate_connection(login, password, server)
            
            if success:
                st.success(message)
                return True
            else:
                st.error(message)
                return False
    
    return False
