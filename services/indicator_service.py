"""
Technical indicator service - market data from MT5 plus a registry of indicators.

Every indicator in INDICATORS declares:
- where it is drawn ("overlay" on price, or its own "panel")
- how to compute it (returns named columns)
- a rule that reads the latest bar as bullish (+1), bearish (-1) or neutral (0),
  with a short human explanation

The Analysis page draws from the registry; the Signals service votes with it.
"""
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import MetaTrader5 as mt5
import numpy as np
import pandas as pd
import talib

from core.mt5_client import mt5_client
from utils.logging import setup_logging

logger = setup_logging(__name__)

TIMEFRAMES: Dict[str, int] = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
    "W1": mt5.TIMEFRAME_W1,
    "MN": mt5.TIMEFRAME_MN1,
}

Vote = Tuple[int, str]  # (+1 bullish / 0 neutral / -1 bearish, explanation)


@dataclass
class Indicator:
    key: str
    name: str
    kind: str          # "overlay" or "panel"
    group: str         # Trend / Momentum / Volatility / Volume
    compute: Callable[..., pd.DataFrame]
    vote: Optional[Callable[[pd.DataFrame, pd.DataFrame], Vote]] = None
    params: Dict[str, Any] = field(default_factory=dict)
    levels: List[float] = field(default_factory=list)   # reference lines for panels
    description: str = ""


def _arr(series: pd.Series) -> np.ndarray:
    return series.astype("float64").to_numpy()


def _last(series: pd.Series, back: int = 0) -> Optional[float]:
    clean = series.dropna()
    if len(clean) <= back:
        return None
    return float(clean.iloc[-1 - back])


# =========================
# COMPUTATIONS (each returns a DataFrame aligned to the price index)
# =========================
def _sma(df, period=20):
    return pd.DataFrame({f"SMA {period}": df["close"].rolling(period).mean()})


def _ema(df, period=20):
    return pd.DataFrame({f"EMA {period}": df["close"].ewm(span=period, adjust=False).mean()})


def _bbands(df, period=20, std=2.0):
    mid = df["close"].rolling(period).mean()
    dev = df["close"].rolling(period).std(ddof=0)
    return pd.DataFrame({"BB upper": mid + std * dev, "BB middle": mid, "BB lower": mid - std * dev})


def _keltner(df, period=20, mult=2.0):
    mid = df["close"].ewm(span=period, adjust=False).mean()
    atr = pd.Series(talib.ATR(_arr(df["high"]), _arr(df["low"]), _arr(df["close"]), period), index=df.index)
    return pd.DataFrame({"KC upper": mid + mult * atr, "KC middle": mid, "KC lower": mid - mult * atr})


def _donchian(df, period=20):
    upper = df["high"].rolling(period).max()
    lower = df["low"].rolling(period).min()
    return pd.DataFrame({"DC upper": upper, "DC middle": (upper + lower) / 2, "DC lower": lower})


def _psar(df, step=0.02, maximum=0.2):
    return pd.DataFrame({"PSAR": talib.SAR(_arr(df["high"]), _arr(df["low"]), step, maximum)}, index=df.index)


def _supertrend(df, period=10, mult=3.0):
    high, low, close = df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy()
    atr = talib.ATR(high.astype(float), low.astype(float), close.astype(float), period)
    hl2 = (high + low) / 2
    upper_basic, lower_basic = hl2 + mult * atr, hl2 - mult * atr
    upper, lower = upper_basic.copy(), lower_basic.copy()
    trend = np.ones(len(close))
    line = np.full(len(close), np.nan)
    for i in range(1, len(close)):
        if np.isnan(atr[i]):
            continue
        if np.isnan(atr[i - 1]):  # first bar with a valid ATR: start from the basic bands
            line[i] = lower[i]
            continue
        upper[i] = upper_basic[i] if (upper_basic[i] < upper[i - 1] or close[i - 1] > upper[i - 1]) else upper[i - 1]
        lower[i] = lower_basic[i] if (lower_basic[i] > lower[i - 1] or close[i - 1] < lower[i - 1]) else lower[i - 1]
        if close[i] > upper[i - 1]:
            trend[i] = 1
        elif close[i] < lower[i - 1]:
            trend[i] = -1
        else:
            trend[i] = trend[i - 1]
        line[i] = lower[i] if trend[i] == 1 else upper[i]
    return pd.DataFrame({"Supertrend": line, "Supertrend dir": trend}, index=df.index)


