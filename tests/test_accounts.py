"""
Account Connection Test Script - Validates account management functionality
Run this to test account add/remove/sync operations without Streamlit
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.account_service import AccountService
from core.account import AccountRepository
from utils.logging import setup_logging

logger = setup_logging("account_test")

def print_section(title):
    """Print a formatted section header"""
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

def test_account_retrieval():
    """Test retrieving accounts from database"""
    print_section("TEST: Account Retrieval")
    
    try:
        accounts = AccountRepository.get_all()
        print(f"[OK] Retrieved {len(accounts)} account(s)")
        
        for account in accounts:
            print(f"\n  Account: {account.account_number}")
            print(f"  Broker: {account.broker_id}")
            print(f"  Server: {account.server}")
            print(f"  Status: {account.status}")
            print(f"  Balance: ${account.balance:,.2f}")
            print(f"  Equity: ${account.equity:,.2f}")
            print(f"  Margin: ${account.margin:,.2f}")
            print(f"  Leverage: 1:{account.leverage}")
        
        return True
    except Exception as e:
        print(f"[FAIL] Error retrieving accounts: {e}")
        return False

def test_account_creation():
    """Test creating a test account (database only)"""
    print_section("TEST: Account Creation")
    
    try:
        from core.account import Account
        
        # Create test account (without MT5 connection)
        test_account = Account(
            broker_id="TEST",
            account_number="999999999",
            server="test-demo",
            balance=10000.00,
            equity=10000.00,
            margin=0.00,
            margin_free=10000.00,
            leverage=100,
            status="active"
        )
        
        # Try to save
        account_id = test_account.save()
        print(f"✓ Test account created with ID: {account_id}")
        print(f"  Account Number: {test_account.account_number}")
        print(f"  Balance: ${test_account.balance:,.2f}")
        
        # Retrieve it
        retrieved = AccountRepository.get_by_id(account_id)
        if retrieved:
            print(f"✓ Successfully retrieved test account from database")
            return True, account_id
        else:
            print(f"✗ Failed to retrieve test account")
            return False, None
    
    except Exception as e:
        print(f"✗ Error creating test account: {e}")
        return False, None

def test_account_update(account_id):
    """Test updating an account"""
    print_section("TEST: Account Update")
    
    try:
        # Get account
        account = AccountRepository.get_by_id(account_id)
        if not account:
            print("✗ Account not found")
            return False
        
        # Update balance
        old_balance = account.balance
        account.balance = 15000.00
        account.equity = 15000.00
        
        if account.update():
            print(f"✓ Account updated successfully")
            print(f"  Old Balance: ${old_balance:,.2f}")
            print(f"  New Balance: ${account.balance:,.2f}")
            return True
        else:
            print(f"✗ Failed to update account")
            return False
    
    except Exception as e:
        print(f"✗ Error updating account: {e}")
        return False

def test_account_deletion(account_id):
    """Test deleting an account"""
    print_section("TEST: Account Deletion")
    
    try:
        # Get account
        account = AccountRepository.get_by_id(account_id)
        if not account:
            print("✗ Account not found")
            return False
        
        # Delete
        if account.delete():
            print(f"✓ Account {account.account_number} deleted successfully")
            
            # Verify deletion
            deleted = AccountRepository.get_by_id(account_id)
            if deleted is None:
                print(f"✓ Verified account no longer exists in database")
                return True
            else:
                print(f"✗ Account still exists after deletion")
                return False
        else:
            print(f"✗ Failed to delete account")
            return False
    
    except Exception as e:
        print(f"✗ Error deleting account: {e}")
        return False

def test_account_service():
    """Test AccountService methods"""
    print_section("TEST: Account Service Methods")
    
    try:
        # Get all accounts
        accounts = AccountService.get_all_accounts()
        print(f"✓ AccountService.get_all_accounts() returned {len(accounts)} account(s)")
        
        # Get stats on first account
        if accounts:
            account = accounts[0]
            stats = AccountService.get_account_stats(account.id)
            print(f"✓ AccountService.get_account_stats() returned:")
            print(f"  Balance: ${stats.get('balance', 0):,.2f}")
            print(f"  Equity: ${stats.get('equity', 0):,.2f}")
            print(f"  Profit: ${stats.get('profit', 0):,.2f}")
            print(f"  Margin Used %: {stats.get('margin_used_pct', 0):.1f}%")
        
        return True
    
    except Exception as e:
        print(f"✗ Error in AccountService: {e}")
        return False

def test_connection_validation():
    """Test MT5 connection validation (without actual connection)"""
    print_section("TEST: Connection Validation")
    
    try:
        from utils.validators import validate_account_number
        
        # Test valid account number
        assert validate_account_number("123456789") == True
        print("✓ validate_account_number('123456789') = True")
        
        # Test invalid account number
        assert validate_account_number("123") == False
        print("✓ validate_account_number('123') = False")
        
        return True
    
    except Exception as e:
        print(f"✗ Error in validation: {e}")
        return False

def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("  ACCOUNT CONNECTION TEST SUITE")
    print("="*60)
    
    results = {}
    
    # Test 1: Account Retrieval
    results['retrieval'] = test_account_retrieval()
    
    # Test 2: Account Creation
    success, account_id = test_account_creation()
    results['creation'] = success
    
    # Test 3: Account Update
    if account_id:
        results['update'] = test_account_update(account_id)
    else:
        results['update'] = False
    
    # Test 4: Account Deletion
    if account_id:
        results['deletion'] = test_account_deletion(account_id)
    else:
        results['deletion'] = False
    
    # Test 5: Account Service
    results['service'] = test_account_service()
    
    # Test 6: Validation
    results['validation'] = test_connection_validation()
    
    # Summary
    print_section("TEST SUMMARY")
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n" + "🎉 "*10)
        print("ALL TESTS PASSED - ACCOUNT SYSTEM READY!")
        print("🎉 "*10)
        return True
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
