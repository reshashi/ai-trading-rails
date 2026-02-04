"""Unit tests for the Analysis Engine.

Tests cover:
- Fibonacci Analysis (pivots, retracements, extensions, clusters)
- Elliott Wave Analysis (wave counting, validation, projections)
- Technical Indicators (SMA, EMA, RSI, MACD, Bollinger Bands, ATR)
- Options Analysis (Black-Scholes, Greeks, IV, probabilities)
"""

import math
from datetime import datetime, timedelta

import numpy as np
import pytest

from src.analysis import (
    # Enums
    PivotType,
    WaveDegree,
    WaveLabel,
    WaveType,
    TrendDirection,
    # Models
    OHLCV,
    Quote,
    Pivot,
    FibLevel,
    Wave,
    WaveCount,
    # Analyzers
    FibonacciAnalyzer,
    ElliottWaveAnalyzer,
    TechnicalIndicators,
    OptionsAnalyzer,
    # Constants
    RETRACEMENT_RATIOS,
)


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def sample_prices() -> list[float]:
    """Generate sample price data with clear swing highs/lows."""
    # Creates a pattern: up -> down -> up -> down -> up
    prices = []
    # Wave 1 up
    for i in range(10):
        prices.append(100 + i * 2)  # 100 to 118
    # Wave 2 down
    for i in range(5):
        prices.append(118 - i * 3)  # 118 to 106
    # Wave 3 up
    for i in range(15):
        prices.append(106 + i * 3)  # 106 to 148
    # Wave 4 down
    for i in range(5):
        prices.append(148 - i * 2)  # 148 to 140
    # Wave 5 up
    for i in range(10):
        prices.append(140 + i * 1.5)  # 140 to 153.5
    return prices


@pytest.fixture
def sample_ohlcv() -> list[OHLCV]:
    """Generate sample OHLCV data."""
    candles = []
    base_time = datetime(2024, 1, 1)
    prices = [100, 102, 105, 103, 107, 110, 108, 112, 115, 113, 116, 118, 115, 112, 114]

    for i, price in enumerate(prices):
        candles.append(
            OHLCV(
                timestamp=base_time + timedelta(days=i),
                open=price - 1,
                high=price + 2,
                low=price - 2,
                close=price,
                volume=1000 * (i + 1),
            )
        )
    return candles


@pytest.fixture
def uptrend_prices() -> list[float]:
    """Generate uptrending price data."""
    np.random.seed(42)
    trend = np.linspace(100, 150, 100)
    noise = np.random.normal(0, 2, 100)
    return (trend + noise).tolist()


@pytest.fixture
def fibonacci_analyzer() -> FibonacciAnalyzer:
    """Create a Fibonacci analyzer instance."""
    return FibonacciAnalyzer()


@pytest.fixture
def elliott_wave_analyzer() -> ElliottWaveAnalyzer:
    """Create an Elliott Wave analyzer instance."""
    return ElliottWaveAnalyzer()


@pytest.fixture
def options_analyzer() -> OptionsAnalyzer:
    """Create an Options analyzer instance."""
    return OptionsAnalyzer(risk_free_rate=0.05)


# =============================================================================
# Model Tests
# =============================================================================


class TestOHLCVModel:
    """Tests for OHLCV data model."""

    def test_bullish_candle(self) -> None:
        candle = OHLCV(
            timestamp=datetime.now(),
            open=100,
            high=110,
            low=98,
            close=108,
            volume=1000,
        )
        assert candle.is_bullish is True
        assert candle.is_bearish is False

    def test_bearish_candle(self) -> None:
        candle = OHLCV(
            timestamp=datetime.now(),
            open=108,
            high=110,
            low=98,
            close=100,
            volume=1000,
        )
        assert candle.is_bullish is False
        assert candle.is_bearish is True

    def test_body_size(self) -> None:
        candle = OHLCV(
            timestamp=datetime.now(),
            open=100,
            high=110,
            low=95,
            close=108,
            volume=1000,
        )
        assert candle.body_size == 8
        assert candle.range_size == 15


