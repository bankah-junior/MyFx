"""
Constants and enumerations
"""
from enum import Enum

class OrderType(str, Enum):
    """Order types"""
    BUY = "BUY"
    SELL = "SELL"

class OrderStatus(str, Enum):
    """Order statuses"""
    PENDING = "PENDING"
    EXECUTED = "EXECUTED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"

class SignalType(str, Enum):
    """Trading signals"""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    NEUTRAL = "NEUTRAL"

class TradeStatus(str, Enum):
    """Trade statuses"""
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PENDING = "PENDING"

class Timeframe(str, Enum):
    """Chart timeframes"""
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"
    W1 = "W1"
    MN = "MN"

# Timeframe to minutes mapping
TIMEFRAME_MINUTES = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 60,
    "H4": 240,
    "D1": 1440,
    "W1": 10080,
    "MN": 43200,
}

# Common symbols
MAJOR_PAIRS = [
    "EURUSD", "GBPUSD", "USDJPY", "USDCHF", 
    "AUDUSD", "NZDUSD", "USDCAD"
]

CROSSES = [
    "EURJPY", "EURGBP", "EURCHF", "AUDJPY",
    "GBPJPY", "CHFJPY", "EURAUD", "EURCAD"
]

# MT5 Constants
MT5_FILLS = {
    "FOK": 1,  # Fill or Kill
    "IOC": 2,  # Immediate or Cancel
    "RETURN": 3,  # Return remaining
}
