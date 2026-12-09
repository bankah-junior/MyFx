"""
Trade History page - one row per position, net P/L, filters and export
"""
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from services.account_service import AccountService
from services.trade_service import TradeService
from ui.components import market, viz

PERIODS = ["All time", "Today", "Last 7 days", "Last 30 days", "Last 90 days", "Year to date", "Custom"]


def _period_range(period: str, trades):
    now = datetime.now()
    if period == "Today":
        return now.date(), now.date()
    if period == "Last 7 days":
        return (now - timedelta(days=7)).date(), now.date()
    if period == "Last 30 days":
        return (now - timedelta(days=30)).date(), now.date()
    if period == "Last 90 days":
        return (now - timedelta(days=90)).date(), now.date()
    if period == "Year to date":
        return datetime(now.year, 1, 1).date(), now.date()
    return None, None


def render_trade_filters(all_trades):
    """Filter controls; returns the arguments for TradeService.filter_trades"""
    symbols = sorted({t.symbol for t in all_trades})

    col1, col2, col3, col4 = st.columns([2, 2, 1, 1])
    with col1:
        period = st.selectbox("Period", PERIODS, index=0, help="Matches close time (open time for open trades)")
    with col2:
        chosen_symbols = st.multiselect("Symbols", symbols, placeholder="All symbols")
    with col3:
        direction = st.selectbox("Side", ["All", "BUY", "SELL"])
    with col4:
        status = st.selectbox("Status", ["All", "Closed", "Open"])

    date_from, date_to = _period_range(period, all_trades)
    if period == "Custom":
        times = [t.close_time or t.open_time for t in all_trades if (t.close_time or t.open_time)]
        first = min(times).date() if times else datetime.now().date()
        c1, c2 = st.columns(2)
        date_from = c1.date_input("From", value=first)
        date_to = c2.date_input("To", value=datetime.now().date())

    with st.expander("More filters"):
        c1, c2, c3 = st.columns(3)
        result = c1.selectbox("Result", ["All", "Winners", "Losers"])
        min_profit = c2.number_input("Min net P/L", value=None, step=10.0)
        max_profit = c3.number_input("Max net P/L", value=None, step=10.0)
    if result == "Winners" and min_profit is None:
        min_profit = 0.01
    if result == "Losers" and max_profit is None:
        max_profit = -0.01

    return {
        "symbols": chosen_symbols,
        "date_from": date_from,
        "date_to": date_to,
        "min_profit": min_profit,
        "max_profit": max_profit,
        "status": status.lower() if status != "All" else None,
        "direction": direction if direction != "All" else None,
    }


def format_trade_dataframe(trades, names=None) -> pd.DataFrame:
    """Trades as a numeric DataFrame (sorts correctly; formatting via column_config)"""
    rows = []
    for t in trades:
        duration = t.duration
        row = {"Account": names[t.account_id]} if names else {}
        rows.append({
            **row,
            "Ticket": t.ticket,
            "Symbol": t.symbol,
            "Side": t.direction,
            "Status": t.status.capitalize(),
            "Opened": t.open_time,
            "Closed": t.close_time,
            "Duration (min)": round(duration.total_seconds() / 60, 1) if duration else None,
            "Volume": t.volume,
            "Open price": round(t.open_price, 5) if t.open_price is not None else None,
            "Close price": round(t.close_price, 5) if t.close_price is not None else None,
            "Profit": round(t.profit, 2),
            "Commission": round(t.commission, 2),
            "Swap": round(t.swap, 2),
            "Net P/L": round(t.net_profit, 2),
            "Comment": t.comment,
        })
    return pd.DataFrame(rows)


TRADE_COLUMNS = {
    "Ticket": st.column_config.NumberColumn(format="%d"),
    "Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss"),
    "Closed": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss"),
    "Volume": st.column_config.NumberColumn(format="%.2f"),
    "Profit": st.column_config.NumberColumn(format="%.2f"),
    "Commission": st.column_config.NumberColumn(format="%.2f"),
    "Swap": st.column_config.NumberColumn(format="%.2f"),
    "Net P/L": st.column_config.NumberColumn(format="%+.2f", help="Profit + commission + swap"),
}


def render_trade_statistics(trades, currency: str = ""):
    """Statistics for the filtered trades (closed trades only)"""
    stats = TradeService.get_trade_stats(None, trades)
    if stats["total_trades"] == 0:
        st.info("No closed trades in this selection.")
        return

    pf = "∞" if stats["profit_factor"] == float("inf") else f"{stats['profit_factor']:.2f}"
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Closed trades", stats["total_trades"])
    c2.metric("Win rate", f"{stats['win_rate']:.1f}%",
              help=f"{stats['winning_trades']} wins · {stats['losing_trades']} losses")
    c3.metric("Net P/L", viz.signed_money(stats["total_profit"], currency))
    c4.metric("Profit factor", pf)
    c5.metric("Expectancy", viz.signed_money(stats["avg_profit"], currency))

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Average win", viz.signed_money(stats["avg_win"], currency))
    c2.metric("Average loss", viz.signed_money(stats["avg_loss"], currency))
    c3.metric("Largest win", viz.signed_money(stats["largest_win"], currency))
    c4.metric("Largest loss", viz.signed_money(stats["largest_loss"], currency))
    c5.metric("Max drawdown", viz.money(-stats["max_drawdown"], currency))