def _ichimoku(df, tenkan=9, kijun=26, senkou=52):
    high, low = df["high"], df["low"]
    conv = (high.rolling(tenkan).max() + low.rolling(tenkan).min()) / 2
    base = (high.rolling(kijun).max() + low.rolling(kijun).min()) / 2
    span_a = ((conv + base) / 2).shift(kijun)
    span_b = ((high.rolling(senkou).max() + low.rolling(senkou).min()) / 2).shift(kijun)
    return pd.DataFrame({"Tenkan": conv, "Kijun": base, "Senkou A": span_a, "Senkou B": span_b})


def _rsi(df, period=14):
    return pd.DataFrame({"RSI": talib.RSI(_arr(df["close"]), period)}, index=df.index)


def _macd(df, fast=12, slow=26, signal=9):
    macd, sig, hist = talib.MACD(_arr(df["close"]), fast, slow, signal)
    return pd.DataFrame({"MACD": macd, "Signal": sig, "Histogram": hist}, index=df.index)


def _stoch(df, k=14, d=3, smooth=3):
    slowk, slowd = talib.STOCH(_arr(df["high"]), _arr(df["low"]), _arr(df["close"]),
                               fastk_period=k, slowk_period=smooth, slowk_matype=0,
                               slowd_period=d, slowd_matype=0)
    return pd.DataFrame({"%K": slowk, "%D": slowd}, index=df.index)


def _cci(df, period=20):
    return pd.DataFrame({"CCI": talib.CCI(_arr(df["high"]), _arr(df["low"]), _arr(df["close"]), period)},
                        index=df.index)


def _willr(df, period=14):
    return pd.DataFrame({"Williams %R": talib.WILLR(_arr(df["high"]), _arr(df["low"]), _arr(df["close"]), period)},
                        index=df.index)


def _adx(df, period=14):
    h, l, c = _arr(df["high"]), _arr(df["low"]), _arr(df["close"])
    return pd.DataFrame({
        "ADX": talib.ADX(h, l, c, period),
        "+DI": talib.PLUS_DI(h, l, c, period),
        "-DI": talib.MINUS_DI(h, l, c, period),
    }, index=df.index)


def _atr(df, period=14):
    return pd.DataFrame({"ATR": talib.ATR(_arr(df["high"]), _arr(df["low"]), _arr(df["close"]), period)},
                        index=df.index)


def _mfi(df, period=14):
    return pd.DataFrame({"MFI": talib.MFI(_arr(df["high"]), _arr(df["low"]), _arr(df["close"]),
                                          _arr(df["volume"]), period)}, index=df.index)


def _roc(df, period=12):
    return pd.DataFrame({"ROC": talib.ROC(_arr(df["close"]), period)}, index=df.index)


def _obv(df, signal=20):
    obv = pd.Series(talib.OBV(_arr(df["close"]), _arr(df["volume"])), index=df.index)
    return pd.DataFrame({"OBV": obv, "OBV signal": obv.rolling(signal).mean()})


def _volume(df):
    return pd.DataFrame({"Volume": df["volume"]})


# =========================
# VOTING RULES (latest bar)
# =========================
def _v_ma(col: str):
    def vote(ind, df):
        ma, close = _last(ind[col]), _last(df["close"])
        prev = _last(ind[col], 5)
        if ma is None or close is None:
            return 0, "not enough data"
        rising = prev is not None and ma > prev
        if close > ma and rising:
            return 1, f"price above rising {col}"
        if close < ma and not rising:
            return -1, f"price below falling {col}"
        return 0, f"price {'above' if close > ma else 'below'} {col}, slope disagrees"
    return vote


