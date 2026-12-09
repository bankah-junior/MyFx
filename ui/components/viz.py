"""
Shared chart styling for the app (dark surface).

Colors follow the data-viz reference palette, dark-mode steps:
- categorical slots in fixed order (never cycled)
- P/L polarity uses the diverging pair: blue = profit, red = loss
- recessive grid and axes, one y-axis per chart, hover on every chart
"""
from typing import Iterable, List

import plotly.graph_objects as go

# Categorical slots (dark mode), fixed order
SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]

PROFIT = "#338ced"     # diverging pole: gain
LOSS = "#eb6263"       # diverging pole: loss
NEUTRAL = "#383838"    # diverging midpoint

CANDLE_UP = "#00a888"
CANDLE_DOWN = "#eb6263"

INK = "#efefef"
INK_2 = "#9c9c9c"
GRID = "#303030"
AXIS = "#474747"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'


def style(fig: go.Figure, height: int = 320, title: str = "", legend: bool = False) -> go.Figure:
    """Apply the shared dark chart chrome"""
    fig.update_layout(
        height=height,
        title=dict(text=title, font=dict(size=14, color=INK), x=0, xanchor="left") if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=INK_2, size=12),
        margin=dict(l=8, r=8, t=36 if title else 8, b=8),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#191919", bordercolor=AXIS, font=dict(color=INK, family=FONT)),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color=INK_2)),
        bargap=0.25,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, tickcolor=AXIS, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, gridwidth=1, linecolor=AXIS, zeroline=True,
                     zerolinecolor=AXIS, zerolinewidth=1)
    return fig


def pnl_colors(values: Iterable[float]) -> List[str]:
    """Diverging pole per value: profit blue, loss red"""
    return [PROFIT if v >= 0 else LOSS for v in values]


def money(value: float, currency: str = "") -> str:
    sign = "-" if value < 0 else ""
    text = f"{sign}{abs(value):,.2f}"
    return f"{text} {currency}".strip()


def signed_money(value: float, currency: str = "") -> str:
    sign = "+" if value > 0 else "-" if value < 0 else ""
    return f"{sign}{abs(value):,.2f} {currency}".strip()
