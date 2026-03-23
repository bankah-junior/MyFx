# MT5 Trading Journal & Execution Platform

A comprehensive Streamlit-based trading platform for managing multiple MetaTrader 5 accounts, analyzing trades, generating signals, and executing orders with built-in risk management.

## Features

### Phase 1 ✅ Foundation (Complete)
- **Multi-Account Management**: Connect and manage multiple MT5 accounts
- **Trade History Sync**: Automatically fetch and sync trades from MT5
- **Account Monitoring**: Real-time balance, equity, and margin tracking
- **Modular Architecture**: Clean separation of concerns with services pattern

### Phase 2 📊 Analysis & Signals (In Progress)
- **Technical Indicators**: RSI, MACD, Bollinger Bands, EMA, SMA, ATR
- **Signal Generation**: Combined signals from multiple indicators
- **Trade Filtering**: Filter trades by symbol, date range, profit/loss
- **Trade Statistics**: Win rate, profit factor, largest win/loss metrics

### Phase 3 ⚡ Execution (Coming Soon)
- **Order Placement**: Market and limit orders with validation
- **Risk Management**: Position sizing, stop-loss, take-profit calculations
- **Safety Confirmations**: Confirm all trades before execution
- **Order History**: Track all placed orders and executions

### Phase 4 🚀 Advanced (Future)
- **Automatic Execution**: Execute signals with safety toggles
- **Multi-Account Broadcasting**: Execute same trade across multiple accounts
- **Backtesting**: Test signal strategies on historical data
- **Performance Dashboard**: Detailed analytics and metrics

## Project Structure

```
MyFx/
├── config/              # Configuration & constants
│   ├── settings.py     # App settings
│   └── constants.py    # Enums and constants
├── core/               # MT5 integration & models
│   ├── mt5_client.py   # MT5 connection wrapper
│   └── account.py      # Account/Trade models
├── services/           # Business logic
│   ├── account_service.py      # Account management
│   ├── trade_service.py        # Trade history & filtering
│   ├── indicator_service.py    # Technical indicators
│   └── signal_service.py       # Signal generation
├── execution/          # Order management
│   ├── order_executor.py       # Order placement
│   └── risk_manager.py         # Risk calculations
├── database/           # Database layer
│   └── db.py          # SQLite management
├── ui/                 # Streamlit UI
│   ├── pages/         # Page modules
│   └── components/    # Reusable components
├── utils/             # Utilities
│   ├── logging.py
│   ├── time_utils.py
│   └── validators.py
├── main.py           # Streamlit entry point
├── requirements.txt   # Python dependencies
└── README.md         # This file
```

## Installation

### Prerequisites
- Python 3.9+
- MetaTrader 5 installed and running
- MT5 account with trading enabled

### Setup

1. **Clone/Create project**
   ```bash
   cd D:\Coding\Python\MyFx
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment** (optional)
   ```bash
   cp .env.example .env
   # Edit .env with your settings
   ```

4. **Run the app**
   ```bash
   streamlit run main.py
   ```

The app will open at `http://localhost:8501`

## Usage

### Adding an Account
1. Navigate to **💼 Accounts** page
2. Enter MT5 credentials:
   - Account Number
   - MT5 Server (e.g., XTBGlobal-Demo)
   - Login
   - Password
3. Click "Connect Account"
4. Account will be saved and synced automatically

### Viewing Trade History
1. Go to **📊 Trades** page
2. Select account from sidebar
3. Use filters:
   - Symbol (EURUSD, GBPUSD, etc.)
   - Date range
   - Profit/Loss range
   - Status (open/closed)

### Analyzing Symbols
1. Go to **📈 Analysis** page
2. Select symbol and timeframe
3. View technical indicators:
   - Moving averages (SMA, EMA)
   - Oscillators (RSI, MACD)
   - Volatility (Bollinger Bands, ATR)

### Generating Signals
1. Go to **🎯 Signals** page
2. Select symbol and analysis parameters
3. View signal confidence and component indicators
4. (Phase 4) Auto-execute or broadcast to multiple accounts

### Executing Orders
1. Go to **⚡ Execution** page
2. Create order with:
   - Symbol, direction (BUY/SELL)
   - Entry price, stop-loss, take-profit
   - Position sizing (manual or risk-based)
3. Review confirmation dialog
4. Execute order

## Architecture

### MT5 Client
Singleton wrapper around MetaTrader5 library handling:
- Connection management
- Account info retrieval
- Trade history fetching
- Order placement
- Rate data retrieval

