"""
Risk management - position sizing, stop loss and take profit.

Money maths uses `pip_value`: the account-currency value of a 1.0 price move
for 1 lot (MT5: trade_tick_value / trade_tick_size). For EURUSD on a USD
account that's 100,000; for GOLD (100 oz contract) it's 100.
"""
import math
from typing import Any, Dict, Optional

from config.settings import DEFAULT_POSITION_SIZE, DEFAULT_RISK_PERCENT, MAX_DAILY_LOSS_PERCENT
from utils.logging import setup_logging

logger = setup_logging(__name__)


class RiskManager:
    """Manages risk parameters for trading"""

    @staticmethod
    def round_volume(volume: float, volume_step: float = 0.01, volume_min: float = 0.01,
                     volume_max: Optional[float] = None) -> float:
        """Floor to the broker's volume step (never round risk up), then clamp"""
        step = volume_step or 0.01
        decimals = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
        volume = math.floor(volume / step + 1e-9) * step
        if volume_max:
            volume = min(volume, volume_max)
        return round(max(volume, volume_min), decimals)

    @staticmethod
    def calculate_position_size_by_risk(account_equity: float, risk_percent: float,
                                        entry_price: float, stop_loss_price: float,
                                        pip_value: float = 1.0, volume_step: float = 0.01,
                                        volume_min: float = 0.01,
                                        volume_max: Optional[float] = None) -> float:
        """
        Lots such that hitting the stop loses `risk_percent` of equity:

            lots = (equity × risk%) / (|entry − SL| × value of 1.0 move per lot)
        """
        risk_amount = account_equity * (risk_percent / 100)
        distance = abs(entry_price - stop_loss_price)
        if distance == 0 or pip_value <= 0:
            logger.warning("Entry and SL prices are the same (or no pip value); using default size")
            return DEFAULT_POSITION_SIZE
        raw = risk_amount / (distance * pip_value)
        return RiskManager.round_volume(raw, volume_step, volume_min, volume_max)

    @staticmethod
    def calculate_position_size_by_amount(risk_amount: float, entry_price: float, stop_loss_price: float,
                                          pip_value: float, volume_step: float = 0.01,
                                          volume_min: float = 0.01, volume_max: Optional[float] = None) -> float:
        """Lots such that hitting the stop loses `risk_amount` of account currency"""
        distance = abs(entry_price - stop_loss_price)
        if distance == 0 or pip_value <= 0:
            return volume_min
        return RiskManager.round_volume(risk_amount / (distance * pip_value), volume_step, volume_min, volume_max)

    @staticmethod
    def calculate_position_size_fixed(lot_size: float = DEFAULT_POSITION_SIZE) -> float:
        """Return fixed position size"""
        return lot_size

    @staticmethod
    def money_at_risk(volume: float, entry_price: float, stop_loss_price: float, pip_value: float) -> float:
        return abs(entry_price - stop_loss_price) * pip_value * volume

    @staticmethod
    def calculate_take_profit(entry_price: float, risk_to_reward: float = 2.0, is_buy: bool = True,
                              stop_loss_price: Optional[float] = None) -> float:
        """
        Take profit `risk_to_reward` times the stop distance away from entry.
        Without a stop loss, a 1% notional stop is assumed.
        """
        sl_distance = abs(entry_price - stop_loss_price) if stop_loss_price else entry_price * 0.01
        tp_distance = sl_distance * risk_to_reward
        return entry_price + tp_distance if is_buy else entry_price - tp_distance

    @staticmethod
    def stop_from_distance(entry_price: float, distance: float, is_buy: bool) -> float:
        return entry_price - distance if is_buy else entry_price + distance

    @staticmethod
    def target_from_distance(entry_price: float, distance: float, is_buy: bool) -> float:
        return entry_price + distance if is_buy else entry_price - distance

    @staticmethod
    def validate_position(account_equity: float, position_size: float, entry_price: float,
                          leverage: int = 100, contract_size: float = 100000,
                          margin_required: Optional[float] = None) -> bool:
        """True if there's enough equity for the margin (pass MT5's margin when known)"""
        if margin_required is None:
            margin_required = position_size * entry_price * contract_size / max(leverage, 1)
        if account_equity - margin_required < 0:
            logger.warning(f"Insufficient margin: need {margin_required:,.2f}")
            return False
        return True

    @staticmethod
    def check_daily_loss_limit(current_profit: float, daily_loss_limit: Optional[float] = None,
                               account_balance: Optional[float] = None) -> bool:
        """
        False once today's loss exceeds the limit. With `account_balance` the
        limit is a percentage of it (default MAX_DAILY_LOSS_PERCENT); without, it
        is an absolute amount.
        """
        if daily_loss_limit is None:
            daily_loss_limit = MAX_DAILY_LOSS_PERCENT
        limit = account_balance * daily_loss_limit / 100 if account_balance else daily_loss_limit
        if current_profit < -limit:
            logger.warning(f"Daily loss limit exceeded: {current_profit}")
            return False
        return True

    @staticmethod
    def get_recommended_stop_loss(entry_price: float, atr: float, is_buy: bool = True,
                                  multiplier: float = 1.5) -> float:
        """Stop loss `multiplier` × ATR away from entry"""
        return RiskManager.stop_from_distance(entry_price, atr * multiplier, is_buy)

    @staticmethod
    def get_trade_plan(entry_price: float, stop_loss_price: float, account_equity: float,
                       risk_percent: float = DEFAULT_RISK_PERCENT, risk_to_reward: float = 2.0,
                       is_buy: bool = True, pip_value: float = 1.0, volume_step: float = 0.01,
                       volume_min: float = 0.01, volume_max: Optional[float] = None) -> Dict[str, Any]:
        """Size, target and money at risk for an entry + stop"""
        position_size = RiskManager.calculate_position_size_by_risk(
            account_equity, risk_percent, entry_price, stop_loss_price, pip_value,
            volume_step, volume_min, volume_max)
        take_profit = RiskManager.calculate_take_profit(entry_price, risk_to_reward, is_buy, stop_loss_price)

        # Money actually at risk after rounding the size to the volume step
        risk_amount = RiskManager.money_at_risk(position_size, entry_price, stop_loss_price, pip_value)
        reward_amount = RiskManager.money_at_risk(position_size, entry_price, take_profit, pip_value)
        return {
            "entry": entry_price,
            "stop_loss": stop_loss_price,
            "take_profit": take_profit,
            "position_size": position_size,
            "risk_amount": risk_amount,
            "risk_percent_actual": risk_amount / account_equity * 100 if account_equity else 0.0,
            "reward_amount": reward_amount,
            "risk_pips": abs(entry_price - stop_loss_price),
            "profit_pips": abs(take_profit - entry_price),
            "direction": "BUY" if is_buy else "SELL",
        }
