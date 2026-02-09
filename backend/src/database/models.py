"""SQLAlchemy database models."""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all models."""

    pass


class AgentStatus(str, enum.Enum):
    """Agent lifecycle status."""

    INITIALIZING = "initializing"
    RESEARCHING = "researching"
    ACTIVE = "active"
    PAUSED = "paused"
    TERMINATED = "terminated"
    ERROR = "error"


class OrderStatus(str, enum.Enum):
    """Order lifecycle status."""

    PENDING = "pending"
    SUBMITTED = "submitted"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class Agent(Base):
    """Trading agent configuration and state."""

    __tablename__ = "agents"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[AgentStatus] = mapped_column(
        Enum(AgentStatus), default=AgentStatus.INITIALIZING
    )

    # Configuration
    initial_capital: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    current_capital: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    paper_trading: Mapped[bool] = mapped_column(Boolean, default=True)

    # Risk parameters
    max_position_size: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    daily_loss_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    max_drawdown_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)

    # Metadata
    config: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    terminated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Relationships
    trades: Mapped[list["Trade"]] = relationship("Trade", back_populates="agent")
    orders: Mapped[list["Order"]] = relationship("Order", back_populates="agent")
    positions: Mapped[list["Position"]] = relationship("Position", back_populates="agent")
    strategies: Mapped[list["Strategy"]] = relationship("Strategy", back_populates="agent")
    reflections: Mapped[list["Reflection"]] = relationship("Reflection", back_populates="agent")

    __table_args__ = (Index("ix_agents_status", "status"),)


class Trade(Base):
    """Executed trade record."""

    __tablename__ = "trades"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id"))
    order_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id"))

    # Trade details
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)  # BUY, SELL
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    commission: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))

    # Options-specific
    is_option: Mapped[bool] = mapped_column(Boolean, default=False)
    option_type: Mapped[Optional[str]] = mapped_column(String(10))  # CALL, PUT
    strike: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    expiry: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Timestamps
    executed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    agent: Mapped["Agent"] = relationship("Agent", back_populates="trades")
    order: Mapped[Optional["Order"]] = relationship("Order", back_populates="trades")

    __table_args__ = (
        Index("ix_trades_agent_id", "agent_id"),
        Index("ix_trades_symbol", "symbol"),
        Index("ix_trades_executed_at", "executed_at"),
    )


class Order(Base):
    """Order lifecycle record."""

    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id"))
    broker_order_id: Mapped[Optional[str]] = mapped_column(String(100))

    # Order details
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    order_type: Mapped[str] = mapped_column(String(20), nullable=False)  # MARKET, LIMIT, etc.
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    limit_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 8))
    stop_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 8))

    # Status
    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus), default=OrderStatus.PENDING)
    filled_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=Decimal("0"))
    average_fill_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 8))

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    filled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Audit
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text)

    # Relationships
    agent: Mapped["Agent"] = relationship("Agent", back_populates="orders")
    trades: Mapped[list["Trade"]] = relationship("Trade", back_populates="order")

    __table_args__ = (
        Index("ix_orders_agent_id", "agent_id"),
        Index("ix_orders_status", "status"),
    )


class Position(Base):
    """Position snapshot."""

    __tablename__ = "positions"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id"))

    # Position details
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    average_cost: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    market_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    # Options-specific
    is_option: Mapped[bool] = mapped_column(Boolean, default=False)
    option_type: Mapped[Optional[str]] = mapped_column(String(10))
    strike: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    expiry: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Snapshot timestamp
    snapshot_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    agent: Mapped["Agent"] = relationship("Agent", back_populates="positions")

    __table_args__ = (
        Index("ix_positions_agent_id", "agent_id"),
        Index("ix_positions_symbol", "symbol"),
    )


class Strategy(Base):
    """Strategy version with diff tracking."""

    __tablename__ = "strategies"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id"))

    # Strategy details
    version: Mapped[int] = mapped_column(default=1)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    # Strategy content
    entry_criteria: Mapped[dict] = mapped_column(JSON, nullable=False)
    exit_criteria: Mapped[dict] = mapped_column(JSON, nullable=False)
    risk_parameters: Mapped[dict] = mapped_column(JSON, nullable=False)

    # Version tracking
    diff_from_previous: Mapped[Optional[dict]] = mapped_column(JSON)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    agent: Mapped["Agent"] = relationship("Agent", back_populates="strategies")

    __table_args__ = (Index("ix_strategies_agent_id", "agent_id"),)


class Reflection(Base):
    """Agent daily reflection and learnings."""

    __tablename__ = "reflections"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id"))

    # Reflection period
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Performance summary
    starting_capital: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    ending_capital: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    trades_count: Mapped[int] = mapped_column(default=0)
    win_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    max_drawdown: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))

    # Analysis accuracy
    fib_accuracy: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    wave_accuracy: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))

    # Reflection content
    analysis: Mapped[str] = mapped_column(Text, nullable=False)
    learnings: Mapped[list] = mapped_column(JSON, default=list)
    improvements: Mapped[list] = mapped_column(JSON, default=list)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    agent: Mapped["Agent"] = relationship("Agent", back_populates="reflections")

    __table_args__ = (Index("ix_reflections_agent_id", "agent_id"),)


class Experiment(Base):
    """Hypothesis testing experiment."""

    __tablename__ = "experiments"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.id"))

    # Hypothesis definition
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    success_metrics: Mapped[list] = mapped_column(JSON, nullable=False)

    # Configuration
    entry_criteria: Mapped[dict] = mapped_column(JSON, nullable=False)
    exit_criteria: Mapped[dict] = mapped_column(JSON, nullable=False)
    duration_days: Mapped[int] = mapped_column(nullable=False)
    initial_capital: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    # Results
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, running, completed
    results: Mapped[Optional[dict]] = mapped_column(JSON)
    conclusion: Mapped[Optional[str]] = mapped_column(Text)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    __table_args__ = (Index("ix_experiments_status", "status"),)


# =============================================================================
# Tournament Models
# =============================================================================


class TournamentStatus(str, enum.Enum):
    """Tournament lifecycle status."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


