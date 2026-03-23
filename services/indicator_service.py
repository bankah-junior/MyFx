"""
Technical indicator service - calculates various indicators for analysis
"""
from typing import Optional, Dict, List, Any
import numpy as np
import pandas as pd
from datetime import datetime
from core.mt5_client import mt5_client
from config.constants import TIMEFRAME_MINUTES
from utils.logging import setup_logging

logger = setup_logging(__name__)

class IndicatorService:
    """Service for calculating technical indicators"""
    
    @staticmethod
    def get_ohlc_data(symbol: str, timeframe: str, count: int = 100,
                     login: Optional[int] = None, password: Optional[str] = None,
                     server: Optional[str] = None) -> Optional[pd.DataFrame]:
        """
        Fetch and return OHLC data as DataFrame
        
        Args:
            symbol: Trading symbol
            timeframe: Timeframe string (M1, M5, H1, D1, etc)
            count: Number of candles to fetch
            login: Optional MT5 login (connects if provided)
            password: Optional MT5 password
            server: Optional MT5 server
        
        Returns:
            DataFrame with columns: time, open, high, low, close, volume
        """
        # Connect if credentials provided
        connected = False
        if login:
            if not mt5_client.initialize(login, password, server):
                logger.error(f"Failed to connect to MT5")
                return None
            connected = True
        
        try:
            # Convert timeframe string to MT5 timeframe constant
            timeframe_minutes = TIMEFRAME_MINUTES.get(timeframe)
            if not timeframe_minutes:
                logger.error(f"Unknown timeframe: {timeframe}")
                return None
            
            # Map to MT5 constants
            timeframe_map = {
                1: 1,      # M1
                5: 5,      # M5
                15: 15,    # M15
                30: 30,    # M30
                60: 16385, # H1
                240: 16386,# H4
                1440: 16387,# D1
            }
            mt5_timeframe = timeframe_map.get(timeframe_minutes, 1)
            
            # Fetch rates
            rates = mt5_client.get_rates(symbol, mt5_timeframe, count)
            if not rates:
                logger.warning(f"No rates fetched for {symbol} {timeframe}")
                return None
            
            # Convert to DataFrame
            df = pd.DataFrame(rates)
            df['time'] = pd.to_datetime(df['time'], unit='s')
            df = df[['time', 'open', 'high', 'low', 'close', 'volume']]
            
            return df
        
        finally:
            if connected:
                mt5_client.shutdown()
    
    @staticmethod
    def calculate_sma(data: pd.Series, period: int = 20) -> pd.Series:
        """Calculate Simple Moving Average"""
        return data.rolling(window=period).mean()
    
    @staticmethod
    def calculate_ema(data: pd.Series, period: int = 20) -> pd.Series:
        """Calculate Exponential Moving Average"""
        return data.ewm(span=period, adjust=False).mean()
    
    @staticmethod
    def calculate_rsi(data: pd.Series, period: int = 14) -> pd.Series:
        """
        Calculate Relative Strength Index
        RSI = 100 - (100 / (1 + RS))
        where RS = Average Gain / Average Loss
        """
        delta = data.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    @staticmethod
    def calculate_macd(data: pd.Series, fast: int = 12, slow: int = 26, 
                      signal: int = 9) -> tuple:
        """
        Calculate MACD (Moving Average Convergence Divergence)
        
        Returns:
            Tuple of (MACD line, Signal line, Histogram)
        """
        ema_fast = data.ewm(span=fast, adjust=False).mean()
        ema_slow = data.ewm(span=slow, adjust=False).mean()
        
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line
        
        return macd_line, signal_line, histogram
    
    @staticmethod
    def calculate_bollinger_bands(data: pd.Series, period: int = 20, 
                                 std_dev: float = 2.0) -> tuple:
        """
        Calculate Bollinger Bands
        
        Returns:
            Tuple of (Upper Band, Middle Band, Lower Band)
        """
        middle = data.rolling(window=period).mean()
        std = data.rolling(window=period).std()
        
        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)
        
        return upper, middle, lower
    
    @staticmethod
    def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, 
                     period: int = 14) -> pd.Series:
        """
        Calculate Average True Range
        """
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        
        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = true_range.rolling(window=period).mean()
        
        return atr
    
    @staticmethod
    def calculate_all_indicators(df: pd.DataFrame) -> Dict[str, Any]:
        """
        Calculate all commonly used indicators for a dataframe
        
        Args:
            df: OHLC DataFrame with columns: open, high, low, close, volume
        
        Returns:
            Dictionary with all indicators
        """
        close = df['close']
        high = df['high']
        low = df['low']
        
        indicators = {
            'sma_20': IndicatorService.calculate_sma(close, 20).iloc[-1],
            'sma_50': IndicatorService.calculate_sma(close, 50).iloc[-1],
            'ema_12': IndicatorService.calculate_ema(close, 12).iloc[-1],
            'ema_26': IndicatorService.calculate_ema(close, 26).iloc[-1],
            'rsi_14': IndicatorService.calculate_rsi(close, 14).iloc[-1],
        }
        
        # MACD
        macd, signal, hist = IndicatorService.calculate_macd(close)
        indicators['macd'] = macd.iloc[-1]
        indicators['macd_signal'] = signal.iloc[-1]
        indicators['macd_histogram'] = hist.iloc[-1]
        
        # Bollinger Bands
        upper, middle, lower = IndicatorService.calculate_bollinger_bands(close)
        indicators['bb_upper'] = upper.iloc[-1]
        indicators['bb_middle'] = middle.iloc[-1]
        indicators['bb_lower'] = lower.iloc[-1]
        
        # ATR
        indicators['atr_14'] = IndicatorService.calculate_atr(high, low, close).iloc[-1]
        
        # Current price
        indicators['current_price'] = close.iloc[-1]
        indicators['timestamp'] = df['time'].iloc[-1]
        
        return indicators
