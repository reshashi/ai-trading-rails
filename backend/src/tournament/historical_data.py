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

    async def initialize_with_dates(
        self,
        symbols: list[str],
        start_date: str,
        end_date: str,
        timeframe: str = "1h",
        warmup_bars: int = 50,
    ) -> TimeWindows:
        """Fetch real data for a specific date range.

        Args:
            symbols: List of ticker symbols.
            start_date: ISO date string (e.g. "2025-06-01").
            end_date: ISO date string (e.g. "2025-12-31").
            timeframe: Bar interval string.
            warmup_bars: Extra leading bars for indicator warm-up.

        Returns:
            The TimeWindows for this date range.
        """
        from datetime import datetime as dt

        tf = _TIMEFRAME_MAP.get(timeframe)
        if tf is None:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        start_dt = dt.fromisoformat(start_date)
        end_dt = dt.fromisoformat(end_date)
        if end_dt <= start_dt:
            raise ValueError("end_date must be after start_date")

        # Estimate bars needed
        interval_seconds = self._expected_interval_seconds(tf)
        total_seconds = (end_dt - start_dt).total_seconds()
        estimated_bars = int(total_seconds / interval_seconds) + warmup_bars + 50

        # Fetch data
        for symbol in symbols:
            logger.info(
                "fetching_historical_data_for_dates",
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
                estimated_bars=estimated_bars,
            )
            bars = await self._provider.get_historical(
                symbol=symbol,
                timeframe=tf,
                bars=min(estimated_bars, 5000),
            )
            if len(bars) < warmup_bars + 10:
                raise ValueError(
                    f"Insufficient data for {symbol}: got {len(bars)} bars"
                )
            self._all_bars[symbol] = bars

        # Filter bars to the date range (with warmup prepended)
        for symbol in symbols:
            all_bars = self._all_bars[symbol]
            # Find the index where start_date begins
            warmup_start_idx = 0
            for i, bar in enumerate(all_bars):
                if bar.timestamp >= start_dt:
                    warmup_start_idx = max(0, i - warmup_bars)
                    break

            # Find the end index
            end_idx = len(all_bars)
            for i, bar in enumerate(all_bars):
                if bar.timestamp > end_dt:
                    end_idx = i
                    break

            self._training_bars[symbol] = all_bars[warmup_start_idx:end_idx]
            # Use the same data for exam (no separate exam window in date mode)
            self._exam_bars[symbol] = all_bars[warmup_start_idx:end_idx]

        first_symbol = symbols[0]
        train_data = self._training_bars[first_symbol]
        if len(train_data) < 2:
            raise ValueError("Not enough bars in the specified date range")

        self._time_windows = TimeWindows(
            training_start=train_data[0].timestamp,
            training_end=train_data[-1].timestamp,
            exam_start=train_data[0].timestamp,
            exam_end=train_data[-1].timestamp,
            warmup_bars=warmup_bars,
            training_bars=len(train_data),
            exam_bars=len(train_data),
        )
        self._initialized = True

        logger.info(
            "historical_data_initialized_with_dates",
            symbols=symbols,
            period=f"{self._time_windows.training_start} -> {self._time_windows.training_end}",
            bars=len(train_data),
        )

        return self._time_windows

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