class TestQuoteModel:
    """Tests for Quote data model."""

    def test_mid_price(self) -> None:
        quote = Quote(
            symbol="AAPL",
            bid=149.50,
            ask=150.50,
            last=150.00,
            timestamp=datetime.now(),
        )
        assert quote.mid == 150.0
        assert quote.spread == 1.0

    def test_spread_percentage(self) -> None:
        quote = Quote(
            symbol="AAPL",
            bid=100.0,
            ask=101.0,
            last=100.50,
            timestamp=datetime.now(),
        )
        assert abs(quote.spread_pct - 0.995) < 0.01  # ~1%


# =============================================================================
# Fibonacci Tests
# =============================================================================


class TestFibonacciAnalyzer:
    """Tests for Fibonacci analysis."""

    def test_find_pivots_basic(
        self, fibonacci_analyzer: FibonacciAnalyzer
    ) -> None:
        """Test basic pivot detection."""
        # Create a clear zigzag pattern for pivot detection
        # Pattern: low -> high -> low -> high -> low -> high
        prices = [
            100, 102, 104, 106, 108, 110,  # Up to 110
            108, 106, 104, 102, 100, 98,   # Down to 98
            100, 102, 104, 106, 108, 112,  # Up to 112
            110, 108, 106, 104, 102, 96,   # Down to 96
            98, 100, 102, 104, 106, 108, 110, 114,  # Up to 114
            112, 110, 108, 106, 104, 102, 100, 94,  # Down to 94
            96, 98, 100, 102, 104, 106, 108, 110,   # Up
        ]

        pivots = fibonacci_analyzer.find_pivots(prices, sensitivity=2)

        # Should find multiple pivots
        assert len(pivots) > 0

        # Pivots should include highs and lows
        highs = [p for p in pivots if p.pivot_type == PivotType.HIGH]
        lows = [p for p in pivots if p.pivot_type == PivotType.LOW]
        assert len(highs) > 0
        assert len(lows) > 0

    def test_find_pivots_sensitivity(
        self, fibonacci_analyzer: FibonacciAnalyzer, sample_prices: list[float]
    ) -> None:
        """Higher sensitivity should find fewer pivots."""
        pivots_low = fibonacci_analyzer.find_pivots(sample_prices, sensitivity=2)
        pivots_high = fibonacci_analyzer.find_pivots(sample_prices, sensitivity=5)

        assert len(pivots_low) >= len(pivots_high)

    def test_retracements_basic(
        self, fibonacci_analyzer: FibonacciAnalyzer
    ) -> None:
        """Test basic retracement calculation."""
        high = 100.0
        low = 80.0

        levels = fibonacci_analyzer.retracements(high, low)

        # Should have all standard retracement levels
        assert len(levels) == len(RETRACEMENT_RATIOS)

        # Verify specific levels
        level_dict = {l.ratio: l.level for l in levels}

        # 0% retracement = high
        assert abs(level_dict[0.0] - 100.0) < 0.01

        # 50% retracement
        assert abs(level_dict[0.5] - 90.0) < 0.01

        # 100% retracement = low
        assert abs(level_dict[1.0] - 80.0) < 0.01

        # 61.8% retracement
        expected_618 = 100 - (20 * 0.618)  # ~87.64
        assert abs(level_dict[0.618] - expected_618) < 0.01

    def test_retracements_invalid_inputs(
        self, fibonacci_analyzer: FibonacciAnalyzer
    ) -> None:
        """Test that invalid inputs raise errors."""
        with pytest.raises(ValueError):
            fibonacci_analyzer.retracements(80, 100)  # high < low

    def test_extensions_bullish(
        self, fibonacci_analyzer: FibonacciAnalyzer
    ) -> None:
        """Test bullish extension calculation."""
        # Bullish setup: swing low -> swing high -> higher low
        pivot1 = 80.0   # Start of impulse (low)
        pivot2 = 100.0  # End of impulse (high)
        pivot3 = 90.0   # End of retracement (higher low)

        levels = fibonacci_analyzer.extensions(pivot1, pivot2, pivot3)

        # Extensions should project above pivot3
        assert all(l.level > pivot3 for l in levels)

        # 100% extension = pivot3 + impulse
        level_100 = next(l for l in levels if l.ratio == 1.0)
        assert abs(level_100.level - 110.0) < 0.01  # 90 + 20

        # 161.8% extension
        level_1618 = next(l for l in levels if l.ratio == 1.618)
        expected = 90 + (20 * 1.618)  # ~122.36
        assert abs(level_1618.level - expected) < 0.01

    def test_extensions_bearish(
        self, fibonacci_analyzer: FibonacciAnalyzer
    ) -> None:
        """Test bearish extension calculation."""
        # Bearish setup: swing high -> swing low -> lower high
        pivot1 = 100.0  # Start of impulse (high)
        pivot2 = 80.0   # End of impulse (low)
        pivot3 = 90.0   # End of retracement (lower high)

        levels = fibonacci_analyzer.extensions(pivot1, pivot2, pivot3)

        # Extensions should project below pivot3
        assert all(l.level < pivot3 for l in levels)

        # 100% extension = pivot3 - impulse
        level_100 = next(l for l in levels if l.ratio == 1.0)
        assert abs(level_100.level - 70.0) < 0.01  # 90 - 20

    def test_nearest_level(self, fibonacci_analyzer: FibonacciAnalyzer) -> None:
        """Test finding nearest support/resistance."""
        levels = fibonacci_analyzer.retracements(100, 80)
        current_price = 92.0

        support, resistance = fibonacci_analyzer.get_nearest_level(
            current_price, levels
        )

        assert support is not None
        assert resistance is not None
        assert support.level < current_price
        assert resistance.level > current_price


