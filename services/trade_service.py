"""
Trade service - handles trade history sync and filtering
"""
from collections import defaultdict
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
from core.account import Trade, TradeRepository
from core.mt5_client import mt5_client
from utils.logging import setup_logging
import pandas as pd

logger = setup_logging(__name__)

TRADE_DEAL_TYPES = (0, 1)      # DEAL_TYPE_BUY, DEAL_TYPE_SELL (others are balance, credit, ...)
ENTRY_IN = (0, 2)              # DEAL_ENTRY_IN, DEAL_ENTRY_INOUT (a reversal opens new volume)
ENTRY_OUT = (1, 2, 3)          # DEAL_ENTRY_OUT, DEAL_ENTRY_INOUT, DEAL_ENTRY_OUT_BY


def server_time(epoch_seconds: int) -> datetime:
    """MT5 timestamps are trade-server wall-clock time; show them as MT5 does"""
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).replace(tzinfo=None)


def _weighted_price(deals: List[Dict[str, Any]]) -> Optional[float]:
    volume = sum(d["volume"] for d in deals)
    if volume <= 0:
        return None
    return sum(d["price"] * d["volume"] for d in deals) / volume

class TradeService:
    """Service for managing trade history"""
    
    @staticmethod
    def sync_trades(account_id: int, login: int, password: Optional[str], server: str,
                   days_back: int = 90) -> int:
        """
        Sync trade history from MT5 into the journal, one row per position.

        MT5 records each trade as deals: an entry deal (profit 0) and one or
        more exit deals (holding the P/L), linked by position_id. Deposits and
        other balance operations are deals too and are skipped. Open positions
        are stored with their floating P/L and refreshed until they close.

        Args:
            account_id: Account database id
            login: MT5 login
            password: MT5 password (optional; terminal-saved login is used if None)
            server: MT5 server
            days_back: Number of days of history to fetch

        Returns:
            Number of positions newly added to the journal
        """
        if not mt5_client.initialize(login, password, server):
            logger.error(f"Failed to connect for account {account_id}")
            return 0

        try:
            known = TradeRepository.get_tickets(account_id)
            known_open = TradeRepository.get_tickets(account_id, status="open")

            # Server time can be ahead of local time; pad the end of the range
            date_to = datetime.now() + timedelta(days=2)
            date_from = datetime.now() - timedelta(days=days_back)
            deals = [d for d in mt5_client.get_deals(date_from, date_to) if d["type"] in TRADE_DEAL_TYPES]

            by_position: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
            for deal in deals:
                by_position[deal["position_id"]].append(deal)

            # A position opened before the window only shows its exit deal here;
            # fetch its full deal list so open price/time are right.
            for position_id, position_deals in list(by_position.items()):
                if not any(d["entry"] in ENTRY_IN for d in position_deals):
                    full = [d for d in mt5_client.get_deals_by_position(position_id)
                            if d["type"] in TRADE_DEAL_TYPES]
                    if full:
                        by_position[position_id] = full

            open_positions = {p["ticket"]: p for p in mt5_client.get_open_positions()}

            # Positions we had as open that closed or vanished since the last sync
            for ticket in known_open - set(by_position) - set(open_positions):
                full = [d for d in mt5_client.get_deals_by_position(ticket) if d["type"] in TRADE_DEAL_TYPES]
                if full:
                    by_position[ticket] = full

            trades: List[Trade] = []
            for position_id, position_deals in by_position.items():
                if position_id in open_positions:
                    continue
                trade = TradeService._position_from_deals(account_id, position_id, position_deals)
                if trade and trade.status == "closed":
                    trades.append(trade)

            for ticket, position in open_positions.items():
                trades.append(TradeService._position_from_open(account_id, position, by_position.get(ticket, [])))

            TradeRepository.upsert(trades)

            # Open rows that are neither open nor closed in MT5 any more (e.g. cancelled)
            stored_now = {t.ticket for t in trades}
            gone = known_open - stored_now
            if gone:
                TradeRepository.delete_tickets(account_id, gone)

            new_count = len(stored_now - known)
            logger.info(
                f"Synced account {account_id}: {len(trades)} positions "
                f"({new_count} new, {len(open_positions)} open) from {len(deals)} deals"
            )
            return new_count

        finally:
            mt5_client.shutdown()

    @staticmethod
    def _position_from_deals(account_id: int, position_id: int,
                             deals: List[Dict[str, Any]]) -> Optional[Trade]:
        """Build one journal row from a position's deals"""
        deals = sorted(deals, key=lambda d: d["time_msc"])
        ins = [d for d in deals if d["entry"] in ENTRY_IN]
        outs = [d for d in deals if d["entry"] in ENTRY_OUT]
        if not ins:
            return None

        in_volume = sum(d["volume"] for d in ins)
        out_volume = sum(d["volume"] for d in outs)
        first = ins[0]

        return Trade(
            account_id=account_id,
            ticket=position_id,
            symbol=first["symbol"],
            direction="BUY" if first["type"] == 0 else "SELL",
            open_time=server_time(first["time"]),
            open_price=_weighted_price(ins),
            volume=round(in_volume, 4),
            close_time=server_time(outs[-1]["time"]) if outs else None,
            close_price=_weighted_price(outs) if outs else None,
            profit=round(sum(d["profit"] for d in outs), 2),
            commission=round(sum(d["commission"] + d.get("fee", 0.0) for d in deals), 2),
            swap=round(sum(d["swap"] for d in deals), 2),
            comment=first.get("comment", "") or "",
            status="closed" if outs and out_volume >= in_volume - 1e-9 else "open",
        )

    @staticmethod
    def _position_from_open(account_id: int, position: Dict[str, Any],
                            deals: List[Dict[str, Any]]) -> Trade:
        """Journal row for a position that is still open (floating P/L)"""
        commission = sum(d["commission"] + d.get("fee", 0.0) for d in deals)
        return Trade(
            account_id=account_id,
            ticket=position["ticket"],
            symbol=position["symbol"],
            direction="BUY" if position["type"] == 0 else "SELL",
            open_time=server_time(position["time"]),
            open_price=position["price_open"],
            volume=position["volume"],
            close_time=None,
            close_price=position["price_current"],  # latest price while open
            profit=round(position["profit"], 2),
            commission=round(commission, 2),
            swap=round(position["swap"], 2),
            comment=position.get("comment", "") or "",
            status="open",
        )

    @staticmethod
    def get_trades(account_id: int, limit: Optional[int] = None) -> List[Trade]:
        """Get all trades (positions) for an account, newest first"""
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
                     status: Optional[str] = None,
                     direction: Optional[str] = None) -> List[Trade]:
        """
        Filter trades by various criteria.

        Dates match on close time for closed trades and open time for open
        ones; profit limits use net P/L (after commission and swap).
        """
        trades = TradeRepository.get_by_account(account_id)

        if symbol:
            trades = [t for t in trades if t.symbol == symbol]

        if direction:
            trades = [t for t in trades if t.direction == direction]

        if status:
            trades = [t for t in trades if t.status == status]

        if date_from:
            start = pd.Timestamp(date_from).to_pydatetime().replace(hour=0, minute=0, second=0, microsecond=0)
            trades = [t for t in trades if (t.close_time or t.open_time) and (t.close_time or t.open_time) >= start]

        if date_to:
            end = pd.Timestamp(date_to).to_pydatetime().replace(hour=23, minute=59, second=59, microsecond=999999)
            trades = [t for t in trades if (t.close_time or t.open_time) and (t.close_time or t.open_time) <= end]

        if min_profit is not None:
            trades = [t for t in trades if t.net_profit >= min_profit]

        if max_profit is not None:
            trades = [t for t in trades if t.net_profit <= max_profit]

        return trades

    @staticmethod
    def get_trade_stats(account_id: Optional[int], trades: Optional[List[Trade]] = None) -> Dict[str, Any]:
        """
        Performance statistics.

        Win rate, profit factor and the rest are computed on CLOSED trades using
        net P/L (profit + commission + swap). Open trades are reported
        separately as floating P/L.
        """
        if trades is None:
            trades = TradeRepository.get_by_account(account_id)

        closed = sorted((t for t in trades if t.is_closed), key=lambda t: t.close_time or t.open_time)
        open_trades = [t for t in trades if not t.is_closed]

        nets = [t.net_profit for t in closed]
        wins = [n for n in nets if n > 0]
        losses = [n for n in nets if n < 0]

        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        total = sum(nets)

        if gross_loss > 0:
            profit_factor = gross_profit / gross_loss
        elif gross_profit > 0:
            profit_factor = float("inf")
        else:
            profit_factor = 0.0

        # Max drawdown of the cumulative closed P/L curve
        peak = running = max_dd = 0.0
        for n in nets:
            running += n
            peak = max(peak, running)
            max_dd = max(max_dd, peak - running)

        # Longest winning / losing streaks
        best_streak = worst_streak = cur_w = cur_l = 0
        for n in nets:
            if n > 0:
                cur_w, cur_l = cur_w + 1, 0
            elif n < 0:
                cur_w, cur_l = 0, cur_l + 1
            else:
                cur_w = cur_l = 0
            best_streak, worst_streak = max(best_streak, cur_w), max(worst_streak, cur_l)

        longs = [t for t in closed if t.direction == "BUY"]
        shorts = [t for t in closed if t.direction == "SELL"]
        durations = [t.duration.total_seconds() for t in closed if t.duration is not None]
        count = len(closed)

        return {
            "total_trades": count,
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "breakeven_trades": count - len(wins) - len(losses),
            "win_rate": round(len(wins) / count * 100, 2) if count else 0.0,
            "total_profit": round(total, 2),
            "avg_profit": round(total / count, 2) if count else 0.0,  # expectancy per trade
            "avg_win": round(gross_profit / len(wins), 2) if wins else 0.0,
            "avg_loss": round(-gross_loss / len(losses), 2) if losses else 0.0,
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "profit_factor": profit_factor if profit_factor == float("inf") else round(profit_factor, 2),
            "largest_win": round(max(wins, default=0.0), 2),
            "largest_loss": round(min(losses, default=0.0), 2),
            "max_drawdown": round(max_dd, 2),
            "best_streak": best_streak,
            "worst_streak": worst_streak,
            "total_commission": round(sum(t.commission for t in closed), 2),
            "total_swap": round(sum(t.swap for t in closed), 2),
            "total_volume": round(sum(t.volume for t in closed), 2),
            "long_trades": len(longs),
            "long_profit": round(sum(t.net_profit for t in longs), 2),
            "short_trades": len(shorts),
            "short_profit": round(sum(t.net_profit for t in shorts), 2),
            "avg_duration_seconds": sum(durations) / len(durations) if durations else 0,
            "open_trades": len(open_trades),
            "floating_profit": round(sum(t.net_profit for t in open_trades), 2),
        }

    @staticmethod
    def get_symbol_stats(account_id: int, symbol: str) -> Dict[str, Any]:
        """Get statistics for a specific symbol"""
        trades = TradeRepository.get_by_symbol(account_id, symbol)
        stats = TradeService.get_trade_stats(account_id, trades)
        stats["symbol"] = symbol
        return stats
