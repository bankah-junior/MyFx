"""
Account and Trade models with database operations
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List, Dict, Any
import sqlite3
import pandas as pd
from database.db import db_manager
from utils.logging import setup_logging

logger = setup_logging(__name__)

def _to_datetime(value: Any) -> Optional[datetime]:
    """Convert value to datetime object. Handles strings, None, and datetime objects."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return pd.Timestamp(value).to_pydatetime()
    return value

@dataclass
class Account:
    """Account model"""
    broker_id: str
    account_number: str
    server: str
    id: Optional[int] = None
    status: str = "inactive"
    balance: float = 0.0
    equity: float = 0.0
    margin: float = 0.0
    margin_free: float = 0.0
    leverage: int = 100
    login: Optional[int] = None
    password_encrypted: Optional[str] = None  # Encrypted password
    created_at: Optional[datetime] = None
    last_sync: Optional[datetime] = None
    # Filled in when the account is detected from a running MT5 terminal
    terminal_path: Optional[str] = None
    account_name: Optional[str] = None
    company: Optional[str] = None
    currency: Optional[str] = None
    trade_mode: Optional[int] = None  # 0 = demo, 1 = contest, 2 = real

    @property
    def mt5_login(self) -> Optional[int]:
        """Login to use for MT5: the stored login, else the account number"""
        if self.login:
            return int(self.login)
        if str(self.account_number).isdigit():
            return int(self.account_number)
        return None

    @property
    def is_terminal_linked(self) -> bool:
        """True when the account was detected from a terminal (no password needed)"""
        return bool(self.terminal_path)

    @property
    def mode_label(self) -> str:
        return {0: "DEMO", 1: "CONTEST", 2: "REAL"}.get(self.trade_mode, "")

    @classmethod
    def from_row(cls, row) -> "Account":
        keys = row.keys()

        def col(name, default=None):
            return row[name] if name in keys else default

        return cls(
            id=row['id'],
            broker_id=row['broker_id'],
            account_number=row['account_number'],
            server=row['server'],
            status=row['status'],
            balance=row['balance'],
            equity=row['equity'],
            margin=row['margin'],
            margin_free=row['margin_free'],
            leverage=row['leverage'],
            login=col('login'),
            password_encrypted=col('password_encrypted'),
            created_at=col('created_at'),
            last_sync=col('last_sync'),
            terminal_path=col('terminal_path'),
            account_name=col('account_name'),
            company=col('company'),
            currency=col('currency'),
            trade_mode=col('trade_mode'),
        )

    def save(self) -> int:
        """Save account to database, returns account id"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                    INSERT INTO accounts
                    (broker_id, account_number, server, status, balance, equity, margin, margin_free, leverage,
                     login, password_encrypted, terminal_path, account_name, company, currency, trade_mode)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.broker_id, self.account_number, self.server,
                    self.status, self.balance, self.equity, self.margin, self.margin_free, self.leverage,
                    self.login, self.password_encrypted,
                    self.terminal_path, self.account_name, self.company, self.currency, self.trade_mode
                ))
                self.id = cursor.lastrowid
                logger.info(f"Account {self.account_number} saved with id {self.id}")
                return self.id
            except sqlite3.IntegrityError:
                logger.error(f"Account {self.account_number} already exists")
                raise
    
    def update(self) -> bool:
        """Update account in database"""
        if not self.id:
            logger.error("Cannot update account without id")
            return False
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE accounts
                SET status=?, balance=?, equity=?, margin=?, margin_free=?, leverage=?,
                    server=?, login=?, terminal_path=?, account_name=?, company=?, currency=?, trade_mode=?,
                    last_sync=CURRENT_TIMESTAMP
                WHERE id=?
            """, (
                self.status, self.balance, self.equity, self.margin, self.margin_free, self.leverage,
                self.server, self.login, self.terminal_path, self.account_name, self.company,
                self.currency, self.trade_mode, self.id
            ))
            logger.info(f"Account {self.account_number} updated")
            return cursor.rowcount > 0
    
    def delete(self) -> bool:
        """Delete account from database"""
        if not self.id:
            return False
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM accounts WHERE id=?", (self.id,))
            logger.info(f"Account {self.account_number} deleted")
            return cursor.rowcount > 0