class GenerationStatus(str, enum.Enum):
    """Generation lifecycle status within a tournament."""

    PENDING = "pending"
    SPAWNING = "spawning"
    TRADING = "trading"
    EVALUATING = "evaluating"
    CULLED = "culled"
    COMPLETE = "complete"


class Tournament(Base):
    """Evolutionary trading tournament."""

    __tablename__ = "tournaments"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[TournamentStatus] = mapped_column(
        Enum(TournamentStatus), default=TournamentStatus.PENDING
    )
    config: Mapped[Optional[dict]] = mapped_column(JSON)
    current_generation_num: Mapped[int] = mapped_column(Integer, default=0)
    max_generations: Mapped[int] = mapped_column(Integer, default=10)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Relationships
    generations: Mapped[list["Generation"]] = relationship(
        "Generation", back_populates="tournament", cascade="all, delete-orphan"
    )
    knowledge_entries: Mapped[list["KnowledgeEntry"]] = relationship(
        "KnowledgeEntry", back_populates="tournament", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_tournaments_status", "status"),)


class Generation(Base):
    """A single generation within a tournament."""

    __tablename__ = "generations"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tournaments.id"), nullable=False
    )
    generation_num: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[GenerationStatus] = mapped_column(
        Enum(GenerationStatus), default=GenerationStatus.PENDING
    )

    # Timing
    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False)

    # Agent statistics
    agent_count: Mapped[int] = mapped_column(Integer, nullable=False)
    survivors: Mapped[int] = mapped_column(Integer, default=0)

    # Performance statistics
    best_return_pct: Mapped[Optional[float]] = mapped_column(Float)
    avg_return_pct: Mapped[Optional[float]] = mapped_column(Float)

    # Knowledge
    knowledge_summary: Mapped[Optional[dict]] = mapped_column(JSON)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    tournament: Mapped["Tournament"] = relationship("Tournament", back_populates="generations")

    __table_args__ = (
        UniqueConstraint("tournament_id", "generation_num", name="uq_generation_tournament_num"),
        Index("ix_generations_tournament_id", "tournament_id"),
        Index("ix_generations_status", "status"),
    )


class KnowledgeEntry(Base):
    """Knowledge base entry extracted from tournament generations."""

    __tablename__ = "knowledge_entries"

    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tournaments.id"), nullable=False
    )
    generation_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("generations.id")
    )
    agent_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agents.id")
    )

    # Knowledge content
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    insight: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    evidence: Mapped[Optional[dict]] = mapped_column(JSON)

    # Validation tracking
    validated_count: Mapped[int] = mapped_column(Integer, default=0)
    invalidated_count: Mapped[int] = mapped_column(Integer, default=0)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    tournament: Mapped["Tournament"] = relationship(
        "Tournament", back_populates="knowledge_entries"
    )

    __table_args__ = (
        Index("ix_knowledge_entries_tournament_id", "tournament_id"),
        Index("ix_knowledge_entries_category", "category"),
        Index("ix_knowledge_entries_confidence", "confidence"),
    )
