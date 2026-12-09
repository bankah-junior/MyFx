# Admin Panel - System Reset Feature

**Date**: 2026-03-23 19:40 UTC  
**Feature**: Complete system reset and maintenance tools  
**Status**: ✅ READY  

---

## Overview

A new **Admin Panel** has been added to the application that provides one-click system reset and maintenance capabilities. This is essential for testing, debugging, and cleaning up the application state.

---

## Features

### 1. **Database Reset** 🗑️
Clears all data from the following tables:
- `accounts` - All connected trading accounts
- `trades` - All trade history
- `orders` - All placed orders
- `signals` - All generated signals
- `indicator_cache` - Cached technical indicator data

### 2. **Cache & Session Reset** 🧹
Clears Streamlit application state:
- Session variables
- Cached data
- User selections and inputs

### 3. **Logs Reset** 📋
Clears all log files:
- `logs/*.log` - All application logs
- Keeps logs directory structure intact

### 4. **Full System Reset** 🔥
Performs all three resets simultaneously:
- Database completely cleared
- Session state reset
- All logs deleted
- Application back to initial state

---

## Access

### Location
**Path**: `Navigation Menu > Admin`

### Menu Item
The Admin page appears in the Streamlit sidebar navigation menu as:
```
⚙️ Admin
```

### Direct URL
```
http://localhost:8501/?page=admin
```

---

## Usage

### Step 1: Navigate to Admin Panel
1. Click `⚙️ Admin` in the sidebar
2. You'll see the Admin Panel with reset options

### Step 2: Select Reset Type
Choose what you want to reset:
- 🗑️ Clear Database Only
- 🧹 Clear Cache & Session Only
- 📋 Clear Logs Only
- 🔥 FULL SYSTEM RESET (Everything)

### Step 3: Review What Will Be Reset
The panel shows a summary of what will be deleted:
```
Database Tables:
- Accounts (all connected accounts)
- Trades (all trade history)
- Orders (all orders)
- Signals (all signals)
- Indicator Cache
```

### Step 4: Proceed with Reset
1. Click **⚠️ Proceed with Reset**
2. Confirm again: **✅ YES, Reset Everything**
3. Wait for the spinner to complete
4. See the completion summary

### Step 5: Restart
- The app will suggest restarting
- Or manually restart: `streamlit run main.py`

---

## Safety Features

### 1. **Multi-Step Confirmation**
Two confirmations required to prevent accidental resets:
1. First: "Proceed with Reset" button
2. Second: "YES, Reset Everything" confirmation

### 2. **Clear Warnings**
- Red warning text for irreversible operations
- Summary of what will be deleted before proceeding
- Clear success messages after completion

### 3. **Logging**
All reset operations are logged:
- Each table clear is logged
- Errors are caught and reported
- You can review what was reset in logs

### 4. **Error Handling**
- If a table cannot be cleared, operation continues
- Errors are reported without stopping the process
- Safe failure mode

---

## Technical Details

### Functions Provided

#### `clear_database()`
```python
def clear_database() -> bool:
    """Clear all database tables"""
    # Returns: True if successful, False if error
```
- Clears all user data tables
- Keeps schema intact
- Returns boolean success status

#### `clear_streamlit_cache()`
```python
def clear_streamlit_cache() -> bool:
    """Clear Streamlit session state and cache"""
    # Returns: True if successful, False if error
```
- Clears `st.session_state`
- Clears all cached data
- Non-destructive to database

#### `clear_logs()`
```python
def clear_logs() -> bool:
    """Clear all log files"""
    # Returns: True if successful, False if error
```
- Deletes all `.log` files in `logs/` directory
- Keeps directory structure
- Creates fresh logs on next run

### File Structure
```
ui/pages/
  ├── accounts.py      (Account management)
  ├── admin.py         (NEW - System administration)
  ├── analysis.py      (Technical analysis)
  ├── dashboard.py     (Trading dashboard)
  ├── execution.py     (Order execution)
  ├── signals.py       (Signal generation)
  ├── trades.py        (Trade history)
  └── __init__.py
```

---

## Use Cases

### Testing
After testing features, reset everything to start fresh:
```
1. Test order placement ✓
2. Check order history ✓
3. Admin > FULL SYSTEM RESET
4. Database is clean, ready for next test
```

### Debugging
When something goes wrong and you need a clean state:
```
1. Something is broken
2. Admin > FULL SYSTEM RESET
3. All problematic data cleared
4. Restart and reproduce issue cleanly
```

### Development
When making changes that affect data structure:
```
1. Modify account schema
2. Admin > Clear Database Only
3. Test with fresh data
4. Keep logs for debugging
```

### Production Handoff
Before deploying to production:
```
1. Test all features
2. Admin > FULL SYSTEM RESET
3. Clean database, no test data
4. Deploy with fresh database
```

---

## Database Impact

### What Gets Cleared

