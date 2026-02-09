"""Historical data manager for tournament real-data mode.

Fetches real market data via MarketDataProvider, randomly selects a contiguous
time window, and slices it into training (generations 1..N-1) and exam
(generation N) segments so all agents compete on the same price history.
"""

import random
from dataclasses import dataclass, field
from datetime import datetime

import structlog

from ..services.market_data.models import OHLCV, Timeframe
from ..services.market_data.provider import MarketDataProvider

logger = structlog.get_logger(__name__)

# Map string timeframe codes to Timeframe enum values
_TIMEFRAME_MAP: dict[str, Timeframe] = {
    "1m": Timeframe.MINUTE_1,
    "5m": Timeframe.MINUTE_5,
    "15m": Timeframe.MINUTE_15,
    "30m": Timeframe.MINUTE_30,
    "1h": Timeframe.HOUR_1,
    "4h": Timeframe.HOUR_4,
    "1d": Timeframe.DAY_1,
    "1w": Timeframe.WEEK_1,
    "1M": Timeframe.MONTH_1,
}


@dataclass
class TimeWindows:
    """Time windows selected for a tournament's real-data run."""

    training_start: datetime
    training_end: datetime
    exam_start: datetime
    exam_end: datetime
    warmup_bars: int
    training_bars: int
    exam_bars: int

    def to_dict(self) -> dict:
        return {
            "training_start": self.training_start.isoformat(),
            "training_end": self.training_end.isoformat(),
            "exam_start": self.exam_start.isoformat(),
            "exam_end": self.exam_end.isoformat(),
            "warmup_bars": self.warmup_bars,
            "training_bars": self.training_bars,
            "exam_bars": self.exam_bars,
        }


