"""
Admin - System reset and maintenance
"""
import streamlit as st
import shutil
from pathlib import Path
from database.db import db_manager
from utils.logging import setup_logging

logger = setup_logging(__name__)


def clear_database():
    """Clear all database tables"""
    try:
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            
            # Get all tables
            cursor.execute("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
            """)
            tables = cursor.fetchall()
            
            # Clear each table
            for (table_name,) in tables:
                try:
                    cursor.execute(f"DELETE FROM {table_name}")
                    logger.info(f"Cleared table: {table_name}")
                except Exception as e:
                    logger.warning(f"Could not clear table {table_name}: {e}")
        
        logger.info("Database cleared successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to clear database: {e}")
        return False


def clear_streamlit_cache():
    """Clear Streamlit session state and cache"""
    try:
        # Clear session state
        st.session_state.clear()
        logger.info("Session state cleared")
        return True
    except Exception as e:
        logger.error(f"Failed to clear session state: {e}")
        return False


def clear_logs():
    """Clear all log files"""
    try:
        logs_dir = Path("logs")
        if logs_dir.exists():
            for log_file in logs_dir.glob("*.log"):
                try:
                    log_file.unlink()
                    logger.info(f"Cleared log: {log_file.name}")
                except Exception as e:
                    logger.warning(f"Could not clear log {log_file.name}: {e}")
        
        logger.info("Logs cleared")
        return True
    except Exception as e:
        logger.error(f"Failed to clear logs: {e}")
        return False


def render_admin_page():
    """Render admin panel"""
    st.set_page_config(page_title="Admin", page_icon="⚙️")
    
    st.title("⚙️ Admin Panel")
    st.divider()
    
    # Info section
    st.subheader("🔧 System Maintenance")
    st.info(
        """
        Use these tools to reset and maintain the application.
        Be careful - these operations cannot be undone!
        """
    )
    
    st.divider()
    
    # Reset Options
    st.subheader("🔄 Reset Options")
    
    reset_type = st.radio(
        "Select what to reset",
        options=[
            "🗑️ Clear Database Only",
            "🧹 Clear Cache & Session Only",
            "📋 Clear Logs Only",
            "🔥 FULL SYSTEM RESET (Everything)"
        ],
        key="admin_reset_type"
    )
    
    st.divider()
    
    # Summary before reset
    st.subheader("📊 What will be reset:")
    
    if "Database" in reset_type:
        st.write("""
        **Database Tables:**
        - Accounts (all connected accounts)
        - Trades (all trade history)
        - Orders (all orders)
        - Signals (all signals)
        - Indicator Cache
        """)
    
    if "Cache" in reset_type:
        st.write("""
        **Streamlit Cache:**
        - Session state
        - All cached data
        """)
    
    if "Logs" in reset_type:
        st.write("""
        **Log Files:**
        - All .log files in logs/ directory
        """)
    
    st.divider()
    
    # Confirmation
    col1, col2 = st.columns(2)
    
    with col1:
        proceed = st.button(
            "⚠️ Proceed with Reset",
            type="secondary",
            key="admin_proceed_reset"
        )
    
    with col2:
        st.button("❌ Cancel", key="admin_cancel_reset")
    
    if proceed:
        # Double confirmation
        st.warning("⚠️ This will permanently delete data. Are you absolutely sure?")
        
        col1, col2 = st.columns(2)
        with col1:
            confirm = st.button(
                "✅ YES, Reset Everything",
                type="primary",
                key="admin_confirm_reset"
            )
        
        with col2:
            cancel = st.button("❌ NO, Cancel", key="admin_cancel_confirm")
        
        if confirm:
            # Perform reset
            with st.spinner("🔄 Resetting system..."):
                results = {
                    "database": False,
                    "cache": False,
                    "logs": False
                }
                
                if "Database" in reset_type:
                    results["database"] = clear_database()
                
                if "Cache" in reset_type:
                    results["cache"] = clear_streamlit_cache()
                
                if "Logs" in reset_type:
                    results["logs"] = clear_logs()
            
            # Show results
            st.divider()
            st.subheader("✅ Reset Complete")
            
            success_count = sum(1 for v in results.values() if v)
            st.success(f"Successfully reset {success_count} components")
            
            if results.get("database"):
                st.write("✅ Database cleared")
            if results.get("cache"):
                st.write("✅ Cache cleared")
            if results.get("logs"):
                st.write("✅ Logs cleared")
            
            st.info("🔄 The page will refresh shortly. Please restart the app.")
            
            # Redirect after a moment
            import time
            time.sleep(2)
            st.rerun()


if __name__ == "__main__":
    render_admin_page()