### Service Layer
Modular services for business logic:
- **AccountService**: Multi-account management
- **TradeService**: Trade sync, filtering, statistics
- **IndicatorService**: Technical analysis calculations
- **SignalService**: Signal generation and storage
- **OrderExecutor**: Order placement with validation
- **RiskManager**: Position sizing and risk calculations

### Database
SQLite with normalized schema:
- **accounts**: Account information
- **trades**: Trade history
- **signals**: Generated signals
- **orders**: Placed orders
- **indicator_cache**: OHLC data cache

## Key Design Decisions

1. **SQLite**: Lightweight, portable, syncs with MT5 support
2. **Service Pattern**: Each business domain is independent and testable
3. **Context Managers**: Safe database operations with automatic commits
4. **Logging**: All operations logged for debugging
5. **Safety First**: Confirmations before all trades
6. **Modular**: Easy to extend with new indicators, strategies, etc.

## Roadmap

- [x] Phase 1: Foundation (Project setup, MT5 integration, accounts)
- [ ] Phase 2: Analysis & Signals (Indicators, filtering, signal generation)
- [ ] Phase 3: Execution (Order placement, risk management, UI)
- [ ] Phase 4: Advanced (Automation, backtesting, analytics)

### Future Enhancements
- Discord/Email notifications
- API for external integrations
- Cloud account sync
- Machine learning signal generation
- Performance analytics dashboard
- Portfolio correlation analysis
- Mobile app

## API Reference

### AccountService
```python
from services.account_service import AccountService

# Add account
account = AccountService.add_account(
    broker_id="XTB",
    account_number="123456",
    server="XTBGlobal-Demo",
    login=123456,
    password="password"
)

# Get all accounts
accounts = AccountService.get_all_accounts()

# Get account stats
stats = AccountService.get_account_stats(account_id=1)
```

### TradeService
```python
from services.trade_service import TradeService

# Sync trades
count = TradeService.sync_trades(
    account_id=1,
    login=123456,
    password="password",
    server="XTBGlobal-Demo",
    days_back=90
)

# Filter trades
trades = TradeService.filter_trades(
    account_id=1,
    symbol="EURUSD",
    date_from=datetime(2024, 1, 1),
    min_profit=0
)

# Get statistics
stats = TradeService.get_trade_stats(account_id=1)
```

### SignalService
```python
from services.signal_service import SignalService

# Analyze symbol
analysis = SignalService.analyze_symbol(
    symbol="EURUSD",
    timeframe="H1",
    login=123456,
    password="password",
    server="XTBGlobal-Demo"
)

# Save signal
signal_id = SignalService.save_signal(
    account_id=1,
    symbol="EURUSD",
    signal_type="BUY",
    confidence=0.75
)
```

### OrderExecutor
```python
from execution.order_executor import OrderExecutor

# Place market order
result = OrderExecutor.place_market_order(
    account_id=1,
    symbol="EURUSD",
    order_type="BUY",
    volume=1.0,
    login=123456,
    password="password",
    server="XTBGlobal-Demo"
)

# Place order with risk management
result = OrderExecutor.place_order_with_risk(
    account_id=1,
    symbol="EURUSD",
    order_type="BUY",
    entry_price=1.0950,
    stop_loss_price=1.0930,
    account_equity=10000,
    risk_percent=2.0,
    risk_to_reward=2.0
)
```

## Troubleshooting

### MT5 Connection Issues
1. Ensure MT5 is running and not in offline mode
2. Check account number and server name
3. Verify credentials are correct
4. Check firewall settings

### Database Errors
- Database file will be created automatically in project root
- If corrupted, delete `trading.db` and restart app
- Logs are saved in `logs/` directory

### Indicator Calculation Issues
- Ensure you have sufficient historical data (at least 50 candles)
- Check symbol name is correct
- Verify timeframe is valid (M1, M5, H1, D1, etc.)

## Contributing

This is a personal trading project. Modifications and extensions are welcome for personal use.

## Disclaimer

This platform is for educational and personal use only. Trading forex/CFDs involves significant risk. Always:
- Use proper risk management
- Test strategies on demo accounts first
- Never risk more than you can afford to lose
- Consult financial advisors before trading real accounts

## License

Personal project - Not for commercial use.

## Support

For issues and questions:
1. Check logs in `logs/` directory
2. Review code comments and docstrings
3. Refer to API reference section
4. Check Phase-specific documentation

---

**Version**: 1.0.0  
**Status**: Phase 1 Complete, Phase 2-4 In Development  
**Last Updated**: 2026-03-23