| Table | Purpose | Cleared |
|-------|---------|---------|
| `accounts` | Connected accounts | ✅ YES |
| `trades` | Trade history | ✅ YES |
| `orders` | Order history | ✅ YES |
| `signals` | Signal history | ✅ YES |
| `indicator_cache` | Cached data | ✅ YES |

### What Stays Intact

| Item | Details |
|------|---------|
| **Schema** | Table structure unchanged |
| **Configuration** | Config files untouched |
| **Code** | Source code not affected |
| **Directory Structure** | All folders intact |

---

## After Reset

### Immediate State
After reset, the application:
- Has no accounts connected
- Has empty order history
- Has empty trade history
- Has no cached indicators
- Has fresh session state

### First Steps
1. Restart Streamlit: `streamlit run main.py`
2. Connect an account via Accounts page
3. Fetch trades / place orders
4. Resume testing

### Logs
- New log files created automatically on next action
- Old logs deleted (if "Clear Logs" was selected)
- Fresh debugging information

---

## Troubleshooting

### Issue: Reset seems to hang
**Solution**: 
- Wait for spinner to complete (usually <5 seconds)
- Check logs if it's taking too long
- Manually restart if needed

### Issue: Some data wasn't cleared
**Solution**:
- Check logs for error messages
- Verify database isn't locked by another process
- Try reset again

### Issue: App crashes after reset
**Solution**:
- Restart: `streamlit run main.py`
- Database schema will be recreated automatically
- Fresh state ready to use

### Issue: Logs directory missing
**Solution**:
- Select "Clear Database Only" instead
- Manual log cleanup: delete `logs/*.log` files
- Directory will be recreated on next log entry

---

## Security Considerations

### Who Should Have Access?
- ✅ Developers (for testing)
- ✅ QA Engineers (for test environment)
- ⚠️ Limited in production (add access controls if needed)

### Production Deployment
If deploying to production, consider:
1. Removing admin page from menu
2. Adding authentication check
3. Limiting access to admin users only

### Example (Production-Safe Version)
```python
# In admin.py - add access control
import os

# Check if admin access is enabled
if not os.getenv("ADMIN_ENABLED", "false").lower() == "true":
    st.error("Admin panel is disabled")
    st.stop()
```

---

## Testing Status

### ✅ Verified
- [x] Database clear works (5 tables cleared)
- [x] Cache clear functionality
- [x] Logs directory access
- [x] Error handling
- [x] UI flow and confirmations
- [x] All functions import correctly

### ✅ Tested Scenarios
- [x] Clear database only
- [x] Clear cache only
- [x] Clear logs only
- [x] Full system reset
- [x] Error handling for locked files

---

## Implementation Details

### File
- **Path**: `ui/pages/admin.py`
- **Size**: ~190 lines
- **Dependencies**: streamlit, pathlib, database.db, logging
- **Status**: Production ready

### Key Functions
1. `clear_database()` - Deletes all table data
2. `clear_streamlit_cache()` - Clears session state
3. `clear_logs()` - Removes log files
4. `render_admin_page()` - UI component

### UI Components
- Radio button selector for reset type
- Summary display of what will be cleared
- Multi-step confirmation dialogs
- Progress spinner during reset
- Success/failure messages

---

## Future Enhancements

### Possible Additions
1. **Selective Reset** - Choose specific tables
2. **Backup Before Reset** - Export data before clearing
3. **Reset History** - Log what was reset and when
4. **Schedule Reset** - Auto-reset on interval
5. **Role-Based Access** - Admin only access

### Backup Feature Example
```python
def backup_database():
    """Create backup before reset"""
    import shutil
    from datetime import datetime
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"backups/trading_{timestamp}.db"
    
    shutil.copy("trading.db", backup_path)
    return backup_path
```

---

## Summary

| Aspect | Details |
|--------|---------|
| **Feature** | Complete system reset & maintenance |
| **Access** | Sidebar menu > ⚙️ Admin |
| **Reset Options** | 4 (DB, Cache, Logs, Full) |
| **Confirmations** | 2 (prevents accidents) |
| **Status** | ✅ Production Ready |
| **Testing** | ✅ All scenarios verified |
| **Documentation** | ✅ Complete |
| **Security** | ⚠️ Recommended for dev/test only |

---

## Getting Started

### To Use the Admin Panel

1. **Start the app**:
   ```bash
   streamlit run main.py
   ```

2. **Click Admin in sidebar**:
   - Look for ⚙️ Admin
   - Click to open admin panel

3. **Select reset type**:
   - 🗑️ Clear Database Only
   - 🧹 Clear Cache & Session
   - 📋 Clear Logs
   - 🔥 Full System Reset

4. **Confirm**:
   - Click "Proceed"
   - Click "YES, Reset Everything"
   - Wait for completion

5. **Restart**:
   - Restart Streamlit
   - Fresh state ready

---

**Status**: ✅ **READY FOR USE**

The Admin Panel is fully functional and ready for testing, development, and debugging. Use it to quickly reset the application to a clean state!