class TestFibonacciClusters:
    """Tests for Fibonacci confluence zone detection."""

    def test_clusters_basic(self, fibonacci_analyzer: FibonacciAnalyzer) -> None:
        """Test basic cluster detection with multiple timeframes."""
        # Create overlapping price data for different timeframes
        prices_1h = [100, 105, 110, 108, 115, 120, 118, 125, 123, 130, 128, 135]
        prices_4h = [100, 110, 120, 115, 130, 140, 135, 150]

        # Add more data points to ensure enough for pivot detection
        prices_1h_extended = prices_1h * 5  # Repeat to get 60 bars
        prices_4h_extended = prices_4h * 4  # Repeat to get 32 bars

        clusters = fibonacci_analyzer.clusters(
            {"1h": prices_1h_extended, "4h": prices_4h_extended},
            sensitivity=2,
            zone_threshold=0.02,  # 2% threshold
            min_levels=2,
        )

        # May or may not find clusters depending on data
        # Just verify it runs without error
        assert isinstance(clusters, list)


# =============================================================================
# Elliott Wave Tests
# =============================================================================


class TestElliottWaveAnalyzer:
    """Tests for Elliott Wave analysis."""

    def test_count_waves_basic(
        self, elliott_wave_analyzer: ElliottWaveAnalyzer, sample_prices: list[float]
    ) -> None:
        """Test basic wave counting."""
        wave_count = elliott_wave_analyzer.count_waves(
            sample_prices, degree=WaveDegree.INTERMEDIATE, sensitivity=3
        )

        assert wave_count is not None
        assert isinstance(wave_count.waves, list)
        assert isinstance(wave_count.wave_type, WaveType)

    def test_validate_count_valid_impulse(
        self, elliott_wave_analyzer: ElliottWaveAnalyzer
    ) -> None:
        """Test validation of a valid impulse pattern."""
        # Create a valid impulse wave structure
        waves = [
            Wave(
                label=WaveLabel.ONE,
                start_index=0, end_index=10,
                start_price=100, end_price=120,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.TWO,
                start_index=10, end_index=15,
                start_price=120, end_price=108,  # 60% retracement - valid
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.THREE,
                start_index=15, end_index=35,
                start_price=108, end_price=160,  # Longest wave - valid
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.FOUR,
                start_index=35, end_index=42,
                start_price=160, end_price=145,  # Doesn't enter wave 1 territory (120) - valid
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.FIVE,
                start_index=42, end_index=55,
                start_price=145, end_price=175,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
        ]

        wave_count = WaveCount(
            waves=waves,
            wave_type=WaveType.IMPULSE,
            degree=WaveDegree.INTERMEDIATE,
            is_valid=True,
            violations=[],
        )

        is_valid, violations = elliott_wave_analyzer.validate_count(wave_count)

        assert is_valid is True
        assert len(violations) == 0

    def test_validate_count_wave2_violation(
        self, elliott_wave_analyzer: ElliottWaveAnalyzer
    ) -> None:
        """Test validation catches Wave 2 > 100% retracement."""
        waves = [
            Wave(
                label=WaveLabel.ONE,
                start_index=0, end_index=10,
                start_price=100, end_price=120,  # +20 points
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.TWO,
                start_index=10, end_index=15,
                start_price=120, end_price=95,  # -25 points, > 100% retracement
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.THREE,
                start_index=15, end_index=35,
                start_price=95, end_price=150,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.FOUR,
                start_index=35, end_index=42,
                start_price=150, end_price=135,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.FIVE,
                start_index=42, end_index=55,
                start_price=135, end_price=165,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
        ]

        wave_count = WaveCount(
            waves=waves,
            wave_type=WaveType.IMPULSE,
            degree=WaveDegree.INTERMEDIATE,
            is_valid=True,
            violations=[],
        )

        is_valid, violations = elliott_wave_analyzer.validate_count(wave_count)

        assert is_valid is False
        assert any("Wave 2" in v for v in violations)

    def test_validate_count_wave3_shortest(
        self, elliott_wave_analyzer: ElliottWaveAnalyzer
    ) -> None:
        """Test validation catches Wave 3 being shortest."""
        waves = [
            Wave(
                label=WaveLabel.ONE,
                start_index=0, end_index=10,
                start_price=100, end_price=130,  # +30 points
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.TWO,
                start_index=10, end_index=15,
                start_price=130, end_price=115,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.THREE,
                start_index=15, end_index=25,
                start_price=115, end_price=125,  # +10 points - shortest
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.FOUR,
                start_index=25, end_index=30,
                start_price=125, end_price=118,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
            Wave(
                label=WaveLabel.FIVE,
                start_index=30, end_index=45,
                start_price=118, end_price=148,  # +30 points
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
        ]

        wave_count = WaveCount(
            waves=waves,
            wave_type=WaveType.IMPULSE,
            degree=WaveDegree.INTERMEDIATE,
            is_valid=True,
            violations=[],
        )

        is_valid, violations = elliott_wave_analyzer.validate_count(wave_count)

        assert is_valid is False
        assert any("Wave 3" in v and "shortest" in v for v in violations)

    def test_project_wave(
        self, elliott_wave_analyzer: ElliottWaveAnalyzer
    ) -> None:
        """Test wave projection calculation."""
        waves = [
            Wave(
                label=WaveLabel.ONE,
                start_index=0, end_index=10,
                start_price=100, end_price=120,
                degree=WaveDegree.INTERMEDIATE,
                wave_type=WaveType.IMPULSE,
            ),
        ]

        wave_count = WaveCount(
            waves=waves,
            wave_type=WaveType.IMPULSE,
            degree=WaveDegree.INTERMEDIATE,
            is_valid=True,
            violations=[],
        )

        projections = elliott_wave_analyzer.project_wave(wave_count)

        # Should have projections for Wave 2
        assert len(projections) > 0
        assert all(p.wave_label == WaveLabel.TWO for p in projections)

        # Projections should be retracement levels of Wave 1
        for proj in projections:
            # Target should be between start and end of Wave 1
            assert proj.target_price >= 100  # Not below Wave 1 start
            assert proj.target_price <= 120  # Not above Wave 1 end


# =============================================================================
# Technical Indicator Tests
# =============================================================================


class TestTechnicalIndicators:
    """Tests for technical indicators."""

    def test_sma_basic(self) -> None:
        """Test simple moving average calculation."""
        prices = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
        result = TechnicalIndicators.sma(prices, period=3)

        assert result.period == 3
        assert result.ma_type == "SMA"

        # First valid SMA is at index 2
        # SMA(10,20,30) = 20
        assert result.values[2] == 20.0

        # SMA(80,90,100) = 90
        assert result.values[9] == 90.0

    def test_ema_basic(self) -> None:
        """Test exponential moving average calculation."""
        prices = [10, 20, 30, 40, 50]
        result = TechnicalIndicators.ema(prices, period=3)

        assert result.period == 3
        assert result.ma_type == "EMA"

        # EMA gives more weight to recent prices
        # Final EMA should be closer to 50 than SMA would be
        assert result.values[-1] > 40

    def test_rsi_overbought(self) -> None:
        """Test RSI detection of overbought conditions."""
        # Strongly uptrending prices
        prices = list(range(100, 150))  # 50 consecutive higher closes
        result = TechnicalIndicators.rsi(prices, period=14)

        # RSI should be very high (overbought)
        assert result.values[-1] > 70
        assert result.is_overbought(-1) is True

    def test_rsi_oversold(self) -> None:
        """Test RSI detection of oversold conditions."""
        # Strongly downtrending prices
        prices = list(range(150, 100, -1))  # 50 consecutive lower closes
        result = TechnicalIndicators.rsi(prices, period=14)

        # RSI should be very low (oversold)
        assert result.values[-1] < 30
        assert result.is_oversold(-1) is True

    def test_rsi_neutral(self) -> None:
        """Test RSI in neutral conditions."""
        # Alternating prices
        prices = [100, 101, 100, 101, 100, 101] * 10
        result = TechnicalIndicators.rsi(prices, period=14)

        # RSI should be near 50
        final_rsi = result.values[-1]
        assert 40 <= final_rsi <= 60

    def test_macd_basic(self) -> None:
        """Test MACD calculation."""
        # Generate enough data for MACD
        np.random.seed(42)
        prices = np.cumsum(np.random.randn(50)) + 100
        prices = prices.tolist()

        result = TechnicalIndicators.macd(prices)

        assert result.fast_period == 12
        assert result.slow_period == 26
        assert result.signal_period == 9

        # MACD line = Fast EMA - Slow EMA
        # Histogram = MACD line - Signal line
        assert len(result.macd_line) == len(prices)
        assert len(result.signal_line) == len(prices)
        assert len(result.histogram) == len(prices)

    def test_bollinger_bands_basic(self) -> None:
        """Test Bollinger Bands calculation."""
        # Generate sample data
        prices = [100 + i + np.random.randn() * 2 for i in range(30)]

        result = TechnicalIndicators.bollinger_bands(prices, period=20, std_dev=2.0)

        assert result.period == 20
        assert result.std_dev == 2.0

        # Upper should always be > middle > lower
        for i in range(20, 30):  # After period is reached
            if not np.isnan(result.upper[i]):
                assert result.upper[i] > result.middle[i]
                assert result.middle[i] > result.lower[i]

    def test_atr_basic(self) -> None:
        """Test ATR calculation."""
        highs = [102, 104, 106, 105, 108, 110, 109, 112, 115, 114, 117, 120, 118, 121, 123]
        lows = [98, 100, 102, 101, 104, 106, 105, 108, 111, 110, 113, 116, 114, 117, 119]
        closes = [100, 102, 104, 103, 106, 108, 107, 110, 113, 112, 115, 118, 116, 119, 121]

        result = TechnicalIndicators.atr(highs, lows, closes, period=5)

        assert result.period == 5
        assert len(result.values) == len(highs)

        # ATR should be positive
        for val in result.values[5:]:  # After period is reached
            assert val > 0

    def test_stochastic_overbought(self) -> None:
        """Test Stochastic oscillator overbought detection."""
        # Create data that ends at the high of the range
        n = 30
        highs = [100 + i for i in range(n)]
        lows = [95 + i for i in range(n)]
        closes = [99 + i for i in range(n)]  # Close near high

        k, d = TechnicalIndicators.stochastic(highs, lows, closes, k_period=14, d_period=3)

        # %K should be high (near 100) since we're closing near highs
        assert k[-1] > 80

    def test_vwap_basic(self) -> None:
        """Test VWAP calculation."""
        highs = [102, 104, 106]
        lows = [98, 100, 102]
        closes = [100, 102, 104]
        volumes = [1000, 2000, 1500]

        vwap = TechnicalIndicators.vwap(highs, lows, closes, volumes)

        # VWAP should be a weighted average
        assert len(vwap) == 3
        # Final VWAP should be between min and max typical prices
        assert 100 <= vwap[-1] <= 104

    def test_pivot_points(self) -> None:
        """Test classic pivot point calculation."""
        pivots = TechnicalIndicators.pivot_points(high=110, low=100, close=105)

        assert "pivot" in pivots
        assert "r1" in pivots
        assert "s1" in pivots

        # Pivot should be average of HLC
        assert pivots["pivot"] == (110 + 100 + 105) / 3

        # R1 > pivot > S1
        assert pivots["r1"] > pivots["pivot"] > pivots["s1"]


# =============================================================================
# Options Analysis Tests
# =============================================================================


class TestOptionsAnalyzer:
    """Tests for options analysis."""

    def test_black_scholes_call_basic(
        self, options_analyzer: OptionsAnalyzer
    ) -> None:
        """Test Black-Scholes call pricing."""
        price = options_analyzer.black_scholes_price(
            spot=100,
            strike=100,
            time_to_expiry=1.0,  # 1 year
            volatility=0.2,  # 20% IV
            is_call=True,
        )

        # ATM call with 1 year, 20% vol should be meaningful
        assert price > 0
        assert price < 100  # Can't be worth more than underlying

        # Rough check using put-call parity intuition
        # ATM call with significant time value should be around 8-10
        assert 5 < price < 20

    def test_black_scholes_put_basic(
        self, options_analyzer: OptionsAnalyzer
    ) -> None:
        """Test Black-Scholes put pricing."""
        price = options_analyzer.black_scholes_price(
            spot=100,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=False,
        )

        assert price > 0
        assert price < 100

    def test_put_call_parity(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test put-call parity relationship."""
        spot = 100
        strike = 100
        time = 1.0
        vol = 0.2
        r = 0.05

        call = options_analyzer.black_scholes_price(
            spot, strike, time, vol, is_call=True, risk_free_rate=r
        )
        put = options_analyzer.black_scholes_price(
            spot, strike, time, vol, is_call=False, risk_free_rate=r
        )

        # Put-Call Parity: C - P = S - K*e^(-rT)
        parity_lhs = call - put
        parity_rhs = spot - strike * math.exp(-r * time)

        assert abs(parity_lhs - parity_rhs) < 0.01

    def test_greeks_call_delta(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test call delta calculation."""
        # ATM call delta should be around 0.5
        greeks = options_analyzer.calculate_greeks(
            spot=100,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
        )

        assert 0.4 < greeks.delta < 0.7

        # ITM call delta should be higher
        greeks_itm = options_analyzer.calculate_greeks(
            spot=110,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
        )
        assert greeks_itm.delta > greeks.delta

        # OTM call delta should be lower
        greeks_otm = options_analyzer.calculate_greeks(
            spot=90,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
        )
        assert greeks_otm.delta < greeks.delta

    def test_greeks_put_delta(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test put delta calculation."""
        # ATM put delta should be negative (between -1 and 0)
        # Due to drift from risk-free rate, ATM put delta can be around -0.35 to -0.5
        greeks = options_analyzer.calculate_greeks(
            spot=100,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=False,
        )

        # Put delta should be negative
        assert greeks.delta < 0
        # Put delta magnitude should be less than 1
        assert greeks.delta > -1
        # ATM put with 1 year should be in reasonable range
        assert -0.7 < greeks.delta < -0.2

    def test_greeks_gamma(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test gamma calculation."""
        # ATM options have highest gamma
        greeks_atm = options_analyzer.calculate_greeks(
            spot=100, strike=100, time_to_expiry=0.5, volatility=0.2, is_call=True
        )
        greeks_otm = options_analyzer.calculate_greeks(
            spot=100, strike=120, time_to_expiry=0.5, volatility=0.2, is_call=True
        )

        assert greeks_atm.gamma > greeks_otm.gamma
        assert greeks_atm.gamma > 0

    def test_greeks_theta(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test theta calculation."""
        greeks = options_analyzer.calculate_greeks(
            spot=100,
            strike=100,
            time_to_expiry=0.5,
            volatility=0.2,
            is_call=True,
        )

        # Long options have negative theta (time decay)
        assert greeks.theta < 0

    def test_greeks_vega(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test vega calculation."""
        greeks = options_analyzer.calculate_greeks(
            spot=100,
            strike=100,
            time_to_expiry=0.5,
            volatility=0.2,
            is_call=True,
        )

        # Vega should be positive (options gain value with higher vol)
        assert greeks.vega > 0

    def test_implied_volatility(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test implied volatility calculation."""
        # First calculate a price with known vol
        known_vol = 0.25
        price = options_analyzer.black_scholes_price(
            spot=100,
            strike=100,
            time_to_expiry=0.5,
            volatility=known_vol,
            is_call=True,
        )

        # Then recover the IV from the price
        calculated_iv = options_analyzer.implied_volatility(
            option_price=price,
            spot=100,
            strike=100,
            time_to_expiry=0.5,
            is_call=True,
        )

        # Should recover the original volatility
        assert abs(calculated_iv - known_vol) < 0.001

    def test_iv_rank(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test IV Rank calculation."""
        current_iv = 0.25
        iv_history = [0.15, 0.18, 0.20, 0.22, 0.25, 0.28, 0.30, 0.35]

        rank = options_analyzer.iv_rank(current_iv, iv_history)

        # IV Rank = (0.25 - 0.15) / (0.35 - 0.15) = 0.10 / 0.20 = 50%
        assert abs(rank - 50.0) < 0.1

    def test_iv_rank_at_high(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test IV Rank at 52-week high."""
        current_iv = 0.40
        iv_history = [0.20, 0.25, 0.30, 0.35, 0.40]

        rank = options_analyzer.iv_rank(current_iv, iv_history)

        assert rank == 100.0

    def test_iv_percentile(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test IV Percentile calculation."""
        current_iv = 0.25
        iv_history = [0.15, 0.18, 0.20, 0.22, 0.23, 0.24, 0.26, 0.28, 0.30, 0.35]

        percentile = options_analyzer.iv_percentile(current_iv, iv_history)

        # 6 values are lower than 0.25 out of 10
        assert abs(percentile - 60.0) < 0.1

    def test_probability_itm_call(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test probability ITM for calls."""
        # ATM call should have ~50% probability ITM (slightly higher due to drift)
        prob = options_analyzer.probability_itm(
            spot=100,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
        )

        assert 0.45 < prob < 0.65

        # Deep ITM call should have high probability ITM
        prob_itm = options_analyzer.probability_itm(
            spot=120,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
        )
        assert prob_itm > 0.8

        # Deep OTM call should have low probability ITM
        prob_otm = options_analyzer.probability_itm(
            spot=80,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
        )
        assert prob_otm < 0.2

    def test_probability_of_profit(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test probability of profit calculation."""
        # For a call bought at $5 premium with strike 100
        # Break-even is 105
        prob = options_analyzer.probability_of_profit(
            spot=100,
            strike=100,
            time_to_expiry=1.0,
            volatility=0.2,
            is_call=True,
            premium_paid=5.0,
        )

        # Probability of profit should be less than probability ITM
        prob_itm = options_analyzer.probability_itm(
            spot=100, strike=100, time_to_expiry=1.0, volatility=0.2, is_call=True
        )

        assert prob < prob_itm

    def test_historical_volatility(self, options_analyzer: OptionsAnalyzer) -> None:
        """Test historical volatility calculation."""
        # Generate 30 days of prices with known characteristics
        np.random.seed(42)
        daily_returns = np.random.normal(0, 0.01, 29)  # 1% daily std dev
        prices = [100]
        for ret in daily_returns:
            prices.append(prices[-1] * (1 + ret))

        hv = options_analyzer.historical_volatility(prices, period=20)

        # Annualized vol should be around sqrt(252) * daily vol = 15.9%
        assert 0.10 < hv < 0.25

    def test_analyze_option_comprehensive(
        self, options_analyzer: OptionsAnalyzer
    ) -> None:
        """Test comprehensive option analysis."""
        expiry = datetime.now() + timedelta(days=30)

        analysis = options_analyzer.analyze_option(
            spot=100,
            strike=105,
            expiry=expiry,
            volatility=0.25,
            is_call=True,
            market_price=2.50,
            iv_history=[0.20, 0.22, 0.25, 0.28, 0.30],
        )

        # Check all fields are populated
        assert analysis.theoretical_price > 0
        assert analysis.greeks.delta > 0
        assert analysis.greeks.gamma > 0
        assert analysis.greeks.theta < 0
        assert analysis.greeks.vega > 0
        assert analysis.intrinsic_value == 0  # OTM call
        assert analysis.extrinsic_value > 0
        assert analysis.iv == 0.25
        assert analysis.iv_rank is not None
        assert analysis.iv_percentile is not None
        assert 0 < analysis.probability_itm < 1
        assert analysis.probability_profit is not None
        # Days to expiry can be 29 or 30 depending on time of day
        assert 28 <= analysis.days_to_expiry <= 30
        assert analysis.break_even == 107.5  # Strike + premium


# =============================================================================
# Integration Tests
# =============================================================================


class TestAnalysisIntegration:
    """Integration tests combining multiple analyzers."""

    def test_fibonacci_with_elliott_wave(
        self,
        fibonacci_analyzer: FibonacciAnalyzer,
        elliott_wave_analyzer: ElliottWaveAnalyzer,
        sample_prices: list[float],
    ) -> None:
        """Test Fibonacci and Elliott Wave working together."""
        # Find pivots using Fibonacci analyzer
        pivots = fibonacci_analyzer.find_pivots(sample_prices, sensitivity=3)

        # Use the same data for Elliott Wave analysis
        wave_count = elliott_wave_analyzer.count_waves(
            sample_prices, sensitivity=3
        )

        # If we have waves, calculate Fibonacci extensions
        if wave_count.waves and len(wave_count.waves) >= 3:
            wave1 = wave_count.waves[0]
            wave2 = wave_count.waves[1]

            # Calculate extensions from the first two waves
            extensions = fibonacci_analyzer.extensions(
                wave1.start_price,
                wave1.end_price,
                wave2.end_price,
            )

            # Extensions should exist and be in order
            assert len(extensions) > 0

    def test_indicators_signal_generation(self, uptrend_prices: list[float]) -> None:
        """Test using multiple indicators for signal generation."""
        # Calculate indicators
        rsi = TechnicalIndicators.rsi(uptrend_prices, period=14)
        macd = TechnicalIndicators.macd(uptrend_prices)
        bb = TechnicalIndicators.bollinger_bands(uptrend_prices, period=20)

        # In an uptrend:
        # - RSI should be elevated
        # - MACD should show bullish tendency over time
        # - Price should be above middle BB

        final_rsi = rsi.values[-1]
        final_price = uptrend_prices[-1]
        final_middle_bb = bb.middle[-1]

        # RSI should be above neutral in uptrend
        assert final_rsi > 50

        # In an uptrend, MACD line should generally be positive
        # (noise in data may cause signal line to cross occasionally)
        assert macd.macd_line[-1] > 0

        # Price should be above or near middle BB in uptrend
        assert final_price > final_middle_bb


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
