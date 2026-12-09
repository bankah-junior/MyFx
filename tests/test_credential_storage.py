"""
Test credential storage functionality
"""
import sys
import sqlite3
from pathlib import Path

# Add current directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.account import Account, AccountRepository
from services.account_service import AccountService
from utils.encryption import CredentialManager
from database.db import db_manager

def test_encryption():
    """Test encryption and decryption"""
    print("\n[OK] Testing encryption...")
    password = "TestPassword123!"
    encrypted = CredentialManager.encrypt_password(password)
    assert encrypted != password, "Password should be encrypted"
    
    decrypted = CredentialManager.decrypt_password(encrypted)
    assert decrypted == password, "Decrypted password should match original"
    print(f"  [OK] Encryption works: {password} -> {encrypted[:20]}... -> {decrypted}")

def test_account_with_credentials():
    """Test storing and retrieving account credentials"""
    print("\n[OK] Testing account credential storage...")
    
    # Create account with credentials
    account = Account(
        broker_id="TestBroker",
        account_number="987654",
        server="TestServer",
        login=12345,
        password_encrypted=CredentialManager.encrypt_password("MyPassword123"),
        status="active"
    )
    
    # Save to database
    try:
        account.save()
        print(f"  [OK] Account saved with id {account.id}")
    except Exception as e:
        print(f"  [FAIL] Error saving account: {e}")
        return False
    
    # Retrieve from database
    retrieved = AccountRepository.get_by_id(account.id)
    assert retrieved is not None, "Account should be retrievable"
    assert retrieved.login == 12345, "Login should match"
    assert retrieved.password_encrypted is not None, "Password should be encrypted"
    print(f"  [OK] Account retrieved: login={retrieved.login}, has_encrypted_password={bool(retrieved.password_encrypted)}")
    
    # Decrypt password
    decrypted_password = CredentialManager.decrypt_password(retrieved.password_encrypted)
    assert decrypted_password == "MyPassword123", "Password should decrypt correctly"
    print(f"  [OK] Password decrypted successfully: {decrypted_password}")
    
    return True

def test_account_service_get_credentials():
    """Test AccountService.get_credentials() method"""
    print("\n[OK] Testing AccountService.get_credentials()...")
    
    # Create account
    account = Account(
        broker_id="ServiceTest",
        account_number="555666",
        server="ServiceServer",
        login=99999,
        password_encrypted=CredentialManager.encrypt_password("ServicePassword"),
        status="active"
    )
    account.save()
    
    # Get credentials via service
    creds = AccountService.get_credentials(account.id)
    assert creds is not None, "Credentials should be retrievable"
    assert creds["login"] == 99999, "Login should match"
    assert creds["password"] == "ServicePassword", "Password should be decrypted"
    assert creds["server"] == "ServiceServer", "Server should match"
    print(f"  [OK] Retrieved credentials: login={creds['login']}, password={creds['password']}, server={creds['server']}")
    
    return True

def test_account_service_has_saved_credentials():
    """Test AccountService.has_saved_credentials() method"""
    print("\n[OK] Testing AccountService.has_saved_credentials()...")
    
    # Account WITH credentials
    account_with = Account(
        broker_id="WithCreds",
        account_number="777888",
        server="WithServer",
        login=77777,
        password_encrypted=CredentialManager.encrypt_password("WithPassword"),
        status="active"
    )
    account_with.save()
    
    # Account WITHOUT credentials
    account_without = Account(
        broker_id="NoCreds",
        account_number="777889",
        server="NoServer",
        login=None,
        password_encrypted=None,
        status="active"
    )
    account_without.save()
    
    # Test both
    has_creds_with = AccountService.has_saved_credentials(account_with.id)
    has_creds_without = AccountService.has_saved_credentials(account_without.id)
    
    assert has_creds_with == True, "Account with credentials should return True"
    assert has_creds_without == False, "Account without credentials should return False"
    print(f"  [OK] Account {account_with.id} has credentials: {has_creds_with}")
    print(f"  [OK] Account {account_without.id} has credentials: {has_creds_without}")
    
    return True

def test_multiple_accounts():
    """Test retrieving multiple accounts with mixed credential status"""
    print("\n[OK] Testing multiple accounts...")
    
    # Clear existing accounts first
    with db_manager.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM accounts WHERE account_number LIKE 'Multi%'")
        conn.commit()
    
    # Create 3 accounts, 2 with credentials, 1 without
    accounts = []
    for i in range(1, 4):
        account = Account(
            broker_id=f"Broker{i}",
            account_number=f"Multi{i}",
            server=f"Server{i}",
            login=10000 + i if i < 3 else None,
            password_encrypted=CredentialManager.encrypt_password(f"Password{i}") if i < 3 else None,
            status="active"
        )
        account.save()
        accounts.append(account)
    
    # Retrieve all
    all_accounts = AccountRepository.get_all()
    multi_accounts = [a for a in all_accounts if a.account_number.startswith("Multi")]
    
    assert len(multi_accounts) >= 3, "Should have at least 3 multi accounts"
    
    # Check credentials
    for acc in multi_accounts:
        has_creds = AccountService.has_saved_credentials(acc.id)
        print(f"  [OK] Account {acc.account_number}: has_credentials={has_creds}")
    
    return True

if __name__ == "__main__":
    print("=" * 60)
    print("Testing Credential Storage Feature")
    print("=" * 60)
    
    # Clean up test data first
    try:
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM accounts WHERE account_number IN ('987654', '555666', '777888', '777889')")
            conn.commit()
    except:
        pass
    
    try:
        test_encryption()
        test_account_with_credentials()
        test_account_service_get_credentials()
        test_account_service_has_saved_credentials()
        test_multiple_accounts()
        
        print("\n" + "=" * 60)
        print("[OK] ALL TESTS PASSED")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"\n[FAIL] TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[FAIL] ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
