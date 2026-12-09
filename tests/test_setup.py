"""
Demo/Test Script - Validates setup and demonstrates core functionality
Run this to test your installation before using the Streamlit app
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import db_manager
from utils.logging import setup_logging
from config.constants import Timeframe, OrderType, SignalType

logger = setup_logging("demo")

def test_database():
    """Test database initialization"""
    print("\n" + "="*60)
    print("TEST 1: Database Initialization")
    print("="*60)
    
    try:
        db_manager.initialize_schema()
        print("✓ Database schema initialized successfully")
        return True
    except Exception as e:
        print(f"✗ Database error: {e}")
        return False

def test_imports():
    """Test all imports"""
    print("\n" + "="*60)
    print("TEST 2: Import All Modules")
    print("="*60)
    
    try:
        from core.mt5_client import mt5_client
        print("✓ MT5 Client imported")
        
        from core.account import Account, AccountRepository, TradeRepository
        print("✓ Account models imported")
        
        from services.account_service import AccountService
        print("✓ Account service imported")
        
        from services.trade_service import TradeService
        print("✓ Trade service imported")
        
        from services.indicator_service import IndicatorService
        print("✓ Indicator service imported")
        
        from services.signal_service import SignalService
        print("✓ Signal service imported")
        
        from execution.order_executor import OrderExecutor
        print("✓ Order executor imported")
        
        from execution.risk_manager import RiskManager
        print("✓ Risk manager imported")
        
        from config.settings import DATABASE_PATH, DEFAULT_RISK_PERCENT
        print("✓ Configuration imported")
        
        from config.constants import OrderType, SignalType, Timeframe
        print("✓ Constants imported")
        
        from utils.validators import validate_symbol, validate_account_number
        print("✓ Validators imported")
        
        return True
    except Exception as e:
        print(f"✗ Import error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_account_models():
    """Test account model operations"""
    print("\n" + "="*60)
    print("TEST 3: Account Model Operations")
    print("="*60)
    
    try:
        from core.account import Account
        
        # Create account (won't save without MT5)
        account = Account(
            broker_id="TEST",
            account_number="999999",
            server="demo.server",
            balance=10000,
            equity=10000,
            status="active"
        )
        print(f"✓ Account model created: {account.account_number}")
        
        # Test account repository read (empty for now)
        from core.account import AccountRepository
        accounts = AccountRepository.get_all()
        print(f"✓ Account repository query successful: {len(accounts)} accounts")
        
        return True
    except Exception as e:
        print(f"✗ Account model error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_risk_manager():
    """Test risk management calculations"""
    print("\n" + "="*60)
    print("TEST 4: Risk Management Calculations")
    print("="*60)
    
    try:
        from execution.risk_manager import RiskManager
        
        # Test position sizing
        size = RiskManager.calculate_position_size_by_risk(
            account_equity=10000,
            risk_percent=2.0,
            entry_price=1.0950,
            stop_loss_price=1.0930
        )
        print(f"✓ Position size calculated: {size:.2f} lots")
        
        # Test take profit calculation
        tp = RiskManager.calculate_take_profit(
            entry_price=1.0950,
            risk_to_reward=2.0,
            is_buy=True
        )
        print(f"✓ Take profit calculated: {tp:.4f}")
        
        # Test trade plan
        plan = RiskManager.get_trade_plan(
            entry_price=1.0950,
            stop_loss_price=1.0930,
            account_equity=10000,
            risk_percent=2.0
        )
        print(f"✓ Trade plan generated:")
        print(f"  - Entry: {plan['entry']}")
        print(f"  - Stop Loss: {plan['stop_loss']}")
        print(f"  - Take Profit: {plan['take_profit']:.4f}")
        print(f"  - Position Size: {plan['position_size']:.2f}")
        print(f"  - Risk: ${plan['risk_amount']:.2f}")
        
        return True
    except Exception as e:
        print(f"✗ Risk manager error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_indicators():
    """Test indicator service (without MT5 connection)"""
    print("\n" + "="*60)
    print("TEST 5: Indicator Calculations (Local)")
    print("="*60)
    
    try:
        import pandas as pd
        from services.indicator_service import IndicatorService
        
        # Create sample data
        data = pd.Series([1.0, 1.01, 1.02, 1.015, 1.025, 1.03, 1.025, 1.02])
        
        # Test SMA
        sma = IndicatorService.calculate_sma(data, 3)
        print(f"✓ SMA calculated: {sma.iloc[-1]:.4f}")
        
        # Test EMA
        ema = IndicatorService.calculate_ema(data, 3)
        print(f"✓ EMA calculated: {ema.iloc[-1]:.4f}")
        
        # Test RSI
        rsi = IndicatorService.calculate_rsi(data, 2)
        print(f"✓ RSI calculated: {rsi.iloc[-1]:.2f}")
        
        # Test MACD
        macd, signal, hist = IndicatorService.calculate_macd(data)
        print(f"✓ MACD calculated: {macd.iloc[-1]:.6f}")
        
        # Test Bollinger Bands
        upper, middle, lower = IndicatorService.calculate_bollinger_bands(data, 3)
        print(f"✓ Bollinger Bands calculated:")
        print(f"  - Upper: {upper.iloc[-1]:.4f}")
        print(f"  - Middle: {middle.iloc[-1]:.4f}")
        print(f"  - Lower: {lower.iloc[-1]:.4f}")
        
        return True
    except Exception as e:
        print(f"✗ Indicator error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_validators():
    """Test input validators"""
    print("\n" + "="*60)
    print("TEST 6: Input Validators")
    print("="*60)
    
    try:
        from utils.validators import (
            validate_symbol, validate_account_number, 
            validate_positive_float, validate_percentage
        )
        
        # Test symbol validation
        assert validate_symbol("EURUSD") == True
        assert validate_symbol("eurusd") == False  # Must be uppercase
        print("✓ Symbol validator working")
        
        # Test account number validation
        assert validate_account_number("123456") == True
        assert validate_account_number("123") == False  # Too short
        print("✓ Account number validator working")
        
        # Test float validation
        assert validate_positive_float(1.5) == True
        assert validate_positive_float(-1.5) == False
        print("✓ Positive float validator working")
        
        # Test percentage validation
        assert validate_percentage(50) == True
        assert validate_percentage(150) == False  # Over 100%
        print("✓ Percentage validator working")
        
        return True
    except AssertionError as e:
        print(f"✗ Validation test failed: {e}")
        return False
    except Exception as e:
        print(f"✗ Validator error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_signals():
    """Test signal generation"""
    print("\n" + "="*60)
    print("TEST 7: Signal Generation")
    print("="*60)
    
    try:
        from services.signal_service import SignalService
        
        # Test RSI signal
        rsi_signal = SignalService.generate_rsi_signal(25)
        print(f"✓ RSI Signal (RSI=25): {rsi_signal}")
        
        # Test MACD signal
        macd_signal = SignalService.generate_macd_signal(0.001, 0.0005)
        print(f"✓ MACD Signal: {macd_signal}")
        
        # Test MA signal
        ma_signal = SignalService.generate_moving_average_signal(1.0950, 1.0940, 1.0935)
        print(f"✓ Moving Average Signal: {ma_signal}")
        
        # Test combined signal
        test_indicators = {
            'current_price': 1.0950,
            'sma_20': 1.0940,
            'ema_12': 1.0935,
            'rsi_14': 35,
            'macd': 0.001,
            'macd_signal': 0.0005,
        }
        
        signal = SignalService.generate_combined_signal(test_indicators)
        print(f"✓ Combined Signal: {signal['signal']}")
        print(f"  - Confidence: {signal['confidence']:.2f}")
        print(f"  - Components:")
        for component, value in signal['components'].items():
            print(f"    • {component}: {value}")
        
        return True
    except Exception as e:
        print(f"✗ Signal generation error: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("MT5 TRADING PLATFORM - SETUP VALIDATION")
    print("="*60)
    
    tests = [
        ("Database", test_database),
        ("Imports", test_imports),
        ("Account Models", test_account_models),
        ("Risk Manager", test_risk_manager),
        ("Indicators", test_indicators),
        ("Validators", test_validators),
        ("Signals", test_signals),
    ]
    
    results = {}
    for test_name, test_func in tests:
        try:
            results[test_name] = test_func()
        except Exception as e:
            print(f"\n✗ Unexpected error in {test_name}: {e}")
            import traceback
            traceback.print_exc()
            results[test_name] = False
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n" + "🎉 "*10)
        print("ALL TESTS PASSED - APP IS READY!")
        print("Run: streamlit run main.py")
        print("🎉 "*10)
    else:
        print(f"\n⚠️  {total - passed} test(s) failed - check errors above")
    
    return passed == total

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
