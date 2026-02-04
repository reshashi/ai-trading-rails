"""Type definitions for the agent framework."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class AgentState(str, Enum):
    """Agent lifecycle states."""

    INITIALIZING = "initializing"
    RESEARCHING = "researching"
    ACTIVE = "active"
    PAUSED = "paused"
    TERMINATED = "terminated"
    ERROR = "error"


class OrderSide(str, Enum):
    """Order direction."""

    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    """Order type."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OptionType(str, Enum):
    """Option contract type."""

    CALL = "CALL"
    PUT = "PUT"


@dataclass
class AgentConfig:
    """Configuration for a trading agent."""

    name: str
    strategy_name: str
    initial_capital: Decimal
    paper_trading: bool = True
    max_position_size: Decimal = Decimal("10000")
    daily_loss_limit: Decimal = Decimal("1000")
    max_drawdown_pct: Decimal = Decimal("10.0")
    description: str | None = None
    config: dict[str, Any] = field(default_factory=dict)
    duration_days: int | None = None


@dataclass
class Order:
    """Order to be submitted."""

    symbol: str
    side: OrderSide
    quantity: Decimal
    order_type: OrderType = OrderType.MARKET
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    # Options fields
    is_option: bool = False
    option_type: OptionType | None = None
    strike: Decimal | None = None
    expiry: datetime | None = None


@dataclass
class OrderResult:
    """Result of order submission."""

    order_id: UUID
    broker_order_id: str | None
    status: str
    message: str | None = None
    filled_quantity: Decimal = Decimal("0")
    average_fill_price: Decimal | None = None


@dataclass
class Position:
    """Current position in a security."""

    symbol: str
    quantity: Decimal
    average_cost: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    is_option: bool = False
    option_type: OptionType | None = None
    strike: Decimal | None = None
    expiry: datetime | None = None


@dataclass
class Portfolio:
    """Portfolio summary."""

    total_value: Decimal
    cash_balance: Decimal
    positions_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    buying_power: Decimal
    margin_used: Decimal = Decimal("0")
    day_trades_remaining: int = 3


@dataclass
class AnalysisResult:
    """Result of market analysis."""

    symbol: str
    timestamp: datetime
    analyses: dict[str, Any]
    signals: list[str]
    confidence: float
    raw_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Strategy:
    """Trading strategy definition."""

    id: UUID = field(default_factory=uuid4)
    name: str = ""
    description: str = ""
    version: int = 1
    entry_criteria: dict[str, Any] = field(default_factory=dict)
    exit_criteria: dict[str, Any] = field(default_factory=dict)
    risk_parameters: dict[str, Any] = field(default_factory=dict)
    is_active: bool = True


@dataclass
class StrategyDelta:
    """Changes to apply to a strategy."""

    entry_criteria: dict[str, Any] | None = None
    exit_criteria: dict[str, Any] | None = None
    risk_parameters: dict[str, Any] | None = None
    description: str | None = None


@dataclass
class Learning:
    """A learning extracted from reflection."""

    category: str  # e.g., "entry_timing", "risk_management", "exit_strategy"
    insight: str
    evidence: str
    confidence: float
    actionable: bool = True


@dataclass
class Improvement:
    """A suggested improvement based on learnings."""

    target: str  # e.g., "entry_criteria", "exit_criteria", "risk_parameters"
    current_value: Any
    suggested_value: Any
    rationale: str
    expected_impact: str
    priority: str = "medium"  # low, medium, high


@dataclass
class PerformanceSummary:
    """Performance summary for a period."""

    period_start: datetime
    period_end: datetime
    starting_capital: Decimal
    ending_capital: Decimal
    total_return: Decimal
    total_return_pct: Decimal
    trades_count: int
    winning_trades: int
    losing_trades: int
    win_rate: Decimal
    max_drawdown: Decimal
    max_drawdown_pct: Decimal
    sharpe_ratio: Decimal | None = None
    profit_factor: Decimal | None = None


@dataclass
class ReflectionReport:
    """Report from agent reflection."""

    id: UUID = field(default_factory=uuid4)
    agent_id: UUID = field(default_factory=uuid4)
    period_start: datetime = field(default_factory=datetime.utcnow)
    period_end: datetime = field(default_factory=datetime.utcnow)
    performance: PerformanceSummary | None = None
    analysis: str = ""
    learnings: list[Learning] = field(default_factory=list)
    improvements: list[Improvement] = field(default_factory=list)
    analysis_accuracy: dict[str, float] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class FinalReport:
    """Final report when agent terminates."""

    agent_id: UUID
    started_at: datetime
    terminated_at: datetime
    termination_reason: str
    final_capital: Decimal
    total_return: Decimal
    total_return_pct: Decimal
    total_trades: int
    win_rate: Decimal
    max_drawdown: Decimal
    liquidated_positions: list[Position] = field(default_factory=list)
    reflections_count: int = 0
    strategy_versions: int = 1


@dataclass
class MarketContext:
    """Market context for trade analysis."""

    symbol: str
    current_price: Decimal
    bid: Decimal
    ask: Decimal
    volume: int
    daily_high: Decimal
    daily_low: Decimal
    daily_open: Decimal
    prev_close: Decimal
    timestamp: datetime


@dataclass
class TradeDecision:
    """LLM decision about a trade."""

    action: str  # "hold", "buy", "sell", "close"
    rationale: str
    confidence: float
    suggested_order: Order | None = None
    risk_assessment: str = ""


@dataclass
class Hypothesis:
    """A trading hypothesis to test."""

    id: UUID = field(default_factory=uuid4)
    name: str = ""
    description: str = ""
    hypothesis: str = ""
    success_metrics: list[dict[str, Any]] = field(default_factory=list)
    entry_criteria: dict[str, Any] = field(default_factory=dict)
    exit_criteria: dict[str, Any] = field(default_factory=dict)
    duration_days: int = 10
    initial_capital: Decimal = Decimal("10000")
    status: str = "pending"  # pending, running, completed, failed


@dataclass
class ExperimentResult:
    """Result of a hypothesis experiment."""

    hypothesis_id: UUID
    status: str
    start_time: datetime
    end_time: datetime | None
    performance: PerformanceSummary | None
    conclusion: str
    success: bool
    notes: list[str] = field(default_factory=list)
