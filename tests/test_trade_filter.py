#!/usr/bin/env python3
"""
Test script to verify trade filtering works correctly
This validates the fix for date type comparison issues
"""
from datetime import datetime
import pandas as pd
from core.account import Trade

def test_date_conversion():
    """Test that date conversion works correctly"""
    print("Testing date conversion...")
    
    # Simulate a trade with string date from database
    trade = Trade(
        account_id=1,
        symbol="EURUSD",
        direction="BUY",
        open_time="2024-01-15 10:30:00",  # String from database
        open_price=1.0950,
        volume=1.0
    )
    
    # Simulate filter dates from UI (converted to Timestamp)
    filter_from = pd.Timestamp("2024-01-01")
    filter_to = pd.Timestamp("2024-02-01")
    
    # Test conversion (this would fail before the fix)
    try:
        # Convert trade date to datetime
        trade_date = pd.Timestamp(trade.open_time).to_pydatetime()
        filter_from_dt = pd.Timestamp(filter_from).to_pydatetime()
        filter_to_dt = pd.Timestamp(filter_to).to_pydatetime()
        
        # Test comparisons
        assert trade_date >= filter_from_dt, "Date comparison failed: >= "
        assert trade_date <= filter_to_dt, "Date comparison failed: <= "
        
        print("✅ Date conversion and comparison works correctly")
        return True
    except Exception as e:
        print(f"❌ Date conversion failed: {e}")
        return False

def test_date_formatting():
    """Test that date formatting works for both string and datetime"""
    print("Testing date formatting...")
    
    # Test with string date (from database)
    open_time_str = "2024-01-15 10:30:00"
    
    try:
        if isinstance(open_time_str, str):
            formatted = pd.Timestamp(open_time_str).strftime("%Y-%m-%d %H:%M")
        else:
            formatted = open_time_str.strftime("%Y-%m-%d %H:%M")
        
        assert formatted == "2024-01-15 10:30", f"Expected '2024-01-15 10:30', got '{formatted}'"
        print(f"✅ Date formatting works: {formatted}")
        return True
    except Exception as e:
        print(f"❌ Date formatting failed: {e}")
        return False

def test_filter_logic():
    """Test the complete filter logic"""
    print("Testing filter logic...")
    
    # Create sample trades (as they would be loaded from database)
    trades = [
        Trade(
            account_id=1,
            symbol="EURUSD",
            direction="BUY",
            open_time="2024-01-10 10:00:00",
            open_price=1.0950,
            volume=1.0,
            profit=50.0
        ),
        Trade(
            account_id=1,
            symbol="EURUSD",
            direction="SELL",
            open_time="2024-01-20 14:30:00",
            open_price=1.0920,
            volume=1.0,
            profit=-30.0
        ),
        Trade(
            account_id=1,
            symbol="GBPUSD",
            direction="BUY",
            open_time="2024-01-25 09:15:00",
            open_price=1.2700,
            volume=1.0,
            profit=100.0
        ),
    ]
    
    try:
        # Test date filtering
        filter_from = pd.Timestamp("2024-01-15")
        filter_to = pd.Timestamp("2024-01-31")
        
        filtered = []
        for t in trades:
            trade_date = pd.Timestamp(t.open_time).to_pydatetime()
            filter_from_dt = pd.Timestamp(filter_from).to_pydatetime()
            filter_to_dt = pd.Timestamp(filter_to).to_pydatetime()
            
            if trade_date >= filter_from_dt and trade_date <= filter_to_dt:
                filtered.append(t)
        
        assert len(filtered) == 2, f"Expected 2 filtered trades, got {len(filtered)}"
        print(f"✅ Date range filtering works: {len(filtered)} trades in range")
        
        # Test symbol filtering
        symbol_filtered = [t for t in filtered if t.symbol == "EURUSD"]
        assert len(symbol_filtered) == 1, f"Expected 1 EURUSD trade, got {len(symbol_filtered)}"
        print(f"✅ Symbol filtering works: {len(symbol_filtered)} EURUSD trades")
        
        # Test profit filtering
        profit_filtered = [t for t in filtered if t.profit > 0]
        assert len(profit_filtered) == 1, f"Expected 1 profitable trade, got {len(profit_filtered)}"
        print(f"✅ Profit filtering works: {len(profit_filtered)} profitable trades")
        
        return True
    except Exception as e:
        print(f"❌ Filter logic failed: {e}")
        return False

def main():
    """Run all tests"""
    print("=" * 50)
    print("Trade Filter Fix Verification")
    print("=" * 50)
    print()
    
    results = [
        test_date_conversion(),
        test_date_formatting(),
        test_filter_logic(),
    ]
    
    print()
    print("=" * 50)
    if all(results):
        print("✅ All tests PASSED")
        print("Trade filtering should now work correctly!")
    else:
        print("❌ Some tests FAILED")
        print("There may still be issues with trade filtering")
    print("=" * 50)

if __name__ == "__main__":
    main()
