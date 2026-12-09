"""
Order Execution page - Place and manage trades with risk management
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from execution.order_executor import OrderExecutor
from execution.risk_manager import RiskManager
from services.account_service import AccountService
from services.indicator_service import IndicatorService
from core.account import AccountRepository, Account
from utils.logging import setup_logging
from utils.encryption import CredentialManager

logger = setup_logging(__name__)

def get_current_price(symbol: str, login: Optional[int] = None, 
                      password: Optional[str] = None, server: Optional[str] = None) -> Optional[float]:
    """Get current price for symbol via MT5"""
    try:
        # Try to get recent candles to extract current price
        rates = IndicatorService.fetch_rates(symbol, "M1", 1, login, password, server)
        if rates and len(rates) > 0:
            return rates[0]['close']
    except Exception as e:
        logger.warning(f"Failed to fetch current price for {symbol}: {e}")
    return None

def render_order_form():
    """Render main order execution form"""
    st.subheader("📊 Place Order")
    
    # Get accounts
    accounts = AccountRepository.get_all()
    if not accounts:
        st.warning("⚠️ No accounts connected. Please add an account first.")
        return
    
    # Account selector
    account_options = {a.account_number: a for a in accounts}
    selected_account_num = st.selectbox(
        "Select Account",
        options=list(account_options.keys()),
        format_func=lambda x: f"{x} - {account_options[x].broker_id}",
        key="exec_account"
    )
    selected_account = account_options[selected_account_num]
    
    st.divider()
    
    # Account info display
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Balance", f"${selected_account.balance:,.2f}")
    with col2:
        st.metric("Equity", f"${selected_account.equity:,.2f}")
    with col3:
        st.metric("Leverage", f"{selected_account.leverage}:1")
    with col4:
        free_margin = selected_account.equity - selected_account.margin
        st.metric("Free Margin", f"${free_margin:,.2f}")
    
    st.divider()
    
    # Order parameters
    col1, col2, col3 = st.columns(3)
    
    with col1:
        symbol = st.text_input(
            "Symbol",
            value="EURUSD",
            placeholder="e.g., EURUSD, GBPUSD",
            key="exec_symbol"
        ).upper()
    
    with col2:
        order_type = st.radio(
            "Order Type",
            options=["BUY", "SELL"],
            horizontal=True,
            key="exec_order_type"
        )
    
    with col3:
        price_input = st.number_input(
            "Price (0 = Market)",
            value=0.0,
            step=0.0001,
            format="%.5f",
            key="exec_price"
        )
    
    # Initialize variables to None to avoid UnboundLocalError
    volume = 0.0
    sl_price = None
    tp_price = None
    risk_percent = None
    rr_ratio = None
    comment = ""
    
    st.divider()
    
    # Volume input - either fixed or risk-based
    col1, col2 = st.columns(2)
    
    with col1:
        volume_mode = st.radio(
            "Volume Mode",
            options=["Fixed Lot", "Risk %"],
            horizontal=True,
            key="exec_volume_mode"
        )
    
    if volume_mode == "Fixed Lot":
        with col2:
            volume = st.number_input(
                "Volume (Lots)",
                value=0.1,
                min_value=0.01,
                step=0.01,
                format="%.2f",
                key="exec_volume_fixed"
            )
    else:
        # Risk-based position sizing
        col2_1, col2_2 = st.columns(2)
        with col2_1:
            risk_percent = st.slider(
                "Risk %",
                min_value=0.1,
                max_value=5.0,
                value=2.0,
                step=0.1,
                key="exec_risk_percent"
            )
        
        with col2_2:
            sl_price = st.number_input(
                "Stop Loss Price",
                value=0.0,
                step=0.0001,
                format="%.5f",
                key="exec_sl_price",
                help="Required for risk-based sizing"
            )
        
        # Calculate volume
        if sl_price > 0 and price_input > 0:
            volume = RiskManager.calculate_position_size_by_risk(
                selected_account.equity,
                risk_percent,
                price_input,
                sl_price
            )
        else:
            volume = 0.01
            st.warning("⚠️ Enter both price and SL for position sizing")
    
    st.divider()
    
    # Stop Loss & Take Profit
    col1, col2, col3 = st.columns(3)
    
    with col1:
        with_sl = st.checkbox("Add Stop Loss", value=True, key="exec_with_sl")
        if with_sl and volume_mode == "Fixed Lot":
            sl_price = st.number_input(
                "SL Price",
                value=0.0,
                step=0.0001,
                format="%.5f",
                key="exec_sl_fixed"
            )
        elif with_sl and volume_mode == "Risk %":
            st.info(f"SL: {sl_price:.5f}")
    
    with col2:
        with_tp = st.checkbox("Add Take Profit", value=True, key="exec_with_tp")
        if with_tp:
            rr_ratio = st.number_input(
                "Risk:Reward Ratio",
                value=2.0,
                min_value=0.5,
                max_value=10.0,
                step=0.1,
                key="exec_rr_ratio"
            )
            # Calculate TP if we have entry price
            if price_input > 0 and sl_price is not None and sl_price > 0:
                price_diff = abs(price_input - sl_price)
                if order_type == "BUY":
                    tp_price = price_input + (price_diff * rr_ratio)
                else:
                    tp_price = price_input - (price_diff * rr_ratio)
                st.info(f"TP: {tp_price:.5f}")
            else:
                tp_price = st.number_input(
                    "TP Price",
                    value=0.0,
                    step=0.0001,
                    format="%.5f",
                    key="exec_tp_custom"
                )
    
    with col3:
        comment = st.text_input(
            "Order Comment",
            placeholder="Optional note",
            key="exec_comment"
        )
    
    st.divider()
    
    # Preview section
    st.subheader("📋 Order Preview")
    
    preview_cols = st.columns(5)
    with preview_cols[0]:
        st.info(f"**Symbol**\n{symbol}")
    with preview_cols[1]:
        st.info(f"**Type**\n{order_type}")
    with preview_cols[2]:
        st.info(f"**Volume**\n{volume:.2f}L")
    with preview_cols[3]:
        if price_input > 0:
            st.info(f"**Price**\n{price_input:.5f}")
        else:
            st.warning("**Price**\nMARKET")
    with preview_cols[4]:
        # Calculate potential risk/reward
        if price_input > 0 and sl_price is not None and sl_price > 0:
            risk_amount = volume * abs(price_input - sl_price) * 100000
            st.info(f"**Risk Amt**\n${risk_amount:,.2f}")
        else:
            st.info("**Risk Amt**\n--")
    
    # Validation checks
    validation_issues = []
    
    if not symbol or len(symbol) < 3:
        validation_issues.append("❌ Invalid symbol")
    
    if volume <= 0:
        validation_issues.append("❌ Volume must be positive")
    
    if price_input < 0:
        validation_issues.append("❌ Price cannot be negative")
    
    if with_sl and (sl_price is None or sl_price <= 0):
        validation_issues.append("❌ Stop Loss price required")
    
    if price_input > 0 and sl_price is not None and price_input == sl_price:
        validation_issues.append("❌ Entry and SL prices cannot be the same")
    
    # Check balance
    margin_required = volume * price_input * 100000 / selected_account.leverage
    if margin_required > selected_account.margin_free:
        validation_issues.append(f"❌ Insufficient margin (need ${margin_required:,.2f})")
    
    if validation_issues:
        for issue in validation_issues:
            st.warning(issue)
    
    st.divider()
    
    # Confirmation and execution
    col1, col2, col3 = st.columns([1, 1, 2])
    
    execute_button = col1.button(
        "✅ Execute Order",
        type="primary" if not validation_issues else "secondary",
        disabled=len(validation_issues) > 0,
        key="exec_button"
    )
    
    reset_button = col2.button("🔄 Reset", key="exec_reset")
    
    if reset_button:
        st.session_state.clear()
        st.rerun()
    
    if execute_button:
        # Get credentials
        login, password = None, None
        
        # Try to use saved credentials first
        has_saved = AccountService.has_saved_credentials(selected_account.id)
        
        if has_saved:
            creds = AccountService.get_credentials(selected_account.id)
            if creds:
                login = creds.get("login")
                password = creds.get("password")
        
        if not login or not password:
            col3.warning("⚠️ No saved credentials. Manual entry required in advanced section.")
        else:
            # Show confirmation dialog
            with st.container():
                st.info("🔐 Order Confirmation")
                confirmation_col1, confirmation_col2 = st.columns(2)
                
                with confirmation_col1:
                    confirm_yes = st.button("✅ Confirm & Place Order", key="confirm_yes")
                
                with confirmation_col2:
                    confirm_no = st.button("❌ Cancel", key="confirm_no")
                
                if confirm_yes:
                    # Place the order
                    with st.spinner("Placing order..."):
                        try:
                            result = OrderExecutor.place_order(
                                account_id=selected_account.id,
                                symbol=symbol,
                                order_type=order_type,
                                volume=volume,
                                price=price_input,
                                stop_loss=sl_price if with_sl else None,
                                take_profit=tp_price if with_tp else None,
                                comment=comment if comment else "",
                                login=login,
                                password=password,
                                server=selected_account.server
                            )
                            
                            if result:
                                st.success(
                                    f"✅ Order placed successfully!\n"
                                    f"Ticket: {result.get('ticket', 'N/A')}\n"
                                    f"Volume: {volume:.2f} lots"
                                )
                            else:
                                st.error("❌ Order placement failed. Check MT5 connection and balance.")
                        
                        except Exception as e:
                            logger.error(f"Order execution error: {e}")
                            st.error(f"❌ Error: {str(e)}")
    
    # Advanced section for manual credentials
    with st.expander("🔑 Manual Credentials"):
        st.warning("⚠️ Only use if you don't have saved credentials")
        
        manual_col1, manual_col2, manual_col3 = st.columns(3)
        
        with manual_col1:
            manual_login = st.number_input(
                "MT5 Login",
                value=0,
                key="exec_manual_login"
            )
        
        with manual_col2:
            manual_password = st.text_input(
                "MT5 Password",
                type="password",
                key="exec_manual_password"
            )
        
        with manual_col3:
            manual_server = st.text_input(
                "MT5 Server",
                value=selected_account.server,
                key="exec_manual_server"
            )
        
        st.info("These credentials will be used only for this order and won't be saved.")

def render_order_history():
    """Render order history and execution logs"""
    st.subheader("📜 Order History")
    
    # Get accounts
    accounts = AccountRepository.get_all()
    if not accounts:
        st.warning("⚠️ No accounts connected.")
        return
    
    # Account selector
    account_options = {a.account_number: a for a in accounts}
    selected_account_num = st.selectbox(
        "Select Account",
        options=list(account_options.keys()),
        format_func=lambda x: f"{x} - {account_options[x].broker_id}",
        key="history_account"
    )
    selected_account = account_options[selected_account_num]
    
    st.divider()
    
    # Filters
    col1, col2, col3 = st.columns(3)
    
    with col1:
        status_filter = st.multiselect(
            "Filter by Status",
            options=["pending", "executed", "cancelled", "failed"],
            default=["executed"],
            key="history_status"
        )
    
    with col2:
        days_back = st.slider(
            "Last N Days",
            min_value=1,
            max_value=90,
            value=30,
            key="history_days"
        )
    
    with col3:
        symbol_filter = st.text_input(
            "Filter by Symbol",
            placeholder="e.g., EUR",
            key="history_symbol"
        ).upper()
    
    st.divider()
    
    # Get order history
    orders = OrderExecutor.get_order_history(selected_account.id, limit=200)
    
    if not orders:
        st.info("📭 No orders found.")
        return
    
    # Filter orders
    filtered_orders = []
    cutoff_date = datetime.now() - timedelta(days=days_back)
    
    for order in orders:
        # Status filter
        if order['status'] not in status_filter:
            continue
        
        # Date filter
        created_at = datetime.fromisoformat(order['created_at'])
        if created_at < cutoff_date:
            continue
        
        # Symbol filter
        if symbol_filter and symbol_filter not in order['symbol']:
            continue
        
        filtered_orders.append(order)
    
    if not filtered_orders:
        st.info("📭 No orders match the filters.")
        return
    
    # Display as table
    df_orders = pd.DataFrame([
        {
            "Time": datetime.fromisoformat(o['created_at']).strftime("%Y-%m-%d %H:%M:%S"),
            "Symbol": o['symbol'],
            "Type": o['order_type'],
            "Volume": f"{o['volume']:.2f}L",
            "Price": f"{o['price']:.5f}" if o['price'] > 0 else "MARKET",
            "Status": o['status'].upper(),
            "Ticket": o['mt5_ticket'] if o['mt5_ticket'] else "N/A",
            "Error": o['error_message'] if o['error_message'] else "-"
        }
        for o in filtered_orders
    ])
    
    # Style status column
    def status_color(val):
        if val == "EXECUTED":
            return "background-color: #90EE90"
        elif val == "PENDING":
            return "background-color: #FFE4B5"
        elif val == "FAILED":
            return "background-color: #FFB6C6"
        elif val == "CANCELLED":
            return "background-color: #D3D3D3"
        return ""
    
    st.dataframe(
        df_orders.style.applymap(status_color, subset=["Status"]),
        width='stretch',
        hide_index=True
    )
    
    st.divider()
    
    # Statistics
    st.subheader("📊 Order Statistics")
    
    stats_col1, stats_col2, stats_col3, stats_col4 = st.columns(4)
    
    total_orders = len(filtered_orders)
    executed_orders = len([o for o in filtered_orders if o['status'] == 'executed'])
    pending_orders = len([o for o in filtered_orders if o['status'] == 'pending'])
    failed_orders = len([o for o in filtered_orders if o['status'] == 'failed'])
    
    with stats_col1:
        st.metric("Total Orders", total_orders)
    with stats_col2:
        st.metric("Executed", executed_orders)
    with stats_col3:
        st.metric("Pending", pending_orders)
    with stats_col4:
        st.metric("Failed", failed_orders)
    
    # Orders by symbol
    if filtered_orders:
        symbol_counts = {}
        for order in filtered_orders:
            symbol = order['symbol']
            symbol_counts[symbol] = symbol_counts.get(symbol, 0) + 1
        
        st.subheader("Orders by Symbol")
        symbol_df = pd.DataFrame([
            {"Symbol": sym, "Count": count}
            for sym, count in sorted(symbol_counts.items(), key=lambda x: x[1], reverse=True)
        ])
        
        st.bar_chart(symbol_df.set_index("Symbol"))

def main():
    """Main execution page"""
    st.set_page_config(
        page_title="Order Execution",
        page_icon="📊",
        layout="wide"
    )
    
    st.title("📊 Order Execution")
    st.markdown("Place manual trades with risk management and track execution history")
    
    # Tabs
    tab1, tab2 = st.tabs(["Place Order", "Order History"])
    
    with tab1:
        render_order_form()
    
    with tab2:
        render_order_history()

if __name__ == "__main__":
    main()
