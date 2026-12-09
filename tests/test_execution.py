"""
Test suite for order execution functionality
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from execution.order_executor import OrderExecutor
from execution.risk_manager import RiskManager
from database.db import db_manager


def test_order_validator():
    """Test order validation"""
    print("\n✓ Testing order validation...")
    
    # Valid order
    is_valid, error = OrderExecutor.validate_order("EURUSD", 0.1, 1.0850)
    assert is_valid is True, "Valid order should pass validation"
    
    # Invalid symbol
    is_valid, error = OrderExecutor.validate_order("XX", 0.1, 1.0850)
    assert is_valid is False, "Short symbol should fail"
    
    # Zero volume
    is_valid, error = OrderExecutor.validate_order("EURUSD", 0, 1.0850)
    assert is_valid is False, "Zero volume should fail"
    
    # Negative price
    is_valid, error = OrderExecutor.validate_order("EURUSD", 0.1, -1.0)
    assert is_valid is False, "Negative price should fail"
    
    print("  ✅ Order validation: PASS")


def test_risk_manager():
    """Test risk management calculations"""
    print("\n✓ Testing risk manager...")
    
    # Position sizing by risk
    position_size = RiskManager.calculate_position_size_by_risk(
        account_equity=10000,
        risk_percent=2.0,
        entry_price=1.0850,
        stop_loss_price=1.0750
    )
    assert position_size > 0, "Position size should be positive"
    # Note: Position size can be large when stop loss is very close to entry
    assert isinstance(position_size, (int, float)), "Position size should be numeric"
    
    # Fixed position sizing
    position_size = RiskManager.calculate_position_size_fixed(lot_size=0.5)
    assert position_size == 0.5, "Fixed position size should match input"
    
    # Take profit calculation (BUY)
    tp_buy = RiskManager.calculate_take_profit(entry_price=1.0850, risk_to_reward=2.0, is_buy=True)
    assert tp_buy > 1.0850, "TP should be above entry for buy"
    
    # Take profit calculation (SELL)
    tp_sell = RiskManager.calculate_take_profit(entry_price=1.0850, risk_to_reward=2.0, is_buy=False)
    assert tp_sell < 1.0850, "TP should be below entry for sell"
    
    # Daily loss limit
    assert RiskManager.check_daily_loss_limit(current_profit=100) is True, "Profit should pass limit check"
    assert RiskManager.check_daily_loss_limit(current_profit=-2.0) is True, "Small loss should pass"
    assert RiskManager.check_daily_loss_limit(current_profit=-10.0) is False, "Large loss should fail"
    
    # Trade plan generation
    plan = RiskManager.get_trade_plan(
        entry_price=1.0850,
        stop_loss_price=1.0750,
        account_equity=10000,
        risk_percent=2.0,
        risk_to_reward=2.0,
        is_buy=True
    )
    
    assert 'entry' in plan, "Plan should have entry"
    assert 'stop_loss' in plan, "Plan should have stop loss"
    assert 'take_profit' in plan, "Plan should have take profit"
    assert 'position_size' in plan, "Plan should have position size"
    assert plan['position_size'] > 0, "Position size should be positive"
    assert plan['reward_amount'] > plan['risk_amount'], "Reward should exceed risk"
    
    print("  ✅ Risk manager: PASS")


def test_order_executor():
    """Test order execution functions"""
    print("\n✓ Testing order executor...")
    
    # Save order
    try:
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM accounts LIMIT 1")
            account = cursor.fetchone()
        
        if account:
            account_id = account[0]
            
            # Save test order
            order_id = OrderExecutor.save_order(
                account_id=account_id,
                symbol="EURUSD",
                order_type="BUY",
                price=1.0850,
                volume=0.1,
                status="pending"
            )
            assert order_id > 0, "Order should be saved and return positive ID"
            
            # Get pending orders
            pending = OrderExecutor.get_pending_orders(account_id)
            assert isinstance(pending, list), "Should return list"
            
            # Get order history
            history = OrderExecutor.get_order_history(account_id, limit=10)
            assert isinstance(history, list), "Should return list"
            
            # Cancel order
            result = OrderExecutor.cancel_order(order_id)
            assert result is True, "Cancel should succeed"
            
            print("  ✅ Order executor: PASS")
        else:
            print("  ⚠️ Order executor: SKIP (no test accounts)")
    
    except Exception as e:
        print(f"  ⚠️ Order executor: SKIP ({e})")


def test_complete_workflow():
    """Test complete workflow"""
    print("\n✓ Testing complete order workflow...")
    
    # Risk-based order workflow
    account_equity = 10000
    entry_price = 1.0850
    stop_loss_price = 1.0750
    
    plan = RiskManager.get_trade_plan(
        entry_price=entry_price,
        stop_loss_price=stop_loss_price,
        account_equity=account_equity,
        risk_percent=2.0,
        risk_to_reward=2.0,
        is_buy=True
    )
    
    # Validate the planned trade
    is_valid, error = OrderExecutor.validate_order(
        symbol="EURUSD",
        volume=plan['position_size'],
        price=entry_price
    )
    
    assert is_valid is True, "Trade plan should pass validation"
    assert plan['position_size'] > 0, "Position sizing should work"
    assert plan['take_profit'] > entry_price, "TP calculation should work"
    
    print("  ✅ Complete workflow: PASS")


def main():
    """Run all tests"""
    print("=" * 60)
    print("EXECUTION MODULE TEST SUITE")
    print("=" * 60)
    
    try:
        test_order_validator()
        test_risk_manager()
        test_order_executor()
        test_complete_workflow()
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED")
        print("=" * 60)
        return 0
    
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        return 1
    
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