def _v_bb(ind, df):
    close, up, lo = _last(df["close"]), _last(ind["BB upper"]), _last(ind["BB lower"])
    if None in (close, up, lo):
        return 0, "not enough data"
    if close < lo:
        return 1, "closed below lower band (stretched down)"
    if close > up:
        return -1, "closed above upper band (stretched up)"
    pos = (close - lo) / (up - lo) if up > lo else 0.5
    return 0, f"inside bands ({pos:.0%} of range)"


def _v_keltner(ind, df):
    close, up, lo = _last(df["close"]), _last(ind["KC upper"]), _last(ind["KC lower"])
    if None in (close, up, lo):
        return 0, "not enough data"
    if close > up:
        return 1, "breakout above Keltner channel"
    if close < lo:
        return -1, "breakdown below Keltner channel"
    return 0, "inside channel"


def _v_donchian(ind, df):
    close = _last(df["close"])
    up, lo = _last(ind["DC upper"], 1), _last(ind["DC lower"], 1)
    if None in (close, up, lo):
        return 0, "not enough data"
    if close >= up:
        return 1, "new high: breakout above prior channel"
    if close <= lo:
        return -1, "new low: breakdown below prior channel"
    return 0, "inside channel"


def _v_psar(ind, df):
    sar, close = _last(ind["PSAR"]), _last(df["close"])
    if sar is None or close is None:
        return 0, "not enough data"
    return (1, "SAR dots below price") if sar < close else (-1, "SAR dots above price")


def _v_supertrend(ind, df):
    d = _last(ind["Supertrend dir"])
    if d is None or np.isnan(_last(ind["Supertrend"]) or np.nan):
        return 0, "not enough data"
    return (1, "Supertrend is up") if d > 0 else (-1, "Supertrend is down")


def _v_ichimoku(ind, df):
    close = _last(df["close"])
    a, b, t, k = (_last(ind[c]) for c in ("Senkou A", "Senkou B", "Tenkan", "Kijun"))
    if None in (close, a, b, t, k):
        return 0, "not enough data"
    top, bottom = max(a, b), min(a, b)
    if close > top and t > k:
        return 1, "price above cloud, Tenkan above Kijun"
    if close < bottom and t < k:
        return -1, "price below cloud, Tenkan below Kijun"
    return 0, "inside cloud or lines disagree"


def _v_rsi(ind, df):
    r = _last(ind["RSI"])
    if r is None:
        return 0, "not enough data"
    if r < 30:
        return 1, f"oversold ({r:.1f} < 30)"
    if r > 70:
        return -1, f"overbought ({r:.1f} > 70)"
    return 0, f"neutral ({r:.1f})"


def _v_macd(ind, df):
    m, s, h, h_prev = _last(ind["MACD"]), _last(ind["Signal"]), _last(ind["Histogram"]), _last(ind["Histogram"], 1)
    if None in (m, s, h, h_prev):
        return 0, "not enough data"
    if m > s and h >= h_prev:
        return 1, "MACD above signal, histogram growing"
    if m < s and h <= h_prev:
        return -1, "MACD below signal, histogram falling"
    return 0, "MACD and histogram disagree (momentum fading)"


def _v_stoch(ind, df):
    k, d = _last(ind["%K"]), _last(ind["%D"])
    k1, d1 = _last(ind["%K"], 1), _last(ind["%D"], 1)
    if None in (k, d, k1, d1):
        return 0, "not enough data"
    if k < 20 and k > d:
        return 1, f"oversold and turning up (%K {k:.0f})" + (" — fresh cross" if k1 <= d1 else "")
    if k > 80 and k < d:
        return -1, f"overbought and turning down (%K {k:.0f})" + (" — fresh cross" if k1 >= d1 else "")
    if k < 20:
        return 0, f"oversold, no turn yet (%K {k:.0f})"
    if k > 80:
        return 0, f"overbought, no turn yet (%K {k:.0f})"
    return 0, f"mid-range (%K {k:.0f})"


def _v_cci(ind, df):
    c, c1 = _last(ind["CCI"]), _last(ind["CCI"], 1)
    if c is None or c1 is None:
        return 0, "not enough data"
    if c < -100:
        return 1, f"oversold ({c:.0f} < -100)" + (", turning up" if c > c1 else "")
    if c > 100:
        return -1, f"overbought ({c:.0f} > +100)" + (", turning down" if c < c1 else "")
    return 0, f"neutral ({c:.0f})"


