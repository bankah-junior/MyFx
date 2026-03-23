# Installation & Setup Guide

## Prerequisites

### System Requirements
- **Windows**: Windows 7+ (MetaTrader5 is Windows-only)
- **Python**: Python 3.9 or higher
- **MetaTrader 5**: Must be installed and running
- **Internet**: For market data and order execution

### MetaTrader 5 Setup
1. Download and install MetaTrader 5 from your broker
2. Start MT5 and create/login to your account
3. Ensure account has trading enabled
4. Add symbols to Market Watch that you want to trade

## Installation Steps

### 1. Install Python Dependencies

```bash
cd D:\Coding\Python\MyFx
pip install -r requirements.txt
```

**Note**: MetaTrader5 library requires special installation:
```bash
pip install MetaTrader5
```

If you encounter issues with MetaTrader5:
- Ensure MetaTrader 5 is running before installing
- Close all MT5 windows, try again
- On some systems, restart Windows after MT5 installation

### 2. Verify Installation

Run the test script to validate setup:
```bash
python test_setup.py
```

Expected output:
```
✓ PASS: Database
✓ PASS: Imports
✓ PASS: Account Models
✓ PASS: Risk Manager
✓ PASS: Indicators
✓ PASS: Validators
✓ PASS: Signals

Total: 7/7 tests passed
ALL TESTS PASSED - APP IS READY!
```

### 3. Run the Application

```bash
streamlit run main.py
```

The app will automatically open in your browser at `http://localhost:8501`

## Configuration

### Environment Variables (Optional)

Create a `.env` file (copy from `.env.example`):

```bash
cp .env.example .env
```

Edit `.env` with your preferences:
```
DATABASE_PATH=trading.db
DEFAULT_RISK_PERCENT=2.0
MAX_DAILY_LOSS_PERCENT=5.0
TIMEZONE=UTC
```

## Troubleshooting

### MetaTrader5 Library Installation Fails

**Problem**: `pip install MetaTrader5` fails

**Solutions**:
1. Make sure MT5 is running on your system
2. Try installing with specific version:
   ```bash
   pip install MetaTrader5==5.0.46
   ```
3. On Windows, run Command Prompt as Administrator
4. Reinstall MT5 completely and try again
5. Check if port 443 is open (firewall)

### MT5 Connection Fails at Runtime

**Problem**: "Failed to initialize MT5" error

**Solutions**:
1. Start MetaTrader 5 application
2. Ensure you're logged into an account
3. Check that account is not in offline mode
4. Verify you're not using two MT5 instances with same account
5. Check firewall isn't blocking connections

### Database Errors

**Problem**: "Database is locked" or corruption

**Solutions**:
1. Close Streamlit (Ctrl+C)
2. Delete `trading.db` file
3. Restart Streamlit - database will be recreated
4. Check you don't have multiple instances of app running

### Streamlit Won't Start

**Problem**: Port 8501 already in use

**Solutions**:
1. Use different port:
   ```bash
   streamlit run main.py --server.port 8502
   ```
2. Or kill existing process:
   ```bash
   netstat -ano | findstr :8501
   taskkill /PID <PID> /F
   ```

### Dependencies Won't Install

**Problem**: pip install fails

**Solutions**:
1. Update pip:
   ```bash
   python -m pip install --upgrade pip
   ```
2. Try installing packages individually:
   ```bash
   pip install streamlit
   pip install pandas
   pip install numpy
   ```
3. If TA-Lib fails, it requires Visual C++ compiler
   - Download and install: https://visualstudio.microsoft.com/visual-cpp-build-tools/
   - Or install from wheel: `pip install ta-lib --only-binary :all:`

## System Architecture

### File Organization
```
MyFx/
├── main.py                 # Streamlit entry point
├── test_setup.py          # Validation script
├── requirements.txt        # Dependencies
├── README.md              # Main documentation
├── QUICKSTART.md          # Quick start guide
├── INSTALL.md             # This file
│
├── config/
│   ├── settings.py        # Configuration
│   └── constants.py       # Enums and constants
│
├── core/
│   ├── mt5_client.py      # MT5 connection
│   └── account.py         # Models and repositories
│
├── services/
│   ├── account_service.py # Account management
│   ├── trade_service.py   # Trade sync & filtering
│   ├── indicator_service.py # Technical indicators
│   └── signal_service.py  # Signal generation
│
├── execution/
│   ├── order_executor.py  # Order placement
│   └── risk_manager.py    # Risk calculations
│
├── database/
│   └── db.py             # SQLite management
│
├── ui/
│   ├── pages/            # Page modules (future)
│   └── components/       # UI components (future)
│
├── utils/
│   ├── logging.py        # Logging setup
│   ├── time_utils.py     # Time utilities
│   └── validators.py     # Input validation
│
├── logs/                 # Application logs
├── trading.db            # SQLite database (auto-created)
└── .env                  # Environment config (optional)
```

## Running Tests

```bash
# Full validation suite
python test_setup.py

# Run specific Streamlit pages
streamlit run main.py

# Check logs
type logs\demo.log
```

## Performance Tuning

### Database Optimization
- Database automatically uses indexes on frequently queried fields
- Consider archiving old trades to `trading_archive.db` for better performance

### MT5 Connection Pooling
- Currently uses singleton pattern (one connection)
- For scaling: implement connection pooling in core/mt5_client.py

### Indicator Caching
- Implement caching in indicator_service.py to avoid recalculation
- Store OHLC data in indicator_cache table

## Security Notes

### Credentials Storage
- **NEVER** commit passwords to version control
- Use environment variables for sensitive data
- Store credentials in MT5 system, not in code
- Consider encryption for stored credentials in Phase 2

### API Security (Future)
- When adding API layer, implement JWT authentication
- Use HTTPS/SSL for all connections
- Validate all user inputs
- Rate limit API endpoints

## Next Steps

1. ✅ Installation complete
2. Run `python test_setup.py` to verify
3. Start the app: `streamlit run main.py`
4. Add your MT5 account in the app
5. Sync trade history
6. Explore trade analysis and signal generation

## Support

- **Logs**: Check `logs/` folder for detailed errors
- **Database**: Direct access with: `sqlite3 trading.db`
- **Python REPL**: Test functions interactively:
  ```bash
  python
  >>> from services.account_service import AccountService
  >>> accounts = AccountService.get_all_accounts()
  >>> print(accounts)
  ```

---

For more details:
- See **README.md** for complete documentation
- See **QUICKSTART.md** for usage examples
- Check **test_setup.py** for code examples
