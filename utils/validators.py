"""
Input validation utilities
"""
import re
from typing import Optional

def validate_email(email: str) -> bool:
    """Validate email format"""
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(pattern, email) is not None

def validate_account_number(account_num: str) -> bool:
    """Validate MT5 account number format"""
    return account_num.isdigit() and len(account_num) >= 5

def validate_symbol(symbol: str) -> bool:
    """Basic symbol validation (3+ characters, alphanumeric)"""
    return len(symbol) >= 3 and symbol.isalnum() and symbol.isupper()

def validate_positive_float(value: float) -> bool:
    """Validate positive number"""
    try:
        return float(value) > 0
    except (ValueError, TypeError):
        return False

def validate_percentage(value: float) -> bool:
    """Validate percentage (0-100)"""
    try:
        val = float(value)
        return 0 <= val <= 100
    except (ValueError, TypeError):
        return False

def safe_float(value: Optional[str], default: float = 0.0) -> float:
    """Safely convert string to float"""
    try:
        return float(value) if value else default
    except (ValueError, TypeError):
        return default
