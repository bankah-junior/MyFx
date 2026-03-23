"""
Technical indicator service - calculates various indicators for analysis
"""

from typing import Optional, Dict, Any
import numpy as np
import pandas as pd
import MetaTrader5 as mt5

from core.mt5_client import mt5_client
from config.constants import TIMEFRAME_MINUTES
from utils.logging import setup_logging

logger = setup_logging(__name__)


class IndicatorService:
    """Service for calculating technical indicators"""

    # =========================
    # MT5 DATA FETCHING
    # =========================
    @staticmethod
    def get_ohlc_data(
        symbol: str,
        timeframe: str,
        count: int = 100,
        login: Optional[int] = None,
        password: Optional[str] = None,
        server: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        """
        Fetch OHLC data from MT5 and return as DataFrame
        """

        connected = False

        try:
            # Connect if credentials provided
            if login is not None:
                if not mt5_client.initialize(login, password, server):
                    logger.error(f"Failed to connect to MT5 with login {login}")
                    return None
                connected = True

            # Validate timeframe
            timeframe_minutes = TIMEFRAME_MINUTES.get(timeframe)
            if timeframe_minutes is None:
                logger.error(f"Unknown timeframe: {timeframe}")
                return None

            timeframe_map = {
                1: mt5.TIMEFRAME_M1,
                5: mt5.TIMEFRAME_M5,
                15: mt5.TIMEFRAME_M15,
                30: mt5.TIMEFRAME_M30,
                60: mt5.TIMEFRAME_H1,
                240: mt5.TIMEFRAME_H4,
                1440: mt5.TIMEFRAME_D1,
            }

            if timeframe_minutes not in timeframe_map:
                logger.error(f"Unsupported timeframe: {timeframe}")
                return None

            mt5_timeframe = timeframe_map[timeframe_minutes]

            # Fetch rates
            rates = mt5_client.get_rates(symbol, mt5_timeframe, count)

            if rates is None or len(rates) == 0:
                logger.warning(f"No rates fetched for {symbol} {timeframe}")
                return None

            df = pd.DataFrame(rates)

            # Normalize columns
            if 'tick_volume' in df.columns:
                df.rename(columns={'tick_volume': 'volume'}, inplace=True)
            elif 'real_volume' in df.columns:
                df.rename(columns={'real_volume': 'volume'}, inplace=True)
            else:
                df['volume'] = 0

            df['time'] = pd.to_datetime(df['time'], unit='s')

            required_cols = ['time', 'open', 'high', 'low', 'close', 'volume']
            missing = [col for col in required_cols if col not in df.columns]

            if missing:
                logger.error(f"Missing columns: {missing}")
                return None

            return df[required_cols]

        except Exception as e:
            logger.exception(f"Error fetching OHLC data for {symbol}: {e}")
            return None

        finally:
            if connected:
                mt5_client.shutdown()

    # =========================
    # INDICATORS
    # =========================
    @staticmethod
    def calculate_sma(data: pd.Series, period: int = 20) -> pd.Series:
        return data.rolling(window=period).mean()

    @staticmethod
    def calculate_ema(data: pd.Series, period: int = 20) -> pd.Series:
        return data.ewm(span=period, adjust=False).mean()

    @staticmethod
    def calculate_rsi(data: pd.Series, period: int = 14) -> pd.Series:
        delta = data.diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()

        avg_loss = avg_loss.replace(0, np.nan)

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

        return rsi

    @staticmethod
    def calculate_macd(
        data: pd.Series,
        fast: int = 12,
        slow: int = 26,
        signal: int = 9
    ):
        ema_fast = data.ewm(span=fast, adjust=False).mean()
        ema_slow = data.ewm(span=slow, adjust=False).mean()

        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line

        return macd_line, signal_line, histogram

    @staticmethod
    def calculate_bollinger_bands(
        data: pd.Series,
        period: int = 20,
        std_dev: float = 2.0
    ):
        middle = data.rolling(window=period).mean()
        std = data.rolling(window=period).std(ddof=0)

        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)

        return upper, middle, lower

    @staticmethod
    def calculate_atr(
        high: pd.Series,
        low: pd.Series,
        close: pd.Series,
        period: int = 14
    ) -> pd.Series:
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()

        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Wilder smoothing
        atr = true_range.ewm(alpha=1/period, adjust=False).mean()

        return atr

    # =========================
    # SAFE VALUE HELPER
    # =========================
    @staticmethod
    def _safe_last(series: pd.Series):
        if series is None or len(series.dropna()) == 0:
            return None
        return series.dropna().iloc[-1]

    # =========================
    # AGGREGATOR
    # =========================
    @staticmethod
    def calculate_all_indicators(df: pd.DataFrame) -> Dict[str, Any]:

        if df is None or df.empty:
            logger.error("Empty dataframe provided to indicator calculation")
            return {}

        try:
            close = df['close']
            high = df['high']
            low = df['low']

            indicators = {}

            # Moving averages
            indicators['sma_20'] = IndicatorService._safe_last(
                IndicatorService.calculate_sma(close, 20)
            )
            indicators['sma_50'] = IndicatorService._safe_last(
                IndicatorService.calculate_sma(close, 50)
            )
            indicators['ema_12'] = IndicatorService._safe_last(
                IndicatorService.calculate_ema(close, 12)
            )
            indicators['ema_26'] = IndicatorService._safe_last(
                IndicatorService.calculate_ema(close, 26)
            )

            # RSI
            indicators['rsi_14'] = IndicatorService._safe_last(
                IndicatorService.calculate_rsi(close, 14)
            )

            # MACD
            macd, signal, hist = IndicatorService.calculate_macd(close)
            indicators['macd'] = IndicatorService._safe_last(macd)
            indicators['macd_signal'] = IndicatorService._safe_last(signal)
            indicators['macd_histogram'] = IndicatorService._safe_last(hist)

            # Bollinger Bands
            upper, middle, lower = IndicatorService.calculate_bollinger_bands(close)
            indicators['bb_upper'] = IndicatorService._safe_last(upper)
            indicators['bb_middle'] = IndicatorService._safe_last(middle)
            indicators['bb_lower'] = IndicatorService._safe_last(lower)

            # ATR
            indicators['atr_14'] = IndicatorService._safe_last(
                IndicatorService.calculate_atr(high, low, close)
            )

            # Metadata
            indicators['current_price'] = IndicatorService._safe_last(close)
            indicators['timestamp'] = df['time'].iloc[-1] if 'time' in df else None

            return indicators

        except Exception as e:
            logger.exception(f"Error calculating indicators: {e}")
            return {}