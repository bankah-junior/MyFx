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

        from ui.components.mt5_watcher import render_mt5_watcher
        render_mt5_watcher()

        st.divider()

        # About
        st.markdown("**Version**: 1.0.0")
        st.markdown("**Status**: Beta")
    
    return page

# Main app
def main():
    """Main application entry point"""
    page = setup_navigation()
    
    if page == "🏠 Dashboard":
        from ui.pages.dashboard import main as dashboard_main
        dashboard_main()
    
    elif page == "💼 Accounts":
        from ui.pages.accounts import main as accounts_main
        accounts_main()
    
    elif page == "📊 Trades":
        from ui.pages.trades import main as trades_main
        trades_main()
    
    elif page == "📈 Analysis":
        from ui.pages.analysis import main as analysis_main
        analysis_main()
    
    elif page == "🎯 Signals":
        from ui.pages.signals import main as signals_main
        signals_main()
    
    elif page == "⚡ Execution":
        from ui.pages.execution import main as execution_main
        execution_main()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error(f"Application error: {e}")
        st.error(f"An error occurred: {e}")
