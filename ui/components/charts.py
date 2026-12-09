"""
Chart builder - one figure with price + indicator panels on a shared time axis.

Bars are plotted on a category axis so weekends and session gaps don't leave
holes; zoom/pan/hover stay in sync across every panel.
"""
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from services.indicator_service import INDICATORS, IndicatorService
from ui.components import viz

Spec = Tuple[str, Dict[str, Any]]  # (indicator key, params)



def _x(df: pd.DataFrame) -> List[str]:
    fmt = "%Y-%m-%d" if len(df) > 1 and (df["time"].iloc[1] - df["time"].iloc[0]) >= pd.Timedelta(days=1) \
        else "%Y-%m-%d %H:%M"
    return df["time"].dt.strftime(fmt).tolist()


def _line(x, y, name, color, width=1.5, dash=None, fmt=".5f", showlegend=True, **kw):
    return go.Scatter(x=x, y=y, mode="lines", name=name, line=dict(color=color, width=width, dash=dash),
                      hovertemplate=f"{name} %{{y:{fmt}}}<extra></extra>", showlegend=showlegend, **kw)


def _add_overlay(fig, df, x, key, params, color, fmt):
    values = IndicatorService.compute(df, key, **params)
    name = INDICATORS[key].name

    if key in ("sma", "ema"):
        col = values.columns[0]
        fig.add_trace(_line(x, values[col], col, color, 2, fmt=fmt), row=1, col=1)

    elif key in ("bb", "keltner", "donchian"):
        upper, middle, lower = values.columns
        fig.add_trace(_line(x, values[upper], upper, color, 1, "dot", fmt), row=1, col=1)
        fig.add_trace(_line(x, values[lower], lower, color, 1, "dot", fmt, showlegend=False,
                            fill="tonexty", fillcolor=viz.BAND_FILL), row=1, col=1)
        fig.add_trace(_line(x, values[middle], middle, color, 1, fmt=fmt, showlegend=False), row=1, col=1)

    elif key == "psar":
        above = values["PSAR"] > df["close"]
        for mask, colour, label in ((~above, viz.PROFIT, "SAR below"), (above, viz.LOSS, "SAR above")):
            fig.add_trace(go.Scatter(
                x=x, y=values["PSAR"].where(mask), mode="markers", name=label,
                marker=dict(color=colour, size=4), hovertemplate=f"PSAR %{{y:{fmt}}}<extra></extra>",
            ), row=1, col=1)

    elif key == "supertrend":
        up = values["Supertrend dir"] > 0
        for mask, colour, label in ((up, viz.CANDLE_UP, "Supertrend up"), (~up, viz.CANDLE_DOWN, "Supertrend down")):
            fig.add_trace(_line(x, values["Supertrend"].where(mask), label, colour, 2, fmt=fmt,
                                connectgaps=False), row=1, col=1)

    elif key == "ichimoku":
        fig.add_trace(_line(x, values["Tenkan"], "Tenkan", viz.SERIES[0], 1.5, fmt=fmt), row=1, col=1)
        fig.add_trace(_line(x, values["Kijun"], "Kijun", viz.SERIES[1], 1.5, fmt=fmt), row=1, col=1)
        fig.add_trace(_line(x, values["Senkou A"], "Senkou A", viz.CANDLE_UP, 1, fmt=fmt), row=1, col=1)
        fig.add_trace(_line(x, values["Senkou B"], "Cloud", viz.CANDLE_DOWN, 1, fmt=fmt,
                            fill="tonexty", fillcolor=viz.CLOUD_FILL), row=1, col=1)
    else:
        for i, col in enumerate(values.columns):
            fig.add_trace(_line(x, values[col], col, viz.SERIES[i % len(viz.SERIES)], fmt=fmt), row=1, col=1)
    return name


def _add_panel(fig, df, x, key, params, row):
    values = IndicatorService.compute(df, key, **params)
    ind = INDICATORS[key]

    if key == "macd":
        colors = viz.pnl_colors(values["Histogram"].fillna(0))
        fig.add_trace(go.Bar(x=x, y=values["Histogram"], name="Histogram", marker_color=colors, opacity=0.6,
                             hovertemplate="Hist %{y:.5f}<extra></extra>", showlegend=False), row=row, col=1)
        fig.add_trace(_line(x, values["MACD"], "MACD", viz.SERIES[0], fmt=".5f", showlegend=False), row=row, col=1)
        fig.add_trace(_line(x, values["Signal"], "Signal", viz.SERIES[1], fmt=".5f", showlegend=False),
                      row=row, col=1)
    elif key == "volume":
        up = df["close"] >= df["open"]
        fig.add_trace(go.Bar(x=x, y=values["Volume"], name="Volume", showlegend=False,
                             marker_color=np.where(up, viz.CANDLE_UP, viz.CANDLE_DOWN), opacity=0.7,
                             hovertemplate="Volume %{y:,.0f}<extra></extra>"), row=row, col=1)
    elif key == "adx":
        fig.add_trace(_line(x, values["ADX"], "ADX", viz.INK, 2, fmt=".1f", showlegend=False), row=row, col=1)
        fig.add_trace(_line(x, values["+DI"], "+DI", viz.PROFIT, fmt=".1f", showlegend=False), row=row, col=1)
        fig.add_trace(_line(x, values["-DI"], "-DI", viz.LOSS, fmt=".1f", showlegend=False), row=row, col=1)
    else:
        fmt = ",.0f" if key == "obv" else ".5f" if key == "atr" else ".2f"
        for i, col in enumerate(values.columns):
            fig.add_trace(_line(x, values[col], col, viz.SERIES[i % len(viz.SERIES)], 1.5 if i else 2,
                                fmt=fmt, showlegend=False), row=row, col=1)

    for level in ind.levels:
        fig.add_hline(y=level, line=dict(color=viz.AXIS, width=1, dash="dot"), row=row, col=1)

    if key in ("rsi", "stoch", "mfi"):
        fig.update_yaxes(range=[0, 100], row=row, col=1)
    elif key == "willr":
        fig.update_yaxes(range=[-100, 0], row=row, col=1)


