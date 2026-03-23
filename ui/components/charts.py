"""
Chart visualization component - Candlestick charts with indicators
"""
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from typing import Optional, Dict, Any, List
from services.indicator_service import IndicatorService

class ChartBuilder:
    """Build candlestick charts with technical indicators"""
    
    @staticmethod
    def create_candlestick_chart(df: pd.DataFrame, 
                                 symbol: str = "Symbol",
                                 height: int = 600,
                                 width: int = 1200) -> go.Figure:
        """
        Create a candlestick chart
        
        Args:
            df: DataFrame with columns: time, open, high, low, close, volume
            symbol: Symbol name for title
            height: Chart height
            width: Chart width
        
        Returns:
            Plotly figure
        """
        if df.empty or len(df) < 1:
            return go.Figure().add_annotation(text="No data available")
        
        fig = go.Figure(data=[go.Candlestick(
            x=df['time'],
            open=df['open'],
            high=df['high'],
            low=df['low'],
            close=df['close'],
            name=symbol
        )])
        
        fig.update_layout(
            title=f"{symbol} - Candlestick Chart",
            yaxis_title="Price",
            xaxis_title="Time",
            template="plotly_dark",
            height=height,
            width=width,
            xaxis_rangeslider_visible=False,
            hovermode='x unified'
        )
        
        return fig
    
    @staticmethod
    def add_sma(fig: go.Figure, df: pd.DataFrame, period: int = 20,
                color: str = "orange") -> go.Figure:
        """Add SMA to existing chart"""
        sma = IndicatorService.calculate_sma(df['close'], period)
        
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=sma,
            mode='lines',
            name=f"SMA {period}",
            line=dict(color=color, width=2),
            hovertemplate='<b>SMA %{fullData.name}</b><br>%{x}<br>%{y:.5f}<extra></extra>'
        ))
        
        return fig
    
    @staticmethod
    def add_ema(fig: go.Figure, df: pd.DataFrame, period: int = 12,
                color: str = "blue") -> go.Figure:
        """Add EMA to existing chart"""
        ema = IndicatorService.calculate_ema(df['close'], period)
        
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=ema,
            mode='lines',
            name=f"EMA {period}",
            line=dict(color=color, width=2, dash='dash'),
            hovertemplate='<b>EMA %{fullData.name}</b><br>%{x}<br>%{y:.5f}<extra></extra>'
        ))
        
        return fig
    
    @staticmethod
    def add_bollinger_bands(fig: go.Figure, df: pd.DataFrame, period: int = 20,
                           std_dev: float = 2.0, color: str = "gray") -> go.Figure:
        """Add Bollinger Bands to existing chart"""
        upper, middle, lower = IndicatorService.calculate_bollinger_bands(
            df['close'], period, std_dev
        )
        
        # Upper band
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=upper,
            mode='lines',
            name=f"BB Upper {period}",
            line=dict(color=color, width=1, dash='dot'),
            showlegend=True,
            hovertemplate='<b>BB Upper</b><br>%{x}<br>%{y:.5f}<extra></extra>'
        ))
        
        # Middle band (SMA)
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=middle,
            mode='lines',
            name=f"BB Middle {period}",
            line=dict(color=color, width=1),
            showlegend=True,
            hovertemplate='<b>BB Middle</b><br>%{x}<br>%{y:.5f}<extra></extra>'
        ))
        
        # Lower band with fill
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=lower,
            mode='lines',
            name=f"BB Lower {period}",
            line=dict(color=color, width=1, dash='dot'),
            showlegend=True,
            fill='tonexty',
            fillcolor='rgba(128, 128, 128, 0.1)',
            hovertemplate='<b>BB Lower</b><br>%{x}<br>%{y:.5f}<extra></extra>'
        ))
        
        return fig
    
    @staticmethod
    def create_rsi_chart(df: pd.DataFrame, period: int = 14,
                        height: int = 300, width: int = 1200) -> go.Figure:
        """
        Create RSI indicator chart
        
        Args:
            df: OHLC DataFrame
            period: RSI period
            height: Chart height
            width: Chart width
        
        Returns:
            Plotly figure
        """
        rsi = IndicatorService.calculate_rsi(df['close'], period)
        
        fig = go.Figure()
        
        # RSI line
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=rsi,
            mode='lines',
            name=f"RSI {period}",
            line=dict(color='purple', width=2),
            hovertemplate='<b>RSI</b><br>%{x}<br>%{y:.2f}<extra></extra>'
        ))
        
        # Overbought line (70)
        fig.add_hline(y=70, line_dash="dash", line_color="red",
                     annotation_text="Overbought (70)")
        
        # Oversold line (30)
        fig.add_hline(y=30, line_dash="dash", line_color="green",
                     annotation_text="Oversold (30)")
        
        # Middle line (50)
        fig.add_hline(y=50, line_dash="dot", line_color="gray", opacity=0.5)
        
        fig.update_layout(
            title=f"RSI {period}",
            yaxis_title="RSI",
            xaxis_title="Time",
            template="plotly_dark",
            height=height,
            width=width,
            hovermode='x unified',
            yaxis=dict(range=[0, 100])
        )
        
        return fig
    
    @staticmethod
    def create_macd_chart(df: pd.DataFrame, fast: int = 12, slow: int = 26,
                         signal: int = 9, height: int = 300, width: int = 1200) -> go.Figure:
        """
        Create MACD indicator chart
        
        Args:
            df: OHLC DataFrame
            fast: Fast EMA period
            slow: Slow EMA period
            signal: Signal line period
            height: Chart height
            width: Chart width
        
        Returns:
            Plotly figure
        """
        macd, signal_line, histogram = IndicatorService.calculate_macd(
            df['close'], fast, slow, signal
        )
        
        fig = go.Figure()
        
        # MACD line
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=macd,
            mode='lines',
            name='MACD',
            line=dict(color='blue', width=2),
            hovertemplate='<b>MACD</b><br>%{x}<br>%{y:.6f}<extra></extra>'
        ))
        
        # Signal line
        fig.add_trace(go.Scatter(
            x=df['time'],
            y=signal_line,
            mode='lines',
            name='Signal',
            line=dict(color='red', width=2),
            hovertemplate='<b>Signal</b><br>%{x}<br>%{y:.6f}<extra></extra>'
        ))
        
        # Histogram
        colors = ['green' if h >= 0 else 'red' for h in histogram]
        fig.add_trace(go.Bar(
            x=df['time'],
            y=histogram,
            name='Histogram',
            marker_color=colors,
            opacity=0.3,
            hovertemplate='<b>Histogram</b><br>%{x}<br>%{y:.6f}<extra></extra>'
        ))
        
        # Zero line
        fig.add_hline(y=0, line_dash="dash", line_color="gray", opacity=0.5)
        
        fig.update_layout(
            title=f"MACD ({fast}, {slow}, {signal})",
            yaxis_title="MACD",
            xaxis_title="Time",
            template="plotly_dark",
            height=height,
            width=width,
            hovermode='x unified'
        )
        
        return fig
    
    @staticmethod
    def create_volume_chart(df: pd.DataFrame, height: int = 200, 
                           width: int = 1200) -> go.Figure:
        """
        Create volume chart
        
        Args:
            df: OHLC DataFrame
            height: Chart height
            width: Chart width
        
        Returns:
            Plotly figure
        """
        # Color bars based on price direction
        colors = ['green' if df['close'].iloc[i] >= df['open'].iloc[i] else 'red' 
                 for i in range(len(df))]
        
        fig = go.Figure()
        
        fig.add_trace(go.Bar(
            x=df['time'],
            y=df['volume'],
            name='Volume',
            marker_color=colors,
            hovertemplate='<b>Volume</b><br>%{x}<br>%{y:.0f}<extra></extra>'
        ))
        
        fig.update_layout(
            title="Volume",
            yaxis_title="Volume",
            xaxis_title="Time",
            template="plotly_dark",
            height=height,
            width=width,
            hovermode='x unified',
            showlegend=False
        )
        
        return fig
    
    @staticmethod
    def create_multi_panel_chart(df: pd.DataFrame, symbol: str = "Symbol",
                                 indicators: Optional[List[str]] = None) -> Dict[str, go.Figure]:
        """
        Create multiple chart panels
        
        Args:
            df: OHLC DataFrame
            symbol: Symbol name
            indicators: List of indicators to include (sma, ema, bb, rsi, macd, volume)
        
        Returns:
            Dictionary of figures with keys: candlestick, rsi, macd, volume
        """
        if indicators is None:
            indicators = ['sma', 'ema', 'bb', 'rsi', 'macd', 'volume']
        
        charts = {}
        
        # Main candlestick chart with moving averages
        candlestick = ChartBuilder.create_candlestick_chart(df, symbol)
        
        if 'sma' in indicators:
            candlestick = ChartBuilder.add_sma(candlestick, df, 20, 'orange')
        
        if 'ema' in indicators:
            candlestick = ChartBuilder.add_ema(candlestick, df, 12, 'cyan')
        
        if 'bb' in indicators:
            candlestick = ChartBuilder.add_bollinger_bands(candlestick, df, 20, 2.0)
        
        charts['candlestick'] = candlestick
        
        # RSI chart
        if 'rsi' in indicators:
            charts['rsi'] = ChartBuilder.create_rsi_chart(df, 14)
        
        # MACD chart
        if 'macd' in indicators:
            charts['macd'] = ChartBuilder.create_macd_chart(df)
        
        # Volume chart
        if 'volume' in indicators:
            charts['volume'] = ChartBuilder.create_volume_chart(df)
        
        return charts