class HistoricalDataManager:
    """Manages fetching and slicing real historical data for tournaments.

    Flow:
        1. ``initialize()`` fetches a large contiguous block of real bars
           for each symbol, then randomly picks a sub-window.
        2. ``get_data_for_generation()`` returns the appropriate slice:
           - Generations 1..N-1 (training): all agents replay the same
             training window including warmup bars.
           - Generation N (exam / final): agents trade on unseen data that
             immediately follows the training window.
    """

    def __init__(self) -> None:
        self._provider = MarketDataProvider()
        self._all_bars: dict[str, list[OHLCV]] = {}
        self._training_bars: dict[str, list[OHLCV]] = {}
        self._exam_bars: dict[str, list[OHLCV]] = {}
        self._time_windows: TimeWindows | None = None
        self._initialized = False

    @property
    def time_windows(self) -> TimeWindows | None:
        return self._time_windows

    async def initialize(
        self,
        symbols: list[str],
        bars_per_generation: int,
        max_generations: int,
        warmup_bars: int = 50,
        timeframe: str = "1h",
        seed: int | None = None,
    ) -> TimeWindows:
        """Fetch real data and select a random time window.

        The total data needed is::

            warmup_bars + bars_per_generation  (training)
            + bars_per_generation              (exam)

        We fetch more than needed and randomly pick a starting offset
        so each tournament sees a different market period.

        Args:
            symbols: List of ticker symbols to fetch.
            bars_per_generation: Number of bars each generation trades on.
            max_generations: Total generations in the tournament.
            warmup_bars: Extra leading bars for indicator warm-up.
            timeframe: Bar interval string (e.g. "1h", "1d").
            seed: Random seed for reproducible window selection.

        Returns:
            The selected ``TimeWindows``.

        Raises:
            ValueError: If insufficient data is available.
        """
        tf = _TIMEFRAME_MAP.get(timeframe)
        if tf is None:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        training_bars = warmup_bars + bars_per_generation
        exam_bars = bars_per_generation
        total_needed = training_bars + exam_bars

        # Fetch extra bars so we have room to pick a random offset.
        # Request 3x what we need (capped at 5000 for API limits).
        fetch_count = min(total_needed * 3, 5000)
        fetch_count = max(fetch_count, total_needed)

        rng = random.Random(seed)

        # Fetch data for all symbols
        min_available = fetch_count
        for symbol in symbols:
            logger.info(
                "fetching_historical_data",
                symbol=symbol,
                timeframe=timeframe,
                bars_requested=fetch_count,
            )
            bars = await self._provider.get_historical(
                symbol=symbol,
                timeframe=tf,
                bars=fetch_count,
            )
            if len(bars) < total_needed:
                raise ValueError(
                    f"Insufficient data for {symbol}: got {len(bars)} bars, "
                    f"need at least {total_needed} "
                    f"({warmup_bars} warmup + {bars_per_generation} training "
                    f"+ {bars_per_generation} exam)"
                )
            self._all_bars[symbol] = bars
            min_available = min(min_available, len(bars))

            # Check for data gaps (>2x expected interval between bars)
            gap_count = 0
            for i in range(1, len(bars)):
                dt = (bars[i].timestamp - bars[i - 1].timestamp).total_seconds()
                expected = self._expected_interval_seconds(tf)
                if dt > expected * 3:
                    gap_count += 1
            if gap_count > 0:
                logger.warning(
                    "data_gaps_detected",
                    symbol=symbol,
                    gap_count=gap_count,
                    total_bars=len(bars),
                )

        # Randomly select start offset
        max_offset = min_available - total_needed
        offset = rng.randint(0, max_offset) if max_offset > 0 else 0

        # Slice data for each symbol
        for symbol in symbols:
            bars = self._all_bars[symbol]
            self._training_bars[symbol] = bars[offset : offset + training_bars]
            self._exam_bars[symbol] = bars[
                offset + training_bars : offset + training_bars + exam_bars
            ]

        # Build time windows from the first symbol's timestamps
        first_symbol = symbols[0]
        train_data = self._training_bars[first_symbol]
        exam_data = self._exam_bars[first_symbol]

        self._time_windows = TimeWindows(
            training_start=train_data[0].timestamp,
            training_end=train_data[-1].timestamp,
            exam_start=exam_data[0].timestamp,
            exam_end=exam_data[-1].timestamp,
            warmup_bars=warmup_bars,
            training_bars=training_bars,
            exam_bars=exam_bars,
        )
        self._initialized = True

        logger.info(
            "historical_data_initialized",
            symbols=symbols,
            training_period=f"{self._time_windows.training_start} -> {self._time_windows.training_end}",
            exam_period=f"{self._time_windows.exam_start} -> {self._time_windows.exam_end}",
            training_bars=training_bars,
            exam_bars=exam_bars,
            offset=offset,
        )

        return self._time_windows

    def get_data_for_generation(
        self,
        generation_num: int,
        max_generations: int,
    ) -> tuple[dict[str, list[OHLCV]], str]:
        """Return price data and phase label for a given generation.

        Args:
            generation_num: Current generation number (1-indexed).
            max_generations: Total number of generations.

        Returns:
            Tuple of (price_data dict, phase label).
            Phase is ``"training"`` for generations 1..N-1, ``"exam"`` for N.

        Raises:
            RuntimeError: If ``initialize()`` has not been called.
        """
        if not self._initialized:
            raise RuntimeError("HistoricalDataManager.initialize() must be called first")

        is_exam = generation_num == max_generations

        if is_exam:
            return dict(self._exam_bars), "exam"
        else:
            return dict(self._training_bars), "training"

    @staticmethod
    def _expected_interval_seconds(tf: Timeframe) -> float:
        """Expected seconds between consecutive bars for a timeframe."""
        mapping = {
            Timeframe.MINUTE_1: 60,
            Timeframe.MINUTE_5: 300,
            Timeframe.MINUTE_15: 900,
            Timeframe.MINUTE_30: 1800,
            Timeframe.HOUR_1: 3600,
            Timeframe.HOUR_4: 14400,
            Timeframe.DAY_1: 86400,
            Timeframe.WEEK_1: 604800,
            Timeframe.MONTH_1: 2592000,
        }
        return mapping.get(tf, 3600)
