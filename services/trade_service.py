"""
Trade service - handles trade history sync and filtering
"""
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from core.account import Trade, TradeRepository
from core.mt5_client import mt5_client
from utils.logging import setup_logging
import time
import pandas as pd

logger = setup_logging(__name__)

class TradeService:
    """Service for managing trade history"""
    
    @staticmethod
    def sync_trades(account_id: int, login: int, password: Optional[str], server: str,
                   days_back: int = 90) -> int:
        """
        Sync trade history from MT5 to local database
        
        Args:
            account_id: Account database id
            login: MT5 login
            password: MT5 password
            server: MT5 server
            days_back: Number of days to fetch history for
        
        Returns:
            Number of new trades synced
        """
        if not mt5_client.initialize(login, password, server):
            logger.error(f"Failed to connect for account {account_id}")
            return 0
        
        # Calculate date range
        to_date = int(time.time())
        from_date = int((datetime.now() - timedelta(days=days_back)).timestamp())
        
        try:
            # Fetch trade history from MT5
            mt5_deals = mt5_client.get_trade_history(from_date, to_date)
            logger.info(f"Fetched {len(mt5_deals)} deals from MT5 for account {account_id}")
            
            if not mt5_deals:
                return 0
            
            # Convert to Trade objects
            trades_to_sync = []
            for deal in mt5_deals:
                trade = Trade(
                    account_id=account_id,
                    ticket=deal.get("ticket"),
                    symbol=deal.get("symbol"),
                    direction=deal.get("type"),
                    open_time=datetime.fromtimestamp(deal.get("time", 0)),
                    open_price=deal.get("price"),
                    volume=deal.get("volume"),
                    profit=deal.get("profit", 0),
                    commission=deal.get("commission", 0),
                    swap=deal.get("swap", 0),
                    comment=deal.get("comment", ""),
                    status="closed"
                )
                trades_to_sync.append(trade)
            
            # Bulk insert
            count = TradeRepository.bulk_insert(trades_to_sync)
            logger.info(f"Synced {count} new trades for account {account_id}")
            return count
        
        finally:
            mt5_client.shutdown()
    
    @staticmethod
    def get_trades(account_id: int, limit: int = 100) -> List[Trade]:
        """Get trades for an account"""
        return TradeRepository.get_by_account(account_id, limit)
    
    @staticmethod
    def get_trades_by_symbol(account_id: int, symbol: str) -> List[Trade]:
        """Get trades for a specific symbol"""
        return TradeRepository.get_by_symbol(account_id, symbol)
    
    @staticmethod
    def filter_trades(account_id: int, 
                     symbol: Optional[str] = None,
                     date_from: Optional[datetime] = None,
                     date_to: Optional[datetime] = None,
                     min_profit: Optional[float] = None,
                     max_profit: Optional[float] = None,
                     status: Optional[str] = None) -> List[Trade]:
        """
        Filter trades by various criteria
        
        Args:
            account_id: Account id
            symbol: Filter by symbol
            date_from: Filter trades opened after this date
            date_to: Filter trades opened before this date
            min_profit: Minimum profit
            max_profit: Maximum profit
            status: Trade status (open/closed)
        
        Returns:
            Filtered list of trades
        """
        # Start with all trades for account
        trades = TradeRepository.get_by_account(account_id)
        
        # Apply filters
        if symbol:
            trades = [t for t in trades if t.symbol == symbol]
        
        # Convert date filters to datetime for comparison
        if date_from:
            # Ensure date_from is a datetime object
            if isinstance(date_from, str):
                date_from_dt = pd.Timestamp(date_from).to_pydatetime()
            else:
                date_from_dt = pd.Timestamp(date_from).to_pydatetime()
            trades = [t for t in trades if t.open_time and t.open_time >= date_from_dt]
        
        if date_to:
            # Ensure date_to is a datetime object
            if isinstance(date_to, str):
                date_to_dt = pd.Timestamp(date_to).to_pydatetime()
            else:
                date_to_dt = pd.Timestamp(date_to).to_pydatetime()
            # Add 1 day to date_to to include all trades for that day
            date_to_dt = pd.Timestamp(date_to_dt).to_pydatetime().replace(hour=23, minute=59, second=59)
            trades = [t for t in trades if t.open_time and t.open_time <= date_to_dt]
        
        if min_profit is not None:
            trades = [t for t in trades if t.profit >= min_profit]
        
        if max_profit is not None:
            trades = [t for t in trades if t.profit <= max_profit]
        
        if status:
            trades = [t for t in trades if t.status == status]
        
        return trades
    
    @staticmethod
    def get_trade_stats(account_id: int, trades: Optional[List[Trade]] = None) -> Dict[str, Any]:
        """
        Calculate trade statistics
        
        Args:
            account_id: Account id
            trades: Optional pre-filtered trades list
        
        Returns:
            Dictionary with trade statistics
        """
        if trades is None:
            trades = TradeRepository.get_by_account(account_id)
        
        if not trades:
            return {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0,
                "total_profit": 0,
                "avg_profit": 0,
                "gross_profit": 0,
                "gross_loss": 0,
                "profit_factor": 0,
                "largest_win": 0,
                "largest_loss": 0,
            }
        
        winning = [t for t in trades if t.profit > 0]
        losing = [t for t in trades if t.profit < 0]
        
        total_profit = sum(t.profit for t in trades)
        gross_profit = sum(t.profit for t in winning)
        gross_loss = abs(sum(t.profit for t in losing))
        
        win_rate = (len(winning) / len(trades) * 100) if trades else 0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0
        
        return {
            "total_trades": len(trades),
            "winning_trades": len(winning),
            "losing_trades": len(losing),
            "win_rate": round(win_rate, 2),
            "total_profit": round(total_profit, 2),
            "avg_profit": round(total_profit / len(trades) if trades else 0, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "profit_factor": round(profit_factor, 2),
            "largest_win": round(max((t.profit for t in winning), default=0), 2),
            "largest_loss": round(min((t.profit for t in losing), default=0), 2),
        }
    
    @staticmethod
    def get_symbol_stats(account_id: int, symbol: str) -> Dict[str, Any]:
        """Get statistics for a specific symbol"""
        trades = TradeRepository.get_by_symbol(account_id, symbol)
        stats = TradeService.get_trade_stats(account_id, trades)
        stats["symbol"] = symbol
        return stats
