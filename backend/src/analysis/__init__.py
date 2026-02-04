"""Analysis engine - The Stockfish of Trading.

This module provides comprehensive market analysis tools:

- **Fibonacci Analysis**: Pivot detection, retracements, extensions, confluence zones
- **Elliott Wave Analysis**: Wave counting, validation, projections
- **Technical Indicators**: SMA, EMA, RSI, MACD, Bollinger Bands, ATR, and more
- **Options Analysis**: Black-Scholes pricing, Greeks, IV analysis, probability metrics

Example usage:
    from src.analysis import FibonacciAnalyzer, ElliottWaveAnalyzer, TechnicalIndicators, OptionsAnalyzer

    # Fibonacci
    fib = FibonacciAnalyzer()
    pivots = fib.find_pivots(prices, sensitivity=5)
    levels = fib.retracements(high=100, low=80)

    # Elliott Wave
    ew = ElliottWaveAnalyzer()
    wave_count = ew.count_waves(prices)
    projections = ew.project_wave(wave_count)

    # Technical Indicators
    rsi = TechnicalIndicators.rsi(closes, period=14)
    macd = TechnicalIndicators.macd(closes)
    bb = TechnicalIndicators.bollinger_bands(closes)

    # Options
    opt = OptionsAnalyzer()
    analysis = opt.analyze_option(spot=150, strike=160, expiry=expiry_date, volatility=0.25, is_call=True)
"""

# Data Models
from .models import (
    # Enums
    PivotType,
    WaveDegree,
    WaveType,
    WaveLabel,
    Timeframe,
    TrendDirection,
    # Market Data
    OHLCV,
    Quote,
    # Fibonacci
    Pivot,
    FibLevel,
    ConfluenceZone,
    # Elliott Wave
    Wave,
    WaveCount,
    WaveProjection,
    # Technical Indicators
    MovingAverageResult,
    RSIResult,
    MACDResult,
    BollingerBandsResult,
    ATRResult,
    # Options
    OptionContract,
    Greeks,
    OptionAnalysis,
    IVAnalysis,
)

# Analyzers
from .fibonacci import FibonacciAnalyzer, RETRACEMENT_RATIOS, EXTENSION_RATIOS
from .elliott_wave import ElliottWaveAnalyzer
from .indicators import TechnicalIndicators
from .options import OptionsAnalyzer

__all__ = [
    # Enums
    "PivotType",
    "WaveDegree",
    "WaveType",
    "WaveLabel",
    "Timeframe",
    "TrendDirection",
    # Market Data Models
    "OHLCV",
    "Quote",
    # Fibonacci Models
    "Pivot",
    "FibLevel",
    "ConfluenceZone",
    # Elliott Wave Models
    "Wave",
    "WaveCount",
    "WaveProjection",
    # Technical Indicator Models
    "MovingAverageResult",
    "RSIResult",
    "MACDResult",
    "BollingerBandsResult",
    "ATRResult",
    # Options Models
    "OptionContract",
    "Greeks",
    "OptionAnalysis",
    "IVAnalysis",
    # Analyzers
    "FibonacciAnalyzer",
    "ElliottWaveAnalyzer",
    "TechnicalIndicators",
    "OptionsAnalyzer",
    # Constants
    "RETRACEMENT_RATIOS",
    "EXTENSION_RATIOS",
]
