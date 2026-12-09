# MT5 Authentication - OTP/Certificate Password Required

## Error Message

```
ERROR - MT5 initialization failed: (-7, 'Unsupported authorization mode, OTP or certificate password needed')
```

This error occurs when:
1. Your MT5 account requires **Two-Factor Authentication (2FA)** or OTP
2. Your broker requires a **certificate password** for authentication
3. The account has special security settings that prevent programmatic login

---

## Why This Happens

MetaTrader5 and some brokers implement additional security measures:
- **2FA/OTP**: Two-factor authentication requires a one-time password
- **Certificate Auth**: Some brokers require certificate-based authentication
- **IP Whitelisting**: Account may only allow connections from specific IPs
- **Security Keys**: FIDO2 or hardware security keys may be required

---

## Solutions

### Option 1: Disable 2FA in MT5 (If Possible)
1. Open **MetaTrader5 terminal**
2. Go to **Tools** → **Options** → **Security**
3. Disable **Two-Factor Authentication** if available
4. Disable **OTP** if available
5. Try connecting again

### Option 2: Use WebSocket/API Gateway
Some brokers offer API gateways that bypass 2FA:
1. Contact your broker's support team
2. Ask if they offer:
   - REST API endpoints
   - WebSocket connections
   - Separate API credentials
3. Use the API instead of direct MT5 connection

### Option 3: Create a Secondary Account
1. Create a new MT5 account with your broker
2. Disable 2FA on this account
3. Use this account for trading bot/API connections
4. Keep your main account secure with 2FA enabled

### Option 4: Contact Your Broker
1. Email your broker's support team
2. Explain you need programmatic access for trading analysis
3. Ask about:
   - API access options
   - Disabling 2FA for specific accounts
   - Certificate-based authentication setup
   - Alternative connection methods

---

## Broker-Specific Notes

### XTB (Popular Broker)
- May require VPN or IP whitelisting
- Check: **Account Management** → **Connections** → **IP Settings**
- Try disabling in: **Tools** → **Options** → **Server**

### Pepperstone
- Supports API access
- Contact support for API credentials
- May have separate authentication method

### FXCM
- Has robust API documentation
- Provides REST API alternative
- No 2FA issues if using API

### Other Brokers
- Check broker documentation for API access
- Contact support for programmatic authentication
- Ask about demo account with simpler auth

---

## Technical Details

The `MT5Client.initialize()` method in the code uses:
```python
mt5.initialize(login=login, password=password, server=server, timeout=timeout)
```

This basic authentication method **cannot handle**:
- One-time passwords (OTP)
- Multi-factor authentication (MFA)
- Certificate authentication
- Hardware security keys

---

## Workarounds in Code

### Using Demo Account
Use a **demo account** (if available) that doesn't have 2FA:
1. Create/get demo account credentials
2. Use demo account in the app
3. Keep real account secure with 2FA enabled

### Manual Data Fetching
If programmatic access isn't available:
1. Export trade history from MT5 manually (CSV)
2. Import into the app's database
3. Analyze the historical data

### Alternative Data Sources
For live market data without account access:
1. Use free API services:
   - **OANDA** - Free forex data API
   - **Alpha Vantage** - Stock data API
   - **CoinGecko** - Crypto data API
2. Configure app to use these APIs instead of MT5

---

## Recommended Path Forward

**Best Option: Contact Your Broker**

Email your broker support:
```
Subject: Request for API Access or Account Modification

Dear Support Team,

I'm developing a trading analysis application using MetaTrader5. 
My account currently requires 2FA, which prevents programmatic connections.

Could you please help with one of these options:
1. Provide API credentials (REST/WebSocket)
2. Create a secondary account without 2FA
3. Whitelist IP addresses for direct MT5 connections
4. Provide documentation on certificate-based authentication

Thank you,
[Your Name]
```

---

## Verification Steps

Once you have a solution:

1. **Update Account Credentials**
   - In Accounts page, disconnect current account
   - Use new credentials (demo, API, or 2FA-disabled account)

2. **Test Connection**
   - Go to Accounts page
   - Click "Sync Trades"
   - Should show: "Synced X trades"

3. **Verify Features**
   - Trades page: View trade history
   - Analysis page: Fetch market data
   - Dashboard: View performance analytics

---

## Note

This is **not a bug in our application** - it's a security feature of MT5 and your broker. The application works perfectly with accounts that don't require 2FA or that provide API access.

---

## Status

⚠️ **Requires User Action**
- Application working correctly
- User's account has special authentication requirements
- Contact broker for access method suitable for programmatic connections

