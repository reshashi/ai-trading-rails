"""Data models for the Analysis Engine.

Contains Pydantic models for:
- OHLCV and Quote data
- Fibonacci analysis (Pivot, FibLevel, ConfluenceZone)
- Elliott Wave analysis (Wave, WaveCount, WaveProjection)
- Technical indicators
- Options analysis
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================


class PivotType(str, Enum):
    """Type of pivot point."""

    HIGH = "high"
    LOW = "low"


class WaveDegree(str, Enum):
    """Elliott Wave degree classification."""

    GRAND_SUPERCYCLE = "grand_supercycle"
    SUPERCYCLE = "supercycle"
    CYCLE = "cycle"
    PRIMARY = "primary"
    INTERMEDIATE = "intermediate"
    MINOR = "minor"
    MINUTE = "minute"
    MINUETTE = "minuette"
    SUBMINUETTE = "subminuette"


class WaveType(str, Enum):
    """Type of Elliott Wave."""

    IMPULSE = "impulse"  # 5-wave motive
    CORRECTIVE = "corrective"  # 3-wave correction
    DIAGONAL = "diagonal"  # Leading/ending diagonal


class WaveLabel(str, Enum):
    """Wave label (1-5 for impulse, A-B-C for corrective)."""

    ONE = "1"
    TWO = "2"
    THREE = "3"
    FOUR = "4"
    FIVE = "5"
    A = "A"
    B = "B"
    C = "C"


class Timeframe(str, Enum):
    """Chart timeframe."""

    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    W1 = "1w"
    MN = "1M"


class TrendDirection(str, Enum):
    """Market trend direction."""

    UP = "up"
    DOWN = "down"
    SIDEWAYS = "sideways"


# =============================================================================
# Market Data Models
# =============================================================================


class OHLCV(BaseModel):
    """Open-High-Low-Close-Volume candlestick data."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    @property
    def is_bullish(self) -> bool:
        """Check if candle is bullish (close > open)."""
        return self.close > self.open

    @property
    def is_bearish(self) -> bool:
        """Check if candle is bearish (close < open)."""
        return self.close < self.open

    @property
    def body_size(self) -> float:
        """Calculate candle body size."""
        return abs(self.close - self.open)

    @property
    def range_size(self) -> float:
        """Calculate candle range (high - low)."""
        return self.high - self.low


class Quote(BaseModel):
    """Real-time quote data."""

    symbol: str
    bid: float
    ask: float
    bid_size: int = 0
    ask_size: int = 0
    last: float
    last_size: int = 0
    volume: int = 0
    timestamp: datetime

    @property
    def mid(self) -> float:
        """Calculate mid price."""
        return (self.bid + self.ask) / 2

    @property
    def spread(self) -> float:
        """Calculate bid-ask spread."""
        return self.ask - self.bid

    @property
    def spread_pct(self) -> float:
        """Calculate spread as percentage of mid price."""
        if self.mid == 0:
            return 0.0
        return (self.spread / self.mid) * 100


# =============================================================================
# Fibonacci Models
# =============================================================================


class Pivot(BaseModel):
    """Swing high or low pivot point."""

    index: int = Field(description="Index in the price array")
    price: float = Field(description="Price level of the pivot")
    timestamp: Optional[datetime] = None
    pivot_type: PivotType = Field(description="Whether this is a swing high or low")
    strength: int = Field(
        default=1, ge=1, description="Number of bars confirming the pivot"
    )

    class Config:
        frozen = True


class FibLevel(BaseModel):
    """Fibonacci retracement or extension level."""

    ratio: float = Field(description="Fibonacci ratio (e.g., 0.618)")
    level: float = Field(description="Price level")
    label: str = Field(description="Display label (e.g., '61.8%')")
    is_retracement: bool = Field(
        default=True, description="True for retracement, False for extension"
    )

    class Config:
        frozen = True


class ConfluenceZone(BaseModel):
    """Zone where multiple Fibonacci levels cluster together."""

    low: float = Field(description="Lower bound of the zone")
    high: float = Field(description="Upper bound of the zone")
    strength: int = Field(
        ge=1, description="Number of Fibonacci levels in this zone"
    )
    levels: list[FibLevel] = Field(
        default_factory=list, description="Contributing Fibonacci levels"
    )
    timeframes: list[str] = Field(
        default_factory=list, description="Timeframes contributing to this zone"
    )

    @property
    def mid(self) -> float:
        """Calculate midpoint of the zone."""
        return (self.low + self.high) / 2

    @property
    def width(self) -> float:
        """Calculate zone width."""
        return self.high - self.low


# =============================================================================
# Elliott Wave Models
# =============================================================================


class Wave(BaseModel):
    """Single Elliott Wave."""

    label: WaveLabel
    start_index: int
    end_index: int
    start_price: float
    end_price: float
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    degree: WaveDegree = WaveDegree.INTERMEDIATE
    wave_type: WaveType = WaveType.IMPULSE

    @property
    def price_change(self) -> float:
        """Calculate price change of the wave."""
        return self.end_price - self.start_price

    @property
    def price_change_pct(self) -> float:
        """Calculate percentage price change."""
        if self.start_price == 0:
            return 0.0
        return (self.price_change / self.start_price) * 100

    @property
    def length(self) -> int:
        """Calculate wave length in bars."""
        return self.end_index - self.start_index

    @property
    def direction(self) -> TrendDirection:
        """Determine wave direction."""
        if self.price_change > 0:
            return TrendDirection.UP
        elif self.price_change < 0:
            return TrendDirection.DOWN
        return TrendDirection.SIDEWAYS


