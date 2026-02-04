"""Fibonacci Analysis Module.

Implements Fibonacci retracement and extension analysis with:
- Automatic pivot point detection (swing highs/lows)
- Retracement level calculation
- Extension level calculation
- Multi-timeframe confluence zone detection
"""

from typing import Optional

import numpy as np
import pandas as pd

from .models import (
    ConfluenceZone,
    FibLevel,
    OHLCV,
    Pivot,
    PivotType,
    Timeframe,
)


# Standard Fibonacci ratios
RETRACEMENT_RATIOS = {
    0.0: "0%",
    0.236: "23.6%",
    0.382: "38.2%",
    0.5: "50%",
    0.618: "61.8%",
    0.786: "78.6%",
    1.0: "100%",
}

EXTENSION_RATIOS = {
    1.0: "100%",
    1.236: "123.6%",
    1.382: "138.2%",
    1.5: "150%",
    1.618: "161.8%",
    2.0: "200%",
    2.236: "223.6%",
    2.618: "261.8%",
    3.0: "300%",
    3.618: "361.8%",
    4.236: "423.6%",
}


class FibonacciAnalyzer:
    """Fibonacci retracement and extension analyzer.

    This class provides methods to:
    - Detect swing highs and lows (pivot points)
    - Calculate Fibonacci retracement levels
    - Calculate Fibonacci extension levels
    - Find confluence zones where multiple levels cluster
    """

    def __init__(
        self,
        retracement_ratios: Optional[dict[float, str]] = None,
        extension_ratios: Optional[dict[float, str]] = None,
    ):
        """Initialize the Fibonacci analyzer.

        Args:
            retracement_ratios: Custom retracement ratios. Defaults to standard.
            extension_ratios: Custom extension ratios. Defaults to standard.
        """
        self.retracement_ratios = retracement_ratios or RETRACEMENT_RATIOS
        self.extension_ratios = extension_ratios or EXTENSION_RATIOS

    def find_pivots(
        self,
        prices: list[float] | pd.Series | np.ndarray,
        sensitivity: int = 5,
        timestamps: Optional[list] = None,
    ) -> list[Pivot]:
        """Auto-detect swing highs and lows in price data.

        Uses a lookback/lookahead window to identify local maxima and minima.

        Args:
            prices: Price data (typically highs/lows or closes)
            sensitivity: Number of bars on each side to confirm pivot (default 5)
            timestamps: Optional timestamps for each price point

        Returns:
            List of Pivot objects sorted by index
        """
        if isinstance(prices, pd.Series):
            prices = prices.values
        prices = np.array(prices, dtype=float)

        if len(prices) < (2 * sensitivity + 1):
            return []

        pivots: list[Pivot] = []
        n = len(prices)

        for i in range(sensitivity, n - sensitivity):
            # Check for swing high
            is_high = True
            for j in range(1, sensitivity + 1):
                if prices[i] <= prices[i - j] or prices[i] <= prices[i + j]:
                    is_high = False
                    break

            if is_high:
                timestamp = timestamps[i] if timestamps else None
                pivots.append(
                    Pivot(
                        index=i,
                        price=float(prices[i]),
                        timestamp=timestamp,
                        pivot_type=PivotType.HIGH,
                        strength=sensitivity,
                    )
                )
                continue

            # Check for swing low
            is_low = True
            for j in range(1, sensitivity + 1):
                if prices[i] >= prices[i - j] or prices[i] >= prices[i + j]:
                    is_low = False
                    break

            if is_low:
                timestamp = timestamps[i] if timestamps else None
                pivots.append(
                    Pivot(
                        index=i,
                        price=float(prices[i]),
                        timestamp=timestamp,
                        pivot_type=PivotType.LOW,
                        strength=sensitivity,
                    )
                )

        return sorted(pivots, key=lambda p: p.index)

    def find_pivots_from_ohlcv(
        self,
        candles: list[OHLCV],
        sensitivity: int = 5,
    ) -> list[Pivot]:
        """Find pivots from OHLCV data using highs for swing highs, lows for swing lows.

        Args:
            candles: List of OHLCV candlestick data
            sensitivity: Number of bars on each side to confirm pivot

        Returns:
            List of Pivot objects
        """
        if len(candles) < (2 * sensitivity + 1):
            return []

        pivots: list[Pivot] = []
        n = len(candles)

        for i in range(sensitivity, n - sensitivity):
            # Check for swing high using highs
            is_high = True
            for j in range(1, sensitivity + 1):
                if (
                    candles[i].high <= candles[i - j].high
                    or candles[i].high <= candles[i + j].high
                ):
                    is_high = False
                    break

            if is_high:
                pivots.append(
                    Pivot(
                        index=i,
                        price=candles[i].high,
                        timestamp=candles[i].timestamp,
                        pivot_type=PivotType.HIGH,
                        strength=sensitivity,
                    )
                )

            # Check for swing low using lows
            is_low = True
            for j in range(1, sensitivity + 1):
                if (
                    candles[i].low >= candles[i - j].low
                    or candles[i].low >= candles[i + j].low
                ):
                    is_low = False
                    break

            if is_low:
                pivots.append(
                    Pivot(
                        index=i,
                        price=candles[i].low,
                        timestamp=candles[i].timestamp,
                        pivot_type=PivotType.LOW,
                        strength=sensitivity,
                    )
                )

        return sorted(pivots, key=lambda p: p.index)

    def retracements(self, high: float, low: float) -> list[FibLevel]:
        """Calculate Fibonacci retracement levels between two price points.

        Retracements measure how much a move retraces before continuing.
        For an uptrend: levels are measured from low to high.
        For a downtrend: levels are measured from high to low.

        Args:
            high: The swing high price
            low: The swing low price

        Returns:
            List of FibLevel objects for each retracement level
        """
        if high <= low:
            raise ValueError("High must be greater than low")

        range_size = high - low
        levels: list[FibLevel] = []

        for ratio, label in self.retracement_ratios.items():
            # Retracements are measured from the high going down
            level = high - (range_size * ratio)
            levels.append(
                FibLevel(
                    ratio=ratio,
                    level=level,
                    label=label,
                    is_retracement=True,
                )
            )

        return sorted(levels, key=lambda x: x.level, reverse=True)

    def extensions(
        self,
        pivot1: float,
        pivot2: float,
        pivot3: float,
    ) -> list[FibLevel]:
        """Calculate Fibonacci extension levels for wave projections.

        Extensions project where a move might extend to based on a prior move.
        Uses three points: start of first move, end of first move (retracement start),
        and end of retracement.

        For bullish extension (uptrend):
            - pivot1: Start of move (swing low)
            - pivot2: End of move (swing high)
            - pivot3: End of retracement (higher low)

        For bearish extension (downtrend):
            - pivot1: Start of move (swing high)
            - pivot2: End of move (swing low)
            - pivot3: End of retracement (lower high)

        Args:
            pivot1: First pivot price (start of impulse)
            pivot2: Second pivot price (end of impulse / start of correction)
            pivot3: Third pivot price (end of correction)

        Returns:
            List of FibLevel objects for each extension level
        """
        # Calculate the impulse move
        impulse = abs(pivot2 - pivot1)

        # Determine direction
        is_bullish = pivot2 > pivot1

        levels: list[FibLevel] = []

        for ratio, label in self.extension_ratios.items():
            if is_bullish:
                # Project up from pivot3
                level = pivot3 + (impulse * ratio)
            else:
                # Project down from pivot3
                level = pivot3 - (impulse * ratio)

            levels.append(
                FibLevel(
                    ratio=ratio,
                    level=level,
                    label=label,
                    is_retracement=False,
                )
            )

        if is_bullish:
            return sorted(levels, key=lambda x: x.level)
        return sorted(levels, key=lambda x: x.level, reverse=True)

    def clusters(
        self,
        prices_by_timeframe: dict[str | Timeframe, list[float] | pd.Series],
        sensitivity: int = 5,
        zone_threshold: float = 0.005,
        min_levels: int = 2,
    ) -> list[ConfluenceZone]:
        """Find confluence zones where multiple Fibonacci levels cluster.

        Analyzes multiple timeframes to find areas where Fibonacci levels
        from different swings align, creating stronger support/resistance zones.

        Args:
            prices_by_timeframe: Dict of timeframe -> price data
            sensitivity: Pivot detection sensitivity
            zone_threshold: Max distance (as % of price) to consider levels clustered
            min_levels: Minimum number of levels required for a confluence zone

        Returns:
            List of ConfluenceZone objects sorted by strength
        """
        all_levels: list[tuple[FibLevel, str]] = []

        for timeframe, prices in prices_by_timeframe.items():
            tf_str = timeframe.value if isinstance(timeframe, Timeframe) else timeframe

            if isinstance(prices, pd.Series):
                prices = prices.values
            prices = np.array(prices, dtype=float)

            if len(prices) < (2 * sensitivity + 1):
                continue

            # Find pivots
            pivots = self.find_pivots(prices, sensitivity)

            # Get highs and lows
            highs = [p for p in pivots if p.pivot_type == PivotType.HIGH]
            lows = [p for p in pivots if p.pivot_type == PivotType.LOW]

            # Calculate retracements between consecutive high-low pairs
            for i in range(len(pivots) - 1):
                p1, p2 = pivots[i], pivots[i + 1]
                if p1.pivot_type == PivotType.HIGH and p2.pivot_type == PivotType.LOW:
                    levels = self.retracements(p1.price, p2.price)
                    for lvl in levels:
                        all_levels.append((lvl, tf_str))
                elif p1.pivot_type == PivotType.LOW and p2.pivot_type == PivotType.HIGH:
                    levels = self.retracements(p2.price, p1.price)
                    for lvl in levels:
                        all_levels.append((lvl, tf_str))

        if not all_levels:
            return []

        # Sort levels by price
        all_levels.sort(key=lambda x: x[0].level)

        # Find clusters
        zones: list[ConfluenceZone] = []
        used = set()

        for i, (level, tf) in enumerate(all_levels):
            if i in used:
                continue

            cluster_levels: list[FibLevel] = [level]
            cluster_timeframes: set[str] = {tf}
            used.add(i)

            # Find nearby levels
            for j, (other_level, other_tf) in enumerate(all_levels):
                if j in used:
                    continue

                # Check if within threshold
                avg_price = (level.level + other_level.level) / 2
                distance = abs(level.level - other_level.level) / avg_price

                if distance <= zone_threshold:
                    cluster_levels.append(other_level)
                    cluster_timeframes.add(other_tf)
                    used.add(j)

            # Only create zone if enough levels cluster
            if len(cluster_levels) >= min_levels:
                prices = [l.level for l in cluster_levels]
                zones.append(
                    ConfluenceZone(
                        low=min(prices),
                        high=max(prices),
                        strength=len(cluster_levels),
                        levels=cluster_levels,
                        timeframes=list(cluster_timeframes),
                    )
                )

        return sorted(zones, key=lambda z: z.strength, reverse=True)

    def get_nearest_level(
        self,
        price: float,
        levels: list[FibLevel],
    ) -> tuple[Optional[FibLevel], Optional[FibLevel]]:
        """Find the nearest support and resistance levels.

        Args:
            price: Current price
            levels: List of Fibonacci levels

        Returns:
            Tuple of (nearest support below, nearest resistance above)
        """
        support: Optional[FibLevel] = None
        resistance: Optional[FibLevel] = None

        sorted_levels = sorted(levels, key=lambda x: x.level)

        for level in sorted_levels:
            if level.level < price:
                support = level
            elif level.level > price and resistance is None:
                resistance = level

        return support, resistance

    def calculate_retracement_depth(
        self,
        high: float,
        low: float,
        current: float,
    ) -> tuple[float, str]:
        """Calculate how deep the current retracement is.

        Args:
            high: Swing high price
            low: Swing low price
            current: Current price

        Returns:
            Tuple of (retracement ratio, nearest fib level label)
        """
        if high <= low:
            raise ValueError("High must be greater than low")

        range_size = high - low
        retracement = (high - current) / range_size

        # Find nearest standard ratio
        nearest_ratio = min(
            self.retracement_ratios.keys(), key=lambda r: abs(r - retracement)
        )

        return retracement, self.retracement_ratios[nearest_ratio]
