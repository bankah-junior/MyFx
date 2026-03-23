"""
Order executor module - places and manages orders with MT5
"""
from typing import Optional, Dict, Any
import sqlite3
from database.db import db_manager
from core.mt5_client import mt5_client
from execution.risk_manager import RiskManager
from utils.logging import setup_logging

logger = setup_logging(__name__)

class OrderExecutor:
    """Handles order placement and execution"""
    
    @staticmethod
    def validate_order(symbol: str, volume: float, price: float) -> tuple[bool, str]:
        """
        Validate order parameters
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not symbol or len(symbol) < 3:
            return False, "Invalid symbol"
        
        if volume <= 0:
            return False, "Volume must be positive"
        
        if price < 0:
            return False, "Price cannot be negative"
        
        return True, ""
    
    @staticmethod
    def place_order(account_id: int, symbol: str, order_type: str, volume: float,
                   price: float = 0, stop_loss: Optional[float] = None,
                   take_profit: Optional[float] = None, comment: str = "",
                   login: Optional[int] = None, password: Optional[str] = None,
                   server: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Place an order via MT5
        
        Args:
            account_id: Account database id
            symbol: Trading symbol
            order_type: BUY or SELL
            volume: Order volume in lots
            price: Order price (0 for market order)
            stop_loss: Optional stop loss price
            take_profit: Optional take profit price
            comment: Order comment
            login: MT5 login (if None, assumes connection already exists)
            password: MT5 password
            server: MT5 server
        
        Returns:
            Order result dictionary if successful
        """
        # Validate
        is_valid, error_msg = OrderExecutor.validate_order(symbol, volume, price)
        if not is_valid:
            logger.error(f"Order validation failed: {error_msg}")
            return None
        
        # Connect if needed
        connected = False
        if login:
            if not mt5_client.initialize(login, password, server):
                logger.error("Failed to connect to MT5")
                return None
            connected = True
        
        try:
            # Place order via MT5
            result = mt5_client.place_order(symbol, order_type, volume, price, stop_loss, take_profit, comment)
            
            if result is None:
                logger.error(f"MT5 order placement failed")
                return None
            
            # Save to database
            order_id = OrderExecutor.save_order(
                account_id, symbol, order_type, price, volume,
                status="executed", mt5_ticket=result.get("ticket")
            )
            
            result['order_id'] = order_id
            logger.info(f"Order placed: {symbol} {order_type} {volume} @ {price}")
            
            return result
        
        finally:
            if connected:
                mt5_client.shutdown()
    
    @staticmethod
    def place_market_order(account_id: int, symbol: str, order_type: str, volume: float,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          comment: str = "",
                          login: Optional[int] = None, password: Optional[str] = None,
                          server: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Place a market order (price = 0)"""
        return OrderExecutor.place_order(
            account_id, symbol, order_type, volume, 0,
            stop_loss, take_profit, comment, login, password, server
        )
    
    @staticmethod
    def place_limit_order(account_id: int, symbol: str, order_type: str, volume: float,
                         limit_price: float, stop_loss: Optional[float] = None,
                         take_profit: Optional[float] = None,
                         comment: str = "",
                         login: Optional[int] = None, password: Optional[str] = None,
                         server: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Place a limit order at specified price"""
        return OrderExecutor.place_order(
            account_id, symbol, order_type, volume, limit_price,
            stop_loss, take_profit, comment, login, password, server
        )
    
    @staticmethod
    def place_order_with_risk(account_id: int, symbol: str, order_type: str,
                             entry_price: float, stop_loss_price: float,
                             account_equity: float, risk_percent: float = 2.0,
                             risk_to_reward: float = 2.0,
                             login: Optional[int] = None, password: Optional[str] = None,
                             server: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Place order with automatic position sizing and TP/SL based on risk management
        
        Args:
            account_id: Account database id
            symbol: Trading symbol
            order_type: BUY or SELL
            entry_price: Entry price
            stop_loss_price: Stop loss price
            account_equity: Account equity for position sizing
            risk_percent: Risk percentage per trade
            risk_to_reward: Risk-to-reward ratio
            login: MT5 login
            password: MT5 password
            server: MT5 server
        
        Returns:
            Order result or None
        """
        is_buy = order_type == "BUY"
        
        # Get trade plan with position sizing
        trade_plan = RiskManager.get_trade_plan(
            entry_price, stop_loss_price, account_equity,
            risk_percent, risk_to_reward, is_buy
        )
        
        # Place order with calculated parameters
        return OrderExecutor.place_order(
            account_id, symbol, order_type,
            trade_plan['position_size'], entry_price,
            stop_loss=stop_loss_price,
            take_profit=trade_plan['take_profit'],
            comment=f"Risk {risk_percent}%, Reward {risk_to_reward}:1",
            login=login, password=password, server=server
        )
    
    @staticmethod
    def save_order(account_id: int, symbol: str, order_type: str, price: float,
                  volume: float, status: str = "pending", 
                  mt5_ticket: Optional[int] = None,
                  error_message: Optional[str] = None) -> int:
        """Save order to database"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO orders 
                (account_id, symbol, order_type, price, volume, status, mt5_ticket, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (account_id, symbol, order_type, price, volume, status, mt5_ticket, error_message))
            
            order_id = cursor.lastrowid
            logger.info(f"Order saved: {symbol} {order_type} {volume} @ {price}")
            return order_id
    
    @staticmethod
    def get_pending_orders(account_id: int) -> list[Dict[str, Any]]:
        """Get all pending orders for an account"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM orders 
                WHERE account_id = ? AND status = 'pending'
                ORDER BY created_at DESC
            """, (account_id,))
            
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
    
    @staticmethod
    def cancel_order(order_id: int) -> bool:
        """Cancel a pending order"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE orders 
                SET status = 'cancelled'
                WHERE id = ?
            """, (order_id,))
            
            return cursor.rowcount > 0
    
    @staticmethod
    def get_order_history(account_id: int, limit: int = 100) -> list[Dict[str, Any]]:
        """Get order history for an account"""
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM orders 
                WHERE account_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (account_id, limit))
            
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