def _v_willr(ind, df):
    w = _last(ind["Williams %R"])
    if w is None:
        return 0, "not enough data"
    if w < -80:
        return 1, f"oversold ({w:.0f} < -80)"
    if w > -20:
        return -1, f"overbought ({w:.0f} > -20)"
    return 0, f"neutral ({w:.0f})"


def _v_adx(ind, df):
    a, p, m = _last(ind["ADX"]), _last(ind["+DI"]), _last(ind["-DI"])
    if None in (a, p, m):
        return 0, "not enough data"
    if a < 20:
        return 0, f"weak trend (ADX {a:.0f} < 20)"
    if p > m:
        return 1, f"trending up (ADX {a:.0f}, +DI > -DI)"
    return -1, f"trending down (ADX {a:.0f}, -DI > +DI)"


def _v_mfi(ind, df):
    v = _last(ind["MFI"])
    if v is None:
        return 0, "not enough data"
    if v < 20:
        return 1, f"money flow oversold ({v:.0f})"
    if v > 80:
        return -1, f"money flow overbought ({v:.0f})"
    return 0, f"neutral ({v:.0f})"


def _v_roc(ind, df):
    v = _last(ind["ROC"])
    if v is None:
        return 0, "not enough data"
    if abs(v) < 0.02:
        return 0, f"flat ({v:+.2f}%)"
    return (1, f"positive momentum ({v:+.2f}%)") if v > 0 else (-1, f"negative momentum ({v:+.2f}%)")


def _v_obv(ind, df):
    o, s = _last(ind["OBV"]), _last(ind["OBV signal"])
    if o is None or s is None:
        return 0, "not enough data"
    return (1, "OBV above its average (accumulation)") if o > s else (-1, "OBV below its average (distribution)")


# =========================
# REGISTRY
# =========================
INDICATORS: Dict[str, Indicator] = {i.key: i for i in [
    # Overlays
    Indicator("sma", "SMA", "overlay", "Trend", _sma, None, {"period": 50},
              description="Simple moving average"),
    Indicator("ema", "EMA", "overlay", "Trend", _ema, None, {"period": 20},
              description="Exponential moving average"),
    Indicator("bb", "Bollinger Bands", "overlay", "Volatility", _bbands, _v_bb, {"period": 20, "std": 2.0},
              description="Mean ± standard deviations; closes outside bands are stretched"),
    Indicator("keltner", "Keltner Channel", "overlay", "Volatility", _keltner, _v_keltner, {"period": 20, "mult": 2.0},
              description="EMA ± ATR; closes outside signal breakouts"),
    Indicator("donchian", "Donchian Channel", "overlay", "Volatility", _donchian, _v_donchian, {"period": 20},
              description="Highest high / lowest low; new extremes are breakouts"),
    Indicator("psar", "Parabolic SAR", "overlay", "Trend", _psar, _v_psar, {"step": 0.02, "maximum": 0.2},
              description="Trailing stop dots that flip with the trend"),
    Indicator("supertrend", "Supertrend", "overlay", "Trend", _supertrend, _v_supertrend, {"period": 10, "mult": 3.0},
              description="ATR trailing line that flips with the trend"),
    Indicator("ichimoku", "Ichimoku Cloud", "overlay", "Trend", _ichimoku, _v_ichimoku,
              {"tenkan": 9, "kijun": 26, "senkou": 52},
              description="Cloud, conversion and base lines"),
    # Panels
    Indicator("rsi", "RSI", "panel", "Momentum", _rsi, _v_rsi, {"period": 14}, [30, 50, 70],
              "Relative Strength Index: <30 oversold, >70 overbought"),
    Indicator("macd", "MACD", "panel", "Trend", _macd, _v_macd, {"fast": 12, "slow": 26, "signal": 9}, [0],
              "Moving average convergence/divergence"),
    Indicator("stoch", "Stochastic", "panel", "Momentum", _stoch, _v_stoch, {"k": 14, "d": 3, "smooth": 3}, [20, 80],
              "Close vs recent range: <20 oversold, >80 overbought; %K/%D crosses"),
    Indicator("cci", "CCI", "panel", "Momentum", _cci, _v_cci, {"period": 20}, [-100, 0, 100],
              "Commodity Channel Index: beyond ±100 is stretched"),
    Indicator("willr", "Williams %R", "panel", "Momentum", _willr, _v_willr, {"period": 14}, [-80, -20],
              "Close vs recent range: <-80 oversold, >-20 overbought"),
    Indicator("adx", "ADX / DMI", "panel", "Trend", _adx, _v_adx, {"period": 14}, [20, 25],
              "Trend strength (ADX) and direction (+DI vs -DI)"),
    Indicator("mfi", "MFI", "panel", "Volume", _mfi, _v_mfi, {"period": 14}, [20, 80],
              "Money Flow Index: volume-weighted RSI"),
    Indicator("roc", "ROC", "panel", "Momentum", _roc, _v_roc, {"period": 12}, [0],
              "Rate of change in % over N bars"),
    Indicator("obv", "OBV", "panel", "Volume", _obv, _v_obv, {"signal": 20}, [],
              "On-balance volume vs its average"),
    Indicator("atr", "ATR", "panel", "Volatility", _atr, None, {"period": 14}, [],
              "Average True Range (volatility; used for stops)"),
    Indicator("volume", "Volume", "panel", "Volume", _volume, None, {}, [],
              "Tick volume per bar"),
]}

