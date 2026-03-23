"""
MT5 Trading Journal & Execution Platform - Main Streamlit Entry Point
"""
import streamlit as st
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import STREAMLIT_CONFIG
from database.db import db_manager
from utils.logging import setup_logging

logger = setup_logging(__name__)

# Page configuration
st.set_page_config(
    page_title="MT5 Trading Journal",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize database
@st.cache_resource
def init_db():
    """Initialize database schema"""
    db_manager.initialize_schema()
    return db_manager

db = init_db()

# Session state initialization
def init_session_state():
    """Initialize Streamlit session state"""
    if "selected_account_id" not in st.session_state:
        st.session_state.selected_account_id = None
    if "refresh_trades" not in st.session_state:
        st.session_state.refresh_trades = False
    if "refresh_accounts" not in st.session_state:
        st.session_state.refresh_accounts = False

init_session_state()

# Custom CSS
st.markdown("""
<style>
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .positive {
        color: #09ab3b;
    }
    .negative {
        color: #d62728;
    }
</style>
""", unsafe_allow_html=True)

# Navigation setup
def setup_navigation():
    """Setup sidebar navigation"""
    with st.sidebar:
        st.title("📈 MT5 Trading Platform")
        
        page = st.radio(
            "Navigation",
            options=[
                "🏠 Dashboard",
                "💼 Accounts",
                "📊 Trades",
                "📈 Analysis",
                "🎯 Signals",
                "⚡ Execution"
            ],
            key="navigation"
        )
        
        st.divider()
        
        # About
        st.markdown("**Version**: 1.0.0")
        st.markdown("**Status**: Beta")
    
    return page

# Main app
def main():
    """Main application entry point"""
    page = setup_navigation()
    
    # Placeholder pages - will be built in next phase
    if page == "🏠 Dashboard":
        st.title("Dashboard")
        st.info("Dashboard will be implemented in Phase 2")
        
        from services.account_service import AccountService
        accounts = AccountService.get_all_accounts()
        
        if accounts:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Total Accounts", len(accounts))
            with col2:
                total_balance = sum(a.balance for a in accounts)
                st.metric("Total Balance", f"${total_balance:,.2f}")
            with col3:
                total_equity = sum(a.equity for a in accounts)
                st.metric("Total Equity", f"${total_equity:,.2f}")
        else:
            st.warning("No accounts connected. Add an account to get started.")
    
    elif page == "💼 Accounts":
        st.title("Account Management")
        st.info("Account management will be fully implemented in Phase 1.5")
        
        with st.expander("➕ Add New Account", expanded=True):
            col1, col2 = st.columns(2)
            with col1:
                broker_id = st.text_input("Broker ID", value="XTB")
                account_number = st.text_input("MT5 Account Number")
            with col2:
                server = st.text_input("MT5 Server", value="XTBGlobal-Demo")
                login = st.number_input("MT5 Login", min_value=1)
            
            col3, col4 = st.columns(2)
            with col3:
                password = st.text_input("MT5 Password", type="password")
            with col4:
                st.write("")  # Spacing
            
            if st.button("Connect Account", type="primary"):
                st.info("Account connection will be implemented in Phase 1.5")
        
        st.subheader("Connected Accounts")
        from services.account_service import AccountService
        accounts = AccountService.get_all_accounts()
        
        if accounts:
            for account in accounts:
                col1, col2, col3 = st.columns([2, 1, 1])
                with col1:
                    st.write(f"**{account.account_number}** - {account.server}")
                with col2:
                    st.write(f"${account.balance:,.2f}")
                with col3:
                    if st.button("Remove", key=f"remove_{account.id}"):
                        st.info("Remove functionality coming soon")
        else:
            st.info("No accounts added yet. Add your first account above!")
    
    elif page == "📊 Trades":
        st.title("Trade History")
        st.info("Trade history and filtering will be implemented in Phase 2")
    
    elif page == "📈 Analysis":
        st.title("Technical Analysis")
        st.info("Technical analysis with indicators will be implemented in Phase 2")
    
    elif page == "🎯 Signals":
        st.title("Trading Signals")
        st.info("Signal generation will be implemented in Phase 2")
    
    elif page == "⚡ Execution":
        st.title("Order Execution")
        st.info("Order execution will be implemented in Phase 3")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error(f"Application error: {e}")
        st.error(f"An error occurred: {e}")