def _stats_row(s) -> dict:
    return {
        "Trades": s["total_trades"],
        "Win rate": s["win_rate"],
        "Net P/L": s["total_profit"],
        "Profit factor": None if s["profit_factor"] == float("inf") else s["profit_factor"],
        "Expectancy": s["avg_profit"],
        "Avg win": s["avg_win"],
        "Avg loss": s["avg_loss"],
        "Largest win": s["largest_win"],
        "Largest loss": s["largest_loss"],
        "Max DD": -s["max_drawdown"],
        "Long P/L": s["long_profit"],
        "Short P/L": s["short_profit"],
        "Lots": s["total_volume"],
    }


COMPARE_COLUMNS = {
    "Win rate": st.column_config.ProgressColumn(format="%.1f%%", min_value=0, max_value=100),
    "Net P/L": st.column_config.NumberColumn(format="%+,.2f"),
    "Profit factor": st.column_config.NumberColumn(format="%.2f", help="Empty = no losing trades (∞)"),
    "Expectancy": st.column_config.NumberColumn(format="%+,.2f"),
    "Avg win": st.column_config.NumberColumn(format="%+,.2f"),
    "Avg loss": st.column_config.NumberColumn(format="%+,.2f"),
    "Largest win": st.column_config.NumberColumn(format="%+,.2f"),
    "Largest loss": st.column_config.NumberColumn(format="%+,.2f"),
    "Max DD": st.column_config.NumberColumn(format="%,.2f"),
    "Long P/L": st.column_config.NumberColumn(format="%+,.2f"),
    "Short P/L": st.column_config.NumberColumn(format="%+,.2f"),
    "Lots": st.column_config.NumberColumn(format="%.2f"),
}


def render_account_comparison(trades, accounts, names) -> None:
    """Same statistics for each selected account, side by side (filtered trades)"""
    rows = []
    for a in accounts:
        s = TradeService.get_trade_stats(None, [t for t in trades if t.account_id == a.id])
        rows.append({"Account": names[a.id], "Currency": a.currency or "", **_stats_row(s)})
    st.subheader("Accounts compared")
    st.caption("Statistics for the trades matching your filters, closed trades only")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config=COMPARE_COLUMNS)


def render_symbol_breakdown(trades, names=None):
    """Per-symbol statistics table (per account too when several are selected)"""
    if names:
        keys = sorted({(t.symbol, t.account_id) for t in trades})
        groups = [({"Symbol": sym, "Account": names[acc]},
                   [t for t in trades if t.symbol == sym and t.account_id == acc]) for sym, acc in keys]
    else:
        groups = [({"Symbol": sym}, [t for t in trades if t.symbol == sym]) for sym in sorted({t.symbol for t in trades})]
    rows = []
    for label, group in groups:
        s = TradeService.get_trade_stats(None, group)
        if s["total_trades"] == 0:
            continue
        rows.append({
            **label,
            "Trades": s["total_trades"],
            "Win %": s["win_rate"],
            "Net P/L": s["total_profit"],
            "Expectancy": s["avg_profit"],
            "Profit factor": None if s["profit_factor"] == float("inf") else s["profit_factor"],
            "Lots": s["total_volume"],
        })
    if not rows:
        return
    st.subheader("Performance by symbol")
    df = pd.DataFrame(rows).sort_values(["Symbol", "Net P/L"] if names else "Net P/L",
                                        ascending=[True, False] if names else False)
    st.dataframe(
        df, hide_index=True, width="stretch",
        column_config={
            "Win %": st.column_config.ProgressColumn(format="%.1f%%", min_value=0, max_value=100),
            "Net P/L": st.column_config.NumberColumn(format="%+.2f"),
            "Expectancy": st.column_config.NumberColumn(format="%+.2f"),
            "Profit factor": st.column_config.NumberColumn(format="%.2f", help="Empty = no losing trades (∞)"),
            "Lots": st.column_config.NumberColumn(format="%.2f"),
        },
    )


def main():
    """Trade History page"""
    st.title("📊 Trade History & Analysis")

    accounts = market.accounts_picker("trades_accounts")
    if not accounts:
        if AccountService.get_all_accounts():
            st.info("Choose at least one account.")
        return
    multi = len(accounts) > 1
    names = {a.id: market.short_label(a) for a in accounts} if multi else None

    all_trades = [t for a in accounts for t in TradeService.get_trades(a.id)]
    if not all_trades:
        st.info("No trades yet. Sync them from the **📊 Dashboard** or **💼 Accounts → Sync Trades**.")
        return

    filters = render_trade_filters(all_trades)
    trades = []
    for a in accounts:
        trades += TradeService.filter_trades(
            account_id=a.id,
            date_from=filters["date_from"],
            date_to=filters["date_to"],
            min_profit=filters["min_profit"],
            max_profit=filters["max_profit"],
            status=filters["status"],
            direction=filters["direction"],
        )
    if filters["symbols"]:
        trades = [t for t in trades if t.symbol in filters["symbols"]]
    trades.sort(key=lambda t: t.close_time or t.open_time or datetime.min, reverse=True)

    st.caption(f"{len(trades)} of {len(all_trades)} positions"
               f"{f' across {len(accounts)} accounts' if multi else ''} · times are MT5 server time")
    st.divider()

    if multi:
        render_account_comparison(trades, accounts, names)
    else:
        render_trade_statistics(trades, accounts[0].currency or "")
    st.divider()
    render_symbol_breakdown(trades, names)

    st.subheader("Trade details")
    if trades:
        df = format_trade_dataframe(trades, names)
        st.dataframe(df, hide_index=True, width="stretch", column_config=TRADE_COLUMNS)
        label = "multi" if multi else accounts[0].account_number
        st.download_button(
            label="📥 Download as CSV",
            data=df.to_csv(index=False),
            file_name=f"trades_{label}_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
        )
    else:
        st.info("No trades match the selected filters.")


if __name__ == "__main__":
    main()
