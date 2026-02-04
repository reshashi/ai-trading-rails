"""Elliott Wave Analysis Module.

Implements Elliott Wave Theory analysis with:
- Wave counting and identification
- Rule validation (Wave 2, Wave 3, Wave 4 rules)
- Wave projection targets using Fibonacci ratios
"""

from typing import Optional

import numpy as np
import pandas as pd

from .models import (
    OHLCV,
    Pivot,
    PivotType,
    TrendDirection,
    Wave,
    WaveCount,
    WaveDegree,
    WaveLabel,
    WaveProjection,
    WaveType,
)
from .fibonacci import FibonacciAnalyzer


# Elliott Wave Fibonacci relationships
WAVE_2_RETRACEMENTS = [0.382, 0.5, 0.618, 0.786]  # Common Wave 2 retracements
WAVE_3_EXTENSIONS = [1.618, 2.0, 2.618]  # Common Wave 3 targets
WAVE_4_RETRACEMENTS = [0.236, 0.382, 0.5]  # Common Wave 4 retracements
WAVE_5_EXTENSIONS = [0.618, 1.0, 1.618]  # Wave 5 relative to Wave 1
WAVE_C_EXTENSIONS = [1.0, 1.272, 1.618]  # Wave C relative to Wave A


class ElliottWaveAnalyzer:
    """Elliott Wave pattern analyzer.

    Identifies impulse (5-wave) and corrective (3-wave) patterns,
    validates them against Elliott Wave rules, and projects wave targets.

    Core Rules Enforced:
    1. Wave 2 cannot retrace more than 100% of Wave 1
    2. Wave 3 cannot be the shortest of Waves 1, 3, 5
    3. Wave 4 cannot enter the price territory of Wave 1
    """

    def __init__(
        self,
        fib_analyzer: Optional[FibonacciAnalyzer] = None,
    ):
        """Initialize the Elliott Wave analyzer.

        Args:
            fib_analyzer: Optional FibonacciAnalyzer for pivot detection
        """
        self.fib = fib_analyzer or FibonacciAnalyzer()

    def count_waves(
        self,
        prices: list[float] | pd.Series | np.ndarray,
        degree: WaveDegree = WaveDegree.INTERMEDIATE,
        sensitivity: int = 5,
        timestamps: Optional[list] = None,
    ) -> WaveCount:
        """Identify Elliott Wave patterns in price data.

        Analyzes price data to find impulse (5-wave) or corrective (3-wave)
        patterns and returns a validated wave count.

        Args:
            prices: Price data (typically closes or a combination)
            degree: Wave degree to analyze
            sensitivity: Pivot detection sensitivity
            timestamps: Optional timestamps for each price

        Returns:
            WaveCount with identified waves and validation status
        """
        if isinstance(prices, pd.Series):
            prices = prices.values
        prices = np.array(prices, dtype=float)

        # Find pivots
        pivots = self.fib.find_pivots(prices, sensitivity, timestamps)

        if len(pivots) < 2:
            return WaveCount(
                waves=[],
                wave_type=WaveType.IMPULSE,
                degree=degree,
                is_valid=False,
                violations=["Insufficient pivots to identify waves"],
                confidence=0.0,
            )

        # Determine overall trend
        first_pivot = pivots[0]
        last_pivot = pivots[-1]

        if last_pivot.price > first_pivot.price:
            trend = TrendDirection.UP
        elif last_pivot.price < first_pivot.price:
            trend = TrendDirection.DOWN
        else:
            trend = TrendDirection.SIDEWAYS

        # Try to identify impulse pattern first
        impulse_count = self._identify_impulse(pivots, degree, trend)
        if impulse_count.is_valid:
            return impulse_count

        # Fall back to corrective pattern
        corrective_count = self._identify_corrective(pivots, degree, trend)
        if corrective_count.is_valid:
            return corrective_count

        # Return the impulse count even if invalid (has more information)
        return impulse_count

    def count_waves_from_ohlcv(
        self,
        candles: list[OHLCV],
        degree: WaveDegree = WaveDegree.INTERMEDIATE,
        sensitivity: int = 5,
    ) -> WaveCount:
        """Count waves from OHLCV candlestick data.

        Args:
            candles: List of OHLCV candlesticks
            degree: Wave degree to analyze
            sensitivity: Pivot detection sensitivity

        Returns:
            WaveCount with identified waves
        """
        pivots = self.fib.find_pivots_from_ohlcv(candles, sensitivity)

        if len(pivots) < 2:
            return WaveCount(
                waves=[],
                wave_type=WaveType.IMPULSE,
                degree=degree,
                is_valid=False,
                violations=["Insufficient pivots to identify waves"],
                confidence=0.0,
            )

        # Determine trend
        first_pivot = pivots[0]
        last_pivot = pivots[-1]

        if last_pivot.price > first_pivot.price:
            trend = TrendDirection.UP
        elif last_pivot.price < first_pivot.price:
            trend = TrendDirection.DOWN
        else:
            trend = TrendDirection.SIDEWAYS

        # Try impulse first, then corrective
        impulse_count = self._identify_impulse(pivots, degree, trend)
        if impulse_count.is_valid:
            return impulse_count

        corrective_count = self._identify_corrective(pivots, degree, trend)
        return corrective_count if corrective_count.is_valid else impulse_count

    def _identify_impulse(
        self,
        pivots: list[Pivot],
        degree: WaveDegree,
        trend: TrendDirection,
    ) -> WaveCount:
        """Identify a 5-wave impulse pattern.

        For an uptrend: Low(0) -> High(1) -> Low(2) -> High(3) -> Low(4) -> High(5)
        For a downtrend: High(0) -> Low(1) -> High(2) -> Low(3) -> High(4) -> Low(5)
        """
        waves: list[Wave] = []
        violations: list[str] = []

        # Need at least 6 pivots for 5 waves
        if len(pivots) < 6:
            return WaveCount(
                waves=[],
                wave_type=WaveType.IMPULSE,
                degree=degree,
                is_valid=False,
                violations=["Need at least 6 pivots for impulse pattern"],
                confidence=0.0,
            )

        # Select pivots based on trend direction
        # For uptrend, start with a low; for downtrend, start with a high
        if trend == TrendDirection.UP:
            start_type = PivotType.LOW
        else:
            start_type = PivotType.HIGH

        # Find alternating pivots starting with the correct type
        selected_pivots: list[Pivot] = []
        expected_type = start_type

        for pivot in pivots:
            if pivot.pivot_type == expected_type:
                selected_pivots.append(pivot)
                expected_type = (
                    PivotType.HIGH if expected_type == PivotType.LOW else PivotType.LOW
                )

            if len(selected_pivots) >= 6:
                break

        if len(selected_pivots) < 6:
            return WaveCount(
                waves=[],
                wave_type=WaveType.IMPULSE,
                degree=degree,
                is_valid=False,
                violations=["Cannot find alternating pivots for impulse"],
                confidence=0.0,
            )

        # Create waves from pivots
        wave_labels = [
            WaveLabel.ONE,
            WaveLabel.TWO,
            WaveLabel.THREE,
            WaveLabel.FOUR,
            WaveLabel.FIVE,
        ]

        for i, label in enumerate(wave_labels):
            start = selected_pivots[i]
            end = selected_pivots[i + 1]

            waves.append(
                Wave(
                    label=label,
                    start_index=start.index,
                    end_index=end.index,
                    start_price=start.price,
                    end_price=end.price,
                    start_time=start.timestamp,
                    end_time=end.timestamp,
                    degree=degree,
                    wave_type=WaveType.IMPULSE,
                )
            )

        # Validate the wave count
        is_valid, violations = self.validate_count(
            WaveCount(
                waves=waves,
                wave_type=WaveType.IMPULSE,
                degree=degree,
                is_valid=True,
                violations=[],
                confidence=0.0,
            )
        )

        # Calculate confidence based on Fibonacci relationships
        confidence = self._calculate_confidence(waves)

        return WaveCount(
            waves=waves,
            wave_type=WaveType.IMPULSE,
            degree=degree,
            is_valid=is_valid,
            violations=violations,
            confidence=confidence,
        )

    def _identify_corrective(
        self,
        pivots: list[Pivot],
        degree: WaveDegree,
        trend: TrendDirection,
    ) -> WaveCount:
        """Identify a 3-wave corrective (A-B-C) pattern."""
        waves: list[Wave] = []

        # Need at least 4 pivots for 3 waves
        if len(pivots) < 4:
            return WaveCount(
                waves=[],
                wave_type=WaveType.CORRECTIVE,
                degree=degree,
                is_valid=False,
                violations=["Need at least 4 pivots for corrective pattern"],
                confidence=0.0,
            )

        # For a corrective pattern, we look for the opposite of the prior trend
        # Downward correction: High -> Low -> High -> Low (A-B-C)
        # Upward correction: Low -> High -> Low -> High (A-B-C)
        if trend == TrendDirection.DOWN:
            start_type = PivotType.HIGH  # Correction starts from high
        else:
            start_type = PivotType.LOW  # Correction starts from low

        selected_pivots: list[Pivot] = []
        expected_type = start_type

        for pivot in pivots:
            if pivot.pivot_type == expected_type:
                selected_pivots.append(pivot)
                expected_type = (
                    PivotType.HIGH if expected_type == PivotType.LOW else PivotType.LOW
                )

            if len(selected_pivots) >= 4:
                break

        if len(selected_pivots) < 4:
            return WaveCount(
                waves=[],
                wave_type=WaveType.CORRECTIVE,
                degree=degree,
                is_valid=False,
                violations=["Cannot find alternating pivots for correction"],
                confidence=0.0,
            )

        wave_labels = [WaveLabel.A, WaveLabel.B, WaveLabel.C]

        for i, label in enumerate(wave_labels):
            start = selected_pivots[i]
            end = selected_pivots[i + 1]

            waves.append(
                Wave(
                    label=label,
                    start_index=start.index,
                    end_index=end.index,
                    start_price=start.price,
                    end_price=end.price,
                    start_time=start.timestamp,
                    end_time=end.timestamp,
                    degree=degree,
                    wave_type=WaveType.CORRECTIVE,
                )
            )

        # Basic validation for corrective
        violations: list[str] = []

        # Wave B should not exceed the start of Wave A
        wave_a = waves[0]
        wave_b = waves[1]

        if trend == TrendDirection.DOWN:
            # Downward correction, B should not exceed A's start
            if wave_b.end_price > wave_a.start_price:
                violations.append("Wave B exceeds Wave A start")
        else:
            # Upward correction, B should not exceed A's start
            if wave_b.end_price < wave_a.start_price:
                violations.append("Wave B exceeds Wave A start")

        confidence = self._calculate_corrective_confidence(waves)

        return WaveCount(
            waves=waves,
            wave_type=WaveType.CORRECTIVE,
            degree=degree,
            is_valid=len(violations) == 0,
            violations=violations,
            confidence=confidence,
        )

    def validate_count(
        self,
        wave_count: WaveCount,
    ) -> tuple[bool, list[str]]:
        """Validate a wave count against Elliott Wave rules.

        Rules enforced:
        1. Wave 2 cannot retrace more than 100% of Wave 1
        2. Wave 3 cannot be the shortest of Waves 1, 3, 5
        3. Wave 4 cannot enter the price territory of Wave 1

        Args:
            wave_count: WaveCount to validate

        Returns:
            Tuple of (is_valid, list of violations)
        """
        violations: list[str] = []

        if wave_count.wave_type != WaveType.IMPULSE:
            # Different rules for corrective patterns
            return True, []

        if len(wave_count.waves) < 5:
            violations.append("Incomplete impulse pattern")
            return False, violations

        waves = {w.label: w for w in wave_count.waves}

        wave_1 = waves.get(WaveLabel.ONE)
        wave_2 = waves.get(WaveLabel.TWO)
        wave_3 = waves.get(WaveLabel.THREE)
        wave_4 = waves.get(WaveLabel.FOUR)
        wave_5 = waves.get(WaveLabel.FIVE)

        if not all([wave_1, wave_2, wave_3, wave_4, wave_5]):
            violations.append("Missing waves in impulse pattern")
            return False, violations

        # Rule 1: Wave 2 cannot retrace more than 100% of Wave 1
        wave_1_size = abs(wave_1.price_change)
        wave_2_retracement = abs(wave_2.price_change)

        if wave_2_retracement >= wave_1_size:
            violations.append(
                f"Wave 2 retraces {wave_2_retracement/wave_1_size*100:.1f}% "
                "of Wave 1 (must be < 100%)"
            )

        # Rule 2: Wave 3 cannot be the shortest impulse wave
        wave_3_size = abs(wave_3.price_change)
        wave_5_size = abs(wave_5.price_change)

        if wave_3_size < wave_1_size and wave_3_size < wave_5_size:
            violations.append(
                "Wave 3 is the shortest wave (violation of core rule)"
            )

        # Rule 3: Wave 4 cannot enter Wave 1 price territory
        # For uptrend: Wave 4 low cannot go below Wave 1 high
        # For downtrend: Wave 4 high cannot go above Wave 1 low
        is_uptrend = wave_1.direction == TrendDirection.UP

        if is_uptrend:
            wave_1_high = wave_1.end_price
            wave_4_low = min(wave_4.start_price, wave_4.end_price)
            if wave_4_low < wave_1_high:
                violations.append(
                    f"Wave 4 ({wave_4_low:.2f}) enters Wave 1 territory ({wave_1_high:.2f})"
                )
        else:
            wave_1_low = wave_1.end_price
            wave_4_high = max(wave_4.start_price, wave_4.end_price)
            if wave_4_high > wave_1_low:
                violations.append(
                    f"Wave 4 ({wave_4_high:.2f}) enters Wave 1 territory ({wave_1_low:.2f})"
                )

        return len(violations) == 0, violations

    def project_wave(
        self,
        wave_count: WaveCount,
        current_price: Optional[float] = None,
    ) -> list[WaveProjection]:
        """Project targets for the next wave.

        Uses Fibonacci relationships to project where the next wave
        might terminate.

        Args:
            wave_count: Current wave count
            current_price: Current market price (optional)

        Returns:
            List of WaveProjection targets
        """
        projections: list[WaveProjection] = []

        if not wave_count.waves:
            return projections

        waves = {w.label: w for w in wave_count.waves}
        current_wave = wave_count.current_wave

        if wave_count.wave_type == WaveType.IMPULSE:
            projections = self._project_impulse_wave(waves, current_wave)
        else:
            projections = self._project_corrective_wave(waves, current_wave)

        # Set invalidation levels
        for proj in projections:
            proj.invalidation_price = self._get_invalidation_level(
                wave_count, proj.wave_label
            )

        return sorted(projections, key=lambda p: p.probability, reverse=True)

    def _project_impulse_wave(
        self,
        waves: dict[WaveLabel, Wave],
        current_wave: Optional[Wave],
    ) -> list[WaveProjection]:
        """Project targets for impulse waves."""
        projections: list[WaveProjection] = []

        if not current_wave:
            return projections

        wave_1 = waves.get(WaveLabel.ONE)

        if current_wave.label == WaveLabel.ONE:
            # Project Wave 2 - retracement of Wave 1
            for ratio in WAVE_2_RETRACEMENTS:
                if wave_1:
                    is_uptrend = wave_1.direction == TrendDirection.UP
                    if is_uptrend:
                        target = wave_1.end_price - abs(wave_1.price_change) * ratio
                    else:
                        target = wave_1.end_price + abs(wave_1.price_change) * ratio

                    prob = 0.6 if ratio in [0.5, 0.618] else 0.4
                    projections.append(
                        WaveProjection(
                            wave_label=WaveLabel.TWO,
                            target_price=target,
                            fib_ratio=ratio,
                            basis_wave=WaveLabel.ONE,
                            probability=prob,
                        )
                    )

        elif current_wave.label == WaveLabel.TWO:
            # Project Wave 3 - extension of Wave 1
            wave_2 = waves.get(WaveLabel.TWO)
            if wave_1 and wave_2:
                is_uptrend = wave_1.direction == TrendDirection.UP
                for ratio in WAVE_3_EXTENSIONS:
                    if is_uptrend:
                        target = wave_2.end_price + abs(wave_1.price_change) * ratio
                    else:
                        target = wave_2.end_price - abs(wave_1.price_change) * ratio

                    prob = 0.7 if ratio == 1.618 else 0.5
                    projections.append(
                        WaveProjection(
                            wave_label=WaveLabel.THREE,
                            target_price=target,
                            fib_ratio=ratio,
                            basis_wave=WaveLabel.ONE,
                            probability=prob,
                        )
                    )

        elif current_wave.label == WaveLabel.THREE:
            # Project Wave 4 - retracement of Wave 3
            wave_3 = waves.get(WaveLabel.THREE)
            if wave_3:
                is_uptrend = wave_3.direction == TrendDirection.UP
                for ratio in WAVE_4_RETRACEMENTS:
                    if is_uptrend:
                        target = wave_3.end_price - abs(wave_3.price_change) * ratio
                    else:
                        target = wave_3.end_price + abs(wave_3.price_change) * ratio

                    prob = 0.6 if ratio == 0.382 else 0.4
                    projections.append(
                        WaveProjection(
                            wave_label=WaveLabel.FOUR,
                            target_price=target,
                            fib_ratio=ratio,
                            basis_wave=WaveLabel.THREE,
                            probability=prob,
                        )
                    )

        elif current_wave.label == WaveLabel.FOUR:
            # Project Wave 5 - relative to Wave 1
            wave_4 = waves.get(WaveLabel.FOUR)
            if wave_1 and wave_4:
                is_uptrend = wave_1.direction == TrendDirection.UP
                for ratio in WAVE_5_EXTENSIONS:
                    if is_uptrend:
                        target = wave_4.end_price + abs(wave_1.price_change) * ratio
                    else:
                        target = wave_4.end_price - abs(wave_1.price_change) * ratio

                    prob = 0.6 if ratio == 1.0 else 0.4
                    projections.append(
                        WaveProjection(
                            wave_label=WaveLabel.FIVE,
                            target_price=target,
                            fib_ratio=ratio,
                            basis_wave=WaveLabel.ONE,
                            probability=prob,
                        )
                    )

        return projections

    def _project_corrective_wave(
        self,
        waves: dict[WaveLabel, Wave],
        current_wave: Optional[Wave],
    ) -> list[WaveProjection]:
        """Project targets for corrective waves."""
        projections: list[WaveProjection] = []

        if not current_wave:
            return projections

        wave_a = waves.get(WaveLabel.A)

        if current_wave.label == WaveLabel.A:
            # Project Wave B - typically retraces 50-78.6% of Wave A
            if wave_a:
                is_down = wave_a.direction == TrendDirection.DOWN
                for ratio in [0.382, 0.5, 0.618, 0.786]:
                    if is_down:
                        target = wave_a.end_price + abs(wave_a.price_change) * ratio
                    else:
                        target = wave_a.end_price - abs(wave_a.price_change) * ratio

                    prob = 0.5 if ratio in [0.5, 0.618] else 0.3
                    projections.append(
                        WaveProjection(
                            wave_label=WaveLabel.B,
                            target_price=target,
                            fib_ratio=ratio,
                            basis_wave=WaveLabel.A,
                            probability=prob,
                        )
                    )

        elif current_wave.label == WaveLabel.B:
            # Project Wave C - typically equals or extends Wave A
            wave_b = waves.get(WaveLabel.B)
            if wave_a and wave_b:
                is_down = wave_a.direction == TrendDirection.DOWN
                for ratio in WAVE_C_EXTENSIONS:
                    if is_down:
                        target = wave_b.end_price - abs(wave_a.price_change) * ratio
                    else:
                        target = wave_b.end_price + abs(wave_a.price_change) * ratio

                    prob = 0.6 if ratio == 1.0 else 0.4
                    projections.append(
                        WaveProjection(
                            wave_label=WaveLabel.C,
                            target_price=target,
                            fib_ratio=ratio,
                            basis_wave=WaveLabel.A,
                            probability=prob,
                        )
                    )

        return projections

    def _get_invalidation_level(
        self,
        wave_count: WaveCount,
        projecting_wave: WaveLabel,
    ) -> Optional[float]:
        """Get the price level that would invalidate a wave projection.

        Args:
            wave_count: Current wave count
            projecting_wave: The wave being projected

        Returns:
            Invalidation price level
        """
        waves = {w.label: w for w in wave_count.waves}

        if projecting_wave == WaveLabel.TWO:
            # Wave 2 invalidates if it retraces 100% of Wave 1
            wave_1 = waves.get(WaveLabel.ONE)
            if wave_1:
                return wave_1.start_price

        elif projecting_wave == WaveLabel.FOUR:
            # Wave 4 invalidates if it enters Wave 1 territory
            wave_1 = waves.get(WaveLabel.ONE)
            if wave_1:
                return wave_1.end_price

        elif projecting_wave == WaveLabel.B:
            # Wave B invalidates if it exceeds Wave A start
            wave_a = waves.get(WaveLabel.A)
            if wave_a:
                return wave_a.start_price

        return None

    def _calculate_confidence(self, waves: list[Wave]) -> float:
        """Calculate confidence score for impulse wave count.

        Based on how well the waves conform to typical Fibonacci relationships.
        """
        if len(waves) < 5:
            return 0.0

        confidence = 0.5  # Base confidence

        waves_dict = {w.label: w for w in waves}
        wave_1 = waves_dict.get(WaveLabel.ONE)
        wave_2 = waves_dict.get(WaveLabel.TWO)
        wave_3 = waves_dict.get(WaveLabel.THREE)
        wave_4 = waves_dict.get(WaveLabel.FOUR)

        if wave_1 and wave_2:
            # Check Wave 2 retracement
            w2_ret = abs(wave_2.price_change) / abs(wave_1.price_change)
            if 0.5 <= w2_ret <= 0.618:
                confidence += 0.15
            elif 0.382 <= w2_ret <= 0.786:
                confidence += 0.1

        if wave_1 and wave_3:
            # Check Wave 3 extension
            w3_ext = abs(wave_3.price_change) / abs(wave_1.price_change)
            if 1.5 <= w3_ext <= 1.8:
                confidence += 0.2
            elif 1.0 <= w3_ext <= 2.618:
                confidence += 0.1

        if wave_3 and wave_4:
            # Check Wave 4 retracement
            w4_ret = abs(wave_4.price_change) / abs(wave_3.price_change)
            if 0.236 <= w4_ret <= 0.5:
                confidence += 0.15

        return min(confidence, 1.0)

    def _calculate_corrective_confidence(self, waves: list[Wave]) -> float:
        """Calculate confidence score for corrective wave count."""
        if len(waves) < 3:
            return 0.0

        confidence = 0.4  # Base confidence for corrective

        waves_dict = {w.label: w for w in waves}
        wave_a = waves_dict.get(WaveLabel.A)
        wave_b = waves_dict.get(WaveLabel.B)
        wave_c = waves_dict.get(WaveLabel.C)

        if wave_a and wave_b:
            # Check Wave B retracement
            b_ret = abs(wave_b.price_change) / abs(wave_a.price_change)
            if 0.5 <= b_ret <= 0.786:
                confidence += 0.2

        if wave_a and wave_c:
            # Check Wave C relationship to Wave A
            c_ratio = abs(wave_c.price_change) / abs(wave_a.price_change)
            if 0.9 <= c_ratio <= 1.1:  # C equals A
                confidence += 0.25
            elif 1.5 <= c_ratio <= 1.8:  # C extends
                confidence += 0.15

        return min(confidence, 1.0)
