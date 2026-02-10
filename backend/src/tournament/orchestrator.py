"""Tournament orchestrator -- the main evolutionary tournament lifecycle.

Orchestrates the full cycle:
1. Create tournament with hypothesis and config
2. Generate diverse initial strategies (Generation 1)
3. Spawn agents with those strategies
4. Run simulated trading for the configured duration
5. Evaluate and rank all agents
6. Cull bottom 90%, extract learnings
7. Evolve strategies from survivors + knowledge
8. Repeat for next generation
9. After final generation, distill all learnings and terminate

The orchestrator works entirely in-memory (no DB dependency).
The API layer handles persistence.
"""

import math
import statistics
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID, uuid4

import structlog

from ..agents.types import AgentConfig, PerformanceSummary
from ..services.market_data.models import OHLCV, Timeframe
from ..services.market_data.service import MockMarketDataService
from .generator import StrategyGenerator
from .historical_data import HistoricalDataManager
from .knowledge import KnowledgeBase
from .models import (
    AgentBarState,
    AgentSimState,
    BarSnapshot,
    GenerationResult,
    GenerationStatus,
    SimulatedPosition,
    SimulatedTrade,
    TournamentConfig,
    TournamentStatus,
)
from .options_chain import OptionsChainSimulator
from .selector import TournamentSelector

logger = structlog.get_logger(__name__)

# Quantize helpers
_Q2 = Decimal("0.01")
_Q8 = Decimal("0.00000001")

# ---------------------------------------------------------------------------
# Technical indicator helpers used inside the simulation loop.
# These are lightweight, pure-Python implementations that operate on lists
# of float to avoid importing the heavy pandas-based TechnicalIndicators
# during every bar evaluation.
# ---------------------------------------------------------------------------


def _sma(prices: list[float], period: int) -> float | None:
    """Simple moving average of the last `period` values."""
    if len(prices) < period:
        return None
    return sum(prices[-period:]) / period


def _ema(prices: list[float], period: int) -> float | None:
    """Exponential moving average (full recalculation)."""
    if len(prices) < period:
        return None
    multiplier = 2.0 / (period + 1)
    ema_val = sum(prices[:period]) / period
    for price in prices[period:]:
        ema_val = (price - ema_val) * multiplier + ema_val
    return ema_val


def _rsi(prices: list[float], period: int = 14) -> float | None:
    """Relative Strength Index."""
    if len(prices) < period + 1:
        return None
    deltas = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
    gains = [d if d > 0 else 0.0 for d in deltas]
    losses = [-d if d < 0 else 0.0 for d in deltas]

    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _bollinger_bands(
    prices: list[float], period: int = 20, std_dev: float = 2.0
) -> tuple[float | None, float | None, float | None]:
    """Returns (upper, middle, lower) Bollinger Bands."""
    if len(prices) < period:
        return None, None, None
    window = prices[-period:]
    middle = sum(window) / period
    variance = sum((p - middle) ** 2 for p in window) / period
    std = math.sqrt(variance)
    return middle + std_dev * std, middle, middle - std_dev * std


def _highest_high(prices: list[float], period: int) -> float | None:
    """Highest value in last `period` bars."""
    if len(prices) < period:
        return None
    return max(prices[-period:])


def _lowest_low(prices: list[float], period: int) -> float | None:
    """Lowest value in last `period` bars."""
    if len(prices) < period:
        return None
    return min(prices[-period:])


def _stochastic_k(
    highs: list[float], lows: list[float], closes: list[float], period: int = 14
) -> float | None:
    """Stochastic %K."""
    if len(closes) < period:
        return None
    hh = max(highs[-period:])
    ll = min(lows[-period:])
    if hh == ll:
        return 50.0
    return ((closes[-1] - ll) / (hh - ll)) * 100.0