@dataclass
class Trade:
    """Trade model"""
    account_id: int
    symbol: str
    direction: str
    open_time: datetime
    open_price: float
    volume: float
    id: Optional[int] = None
    ticket: Optional[int] = None
    close_time: Optional[datetime] = None
    close_price: Optional[float] = None
    profit: float = 0.0
    commission: float = 0.0
    swap: float = 0.0
    comment: str = ""
    status: str = "open"
    created_at: Optional[datetime] = None
    
    def save(self) -> Optional[int]:
        """Save trade to database"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                    INSERT INTO trades 
                    (account_id, symbol, direction, open_time, open_price, volume, profit, commission, swap, comment, status, ticket)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.account_id, self.symbol, self.direction, self.open_time, self.open_price, self.volume,
                    self.profit, self.commission, self.swap, self.comment, self.status, self.ticket
                ))
                self.id = cursor.lastrowid
                return self.id
            except sqlite3.IntegrityError as e:
                logger.warning(f"Trade {self.ticket} may already exist: {e}")
                return None
    
    def update(self) -> bool:
        """Update trade in database"""
        if not self.id:
            return False
        
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE trades 
                SET close_time=?, close_price=?, profit=?, commission=?, swap=?, status=?, comment=?
                WHERE id=?
            """, (
                self.close_time, self.close_price, self.profit, self.commission, self.swap, self.status, self.comment, self.id
            ))
            return cursor.rowcount > 0

class AccountRepository:
    """Repository for account database operations"""
    
    @staticmethod
    def get_by_id(account_id: int) -> Optional[Account]:
        """Get account by id"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM accounts WHERE id=?", (account_id,))
            row = cursor.fetchone()
            return Account.from_row(row) if row else None

    @staticmethod
    def get_all() -> List[Account]:
        """Get all accounts"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM accounts ORDER BY created_at DESC")
            return [Account.from_row(row) for row in cursor.fetchall()]

    @staticmethod
    def get_by_account_number(account_number: str) -> Optional[Account]:
        """Get account by account number"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM accounts WHERE account_number=?", (account_number,))
            row = cursor.fetchone()
            return Account.from_row(row) if row else None

    @staticmethod
    def get_by_login(login: int) -> Optional[Account]:
        """Get account by MT5 login (stored login, or the account number)"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM accounts WHERE login=? OR account_number=? ORDER BY login IS NULL LIMIT 1",
                (int(login), str(login)),
            )
            row = cursor.fetchone()
            return Account.from_row(row) if row else None

class TradeRepository:
    """Repository for trade database operations"""
    
    @staticmethod
    def get_by_account(account_id: int, limit: int = 100) -> List[Trade]:
        """Get trades for an account"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM trades 
                WHERE account_id=? 
                ORDER BY open_time DESC 
                LIMIT ?
            """, (account_id, limit))
            rows = cursor.fetchall()
            
            return [
                Trade(
                    id=row['id'],
                    account_id=row['account_id'],
                    ticket=row['ticket'],
                    symbol=row['symbol'],
                    direction=row['direction'],
                    open_time=_to_datetime(row['open_time']),
                    close_time=_to_datetime(row['close_time']),
                    open_price=row['open_price'],
                    close_price=row['close_price'],
                    volume=row['volume'],
                    profit=row['profit'],
                    commission=row['commission'],
                    swap=row['swap'],
                    comment=row['comment'],
                    status=row['status'],
                )
                for row in rows
            ]
    
    @staticmethod
    def get_by_symbol(account_id: int, symbol: str) -> List[Trade]:
        """Get trades for a specific symbol"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM trades 
                WHERE account_id=? AND symbol=?
                ORDER BY open_time DESC
            """, (account_id, symbol))
            rows = cursor.fetchall()
            
            return [
                Trade(
                    id=row['id'],
                    account_id=row['account_id'],
                    ticket=row['ticket'],
                    symbol=row['symbol'],
                    direction=row['direction'],
                    open_time=_to_datetime(row['open_time']),
                    close_time=_to_datetime(row['close_time']),
                    open_price=row['open_price'],
                    close_price=row['close_price'],
                    volume=row['volume'],
                    profit=row['profit'],
                    commission=row['commission'],
                    swap=row['swap'],
                    comment=row['comment'],
                    status=row['status'],
                )
                for row in rows
            ]
    
    @staticmethod
    def bulk_insert(trades: List[Trade]) -> int:
        """Insert multiple trades efficiently"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            count = 0
            
            for trade in trades:
                try:
                    cursor.execute("""
                        INSERT INTO trades 
                        (account_id, ticket, symbol, direction, open_time, open_price, volume, 
                         profit, commission, swap, comment, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(ticket) DO NOTHING
                    """, (
                        trade.account_id, trade.ticket, trade.symbol, trade.direction,
                        trade.open_time, trade.open_price, trade.volume, trade.profit,
                        trade.commission, trade.swap, trade.comment, trade.status
                    ))
                    count += cursor.rowcount
                except Exception as e:
                    logger.error(f"Error inserting trade {trade.ticket}: {e}")
            
            logger.info(f"Bulk inserted {count} trades")
            return count
