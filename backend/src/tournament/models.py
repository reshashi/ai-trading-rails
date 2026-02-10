"""Tournament domain models.

Pydantic models and dataclasses for the evolutionary tournament system.
These are domain objects, NOT SQLAlchemy models (those belong in database/models.py).
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4


class TournamentStatus(StrEnum):
    """Lifecycle status of a tournament."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


class GenerationStatus(StrEnum):
    """Lifecycle status of a single generation within a tournament."""

    PENDING = "pending"
    SPAWNING = "spawning"
    TRADING = "trading"
    EVALUATING = "evaluating"
    CULLED = "culled"
    COMPLETE = "complete"


@dataclass
class TournamentConfig:
    """Configuration for a tournament.

    Defines the hypothesis, assets, population size, selection pressure,
    and risk guardrails for the entire evolutionary run.
    """

    hypothesis: str
    symbols: list[str]
    agent_count: int = 10
    survival_rate: float = 0.1
    generation_duration_hours: int = 168  # 7 days default
    initial_capital_per_agent: Decimal = Decimal("100000")
    max_generations: int = 10
    # Risk guardrails
    max_position_pct: float = 0.25
    max_daily_loss_pct: float = 0.05
    max_drawdown_pct: float = 0.15
    # Simulation settings
    seed: int | None = None
    bars_per_generation: int = 168  # One bar per hour for 7 days default
    # Real historical data settings
    use_real_data: bool = False
    timeframe: str = "1h"
    warmup_bars: int = 50
    # Options settings
    asset_type: str = "equity"  # "equity" | "options" | "mixed"
    options_dte_default: int = 30
    # Date range (ISO dates)
    start_date: str | None = None  # "2025-06-01"
    end_date: str | None = None  # "2025-12-31"

    def __post_init__(self) -> None:
        if self.survival_rate <= 0 or self.survival_rate >= 1:
            raise ValueError("survival_rate must be between 0 and 1 (exclusive)")
        if self.agent_count < 2:
            raise ValueError("agent_count must be at least 2")
        if not self.symbols:
            raise ValueError("symbols must contain at least one symbol")
        if self.max_generations < 1:
            raise ValueError("max_generations must be at least 1")


@dataclass
class GenerationResult:
    """Results from one generation of competition."""

    generation_num: int
    agents_started: int
    agents_survived: int
    best_return_pct: float
    worst_return_pct: float
    avg_return_pct: float
    median_return_pct: float
    best_agent_id: UUID
    survivor_ids: list[UUID]
    culled_ids: list[UUID]
    learnings: list[dict[str, Any]]
    duration_hours: float
    status: GenerationStatus = GenerationStatus.COMPLETE
    data_phase: str = ""  # "training" or "exam" when using real data
    data_period_start: datetime | None = None
    data_period_end: datetime | None = None


