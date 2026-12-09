"""
Signals page - Trading signal generation and history
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from services.signal_service import SignalService
from services.account_service import AccountService
from services.indicator_service import IndicatorService
from core.account import AccountRepository
from utils.logging import setup_logging

logger = setup_logging(__name__)

def render_signal_generator():
    """Render signal generation interface"""
    st.subheader("🎯 Generate Trading Signals")
    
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
        format_func=lambda x: f"{x} - {account_options[x].broker_id}"
    )
    selected_account = account_options[selected_account_num]
    
    st.divider()
    
    # Signal parameters
    col1, col2, col3 = st.columns(3)
    
    with col1:
        symbol = st.text_input(
            "Trading Symbol",
            value="EURUSD",
            placeholder="e.g., EURUSD, GBPUSD",
            help="Enter the trading symbol to analyze"
        ).upper()
    
    with col2:
        timeframe = st.selectbox(
            "Timeframe",
            options=["M5", "M15", "M30", "H1", "H4", "D1", "W1"],
            index=3,  # Default to H1
            help="Timeframe for analysis"
        )
    
    with col3:
        confidence_threshold = st.slider(
            "Min Confidence",
            min_value=0.0,
            max_value=1.0,
            value=0.5,
            step=0.1,
            help="Minimum confidence threshold for signals"
        )
    
    st.divider()
    
    # Advanced parameters (collapsible)
    with st.expander("⚙️ Advanced Parameters"):
        col1, col2, col3 = st.columns(3)
        
        with col1:
            rsi_lower = st.number_input(
                "RSI Lower Threshold",
                value=30,
                min_value=0,
                max_value=50,
                help="RSI level indicating oversold"
            )
        
        with col2:
            rsi_upper = st.number_input(
                "RSI Upper Threshold",
                value=70,
                min_value=50,
                max_value=100,
                help="RSI level indicating overbought"
            )
        
        with col3:
            rsi_weight = st.slider(
                "RSI Weight",
                min_value=0.0,
                max_value=1.0,
                value=0.3,
                step=0.05,
                help="Weight for RSI signal in combined analysis"
            )
        
        st.markdown("---")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            macd_weight = st.slider(
                "MACD Weight",
                min_value=0.0,
                max_value=1.0,
                value=0.4,
                step=0.05,
                help="Weight for MACD signal in combined analysis"
            )
        
        with col2:
            ma_weight = st.slider(
                "Moving Avg Weight",
                min_value=0.0,
                max_value=1.0,
                value=0.3,
                step=0.05,
                help="Weight for Moving Average signal"
            )
        
        with col3:
            st.write("")  # spacing
    
    # Generate button
    col1, col2 = st.columns([4, 1])
    
    with col2:
        generate_btn = st.button("🎯 Generate Signal", type="primary")
    
    if generate_btn:
        # Validate weights sum to 1.0 (approximately)
        weight_sum = rsi_weight + macd_weight + ma_weight
        if weight_sum == 0:
            st.error("❌ At least one weight must be greater than 0")
            return
        
        # Normalize weights
        weights = {
            'rsi': rsi_weight / weight_sum,
            'macd': macd_weight / weight_sum,
            'ma': ma_weight / weight_sum,
        }
        
        with st.spinner(f"🔍 Analyzing {symbol} on {timeframe}..."):
            try:
                # Get saved credentials if available
                creds = AccountService.get_credentials(selected_account.id)
                
                if not creds:
                    # Show manual entry form
                    st.warning("⚠️ No saved credentials. Please enter them:")
                    col_login, col_pass, col_server = st.columns([1, 1, 1.2])
                    
                    with col_login:
                        login = st.number_input("MT5 Login", value=1, min_value=1, key="signal_login")
                    
                    with col_pass:
                        password = st.text_input("MT5 Password", type="password", key="signal_password")
                    
                    with col_server:
                        server = st.text_input("MT5 Server", value=selected_account.server, key="signal_server")
                    
                    if not password:
                        st.error("❌ Please enter your password")
                        return
                    
                    login = int(login)
                else:
                    login = creds["login"]
                    password = creds["password"]
                    server = creds["server"]
                
                # Analyze symbol
                analysis = SignalService.analyze_symbol(
                    symbol=symbol,
                    timeframe=timeframe,
                    login=login,
                    password=password,
                    server=server
                )
                
                if not analysis:
                    st.error(f"❌ Unable to generate signal for {symbol} on {timeframe}")
                    st.info(
                        "**Troubleshooting**:\n"
                        "- Ensure MT5 terminal is running\n"
                        "- Check that the symbol exists on your broker\n"
                        "- Try a different symbol (e.g., EURUSD, GBPUSD)\n"
                        "- Verify your account is still connected"
                    )
                    return
                
                # Regenerate signal with custom weights
                indicators = analysis['indicators']
                custom_signal = SignalService.generate_combined_signal(indicators, weights)
                
                # Display signal analysis
                st.success(f"✅ Signal Generated for {symbol} - {timeframe}")
                
                # Signal metrics
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    signal_color = "🟢" if custom_signal['signal'] == "BUY" else "🔴" if custom_signal['signal'] == "SELL" else "🟡"
                    st.metric(
                        "Signal",
                        f"{signal_color} {custom_signal['signal']}",
                        help="Trading recommendation (BUY/SELL/HOLD)"
                    )
                
                with col2:
                    st.metric(
                        "Confidence",
                        f"{custom_signal['confidence']:.1%}",
                        help="Signal confidence level"
                    )
                
                with col3:
                    st.metric(
                        "Current Price",
                        f"{analysis['price']:.5f}",
                        help="Current market price"
                    )
                
                with col4:
                    st.metric(
                        "Timestamp",
                        datetime.fromisoformat(analysis['timestamp']).strftime("%H:%M:%S"),
                        help="Signal generation time"
                    )
                
                st.divider()
                
                # Component signals
                st.subheader("📊 Component Signals")
                
                comp_cols = st.columns(3)
                
                with comp_cols[0]:
                    rsi_signal = custom_signal['components']['rsi']
                    rsi_color = "🟢" if rsi_signal == "BUY" else "🔴" if rsi_signal == "SELL" else "🟡"
                    st.metric(
                        "RSI Signal",
                        f"{rsi_color} {rsi_signal}",
                        f"(RSI: {indicators.get('rsi_14', 0):.2f})"
                    )
                
                with comp_cols[1]:
                    macd_signal = custom_signal['components']['macd']
                    macd_color = "🟢" if macd_signal == "BUY" else "🔴" if macd_signal == "SELL" else "🟡"
                    st.metric(
                        "MACD Signal",
                        f"{macd_color} {macd_signal}",
                        f"(MACD: {indicators.get('macd', 0):.5f})"
                    )
                
                with comp_cols[2]:
                    ma_signal = custom_signal['components']['moving_average']
                    ma_color = "🟢" if ma_signal == "BUY" else "🔴" if ma_signal == "SELL" else "🟡"
                    st.metric(
                        "MA Signal",
                        f"{ma_color} {ma_signal}",
                        f"(SMA20: {indicators.get('sma_20', 0):.5f})"
                    )
                
                st.divider()
                
                # Indicator values
                st.subheader("📈 Indicator Values")
                
                indicator_data = {
                    "RSI (14)": f"{indicators.get('rsi_14', 0):.2f}",
                    "MACD": f"{indicators.get('macd', 0):.5f}",
                    "MACD Signal": f"{indicators.get('macd_signal', 0):.5f}",
                    "MACD Histogram": f"{indicators.get('macd_histogram', 0):.5f}",
                    "SMA 20": f"{indicators.get('sma_20', 0):.5f}",
                    "EMA 12": f"{indicators.get('ema_12', 0):.5f}",
                    "BB Upper": f"{indicators.get('bb_upper', 0):.5f}",
                    "BB Middle": f"{indicators.get('bb_middle', 0):.5f}",
                    "BB Lower": f"{indicators.get('bb_lower', 0):.5f}",
                    "ATR": f"{indicators.get('atr_14', 0):.5f}",
                }
                
                ind_col1, ind_col2 = st.columns(2)
                
                with ind_col1:
                    st.write("**Price-Based Indicators**")
                    for key in ["RSI (14)", "MACD", "MACD Signal", "MACD Histogram"]:
                        st.caption(f"{key}: {indicator_data[key]}")
                
                with ind_col2:
                    st.write("**Trend-Based Indicators**")
                    for key in ["SMA 20", "EMA 12", "BB Upper", "BB Middle", "BB Lower"]:
                        st.caption(f"{key}: {indicator_data[key]}")
                
                st.divider()
                
                # Save signal and Execute Order options
                col1, col2, col3 = st.columns([2, 1, 1])
                
                with col1:
                    save_signal = st.checkbox(
                        "💾 Save this signal to history",
                        value=True,
                        help="Store signal in database for tracking"
                    )
                
                with col2:
                    execute_btn = st.button(
                        "⚡ Execute Order",
                        type="primary",
                        help="Place order based on this signal"
                    )
                
                if save_signal:
                    try:
                        signal_id = SignalService.save_signal(
                            account_id=selected_account.id,
                            symbol=symbol,
                            signal_type=custom_signal['signal'],
                            confidence=custom_signal['confidence'],
                            indicator_values=indicator_data
                        )
                        st.success(f"✅ Signal saved (ID: {signal_id})")
                        logger.info(f"Signal saved: {symbol} {custom_signal['signal']} (confidence: {custom_signal['confidence']:.2f})")
                    except Exception as e:
                        st.error(f"❌ Failed to save signal: {e}")
                        logger.error(f"Error saving signal: {e}")
                
                # Execute order from signal
                if execute_btn:
                    st.session_state.exec_symbol = symbol
                    st.session_state.exec_order_type = custom_signal['signal']
                    st.session_state.signal_confidence = custom_signal['confidence']
                    
                    # Show execution form for this signal
                    with st.expander("📋 Order Form (Pre-filled from Signal)", expanded=True):
                        st.info(
                            f"**Order Details**\n"
                            f"- Symbol: {symbol}\n"
                            f"- Type: {custom_signal['signal']}\n"
                            f"- Confidence: {custom_signal['confidence']:.1%}"
                        )
                        
                        # Show execution page hint
                        st.warning(
                            "💡 **Tip**: For full order execution with risk management, "
                            "go to the **⚡ Execution** page. "
                            "Your order details have been pre-filled."
                        )
                        
                        col_order1, col_order2 = st.columns(2)
                        with col_order1:
                            suggested_volume = st.number_input(
                                "Volume (Lots)",
                                value=0.1,
                                min_value=0.01,
                                step=0.01,
                                format="%.2f"
                            )
                        
                        with col_order2:
                            suggested_price = st.number_input(
                                "Entry Price (0 = Market)",
                                value=0.0,
                                step=0.0001,
                                format="%.5f"
                            )
            
            except Exception as e:
                st.error(f"❌ Signal generation failed: {str(e)}")
                logger.error(f"Signal generation error: {e}")

def render_signal_history():
    """Render signal history"""
    st.subheader("📜 Signal History")
    
    # Get signals from database
    with st.expander("View Recent Signals", expanded=True):
        try:
            # Get all signals (could be filtered by symbol)
            symbol_filter = st.text_input(
                "Filter by Symbol (optional)",
                placeholder="Leave blank to see all signals"
            ).upper()
            
            # Query all signals and filter
            from database.db import db_manager
            with db_manager.get_connection() as conn:
                cursor = conn.cursor()
                if symbol_filter:
                    cursor.execute("""
                        SELECT * FROM signals 
                        WHERE symbol = ?
                        ORDER BY created_at DESC
                        LIMIT 100
                    """, (symbol_filter,))
                else:
                    cursor.execute("""
                        SELECT * FROM signals 
                        ORDER BY created_at DESC
                        LIMIT 100
                    """)
                
                rows = cursor.fetchall()
                
                if not rows:
                    st.info("📝 No signals found yet. Generate your first signal above!")
                    return
                
                # Convert to dataframe
                signals_data = []
                for row in rows:
                    # Handle datetime conversion safely
                    created_at = row['created_at']
                    if created_at:
                        if isinstance(created_at, str):
                            try:
                                formatted_date = pd.Timestamp(created_at).strftime("%Y-%m-%d %H:%M:%S")
                            except:
                                formatted_date = str(created_at)
                        else:
                            formatted_date = created_at.strftime("%Y-%m-%d %H:%M:%S")
                    else:
                        formatted_date = "N/A"
                    
                    signals_data.append({
                        "ID": row['id'],
                        "Symbol": row['symbol'],
                        "Signal": row['signal_type'],
                        "Confidence": f"{row['confidence']:.1%}",
                        "Generated": formatted_date,
                        "Executed": "✅ Yes" if row['executed'] else "❌ No",
                    })
                
                df = pd.DataFrame(signals_data)
                st.dataframe(df, width='stretch', hide_index=True)
                
                # Statistics
                st.markdown("---")
                st.subheader("📊 Signal Statistics")
                
                stat_col1, stat_col2, stat_col3, stat_col4 = st.columns(4)
                
                with stat_col1:
                    total_signals = len(rows)
                    st.metric("Total Signals", total_signals)
                
                with stat_col2:
                    executed = sum(1 for r in rows if r['executed'])
                    st.metric("Executed", executed, f"{executed/total_signals*100:.1f}%" if total_signals > 0 else "N/A")
                
                with stat_col3:
                    buy_signals = sum(1 for r in rows if r['signal_type'] == 'BUY')
                    st.metric("BUY Signals", buy_signals)
                
                with stat_col4:
                    sell_signals = sum(1 for r in rows if r['signal_type'] == 'SELL')
                    st.metric("SELL Signals", sell_signals)
                
                # Average confidence
                avg_confidence = sum(r['confidence'] for r in rows) / len(rows) if rows else 0
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("Avg Confidence", f"{avg_confidence:.1%}")
                
                # By symbol breakdown
                symbol_stats = {}
                for row in rows:
                    if row['symbol'] not in symbol_stats:
                        symbol_stats[row['symbol']] = {'total': 0, 'buy': 0, 'sell': 0, 'hold': 0}
                    symbol_stats[row['symbol']]['total'] += 1
                    if row['signal_type'] == 'BUY':
                        symbol_stats[row['symbol']]['buy'] += 1
                    elif row['signal_type'] == 'SELL':
                        symbol_stats[row['symbol']]['sell'] += 1
                    else:
                        symbol_stats[row['symbol']]['hold'] += 1
                
                if symbol_stats:
                    st.subheader("📍 Signals by Symbol")
                    
                    symbol_df_data = []
                    for symbol, stats in sorted(symbol_stats.items()):
                        symbol_df_data.append({
                            "Symbol": symbol,
                            "Total": stats['total'],
                            "BUY": stats['buy'],
                            "SELL": stats['sell'],
                            "HOLD": stats['hold'],
                        })
                    
                    symbol_df = pd.DataFrame(symbol_df_data)
                    st.dataframe(symbol_df, width='stretch', hide_index=True)
        
        except Exception as e:
            st.error(f"❌ Error loading signal history: {e}")
            logger.error(f"Error loading signals: {e}")

def main():
    """Main signals page"""
    st.title("🎯 Trading Signals")
    
    # Tabs
    tab1, tab2 = st.tabs(["Generate Signal", "Signal History"])
    
    with tab1:
        render_signal_generator()
    
    with tab2:
        render_signal_history()
