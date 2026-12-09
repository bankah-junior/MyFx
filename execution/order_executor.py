"""
Order executor module - places and manages orders with MT5
"""

from typing import Optional, Dict, Any, List, Tuple
import MetaTrader5 as mt5

from database.db import db_manager
from core.mt5_client import mt5_client
from execution.risk_manager import RiskManager
from utils.logging import setup_logging

logger = setup_logging(__name__)


class OrderExecutor:
    """Handles order placement and execution"""

    # =========================
    # VALIDATION
    # =========================
    @staticmethod
    def validate_order(symbol: str, volume: float, price: float) -> Tuple[bool, str]:

        if not symbol or len(symbol) < 3:
            return False, "Invalid symbol"

        if volume <= 0:
            return False, "Volume must be positive"

        if price < 0:
            return False, "Price cannot be negative"

        return True, ""

    # =========================
    # CONNECTION HELPER
    # =========================
    @staticmethod
    def _connect(login, password, server) -> bool:
        if login is not None:
            if not mt5_client.initialize(login, password, server):
                logger.error("Failed to connect to MT5")
                return False
            return True
        return False

    # =========================
    # ORDER TYPE MAPPING
    # =========================
    @staticmethod
    def _get_mt5_order_type(order_type: str, price: float) -> int:
        order_type = order_type.upper()

        if price == 0:
            return mt5.ORDER_TYPE_BUY if order_type == "BUY" else mt5.ORDER_TYPE_SELL

        # Limit orders
        return mt5.ORDER_TYPE_BUY_LIMIT if order_type == "BUY" else mt5.ORDER_TYPE_SELL_LIMIT

    # =========================
    # PLACE ORDER
    # =========================
    @staticmethod
    def place_order(
        account_id: int,
        symbol: str,
        order_type: str,
        volume: float,
        price: float = 0,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        comment: str = "",
        login: Optional[int] = None,
        password: Optional[str] = None,
        server: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:

        # Validate
        is_valid, error_msg = OrderExecutor.validate_order(symbol, volume, price)
        if not is_valid:
            logger.error(f"Order validation failed: {error_msg}")
            return None
        
        # Connect to MT5
        connected = OrderExecutor._connect(login, password, server)
        if not connected:
            logger.error("Failed to connect to MT5 for order placement")
            return None

        try:
            # Ensure symbol is available
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.error(f"Symbol not found: {symbol}")
                return None

            if not symbol_info.visible:
                mt5.symbol_select(symbol, True)

            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                logger.error(f"Failed to get tick for {symbol}")
                return None

            # Determine execution price
            if price == 0:
                price = tick.ask if order_type.upper() == "BUY" else tick.bid

            # Normalize volume
            volume = round(volume, 2)

            # Build request
            request = {
                "action": mt5.TRADE_ACTION_PENDING if price > 0 else mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": OrderExecutor._get_mt5_order_type(order_type, price),
                "price": price,
                "sl": stop_loss,
                "tp": take_profit,
                "deviation": 10,
                "magic": 123456,
                "comment": comment,
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }

            result = mt5.order_send(request)

            if result is None:
                logger.error("MT5 returned None result")
                return None

            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"Order failed: {result.retcode}")

                OrderExecutor.save_order(
                    account_id, symbol, order_type, price, volume,
                    status="failed",
                    error_message=str(result.retcode)
                )
                return None

            # Save successful order
            order_id = OrderExecutor.save_order(
                account_id,
                symbol,
                order_type,
                price,
                volume,
                status="executed",
                mt5_ticket=result.order
            )

            logger.info(f"Order placed: {symbol} {order_type} {volume} @ {price}")

            return {
                "order_id": order_id,
                "ticket": result.order,
                "price": price,
                "volume": volume
            }

        except Exception as e:
            logger.exception(f"Order placement error: {e}")
            return None
        
        finally:
            if connected:
                logger.info("Shutting down MT5")
                mt5.shutdown()

    # =========================
    # MARKET / LIMIT WRAPPERS
    # =========================
    @staticmethod
    def place_market_order(*args, **kwargs):
        kwargs["price"] = 0
        return OrderExecutor.place_order(*args, **kwargs)

    @staticmethod
    def place_limit_order(*args, limit_price: float, **kwargs):
        kwargs["price"] = limit_price
        return OrderExecutor.place_order(*args, **kwargs)

    # =========================
    # RISK-BASED ORDER
    # =========================
    @staticmethod
    def place_order_with_risk(
        account_id: int,
        symbol: str,
        order_type: str,
        entry_price: float,
        stop_loss_price: float,
        account_equity: float,
        risk_percent: float = 2.0,
        risk_to_reward: float = 2.0,
        login: Optional[int] = None,
        password: Optional[str] = None,
        server: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:

        is_buy = order_type.upper() == "BUY"

        trade_plan = RiskManager.get_trade_plan(
            entry_price,
            stop_loss_price,
            account_equity,
            risk_percent,
            risk_to_reward,
            is_buy
        )

        if not trade_plan:
            logger.error("Failed to generate trade plan")
            return None

        return OrderExecutor.place_order(
            account_id=account_id,
            symbol=symbol,
            order_type=order_type,
            volume=trade_plan["position_size"],
            price=entry_price,
            stop_loss=stop_loss_price,
            take_profit=trade_plan["take_profit"],
            comment=f"Risk {risk_percent}% RR {risk_to_reward}",
            login=login,
            password=password,
            server=server
        )

    # =========================
    # DATABASE OPERATIONS
    # =========================
    @staticmethod
    def save_order(
        account_id: int,
        symbol: str,
        order_type: str,
        price: float,
        volume: float,
        status: str = "pending",
        mt5_ticket: Optional[int] = None,
        error_message: Optional[str] = None
    ) -> int:

        with db_manager.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO orders 
                (account_id, symbol, order_type, price, volume, status, mt5_ticket, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                account_id,
                symbol,
                order_type,
                price,
                volume,
                status,
                mt5_ticket,
                error_message
            ))

            return cursor.lastrowid

    @staticmethod
    def get_pending_orders(account_id: int) -> List[Dict[str, Any]]:

        with db_manager.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT * FROM orders 
                WHERE account_id = ? AND status = 'pending'
                ORDER BY created_at DESC
            """, (account_id,))

            return [dict(row) for row in cursor.fetchall()]

    @staticmethod
    def cancel_order(order_id: int) -> bool:

        with db_manager.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                UPDATE orders 
                SET status = 'cancelled'
                WHERE id = ?
            """, (order_id,))

            return cursor.rowcount > 0

    @staticmethod
    def get_order_history(account_id: int, limit: int = 100) -> List[Dict[str, Any]]:

        with db_manager.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT * FROM orders 
                WHERE account_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (account_id, limit))

            return [dict(row) for row in cursor.fetchall()]