def _add_trades(fig, df, x, trades, fmt, names=None):
    """Mark journal entries/exits that fall inside the chart window"""
    def who(t):
        return f"{names.get(t.account_id, '')} " if names else ""

    if not trades:
        return
    times = df["time"].to_numpy()
    start, end = df["time"].iloc[0], df["time"].iloc[-1]

    def bar_index(t):
        i = int(np.searchsorted(times, np.datetime64(t), side="right")) - 1
        return x[i] if 0 <= i < len(x) else None

    bar = df["time"].iloc[-1] - df["time"].iloc[-2] if len(df) > 1 else pd.Timedelta(0)
    entries = {"BUY": ([], [], []), "SELL": ([], [], [])}
    exits = ([], [], [])
    for t in trades:
        if t.open_time and start <= t.open_time <= end + bar:
            xs, ys, txt = entries[t.direction]
            xs.append(bar_index(t.open_time)); ys.append(t.open_price)
            txt.append(f"{who(t)}#{t.ticket} {t.direction} {t.volume} @ {format(t.open_price, fmt)}")
        if t.is_closed and t.close_time and start <= t.close_time <= end + bar:
            exits[0].append(bar_index(t.close_time)); exits[1].append(t.close_price)
            exits[2].append(f"{who(t)}#{t.ticket} closed {t.net_profit:+,.2f}")

    for side, symbol, colour in (("BUY", "triangle-up", viz.PROFIT), ("SELL", "triangle-down", viz.LOSS)):
        xs, ys, txt = entries[side]
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=f"My {side.lower()}s",
                                     marker=dict(symbol=symbol, size=11, color=colour,
                                                 line=dict(color=viz.SURFACE, width=2)),
                                     text=txt, hovertemplate="%{text}<extra></extra>"), row=1, col=1)
    if exits[0]:
        fig.add_trace(go.Scatter(x=exits[0], y=exits[1], mode="markers", name="My exits",
                                 marker=dict(symbol="x", size=9, color=viz.INK, line=dict(width=1)),
                                 text=exits[2], hovertemplate="%{text}<extra></extra>"), row=1, col=1)


def build_analysis_chart(df: pd.DataFrame, symbol: str, overlays: List[Spec], panels: List[Spec],
                         digits: int = 5, trades=None, height: int = 560, names=None) -> go.Figure:
    """Price chart with overlays, plus one synced panel per oscillator"""
    fmt = f".{digits}f"
    rows = 1 + len(panels)
    price_share = 0.55 if panels else 1.0
    panel_share = (1 - price_share) / len(panels) if panels else 0
    titles = [f"{symbol}"] + [INDICATORS[k].name for k, _ in panels]

    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03,
                        row_heights=[price_share] + [panel_share] * len(panels), subplot_titles=titles)
    x = _x(df)

    fig.add_trace(go.Candlestick(
        x=x, open=df["open"], high=df["high"], low=df["low"], close=df["close"], name=symbol,
        increasing=dict(line=dict(color=viz.CANDLE_UP, width=1), fillcolor=viz.CANDLE_UP),
        decreasing=dict(line=dict(color=viz.CANDLE_DOWN, width=1), fillcolor=viz.CANDLE_DOWN),
        showlegend=False,
    ), row=1, col=1)

    line_slot = 0
    for key, params in overlays:
        colour = viz.SERIES[line_slot % len(viz.SERIES)] if key in ("sma", "ema") else viz.INK_2
        if key in ("sma", "ema"):
            line_slot += 1
        _add_overlay(fig, df, x, key, params, colour, fmt)

    _add_trades(fig, df, x, trades, fmt, names)

    for i, (key, params) in enumerate(panels, start=2):
        _add_panel(fig, df, x, key, params, i)

    viz.style(fig, height=height + 140 * len(panels), legend=True)
    fig.update_layout(xaxis_rangeslider_visible=False, hovermode="x unified",
                      margin=dict(l=8, r=72, t=56, b=8))
    fig.update_xaxes(type="category", nticks=8, showgrid=False, showspikes=True, spikemode="across",
                     spikecolor=viz.AXIS, spikethickness=1)
    fig.update_yaxes(side="right")
    for annotation in fig.layout.annotations:
        annotation.update(font=dict(size=12, color=viz.INK_2), x=0, xanchor="left")
    return fig
