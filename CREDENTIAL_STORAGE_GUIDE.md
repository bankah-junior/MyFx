# Credential Storage Implementation Guide

## Overview
Users can now save their MT5 account credentials securely so they don't have to re-enter them repeatedly when accessing features like Trade Sync and Technical Analysis.

## Features Implemented

### 1. **Encrypted Credential Storage**
- Credentials are encrypted using **Fernet symmetric encryption** (from `cryptography` library)
- Passwords are stored encrypted in the database (`password_encrypted` column)
- Login numbers are stored plainly for reference (`login` column)
- Encryption key is generated once and stored in `.credentials_key` file

### 2. **Account Connection Form** (Accounts Page)
- New checkbox: **"💾 Save credentials for later use"**
- When checked, credentials are encrypted and saved during account setup
- Users see a confirmation message when credentials are saved

### 3. **Trade Sync Page** (Accounts Page)
- New checkbox: **"Use saved credentials"**
- When checked, it auto-populates the login, password, and server fields if they exist
- Falls back to manual entry if no credentials are saved for the account
- Users can still override saved credentials if needed

### 4. **Analysis Page** (Technical Analysis Page)
- Automatically detects saved credentials when an account is selected
- If credentials are saved, they are auto-populated for chart analysis
- If no credentials are saved, shows a manual entry form before analyzing

### 5. **AccountService Enhancements**
New methods in `services/account_service.py`:

```python
# Get decrypted credentials for an account
credentials = AccountService.get_credentials(account_id)
# Returns: {"login": 12345, "password": "...", "server": "..."}

# Check if account has saved credentials
has_creds = AccountService.has_saved_credentials(account_id)
# Returns: True/False
```

## Database Changes

### Migration Applied
The following columns were added to the `accounts` table:
- `login` (INTEGER) - MT5 login number
- `password_encrypted` (TEXT) - Encrypted password

### Auto-Migration
The system automatically adds these columns to existing databases when you run the app. If the columns already exist, no action is taken.

## Security Considerations

### ✓ What's Secure
- **Passwords are encrypted** at rest in the database using Fernet (symmetric)
- **Encryption key is local** - stored in `.credentials_key` file
- **Local storage only** - credentials never sent to external servers
- **No plaintext logs** - passwords are never logged

### ⚠️ What to Be Aware Of
- **Encryption is symmetric** - if someone gains access to both the database and `.credentials_key` file, they can decrypt passwords
- **Local system security** - relies on OS-level file permissions for `.credentials_key`
- **No expiration** - saved credentials don't expire; users should update them if changed
- **Session transmission** - Streamlit transmits form data unencrypted over HTTP (use HTTPS in production)

### 🔒 Recommendations for Production
1. **Use HTTPS** - Streamlit should be deployed behind HTTPS proxy
2. **Secure `.credentials_key`** - Store in system keyring instead of file (Phase 4 enhancement)
3. **Credential rotation** - Add UI for users to update/delete saved credentials
4. **Audit logging** - Log when credentials are used (in progress)

## Usage Examples

### Example 1: Save Credentials on Account Connect
```
1. User goes to "Accounts" page
2. Enters: Broker ID, Account Number, Server, Login, Password
3. Checks "💾 Save credentials for later use"
4. Clicks "🔐 Connect Account"
5. Message appears: "💾 Credentials saved securely. You won't need to enter them again."
```

### Example 2: Use Saved Credentials for Trade Sync
```
1. User goes to "Accounts" > "Sync Trades" tab
2. Selects account from dropdown
3. Checks "Use saved credentials"
4. Login, Password, Server fields auto-populate
5. Clicks "🔄 Sync Trades Now"
```

### Example 3: Use Saved Credentials for Analysis
```
1. User goes to "Analysis" page
2. Selects account with saved credentials
3. Selects symbol and timeframe
4. Clicks "📊 Analyze"
5. Data is fetched using saved credentials (no manual entry needed)
```

### Example 4: Manual Entry Override
```
1. User selects account but doesn't check "Use saved credentials"
2. Manual entry form appears
3. User enters different credentials if needed
4. Analysis proceeds with manually entered credentials
```

## Files Modified

### Core Changes
- `database/db.py` - Added migration system and credential columns
- `core/account.py` - Updated Account model with login/password_encrypted fields
- `services/account_service.py` - Added credential retrieval methods

### UI Changes
- `ui/pages/accounts.py` - Added "Save credentials" checkbox and auto-population
- `ui/pages/analysis.py` - Added saved credential detection and fallback

### New Files
- `utils/encryption.py` - CredentialManager class (already existed)

## Testing

### Test Coverage
All credential storage features are tested in `test_credential_storage.py`:
- ✓ Encryption and decryption
- ✓ Account credential storage and retrieval
- ✓ AccountService methods
- ✓ Multiple accounts with mixed credential status

### Running Tests
```bash
python test_credential_storage.py
```

### Expected Output
```
✓ ALL TESTS PASSED
```

## Troubleshooting

### Issue: "No saved credentials found for this account"
**Cause**: Account was added without checking the save credentials checkbox
**Solution**: 
1. Update saved credentials or
2. Delete the account and re-add with credentials saved

### Issue: Encryption key file is missing
**Cause**: `.credentials_key` file was deleted
**Solution**: 
1. A new key is automatically generated on next use
2. Old credentials will become unrecoverable
3. Users need to update saved credentials

### Issue: Password decryption fails
**Cause**: Corrupted encryption key or encrypted password
**Solution**:
1. Delete `.credentials_key` and `.credentials_key.backup` files
2. Re-save credentials for affected accounts

## Future Enhancements (Phase 4)

- [ ] Credential update form (change saved password)
- [ ] Credential deletion (clear saved credentials)
- [ ] System keyring integration (replace file-based key storage)
- [ ] Credential expiration policies
- [ ] Audit logging (log when credentials are used)
- [ ] Multi-user support (per-user credential encryption)

## API Reference

### CredentialManager (utils/encryption.py)
```python
# Encrypt a password
encrypted = CredentialManager.encrypt_password("MyPassword")

# Decrypt a password
password = CredentialManager.decrypt_password(encrypted)

# Test encryption works
is_working = CredentialManager.test_encryption()
```

### AccountService (services/account_service.py)
```python
# Add account with optional credential saving
account = AccountService.add_account(
    broker_id="XTB",
    account_number="123456",
    server="XTBGlobal-Demo",
    login=12345,
    password="MyPassword",
    save_credentials=True  # NEW parameter
)

# Get decrypted credentials
creds = AccountService.get_credentials(account_id)
# Returns: {"login": 12345, "password": "...", "server": "..."}

# Check if credentials are saved
has_saved = AccountService.has_saved_credentials(account_id)
# Returns: True/False
```

## Summary
✅ **Complete** - Credential storage is fully implemented, tested, and integrated across all pages. Users can now save their account credentials securely and reuse them without re-entering them repeatedly.