class WaveCount(BaseModel):
    """Complete Elliott Wave count (5-wave or 3-wave structure)."""

    waves: list[Wave] = Field(description="Waves in the count")
    wave_type: WaveType = Field(description="Overall pattern type")
    degree: WaveDegree = Field(default=WaveDegree.INTERMEDIATE)
    is_valid: bool = Field(default=False, description="Whether count follows rules")
    violations: list[str] = Field(
        default_factory=list, description="Rule violations if invalid"
    )
    confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Confidence score 0-1"
    )

    @property
    def current_wave(self) -> Optional[Wave]:
        """Get the most recent wave."""
        return self.waves[-1] if self.waves else None

    @property
    def trend_direction(self) -> TrendDirection:
        """Determine overall trend direction."""
        if not self.waves:
            return TrendDirection.SIDEWAYS

        total_move = sum(w.price_change for w in self.waves)
        if total_move > 0:
            return TrendDirection.UP
        elif total_move < 0:
            return TrendDirection.DOWN
        return TrendDirection.SIDEWAYS


class WaveProjection(BaseModel):
    """Projected target for wave completion."""

    wave_label: WaveLabel = Field(description="Which wave this projects")
    target_price: float = Field(description="Projected price target")
    fib_ratio: float = Field(description="Fibonacci ratio used")
    basis_wave: Optional[WaveLabel] = Field(
        default=None, description="Wave used as basis for projection"
    )
    probability: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Probability of reaching target"
    )
    invalidation_price: Optional[float] = Field(
        default=None, description="Price that invalidates this projection"
    )


# =============================================================================
# Technical Indicator Models
# =============================================================================


class MovingAverageResult(BaseModel):
    """Result of moving average calculation."""

    values: list[float] = Field(description="Moving average values")
    period: int = Field(description="Period used")
    ma_type: str = Field(description="Type: SMA, EMA, etc.")


class RSIResult(BaseModel):
    """Result of RSI calculation."""

    values: list[float] = Field(description="RSI values (0-100)")
    period: int = Field(default=14, description="Period used")
    overbought: float = Field(default=70.0, description="Overbought threshold")
    oversold: float = Field(default=30.0, description="Oversold threshold")

    def is_overbought(self, index: int = -1) -> bool:
        """Check if RSI is overbought at given index."""
        return self.values[index] >= self.overbought

    def is_oversold(self, index: int = -1) -> bool:
        """Check if RSI is oversold at given index."""
        return self.values[index] <= self.oversold


class MACDResult(BaseModel):
    """Result of MACD calculation."""

    macd_line: list[float] = Field(description="MACD line values")
    signal_line: list[float] = Field(description="Signal line values")
    histogram: list[float] = Field(description="MACD histogram")
    fast_period: int = Field(default=12)
    slow_period: int = Field(default=26)
    signal_period: int = Field(default=9)


class BollingerBandsResult(BaseModel):
    """Result of Bollinger Bands calculation."""

    upper: list[float] = Field(description="Upper band values")
    middle: list[float] = Field(description="Middle band (SMA) values")
    lower: list[float] = Field(description="Lower band values")
    period: int = Field(default=20)
    std_dev: float = Field(default=2.0)


class ATRResult(BaseModel):
    """Result of ATR (Average True Range) calculation."""

    values: list[float] = Field(description="ATR values")
    period: int = Field(default=14)


# =============================================================================
# Options Analysis Models
# =============================================================================


@dataclass
class OptionContract:
    """Option contract specification."""

    symbol: str
    underlying: str
    strike: float
    expiry: datetime
    is_call: bool
    multiplier: int = 100


class Greeks(BaseModel):
    """Option Greeks."""

    delta: float = Field(description="Rate of change of option price vs underlying")
    gamma: float = Field(description="Rate of change of delta")
    theta: float = Field(description="Time decay per day")
    vega: float = Field(description="Sensitivity to volatility (per 1% change)")
    rho: float = Field(default=0.0, description="Sensitivity to interest rate")

    @property
    def delta_dollars(self) -> float:
        """Delta in dollar terms (assuming 100 share multiplier)."""
        return self.delta * 100


class OptionAnalysis(BaseModel):
    """Complete option analysis result."""

    theoretical_price: float = Field(description="Black-Scholes theoretical price")
    greeks: Greeks
    intrinsic_value: float = Field(description="Intrinsic value")
    extrinsic_value: float = Field(description="Time value")
    iv: float = Field(description="Implied volatility")
    iv_rank: Optional[float] = Field(
        default=None, ge=0.0, le=100.0, description="IV rank (0-100)"
    )
    iv_percentile: Optional[float] = Field(
        default=None, ge=0.0, le=100.0, description="IV percentile (0-100)"
    )
    probability_itm: float = Field(
        ge=0.0, le=1.0, description="Probability of finishing in-the-money"
    )
    probability_profit: Optional[float] = Field(
        default=None, ge=0.0, le=1.0, description="Probability of profit"
    )
    days_to_expiry: int = Field(ge=0, description="Days until expiration")
    break_even: Optional[float] = Field(
        default=None, description="Break-even price at expiry"
    )


class IVAnalysis(BaseModel):
    """Implied volatility analysis."""

    current_iv: float = Field(description="Current implied volatility")
    iv_rank: float = Field(ge=0.0, le=100.0, description="IV rank (0-100)")
    iv_percentile: float = Field(ge=0.0, le=100.0, description="IV percentile (0-100)")
    iv_high_52w: float = Field(description="52-week IV high")
    iv_low_52w: float = Field(description="52-week IV low")
    hv_20: Optional[float] = Field(default=None, description="20-day historical vol")
    hv_30: Optional[float] = Field(default=None, description="30-day historical vol")
    iv_hv_ratio: Optional[float] = Field(
        default=None, description="IV to HV ratio (IV premium)"
    )
