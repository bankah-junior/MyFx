"""
Performance Dashboard - statistics computed on closed positions (net of costs)
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.account_service import AccountService
from services.trade_service import TradeService
from ui.components import market, viz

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


def sync_accounts(accounts) -> None:
    for account in accounts:
        name = market.short_label(account)
        creds = AccountService.get_credentials(account.id)
        if not creds:
            st.error(f"{name} has no MT5 login on record. Re-add it from Accounts → Quick Connect.")
            continue
        with st.spinner(f"Syncing {name} from MT5..."):
            try:
                new = TradeService.sync_trades(account.id, creds["login"], creds["password"], creds["server"],
                                               days_back=3650)
                AccountService.refresh_balance(account.id)
                st.toast(f"{name}: {new} new trade(s)", icon="✅")
            except Exception as e:
                st.error(f"{name}: sync failed ({e})")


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
        line=dict(color=viz.LOSS, width=2), fill="tozeroy", fillcolor=viz.LOSS_FILL,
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


# =========================
# COMPARISON (several accounts)
# =========================
def comparison_rows(accounts):
    """Per-account stats and P/L frames, with % figures relative to money deposited"""
    rows = []
    for account in accounts:
        trades = TradeService.get_trades(account.id)
        stats = TradeService.get_trade_stats(account.id, trades)
        df = trades_frame(trades)
        deposits = account.balance - stats["total_profit"]  # money put in
        if not df.empty and deposits > 0:
            df["cum_pct"] = df["cum"] / deposits * 100
            df["dd_pct"] = df["drawdown"] / (deposits + df["peak"]) * 100
        rows.append({"account": account, "stats": stats, "df": df, "deposits": deposits})
    return rows


def _return_pct(r):
    return r["stats"]["total_profit"] / r["deposits"] * 100 if r["deposits"] > 0 else None


def _dd_pct(r):
    return float(r["df"]["dd_pct"].min()) if "dd_pct" in r["df"] and not r["df"].empty else None


def render_leaders(rows) -> None:
    """Which account leads on each headline metric"""
    scored = [r for r in rows if r["stats"]["total_trades"]]
    if len(scored) < 2:
        return

    def leader(col, label, fn, fmt, lowest=False):
        values = [(fn(r), r) for r in scored if fn(r) is not None]
        if values:
            value, r = (min if lowest else max)(values, key=lambda v: v[0])
            col.metric(label, market.short_label(r["account"]), fmt(value), delta_color="off")

    def pf(r):
        v = r["stats"]["profit_factor"]
        return 1e12 if v == float("inf") else v

    c1, c2, c3, c4 = st.columns(4)
    leader(c1, "Best return", _return_pct, lambda v: f"{v:+.1f}%")
    leader(c2, "Best win rate", lambda r: r["stats"]["win_rate"], lambda v: f"{v:.1f}%")
    leader(c3, "Best profit factor", pf, lambda v: "∞" if v >= 1e12 else f"{v:.2f}")
    leader(c4, "Smallest drawdown", _dd_pct, lambda v: f"{v:.1f}%")


def render_comparison_table(rows) -> None:
    table = []
    for r in rows:
        a, s = r["account"], r["stats"]
        table.append({
            "Account": market.short_label(a),
            "Type": a.mode_label or "",
            "Currency": a.currency or "",
            "Balance": a.balance,
            "Net P/L": s["total_profit"],
            "Return %": _return_pct(r),
            "Trades": s["total_trades"],
            "Win rate": s["win_rate"],
            "Profit factor": None if s["profit_factor"] == float("inf") else s["profit_factor"],
            "Expectancy": s["avg_profit"],
            "Avg win": s["avg_win"],
            "Avg loss": s["avg_loss"],
            "Max DD": -s["max_drawdown"],
            "Max DD %": _dd_pct(r),
            "Lots": s["total_volume"],
            "Avg hold": _duration(s["avg_duration_seconds"]),
            "Open": s["open_trades"],
        })
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch", column_config={
        "Balance": st.column_config.NumberColumn(format="%,.2f"),
        "Net P/L": st.column_config.NumberColumn(format="%+,.2f"),
        "Return %": st.column_config.NumberColumn(format="%+.1f%%", help="Net P/L ÷ money deposited"),
        "Win rate": st.column_config.ProgressColumn(format="%.1f%%", min_value=0, max_value=100),
        "Profit factor": st.column_config.NumberColumn(format="%.2f", help="Empty = no losing trades (∞)"),
        "Expectancy": st.column_config.NumberColumn(format="%+,.2f", help="Average net result per trade"),
        "Avg win": st.column_config.NumberColumn(format="%+,.2f"),
        "Avg loss": st.column_config.NumberColumn(format="%+,.2f"),
        "Max DD": st.column_config.NumberColumn(format="%,.2f"),
        "Max DD %": st.column_config.NumberColumn(format="%.1f%%", help="Largest fall from a peak, % of equity then"),
        "Lots": st.column_config.NumberColumn(format="%.2f"),
    })


def _grouped_bars(rows, title, series_fn, labels, horizontal=False, height=300) -> go.Figure:
    """One bar per account per category, coloured by account"""
    traces = []
    for r in rows:
        series = series_fn(r["df"]).reindex(labels, fill_value=0)
        name = market.short_label(r["account"])
        common = dict(name=name, marker_color=market.account_color(r["account"].id))
        if horizontal:
            traces.append(go.Bar(y=labels, x=list(series.values), orientation="h",
                                 hovertemplate=f"{name} · %{{y}}: %{{x:+,.2f}}<extra></extra>", **common))
        else:
            traces.append(go.Bar(x=labels, y=list(series.values),
                                 hovertemplate=f"{name} · %{{x}}: %{{y:+,.2f}}<extra></extra>", **common))
    fig = go.Figure(traces)
    viz.style(fig, height=height, title=title, legend=True)
    fig.update_layout(barmode="group", hovermode="closest", bargroupgap=0.08)
    if horizontal:
        fig.update_xaxes(showgrid=True, gridcolor=viz.GRID, zeroline=True, zerolinecolor=viz.AXIS)
        fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def render_comparison_charts(rows, percent: bool) -> None:
    rows = [r for r in rows if not r["df"].empty]
    if not rows:
        st.info("None of the selected accounts has closed trades yet.")
        return

    def lines(col, title, suffix, height):
        fig = go.Figure()
        for r in rows:
            if col not in r["df"]:
                continue
            name = market.short_label(r["account"])
            fig.add_trace(go.Scatter(
                x=r["df"]["close_time"], y=r["df"][col], mode="lines", name=name,
                line=dict(color=market.account_color(r["account"].id), width=2),
                hovertemplate=f"{name} %{{y:+,.2f}}{suffix}<extra></extra>",
            ))
        viz.style(fig, height=height, title=title, legend=True)
        if suffix:
            fig.update_yaxes(ticksuffix=suffix)
        st.plotly_chart(fig, theme=None, width="stretch")

    if percent:
        lines("cum_pct", "Cumulative return (% of deposits)", "%", 340)
        lines("dd_pct", "Drawdown from peak (%)", "%", 220)
    else:
        lines("cum", "Cumulative net P/L", "", 340)
        lines("drawdown", "Drawdown from peak", "", 220)

    months = sorted({m for r in rows for m in r["df"]["close_time"].dt.strftime("%Y-%m")})
    st.plotly_chart(_grouped_bars(rows, "Monthly net P/L",
                                  lambda d: d.groupby(d["close_time"].dt.strftime("%Y-%m"))["net"].sum(), months),
                    theme=None, width="stretch")

    c1, c2 = st.columns(2)
    with c1:
        symbols = sorted({s for r in rows for s in r["df"]["symbol"]})
        st.plotly_chart(_grouped_bars(rows, "Net P/L by symbol", lambda d: d.groupby("symbol")["net"].sum(), symbols,
                                      horizontal=True, height=max(260, 26 * len(symbols) * len(rows) + 80)),
                        theme=None, width="stretch")
    with c2:
        st.plotly_chart(_grouped_bars(rows, "Long vs short", lambda d: d.groupby("direction")["net"].sum(),
                                      ["BUY", "SELL"]), theme=None, width="stretch")

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(_grouped_bars(
            rows, "Net P/L by weekday (close)",
            lambda d: d.groupby(d["close_time"].dt.dayofweek)["net"].sum().rename(index=lambda i: WEEKDAYS[i]),
            WEEKDAYS[:5]), theme=None, width="stretch")
    with c2:
        st.plotly_chart(_grouped_bars(
            rows, "Net P/L by entry hour", lambda d: d.groupby(d["open_time"].dt.strftime("%H"))["net"].sum(),
            [f"{h:02d}" for h in range(24)]), theme=None, width="stretch")


def render_comparison(accounts) -> None:
    rows = comparison_rows(accounts)
    render_leaders(rows)
    st.subheader("Side by side")
    render_comparison_table(rows)
    st.divider()

    currencies = {r["account"].currency for r in rows}
    scale = st.segmented_control(
        "Scale", ["% of deposits", "Money"], default="% of deposits", key="dash_compare_scale",
        help="Percent puts accounts of different sizes (or currencies) on the same footing",
    ) or "% of deposits"
    if scale == "Money" and len(currencies) > 1:
        st.warning("These accounts use different currencies, so money amounts aren't directly comparable.")
    render_comparison_charts(rows, percent=scale != "Money")


def main():
    """Performance Analytics Dashboard"""
    st.title("📊 Performance Analytics")

    col_sel, col_sync = st.columns([4, 1], vertical_alignment="bottom")
    with col_sel:
        accounts = market.accounts_picker("dashboard_accounts")
    if not accounts:
        if AccountService.get_all_accounts():
            st.info("Choose at least one account.")
        return
    with col_sync:
        if st.button("🔄 Sync from MT5", width="stretch",
                     help="Pull all trades and the latest balance for the selected accounts"):
            sync_accounts(accounts)

    if len(accounts) > 1:
        render_comparison([AccountService.get_account(a.id) for a in accounts])
        return

    account = AccountService.get_account(accounts[0].id)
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
