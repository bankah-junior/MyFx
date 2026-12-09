"""
Shared chart styling, matched to Streamlit's light or dark theme.

Colors follow the data-viz reference palette, which defines a light and a
dark step of the same hues:
- categorical slots in fixed order (never cycled)
- P/L polarity uses the diverging pair: blue = profit, red = loss
- recessive grid and axes, one y-axis per chart, hover on every chart

Color names (viz.INK, viz.SERIES, ...) resolve on every access to the theme
the browser is showing, so charts follow the user's theme switch.
"""
from typing import Iterable, List

import plotly.graph_objects as go

FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

_PALETTES = {
    "light": {
        "SERIES": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
        "PROFIT": "#257de0",
        "LOSS": "#ec4647",
        "NEUTRAL": "#efefef",
        "CANDLE_UP": "#00b894",
        "CANDLE_DOWN": "#ec4647",
        "SURFACE": "#ffffff",
        "INK": "#191919",
        "INK_2": "#666666",
        "GRID": "#e7e7e7",
        "AXIS": "#c2c2c2",
        "BAND_FILL": "rgba(102,102,102,0.08)",
        "CLOUD_FILL": "rgba(102,102,102,0.12)",
        "LOSS_FILL": "rgba(236,70,71,0.14)",
    },
    "dark": {
        "SERIES": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
        "PROFIT": "#338ced",
        "LOSS": "#eb6263",
        "NEUTRAL": "#383838",
        "CANDLE_UP": "#00a888",
        "CANDLE_DOWN": "#eb6263",
        "SURFACE": "#191919",
        "INK": "#efefef",
        "INK_2": "#9c9c9c",
        "GRID": "#303030",
        "AXIS": "#474747",
        "BAND_FILL": "rgba(156,156,156,0.08)",
        "CLOUD_FILL": "rgba(156,156,156,0.12)",
        "LOSS_FILL": "rgba(235,98,99,0.18)",
    },
}


def theme() -> str:
    """'light' or 'dark': the theme the browser is showing (light until it reports)"""
    try:
        import streamlit as st
        kind = getattr(st.context.theme, "type", None)
    except Exception:
        kind = None
    return kind if kind in _PALETTES else "light"


def colors() -> dict:
    return _PALETTES[theme()]


def __getattr__(name: str):
    """viz.INK, viz.SERIES, ... resolve to the current theme's value"""
    palette = colors()
    if name in palette:
        return palette[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def style(fig: go.Figure, height: int = 320, title: str = "", legend: bool = False) -> go.Figure:
    """Apply the shared chart chrome for the current theme"""
    c = colors()
    # Title sits at the very top; a legend goes on its own line between title and plot
    top = (36 if title else 8) + (28 if legend else 0)
    fig.update_layout(
        height=height,
        title=dict(text=title, font=dict(size=14, color=c["INK"]), x=0, xanchor="left",
                   y=1, yref="container", yanchor="top", pad=dict(t=8)) if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=c["INK_2"], size=12),
        margin=dict(l=8, r=8, t=top, b=8),
        hovermode="x unified",
        hoverlabel=dict(bgcolor=c["SURFACE"], bordercolor=c["AXIS"], font=dict(color=c["INK"], family=FONT)),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color=c["INK_2"])),
        bargap=0.25,
    )
    fig.update_xaxes(showgrid=False, linecolor=c["AXIS"], tickcolor=c["AXIS"], zeroline=False, automargin=True,
                     tickfont=dict(color=c["INK_2"]))
    fig.update_yaxes(automargin=True, gridcolor=c["GRID"], gridwidth=1, linecolor=c["AXIS"], zeroline=True,
                     zerolinecolor=c["AXIS"], zerolinewidth=1, tickfont=dict(color=c["INK_2"]))
    return fig


def pnl_colors(values: Iterable[float]) -> List[str]:
    """Diverging pole per value: profit blue, loss red"""
    c = colors()
    return [c["PROFIT"] if v >= 0 else c["LOSS"] for v in values]


def money(value: float, currency: str = "") -> str:
    sign = "-" if value < 0 else ""
    text = f"{sign}{abs(value):,.2f}"
    return f"{text} {currency}".strip()


def signed_money(value: float, currency: str = "") -> str:
    sign = "+" if value > 0 else "-" if value < 0 else ""
    return f"{sign}{abs(value):,.2f} {currency}".strip()
