"""
Performance Dashboard - Comprehensive trading statistics and analytics
"""
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
from services.account_service import AccountService
from services.trade_service import TradeService

def create_equity_curve(trades):
    """Create equity curve from trades"""
    if not trades or len(trades) < 1:
        return None
    
    # Sort trades by open time, converting strings to datetime for sorting
    sorted_trades = sorted(trades, key=lambda x: pd.Timestamp(x.open_time))
    
    cumulative_profit = 0
    equity_data = []
    
    for trade in sorted_trades:
        cumulative_profit += trade.profit
        # Use close time if available, otherwise open time
        time_value = trade.close_time or trade.open_time
        equity_data.append({
            'time': pd.Timestamp(time_value),
            'equity': cumulative_profit
        })
    
    if not equity_data:
        return None
    
    df = pd.DataFrame(equity_data)
    return df

def create_profit_loss_chart(trades):
    """Create profit/loss bar chart"""
    if not trades or len(trades) < 1:
        return None
    
    # Sort trades by open time, converting strings to datetime for sorting
    sorted_trades = sorted(trades, key=lambda x: pd.Timestamp(x.open_time))
    
    data = []
    for i, trade in enumerate(sorted_trades):
        data.append({
            'Trade': i + 1,
            'Profit': trade.profit,
            'Color': 'Green' if trade.profit >= 0 else 'Red'
        })
    
    df = pd.DataFrame(data)
    
    fig = px.bar(
        df,
        x='Trade',
        y='Profit',
        color='Color',
        color_discrete_map={'Green': 'green', 'Red': 'red'},
        title='Trade Profit/Loss',
        labels={'Profit': 'Profit ($)', 'Trade': 'Trade Number'},
        template='plotly_dark'
    )
    
    fig.add_hline(y=0, line_dash="dash", line_color="gray")
    
    return fig

def create_symbol_distribution(trades):
    """Create symbol distribution pie chart"""
    if not trades or len(trades) < 1:
        return None
    
    symbol_counts = {}
    for trade in trades:
        symbol_counts[trade.symbol] = symbol_counts.get(trade.symbol, 0) + 1
    
    fig = px.pie(
        values=list(symbol_counts.values()),
        names=list(symbol_counts.keys()),
        title='Trades by Symbol',
        template='plotly_dark'
    )
    
    return fig

def create_win_loss_pie(stats):
    """Create win/loss ratio pie chart"""
    if stats['total_trades'] == 0:
        return None
    
    fig = go.Figure(data=[go.Pie(
        labels=['Wins', 'Losses'],
        values=[stats['winning_trades'], stats['losing_trades']],
        marker=dict(colors=['green', 'red']),
        textposition='inside',
        textinfo='label+percent'
    )])
    
    fig.update_layout(
        title='Win/Loss Ratio',
        template='plotly_dark'
    )
    
    return fig

def create_monthly_performance(trades):
    """Create monthly performance analysis"""
    if not trades or len(trades) < 1:
        return None
    
    # Group trades by month
    monthly_data = {}
    for trade in trades:
        # Convert string date to Timestamp, then format as month
        month = pd.Timestamp(trade.open_time).strftime("%Y-%m")
        if month not in monthly_data:
            monthly_data[month] = []
        monthly_data[month].append(trade)
    
    monthly_stats = []
    for month, month_trades in sorted(monthly_data.items()):
        profit = sum(t.profit for t in month_trades)
        win_count = sum(1 for t in month_trades if t.profit > 0)
        total_count = len(month_trades)
        
        monthly_stats.append({
            'Month': month,
            'Profit': profit,
            'Trades': total_count,
            'Wins': win_count
        })
    
    df = pd.DataFrame(monthly_stats)
    
    fig = go.Figure()
    
    fig.add_trace(go.Bar(
        x=df['Month'],
        y=df['Profit'],
        name='Profit',
        marker_color=['green' if p >= 0 else 'red' for p in df['Profit']],
        text=df['Profit'].round(2),
        textposition='auto'
    ))
    
    fig.update_layout(
        title='Monthly Profit/Loss',
        xaxis_title='Month',
        yaxis_title='Profit ($)',
        template='plotly_dark',
        hovermode='x unified'
    )
    
    return fig

