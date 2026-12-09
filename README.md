# MT5 Trading Journal & Execution Platform

A Streamlit app for running several MetaTrader 5 accounts from one place: journal and compare your trades, analyse charts with 19 indicators, generate multi-indicator signals, and place orders with risk-based sizing on one account or several at once.

![Performance dashboard](docs/screenshots/dashboard.png)

## Screenshots

| | |
|---|---|
| **Accounts: one-click Quick Connect**<br>Detects the MT5 terminals that are open and links the account they're logged into. No typing, no stored password. | **Dashboard: performance analytics**<br>Net P/L, win rate, profit factor, expectancy, drawdown and equity curve. Select several accounts to compare them side by side. |
| ![Accounts](docs/screenshots/accounts.png) | ![Dashboard](docs/screenshots/dashboard.png) |
| **Trades: journal with filters**<br>One row per position, net of commission and swap. Filter by period, symbol, side, status and result, then export to CSV. | **Analysis: charts and indicators**<br>Candles from M1 to monthly, overlays and indicator panels on one synced chart, with your own entries and exits marked. |
| ![Trades](docs/screenshots/trades.png) | ![Analysis](docs/screenshots/analysis.png) |
| **Signals: multi-indicator engine**<br>A weighted vote of every indicator with the reason for each reading, plus an ATR-based stop and target. | **Execution: orders and positions**<br>Market, limit and stop orders with optional SL/TP and risk sizing. The broker checks every order before you confirm. |
| ![Signals](docs/screenshots/signals.png) | ![Execution](docs/screenshots/execution.png) |

## Features

### Accounts
- **Quick Connect:** click *Detect from MT5* and every running terminal's logged-in account shows up, ready to link. Installed terminals that aren't open can be launched from the same screen.
- **Passwordless:** the app reuses the login MT5 already remembers. A password is only needed if the terminal hasn't saved one.
- **Many accounts, many brokers:** each account is tied to its own terminal, and the app switches between them as needed.
- **Bulk sync:** pull trades and balances for one account or several in one click.

### Dashboard & Trades
- **Accurate journal:** MT5 entry and exit deals are combined into one row per position. P/L is net of commission and swap, deposits are never counted as trades, and the totals reconcile with your MT5 balance.
- **Statistics:** win rate, profit factor, expectancy, average and largest win/loss, max drawdown, streaks, average hold time, long vs short.
- **Charts:** cumulative P/L, drawdown, and P/L by symbol, weekday, entry hour and month, plus a trade-by-trade view.
- **Compare accounts:** pick several accounts to see who leads on return, win rate, profit factor and drawdown, with a side-by-side table and one line per account on every chart. Results can be shown in money or as % of deposits, so accounts of different sizes compare fairly.

### Analysis
- **Timeframes:** M1, M5, M15, M30, H1, H4, D1, W1 and MN.
- **19 indicators:**
  - On the price chart: SMA, EMA, Bollinger Bands, Keltner Channel, Donchian Channel, Parabolic SAR, Supertrend and Ichimoku Cloud.
  - In their own panels: RSI, MACD, Stochastic, CCI, Williams %R, ADX/DMI, MFI, ROC, OBV, ATR and Volume.
  - Every parameter can be adjusted.
- **One synced chart:** price and indicator panels share the time axis, so zoom, pan and hover stay aligned.
- **Your trades on the chart:** entries and exits from one or several accounts, matched across broker symbol names.
- **Live mode:** refreshes automatically, every 5 seconds on M1.
- **Indicator readout:** a bullish/bearish/neutral reading for each indicator, with a plain-English reason.

### Signals
- **Weighted, regime-aware voting:** in a strong trend (ADX ≥ 25) trend indicators count more; in a range, oscillators count more. Group weights, threshold and voting indicators are all configurable.
- **Trade plan:** ATR-based stop loss and take profit with a chosen reward:risk.
- **Multi-timeframe:** one symbol from M1 to D1, showing whether the timeframes agree.
- **Scanner:** ranks your Market Watch symbols by signal strength.
- **History:** save signals and filter them by account.
- **Trade it:** sends a signal to Execution with side, stop and target pre-filled.

