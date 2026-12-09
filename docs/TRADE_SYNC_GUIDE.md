# 📊 Trade History Sync Guide

## Overview

To view your trade history in the Trades page, you must first sync your trades from MT5. This guide explains how to do it.

---

## Step-by-Step Instructions

### 1. **Connect Your MT5 Account**
   - Go to **💼 Accounts** page
   - Click on the **"Connect Account"** tab
   - Enter your MT5 credentials:
     - Broker ID (e.g., XTB, Pepperstone)
     - MT5 Account Number
     - MT5 Server (e.g., XTBGlobal-Demo)
     - MT5 Login
     - MT5 Password
   - Click **🔐 Connect Account**
   - You should see success message ✅

### 2. **Sync Trade History**
   - Still in **💼 Accounts** page
   - Click on the **"Sync Trades"** tab
   - Select the account you want to sync
   - Adjust **Days of History** slider (default: 90 days)
   - Enter your MT5 credentials again:
     - MT5 Login
     - MT5 Password
     - MT5 Server (pre-filled)
   - Click **🔄 Sync Trades Now**
   - Wait for sync to complete

### 3. **View Your Trades**
   - Go to **📊 Trades** page
   - Your synced trades will appear in the table
   - Use filters to find specific trades:
     - **Symbol** - Filter by currency pair (e.g., EURUSD)
     - **From/To Date** - Time period
     - **Min/Max Profit** - Profit range
     - **Status** - Open/Closed trades

---

## What Happens During Sync

1. **Connection**: Connects to your MT5 account using login credentials
2. **Fetch**: Retrieves trade history from the last N days
3. **Convert**: Transforms MT5 deals into Trade objects
4. **Store**: Saves trades to local SQLite database
5. **Deduplicate**: Avoids duplicate trades (uses ticket number)

**Result**: All your trades from the selected period are now available locally

---

## Viewing Trade Statistics

After syncing trades, the **Trades** page displays:

- **Total Trades** - Number of trades synced
- **Win Rate** - Percentage of winning trades
- **Total Profit** - Net profit/loss
- **Profit Factor** - Gross profit / Gross loss (>1.5 is good)
- **Gross Profit & Loss** - Sum of wins and losses
- **Largest Win/Loss** - Best and worst trade
- **Performance by Symbol** - Stats per currency pair

---

## Troubleshooting

### ❌ "Failed to connect to MT5"
- **Causes**: Wrong credentials, MT5 not running, wrong server
- **Fix**: 
  - Check MT5 credentials are correct
  - Ensure MT5 terminal is running on your computer
  - Try different server address (check in MT5 terminal: Tools → Options → Server)

### ❌ "No new trades found"
- **Causes**: No trades in selected period, all trades already synced
- **Fix**: 
  - Check the date range is correct
  - Try syncing more days (increase slider)
  - Verify trades exist in your MT5 terminal

### ❌ "Sync failed: Connection timeout"
- **Causes**: Network issue, MT5 connection problem
- **Fix**: 
  - Check internet connection
  - Restart MT5 terminal
  - Try again in a few moments

### ℹ️ "0 trades synced" but you have trades in MT5
- **Causes**: Trades already synced previously, wrong date range
- **Fix**:
  - Trades are deduplicated by ticket number (no duplicates)
  - Use the Trades page to view previously synced trades
  - Check the date filters in Trades page

---

## Multi-Account Sync

1. Each account syncs independently
2. Trades are stored with account ID for isolation
3. In **Trades** page, select the account from dropdown
4. Only that account's trades display

---

## Data Persistence

- **Local Storage**: Trades saved in SQLite database (`trading.db`)
- **No Cloud**: All trades stored on your computer
- **Backup**: Consider backing up `trading.db` regularly
- **Privacy**: Credentials never stored (requested each sync)

---

## Performance Tips

- **First Sync**: May take longer if syncing 6-12 months of history
- **Incremental**: Subsequent syncs only get new trades (faster)
- **Filters**: Use filters to narrow down large trade sets
- **Date Range**: In Trades page, filter by date to speed up analysis

---

## Next Steps

After syncing trades, explore:

1. **📊 Trades Page** - View and filter all synced trades
2. **📈 Analysis Page** - Technical analysis on symbols
3. **📉 Dashboard** - Performance analytics and equity curves

---

## FAQ

**Q: Do I need to sync every day?**  
A: No, only when you want latest trades. Sync daily/weekly for frequent traders.

**Q: Are my credentials saved?**  
A: No, credentials are requested fresh each sync for security.

**Q: Can I sync the same trades twice?**  
A: No, duplicate trades prevented using ticket number as unique key.

**Q: How far back can I sync?**  
A: MT5 history depends on your broker, typically 1-2 years.

**Q: What if I change my MT5 password?**  
A: Just use new password next time you sync. Previous credentials not stored.

