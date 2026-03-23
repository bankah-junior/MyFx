"""
Application settings and configuration
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Paths
BASE_DIR = Path(__file__).parent.parent
DATABASE_PATH = BASE_DIR / "trading.db"

# MT5 Configuration
MT5_TIMEOUT = 5000  # milliseconds

# Streamlit Configuration
STREAMLIT_CONFIG = {
    "page_icon": "📈",
    "layout": "wide",
    "initial_sidebar_state": "expanded",
}

# Default chart settings
CHART_HEIGHT = 600
CHART_WIDTH = 1200

# Risk Management Defaults
DEFAULT_RISK_PERCENT = 2.0  # Risk 2% per trade
MAX_DAILY_LOSS_PERCENT = 5.0
DEFAULT_POSITION_SIZE = 1.0  # Lot size

# Timezone
TIMEZONE = "UTC"

# Database
SQLITE_DB = str(DATABASE_PATH)