OVERLAYS = [k for k, i in INDICATORS.items() if i.kind == "overlay"]
PANELS = [k for k, i in INDICATORS.items() if i.kind == "panel"]


class IndicatorService:
    """Market data and indicator calculations"""

    # =========================
    # MT5 DATA
    # =========================
    @staticmethod
    def get_ohlc_data(
        symbol: str,
        timeframe: str,
        count: int = 300,
        login: Optional[int] = None,
        password: Optional[str] = None,
        server: Optional[str] = None,
    ) -> Optional[pd.DataFrame]:
        """Fetch the latest `count` bars as a DataFrame (time is MT5 server time)"""
        mt5_tf = TIMEFRAMES.get(timeframe)
        if mt5_tf is None:
            logger.error(f"Unknown timeframe: {timeframe}")
            return None

        connected = False
        try:
            if login is not None:
                if not mt5_client.initialize(login, password, server):
                    logger.error(f"Failed to connect to MT5 with login {login}")
                    return None
                connected = True

            if not mt5.symbol_select(symbol, True):
                logger.warning(f"Symbol {symbol} not available: {mt5.last_error()}")
                return None

            rates = mt5.copy_rates_from_pos(symbol, mt5_tf, 0, int(count))
            if rates is None or len(rates) == 0:
                logger.warning(f"No rates for {symbol} {timeframe}: {mt5.last_error()}")
                return None

            df = pd.DataFrame(rates)
            df["time"] = pd.to_datetime(df["time"], unit="s")
            df = df.rename(columns={"tick_volume": "volume"})
            return df[["time", "open", "high", "low", "close", "volume", "spread"]].astype(
                {"open": float, "high": float, "low": float, "close": float, "volume": float}
            )
        except Exception as e:
            logger.exception(f"Error fetching OHLC data for {symbol}: {e}")
            return None
        finally:
            if connected:
                mt5_client.shutdown()

    @staticmethod
    def get_market_snapshot(symbols: Optional[List[str]] = None, login: Optional[int] = None,
                            password: Optional[str] = None, server: Optional[str] = None) -> Dict[str, Any]:
        """Tradable symbols and their specs, for pickers (one connection)"""
        if login is not None and not mt5_client.initialize(login, password, server):
            return {}
        try:
            infos = mt5.symbols_get() or ()
            visible = [s.name for s in infos if s.visible]
            return {
                "visible": visible,
                "all": [s.name for s in infos],
                "digits": {s.name: s.digits for s in infos},
                "descriptions": {s.name: s.description for s in infos},
            }
        finally:
            if login is not None:
                mt5_client.shutdown()

    # =========================
    # REGISTRY HELPERS
    # =========================
    @staticmethod
    def compute(df: pd.DataFrame, key: str, **params) -> pd.DataFrame:
        """Compute one registry indicator (params override its defaults)"""
        ind = INDICATORS[key]
        merged = {**ind.params, **params}
        return ind.compute(df, **merged)

    @staticmethod
    def evaluate(df: pd.DataFrame, keys: Optional[List[str]] = None,
                 params: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        """Run each indicator's rule on the latest bar"""
        params = params or {}
        results = []
        for key in keys or list(INDICATORS):
            ind = INDICATORS[key]
            if ind.vote is None:
                continue
            try:
                values = IndicatorService.compute(df, key, **params.get(key, {}))
                vote, reason = ind.vote(values, df)
            except Exception as e:
                logger.warning(f"{ind.name} failed: {e}")
                vote, reason = 0, "calculation failed"
            results.append({"key": key, "name": ind.name, "group": ind.group, "vote": vote, "reason": reason})
        return results

    # =========================
    # CLASSIC HELPERS (kept for existing callers)
    # =========================
    @staticmethod
    def calculate_sma(data: pd.Series, period: int = 20) -> pd.Series:
        return data.rolling(window=period).mean()

    @staticmethod
    def calculate_ema(data: pd.Series, period: int = 20) -> pd.Series:
        return data.ewm(span=period, adjust=False).mean()

    @staticmethod
    def calculate_rsi(data: pd.Series, period: int = 14) -> pd.Series:
        return pd.Series(talib.RSI(_arr(data), period), index=data.index)

    @staticmethod
    def calculate_macd(data: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
        macd, sig, hist = talib.MACD(_arr(data), fast, slow, signal)
        return (pd.Series(macd, index=data.index), pd.Series(sig, index=data.index),
                pd.Series(hist, index=data.index))

    @staticmethod
    def calculate_bollinger_bands(data: pd.Series, period: int = 20, std_dev: float = 2.0):
        mid = data.rolling(period).mean()
        dev = data.rolling(period).std(ddof=0)
        return mid + dev * std_dev, mid, mid - dev * std_dev

    @staticmethod
    def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        return pd.Series(talib.ATR(_arr(high), _arr(low), _arr(close), period), index=close.index)

    @staticmethod
    def _safe_last(series: pd.Series):
        return _last(series)

    @staticmethod
    def calculate_all_indicators(df: pd.DataFrame) -> Dict[str, Any]:
        """Latest value of every indicator, as a flat dict"""
        if df is None or df.empty:
            logger.error("Empty dataframe provided to indicator calculation")
            return {}
        try:
            close = df["close"]
            out: Dict[str, Any] = {
                "sma_20": _last(close.rolling(20).mean()),
                "sma_50": _last(close.rolling(50).mean()),
                "ema_12": _last(close.ewm(span=12, adjust=False).mean()),
                "ema_26": _last(close.ewm(span=26, adjust=False).mean()),
                "current_price": _last(close),
                "timestamp": df["time"].iloc[-1] if "time" in df else None,
            }
            names = {
                "rsi": {"RSI": "rsi_14"},
                "macd": {"MACD": "macd", "Signal": "macd_signal", "Histogram": "macd_histogram"},
                "bb": {"BB upper": "bb_upper", "BB middle": "bb_middle", "BB lower": "bb_lower"},
                "atr": {"ATR": "atr_14"},
                "stoch": {"%K": "stoch_k", "%D": "stoch_d"},
                "cci": {"CCI": "cci_20"},
                "willr": {"Williams %R": "williams_r"},
                "adx": {"ADX": "adx", "+DI": "plus_di", "-DI": "minus_di"},
                "mfi": {"MFI": "mfi"},
                "roc": {"ROC": "roc"},
                "psar": {"PSAR": "psar"},
                "supertrend": {"Supertrend": "supertrend"},
            }
            for key, columns in names.items():
                values = IndicatorService.compute(df, key)
                for col, name in columns.items():
                    out[name] = _last(values[col])
            return out
        except Exception as e:
            logger.exception(f"Error calculating indicators: {e}")
            return {}