def _atr(
    highs: list[float], lows: list[float], closes: list[float], period: int = 14
) -> float | None:
    """Average True Range."""
    if len(closes) < period + 1:
        return None
    trs: list[float] = []
    for i in range(1, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        trs.append(tr)
    if len(trs) < period:
        return None
    return sum(trs[-period:]) / period


def _ema_series(prices: list[float], period: int) -> list[float]:
    """Compute a full EMA series incrementally in O(n)."""
    if len(prices) < period:
        return []
    multiplier = 2.0 / (period + 1)
    ema = [sum(prices[:period]) / period]
    for p in prices[period:]:
        ema.append((p - ema[-1]) * multiplier + ema[-1])
    return ema


def _macd(
    prices: list[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[float | None, float | None]:
    """Returns (macd_line, signal_line) computed incrementally in O(n)."""
    if len(prices) < slow:
        return None, None

    fast_ema = _ema_series(prices, fast)
    slow_ema = _ema_series(prices, slow)

    # Align: fast_ema starts at index (fast-1), slow_ema starts at index (slow-1).
    # We need MACD values starting from when slow EMA becomes valid.
    # fast_ema has (len(prices) - fast + 1) values, slow_ema has (len(prices) - slow + 1).
    # Offset fast_ema to align with slow_ema.
    offset = slow - fast
    macd_line_series = [
        fast_ema[offset + i] - slow_ema[i] for i in range(len(slow_ema))
    ]

    if not macd_line_series:
        return None, None

    macd_val = macd_line_series[-1]

    if len(macd_line_series) < signal:
        return macd_val, macd_val

    signal_series = _ema_series(macd_line_series, signal)
    sig_val = signal_series[-1] if signal_series else macd_val
    return macd_val, sig_val


# ---------------------------------------------------------------------------
# Signal evaluator
# ---------------------------------------------------------------------------


class _SignalEvaluator:
    """Evaluates entry/exit signal configs against price history."""

    def __init__(
        self,
        closes: list[float],
        highs: list[float],
        lows: list[float],
        volumes: list[float],
    ):
        self.closes = closes
        self.highs = highs
        self.lows = lows
        self.volumes = volumes

    def check_signal(self, signal: dict[str, Any]) -> bool:
        """Check if a single signal condition is met on the latest bar."""
        sig_type = signal.get("type", "")

        if sig_type == "ma_crossover":
            return self._check_ma_crossover(signal)
        elif sig_type == "macd_crossover":
            return self._check_macd_crossover(signal)
        elif sig_type == "adx_strength":
            return self._check_adx_strength(signal)
        elif sig_type == "rsi_oversold":
            return self._check_rsi_level(signal, mode="oversold")
        elif sig_type == "rsi_overbought":
            return self._check_rsi_level(signal, mode="overbought")
        elif sig_type == "bollinger_touch":
            return self._check_bollinger_touch(signal)
        elif sig_type == "stochastic_oversold":
            return self._check_stochastic(signal, mode="oversold")
        elif sig_type == "stochastic_overbought":
            return self._check_stochastic(signal, mode="overbought")
        elif sig_type == "price_breakout":
            return self._check_price_breakout(signal)
        elif sig_type == "price_breakdown":
            return self._check_price_breakdown(signal)
        elif sig_type == "volume_breakout":
            return self._check_volume_breakout(signal)
        elif sig_type == "atr_breakout":
            return self._check_atr_breakout(signal)
        elif sig_type == "fib_retracement":
            return self._check_fib_level(signal)
        elif sig_type == "fib_extension":
            return self._check_fib_level(signal)
        elif sig_type == "spread_divergence":
            # Spread strategies need multiple symbols; simplified here
            return self._check_z_score(signal, mode="diverge")
        elif sig_type == "spread_convergence":
            return self._check_z_score(signal, mode="converge")
        elif sig_type == "correlation_breakdown":
            return False  # Would need multi-symbol data
        elif sig_type == "trailing_stop":
            return self._check_trailing_stop(signal)
        elif sig_type == "mean_reached":
            return self._check_mean_reached(signal)
        elif sig_type == "time_stop":
            return False  # Handled in orchestrator by bar count
        elif sig_type == "ichimoku_cloud":
            return self._check_ichimoku(signal)
        else:
            return False

    # -- individual signal checks --

    def _check_ma_crossover(self, sig: dict[str, Any]) -> bool:
        fast_p = sig.get("fast_period", 10)
        slow_p = sig.get("slow_period", 30)
        direction = sig.get("direction", "bullish")
        fast_now = _sma(self.closes, fast_p)
        slow_now = _sma(self.closes, slow_p)
        if fast_now is None or slow_now is None:
            return False
        # Check previous bar too for crossover
        if len(self.closes) < max(fast_p, slow_p) + 1:
            return False
        fast_prev = _sma(self.closes[:-1], fast_p)
        slow_prev = _sma(self.closes[:-1], slow_p)
        if fast_prev is None or slow_prev is None:
            return False

        if direction == "bullish":
            return fast_prev <= slow_prev and fast_now > slow_now
        else:
            return fast_prev >= slow_prev and fast_now < slow_now

    def _check_macd_crossover(self, sig: dict[str, Any]) -> bool:
        fast = sig.get("fast", 12)
        slow = sig.get("slow", 26)
        signal_p = sig.get("signal", 9)
        direction = sig.get("direction", "bullish")
        macd_line, signal_line = _macd(self.closes, fast, slow, signal_p)
        if macd_line is None or signal_line is None:
            return False
        if direction == "bullish":
            return macd_line > signal_line
        else:
            return macd_line < signal_line

    def _check_adx_strength(self, sig: dict[str, Any]) -> bool:
        # Simplified: use average absolute daily change as a proxy for trend strength
        period = sig.get("period", 14)
        threshold = sig.get("threshold", 25)
        if len(self.closes) < period + 1:
            return False
        changes = [
            abs(self.closes[i] - self.closes[i - 1]) / self.closes[i - 1] * 100
            for i in range(len(self.closes) - period, len(self.closes))
            if self.closes[i - 1] != 0
        ]
        if not changes:
            return False
        avg_change = sum(changes) / len(changes)
        # Rough mapping: avg daily change * 10 ~ ADX-ish
        proxy_adx = avg_change * 10
        return proxy_adx > threshold

    def _check_rsi_level(self, sig: dict[str, Any], mode: str) -> bool:
        period = sig.get("period", 14)
        threshold = sig.get("threshold", 30 if mode == "oversold" else 70)
        rsi_val = _rsi(self.closes, period)
        if rsi_val is None:
            return False
        if mode == "oversold":
            return rsi_val < threshold
        else:
            return rsi_val > threshold

    def _check_bollinger_touch(self, sig: dict[str, Any]) -> bool:
        period = sig.get("period", 20)
        std_dev = sig.get("std_dev", 2.0)
        band = sig.get("band", "lower")
        upper, middle, lower = _bollinger_bands(self.closes, period, std_dev)
        if upper is None or lower is None:
            return False
        price = self.closes[-1]
        if band == "lower":
            return price <= lower
        else:
            return price >= upper

    def _check_stochastic(self, sig: dict[str, Any], mode: str) -> bool:
        k_period = sig.get("k_period", 14)
        threshold = sig.get("threshold", 20 if mode == "oversold" else 80)
        k_val = _stochastic_k(self.highs, self.lows, self.closes, k_period)
        if k_val is None:
            return False
        if mode == "oversold":
            return k_val < threshold
        else:
            return k_val > threshold

    def _check_price_breakout(self, sig: dict[str, Any]) -> bool:
        lookback = sig.get("lookback", 20)
        direction = sig.get("direction", "above")
        if direction == "above":
            hh = _highest_high(self.highs[:-1] if len(self.highs) > lookback else self.highs, lookback)
            if hh is None:
                return False
            return self.closes[-1] > hh
        else:
            ll = _lowest_low(self.lows[:-1] if len(self.lows) > lookback else self.lows, lookback)
            if ll is None:
                return False
            return self.closes[-1] < ll

    def _check_price_breakdown(self, sig: dict[str, Any]) -> bool:
        lookback = sig.get("lookback", 10)
        ll = _lowest_low(self.lows[:-1] if len(self.lows) > lookback else self.lows, lookback)
        if ll is None:
            return False
        return self.closes[-1] < ll

    def _check_volume_breakout(self, sig: dict[str, Any]) -> bool:
        lookback = sig.get("lookback", 20)
        multiplier = sig.get("multiplier", 2.0)
        if len(self.volumes) < lookback + 1:
            return False
        avg_vol = sum(self.volumes[-lookback - 1:-1]) / lookback
        if avg_vol == 0:
            return False
        return self.volumes[-1] > avg_vol * multiplier

    def _check_atr_breakout(self, sig: dict[str, Any]) -> bool:
        period = sig.get("period", 14)
        multiplier = sig.get("multiplier", 1.5)
        atr_val = _atr(self.highs, self.lows, self.closes, period)
        if atr_val is None or len(self.closes) < 2:
            return False
        move = abs(self.closes[-1] - self.closes[-2])
        return move > atr_val * multiplier

    def _check_fib_level(self, sig: dict[str, Any]) -> bool:
        level = sig.get("level", 0.618)
        tolerance = sig.get("tolerance", 0.02)
        # Find recent swing high and low
        lookback = min(50, len(self.closes))
        if lookback < 5:
            return False
        recent = self.closes[-lookback:]
        swing_high = max(recent)
        swing_low = min(recent)
        if swing_high == swing_low:
            return False
        # Calculate the fib level price
        fib_price = swing_high - (swing_high - swing_low) * level
        price = self.closes[-1]
        return abs(price - fib_price) / swing_high < tolerance

    def _check_z_score(self, sig: dict[str, Any], mode: str) -> bool:
        """Check spread z-score (simplified: use price deviation from its own mean)."""
        lookback = sig.get("lookback", 50)
        threshold = sig.get("z_score_threshold", 2.0)
        if len(self.closes) < lookback:
            return False
        window = self.closes[-lookback:]
        mean = sum(window) / len(window)
        std = math.sqrt(sum((p - mean) ** 2 for p in window) / len(window))
        if std == 0:
            return False
        z = (self.closes[-1] - mean) / std
        if mode == "diverge":
            return abs(z) > threshold
        else:
            return abs(z) < threshold

    def _check_trailing_stop(self, sig: dict[str, Any]) -> bool:
        """Check if price has dropped below trailing stop level."""
        atr_mult = sig.get("atr_multiplier", 2.0)
        atr_period = sig.get("atr_period", 14)
        atr_val = _atr(self.highs, self.lows, self.closes, atr_period)
        if atr_val is None or len(self.closes) < 2:
            return False
        recent_high = max(self.closes[-min(10, len(self.closes)):])
        stop_level = recent_high - atr_val * atr_mult
        return self.closes[-1] < stop_level

    def _check_mean_reached(self, sig: dict[str, Any]) -> bool:
        period = sig.get("period", 20)
        mean = _sma(self.closes, period)
        if mean is None:
            return False
        tolerance = abs(mean) * 0.005
        return abs(self.closes[-1] - mean) < tolerance

    def _check_ichimoku(self, sig: dict[str, Any]) -> bool:
        above_cloud = sig.get("above_cloud", True)
        if len(self.closes) < 52:
            return False
        # Simplified: use tenkan/kijun
        tenkan_high = max(self.highs[-9:])
        tenkan_low = min(self.lows[-9:])
        tenkan = (tenkan_high + tenkan_low) / 2
        kijun_high = max(self.highs[-26:])
        kijun_low = min(self.lows[-26:])
        kijun = (kijun_high + kijun_low) / 2
        cloud_top = max(tenkan, kijun)
        if above_cloud:
            return self.closes[-1] > cloud_top
        else:
            return self.closes[-1] < min(tenkan, kijun)


# ---------------------------------------------------------------------------
# Options signal evaluator
# ---------------------------------------------------------------------------


class _OptionsSignalEvaluator:
    """Evaluates entry/exit conditions for options strategies.

    Wraps the underlying _SignalEvaluator for the underlying signals,
    then selects contracts from the chain by delta/DTE target.
    """

    def __init__(self, underlying_evaluator: _SignalEvaluator):
        self._eval = underlying_evaluator

    def should_enter(self, entry_signals: list[dict[str, Any]]) -> bool:
        """Check if any underlying entry signal fires."""
        for sig in entry_signals:
            if self._eval.check_signal(sig):
                return True
        return False

    def should_exit_option(
        self,
        pos: SimulatedPosition,
        current_option_price: float,
        bar_idx: int,
        risk_rules: dict[str, Any],
    ) -> tuple[bool, str]:
        """Check if an option position should be closed.

        Checks: expiry, profit target, stop loss.
        """
        # Expiry check
        if pos.expiry_bar >= 0 and bar_idx >= pos.expiry_bar:
            return True, "expiry"

        # Profit/loss on premium
        entry_price = float(pos.average_cost)
        if entry_price > 0:
            if pos.is_long:
                pnl_pct = (current_option_price - entry_price) / entry_price
            else:
                pnl_pct = (entry_price - current_option_price) / entry_price

            # Take profit at 50% of premium for short options, 100% for long
            take_profit = risk_rules.get("take_profit_pct", 0.10)
            option_tp = take_profit * 5 if pos.is_long else take_profit * 2.5
            if pnl_pct >= option_tp:
                return True, f"option_take_profit_{pnl_pct:.4f}"

            # Stop loss
            stop_loss = risk_rules.get("stop_loss_pct", 0.05)
            option_sl = stop_loss * 3  # Wider stops for options
            if pnl_pct <= -option_sl:
                return True, f"option_stop_loss_{pnl_pct:.4f}"

        return False, ""


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


MAX_ORCHESTRATOR_TOURNAMENTS = 100


class TournamentOrchestrator:
    """Orchestrates the full evolutionary tournament lifecycle."""

    def __init__(
        self,
        generator: StrategyGenerator,
        selector: TournamentSelector,
        knowledge_base: KnowledgeBase,
        historical_data: HistoricalDataManager | None = None,
    ):
        self._generator = generator
        self._selector = selector
        self._knowledge = knowledge_base
        self._historical_data = historical_data
        self._tournaments: dict[UUID, dict[str, Any]] = {}

    # ------------------------------------------------------------------
    # Lifecycle API
    # ------------------------------------------------------------------

    async def create_tournament(
        self,
        name: str,
        config: TournamentConfig,
    ) -> UUID:
        """Create a new tournament. Returns tournament ID."""
        if len(self._tournaments) >= MAX_ORCHESTRATOR_TOURNAMENTS:
            raise ValueError(
                f"Maximum tournament limit ({MAX_ORCHESTRATOR_TOURNAMENTS}) reached. "
                "Delete completed tournaments before creating new ones."
            )
        tournament_id = uuid4()
        self._tournaments[tournament_id] = {
            "id": tournament_id,
            "name": name,
            "config": config,
            "status": TournamentStatus.PENDING,
            "current_generation": 0,
            "generation_results": {},
            "all_agent_configs": {},
            "all_performance": {},
            "survivor_configs": [],
            "survivor_performance": [],
            "created_at": datetime.utcnow(),
            "started_at": None,
            "completed_at": None,
            "error": None,
        }
        logger.info(
            "tournament_created",
            tournament_id=str(tournament_id),
            name=name,
            hypothesis=config.hypothesis[:80],
            agent_count=config.agent_count,
            max_generations=config.max_generations,
        )
        return tournament_id

    async def start_tournament(self, tournament_id: UUID) -> None:
        """Start the tournament -- begins generation 1."""
        t = self._get_tournament(tournament_id)
        if t["status"] != TournamentStatus.PENDING:
            raise ValueError(
                f"Tournament {tournament_id} is in state {t['status']}, expected PENDING"
            )
        t["status"] = TournamentStatus.RUNNING
        t["started_at"] = datetime.utcnow()

        # Initialize historical data if using real data
        config: TournamentConfig = t["config"]
        if config.use_real_data:
            if self._historical_data is None:
                self._historical_data = HistoricalDataManager()

            if config.start_date and config.end_date:
                # User-specified date range
                time_windows = await self._historical_data.initialize_with_dates(
                    symbols=config.symbols,
                    start_date=config.start_date,
                    end_date=config.end_date,
                    timeframe=config.timeframe,
                    warmup_bars=config.warmup_bars,
                )
            else:
                time_windows = await self._historical_data.initialize(
                    symbols=config.symbols,
                    bars_per_generation=config.bars_per_generation,
                    max_generations=config.max_generations,
                    warmup_bars=config.warmup_bars,
                    timeframe=config.timeframe,
                    seed=config.seed,
                )
            t["time_windows"] = time_windows
            logger.info(
                "tournament_historical_data_ready",
                tournament_id=str(tournament_id),
                training_period=f"{time_windows.training_start} -> {time_windows.training_end}",
                exam_period=f"{time_windows.exam_start} -> {time_windows.exam_end}",
            )

        logger.info("tournament_started", tournament_id=str(tournament_id))

    async def run_generation(
        self,
        tournament_id: UUID,
        generation_num: int,
    ) -> GenerationResult:
        """Execute one generation of the tournament.

        Steps:
        1. Generate/evolve strategies
        2. Create agent configs
        3. Generate simulated price data
        4. Simulate trading period
        5. Collect performance data
        6. Rank agents
        7. Select survivors
        8. Extract learnings
        9. Update knowledge base
        """
        t = self._get_tournament(tournament_id)
        config: TournamentConfig = t["config"]

        logger.info(
            "generation_starting",
            tournament_id=str(tournament_id),
            generation=generation_num,
        )

        # Step 1 & 2: Generate or evolve agent configs
        if generation_num == 1:
            agent_configs = await self._generator.generate_initial_strategies(
                config, config.agent_count
            )
        else:
            agent_configs = await self._generator.evolve_strategies(
                survivor_configs=t["survivor_configs"],
                survivor_performance=t["survivor_performance"],
                knowledge_base=self._knowledge.entries,
                config=config,
                target_count=config.agent_count,
            )

        # Assign unique IDs to each agent
        agent_ids: list[UUID] = []
        agent_id_to_config: dict[UUID, AgentConfig] = {}
        for ac in agent_configs:
            aid = uuid4()
            agent_ids.append(aid)
            agent_id_to_config[aid] = ac
            t["all_agent_configs"][aid] = ac.config

        # Step 3: Get price data (real historical or mock)
        data_phase = ""
        data_period_start = None
        data_period_end = None

        if config.use_real_data and self._historical_data is not None:
            price_data, data_phase = self._historical_data.get_data_for_generation(
                generation_num=generation_num,
                max_generations=config.max_generations,
            )
            # Extract period timestamps from the data
            first_symbol = config.symbols[0]
            if price_data.get(first_symbol):
                data_period_start = price_data[first_symbol][0].timestamp
                data_period_end = price_data[first_symbol][-1].timestamp
            logger.info(
                "generation_using_real_data",
                phase=data_phase,
                period_start=str(data_period_start),
                period_end=str(data_period_end),
                bars=len(price_data.get(first_symbol, [])),
            )
        else:
            market_data = MockMarketDataService(seed=config.seed)
            bars_count = config.bars_per_generation
            price_data: dict[str, list[OHLCV]] = {}
            for symbol in config.symbols:
                bars = await market_data.get_historical(
                    symbol=symbol,
                    timeframe=Timeframe.HOUR_1,
                    bars=bars_count,
                )
                price_data[symbol] = bars

        # Step 4: Simulate trading
        sim_states, bar_snapshots = self._run_simulation(
            agent_ids=agent_ids,
            agent_id_to_config=agent_id_to_config,
            price_data=price_data,
            config=config,
        )

        # Store bar snapshots for playback
        t.setdefault("bar_snapshots", {})[generation_num] = bar_snapshots

        # Step 5: Compute performance summaries
        performances: dict[UUID, PerformanceSummary] = {}
        period_start = datetime.utcnow() - timedelta(hours=config.generation_duration_hours)
        period_end = datetime.utcnow()

        for aid, state in sim_states.items():
            perf = self._compute_performance(
                state=state,
                initial_capital=config.initial_capital_per_agent,
                period_start=period_start,
                period_end=period_end,
                price_data=price_data,
            )
            performances[aid] = perf
            t["all_performance"][aid] = perf

        # Step 6: Rank
        agents_with_perf = list(performances.items())
        ranked = self._selector.rank_agents(agents_with_perf)

        # Step 7: Select survivors
        survivor_ids, culled_ids = self._selector.select_survivors(
            ranked, config.survival_rate
        )

        # Step 8: Extract learnings
        all_configs_dict = {aid: ac.config for aid, ac in agent_id_to_config.items()}
        learnings = await self._selector.extract_learnings(
            survivor_ids=survivor_ids,
            culled_ids=culled_ids,
            all_performance=performances,
            all_configs=all_configs_dict,
        )

        # Step 9: Update knowledge base
        self._knowledge.add_entries(learnings)

        # Compute summary stats
        return_pcts = [float(p.total_return_pct) for p in performances.values()]
        return_pcts.sort()
        best_return = max(return_pcts) if return_pcts else 0.0
        worst_return = min(return_pcts) if return_pcts else 0.0
        avg_return = statistics.mean(return_pcts) if return_pcts else 0.0
        median_return = statistics.median(return_pcts) if return_pcts else 0.0

        # Determine best agent
        best_agent_id = ranked[0][0] if ranked else uuid4()

        result = GenerationResult(
            generation_num=generation_num,
            agents_started=len(agent_ids),
            agents_survived=len(survivor_ids),
            best_return_pct=best_return,
            worst_return_pct=worst_return,
            avg_return_pct=avg_return,
            median_return_pct=median_return,
            best_agent_id=best_agent_id,
            survivor_ids=survivor_ids,
            culled_ids=culled_ids,
            learnings=[e.to_dict() for e in learnings],
            duration_hours=float(config.generation_duration_hours),
            status=GenerationStatus.COMPLETE,
            data_phase=data_phase,
            data_period_start=data_period_start,
            data_period_end=data_period_end,
        )

        # Validate knowledge against these results
        self._knowledge.validate_against_results(result)
        self._knowledge.prune()

        # Store for next generation
        t["generation_results"][generation_num] = result
        t["current_generation"] = generation_num
        t["survivor_configs"] = [agent_id_to_config[sid] for sid in survivor_ids]
        t["survivor_performance"] = [performances[sid] for sid in survivor_ids]

        logger.info(
            "generation_complete",
            tournament_id=str(tournament_id),
            generation=generation_num,
            best_return_pct=round(best_return, 4),
            avg_return_pct=round(avg_return, 4),
            survivors=len(survivor_ids),
            learnings_count=len(learnings),
            knowledge_base_size=self._knowledge.size,
        )
        return result

    async def advance_to_next_generation(
        self,
        tournament_id: UUID,
    ) -> GenerationResult | None:
        """Advance tournament to next generation. Returns None if tournament is complete."""
        t = self._get_tournament(tournament_id)
        config: TournamentConfig = t["config"]

        if t["status"] != TournamentStatus.RUNNING:
            raise ValueError(
                f"Tournament {tournament_id} is in state {t['status']}, expected RUNNING"
            )

        next_gen = t["current_generation"] + 1
        if next_gen > config.max_generations:
            t["status"] = TournamentStatus.COMPLETED
            t["completed_at"] = datetime.utcnow()
            logger.info(
                "tournament_completed",
                tournament_id=str(tournament_id),
                total_generations=t["current_generation"],
            )
            return None

        try:
            result = await self.run_generation(tournament_id, next_gen)
            return result
        except Exception as exc:
            t["status"] = TournamentStatus.FAILED
            t["error"] = str(exc)
            logger.error(
                "generation_failed",
                tournament_id=str(tournament_id),
                generation=next_gen,
                error=str(exc),
            )
            raise

    async def run_full_tournament(self, tournament_id: UUID) -> list[GenerationResult]:
        """Run all generations of a tournament to completion.

        Convenience method that starts the tournament and runs every generation.
        """
        t = self._get_tournament(tournament_id)
        if t["status"] == TournamentStatus.PENDING:
            await self.start_tournament(tournament_id)

        results: list[GenerationResult] = []
        while True:
            result = await self.advance_to_next_generation(tournament_id)
            if result is None:
                break
            results.append(result)
        return results

    async def get_tournament_status(self, tournament_id: UUID) -> dict[str, Any]:
        """Get current tournament status and summary."""
        t = self._get_tournament(tournament_id)
        config: TournamentConfig = t["config"]

        gen_summaries = []
        for _gen_num, result in t["generation_results"].items():
            gen_summaries.append({
                "generation": result.generation_num,
                "agents_started": result.agents_started,
                "agents_survived": result.agents_survived,
                "best_return_pct": result.best_return_pct,
                "avg_return_pct": result.avg_return_pct,
                "median_return_pct": result.median_return_pct,
            })

        knowledge_summary = self._knowledge.synthesize_for_next_generation()

        # Include time windows if using real data
        time_windows = None
        tw = t.get("time_windows")
        if tw is not None:
            time_windows = tw.to_dict()

        return {
            "tournament_id": str(tournament_id),
            "name": t["name"],
            "status": t["status"].value,
            "hypothesis": config.hypothesis,
            "symbols": config.symbols,
            "agent_count": config.agent_count,
            "max_generations": config.max_generations,
            "current_generation": t["current_generation"],
            "survival_rate": config.survival_rate,
            "use_real_data": config.use_real_data,
            "created_at": t["created_at"].isoformat() if t["created_at"] else None,
            "started_at": t["started_at"].isoformat() if t["started_at"] else None,
            "completed_at": t["completed_at"].isoformat() if t["completed_at"] else None,
            "generation_summaries": gen_summaries,
            "knowledge_summary": knowledge_summary,
            "time_windows": time_windows,
            "error": t.get("error"),
        }

    async def pause_tournament(self, tournament_id: UUID) -> None:
        """Pause a running tournament."""
        t = self._get_tournament(tournament_id)
        if t["status"] != TournamentStatus.RUNNING:
            raise ValueError(
                f"Cannot pause tournament in state {t['status']}"
            )
        t["status"] = TournamentStatus.PAUSED
        logger.info("tournament_paused", tournament_id=str(tournament_id))

    async def resume_tournament(self, tournament_id: UUID) -> None:
        """Resume a paused tournament."""
        t = self._get_tournament(tournament_id)
        if t["status"] != TournamentStatus.PAUSED:
            raise ValueError(
                f"Cannot resume tournament in state {t['status']}"
            )
        t["status"] = TournamentStatus.RUNNING
        logger.info("tournament_resumed", tournament_id=str(tournament_id))

    async def get_generation_results(
        self,
        tournament_id: UUID,
        generation_num: int,
    ) -> GenerationResult | None:
        """Get results for a specific generation."""
        t = self._get_tournament(tournament_id)
        return t["generation_results"].get(generation_num)

    @property
    def knowledge_base(self) -> KnowledgeBase:
        """Access the knowledge base."""
        return self._knowledge

    # ------------------------------------------------------------------
    # Simulation engine
    # ------------------------------------------------------------------

    def _run_simulation(
        self,
        agent_ids: list[UUID],
        agent_id_to_config: dict[UUID, AgentConfig],
        price_data: dict[str, list[OHLCV]],
        config: TournamentConfig,
    ) -> tuple[dict[UUID, AgentSimState], list[BarSnapshot]]:
        """Run the trading simulation for all agents over the price data.

        For each bar of price data:
        1. Update prices
        2. For each active agent, evaluate entry/exit signals
        3. Execute trades (buy/sell) based on signals
        4. Enforce risk limits (stop loss, daily loss, drawdown kill)
        5. Update portfolio tracking
        6. Capture bar snapshot for playback

        Returns:
            Tuple of (agent states, bar snapshots).
        """
        # Initialize agent states
        states: dict[UUID, AgentSimState] = {}
        for aid in agent_ids:
            ac = agent_id_to_config[aid]
            states[aid] = AgentSimState(
                agent_id=aid,
                config=ac.config,
                cash=ac.initial_capital,
                peak_equity=ac.initial_capital,
            )

        # Determine the number of bars (use smallest symbol's bar count)
        n_bars = min(len(bars) for bars in price_data.values()) if price_data else 0

        # Build close/high/low/volume history buffers per symbol
        close_history: dict[str, list[float]] = {s: [] for s in config.symbols}
        high_history: dict[str, list[float]] = {s: [] for s in config.symbols}
        low_history: dict[str, list[float]] = {s: [] for s in config.symbols}
        volume_history: dict[str, list[float]] = {s: [] for s in config.symbols}

        # Options chain simulator (shared across agents)
        options_sim = OptionsChainSimulator(
            dte_bars=config.options_dte_default * 24 if config.timeframe == "1h" else config.options_dte_default,
        )

        # Bar snapshots for playback
        bar_snapshots: list[BarSnapshot] = []

        # Track which agents traded this bar (for snapshots)
        bar_trades: dict[UUID, SimulatedTrade] = {}

        for bar_idx in range(n_bars):
            bar_trades.clear()

            # Collect current bar prices and OHLCV
            current_prices: dict[str, Decimal] = {}
            bar_ohlcv: dict[str, dict[str, float]] = {}
            bar_timestamp = datetime.utcnow()
            for symbol in config.symbols:
                bar = price_data[symbol][bar_idx]
                current_prices[symbol] = bar.close
                close_history[symbol].append(float(bar.close))
                high_history[symbol].append(float(bar.high))
                low_history[symbol].append(float(bar.low))
                volume_history[symbol].append(float(bar.volume))
                bar_ohlcv[symbol] = {
                    "o": float(bar.open),
                    "h": float(bar.high),
                    "l": float(bar.low),
                    "c": float(bar.close),
                    "v": float(bar.volume),
                }
                bar_timestamp = bar.timestamp

            # Reset daily P&L tracking every 24 bars (hourly bars = 1 day)
            if bar_idx > 0 and bar_idx % 24 == 0:
                for state in states.values():
                    state.daily_pnl = Decimal("0")
                    state.daily_loss_triggered = False

            # Process each agent
            for aid, state in states.items():
                if state.drawdown_killed or state.daily_loss_triggered:
                    # Agent is dead, just track equity
                    state.update_peak_and_drawdown(current_prices)
                    continue

                ac = agent_id_to_config[aid]
                strategy_config = ac.config
                risk_rules = strategy_config.get("risk_rules", {})
                is_options_agent = strategy_config.get("is_options", False)

                symbols = strategy_config.get("symbols", config.symbols)
                for symbol in symbols:
                    if symbol not in close_history:
                        continue

                    evaluator = _SignalEvaluator(
                        closes=close_history[symbol],
                        highs=high_history[symbol],
                        lows=low_history[symbol],
                        volumes=volume_history[symbol],
                    )

                    current_price = current_prices.get(symbol)
                    if current_price is None or current_price <= 0:
                        continue

                    if is_options_agent:
                        # Options agent processing
                        self._process_options_agent(
                            state=state,
                            symbol=symbol,
                            current_price=current_price,
                            current_prices=current_prices,
                            bar_idx=bar_idx,
                            evaluator=evaluator,
                            options_sim=options_sim,
                            close_history=close_history[symbol],
                            strategy_config=strategy_config,
                            risk_rules=risk_rules,
                            config=config,
                            bar_trades=bar_trades,
                        )
                    else:
                        # Equity agent processing
                        has_position = symbol in state.positions
                        if has_position:
                            pos = state.positions[symbol]
                            if pos.is_option:
                                continue  # Skip option positions in equity loop
                            should_exit = False
                            exit_reason = ""

                            stop_loss_pct = risk_rules.get("stop_loss_pct", 0.05)
                            if pos.is_long:
                                loss_pct = float(
                                    (pos.average_cost - current_price) / pos.average_cost
                                )
                                if loss_pct >= stop_loss_pct:
                                    should_exit = True
                                    exit_reason = f"stop_loss_{loss_pct:.4f}"
                            elif pos.is_short:
                                loss_pct = float(
                                    (current_price - pos.average_cost) / pos.average_cost
                                )
                                if loss_pct >= stop_loss_pct:
                                    should_exit = True
                                    exit_reason = f"stop_loss_{loss_pct:.4f}"

                            take_profit_pct = risk_rules.get("take_profit_pct", 0.10)
                            if pos.is_long:
                                gain_pct = float(
                                    (current_price - pos.average_cost) / pos.average_cost
                                )
                                if gain_pct >= take_profit_pct:
                                    should_exit = True
                                    exit_reason = f"take_profit_{gain_pct:.4f}"
                            elif pos.is_short:
                                gain_pct = float(
                                    (pos.average_cost - current_price) / pos.average_cost
                                )
                                if gain_pct >= take_profit_pct:
                                    should_exit = True
                                    exit_reason = f"take_profit_{gain_pct:.4f}"

                            if risk_rules.get("use_trailing_stop", False):
                                trailing_pct = risk_rules.get("trailing_stop_pct", 0.02)
                                if pos.is_long and len(close_history[symbol]) > 1:
                                    peak_since_entry = max(
                                        close_history[symbol][pos.entry_bar:]
                                    ) if pos.entry_bar < len(close_history[symbol]) else float(
                                        current_price
                                    )
                                    drop_from_peak = (
                                        peak_since_entry - float(current_price)
                                    ) / peak_since_entry if peak_since_entry > 0 else 0
                                    if drop_from_peak >= trailing_pct:
                                        should_exit = True
                                        exit_reason = f"trailing_stop_{drop_from_peak:.4f}"

                            if not should_exit:
                                exit_signals = strategy_config.get("exit_signals", [])
                                for sig in exit_signals:
                                    if evaluator.check_signal(sig):
                                        should_exit = True
                                        exit_reason = f"signal_{sig.get('type', 'unknown')}"
                                        break

                            if should_exit:
                                self._close_position(state, symbol, current_price, bar_idx, exit_reason)
                                if state.trades:
                                    bar_trades[aid] = state.trades[-1]

                        else:
                            entry_signals = strategy_config.get("entry_signals", [])
                            any_entry = False
                            entry_reason = ""
                            for sig in entry_signals:
                                if evaluator.check_signal(sig):
                                    any_entry = True
                                    entry_reason = sig.get("type", "unknown")
                                    break

                            if any_entry:
                                equity = state.total_equity(current_prices)
                                position_size = self._calculate_position_size(
                                    strategy_config=strategy_config,
                                    equity=equity,
                                    price=current_price,
                                    risk_rules=risk_rules,
                                    config=config,
                                )
                                if position_size > 0:
                                    direction = self._determine_direction(
                                        strategy_config, evaluator
                                    )
                                    self._open_position(
                                        state=state,
                                        symbol=symbol,
                                        price=current_price,
                                        quantity=position_size if direction == "long" else -position_size,
                                        bar_idx=bar_idx,
                                        reason=entry_reason,
                                    )
                                    if state.trades:
                                        bar_trades[aid] = state.trades[-1]

                # Update peak equity and drawdown
                state.update_peak_and_drawdown(current_prices)

                # Check max drawdown kill
                if float(state.max_drawdown_pct) >= config.max_drawdown_pct:
                    state.drawdown_killed = True
                    for sym in list(state.positions.keys()):
                        self._close_position(
                            state, sym, current_prices.get(sym, Decimal("0")),
                            bar_idx, "drawdown_kill"
                        )

                # Check daily loss limit
                equity = state.total_equity(current_prices)
                daily_start_equity = (
                    state.equity_curve[max(0, len(state.equity_curve) - 25)]
                    if len(state.equity_curve) > 1
                    else state.peak_equity
                )
                if daily_start_equity > 0:
                    daily_loss = (daily_start_equity - equity) / daily_start_equity
                    if float(daily_loss) >= config.max_daily_loss_pct:
                        state.daily_loss_triggered = True
                        for sym in list(state.positions.keys()):
                            self._close_position(
                                state, sym, current_prices.get(sym, Decimal("0")),
                                bar_idx, "daily_loss_limit"
                            )

            # Capture bar snapshot for playback
            agent_bar_states: list[AgentBarState] = []
            for aid, state in states.items():
                equity_val = float(state.total_equity(current_prices))
                dd_pct = float(state.max_drawdown_pct) * 100
                positions_list = []
                for sym, pos in state.positions.items():
                    pos_dict: dict[str, Any] = {
                        "symbol": sym,
                        "quantity": float(pos.quantity),
                        "average_cost": float(pos.average_cost),
                        "is_option": pos.is_option,
                    }
                    if pos.is_option:
                        pos_dict.update({
                            "option_type": pos.option_type,
                            "strike": float(pos.strike),
                            "delta": float(pos.delta),
                            "theta": float(pos.theta),
                        })
                    positions_list.append(pos_dict)

                trade_dict = None
                if aid in bar_trades:
                    t = bar_trades[aid]
                    trade_dict = {
                        "symbol": t.symbol,
                        "side": t.side,
                        "quantity": float(t.quantity),
                        "price": float(t.price),
                        "reason": t.reason,
                        "is_option": t.is_option,
                        "option_type": t.option_type,
                    }

                agent_bar_states.append(AgentBarState(
                    agent_id=aid,
                    equity=equity_val,
                    cash=float(state.cash),
                    positions=positions_list,
                    trade_this_bar=trade_dict,
                    drawdown_pct=dd_pct,
                    is_dead=state.drawdown_killed or state.daily_loss_triggered,
                ))

            bar_snapshots.append(BarSnapshot(
                bar_index=bar_idx,
                timestamp=bar_timestamp,
                prices={s: float(p) for s, p in current_prices.items()},
                ohlcv=bar_ohlcv,
                agents=agent_bar_states,
            ))

        # Close any remaining positions at last bar's prices
        if n_bars > 0:
            final_prices: dict[str, Decimal] = {}
            for symbol in config.symbols:
                final_prices[symbol] = price_data[symbol][-1].close
            for state in states.values():
                for sym in list(state.positions.keys()):
                    self._close_position(
                        state, sym,
                        final_prices.get(sym, Decimal("0")),
                        n_bars - 1, "generation_end"
                    )

        return states, bar_snapshots

    def _open_position(
        self,
        state: AgentSimState,
        symbol: str,
        price: Decimal,
        quantity: Decimal,
        bar_idx: int,
        reason: str,
    ) -> None:
        """Open a new position for an agent.

        For longs (quantity > 0): cash decreases by quantity * price (buying shares).
        For shorts (quantity < 0): cash increases by abs(quantity) * price (selling
        borrowed shares). total_equity naturally accounts for the short liability
        via the negative quantity in position value.
        """
        notional = abs(quantity) * price
        if quantity > 0:
            # Long: need to pay for shares
            if notional > state.cash:
                affordable_qty = (state.cash / price).quantize(_Q8, rounding=ROUND_HALF_UP)
                if affordable_qty <= 0:
                    return
                quantity = affordable_qty
                notional = quantity * price
            state.cash -= notional
        else:
            # Short: receive proceeds from selling borrowed shares
            # No cash constraint for shorts (proceeds are received)
            state.cash += notional

        state.positions[symbol] = SimulatedPosition(
            symbol=symbol,
            quantity=quantity,
            average_cost=price,
            entry_bar=bar_idx,
        )
        state.trades.append(SimulatedTrade(
            agent_id=state.agent_id,
            symbol=symbol,
            side="BUY" if quantity > 0 else "SELL",
            quantity=abs(quantity),
            price=price,
            timestamp=datetime.utcnow(),
            bar_index=bar_idx,
            reason=reason,
        ))

    def _close_position(
        self,
        state: AgentSimState,
        symbol: str,
        price: Decimal,
        bar_idx: int,
        reason: str,
    ) -> None:
        """Close an existing position.

        For longs: sell shares, receive abs(quantity) * price.
        For shorts: buy back shares, pay abs(quantity) * price.
        """
        pos = state.positions.get(symbol)
        if pos is None:
            return

        pnl = pos.unrealized_pnl(price)
        if pos.is_long:
            # Selling a long position: receive sale proceeds
            state.cash += abs(pos.quantity) * price
        else:
            # Covering a short position: pay to buy back the shares
            state.cash -= abs(pos.quantity) * price
        state.daily_pnl += pnl

        state.trades.append(SimulatedTrade(
            agent_id=state.agent_id,
            symbol=symbol,
            side="SELL" if pos.is_long else "BUY",
            quantity=abs(pos.quantity),
            price=price,
            timestamp=datetime.utcnow(),
            bar_index=bar_idx,
            reason=reason,
        ))
        del state.positions[symbol]

    def _calculate_position_size(
        self,
        strategy_config: dict[str, Any],
        equity: Decimal,
        price: Decimal,
        risk_rules: dict[str, Any],
        config: TournamentConfig,
    ) -> Decimal:
        """Calculate position size based on sizing method and risk rules."""
        if price <= 0 or equity <= 0:
            return Decimal("0")

        sizing = strategy_config.get("position_sizing", {"method": "fixed_fraction", "fraction": 0.05})
        method = sizing.get("method", "fixed_fraction")
        max_pos_pct = min(
            risk_rules.get("max_position_pct", 0.15),
            config.max_position_pct,
        )
        max_notional = equity * Decimal(str(max_pos_pct))

        if method == "fixed_fraction":
            fraction = sizing.get("fraction", 0.05)
            notional = equity * Decimal(str(fraction))
        elif method == "kelly_criterion":
            # Kelly: f = (bp - q) / b where b=payoff ratio, p=win prob, q=1-p
            # Use default conservative kelly fraction since we don't have live stats
            kelly_frac = sizing.get("kelly_fraction", 0.25)
            max_bet = sizing.get("max_bet", 0.10)
            notional = equity * Decimal(str(min(kelly_frac, max_bet)))
        elif method == "volatility_scaled":
            target_vol = sizing.get("target_volatility", 0.02)
            # Use a simplified ATR-based approach
            # Default to 2% of equity if we can't compute ATR
            notional = equity * Decimal(str(target_vol))
        elif method == "equal_weight":
            max_positions = sizing.get("max_positions", 5)
            notional = equity / Decimal(str(max_positions))
        else:
            notional = equity * Decimal("0.05")

        # Clamp to max position size
        notional = min(notional, max_notional)

        # Convert to quantity
        quantity = (notional / price).quantize(_Q8, rounding=ROUND_HALF_UP)
        return max(quantity, Decimal("0"))

    def _determine_direction(
        self,
        strategy_config: dict[str, Any],
        evaluator: _SignalEvaluator,
    ) -> str:
        """Determine whether to go long or short based on strategy type."""
        stype = strategy_config.get("strategy_type", "momentum")

        if stype == "contrarian":
            # Contrarian strategies: short when signals fire
            # (signals are for overbought conditions)
            return "short"
        elif stype == "mean_reversion":
            # Mean reversion: check if price is below mean (buy) or above (sell)
            mean = _sma(evaluator.closes, 20)
            if mean is not None and evaluator.closes[-1] < mean:
                return "long"
            return "short"
        else:
            # Default: go long
            return "long"

    def _process_options_agent(
        self,
        state: AgentSimState,
        symbol: str,
        current_price: Decimal,
        current_prices: dict[str, Decimal],
        bar_idx: int,
        evaluator: _SignalEvaluator,
        options_sim: OptionsChainSimulator,
        close_history: list[float],
        strategy_config: dict[str, Any],
        risk_rules: dict[str, Any],
        config: TournamentConfig,
        bar_trades: dict,
    ) -> None:
        """Process options-specific logic for one agent on one symbol at one bar."""
        options_eval = _OptionsSignalEvaluator(evaluator)
        options_params = strategy_config.get("options_params", {})
        strategy_type = strategy_config.get("strategy_type", "long_call")

        # Check existing option positions for this symbol
        option_keys = [
            k for k, pos in state.positions.items()
            if pos.is_option and pos.underlying == symbol
        ]

        for pos_key in option_keys:
            pos = state.positions[pos_key]
            # Re-price existing option
            remaining_dte = max(0, pos.expiry_bar - bar_idx)
            price, delta, gamma, theta, vega, iv = options_sim.price_existing_option(
                underlying_price=float(current_price),
                strike=float(pos.strike),
                is_call=(pos.option_type == "CALL"),
                remaining_dte_bars=remaining_dte,
                close_history=close_history,
            )
            # Update Greeks on position
            pos.delta = Decimal(str(round(delta, 6)))
            pos.gamma = Decimal(str(round(gamma, 6)))
            pos.theta = Decimal(str(round(theta, 6)))
            pos.vega = Decimal(str(round(vega, 6)))
            pos.iv = Decimal(str(round(iv, 6)))

            # Check exit
            should_exit, exit_reason = options_eval.should_exit_option(
                pos, price, bar_idx, risk_rules
            )
            if should_exit:
                self._close_option_position(
                    state, pos_key, Decimal(str(max(0, price))),
                    bar_idx, exit_reason, bar_trades
                )

        # Check for new entries (only if no existing option position for this symbol)
        has_option_pos = any(
            pos.is_option and pos.underlying == symbol
            for pos in state.positions.values()
        )
        if has_option_pos:
            return

        # Check underlying signals
        entry_signals = strategy_config.get("entry_signals", [])
        if not options_eval.should_enter(entry_signals):
            return

        # Generate options chain
        chain = options_sim.generate_chain(
            underlying_price=float(current_price),
            close_history=close_history,
            dte_bars=options_params.get("dte_bars"),
        )

        # Select contracts based on strategy type
        equity = state.total_equity(current_prices)
        self._execute_options_strategy(
            state=state,
            symbol=symbol,
            bar_idx=bar_idx,
            chain=chain,
            strategy_type=strategy_type,
            options_params=options_params,
            equity=equity,
            risk_rules=risk_rules,
            config=config,
            bar_trades=bar_trades,
        )

    def _execute_options_strategy(
        self,
        state: AgentSimState,
        symbol: str,
        bar_idx: int,
        chain: "SimulatedOptionsChain",
        strategy_type: str,
        options_params: dict[str, Any],
        equity: Decimal,
        risk_rules: dict[str, Any],
        config: TournamentConfig,
        bar_trades: dict,
    ) -> None:
        """Execute an options strategy by opening appropriate positions."""
        from .options_chain import SimulatedOptionsChain

        dte_bars = options_params.get("dte_bars", 168)
        leg_group_id = f"{state.agent_id}_{bar_idx}"

        # Max allocation for options = fraction of equity
        max_alloc = float(equity) * risk_rules.get("max_position_pct", 0.15)

        if strategy_type in ("long_call", "covered_call"):
            delta_target = options_params.get("delta_target", 0.50)
            quote = chain.get_by_delta(delta_target, "CALL")
            if quote and quote.price * 100 <= max_alloc:
                qty = max(1, int(max_alloc / (quote.price * 100)))
                self._open_option_position(
                    state, symbol, quote, qty, bar_idx, dte_bars,
                    leg_group_id, is_long=True, bar_trades=bar_trades,
                )

        elif strategy_type == "cash_secured_put":
            delta_target = abs(options_params.get("delta_target", 0.25))
            quote = chain.get_by_delta(delta_target, "PUT")
            if quote and quote.price * 100 <= max_alloc:
                qty = max(1, int(max_alloc / (quote.strike * 100)))  # Cash-secured
                self._open_option_position(
                    state, symbol, quote, qty, bar_idx, dte_bars,
                    leg_group_id, is_long=False, bar_trades=bar_trades,
                )

        elif strategy_type == "long_put":
            delta_target = abs(options_params.get("delta_target", 0.50))
            quote = chain.get_by_delta(delta_target, "PUT")
            if quote and quote.price * 100 <= max_alloc:
                qty = max(1, int(max_alloc / (quote.price * 100)))
                self._open_option_position(
                    state, symbol, quote, qty, bar_idx, dte_bars,
                    leg_group_id, is_long=True, bar_trades=bar_trades,
                )

        elif strategy_type == "bull_call_spread":
            long_delta = options_params.get("long_delta", 0.50)
            short_delta = options_params.get("short_delta", 0.30)
            long_q = chain.get_by_delta(long_delta, "CALL")
            short_q = chain.get_by_delta(short_delta, "CALL")
            if long_q and short_q and long_q.strike < short_q.strike:
                net_debit = (long_q.price - short_q.price) * 100
                if net_debit > 0 and net_debit <= max_alloc:
                    qty = max(1, int(max_alloc / net_debit))
                    self._open_option_position(
                        state, symbol, long_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=True, bar_trades=bar_trades,
                    )
                    self._open_option_position(
                        state, symbol, short_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=False, bar_trades=bar_trades,
                    )

        elif strategy_type == "bear_put_spread":
            long_delta = abs(options_params.get("long_delta", 0.50))
            short_delta = abs(options_params.get("short_delta", 0.30))
            long_q = chain.get_by_delta(long_delta, "PUT")
            short_q = chain.get_by_delta(short_delta, "PUT")
            if long_q and short_q and long_q.strike > short_q.strike:
                net_debit = (long_q.price - short_q.price) * 100
                if net_debit > 0 and net_debit <= max_alloc:
                    qty = max(1, int(max_alloc / net_debit))
                    self._open_option_position(
                        state, symbol, long_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=True, bar_trades=bar_trades,
                    )
                    self._open_option_position(
                        state, symbol, short_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=False, bar_trades=bar_trades,
                    )

        elif strategy_type == "iron_condor":
            put_short_delta = abs(options_params.get("put_short_delta", 0.20))
            call_short_delta = options_params.get("call_short_delta", 0.20)
            wing_width = options_params.get("wing_width", 0.05)

            short_put = chain.get_by_delta(put_short_delta, "PUT")
            short_call = chain.get_by_delta(call_short_delta, "CALL")

            if short_put and short_call:
                # Find wings
                long_put_strike = short_put.strike * (1 - wing_width)
                long_call_strike = short_call.strike * (1 + wing_width)
                long_put = chain.get_by_strike(long_put_strike, "PUT")
                long_call = chain.get_by_strike(long_call_strike, "CALL")

                # Fallback: get by wider delta
                if not long_put:
                    long_put = chain.get_by_delta(put_short_delta + 0.10, "PUT")
                if not long_call:
                    long_call = chain.get_by_delta(call_short_delta + 0.10, "CALL")

                if long_put and long_call:
                    net_credit = (short_put.price + short_call.price - long_put.price - long_call.price) * 100
                    if net_credit > 0:
                        qty = max(1, int(max_alloc / (abs(short_put.strike - long_put.strike) * 100)))
                        for q, is_long in [(long_put, True), (short_put, False),
                                           (short_call, False), (long_call, True)]:
                            self._open_option_position(
                                state, symbol, q, qty, bar_idx, dte_bars,
                                leg_group_id, is_long=is_long, bar_trades=bar_trades,
                            )

        elif strategy_type == "straddle":
            # Buy ATM call + ATM put
            call_q = chain.get_by_delta(0.50, "CALL")
            put_q = chain.get_by_delta(0.50, "PUT")
            if call_q and put_q:
                total_cost = (call_q.price + put_q.price) * 100
                if total_cost <= max_alloc and total_cost > 0:
                    qty = max(1, int(max_alloc / total_cost))
                    self._open_option_position(
                        state, symbol, call_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=True, bar_trades=bar_trades,
                    )
                    self._open_option_position(
                        state, symbol, put_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=True, bar_trades=bar_trades,
                    )

        elif strategy_type == "strangle":
            call_delta = options_params.get("call_delta", 0.25)
            put_delta = abs(options_params.get("put_delta", 0.25))
            call_q = chain.get_by_delta(call_delta, "CALL")
            put_q = chain.get_by_delta(put_delta, "PUT")
            if call_q and put_q:
                total_cost = (call_q.price + put_q.price) * 100
                if total_cost <= max_alloc and total_cost > 0:
                    qty = max(1, int(max_alloc / total_cost))
                    self._open_option_position(
                        state, symbol, call_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=True, bar_trades=bar_trades,
                    )
                    self._open_option_position(
                        state, symbol, put_q, qty, bar_idx, dte_bars,
                        leg_group_id, is_long=True, bar_trades=bar_trades,
                    )

    def _open_option_position(
        self,
        state: AgentSimState,
        underlying: str,
        quote: Any,
        quantity: int,
        bar_idx: int,
        dte_bars: int,
        leg_group_id: str,
        is_long: bool,
        bar_trades: dict,
    ) -> None:
        """Open an option position."""
        premium = Decimal(str(quote.price))
        cost = premium * quantity * 100  # 100 shares per contract

        if is_long:
            if cost > state.cash:
                quantity = max(1, int(float(state.cash) / float(premium * 100)))
                cost = premium * quantity * 100
                if cost > state.cash:
                    return
            state.cash -= cost
        else:
            # Short option: receive premium
            state.cash += cost

        pos_key = f"{underlying}_{quote.option_type}_{quote.strike}_{bar_idx}"
        state.positions[pos_key] = SimulatedPosition(
            symbol=pos_key,
            quantity=Decimal(str(quantity)) if is_long else Decimal(str(-quantity)),
            average_cost=premium,
            entry_bar=bar_idx,
            is_option=True,
            option_type=quote.option_type,
            strike=Decimal(str(quote.strike)),
            expiry_bar=bar_idx + dte_bars,
            underlying=underlying,
            contract_multiplier=100,
            delta=Decimal(str(round(quote.delta, 6))),
            gamma=Decimal(str(round(quote.gamma, 6))),
            theta=Decimal(str(round(quote.theta, 6))),
            vega=Decimal(str(round(quote.vega, 6))),
            iv=Decimal(str(round(quote.iv, 6))),
            leg_group_id=leg_group_id,
        )

        trade = SimulatedTrade(
            agent_id=state.agent_id,
            symbol=pos_key,
            side="BUY" if is_long else "SELL",
            quantity=Decimal(str(quantity)),
            price=premium,
            timestamp=datetime.utcnow(),
            bar_index=bar_idx,
            reason=f"options_entry_{quote.option_type}",
            is_option=True,
            option_type=quote.option_type,
            strike=Decimal(str(quote.strike)),
            underlying=underlying,
            leg_group_id=leg_group_id,
        )
        state.trades.append(trade)
        bar_trades[state.agent_id] = trade

    def _close_option_position(
        self,
        state: AgentSimState,
        pos_key: str,
        current_option_price: Decimal,
        bar_idx: int,
        reason: str,
        bar_trades: dict,
    ) -> None:
        """Close an existing option position."""
        pos = state.positions.get(pos_key)
        if pos is None:
            return

        qty = abs(pos.quantity)
        proceeds = current_option_price * qty * pos.contract_multiplier

        if pos.is_long:
            state.cash += proceeds
        else:
            state.cash -= proceeds

        pnl = pos.unrealized_pnl(current_option_price)
        state.daily_pnl += pnl

        trade = SimulatedTrade(
            agent_id=state.agent_id,
            symbol=pos_key,
            side="SELL" if pos.is_long else "BUY",
            quantity=qty,
            price=current_option_price,
            timestamp=datetime.utcnow(),
            bar_index=bar_idx,
            reason=reason,
            is_option=True,
            option_type=pos.option_type,
            strike=pos.strike,
            underlying=pos.underlying,
            leg_group_id=pos.leg_group_id,
        )
        state.trades.append(trade)
        bar_trades[state.agent_id] = trade
        del state.positions[pos_key]

    def _compute_performance(
        self,
        state: AgentSimState,
        initial_capital: Decimal,
        period_start: datetime,
        period_end: datetime,
        price_data: dict[str, list[OHLCV]],
    ) -> PerformanceSummary:
        """Compute a PerformanceSummary from an agent's simulation state."""
        ending_capital = state.cash
        # Add any remaining position values (should be 0 since we close all at end)
        for sym, pos in state.positions.items():
            if sym in price_data and price_data[sym]:
                ending_capital += abs(pos.quantity) * price_data[sym][-1].close

        total_return = ending_capital - initial_capital
        total_return_pct = (
            (total_return / initial_capital * Decimal("100"))
            if initial_capital > 0
            else Decimal("0")
        )

        # Count winning/losing trades
        # Pair up buy and sell trades per symbol to determine trade P&L
        winning_trades = 0
        losing_trades = 0
        trade_returns: list[float] = []

        # Group trades into round-trips
        buy_trades: dict[str, list[SimulatedTrade]] = {}
        sell_trades: dict[str, list[SimulatedTrade]] = {}
        for trade in state.trades:
            if trade.side == "BUY":
                buy_trades.setdefault(trade.symbol, []).append(trade)
            else:
                sell_trades.setdefault(trade.symbol, []).append(trade)

        # For long trades: buy then sell
        for symbol in buy_trades:
            buys = buy_trades[symbol]
            sells = sell_trades.get(symbol, [])
            for i in range(min(len(buys), len(sells))):
                buy_price = buys[i].price
                sell_price = sells[i].price
                qty = min(buys[i].quantity, sells[i].quantity)
                pnl = float((sell_price - buy_price) * qty)
                trade_returns.append(pnl)
                if pnl > 0:
                    winning_trades += 1
                elif pnl < 0:
                    losing_trades += 1

        trades_count = winning_trades + losing_trades
        win_rate = (
            Decimal(str(winning_trades / trades_count * 100))
            if trades_count > 0
            else Decimal("0")
        )

        # Sharpe ratio from equity curve
        sharpe = self._compute_sharpe(state.equity_curve)

        # Profit factor
        gross_profit = sum(r for r in trade_returns if r > 0)
        gross_loss = abs(sum(r for r in trade_returns if r < 0))
        profit_factor = (
            Decimal(str(gross_profit / gross_loss))
            if gross_loss > 0
            else Decimal("999.99") if gross_profit > 0 else Decimal("0")
        )

        return PerformanceSummary(
            period_start=period_start,
            period_end=period_end,
            starting_capital=initial_capital,
            ending_capital=ending_capital.quantize(_Q2),
            total_return=total_return.quantize(_Q2),
            total_return_pct=total_return_pct.quantize(_Q2),
            trades_count=trades_count,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate.quantize(_Q2),
            max_drawdown=state.max_drawdown.quantize(_Q2),
            max_drawdown_pct=(state.max_drawdown_pct * Decimal("100")).quantize(_Q2),
            sharpe_ratio=sharpe,
            profit_factor=profit_factor.quantize(_Q2),
        )

    @staticmethod
    def _compute_sharpe(equity_curve: list[Decimal], risk_free_rate: float = 0.0) -> Decimal:
        """Compute annualized Sharpe ratio from an equity curve."""
        if len(equity_curve) < 2:
            return Decimal("0")

        # Calculate period returns
        returns: list[float] = []
        for i in range(1, len(equity_curve)):
            prev = float(equity_curve[i - 1])
            curr = float(equity_curve[i])
            if prev != 0:
                returns.append((curr - prev) / prev)

        if not returns or len(returns) < 2:
            return Decimal("0")

        mean_return = statistics.mean(returns)
        std_return = statistics.stdev(returns)

        if std_return == 0:
            return Decimal("0")

        # Annualize (assuming hourly bars, ~8760 hours/year)
        annualization_factor = math.sqrt(8760)
        sharpe = ((mean_return - risk_free_rate) / std_return) * annualization_factor

        # Clamp to reasonable range
        sharpe = max(-10.0, min(10.0, sharpe))
        return Decimal(str(round(sharpe, 4)))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_tournament(self, tournament_id: UUID) -> dict[str, Any]:
        """Get tournament state dict, raising if not found."""
        t = self._tournaments.get(tournament_id)
        if t is None:
            raise KeyError(f"Tournament {tournament_id} not found")
        return t
