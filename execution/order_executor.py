"""
Order executor - builds, checks and sends MT5 trade requests.

Everything is driven by the symbol's own trading rules (digits, tick size,
volume step, stops level, allowed filling modes), and every request goes
through mt5.order_check before mt5.order_send, so the broker's reason for a
rejection reaches the user instead of a bare retcode.

Supported:
- market BUY/SELL, pending LIMIT/STOP orders
- optional stop loss / take profit (0.0 = none)
- close (full or partial), modify SL/TP, close all
- cancel / modify pending orders
"""
import math
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional, Tuple

import MetaTrader5 as mt5

from core.mt5_client import mt5_client
from database.db import db_manager
from execution.risk_manager import RiskManager
from utils.logging import setup_logging

logger = setup_logging(__name__)

MAGIC = 123456
DEFAULT_DEVIATION = 20  # points of slippage accepted on market orders

SIDES = ("BUY", "SELL")
KINDS = ("MARKET", "LIMIT", "STOP")

ORDER_TYPES = {
    ("BUY", "MARKET"): mt5.ORDER_TYPE_BUY,
    ("SELL", "MARKET"): mt5.ORDER_TYPE_SELL,
    ("BUY", "LIMIT"): mt5.ORDER_TYPE_BUY_LIMIT,
    ("SELL", "LIMIT"): mt5.ORDER_TYPE_SELL_LIMIT,
    ("BUY", "STOP"): mt5.ORDER_TYPE_BUY_STOP,
    ("SELL", "STOP"): mt5.ORDER_TYPE_SELL_STOP,
}
ORDER_TYPE_NAMES = {v: f"{side} {kind}" if kind != "MARKET" else side for (side, kind), v in ORDER_TYPES.items()}

SUCCESS_CODES = {mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED, mt5.TRADE_RETCODE_DONE_PARTIAL}

_RETCODE_NAMES = {
    getattr(mt5, name): name.replace("TRADE_RETCODE_", "").replace("_", " ").capitalize()
    for name in dir(mt5) if name.startswith("TRADE_RETCODE_")
}
_RETCODE_HINTS = {
    mt5.TRADE_RETCODE_CLIENT_DISABLES_AT: "Algo Trading is off in MT5. Click the 'Algo Trading' button "
                                          "in the terminal toolbar so it turns green, then try again.",
    mt5.TRADE_RETCODE_NO_MONEY: "Not enough free margin for this volume.",
    mt5.TRADE_RETCODE_INVALID_STOPS: "Stop loss / take profit is on the wrong side or too close to the price.",
    mt5.TRADE_RETCODE_INVALID_VOLUME: "Volume is outside the symbol's min/max or not a multiple of its step.",
    mt5.TRADE_RETCODE_MARKET_CLOSED: "The market for this symbol is closed right now.",
    mt5.TRADE_RETCODE_INVALID_FILL: "The broker doesn't accept this filling mode for the symbol.",
    mt5.TRADE_RETCODE_REQUOTE: "Price moved (requote). Try again.",
    mt5.TRADE_RETCODE_PRICE_CHANGED: "Price changed. Try again.",
    mt5.TRADE_RETCODE_INVALID_PRICE: "Invalid price for this order type.",
    mt5.TRADE_RETCODE_PRICE_OFF: "No quotes available for this symbol right now.",
    mt5.TRADE_RETCODE_TRADE_DISABLED: "Trading is disabled for this symbol or account.",
    mt5.TRADE_RETCODE_CONNECTION: "MT5 has no connection to the trade server.",
    mt5.TRADE_RETCODE_LIMIT_ORDERS: "The broker's limit on pending orders has been reached.",
    mt5.TRADE_RETCODE_LIMIT_VOLUME: "The broker's volume limit for this symbol has been reached.",
    mt5.TRADE_RETCODE_FROZEN: "The order or position is too close to the market to change (freeze level).",
}


class MT5Error(Exception):
    """Raised when MT5 can't be reached or returns nothing"""


def describe_retcode(retcode: int, comment: str = "") -> str:
    """Readable explanation for an MT5 trade return code"""
    if retcode == 0:
        return comment or "OK"
    text = _RETCODE_HINTS.get(retcode) or _RETCODE_NAMES.get(retcode, f"Return code {retcode}")
    if comment and comment.lower() not in text.lower():
        text = f"{text} (broker: {comment})"
    return f"{text} [{retcode}]"


