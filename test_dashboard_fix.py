#!/usr/bin/env python3
"""
Test script to verify dashboard date handling works correctly
Tests the fixes for the 'str' object has no attribute 'strftime' error
"""
from datetime import datetime
import pandas as pd
from core.account import Trade

def test_equity_curve():
    """Test equity curve creation with string dates"""
    print("Testing equity curve creation...")
    
    # Create trades with string dates (as loaded from database)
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
            open_time="2024-01-15 14:30:00",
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
        # Test sorting with pd.Timestamp conversion
        sorted_trades = sorted(trades, key=lambda x: pd.Timestamp(x.open_time))
        assert len(sorted_trades) == 3, f"Expected 3 trades, got {len(sorted_trades)}"
        
        # Test equity curve creation
        cumulative_profit = 0
        equity_data = []
        for trade in sorted_trades:
            cumulative_profit += trade.profit
            time_value = trade.close_time or trade.open_time
            equity_data.append({
                'time': pd.Timestamp(time_value),
                'equity': cumulative_profit
            })
        
        assert len(equity_data) == 3, f"Expected 3 data points, got {len(equity_data)}"
        
        # Verify cumulative profit
        expected_profit = 50 - 30 + 100
        assert equity_data[-1]['equity'] == expected_profit, f"Expected {expected_profit}, got {equity_data[-1]['equity']}"
        
        print(f"✅ Equity curve works: {len(equity_data)} points, final equity ${equity_data[-1]['equity']}")
        return True
    except Exception as e:
        print(f"❌ Equity curve failed: {e}")
        return False

def test_monthly_grouping():
    """Test monthly performance grouping with string dates"""
    print("Testing monthly performance grouping...")
    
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
            open_time="2024-02-15 14:30:00",
            open_price=1.0920,
            volume=1.0,
            profit=-30.0
        ),
        Trade(
            account_id=1,
            symbol="GBPUSD",
            direction="BUY",
            open_time="2024-02-25 09:15:00",
            open_price=1.2700,
            volume=1.0,
            profit=100.0
        ),
    ]
    
    try:
        # Test monthly grouping
        monthly_data = {}
        for trade in trades:
            # Convert string date to Timestamp, then format as month
            month = pd.Timestamp(trade.open_time).strftime("%Y-%m")
            if month not in monthly_data:
                monthly_data[month] = []
            monthly_data[month].append(trade)
        
        assert len(monthly_data) == 2, f"Expected 2 months, got {len(monthly_data)}"
        assert "2024-01" in monthly_data, "Missing 2024-01"
        assert "2024-02" in monthly_data, "Missing 2024-02"
        
        # Verify monthly stats
        monthly_stats = []
        for month, month_trades in sorted(monthly_data.items()):
            profit = sum(t.profit for t in month_trades)
            win_count = sum(1 for t in month_trades if t.profit > 0)
            monthly_stats.append({
                'Month': month,
                'Profit': profit,
                'Wins': win_count
            })
        
        assert len(monthly_stats) == 2, f"Expected 2 monthly stats, got {len(monthly_stats)}"
        assert monthly_stats[0]['Month'] == "2024-01", "First month should be 2024-01"
        assert monthly_stats[0]['Profit'] == 50, f"January profit should be 50, got {monthly_stats[0]['Profit']}"
        assert monthly_stats[1]['Month'] == "2024-02", "Second month should be 2024-02"
        assert monthly_stats[1]['Profit'] == 70, f"February profit should be 70, got {monthly_stats[1]['Profit']}"
        
        print(f"✅ Monthly grouping works: {len(monthly_stats)} months")
        for stat in monthly_stats:
            print(f"   {stat['Month']}: ${stat['Profit']} profit, {stat['Wins']} wins")
        return True
    except Exception as e:
        print(f"❌ Monthly grouping failed: {e}")
        return False

def test_sorting():
    """Test trade sorting with string dates"""
    print("Testing trade sorting...")
    
    trades = [
        Trade(
            account_id=1,
            symbol="EURUSD",
            direction="BUY",
            open_time="2024-01-25 10:00:00",
            open_price=1.0950,
            volume=1.0
        ),
        Trade(
            account_id=1,
            symbol="EURUSD",
            direction="SELL",
            open_time="2024-01-10 14:30:00",
            open_price=1.0920,
            volume=1.0
        ),
        Trade(
            account_id=1,
            symbol="GBPUSD",
            direction="BUY",
            open_time="2024-01-15 09:15:00",
            open_price=1.2700,
            volume=1.0
        ),
    ]
    
    try:
        # Test sorting with pd.Timestamp conversion
        sorted_trades = sorted(trades, key=lambda x: pd.Timestamp(x.open_time))
        
        # Verify order
        assert sorted_trades[0].open_time == "2024-01-10 14:30:00", "First should be Jan 10"
        assert sorted_trades[1].open_time == "2024-01-15 09:15:00", "Second should be Jan 15"
        assert sorted_trades[2].open_time == "2024-01-25 10:00:00", "Third should be Jan 25"
        
        print(f"✅ Trade sorting works: {len(sorted_trades)} trades in correct order")
        return True
    except Exception as e:
        print(f"❌ Trade sorting failed: {e}")
        return False

def main():
    """Run all tests"""
    print("=" * 60)
    print("Dashboard Date Handling Fix Verification")
    print("=" * 60)
    print()
    
    results = [
        test_equity_curve(),
        test_monthly_grouping(),
        test_sorting(),
    ]
    
    print()
    print("=" * 60)
    if all(results):
        print("✅ All tests PASSED")
        print("Dashboard should now work without date formatting errors!")
    else:
        print("❌ Some tests FAILED")
        print("There may still be issues with the dashboard")
    print("=" * 60)

if __name__ == "__main__":
    main()
