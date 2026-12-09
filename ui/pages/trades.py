"""
Trade History page - Displays and filters trade history with various criteria
"""
import streamlit as st
from datetime import datetime, timedelta
import pandas as pd
from services.account_service import AccountService
from services.trade_service import TradeService
from utils.validators import validate_symbol

def render_trade_filters():
    """Render filter controls for trades"""
    col1, col2, col3 = st.columns(3)
    
    with col1:
        symbol = st.text_input(
            "Symbol",
            placeholder="e.g., EURUSD",
            help="Leave empty to see all symbols"
        ).upper()
    
    with col2:
        min_date = st.date_input(
            "From Date",
            value=datetime.now() - timedelta(days=90)
        )
    
    with col3:
        max_date = st.date_input(
            "To Date",
            value=datetime.now()
        )
    
    col4, col5, col6 = st.columns(3)
    
    with col4:
        min_profit = st.number_input(
            "Min Profit ($)",
            value=None,
            step=10.0,
            help="Minimum profit (leave empty for no limit)"
        )
    
    with col5:
        max_profit = st.number_input(
            "Max Profit ($)",
            value=None,
            step=10.0,
            help="Maximum profit (leave empty for no limit)"
        )
    
    with col6:
        status_filter = st.selectbox(
            "Status",
            options=["All", "Open", "Closed"],
            help="Filter by trade status"
        )
    
    return {
        "symbol": symbol if symbol else None,
        "date_from": pd.Timestamp(min_date),
        "date_to": pd.Timestamp(max_date),
        "min_profit": min_profit,
        "max_profit": max_profit,
        "status": status_filter.lower() if status_filter != "All" else None,
    }

def format_trade_dataframe(trades):
    """Convert Trade objects to formatted DataFrame"""
    if not trades:
        return pd.DataFrame()
    
    data = []
    for trade in trades:
        # Format open time - should be datetime object now
        if trade.open_time:
            if isinstance(trade.open_time, str):
                open_time = pd.Timestamp(trade.open_time).strftime("%Y-%m-%d %H:%M")
            else:
                open_time = trade.open_time.strftime("%Y-%m-%d %H:%M")
        else:
            open_time = "-"
        
        # Format close time
        close_time_str = "Open"
        if trade.close_time:
            if isinstance(trade.close_time, str):
                close_time_str = pd.Timestamp(trade.close_time).strftime("%Y-%m-%d %H:%M")
            else:
                close_time_str = trade.close_time.strftime("%Y-%m-%d %H:%M")
        
        data.append({
            "Symbol": trade.symbol,
            "Direction": trade.direction,
            "Open Time": open_time,
            "Close Time": close_time_str,
            "Open Price": f"{trade.open_price:.5f}",
            "Close Price": f"{trade.close_price:.5f}" if trade.close_price else "-",
            "Volume": f"{trade.volume:.2f}",
            "Profit": f"${trade.profit:.2f}",
            "Commission": f"${trade.commission:.2f}",
        })
    
    return pd.DataFrame(data)

def render_trade_statistics(trades):
    """Display trade statistics"""
    if not trades:
        st.info("No trades to analyze")
        return
    
    stats = TradeService.get_trade_stats(None, trades)
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "Total Trades",
            stats['total_trades'],
            help="Total number of trades"
        )
    
    with col2:
        st.metric(
            "Win Rate",
            f"{stats['win_rate']:.1f}%",
            delta=f"{stats['winning_trades']} wins",
            help="Percentage of winning trades"
        )
    
    with col3:
        st.metric(
            "Total Profit",
            f"${stats['total_profit']:.2f}",
            delta=f"Avg: ${stats['avg_profit']:.2f}",
            delta_color="normal" if stats['total_profit'] >= 0 else "inverse",
            help="Total profit/loss from all trades"
        )
    
    with col4:
        st.metric(
            "Profit Factor",
            f"{stats['profit_factor']:.2f}",
            help="Gross profit / Gross loss (>1.5 is good)"
        )
    
    st.divider()
    
    col5, col6, col7, col8 = st.columns(4)
    
    with col5:
        st.metric(
            "Gross Profit",
            f"${stats['gross_profit']:.2f}",
            help="Sum of all winning trades"
        )
    
    with col6:
        st.metric(
            "Gross Loss",
            f"${stats['gross_loss']:.2f}",
            help="Sum of all losing trades"
        )
    
    with col7:
        st.metric(
            "Largest Win",
            f"${stats['largest_win']:.2f}",
            help="Best single trade"
        )
    
    with col8:
        st.metric(
            "Largest Loss",
            f"${stats['largest_loss']:.2f}",
            help="Worst single trade"
        )

def render_symbol_breakdown(trades):
    """Show trading statistics by symbol"""
    if not trades:
        return
    
    st.subheader("Performance by Symbol")
    
    # Group trades by symbol
    symbols = {}
    for trade in trades:
        if trade.symbol not in symbols:
            symbols[trade.symbol] = []
        symbols[trade.symbol].append(trade)
    
    # Calculate stats per symbol
    symbol_stats = []
    for symbol, symbol_trades in symbols.items():
        stats = TradeService.get_trade_stats(None, symbol_trades)
        symbol_stats.append({
            "Symbol": symbol,
            "Trades": stats['total_trades'],
            "Win %": f"{stats['win_rate']:.1f}%",
            "Profit": f"${stats['total_profit']:.2f}",
            "Avg": f"${stats['avg_profit']:.2f}",
            "PF": f"{stats['profit_factor']:.2f}",
        })
    
    df_symbols = pd.DataFrame(symbol_stats)
    st.dataframe(df_symbols, width='stretch', hide_index=True)

def main():
    """Trade History page"""
    st.title("📊 Trade History & Analysis")
    
    # Get all accounts
    accounts = AccountService.get_all_accounts()
    
    if not accounts:
        st.warning("⚠️ No accounts connected. Please add an account first.")
        st.button("➕ Add Account", key="add_account_redirect")
        return
    
    # Account selector
    account_options = {a.account_number: a for a in accounts}
    selected_account_num = st.selectbox(
        "Select Account",
        options=list(account_options.keys()),
        format_func=lambda x: f"{x} - ${account_options[x].balance:,.2f}"
    )
    
    selected_account = account_options[selected_account_num]
    
    st.divider()
    
    # Render filters
    filters = render_trade_filters()
    
    # Apply filters
    trades = TradeService.filter_trades(
        account_id=selected_account.id,
        symbol=filters['symbol'],
        date_from=filters['date_from'],
        date_to=filters['date_to'],
        min_profit=filters['min_profit'],
        max_profit=filters['max_profit'],
        status=filters['status']
    )
    
    st.divider()
    
    # Statistics
    render_trade_statistics(trades)
    
    st.divider()
    
    # Symbol breakdown
    render_symbol_breakdown(trades)
    
    st.divider()
    
    # Trade table
    st.subheader("Trade Details")
    
    if trades:
        df = format_trade_dataframe(trades)
        st.dataframe(df, width='stretch', hide_index=True)
        
        # Export option
        csv = df.to_csv(index=False)
        st.download_button(
            label="📥 Download as CSV",
            data=csv,
            file_name=f"trades_{selected_account_num}_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv"
        )
    else:
        st.info("No trades match the selected filters.")

if __name__ == "__main__":
    main()
