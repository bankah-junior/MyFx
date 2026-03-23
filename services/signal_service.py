"""
Signal generation service - creates trading signals from indicators
"""
from typing import Optional, Dict, List, Any
from datetime import datetime
import json
import sqlite3
from database.db import db_manager
from services.indicator_service import IndicatorService
from utils.logging import setup_logging

logger = setup_logging(__name__)

class SignalService:
    """Service for generating trading signals"""
    
    @staticmethod
    def generate_rsi_signal(rsi: float, lower_threshold: float = 30, 
                           upper_threshold: float = 70) -> str:
        """
        Generate signal based on RSI
        RSI < 30: BUY (oversold)
        RSI > 70: SELL (overbought)
        """
        if rsi < lower_threshold:
            return "BUY"
        elif rsi > upper_threshold:
            return "SELL"
        return "HOLD"
    
    @staticmethod
    def generate_macd_signal(macd: float, signal_line: float) -> str:
        """
        Generate signal based on MACD crossover
        MACD > Signal: BUY (bullish)
        MACD < Signal: SELL (bearish)
        """
        if macd > signal_line:
            return "BUY"
        elif macd < signal_line:
            return "SELL"
        return "HOLD"
    
    @staticmethod
    def generate_moving_average_signal(price: float, sma_20: float, 
                                      ema_12: float) -> str:
        """
        Generate signal based on moving average crossover
        Price > MA20 > EMA12: BUY
        Price < MA20 < EMA12: SELL
        """
        if price > sma_20 and sma_20 > ema_12:
            return "BUY"
        elif price < sma_20 and sma_20 < ema_12:
            return "SELL"
        return "HOLD"
    
    @staticmethod
    def generate_combined_signal(indicators: Dict[str, Any], 
                                 weights: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
        """
        Generate combined signal from multiple indicators
        
        Args:
            indicators: Dictionary of calculated indicators
            weights: Optional weights for each signal type
        
        Returns:
            Signal dictionary with type, confidence, and component signals
        """
        if weights is None:
            weights = {
                'rsi': 0.3,
                'macd': 0.4,
                'ma': 0.3,
            }
        
        # Generate individual signals
        rsi_signal = SignalService.generate_rsi_signal(indicators.get('rsi_14', 50))
        macd_signal = SignalService.generate_macd_signal(
            indicators.get('macd', 0),
            indicators.get('macd_signal', 0)
        )
        ma_signal = SignalService.generate_moving_average_signal(
            indicators.get('current_price', 0),
            indicators.get('sma_20', 0),
            indicators.get('ema_12', 0)
        )
        
        # Score signals
        signal_map = {"BUY": 1, "HOLD": 0, "SELL": -1}
        
        score = (
            signal_map[rsi_signal] * weights['rsi'] +
            signal_map[macd_signal] * weights['macd'] +
            signal_map[ma_signal] * weights['ma']
        )
        
        # Determine final signal
        if score > 0.2:
            final_signal = "BUY"
        elif score < -0.2:
            final_signal = "SELL"
        else:
            final_signal = "HOLD"
        
        # Calculate confidence (0-1)
        confidence = abs(score) / 1.0  # Normalize to 0-1
        
        return {
            "signal": final_signal,
            "confidence": min(confidence, 1.0),
            "score": score,
            "components": {
                "rsi": rsi_signal,
                "macd": macd_signal,
                "moving_average": ma_signal,
            },
            "indicators": indicators,
        }
    
    @staticmethod
    def save_signal(account_id: Optional[int], symbol: str, signal_type: str, 
                   confidence: float = 0.5, indicator_values: Optional[Dict] = None) -> int:
        """Save signal to database"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            
            indicator_json = json.dumps(indicator_values) if indicator_values else None
            
            cursor.execute("""
                INSERT INTO signals 
                (account_id, symbol, signal_type, confidence, indicator_values)
                VALUES (?, ?, ?, ?, ?)
            """, (account_id, symbol, signal_type, confidence, indicator_json))
            
            signal_id = cursor.lastrowid
            logger.info(f"Signal saved: {symbol} {signal_type} (confidence: {confidence})")
            return signal_id
    
    @staticmethod
    def get_signals(symbol: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent signals for a symbol"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM signals 
                WHERE symbol = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (symbol, limit))
            
            rows = cursor.fetchall()
            signals = []
            
            for row in rows:
                signal_dict = {
                    'id': row['id'],
                    'symbol': row['symbol'],
                    'signal_type': row['signal_type'],
                    'confidence': row['confidence'],
                    'created_at': row['created_at'],
                    'executed': row['executed'],
                }
                
                if row['indicator_values']:
                    signal_dict['indicators'] = json.loads(row['indicator_values'])
                
                signals.append(signal_dict)
            
            return signals
    
    @staticmethod
    def mark_signal_executed(signal_id: int) -> bool:
        """Mark signal as executed"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE signals 
                SET executed = 1, executed_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (signal_id,))
            return cursor.rowcount > 0
    
    @staticmethod
    def analyze_symbol(symbol: str, timeframe: str = "H1", 
                      login: Optional[int] = None, password: Optional[str] = None,
                      server: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Complete analysis of a symbol: fetch data, calculate indicators, generate signal
        
        Args:
            symbol: Trading symbol
            timeframe: Timeframe for analysis
            login: Optional MT5 login
            password: Optional MT5 password
            server: Optional MT5 server
        
        Returns:
            Complete analysis dictionary
        """
        # Fetch OHLC data
        df = IndicatorService.get_ohlc_data(symbol, timeframe, count=100, 
                                            login=login, password=password, server=server)
        
        if df is None or df.empty:
            logger.error(f"Failed to get data for {symbol}")
            return None
        
        # Calculate indicators
        indicators = IndicatorService.calculate_all_indicators(df)
        
        # Generate signal
        signal = SignalService.generate_combined_signal(indicators)
        
        # Combine analysis
        analysis = {
            'symbol': symbol,
            'timeframe': timeframe,
            'timestamp': indicators['timestamp'].isoformat(),
            'price': indicators['current_price'],
            'signal': signal['signal'],
            'confidence': signal['confidence'],
            'indicators': indicators,
            'components': signal['components'],
        }
        
        return analysis
