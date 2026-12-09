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

# How much each indicator family counts in the combined vote
DEFAULT_GROUP_WEIGHTS = {"Trend": 1.0, "Momentum": 1.0, "Volatility": 0.75, "Volume": 0.5}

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
    
    # =====================================================================
    # Multi-indicator engine
    # =====================================================================
    @staticmethod
    def score_votes(votes: List[Dict[str, Any]], adx: Optional[float] = None,
                    group_weights: Optional[Dict[str, float]] = None,
                    adaptive: bool = True, threshold: float = 0.2) -> Dict[str, Any]:
        """
        Combine indicator votes into one signal.

        Each vote (+1/0/-1) is weighted by its group. In adaptive mode the
        market regime shifts the weights: in a strong trend (ADX >= 25)
        trend-followers count more and oscillators less (they stay
        "overbought" in trends); in a range (ADX < 20) the reverse.
        """
        weights = dict(DEFAULT_GROUP_WEIGHTS)
        weights.update(group_weights or {})

        regime = "unknown"
        if adx is not None:
            regime = "trending" if adx >= 25 else "ranging" if adx < 20 else "transition"
        if adaptive and regime == "trending":
            weights["Trend"] *= 1.5
            weights["Momentum"] *= 0.5
        elif adaptive and regime == "ranging":
            weights["Trend"] *= 0.5
            weights["Momentum"] *= 1.5

        total_w = sum(weights.get(v["group"], 1.0) for v in votes)
        score = sum(weights.get(v["group"], 1.0) * v["vote"] for v in votes) / total_w if total_w else 0.0

        if score >= threshold:
            signal = "BUY"
        elif score <= -threshold:
            signal = "SELL"
        else:
            signal = "HOLD"

        bulls = sum(1 for v in votes if v["vote"] > 0)
        bears = sum(1 for v in votes if v["vote"] < 0)
        return {
            "signal": signal,
            "score": round(score, 3),
            # Score of +/-0.6 or beyond already means broad agreement
            "confidence": round(min(abs(score) / 0.6, 1.0), 3),
            "bulls": bulls,
            "bears": bears,
            "neutral": len(votes) - bulls - bears,
            "regime": regime,
            "weights": weights,
        }

    @staticmethod
    def trade_plan(signal: str, price: float, atr: Optional[float],
                   atr_mult: float = 1.5, reward_ratio: float = 2.0) -> Optional[Dict[str, float]]:
        """ATR-based stop and target for a BUY/SELL signal"""
        if signal not in ("BUY", "SELL") or not atr or not price:
            return None
        risk = atr * atr_mult
        direction = 1 if signal == "BUY" else -1
        return {
            "entry": price,
            "stop_loss": price - direction * risk,
            "take_profit": price + direction * risk * reward_ratio,
            "risk_distance": risk,
            "atr": atr,
        }

    @staticmethod
    def analyze_frame(df, keys: Optional[List[str]] = None, adaptive: bool = True,
                      group_weights: Optional[Dict[str, float]] = None, threshold: float = 0.2,
                      atr_mult: float = 1.5, reward_ratio: float = 2.0) -> Dict[str, Any]:
        """Full signal for an OHLC DataFrame"""
        votes = IndicatorService.evaluate(df, keys)
        adx = IndicatorService.compute(df, "adx")["ADX"].dropna()
        atr = IndicatorService.compute(df, "atr")["ATR"].dropna()
        adx_value = float(adx.iloc[-1]) if len(adx) else None
        atr_value = float(atr.iloc[-1]) if len(atr) else None
        price = float(df["close"].iloc[-1])

        result = SignalService.score_votes(votes, adx_value, group_weights, adaptive, threshold)
        result.update({
            "price": price,
            "time": df["time"].iloc[-1],
            "adx": adx_value,
            "atr": atr_value,
            "votes": votes,
            "plan": SignalService.trade_plan(result["signal"], price, atr_value, atr_mult, reward_ratio),
        })
        return result

    @staticmethod
    def analyze_symbol(symbol: str, timeframe: str = "H1",
                      login: Optional[int] = None, password: Optional[str] = None,
                      server: Optional[str] = None, bars: int = 300, **options) -> Optional[Dict[str, Any]]:
        """
        Fetch data and produce the multi-indicator signal for one symbol/timeframe.

        Keeps the older keys (price, signal, confidence, indicators, components)
        for existing callers.
        """
        df = IndicatorService.get_ohlc_data(symbol, timeframe, count=bars,
                                            login=login, password=password, server=server)
        if df is None or len(df) < 60:
            logger.error(f"Not enough data for {symbol} {timeframe}")
            return None

        result = SignalService.analyze_frame(df, **options)
        indicators = IndicatorService.calculate_all_indicators(df)
        result.update({
            "symbol": symbol,
            "timeframe": timeframe,
            "timestamp": result["time"].isoformat(),
            "indicators": indicators,
            "components": {v["key"]: ("BUY" if v["vote"] > 0 else "SELL" if v["vote"] < 0 else "HOLD")
                           for v in result["votes"]},
        })
        return result

    @staticmethod
    def analyze_many(symbols: List[str], timeframes: List[str], login: Optional[int] = None,
                     password: Optional[str] = None, server: Optional[str] = None,
                     bars: int = 300, **options) -> List[Dict[str, Any]]:
        """Signals for several symbols x timeframes over a single MT5 connection"""
        from core.mt5_client import mt5_client

        if login is not None and not mt5_client.initialize(login, password, server):
            return []
        results = []
        try:
            for symbol in symbols:
                for timeframe in timeframes:
                    df = IndicatorService.get_ohlc_data(symbol, timeframe, count=bars)
                    if df is None or len(df) < 60:
                        results.append({"symbol": symbol, "timeframe": timeframe, "error": "no data"})
                        continue
                    r = SignalService.analyze_frame(df, **options)
                    r.update({"symbol": symbol, "timeframe": timeframe})
                    results.append(r)
        finally:
            if login is not None:
                mt5_client.shutdown()
        return results
