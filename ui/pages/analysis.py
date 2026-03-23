"""
Analysis page - Technical analysis with indicators and charts
"""
import streamlit as st
import pandas as pd
from datetime import datetime
from services.indicator_service import IndicatorService
from services.signal_service import SignalService
from services.account_service import AccountService
from ui.components.charts import ChartBuilder
from config.constants import Timeframe

def main():
    """Technical Analysis page"""
    st.title("📈 Technical Analysis")
    
    # Get all accounts first
    accounts = AccountService.get_all_accounts()
    
    if not accounts:
        st.warning("⚠️ No accounts connected. Please add an account first.")
        st.info("Go to 💼 Accounts page to connect your MT5 account")
        return
    
    # Account selector
    st.subheader("Select Account")
    account_options = {a.account_number: a for a in accounts}
    selected_account_num = st.selectbox(
        "MT5 Account",
        options=list(account_options.keys()),
        format_func=lambda x: f"{x} - {account_options[x].broker_id}"
    )
    selected_account = account_options[selected_account_num]
    
    st.divider()
    
    # Symbol and timeframe selection
    col1, col2, col3 = st.columns(3)
    
    with col1:
        symbol = st.text_input(
            "Symbol",
            value="EURUSD",
            placeholder="e.g., EURUSD"
        ).upper()
    
    with col2:
        timeframe = st.selectbox(
            "Timeframe",
            options=["M5", "M15", "M30", "H1", "H4", "D1", "W1"],
            index=3  # Default to H1
        )
    
    with col3:
        candles = st.number_input(
            "Number of Candles",
            value=100,
            min_value=20,
            max_value=500,
            step=10
        )
    
    # Indicator selection
    st.subheader("Select Indicators")
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        show_sma = st.checkbox("SMA (20)", value=True)
    
    with col2:
        show_ema = st.checkbox("EMA (12)", value=True)
    
    with col3:
        show_bb = st.checkbox("Bollinger Bands", value=True)
    
    with col4:
        show_rsi = st.checkbox("RSI", value=True)
    
    col5, col6, col7 = st.columns(3)
    
    with col5:
        show_macd = st.checkbox("MACD", value=True)
    
    with col6:
        show_volume = st.checkbox("Volume", value=True)
    
    with col7:
        auto_refresh = st.checkbox("Auto Refresh", value=False, 
                                   help="Refresh data every 1 minute")
    
    # Build indicator list
    indicators = []
    if show_sma:
        indicators.append('sma')
    if show_ema:
        indicators.append('ema')
    if show_bb:
        indicators.append('bb')
    if show_rsi:
        indicators.append('rsi')
    if show_macd:
        indicators.append('macd')
    if show_volume:
        indicators.append('volume')
    
    # Fetch data button
    col1, col2 = st.columns([4, 1])
    
    with col2:
        fetch_data = st.button("📊 Analyze", type="primary")
    
    st.divider()
    
    if fetch_data:
        with st.spinner(f"Fetching {symbol} data on {timeframe}..."):
            # Try to get saved credentials, fallback to manual entry if needed
            creds = AccountService.get_credentials(selected_account.id)
            
            if not creds:
                # Show credential input if none are saved
                st.warning("⚠️ No saved credentials. Please enter them:")
                col_login, col_pass, col_server = st.columns([1, 1, 1.2])
                
                with col_login:
                    login = st.number_input("MT5 Login", value=1, min_value=1, key="analysis_login")
                
                with col_pass:
                    password = st.text_input("MT5 Password", type="password", key="analysis_password")
                
                with col_server:
                    server = st.text_input("MT5 Server", value=selected_account.server, key="analysis_server")
                
                if not password:
                    st.error("❌ Please enter your password")
                    return
                
                login = int(login)
            else:
                login = creds["login"]
                password = creds["password"]
                server = creds["server"]
            
            # Fetch OHLC data with account credentials
            df = IndicatorService.get_ohlc_data(
                symbol, 
                timeframe, 
                count=candles,
                login=login,
                password=password,
                server=server
            )
            
            if df is None or df.empty:
                st.error(f"❌ Unable to fetch data for {symbol} on {timeframe}")
                st.info(
                    "**Troubleshooting**:\n"
                    "- Ensure MT5 terminal is running on your computer\n"
                    "- Check that the symbol exists on your broker\n"
                    "- Try a different symbol (e.g., EURUSD, GBPUSD, USDJPY)\n"
                    "- Verify your account is still connected"
                )
                return
            
            # Display charts
            st.subheader(f"{symbol} - {timeframe} Chart")
            
            # Create multi-panel charts
            charts = ChartBuilder.create_multi_panel_chart(df, symbol, indicators)
            
            # Display candlestick chart
            st.plotly_chart(charts['candlestick'], width='stretch')
            
            # Display indicator charts below
            col1, col2 = st.columns(2)
            
            if 'rsi' in charts:
                with col1:
                    st.plotly_chart(charts['rsi'], width='stretch')
            
            if 'macd' in charts:
                with col2:
                    st.plotly_chart(charts['macd'], width='stretch')
            
            if 'volume' in charts:
                st.plotly_chart(charts['volume'], width='stretch')
            
            st.divider()
            
            # Calculate and display current indicator values
            st.subheader("Current Indicator Values")
            
            indicators_data = IndicatorService.calculate_all_indicators(df)
            
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric(
                    "Current Price",
                    f"{indicators_data['current_price']:.5f}",
                    help="Latest closing price"
                )
            
            with col2:
                st.metric(
                    "SMA (20)",
                    f"{indicators_data['sma_20']:.5f}",
                    delta=f"{indicators_data['current_price'] - indicators_data['sma_20']:.5f}",
                    help="Simple Moving Average (20 periods)"
                )
            
            with col3:
                st.metric(
                    "EMA (12)",
                    f"{indicators_data['ema_12']:.5f}",
                    delta=f"{indicators_data['current_price'] - indicators_data['ema_12']:.5f}",
                    help="Exponential Moving Average (12 periods)"
                )
            
            with col4:
                st.metric(
                    "RSI (14)",
                    f"{indicators_data['rsi_14']:.2f}",
                    help="Relative Strength Index"
                )
            
            col5, col6, col7, col8 = st.columns(4)
            
            with col5:
                st.metric(
                    "MACD",
                    f"{indicators_data['macd']:.6f}",
                    help="MACD line value"
                )
            
            with col6:
                st.metric(
                    "MACD Signal",
                    f"{indicators_data['macd_signal']:.6f}",
                    help="MACD signal line"
                )
            
            with col7:
                st.metric(
                    "BB Upper",
                    f"{indicators_data['bb_upper']:.5f}",
                    help="Bollinger Band upper"
                )
            
            with col8:
                st.metric(
                    "ATR (14)",
                    f"{indicators_data['atr_14']:.5f}",
                    help="Average True Range"
                )
            
            st.divider()
            
            # Signal generation
            st.subheader("Trading Signal")
            
            signal = SignalService.generate_combined_signal(indicators_data)
            
            # Display signal with color coding
            signal_color = {
                'BUY': '🟢 green',
                'SELL': '🔴 red',
                'HOLD': '🟡 yellow'
            }
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.metric(
                    "Signal",
                    signal['signal'],
                    delta=f"Confidence: {signal['confidence']:.1%}"
                )
            
            with col2:
                st.metric(
                    "Score",
                    f"{signal['score']:.3f}",
                    help="Combined signal score (-1 to +1)"
                )
            
            with col3:
                if signal['confidence'] >= 0.7:
                    st.success(f"**High Confidence** ({signal['confidence']:.1%})")
                elif signal['confidence'] >= 0.5:
                    st.info(f"**Medium Confidence** ({signal['confidence']:.1%})")
                else:
                    st.warning(f"**Low Confidence** ({signal['confidence']:.1%})")
            
            # Component signals
            st.subheader("Component Signals")
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                rsi_signal = signal['components']['rsi']
                st.write(f"**RSI Signal**: {rsi_signal}")
                if rsi_signal == 'BUY':
                    st.write("*(Oversold condition)*")
                elif rsi_signal == 'SELL':
                    st.write("*(Overbought condition)*")
            
            with col2:
                macd_signal = signal['components']['macd']
                st.write(f"**MACD Signal**: {macd_signal}")
                if macd_signal == 'BUY':
                    st.write("*(MACD > Signal)*")
                elif macd_signal == 'SELL':
                    st.write("*(MACD < Signal)*")
            
            with col3:
                ma_signal = signal['components']['moving_average']
                st.write(f"**MA Signal**: {ma_signal}")
                if ma_signal == 'BUY':
                    st.write("*(Price above MAs)*")
                elif ma_signal == 'SELL':
                    st.write("*(Price below MAs)*")
            
            # Display raw data
            st.divider()
            
            if st.checkbox("Show Raw Data"):
                st.subheader("OHLC Data")
                
                # Format for display
                display_df = df.copy()
                display_df['time'] = display_df['time'].dt.strftime("%Y-%m-%d %H:%M")
                display_df = display_df[['time', 'open', 'high', 'low', 'close', 'volume']]
                display_df.columns = ['Time', 'Open', 'High', 'Low', 'Close', 'Volume']
                
                st.dataframe(
                    display_df.iloc[-20:].iloc[::-1],  # Show last 20 in reverse
                    width='stretch',
                    hide_index=True
                )

if __name__ == "__main__":
    main()
