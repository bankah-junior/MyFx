"""
MT5 Client - Singleton wrapper around MetaTrader5 connection
"""
import MetaTrader5 as mt5
from datetime import datetime
from typing import Optional, List, Dict, Any
from utils.logging import setup_logging

logger = setup_logging(__name__)

class MT5Client:
    """Singleton MT5 connection manager"""
    
    _instance: Optional['MT5Client'] = None
    
    def __new__(cls) -> 'MT5Client':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self.is_connected = False
        self._initialized = True
    
    def initialize(self, login: Optional[int] = None, password: Optional[str] = None,
                   server: Optional[str] = None, timeout: int = 10000,
                   path: Optional[str] = None) -> bool:
        """
        Initialize MT5 connection.

        The password is optional: when it is left out, MT5 uses the password
        saved in the terminal for that login. When no terminal path is given,
        the path stored for this login (from MT5 detection) is used, so each
        account connects to the terminal it lives in.
        """
        try:
            if path is None and login:
                path = self._stored_terminal_path(login)

            kwargs: Dict[str, Any] = {"timeout": timeout}
            if path:
                kwargs["path"] = path
            if login:
                kwargs["login"] = int(login)
            if password:
                kwargs["password"] = password
            if server:
                kwargs["server"] = server

            if not mt5.initialize(**kwargs):
                error = mt5.last_error()
                logger.error(f"MT5 initialization failed: {error}")
                return False

            self.is_connected = True
            auth = "password" if password else "terminal-saved login"
            logger.info(f"MT5 initialized: Login={login}, Server={server} ({auth})")
            return True
        except Exception as e:
            logger.error(f"MT5 initialization exception: {e}")
            return False

    @staticmethod
    def _stored_terminal_path(login: int) -> Optional[str]:
        """Look up the terminal an account was detected in"""
        try:
            from core.account import AccountRepository
            account = AccountRepository.get_by_login(int(login))
            return account.terminal_path if account else None
        except Exception as e:
            logger.debug(f"No stored terminal path for {login}: {e}")
            return None
    
    def shutdown(self) -> None:
        """Disconnect from MT5"""
        try:
            mt5.shutdown()
            self.is_connected = False
            logger.info("MT5 disconnected")
        except Exception as e:
            logger.error(f"MT5 shutdown error: {e}")
    
    def get_account_info(self) -> Optional[Dict[str, Any]]:
        """Get current account information"""
        try:
            account_info = mt5.account_info()
            if account_info is None:
                logger.warning("Failed to get account info")
                return None
            
            return {
                "login": account_info.login,
                "server": account_info.server,
                "trading_mode": account_info.trade_mode,
                "balance": account_info.balance,
                "equity": account_info.equity,
                "margin": account_info.margin,
                "margin_free": account_info.margin_free,
                "leverage": account_info.leverage,
                "currency": account_info.currency,
                "profit": account_info.profit,
            }
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return None
    
    def get_symbols(self) -> List[str]:
        """Get all available symbols"""
        try:
            symbols = mt5.symbols_get()
            if symbols is None:
                logger.warning("No symbols retrieved")
                return []
            return [s.name for s in symbols]
        except Exception as e:
            logger.error(f"Error getting symbols: {e}")
            return []
    
    def get_symbol_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get detailed symbol information"""
        try:
            sym_info = mt5.symbol_info(symbol)
            if sym_info is None:
                logger.warning(f"Symbol {symbol} not found")
                return None
            
            return {
                "symbol": sym_info.name,
                "description": sym_info.description,
                "bid": sym_info.bid,
                "ask": sym_info.ask,
                "digits": sym_info.digits,
                "point": sym_info.point,
                "spread": sym_info.spread,
                "volume_min": sym_info.volume_min,
                "volume_max": sym_info.volume_max,
                "volume_step": sym_info.volume_step,
                "trade_mode": sym_info.trade_mode,
            }
        except Exception as e:
            logger.error(f"Error getting symbol info for {symbol}: {e}")
            return None
    
    def get_trades(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get open trades, optionally filtered by symbol"""
        try:
            trades = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
            if trades is None:
                return []
            
            return [
                {
                    "ticket": t.ticket,
                    "symbol": t.symbol,
                    "type": "BUY" if t.type == 0 else "SELL",
                    "time_setup": t.time_setup,
                    "open_price": t.price_open,
                    "current_price": t.price_current,
                    "volume": t.volume,
                    "profit": t.profit,
                    "commission": t.commission,
                    "swap": t.swap,
                    "comment": t.comment,
                }
                for t in trades
            ]
        except Exception as e:
            logger.error(f"Error getting trades: {e}")
            return []
    
    def get_trade_history(self, from_date: int, to_date: int, group: str = "*") -> List[Dict[str, Any]]:
        """Get closed trades history within date range"""
        try:
            history = mt5.history_deals_get(from_date, to_date, group=group)
            if history is None:
                return []
            
            trades = []
            for deal in history:
                if deal.entry in (0, 1):  # Entry or exit
                    trades.append({
                        "ticket": deal.ticket,
                        "symbol": deal.symbol,
                        "type": "BUY" if deal.type == 0 else "SELL",
                        "time": deal.time,
                        "price": deal.price,
                        "volume": deal.volume,
                        "profit": deal.profit,
                        "commission": deal.commission,
                        "swap": deal.swap,
                        "comment": deal.comment,
                    })
            return trades
        except Exception as e:
            logger.error(f"Error getting trade history: {e}")
            return []
    
    # ---- Full-record accessors (all MT5 fields, as dicts) ----
    @staticmethod
    def _records(items) -> List[Dict[str, Any]]:
        return [item._asdict() for item in items] if items else []

    def get_deals(self, date_from: datetime, date_to: datetime) -> List[Dict[str, Any]]:
        """All history deals in a date range (trades, deposits, ...), every field"""
        try:
            return self._records(mt5.history_deals_get(date_from, date_to))
        except Exception as e:
            logger.error(f"Error getting deals: {e}")
            return []

    def get_deals_by_position(self, position_id: int) -> List[Dict[str, Any]]:
        """Every deal belonging to one position, regardless of date"""
        try:
            return self._records(mt5.history_deals_get(position=position_id))
        except Exception as e:
            logger.error(f"Error getting deals for position {position_id}: {e}")
            return []

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """Open positions, every field"""
        try:
            items = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
            return self._records(items)
        except Exception as e:
            logger.error(f"Error getting positions: {e}")
            return []

    def get_pending_orders(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """Pending (not yet triggered) orders, every field"""
        try:
            items = mt5.orders_get(symbol=symbol) if symbol else mt5.orders_get()
            return self._records(items)
        except Exception as e:
            logger.error(f"Error getting pending orders: {e}")
            return []

    def place_order(self, symbol: str, order_type: str, volume: float, price: float,
                   sl: Optional[float] = None, tp: Optional[float] = None, 
                   comment: str = "") -> Optional[Dict[str, Any]]:
        """Place a market or limit order"""
        try:
            action = mt5.TRADE_ACTION_DEAL if price == 0 else mt5.TRADE_ACTION_PENDING
            order_type_mt5 = mt5.ORDER_TYPE_BUY if order_type == "BUY" else mt5.ORDER_TYPE_SELL
            
            request = {
                "action": action,
                "symbol": symbol,
                "volume": volume,
                "type": order_type_mt5,
                "price": price if price > 0 else 0,
                "sl": sl if sl else 0,
                "tp": tp if tp else 0,
                "comment": comment,
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            
            result = mt5.order_send(request)
            if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
                error = mt5.last_error()
                logger.error(f"Order failed for {symbol}: {error}")
                return None
            
            return {
                "ticket": result.order,
                "retcode": result.retcode,
                "deal": result.deal,
                "volume": result.volume,
            }
        except Exception as e:
            logger.error(f"Error placing order: {e}")
            return None
    
    def close_position(self, ticket: int, symbol: str, volume: float) -> Optional[Dict[str, Any]]:
        """Close an open position"""
        try:
            price = 0  # Market price
            position_type = mt5.ORDER_TYPE_SELL  # Default
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": position_type,
                "price": price,
                "position": ticket,
                "comment": f"Close position {ticket}",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            
            result = mt5.order_send(request)
            if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"Failed to close position {ticket}")
                return None
            
            return {"ticket": result.order, "deal": result.deal}
        except Exception as e:
            logger.error(f"Error closing position: {e}")
            return None
    
    def get_rates(self, symbol: str, timeframe: int, count: int = 100) -> Optional[List[Dict[str, Any]]]:
        """Get OHLC rates for a symbol"""
        try:
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
            if rates is None:
                logger.warning(f"No rates for {symbol}")
                return None
            
            return [
                {
                    "time": r[0],
                    "open": r[1],
                    "high": r[2],
                    "low": r[3],
                    "close": r[4],
                    "volume": r[5],
                }
                for r in rates
            ]
        except Exception as e:
            logger.error(f"Error getting rates: {e}")
            return None

# Singleton instance
mt5_client = MT5Client()