@contextmanager
def _session(login: Optional[int], password: Optional[str], server: Optional[str]) -> Iterator[None]:
    """Connect for the duration of a call; with no login, assume already connected"""
    if login is None:
        yield
        return
    if not mt5_client.initialize(login, password, server):
        raise MT5Error(f"Couldn't connect to MT5 ({mt5.last_error()}). Is the terminal open and logged in?")
    try:
        yield
    finally:
        mt5_client.shutdown()


# =========================
# SYMBOL RULES
# =========================
@dataclass
class SymbolSpec:
    name: str
    description: str
    digits: int
    point: float
    tick_size: float
    tick_value: float
    contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    stops_level: int
    freeze_level: int
    filling_mode: int
    trade_mode: int
    currency_profit: str

    @classmethod
    def from_info(cls, info) -> "SymbolSpec":
        return cls(
            name=info.name, description=info.description, digits=info.digits, point=info.point,
            tick_size=info.trade_tick_size or info.point, tick_value=info.trade_tick_value,
            contract_size=info.trade_contract_size, volume_min=info.volume_min, volume_max=info.volume_max,
            volume_step=info.volume_step or 0.01, stops_level=info.trade_stops_level,
            freeze_level=info.trade_freeze_level, filling_mode=info.filling_mode,
            trade_mode=info.trade_mode, currency_profit=info.currency_profit,
        )

    @property
    def volume_decimals(self) -> int:
        return max(0, -int(math.floor(math.log10(self.volume_step)))) if self.volume_step < 1 else 0

    @property
    def stop_distance(self) -> float:
        """Minimum distance between price and SL/TP/pending price"""
        return self.stops_level * self.point

    @property
    def value_per_unit(self) -> float:
        """Account-currency value of a 1.0 price move for 1 lot"""
        return self.tick_value / self.tick_size if self.tick_size else 0.0

    def round_price(self, price: Optional[float]) -> float:
        if not price:
            return 0.0
        return round(round(price / self.tick_size) * self.tick_size, self.digits)

    def round_volume(self, volume: float) -> float:
        """Floor to the volume step (never round risk up), clamp to the max"""
        steps = math.floor(volume / self.volume_step + 1e-9)
        return round(min(steps * self.volume_step, self.volume_max), self.volume_decimals)


def _spec(symbol: str) -> SymbolSpec:
    if not mt5.symbol_select(symbol, True):
        raise MT5Error(f"Symbol {symbol} isn't available on this account.")
    info = mt5.symbol_info(symbol)
    if info is None:
        raise MT5Error(f"Symbol {symbol} not found.")
    return SymbolSpec.from_info(info)


def _tick(symbol: str):
    tick = mt5.symbol_info_tick(symbol)
    if tick is None or (tick.bid == 0 and tick.ask == 0):
        raise MT5Error(f"No live price for {symbol}. The market may be closed.")
    return tick


@dataclass
class OrderTicket:
    """What the user wants to trade"""
    symbol: str
    side: str                       # BUY / SELL
    volume: float
    kind: str = "MARKET"            # MARKET / LIMIT / STOP
    price: float = 0.0              # entry for LIMIT / STOP
    sl: Optional[float] = None
    tp: Optional[float] = None
    comment: str = ""
    deviation: int = DEFAULT_DEVIATION


