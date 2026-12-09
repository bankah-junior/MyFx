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
        self.initialize_schema()
    
    def _ensure_db_exists(self) -> None:
        """Create database file if it doesn't exist"""
        Path(self.db_path).touch(exist_ok=True)
        logger.info(f"Database path: {self.db_path}")
    
    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager for database connections"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        # SQLite ignores ON DELETE CASCADE unless this is switched on per connection
        conn.execute("PRAGMA foreign_keys = ON")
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
            login INTEGER,
            password_encrypted TEXT,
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
        self.run_migrations()
        logger.info("Database schema initialized")
    
    def run_migrations(self) -> None:
        """Run database migrations to add new columns if needed"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Check if login and password_encrypted columns exist in accounts table
            cursor.execute("PRAGMA table_info(accounts)")
            columns = [row[1] for row in cursor.fetchall()]
            
            if 'login' not in columns:
                try:
                    cursor.execute("ALTER TABLE accounts ADD COLUMN login INTEGER")
                    logger.info("Added 'login' column to accounts table")
                except Exception as e:
                    if "duplicate column name" not in str(e).lower():
                        logger.error(f"Failed to add login column: {e}")
            
            if 'password_encrypted' not in columns:
                try:
                    cursor.execute("ALTER TABLE accounts ADD COLUMN password_encrypted TEXT")
                    logger.info("Added 'password_encrypted' column to accounts table")
                except Exception as e:
                    if "duplicate column name" not in str(e).lower():
                        logger.error(f"Failed to add password_encrypted column: {e}")

            # Details read straight from the MT5 terminal (one-click detection)
            detection_columns = {
                "terminal_path": "TEXT",
                "account_name": "TEXT",
                "company": "TEXT",
                "currency": "TEXT",
                "trade_mode": "INTEGER",
            }
            for column, column_type in detection_columns.items():
                if column not in columns:
                    try:
                        cursor.execute(f"ALTER TABLE accounts ADD COLUMN {column} {column_type}")
                        logger.info(f"Added '{column}' column to accounts table")
                    except Exception as e:
                        if "duplicate column name" not in str(e).lower():
                            logger.error(f"Failed to add {column} column: {e}")

            cursor.execute("PRAGMA user_version")
            version = cursor.fetchone()[0]

            if version < 1:
                # v1: trades used to be stored one row per MT5 *deal* (entry and exit
                # separately, deposits included). They are now one row per position.
                # The old rows can't be converted, so clear them; the next sync
                # re-imports everything from MT5. Also drop trades whose account
                # was deleted (cascade wasn't enforced before).
                cursor.execute("DELETE FROM trades")
                logger.info(f"Migration v1: cleared {cursor.rowcount} deal-based trade rows; re-sync to rebuild")
                cursor.execute("DELETE FROM orders WHERE account_id NOT IN (SELECT id FROM accounts)")
                cursor.execute("DELETE FROM signals WHERE account_id IS NOT NULL AND account_id NOT IN (SELECT id FROM accounts)")
                cursor.execute("PRAGMA user_version = 1")

# Global database manager
db_manager = DatabaseManager()
