"""
Performance Dashboard - statistics computed on closed positions (net of costs)
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.account_service import AccountService
from services.trade_service import TradeService
from ui.components import viz

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def trades_frame(trades) -> pd.DataFrame:
    """Closed trades as a DataFrame, in close-time order"""
    rows = [
        {
            "ticket": t.ticket,
            "symbol": t.symbol,
            "direction": t.direction,
            "open_time": t.open_time,
            "close_time": t.close_time,
            "volume": t.volume,
            "net": t.net_profit,
        }
        for t in trades if t.is_closed and t.close_time
    ]
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("close_time").reset_index(drop=True)
        df["cum"] = df["net"].cumsum()
        df["peak"] = df["cum"].cummax().clip(lower=0)
        df["drawdown"] = df["cum"] - df["peak"]
    return df


def _pf(value) -> str:
    return "∞" if value == float("inf") else f"{value:.2f}"


def _duration(seconds: float) -> str:
    if not seconds:
        return "-"
    minutes = seconds / 60
    if minutes < 60:
        return f"{minutes:.0f} min"
    hours = minutes / 60
    return f"{hours:.1f} h" if hours < 48 else f"{hours / 24:.1f} d"


def sync_account(account) -> None:
    creds = AccountService.get_credentials(account.id)
    if not creds:
        st.error("This account has no MT5 login on record. Re-add it from Accounts → Quick Connect.")
        return
    with st.spinner("Syncing trades and balance from MT5..."):
        new = TradeService.sync_trades(account.id, creds["login"], creds["password"], creds["server"],
                                       days_back=3650)
        AccountService.refresh_balance(account.id)
    st.toast(f"Synced: {new} new trade(s)", icon="✅")


def render_kpis(stats, account) -> None:
    currency = account.currency or ""
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Net P/L", viz.signed_money(stats["total_profit"], currency),
              help="Closed trades, after commission and swap")
    c2.metric("Win rate", f"{stats['win_rate']:.1f}%",
              help=f"{stats['winning_trades']} wins · {stats['losing_trades']} losses · "
                   f"{stats['breakeven_trades']} breakeven")
    c3.metric("Profit factor", _pf(stats["profit_factor"]), help="Gross profit ÷ gross loss")
    c4.metric("Expectancy", viz.signed_money(stats["avg_profit"], currency), help="Average net result per trade")
    c5.metric("Max drawdown", viz.money(-stats["max_drawdown"], currency),
              help="Largest peak-to-trough fall of the closed P/L curve")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Balance", viz.money(account.balance, currency))
    c2.metric("Equity", viz.money(account.equity, currency))
    c3.metric("Open positions", stats["open_trades"],
              help=f"Floating P/L {viz.signed_money(stats['floating_profit'], currency)}")
    c4.metric("Closed trades", stats["total_trades"], help=f"{stats['total_volume']:.2f} lots traded")
    c5.metric("Avg hold", _duration(stats["avg_duration_seconds"]))


def chart_equity(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=df["close_time"], y=df["cum"], mode="lines", name="Cumulative P/L",
        line=dict(color=viz.SERIES[0], width=2),
        customdata=df[["symbol", "net"]],
        hovertemplate="%{x|%Y-%m-%d %H:%M}<br>Cumulative %{y:,.2f}<br>"
                      "%{customdata[0]} %{customdata[1]:+,.2f}<extra></extra>",
    ))
    return viz.style(fig, height=320, title="Cumulative net P/L")


def chart_drawdown(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=df["close_time"], y=df["drawdown"], mode="lines", name="Drawdown",
        line=dict(color=viz.LOSS, width=2), fill="tozeroy", fillcolor="rgba(235,98,99,0.18)",
        hovertemplate="%{x|%Y-%m-%d %H:%M}<br>Drawdown %{y:,.2f}<extra></extra>",
    ))
    return viz.style(fig, height=180, title="Drawdown from peak")


def chart_bar(labels, values, title: str, horizontal: bool = False, height: int = 300) -> go.Figure:
    labels, values = list(labels), list(values)
    if horizontal:
        bar = go.Bar(y=labels, x=values, orientation="h", marker_color=viz.pnl_colors(values),
                     hovertemplate="%{y}: %{x:+,.2f}<extra></extra>")
    else:
        bar = go.Bar(x=labels, y=values, marker_color=viz.pnl_colors(values),
                     hovertemplate="%{x}: %{y:+,.2f}<extra></extra>")
    fig = go.Figure(bar)
    viz.style(fig, height=height, title=title)
    fig.update_layout(hovermode="closest")
    if horizontal:
        fig.update_xaxes(showgrid=True, gridcolor=viz.GRID, zeroline=True, zerolinecolor=viz.AXIS)
        fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def render_breakdowns(df: pd.DataFrame, stats) -> None:
    col1, col2 = st.columns(2)
    with col1:
        by_symbol = df.groupby("symbol")["net"].sum().sort_values(ascending=False)
        st.plotly_chart(chart_bar(by_symbol.index, by_symbol.values, "Net P/L by symbol", horizontal=True,
                                  height=max(220, 40 * len(by_symbol) + 60)), theme=None, width="stretch")
    with col2:
        sides = ["Long (BUY)", "Short (SELL)"]
        values = [stats["long_profit"], stats["short_profit"]]
        fig = chart_bar(sides, values, "Long vs short")
        fig.update_traces(text=[f"{stats['long_trades']} trades", f"{stats['short_trades']} trades"],
                          textposition="outside", textfont=dict(color=viz.INK_2))
        st.plotly_chart(fig, theme=None, width="stretch")

    col1, col2 = st.columns(2)
    with col1:
        by_day = df.groupby(df["close_time"].dt.dayofweek)["net"].sum().reindex(range(7), fill_value=0)
        st.plotly_chart(chart_bar([WEEKDAYS[d] for d in by_day.index], by_day.values,
                                  "Net P/L by weekday (close, server time)"), theme=None, width="stretch")
    with col2:
        by_hour = df.groupby(df["open_time"].dt.hour)["net"].sum().reindex(range(24), fill_value=0)
        fig = chart_bar([f"{h:02d}" for h in by_hour.index], by_hour.values,
                        "Net P/L by entry hour (server time)")
        st.plotly_chart(fig, theme=None, width="stretch")

    monthly = df.groupby(df["close_time"].dt.strftime("%Y-%m"))["net"].sum()
    st.plotly_chart(chart_bar(monthly.index, monthly.values, "Monthly net P/L", height=260),
                    theme=None, width="stretch")

    fig = go.Figure(go.Bar(
        x=list(range(1, len(df) + 1)), y=df["net"], marker_color=viz.pnl_colors(df["net"]),
        customdata=df[["symbol", "direction", "close_time"]],
        hovertemplate="#%{x} %{customdata[0]} %{customdata[1]}<br>%{customdata[2]|%Y-%m-%d %H:%M}"
                      "<br>%{y:+,.2f}<extra></extra>",
    ))
    viz.style(fig, height=260, title="Trade-by-trade net P/L")
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(title=dict(text="Trade # (by close time)", font=dict(color=viz.INK_2)))
    st.plotly_chart(fig, theme=None, width="stretch")


def render_details(stats, account) -> None:
    currency = account.currency or ""
    rows = [
        ("Gross profit", viz.money(stats["gross_profit"], currency)),
        ("Gross loss", viz.money(-stats["gross_loss"], currency)),
        ("Average win", viz.signed_money(stats["avg_win"], currency)),
        ("Average loss", viz.signed_money(stats["avg_loss"], currency)),
        ("Largest win", viz.signed_money(stats["largest_win"], currency)),
        ("Largest loss", viz.signed_money(stats["largest_loss"], currency)),
        ("Longest win streak", f"{stats['best_streak']} trades"),
        ("Longest loss streak", f"{stats['worst_streak']} trades"),
        ("Commission & fees", viz.signed_money(stats["total_commission"], currency)),
        ("Swap", viz.signed_money(stats["total_swap"], currency)),
    ]
    half = (len(rows) + 1) // 2
    col1, col2 = st.columns(2)
    col1.dataframe(pd.DataFrame(rows[:half], columns=["Metric", "Value"]), hide_index=True, width="stretch")
    col2.dataframe(pd.DataFrame(rows[half:], columns=["Metric", "Value"]), hide_index=True, width="stretch")


def main():
    """Performance Analytics Dashboard"""
    st.title("📊 Performance Analytics")

    accounts = AccountService.get_all_accounts()
    if not accounts:
        st.warning("⚠️ No accounts connected. Add one from 💼 Accounts → Quick Connect.")
        return

    account_options = {a.id: a for a in accounts}
    col_sel, col_sync = st.columns([4, 1], vertical_alignment="bottom")
    with col_sel:
        account_id = st.selectbox(
            "Account",
            options=list(account_options.keys()),
            format_func=lambda i: f"{account_options[i].account_number} · "
                                  f"{account_options[i].company or account_options[i].broker_id}"
                                  f"{' · ' + account_options[i].mode_label if account_options[i].mode_label else ''}",
            key="dashboard_account",
        )
    with col_sync:
        if st.button("🔄 Sync from MT5", width="stretch", help="Pull all trades and the latest balance"):
            sync_account(account_options[account_id])

    account = AccountService.get_account(account_id)
    trades = TradeService.get_trades(account.id)
    stats = TradeService.get_trade_stats(account.id, trades)

    if not trades:
        st.info("No trades in the journal for this account yet. Click **🔄 Sync from MT5** to import them.")
        return

    render_kpis(stats, account)
    st.divider()

    df = trades_frame(trades)
    if df.empty:
        st.info("No closed trades yet. Statistics appear once positions close.")
        return

    st.plotly_chart(chart_equity(df), theme=None, width="stretch")
    st.plotly_chart(chart_drawdown(df), theme=None, width="stretch")
    st.divider()
    render_breakdowns(df, stats)
    st.divider()
    st.subheader("Detailed metrics")
    render_details(stats, account)


if __name__ == "__main__":
    main()