def main():
    """Performance Analytics Dashboard"""
    st.title("📊 Performance Analytics")
    
    # Get all accounts
    accounts = AccountService.get_all_accounts()
    
    if not accounts:
        st.warning("⚠️ No accounts connected. Please add an account first.")
        return
    
    # Account selector
    account_options = {a.account_number: a for a in accounts}
    selected_account_num = st.selectbox(
        "Select Account",
        options=list(account_options.keys()),
        format_func=lambda x: f"{x} - ${account_options[x].balance:,.2f}"
    )
    
    selected_account = account_options[selected_account_num]
    
    # Get all trades
    trades = TradeService.get_trades(selected_account.id, limit=1000)
    stats = TradeService.get_trade_stats(selected_account.id, trades)
    
    st.divider()
    
    # Main metrics
    st.subheader("Account Summary")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "Total Trades",
            stats['total_trades'],
            help="Total number of closed trades"
        )
    
    with col2:
        st.metric(
            "Win Rate",
            f"{stats['win_rate']:.1f}%",
            delta=f"{stats['winning_trades']}W {stats['losing_trades']}L",
            help="Percentage of winning trades"
        )
    
    with col3:
        st.metric(
            "Total Profit",
            f"${stats['total_profit']:.2f}",
            delta=f"Avg: ${stats['avg_profit']:.2f}",
            delta_color="normal" if stats['total_profit'] >= 0 else "inverse",
            help="Total profit from all trades"
        )
    
    with col4:
        st.metric(
            "Profit Factor",
            f"{stats['profit_factor']:.2f}",
            help="Gross profit / Gross loss"
        )
    
    st.divider()
    
    # Account status
    st.subheader("Account Status")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric(
            "Balance",
            f"${selected_account.balance:,.2f}",
            help="Current account balance"
        )
    
    with col2:
        st.metric(
            "Equity",
            f"${selected_account.equity:,.2f}",
            delta=f"${selected_account.equity - selected_account.balance:,.2f}",
            delta_color="normal" if selected_account.equity >= selected_account.balance else "inverse",
            help="Current account equity"
        )
    
    with col3:
        margin_pct = (selected_account.margin / selected_account.equity * 100) if selected_account.equity > 0 else 0
        st.metric(
            "Margin Used",
            f"{margin_pct:.1f}%",
            delta=f"${selected_account.margin_free:,.2f} free",
            help="Margin utilization"
        )
    
    st.divider()
    
    # Charts
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Win/Loss Ratio")
        win_loss_fig = create_win_loss_pie(stats)
        if win_loss_fig:
            st.plotly_chart(win_loss_fig, width='stretch')
    
    with col2:
        st.subheader("Trades by Symbol")
        symbol_fig = create_symbol_distribution(trades)
        if symbol_fig:
            st.plotly_chart(symbol_fig, width='stretch')
    
    st.divider()
    
    # Equity curve
    st.subheader("Equity Curve")
    equity_df = create_equity_curve(trades)
    
    if equity_df is not None and not equity_df.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=equity_df['time'],
            y=equity_df['equity'],
            mode='lines',
            name='Equity',
            fill='tozeroy',
            line=dict(color='blue', width=2),
            fillcolor='rgba(0, 100, 200, 0.2)'
        ))
        
        fig.update_layout(
            title='Cumulative Profit/Loss',
            xaxis_title='Date',
            yaxis_title='Profit ($)',
            template='plotly_dark',
            height=400,
            hovermode='x unified'
        )
        
        st.plotly_chart(fig, width='stretch')
    else:
        st.info("No closed trades to display equity curve")
    
    st.divider()
    
    # Profit/Loss Chart
    st.subheader("Trade-by-Trade P&L")
    pl_fig = create_profit_loss_chart(trades)
    if pl_fig:
        st.plotly_chart(pl_fig, width='stretch')
    else:
        st.info("No trades to display")
    
    st.divider()
    
    # Monthly Performance
    st.subheader("Monthly Performance")
    monthly_fig = create_monthly_performance(trades)
    if monthly_fig:
        st.plotly_chart(monthly_fig, width='stretch')
    else:
        st.info("No monthly data available")
    
    st.divider()
    
    # Detailed metrics
    st.subheader("Detailed Metrics")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "Gross Profit",
            f"${stats['gross_profit']:.2f}",
            help="Sum of all winning trades"
        )
    
    with col2:
        st.metric(
            "Gross Loss",
            f"${stats['gross_loss']:.2f}",
            help="Sum of all losing trades"
        )
    
    with col3:
        st.metric(
            "Largest Win",
            f"${stats['largest_win']:.2f}",
            help="Best single trade"
        )
    
    with col4:
        st.metric(
            "Largest Loss",
            f"${stats['largest_loss']:.2f}",
            help="Worst single trade"
        )

if __name__ == "__main__":
    main()