class OrderExecutor:
    """Order placement and position management"""

    # =========================
    # VALIDATION
    # =========================
    @staticmethod
    def validate_order(symbol: str, volume: float, price: float) -> Tuple[bool, str]:
        """Basic sanity check (no MT5 needed)"""
        if not symbol or len(symbol) < 3:
            return False, "Invalid symbol"
        if volume <= 0:
            return False, "Volume must be positive"
        if price < 0:
            return False, "Price cannot be negative"
        return True, ""

    @staticmethod
    def validate_ticket(t: OrderTicket, spec: SymbolSpec, bid: float, ask: float) -> List[str]:
        """Check a ticket against the symbol's rules and the live price"""
        errors: List[str] = []
        side, kind = t.side.upper(), t.kind.upper()
        buy = side == "BUY"
        if side not in SIDES:
            errors.append(f"Side must be BUY or SELL, not {t.side}")
        if kind not in KINDS:
            errors.append(f"Order type must be one of {', '.join(KINDS)}")
        if errors:
            return errors

        if spec.trade_mode == mt5.SYMBOL_TRADE_MODE_DISABLED:
            errors.append(f"Trading is disabled for {spec.name}.")
        elif spec.trade_mode == mt5.SYMBOL_TRADE_MODE_CLOSEONLY:
            errors.append(f"{spec.name} is close-only: new positions aren't allowed.")
        elif spec.trade_mode == mt5.SYMBOL_TRADE_MODE_LONGONLY and not buy:
            errors.append(f"{spec.name} allows BUY only.")
        elif spec.trade_mode == mt5.SYMBOL_TRADE_MODE_SHORTONLY and buy:
            errors.append(f"{spec.name} allows SELL only.")

        volume = spec.round_volume(t.volume)
        if volume < spec.volume_min:
            errors.append(f"Volume {t.volume:g} is below the minimum {spec.volume_min:g} lots.")
        elif t.volume > spec.volume_max:
            errors.append(f"Volume {t.volume:g} is above the maximum {spec.volume_max:g} lots.")

        gap = max(spec.stop_distance, spec.point)
        if kind == "MARKET":
            entry = ask if buy else bid
            # A buy position closes at Bid, a sell at Ask: stops are measured from there
            stop_ref = bid if buy else ask
        else:
            entry = spec.round_price(t.price)
            stop_ref = entry
            market = ask if buy else bid
            if entry <= 0:
                errors.append("Enter an entry price for the pending order.")
            elif kind == "LIMIT" and buy and entry > market - gap:
                errors.append(f"BUY LIMIT must be below the ask ({market:.{spec.digits}f}). "
                              "To buy above the market use a STOP order.")
            elif kind == "LIMIT" and not buy and entry < market + gap:
                errors.append(f"SELL LIMIT must be above the bid ({market:.{spec.digits}f}). "
                              "To sell below the market use a STOP order.")
            elif kind == "STOP" and buy and entry < market + gap:
                errors.append(f"BUY STOP must be above the ask ({market:.{spec.digits}f}). "
                              "To buy below the market use a LIMIT order.")
            elif kind == "STOP" and not buy and entry > market - gap:
                errors.append(f"SELL STOP must be below the bid ({market:.{spec.digits}f}). "
                              "To sell above the market use a LIMIT order.")

        fmt = f".{spec.digits}f"
        if t.sl:
            if buy and t.sl > stop_ref - gap:
                errors.append(f"BUY stop loss must be below {format(stop_ref - gap, fmt)}.")
            if not buy and t.sl < stop_ref + gap:
                errors.append(f"SELL stop loss must be above {format(stop_ref + gap, fmt)}.")
        if t.tp:
            if buy and t.tp < stop_ref + gap:
                errors.append(f"BUY take profit must be above {format(stop_ref + gap, fmt)}.")
            if not buy and t.tp > stop_ref - gap:
                errors.append(f"SELL take profit must be below {format(stop_ref - gap, fmt)}.")
        if (t.sl and t.sl < 0) or (t.tp and t.tp < 0):
            errors.append("Stop loss / take profit can't be negative.")
        return errors

    # =========================
    # REQUESTS
    # =========================
    @staticmethod
    def _filling_candidates(spec: SymbolSpec, pending: bool) -> List[int]:
        allowed = []
        if spec.filling_mode & 1:
            allowed.append(mt5.ORDER_FILLING_FOK)
        if spec.filling_mode & 2:
            allowed.append(mt5.ORDER_FILLING_IOC)
        if pending:
            return [mt5.ORDER_FILLING_RETURN] + allowed
        return allowed + [mt5.ORDER_FILLING_RETURN]

    @staticmethod
    def _check_with_filling(request: Dict[str, Any], spec: SymbolSpec, pending: bool):
        """order_check with the first filling mode the broker accepts"""
        result = None
        for filling in OrderExecutor._filling_candidates(spec, pending):
            request["type_filling"] = filling
            result = mt5.order_check(request)
            if result is None:
                raise MT5Error(f"order_check failed: {mt5.last_error()}")
            if result.retcode != mt5.TRADE_RETCODE_INVALID_FILL:
                break
        return result

    @staticmethod
    def _clean_comment(comment: str) -> str:
        return "".join(ch for ch in (comment or "") if 32 <= ord(ch) < 127)[:31]

    @staticmethod
    def _build_request(t: OrderTicket, spec: SymbolSpec, tick) -> Dict[str, Any]:
        side, kind = t.side.upper(), t.kind.upper()
        buy = side == "BUY"
        request = {
            "symbol": spec.name,
            "volume": spec.round_volume(t.volume),
            "type": ORDER_TYPES[(side, kind)],
            "sl": spec.round_price(t.sl),
            "tp": spec.round_price(t.tp),
            "magic": MAGIC,
            "comment": OrderExecutor._clean_comment(t.comment),
            "type_time": mt5.ORDER_TIME_GTC,
        }
        if kind == "MARKET":
            request.update(action=mt5.TRADE_ACTION_DEAL, price=tick.ask if buy else tick.bid,
                           deviation=int(t.deviation))
        else:
            request.update(action=mt5.TRADE_ACTION_PENDING, price=spec.round_price(t.price))
        return request

    @staticmethod
    def _profit(order_type: int, symbol: str, volume: float, open_price: float, close_price: float) -> Optional[float]:
        if not open_price or not close_price or not volume:
            return None
        value = mt5.order_calc_profit(order_type, symbol, volume, open_price, close_price)
        return float(value) if value is not None else None

    @staticmethod
    def _prepare(t: OrderTicket) -> Dict[str, Any]:
        """Validate + order_check; must run inside a session"""
        spec = _spec(t.symbol)
        tick = _tick(t.symbol)
        errors = OrderExecutor.validate_ticket(t, spec, tick.bid, tick.ask)
        request = OrderExecutor._build_request(t, spec, tick)
        out: Dict[str, Any] = {
            "ok": False, "errors": errors, "request": request, "spec": asdict(spec),
            "bid": tick.bid, "ask": tick.ask, "volume": request["volume"],
            "entry": request["price"], "sl": request["sl"], "tp": request["tp"],
        }
        if errors:
            out["message"] = errors[0]
            return out

        pending = t.kind.upper() != "MARKET"
        check = OrderExecutor._check_with_filling(request, spec, pending)
        base_type = mt5.ORDER_TYPE_BUY if t.side.upper() == "BUY" else mt5.ORDER_TYPE_SELL
        out.update(
            ok=check.retcode == 0,
            retcode=check.retcode,
            message=describe_retcode(check.retcode, check.comment),
            margin=check.margin,
            margin_free=check.margin_free,
            margin_level=check.margin_level,
            equity=check.equity,
            balance=check.balance,
            loss_at_sl=OrderExecutor._profit(base_type, spec.name, request["volume"], request["price"], request["sl"]),
            profit_at_tp=OrderExecutor._profit(base_type, spec.name, request["volume"], request["price"], request["tp"]),
        )
        if pending and not check.margin:
            # Margin is only taken when a pending order fills; estimate it at the entry price
            margin = mt5.order_calc_margin(base_type, spec.name, request["volume"], request["price"])
            out["margin"] = float(margin) if margin is not None else None
            out["margin_on_fill"] = True
        if not out["ok"]:
            out["errors"] = [out["message"]]
        return out

    # =========================
    # PUBLIC API: NEW ORDERS
    # =========================
    @staticmethod
    def check_order(t: OrderTicket, login: Optional[int] = None, password: Optional[str] = None,
                    server: Optional[str] = None) -> Dict[str, Any]:
        """Dry run: validation + broker check (margin, stops, filling). Nothing is sent."""
        try:
            with _session(login, password, server):
                return OrderExecutor._prepare(t)
        except MT5Error as e:
            return {"ok": False, "errors": [str(e)], "message": str(e)}

    @staticmethod
    def send_order(account_id: int, t: OrderTicket, login: Optional[int] = None,
                   password: Optional[str] = None, server: Optional[str] = None) -> Dict[str, Any]:
        """Check, then send; records the outcome in the orders table"""
        label = ORDER_TYPE_NAMES.get(ORDER_TYPES.get((t.side.upper(), t.kind.upper())), t.side)
        try:
            with _session(login, password, server):
                prepared = OrderExecutor._prepare(t)  # fresh price for market orders
                if not prepared["ok"]:
                    OrderExecutor.save_order(account_id, t.symbol, label, prepared.get("entry") or t.price or 0,
                                             prepared.get("volume") or t.volume, status="failed",
                                             error_message=prepared["message"])
                    return prepared

                request = prepared["request"]
                result = mt5.order_send(request)
                if result is None:
                    raise MT5Error(f"order_send returned nothing: {mt5.last_error()}")
        except MT5Error as e:
            OrderExecutor.save_order(account_id, t.symbol, label, t.price or 0, t.volume,
                                     status="failed", error_message=str(e))
            return {"ok": False, "errors": [str(e)], "message": str(e)}

        ok = result.retcode in SUCCESS_CODES
        pending = t.kind.upper() != "MARKET"
        fill_price = result.price or request["price"]
        message = describe_retcode(result.retcode, result.comment)
        OrderExecutor.save_order(
            account_id, t.symbol, label, fill_price, result.volume or request["volume"],
            status=("pending" if pending else "executed") if ok else "failed",
            mt5_ticket=result.order or None, error_message=None if ok else message,
        )
        if ok:
            logger.info(f"{label} {request['volume']} {t.symbol} @ {fill_price} → ticket {result.order}")
        else:
            logger.error(f"{label} {t.symbol} rejected: {message}")
        return {
            **prepared, "ok": ok, "retcode": result.retcode, "message": message,
            "ticket": result.order, "deal": result.deal, "price": fill_price,
            "volume": result.volume or request["volume"], "errors": [] if ok else [message],
        }

    # =========================
    # PUBLIC API: LIVE STATE
    # =========================
    @staticmethod
    def get_trading_status(login: Optional[int] = None, password: Optional[str] = None,
                           server: Optional[str] = None) -> Dict[str, Any]:
        """Account figures plus whether MT5 will accept orders right now"""
        try:
            with _session(login, password, server):
                term, acc = mt5.terminal_info(), mt5.account_info()
                if term is None or acc is None:
                    raise MT5Error("MT5 didn't return terminal/account info.")
                problems = []
                if not term.connected:
                    problems.append("MT5 isn't connected to the broker's server.")
                if not term.trade_allowed:
                    problems.append("Algo Trading is off in MT5. Click the 'Algo Trading' toolbar button "
                                    "so it turns green, or orders will be rejected.")
                if not acc.trade_allowed:
                    problems.append("The broker doesn't allow trading on this account (read-only/investor login?).")
                elif not acc.trade_expert:
                    problems.append("The broker doesn't allow automated (API) trading on this account.")
                return {
                    "ok": not problems, "problems": problems, "login": acc.login, "currency": acc.currency,
                    "balance": acc.balance, "equity": acc.equity, "margin": acc.margin,
                    "margin_free": acc.margin_free, "margin_level": acc.margin_level, "profit": acc.profit,
                    "leverage": acc.leverage, "hedging": acc.margin_mode == mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,
                }
        except MT5Error as e:
            return {"ok": False, "problems": [str(e)]}

    @staticmethod
    def get_quote(symbol: str, login: Optional[int] = None, password: Optional[str] = None,
                  server: Optional[str] = None, atr_timeframe: Optional[str] = None,
                  atr_period: int = 14) -> Dict[str, Any]:
        """Live bid/ask + symbol rules (+ optional ATR) in one connection"""
        try:
            with _session(login, password, server):
                spec = _spec(symbol)
                tick = _tick(symbol)
                quote = {
                    "ok": True, "symbol": symbol, "bid": tick.bid, "ask": tick.ask,
                    "spread": round((tick.ask - tick.bid) / spec.point) if spec.point else 0,
                    "time": datetime.utcfromtimestamp(tick.time), "spec": asdict(spec), "atr": None,
                }
                if atr_timeframe:
                    from services.indicator_service import IndicatorService
                    df = IndicatorService.get_ohlc_data(symbol, atr_timeframe, max(atr_period * 5, 100))
                    if df is not None and len(df) > atr_period:
                        atr = IndicatorService.compute(df, "atr", period=atr_period)["ATR"].dropna()
                        quote["atr"] = float(atr.iloc[-1]) if len(atr) else None
                return quote
        except MT5Error as e:
            return {"ok": False, "message": str(e)}

    @staticmethod
    def get_positions(login: Optional[int] = None, password: Optional[str] = None,
                      server: Optional[str] = None, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        with _session(login, password, server):
            items = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
            rows = []
            for p in items or ():
                info = mt5.symbol_info(p.symbol)
                d = p._asdict()
                d["side"] = "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL"
                d["digits"] = info.digits if info else 5
                d["time"] = datetime.utcfromtimestamp(p.time)
                rows.append(d)
            return rows

    @staticmethod
    def get_pending(login: Optional[int] = None, password: Optional[str] = None,
                    server: Optional[str] = None, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        with _session(login, password, server):
            items = mt5.orders_get(symbol=symbol) if symbol else mt5.orders_get()
            rows = []
            for o in items or ():
                info = mt5.symbol_info(o.symbol)
                d = o._asdict()
                d["kind"] = ORDER_TYPE_NAMES.get(o.type, str(o.type))
                d["digits"] = info.digits if info else 5
                d["time"] = datetime.utcfromtimestamp(o.time_setup)
                rows.append(d)
            return rows

    # =========================
    # PUBLIC API: MANAGE POSITIONS
    # =========================
    @staticmethod
    def _send(request: Dict[str, Any], spec: Optional[SymbolSpec] = None, pending: bool = False) -> Dict[str, Any]:
        if spec is not None:
            check = OrderExecutor._check_with_filling(request, spec, pending)
        else:
            check = mt5.order_check(request)
        if check is None:
            raise MT5Error(f"order_check failed: {mt5.last_error()}")
        if check.retcode != 0:
            return {"ok": False, "retcode": check.retcode, "message": describe_retcode(check.retcode, check.comment)}
        result = mt5.order_send(request)
        if result is None:
            raise MT5Error(f"order_send returned nothing: {mt5.last_error()}")
        return {
            "ok": result.retcode in SUCCESS_CODES, "retcode": result.retcode,
            "message": describe_retcode(result.retcode, result.comment),
            "ticket": result.order, "deal": result.deal, "price": result.price, "volume": result.volume,
        }

    @staticmethod
    def close_position(account_id: int, ticket: int, volume: Optional[float] = None,
                       login: Optional[int] = None, password: Optional[str] = None,
                       server: Optional[str] = None, deviation: int = DEFAULT_DEVIATION) -> Dict[str, Any]:
        """Close a position fully, or partially when volume is given"""
        try:
            with _session(login, password, server):
                found = mt5.positions_get(ticket=int(ticket))
                if not found:
                    return {"ok": False, "message": f"Position #{ticket} is no longer open."}
                pos = found[0]
                spec = _spec(pos.symbol)
                tick = _tick(pos.symbol)
                is_buy = pos.type == mt5.POSITION_TYPE_BUY
                close_volume = pos.volume if not volume else min(spec.round_volume(volume), pos.volume)
                if close_volume < spec.volume_min:
                    return {"ok": False, "message": f"Close volume must be at least {spec.volume_min:g} lots."}
                request = {
                    "action": mt5.TRADE_ACTION_DEAL, "symbol": pos.symbol, "volume": close_volume,
                    "type": mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY,
                    "position": pos.ticket, "price": tick.bid if is_buy else tick.ask,
                    "deviation": int(deviation), "magic": MAGIC, "comment": "close",
                    "type_time": mt5.ORDER_TIME_GTC,
                }
                result = OrderExecutor._send(request, spec)
        except MT5Error as e:
            return {"ok": False, "message": str(e)}

        label = f"CLOSE {'BUY' if is_buy else 'SELL'}"
        OrderExecutor.save_order(account_id, pos.symbol, label, result.get("price") or request["price"],
                                 close_volume, status="executed" if result["ok"] else "failed",
                                 mt5_ticket=pos.ticket, error_message=None if result["ok"] else result["message"])
        return result

    @staticmethod
    def close_all(account_id: int, symbol: Optional[str] = None, login: Optional[int] = None,
                  password: Optional[str] = None, server: Optional[str] = None) -> List[Dict[str, Any]]:
        """Close every open position (optionally for one symbol)"""
        tickets = [p["ticket"] for p in OrderExecutor.get_positions(login, password, server, symbol)]
        return [{"ticket": t, **OrderExecutor.close_position(account_id, t, None, login, password, server)}
                for t in tickets]

    @staticmethod
    def modify_position(ticket: int, sl: Optional[float], tp: Optional[float],
                        login: Optional[int] = None, password: Optional[str] = None,
                        server: Optional[str] = None) -> Dict[str, Any]:
        """Set or remove (None/0) a position's stop loss and take profit"""
        try:
            with _session(login, password, server):
                found = mt5.positions_get(ticket=int(ticket))
                if not found:
                    return {"ok": False, "message": f"Position #{ticket} is no longer open."}
                pos = found[0]
                spec = _spec(pos.symbol)
                tick = _tick(pos.symbol)
                is_buy = pos.type == mt5.POSITION_TYPE_BUY
                ref = tick.bid if is_buy else tick.ask
                gap = max(spec.stop_distance, spec.point)
                fmt = f".{spec.digits}f"
                errors = []
                if sl:
                    if is_buy and sl > ref - gap:
                        errors.append(f"Stop loss must be below {format(ref - gap, fmt)} for a BUY.")
                    if not is_buy and sl < ref + gap:
                        errors.append(f"Stop loss must be above {format(ref + gap, fmt)} for a SELL.")
                if tp:
                    if is_buy and tp < ref + gap:
                        errors.append(f"Take profit must be above {format(ref + gap, fmt)} for a BUY.")
                    if not is_buy and tp > ref - gap:
                        errors.append(f"Take profit must be below {format(ref - gap, fmt)} for a SELL.")
                if errors:
                    return {"ok": False, "message": " ".join(errors)}
                request = {
                    "action": mt5.TRADE_ACTION_SLTP, "symbol": pos.symbol, "position": pos.ticket,
                    "sl": spec.round_price(sl), "tp": spec.round_price(tp), "magic": MAGIC,
                }
                return OrderExecutor._send(request)
        except MT5Error as e:
            return {"ok": False, "message": str(e)}

    # =========================
    # PUBLIC API: MANAGE PENDING ORDERS
    # =========================
    @staticmethod
    def cancel_pending(ticket: int, login: Optional[int] = None, password: Optional[str] = None,
                       server: Optional[str] = None) -> Dict[str, Any]:
        """Delete a pending order in MT5"""
        try:
            with _session(login, password, server):
                result = OrderExecutor._send({"action": mt5.TRADE_ACTION_REMOVE, "order": int(ticket)})
        except MT5Error as e:
            return {"ok": False, "message": str(e)}
        if result["ok"]:
            with db_manager.get_connection() as conn:
                conn.execute("UPDATE orders SET status = 'cancelled' WHERE mt5_ticket = ? AND status = 'pending'",
                             (int(ticket),))
        return result

    @staticmethod
    def modify_pending(ticket: int, price: float, sl: Optional[float], tp: Optional[float],
                       login: Optional[int] = None, password: Optional[str] = None,
                       server: Optional[str] = None) -> Dict[str, Any]:
        """Move a pending order's entry, stop loss and take profit"""
        try:
            with _session(login, password, server):
                found = mt5.orders_get(ticket=int(ticket))
                if not found:
                    return {"ok": False, "message": f"Order #{ticket} no longer exists."}
                order = found[0]
                spec = _spec(order.symbol)
                tick = _tick(order.symbol)
                name = ORDER_TYPE_NAMES.get(order.type)
                if not name or " " not in name:
                    return {"ok": False, "message": "Only LIMIT and STOP orders can be modified here."}
                side, kind = name.split(" ")
                errors = OrderExecutor.validate_ticket(
                    OrderTicket(order.symbol, side, order.volume_current, kind, price, sl, tp),
                    spec, tick.bid, tick.ask)
                if errors:
                    return {"ok": False, "message": " ".join(errors)}
                request = {
                    "action": mt5.TRADE_ACTION_MODIFY, "order": order.ticket, "symbol": order.symbol,
                    "price": spec.round_price(price), "sl": spec.round_price(sl), "tp": spec.round_price(tp),
                    "type_time": order.type_time, "expiration": order.time_expiration,
                }
                return OrderExecutor._send(request)
        except MT5Error as e:
            return {"ok": False, "message": str(e)}

    # =========================
    # LEGACY WRAPPERS
    # =========================
    @staticmethod
    def place_order(account_id: int, symbol: str, order_type: str, volume: float, price: float = 0,
                    stop_loss: Optional[float] = None, take_profit: Optional[float] = None,
                    comment: str = "", login: Optional[int] = None, password: Optional[str] = None,
                    server: Optional[str] = None, kind: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Older entry point: price 0 = market, otherwise a pending order (limit/stop picked from the price)"""
        side = order_type.upper()
        if kind is None:
            kind = "MARKET"
            if price:
                quote = OrderExecutor.get_quote(symbol, login, password, server)
                if not quote.get("ok"):
                    return None
                market = quote["ask"] if side == "BUY" else quote["bid"]
                below = price < market
                kind = "LIMIT" if (below if side == "BUY" else not below) else "STOP"
        result = OrderExecutor.send_order(
            account_id, OrderTicket(symbol, side, volume, kind, price, stop_loss, take_profit, comment),
            login, password, server)
        return result if result.get("ok") else None

    @staticmethod
    def place_market_order(*args, **kwargs):
        kwargs["price"] = 0
        return OrderExecutor.place_order(*args, **kwargs)

    @staticmethod
    def place_limit_order(*args, limit_price: float, **kwargs):
        kwargs["price"] = limit_price
        kwargs["kind"] = "LIMIT"
        return OrderExecutor.place_order(*args, **kwargs)

    @staticmethod
    def place_order_with_risk(account_id: int, symbol: str, order_type: str, entry_price: float,
                              stop_loss_price: float, account_equity: float, risk_percent: float = 2.0,
                              risk_to_reward: float = 2.0, login: Optional[int] = None,
                              password: Optional[str] = None, server: Optional[str] = None):
        quote = OrderExecutor.get_quote(symbol, login, password, server)
        if not quote.get("ok"):
            return None
        spec = quote["spec"]
        plan = RiskManager.get_trade_plan(
            entry_price, stop_loss_price, account_equity, risk_percent, risk_to_reward,
            order_type.upper() == "BUY", pip_value=spec["tick_value"] / spec["tick_size"],
            volume_step=spec["volume_step"], volume_min=spec["volume_min"], volume_max=spec["volume_max"])
        return OrderExecutor.place_order(
            account_id, symbol, order_type, plan["position_size"], entry_price, stop_loss_price,
            plan["take_profit"], f"Risk {risk_percent}% RR {risk_to_reward}", login, password, server)

    # =========================
    # DATABASE (app's own order log)
    # =========================
    @staticmethod
    def save_order(account_id: int, symbol: str, order_type: str, price: float, volume: float,
                   status: str = "pending", mt5_ticket: Optional[int] = None,
                   error_message: Optional[str] = None) -> int:
        with db_manager.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO orders (account_id, symbol, order_type, price, volume, status, mt5_ticket,
                                    error_message, executed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (account_id, symbol, order_type, float(price or 0), float(volume or 0), status, mt5_ticket,
                 error_message, datetime.now().isoformat(sep=" ", timespec="seconds")
                 if status == "executed" else None),
            )
            return cursor.lastrowid

    @staticmethod
    def get_pending_orders(account_id: int) -> List[Dict[str, Any]]:
        with db_manager.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM orders WHERE account_id = ? AND status = 'pending' ORDER BY created_at DESC",
                (account_id,)).fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def cancel_order(order_id: int) -> bool:
        """Mark an order in the app's log as cancelled (see cancel_pending for MT5)"""
        with db_manager.get_connection() as conn:
            cursor = conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order_id,))
            return cursor.rowcount > 0

    @staticmethod
    def get_order_history(account_id: int, limit: int = 100) -> List[Dict[str, Any]]:
        with db_manager.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM orders WHERE account_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (account_id, limit)).fetchall()
            return [dict(r) for r in rows]
