"""
Time utilities and timezone handling
"""
from datetime import datetime, timezone
import pytz

def get_utc_now() -> datetime:
    """Get current UTC datetime"""
    return datetime.now(timezone.utc)

def to_timezone(dt: datetime, tz_name: str) -> datetime:
    """Convert datetime to specific timezone"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    tz = pytz.timezone(tz_name)
    return dt.astimezone(tz)

def from_timestamp(timestamp: float, tz_name: str = "UTC") -> datetime:
    """Convert Unix timestamp to datetime in timezone"""
    dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    if tz_name != "UTC":
        dt = to_timezone(dt, tz_name)
    return dt

def format_datetime(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """Format datetime to string"""
    return dt.strftime(fmt)
