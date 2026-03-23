"""
SQLite database initialization and management
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional
from config.settings import DATABASE_PATH
from utils.logging import setup_logging

logger = setup_logging(__name__)

class DatabaseManager:
    """Manages SQLite database connection and operations"""
    
    def __init__(self, db_path: str = str(DATABASE_PATH)):
        self.db_path = db_path
        self.connection: Optional[sqlite3.Connection] = None
        self._ensure_db_exists()
    
    def _ensure_db_exists(self) -> None:
        """Create database file if it doesn't exist"""
        Path(self.db_path).touch(exist_ok=True)
        logger.info(f"Database path: {self.db_path}")
    
    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager for database connections"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            conn.close()
    
    def execute_script(self, script: str) -> None:
        """Execute SQL script"""
        with self.get_connection() as conn:
            conn.executescript(script)
            logger.info("Script executed successfully")
    
    def initialize_schema(self) -> None:
        """Create tables if they don't exist"""
        schema = """
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            broker_id TEXT NOT NULL,
            account_number TEXT UNIQUE NOT NULL,
            server TEXT NOT NULL,
            status TEXT DEFAULT 'inactive',
            balance REAL DEFAULT 0.0,
            equity REAL DEFAULT 0.0,
            margin REAL DEFAULT 0.0,
            margin_free REAL DEFAULT 0.0,
            leverage INTEGER DEFAULT 100,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_sync TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL,
            ticket INTEGER UNIQUE,
            symbol TEXT NOT NULL,
            direction TEXT NOT NULL,
            open_time TIMESTAMP NOT NULL,
            close_time TIMESTAMP,
            open_price REAL NOT NULL,
            close_price REAL,
            volume REAL NOT NULL,
            profit REAL DEFAULT 0.0,
            commission REAL DEFAULT 0.0,
            swap REAL DEFAULT 0.0,
            comment TEXT,
            status TEXT DEFAULT 'open',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
        );
        
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER,
            symbol TEXT NOT NULL,
            signal_type TEXT NOT NULL,
            indicator_values TEXT,
            confidence REAL DEFAULT 0.5,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            executed BOOLEAN DEFAULT 0,
            executed_at TIMESTAMP,
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
        );
        
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            order_type TEXT NOT NULL,
            price REAL NOT NULL,
            volume REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            executed_at TIMESTAMP,
            mt5_ticket INTEGER,
            error_message TEXT,
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
        );
        
        CREATE TABLE IF NOT EXISTS indicator_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            ohlc_data TEXT,
            calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP
        );
        
        CREATE INDEX IF NOT EXISTS idx_trades_account_symbol 
        ON trades(account_id, symbol);
        
        CREATE INDEX IF NOT EXISTS idx_trades_account_date 
        ON trades(account_id, open_time);
        
        CREATE INDEX IF NOT EXISTS idx_signals_symbol_created 
        ON signals(symbol, created_at);
        
        CREATE INDEX IF NOT EXISTS idx_orders_account_status 
        ON orders(account_id, status);
        """
        self.execute_script(schema)
        logger.info("Database schema initialized")

# Global database manager
db_manager = DatabaseManager()