### Execution
- **Order types:** Market, Limit and Stop. The app explains when you've picked the wrong one, for example a Buy Limit above the market.
- **Stop loss / take profit (optional):**
  - Stop loss by price, by distance in points, or as a multiple of ATR.
  - Take profit by price, by points, or as a multiple of your risk (R).
- **Position sizing:**
  - Fixed lots, % of equity, or a fixed risk amount.
  - Sizing uses the symbol's real tick value, so it's correct for forex, gold, indices and crypto alike.
- **Broker check before every order:** the review dialog runs MT5's `order_check` and shows margin, loss at SL and profit at TP. Nothing is sent until you confirm.
- **One or several accounts:**
  - Choose which accounts to view, and separately which ones receive an order.
  - Each target account is sized from its own equity and checked by its own broker.
  - Symbol names are matched across brokers, for example XM `GOLD` = Darwinex `XAUUSD`.
- **Managing positions:** close fully or partially, change SL/TP, move the stop to break-even, or close all.
- **Managing pending orders:** cancel or modify them.
- **Respects broker rules:** volume step and limits, price digits, minimum stop distance, and the filling mode each symbol accepts. Rejections come back as readable messages.
- **Order log:** every order sent from the app, with its outcome.

## Getting started

### Prerequisites
- Windows with **MetaTrader 5** installed, logged in to your account(s)
- **Python 3.12** (the pinned dependency versions are tested on 3.12)
- In MT5, the **Algo Trading** button must be on (green) to place orders from the app

### Setup

```powershell
cd D:\Coding\Python\MyFx
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optionally copy `.env.example` to `.env` and adjust the settings.

### Run

```powershell
.\.venv\Scripts\python.exe -m streamlit run main.py
```

The app opens at `http://localhost:8501`.

## Usage

### 1. Connect an account
1. Open MetaTrader 5 and log in.
2. In the app, go to **💼 Accounts → Quick Connect** and click **🔍 Detect from MT5**.
3. Choose how much trade history to import, then click the link button on the detected account.

Repeat for each broker terminal. Manual entry is still available under *Manual entry (advanced)* if detection can't see a terminal.

### 2. Review performance
- **🏠 Dashboard:** pick one account for its full analytics, or several to compare them. **🔄 Sync from MT5** pulls the latest trades and balances.
- **📊 Trades:** filter the journal and download it as CSV.

### 3. Analyse and get signals
- **📈 Analysis:** pick a symbol and timeframe, add overlays and panels, and turn on **Live** for automatic refresh.
- **🎯 Signals:** analyse a single symbol, compare timeframes, or scan your watchlist. **⚡ Trade it** opens Execution with the plan pre-filled.

### 4. Place and manage orders
1. Go to **⚡ Execution** and choose the accounts to view.
2. In **New order**, choose which accounts receive the order. Then set the symbol, side, order type, SL/TP and position size.
3. Click **🔍 Review & send**. Each broker checks the order and shows margin and money at risk.
4. Confirm to send. Manage results in the **Positions** and **Pending** tabs.

> Test on a demo account first. The review step is your last chance to check an order before it reaches the market.

## Project structure

```
MyFx/
├── config/                  # Settings and constants
├── core/
│   ├── mt5_client.py        # MT5 connection wrapper (per-account terminal)
│   ├── mt5_discovery.py     # Detects running / installed MT5 terminals
│   └── account.py           # Account and Trade models + repositories
├── services/
│   ├── account_service.py   # Linking accounts, balances, credentials
│   ├── trade_service.py     # Position sync from MT5 deals, filters, statistics
│   ├── indicator_service.py # Market data + indicator registry (19 indicators)
│   └── signal_service.py    # Weighted voting, trade plans, multi-symbol analysis
├── execution/
│   ├── order_executor.py    # Order checks, sending, position & pending management
│   └── risk_manager.py      # Position sizing, stops and targets
├── database/db.py           # SQLite schema and migrations
├── ui/
│   ├── pages/               # Dashboard, Accounts, Trades, Analysis, Signals, Execution
│   └── components/          # Charts, account/symbol pickers, chart styling
├── utils/                   # Logging, encryption, validators
├── tests/                   # Test scripts
├── docs/                    # Notes and screenshots
├── main.py                  # Streamlit entry point
└── requirements.txt
```

## API reference

