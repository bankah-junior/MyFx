# MT5 Trading Platform - Quick Start Guide

## 🚀 Getting Started in 5 Minutes

### Step 1: Install Dependencies
```bash
cd D:\Coding\Python\MyFx
pip install -r requirements.txt
```

### Step 2: Run the App
```bash
streamlit run main.py
```

The app will open at `http://localhost:8501`

### Step 3: Add Your First Account
1. Click on **💼 Accounts** in the sidebar
2. Enter your MT5 credentials:
   - **Broker ID**: XTB (or your broker)
   - **Account Number**: Your MT5 account number
   - **MT5 Server**: Your broker's server (e.g., XTBGlobal-Demo)
   - **MT5 Login**: Your login number
   - **MT5 Password**: Your password
3. Click **Connect Account**

### Step 4: Sync Trade History
Once your account is connected:
1. The app will automatically fetch your trade history
2. Go to **📊 Trades** to view your trades
3. Use filters to find specific trades

### Step 5: Analyze & Generate Signals
1. Go to **📈 Analysis** and select a symbol
2. View technical indicators (RSI, MACD, Bollinger Bands, etc.)
3. Check **🎯 Signals** for BUY/SELL recommendations

## 📋 What's Ready Now (Phase 1)

✅ **Multi-Account Management**
- Add and manage multiple MT5 accounts
- Real-time balance and equity tracking
- Automatic account sync

✅ **Trade History**
- Fetch all historical trades from MT5
- Store locally in SQLite database
- View trade details

✅ **Core Services**
- Account management service
- Trade sync and repository
- Technical indicator calculations
- Signal generation engine
- Order execution framework
- Risk management module

✅ **Database**
- SQLite with normalized schema
- Accounts, trades, signals, orders tables
- Automatic schema initialization

## 🔧 Code Structure

### Quick Navigation

**Add Account Logic**: `services/account_service.py`
```python
from services.account_service import AccountService
account = AccountService.add_account(...)
```

**Sync Trades**: `services/trade_service.py`
```python
from services.trade_service import TradeService
TradeService.sync_trades(account_id=1, login=123, password="...", server="...")
```

**Calculate Indicators**: `services/indicator_service.py`
```python
from services.indicator_service import IndicatorService
indicators = IndicatorService.calculate_all_indicators(df)
```

**Generate Signals**: `services/signal_service.py`
```python
from services.signal_service import SignalService
signal = SignalService.analyze_symbol("EURUSD", timeframe="H1")
```

**Execute Orders**: `execution/order_executor.py`
```python
from execution.order_executor import OrderExecutor
OrderExecutor.place_market_order(account_id=1, symbol="EURUSD", ...)
```

**Risk Management**: `execution/risk_manager.py`
```python
from execution.risk_manager import RiskManager
trade_plan = RiskManager.get_trade_plan(entry=1.0950, sl=1.0930, ...)
```

## 📊 Database Schema

### Accounts Table
```sql
CREATE TABLE accounts (
    id INTEGER PRIMARY KEY,
    broker_id TEXT,
    account_number TEXT UNIQUE,
    server TEXT,
    status TEXT,
    balance REAL,
    equity REAL,
    margin REAL,
    ...
);
```

### Trades Table
```sql
CREATE TABLE trades (
    id INTEGER PRIMARY KEY,
    account_id INTEGER,
    ticket INTEGER UNIQUE,
    symbol TEXT,
    direction TEXT,
    open_time TIMESTAMP,
    close_time TIMESTAMP,
    open_price REAL,
    close_price REAL,
    volume REAL,
    profit REAL,
    ...
);
```

### Signals Table
```sql
CREATE TABLE signals (
    id INTEGER PRIMARY KEY,
    account_id INTEGER,
    symbol TEXT,
    signal_type TEXT,
    indicator_values TEXT,
    confidence REAL,
    ...
);
```

### Orders Table
```sql
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    account_id INTEGER,
    symbol TEXT,
    order_type TEXT,
    price REAL,
    volume REAL,
    status TEXT,
    ...
);
```

## 🎯 Common Tasks

### View All Trades
```python
from services.account_service import AccountService
from services.trade_service import TradeService

accounts = AccountService.get_all_accounts()
for account in accounts:
    trades = TradeService.get_trades(account.id)
    print(f"Account {account.account_number}: {len(trades)} trades")
```

### Filter Trades by Symbol
```python
trades = TradeService.filter_trades(
    account_id=1,
    symbol="EURUSD",
    min_profit=0  # Only winning trades
)
```

### Get Trade Statistics
```python
stats = TradeService.get_trade_stats(account_id=1)
print(f"Win Rate: {stats['win_rate']}%")
print(f"Total Profit: {stats['total_profit']}")
print(f"Profit Factor: {stats['profit_factor']}")
```

### Calculate Position Size
```python
from execution.risk_manager import RiskManager

size = RiskManager.calculate_position_size_by_risk(
    account_equity=10000,
    risk_percent=2.0,
    entry_price=1.0950,
    stop_loss_price=1.0930
)
print(f"Position Size: {size} lots")
```

### Place Order with Risk Management
```python
from execution.order_executor import OrderExecutor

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

## 🔍 Troubleshooting

### "Failed to initialize MT5"
- Make sure MT5 is running (check taskbar)
- Verify MT5 is not in offline mode
- Check firewall/antivirus isn't blocking

### "Account already exists"
- Account was already added previously
- Check 💼 Accounts page for existing accounts

### "No data for symbol"
- Symbol might not be tradeable on your account
- Check symbol spelling (e.g., EURUSD not EUR/USD)
- Try adding symbol to Market Watch in MT5

### Database Issues
- Delete `trading.db` file to reset database
- App will recreate it automatically
- Check `logs/` folder for detailed errors

## 📈 Next Steps

**Phase 2 Coming Soon:**
- Complete trade filtering UI
- Chart visualization with indicators
- Signal history and backtesting

**Phase 3 Coming Soon:**
- Order execution UI with confirmations
- Multi-account order broadcasting
- Performance analytics

**Phase 4 Coming Soon:**
- Automatic signal execution
- Advanced backtesting framework
- Notifications (Discord, Email)

## 💡 Tips

1. **Test on Demo Account First**: Always test strategies on a demo account before using real money
2. **Monitor Logs**: Check `logs/` folder for detailed operation logs
3. **Use Risk Management**: Always set stop-loss and position size
4. **Regular Backups**: Backup your `trading.db` file periodically
5. **Update MT5**: Keep MetaTrader 5 updated for best compatibility

## 📞 Support

For issues:
1. Check `logs/` directory for error messages
2. Review function docstrings in relevant module
3. Test functions in Python REPL first
4. Verify MT5 connection with test script

---

**Happy Trading! 📊**

Remember: Past performance does not guarantee future results. Trade responsibly!
