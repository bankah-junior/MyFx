"""
Risk management module - handles position sizing, stop-loss, take-profit calculations
"""
from typing import Dict, Optional, Any
from config.settings import DEFAULT_RISK_PERCENT, DEFAULT_POSITION_SIZE, MAX_DAILY_LOSS_PERCENT
from utils.logging import setup_logging

logger = setup_logging(__name__)

class RiskManager:
    """Manages risk parameters for trading"""
    
    @staticmethod
    def calculate_position_size_by_risk(account_equity: float, risk_percent: float,
                                        entry_price: float, stop_loss_price: float,
                                        pip_value: float = 1.0) -> float:
        """
        Calculate position size based on risk percentage
        
        Position Size = (Account Equity * Risk %) / (Entry - SL in pips * Pip Value)
        
        Args:
            account_equity: Account equity
            risk_percent: Risk percentage per trade
            entry_price: Entry price
            stop_loss_price: Stop loss price
            pip_value: Pip value for the symbol
        
        Returns:
            Position size in lots
        """
        risk_amount = account_equity * (risk_percent / 100)
        price_difference = abs(entry_price - stop_loss_price)
        
        if price_difference == 0:
            logger.warning("Entry and SL prices are the same")
            return DEFAULT_POSITION_SIZE
        
        position_size = risk_amount / (price_difference * pip_value)
        return max(position_size, 0.01)  # Minimum 0.01 lot
    
    @staticmethod
    def calculate_position_size_fixed(lot_size: float = DEFAULT_POSITION_SIZE) -> float:
        """Return fixed position size"""
        return lot_size
    
    @staticmethod
    def calculate_take_profit(entry_price: float, risk_to_reward: float = 2.0,
                             is_buy: bool = True) -> float:
        """
        Calculate take profit based on risk-to-reward ratio
        
        Args:
            entry_price: Entry price
            risk_to_reward: Ratio of profit to risk (e.g., 2.0 = 2:1)
            is_buy: True for buy orders, False for sell
        
        Returns:
            Take profit price
        """
        # Assuming stop loss is 1% from entry
        sl_distance = entry_price * 0.01
        tp_distance = sl_distance * risk_to_reward
        
        if is_buy:
            return entry_price + tp_distance
        else:
            return entry_price - tp_distance
    
    @staticmethod
    def validate_position(account_equity: float, position_size: float,
                         entry_price: float, leverage: int = 100) -> bool:
        """
        Validate if position size is acceptable
        
        Args:
            account_equity: Account equity
            position_size: Position size in lots
            entry_price: Entry price
            leverage: Account leverage
        
        Returns:
            True if position is valid
        """
        required_margin = position_size * entry_price * 100000 / leverage
        free_margin = account_equity - required_margin
        
        if free_margin < 0:
            logger.warning(f"Insufficient margin: {free_margin}")
            return False
        
        return True
    
    @staticmethod
    def check_daily_loss_limit(current_profit: float, daily_loss_limit: Optional[float] = None) -> bool:
        """
        Check if daily loss limit has been exceeded
        
        Args:
            current_profit: Current day profit/loss
            daily_loss_limit: Maximum daily loss (if None, uses DEFAULT)
        
        Returns:
            True if trading should continue, False if limit exceeded
        """
        if daily_loss_limit is None:
            daily_loss_limit = MAX_DAILY_LOSS_PERCENT
        
        if current_profit < -daily_loss_limit:
            logger.warning(f"Daily loss limit exceeded: {current_profit}")
            return False
        
        return True
    
    @staticmethod
    def get_recommended_stop_loss(entry_price: float, atr: float,
                                 is_buy: bool = True) -> float:
        """
        Calculate recommended stop loss using ATR
        
        Args:
            entry_price: Entry price
            atr: Average True Range
            is_buy: True for buy orders
        
        Returns:
            Recommended stop loss price
        """
        if is_buy:
            return entry_price - (atr * 1.5)
        else:
            return entry_price + (atr * 1.5)
    
    @staticmethod
    def get_trade_plan(entry_price: float, stop_loss_price: float,
                      account_equity: float, risk_percent: float = DEFAULT_RISK_PERCENT,
                      risk_to_reward: float = 2.0, is_buy: bool = True) -> Dict[str, Any]:
        """
        Generate complete trade plan with sizing and profit targets
        
        Args:
            entry_price: Entry price
            stop_loss_price: Stop loss price
            account_equity: Account equity
            risk_percent: Risk percentage
            risk_to_reward: Risk-to-reward ratio
            is_buy: True for buy orders
        
        Returns:
            Trade plan dictionary
        """
        position_size = RiskManager.calculate_position_size_by_risk(
            account_equity, risk_percent, entry_price, stop_loss_price
        )
        
        take_profit = RiskManager.calculate_take_profit(
            entry_price, risk_to_reward, is_buy
        )
        
        risk_amount = account_equity * (risk_percent / 100)
        reward_amount = risk_amount * risk_to_reward
        
        return {
            "entry": entry_price,
            "stop_loss": stop_loss_price,
            "take_profit": take_profit,
            "position_size": position_size,
            "risk_amount": risk_amount,
            "reward_amount": reward_amount,
            "risk_pips": abs(entry_price - stop_loss_price),
            "profit_pips": abs(take_profit - entry_price),
            "direction": "BUY" if is_buy else "SELL",
        }