@dataclass
class KnowledgeEntry:
    """A single piece of knowledge extracted from tournament results.

    Knowledge entries accumulate confidence through repeated validation
    across generations. Anti-patterns are negative learnings that should
    be avoided in future strategy generation.
    """

    id: UUID = field(default_factory=uuid4)
    category: str = ""  # strategy|risk|timing|market_regime|anti_pattern
    insight: str = ""
    confidence: float = 0.5
    evidence: dict[str, Any] = field(default_factory=dict)
    validated_count: int = 0
    invalidated_count: int = 0
    source_generation: int = 0
    source_agent_id: UUID | None = None

    def validate(self) -> None:
        """Increase confidence after a validating observation."""
        self.validated_count += 1
        total = self.validated_count + self.invalidated_count
        self.confidence = self.validated_count / total if total > 0 else 0.5

    def invalidate(self) -> None:
        """Decrease confidence after a contradicting observation."""
        self.invalidated_count += 1
        total = self.validated_count + self.invalidated_count
        self.confidence = self.validated_count / total if total > 0 else 0.5

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for storage."""
        return {
            "id": str(self.id),
            "category": self.category,
            "insight": self.insight,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "validated_count": self.validated_count,
            "invalidated_count": self.invalidated_count,
            "source_generation": self.source_generation,
            "source_agent_id": str(self.source_agent_id) if self.source_agent_id else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeEntry":
        """Deserialize from dict."""
        return cls(
            id=UUID(data["id"]) if isinstance(data.get("id"), str) else data.get("id", uuid4()),
            category=data.get("category", ""),
            insight=data.get("insight", ""),
            confidence=data.get("confidence", 0.5),
            evidence=data.get("evidence", {}),
            validated_count=data.get("validated_count", 0),
            invalidated_count=data.get("invalidated_count", 0),
            source_generation=data.get("source_generation", 0),
            source_agent_id=(
                UUID(data["source_agent_id"])
                if isinstance(data.get("source_agent_id"), str)
                else data.get("source_agent_id")
            ),
        )


@dataclass
class SimulatedTrade:
    """A single simulated trade within a generation."""

    agent_id: UUID
    symbol: str
    side: str  # "BUY" or "SELL"
    quantity: Decimal
    price: Decimal
    timestamp: datetime
    bar_index: int
    reason: str = ""
    is_option: bool = False
    option_type: str = ""  # "CALL" or "PUT"
    strike: Decimal = Decimal("0")
    underlying: str = ""
    leg_group_id: str = ""  # Groups legs of multi-leg strategies

    @property
    def notional_value(self) -> Decimal:
        """Absolute notional value of the trade."""
        return abs(self.quantity * self.price)


@dataclass
class SimulatedPosition:
    """An open position held by a simulated agent."""

    symbol: str
    quantity: Decimal  # Positive = long, negative = short
    average_cost: Decimal
    entry_bar: int
    is_option: bool = False
    option_type: str = ""  # "CALL" or "PUT"
    strike: Decimal = Decimal("0")
    expiry_bar: int = -1  # Bar index when option expires
    underlying: str = ""
    contract_multiplier: int = 100
    delta: Decimal = Decimal("0")
    gamma: Decimal = Decimal("0")
    theta: Decimal = Decimal("0")
    vega: Decimal = Decimal("0")
    iv: Decimal = Decimal("0")
    leg_group_id: str = ""

    @property
    def is_long(self) -> bool:
        return self.quantity > 0

    @property
    def is_short(self) -> bool:
        return self.quantity < 0

    def unrealized_pnl(self, current_price: Decimal) -> Decimal:
        """Calculate unrealized P&L at a given price."""
        if self.is_option:
            return self.quantity * (current_price - self.average_cost) * self.contract_multiplier
        return self.quantity * (current_price - self.average_cost)

    def market_value(self, current_price: Decimal) -> Decimal:
        """Calculate current market value."""
        if self.is_option:
            return abs(self.quantity) * current_price * self.contract_multiplier
        return abs(self.quantity) * current_price


@dataclass
class AgentBarState:
    """Snapshot of one agent's state at a specific bar."""

    agent_id: UUID
    equity: float
    cash: float
    positions: list[dict[str, Any]]
    trade_this_bar: dict[str, Any] | None
    drawdown_pct: float
    is_dead: bool


@dataclass
class BarSnapshot:
    """Snapshot of all state at a single bar, used for playback."""

    bar_index: int
    timestamp: datetime
    prices: dict[str, float]
    ohlcv: dict[str, dict[str, float]]  # symbol -> {o, h, l, c, v}
    agents: list[AgentBarState]


@dataclass
class AgentSimState:
    """Mutable state for one agent during a simulated generation."""

    agent_id: UUID
    config: dict[str, Any]
    cash: Decimal
    positions: dict[str, SimulatedPosition] = field(default_factory=dict)
    trades: list[SimulatedTrade] = field(default_factory=list)
    peak_equity: Decimal = Decimal("0")
    max_drawdown: Decimal = Decimal("0")
    max_drawdown_pct: Decimal = Decimal("0")
    daily_pnl: Decimal = Decimal("0")
    daily_loss_triggered: bool = False
    drawdown_killed: bool = False
    equity_curve: list[Decimal] = field(default_factory=list)

    def total_equity(self, prices: dict[str, Decimal]) -> Decimal:
        """Calculate total equity (cash + position value)."""
        positions_value = Decimal("0")
        for symbol, pos in self.positions.items():
            if symbol in prices:
                positions_value += pos.quantity * prices[symbol]
        return self.cash + positions_value

    def update_peak_and_drawdown(self, prices: dict[str, Decimal]) -> None:
        """Update peak equity and max drawdown tracking."""
        equity = self.total_equity(prices)
        self.equity_curve.append(equity)
        if equity > self.peak_equity:
            self.peak_equity = equity
        if self.peak_equity > 0:
            drawdown = self.peak_equity - equity
            drawdown_pct = drawdown / self.peak_equity
            if drawdown > self.max_drawdown:
                self.max_drawdown = drawdown
            if drawdown_pct > self.max_drawdown_pct:
                self.max_drawdown_pct = drawdown_pct
