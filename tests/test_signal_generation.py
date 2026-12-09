"""
Test signal generation functionality
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.signal_service import SignalService
from utils.logging import setup_logging

logger = setup_logging("signal_test")

def test_rsi_signal():
    """Test RSI signal generation"""
    print("\n[OK] Testing RSI signal generation...")
    
    # Test oversold condition
    signal = SignalService.generate_rsi_signal(25)  # Below 30
    assert signal == "BUY", f"Expected BUY for RSI 25, got {signal}"
    print(f"  [OK] Oversold (RSI 25): {signal}")
    
    # Test overbought condition
    signal = SignalService.generate_rsi_signal(75)  # Above 70
    assert signal == "SELL", f"Expected SELL for RSI 75, got {signal}"
    print(f"  [OK] Overbought (RSI 75): {signal}")
    
    # Test neutral condition
    signal = SignalService.generate_rsi_signal(50)  # Between 30 and 70
    assert signal == "HOLD", f"Expected HOLD for RSI 50, got {signal}"
    print(f"  [OK] Neutral (RSI 50): {signal}")
    
    return True

def test_macd_signal():
    """Test MACD signal generation"""
    print("\n[OK] Testing MACD signal generation...")
    
    # Test bullish crossover
    signal = SignalService.generate_macd_signal(0.005, 0.002)
    assert signal == "BUY", f"Expected BUY when MACD > signal line, got {signal}"
    print(f"  [OK] Bullish (MACD 0.005 > signal 0.002): {signal}")
    
    # Test bearish crossover
    signal = SignalService.generate_macd_signal(0.002, 0.005)
    assert signal == "SELL", f"Expected SELL when MACD < signal line, got {signal}"
    print(f"  [OK] Bearish (MACD 0.002 < signal 0.005): {signal}")
    
    # Test neutral
    signal = SignalService.generate_macd_signal(0.003, 0.003)
    assert signal == "HOLD", f"Expected HOLD when MACD = signal line, got {signal}"
    print(f"  [OK] Neutral (MACD 0.003 = signal 0.003): {signal}")
    
    return True

def test_moving_average_signal():
    """Test moving average signal generation"""
    print("\n[OK] Testing moving average signal generation...")
    
    # Test bullish alignment
    signal = SignalService.generate_moving_average_signal(1.10, 1.09, 1.08)
    assert signal == "BUY", f"Expected BUY when price > SMA > EMA, got {signal}"
    print(f"  [OK] Bullish alignment (price 1.10 > SMA 1.09 > EMA 1.08): {signal}")
    
    # Test bearish alignment
    signal = SignalService.generate_moving_average_signal(1.08, 1.09, 1.10)
    assert signal == "SELL", f"Expected SELL when price < SMA < EMA, got {signal}"
    print(f"  [OK] Bearish alignment (price 1.08 < SMA 1.09 < EMA 1.10): {signal}")
    
    # Test neutral
    signal = SignalService.generate_moving_average_signal(1.08, 1.08, 1.08)
    assert signal == "HOLD", f"Expected HOLD when all equal, got {signal}"
    print(f"  [OK] All equal (price 1.08 = SMA 1.08 = EMA 1.08): {signal}")
    
    return True

def test_combined_signal():
    """Test combined signal generation"""
    print("\n[OK] Testing combined signal generation...")
    
    # Create a strong BUY scenario
    indicators_buy = {
        'rsi_14': 25,          # Oversold -> BUY
        'macd': 0.005,
        'macd_signal': 0.002,  # MACD > signal -> BUY
        'current_price': 1.10,
        'sma_20': 1.09,
        'ema_12': 1.08,        # Price > SMA > EMA -> BUY
        'timestamp': '2024-01-01T12:00:00'
    }
    
    signal = SignalService.generate_combined_signal(indicators_buy)
    assert signal['signal'] == "BUY", f"Expected BUY signal, got {signal['signal']}"
    assert signal['confidence'] > 0.5, f"Expected high confidence, got {signal['confidence']}"
    print(f"  [OK] Strong BUY signal: {signal['signal']} (confidence: {signal['confidence']:.2%})")
    
    # Create a strong SELL scenario
    indicators_sell = {
        'rsi_14': 75,          # Overbought -> SELL
        'macd': 0.002,
        'macd_signal': 0.005,  # MACD < signal -> SELL
        'current_price': 1.08,
        'sma_20': 1.09,
        'ema_12': 1.10,        # Price < SMA < EMA -> SELL
        'timestamp': '2024-01-01T12:00:00'
    }
    
    signal = SignalService.generate_combined_signal(indicators_sell)
    assert signal['signal'] == "SELL", f"Expected SELL signal, got {signal['signal']}"
    assert signal['confidence'] > 0.5, f"Expected high confidence, got {signal['confidence']}"
    print(f"  [OK] Strong SELL signal: {signal['signal']} (confidence: {signal['confidence']:.2%})")
    
    # Create a neutral scenario
    indicators_hold = {
        'rsi_14': 50,          # Neutral -> HOLD
        'macd': 0.003,
        'macd_signal': 0.003,  # MACD = signal -> HOLD
        'current_price': 1.09,
        'sma_20': 1.09,
        'ema_12': 1.08,
        'timestamp': '2024-01-01T12:00:00'
    }
    
    signal = SignalService.generate_combined_signal(indicators_hold)
    assert signal['signal'] == "HOLD", f"Expected HOLD signal, got {signal['signal']}"
    print(f"  [OK] Neutral signal: {signal['signal']} (confidence: {signal['confidence']:.2%})")
    
    return True

def test_custom_weights():
    """Test combined signal with custom weights"""
    print("\n[OK] Testing custom weights for signal generation...")
    
    indicators = {
        'rsi_14': 25,          # BUY
        'macd': 0.005,
        'macd_signal': 0.002,  # BUY
        'current_price': 1.08,
        'sma_20': 1.09,
        'ema_12': 1.10,        # SELL
        'timestamp': '2024-01-01T12:00:00'
    }
    
    # 2 BUY signals, 1 SELL signal
    # Default weights should lean toward BUY
    signal = SignalService.generate_combined_signal(indicators)
    print(f"  [OK] Default weights (RSI: 0.3, MACD: 0.4, MA: 0.3)")
    print(f"      Signal: {signal['signal']}, Confidence: {signal['confidence']:.2%}")
    
    # Custom weights favoring MA (which is SELL)
    custom_weights = {
        'rsi': 0.1,
        'macd': 0.1,
        'ma': 0.8,  # Heavy weight on MA signal (SELL)
    }
    signal = SignalService.generate_combined_signal(indicators, custom_weights)
    print(f"  [OK] Custom weights (RSI: 0.1, MACD: 0.1, MA: 0.8)")
    print(f"      Signal: {signal['signal']}, Confidence: {signal['confidence']:.2%}")
    
    # Custom weights favoring RSI and MACD (both BUY)
    custom_weights = {
        'rsi': 0.45,
        'macd': 0.45,
        'ma': 0.1,  # Low weight on MA signal (SELL)
    }
    signal = SignalService.generate_combined_signal(indicators, custom_weights)
    print(f"  [OK] Custom weights (RSI: 0.45, MACD: 0.45, MA: 0.1)")
    print(f"      Signal: {signal['signal']}, Confidence: {signal['confidence']:.2%}")
    
    return True

def test_signal_components():
    """Test signal component information"""
    print("\n[OK] Testing signal components...")
    
    indicators = {
        'rsi_14': 25,
        'macd': 0.005,
        'macd_signal': 0.002,
        'current_price': 1.10,
        'sma_20': 1.09,
        'ema_12': 1.08,
        'timestamp': '2024-01-01T12:00:00'
    }
    
    signal = SignalService.generate_combined_signal(indicators)
    
    # Check components exist
    assert 'components' in signal, "Components missing from signal"
    assert 'rsi' in signal['components'], "RSI component missing"
    assert 'macd' in signal['components'], "MACD component missing"
    assert 'moving_average' in signal['components'], "Moving Average component missing"
    
    print(f"  [OK] Signal has components: RSI={signal['components']['rsi']}, MACD={signal['components']['macd']}, MA={signal['components']['moving_average']}")
    
    return True

if __name__ == "__main__":
    print("=" * 60)
    print("Testing Signal Generation Feature")
    print("=" * 60)
    
    try:
        test_rsi_signal()
        test_macd_signal()
        test_moving_average_signal()
        test_combined_signal()
        test_custom_weights()
        test_signal_components()
        
        print("\n" + "=" * 60)
        print("[OK] ALL TESTS PASSED")
        print("=" * 60)
        print("\nSignal generation feature is working correctly!")
        
    except AssertionError as e:
        print(f"\n[FAIL] TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[FAIL] ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