The services can be used outside the UI. Every MT5 call takes `login`, `password` and `server`. `password` may be `None` when the terminal has the login saved.

### Accounts
```python
from services.account_service import AccountService

accounts = AccountService.get_all_accounts()
creds = AccountService.get_credentials(account_id=1)   # login, password (or None), server, terminal_path
AccountService.refresh_balance(account_id=1)
```

### Trades
```python
from datetime import datetime
from services.trade_service import TradeService

new = TradeService.sync_trades(account_id=1, login=123456, password=None, server="Broker-Demo", days_back=90)

trades = TradeService.filter_trades(account_id=1, symbol="EURUSD", date_from=datetime(2026, 1, 1), status="closed")
stats = TradeService.get_trade_stats(None, trades)     # win_rate, profit_factor, max_drawdown, ...
```

### Indicators and signals
```python
from services.indicator_service import IndicatorService
from services.signal_service import SignalService

df = IndicatorService.get_ohlc_data("EURUSD", "M15", 300, login=123456, password=None, server="Broker-Demo")
stoch = IndicatorService.compute(df, "stoch", k=14, d=3)          # any registry key: rsi, cci, adx, ichimoku, ...
readings = IndicatorService.evaluate(df)                           # [{name, vote, reason}, ...]

result = SignalService.analyze_symbol("EURUSD", "H1", login=123456, password=None, server="Broker-Demo")
print(result["signal"], result["score"], result["plan"])           # BUY/SELL/HOLD, -1..+1, ATR stop/target

matrix = SignalService.analyze_many(["EURUSD", "GBPUSD"], ["M15", "H1", "H4"], login=123456, server="Broker-Demo")
```

### Orders
```python
from execution.order_executor import OrderExecutor, OrderTicket
from execution.risk_manager import RiskManager

ticket = OrderTicket(symbol="EURUSD", side="BUY", volume=0.10, kind="MARKET", sl=1.0800, tp=1.0950)

check = OrderExecutor.check_order(ticket, login=123456, password=None, server="Broker-Demo")
print(check["ok"], check["message"], check["margin"], check["loss_at_sl"])

if check["ok"]:
    result = OrderExecutor.send_order(account_id=1, t=ticket, login=123456, password=None, server="Broker-Demo")

# Pending orders: kind="LIMIT" or "STOP" with price=...; leave sl/tp as None for no stop/target
OrderExecutor.close_position(account_id=1, ticket=123, volume=0.05, login=123456, server="Broker-Demo")
OrderExecutor.modify_position(ticket=123, sl=1.0850, tp=None, login=123456, server="Broker-Demo")

# Lots for a 1% risk, using the symbol's value of a 1.0 price move per lot (tick_value / tick_size)
lots = RiskManager.calculate_position_size_by_risk(10_000, 1.0, entry_price=1.0900, stop_loss_price=1.0850,
                                                   pip_value=100_000, volume_step=0.01)
```

## Troubleshooting

| Problem | What to do |
|---|---|
| *Detect from MT5* finds nothing | Make sure the terminal is open and logged in, then click Detect again. Installed terminals that aren't running are listed with a button to open them. |
| Orders are rejected with "Algo Trading is off" | Click the **Algo Trading** button in the MT5 toolbar so it turns green. |
| "Symbol isn't available on this account" | Brokers name instruments differently (`GOLD` vs `XAUUSD`, `EURUSDm`). Pick the symbol from the dropdown, which lists your broker's own names. |
| Trades or balances look out of date | Click **🔄 Sync from MT5** on the Dashboard, or use **Accounts → Sync Trades**. |
| Running the test scripts fails with `UnicodeEncodeError` | Run them with UTF-8 console output: `$env:PYTHONIOENCODING = "utf-8"`. |
| Database problems | The SQLite file is `trading.db` in the project root; migrations run automatically on start. Logs are in `logs/`. |

## Disclaimer

This platform is for educational and personal use only. Trading forex and CFDs carries significant risk. Always:
- Use proper risk management
- Test on demo accounts first
- Never risk more than you can afford to lose
- Consult a financial adviser before trading real money

## License

Released under the [MIT License](LICENSE). The software comes with no warranty: you are responsible for any trades it places.

---

**Version:** 1.0.0 · **Last updated:** 2026-12-09
