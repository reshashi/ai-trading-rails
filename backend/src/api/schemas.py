"""Pydantic schemas for API request/response validation."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.database.models import AgentStatus, OrderStatus, TournamentStatus


# =============================================================================
# Agent Schemas
# =============================================================================


class AgentBase(BaseModel):
    """Base agent schema with common fields."""

    name: str = Field(..., min_length=1, max_length=255, description="Agent name")
    description: Optional[str] = Field(None, description="Agent description")
    initial_capital: Decimal = Field(
        ..., gt=0, decimal_places=2, description="Initial capital in USD"
    )
    paper_trading: bool = Field(default=True, description="Whether to use paper trading")
    max_position_size: Decimal = Field(
        ..., gt=0, decimal_places=2, description="Maximum position size in USD"
    )
    daily_loss_limit: Decimal = Field(
        ..., gt=0, decimal_places=2, description="Daily loss limit in USD"
    )
    max_drawdown_pct: Decimal = Field(
        ..., gt=0, le=100, decimal_places=2, description="Maximum drawdown percentage"
    )
    config: Optional[dict[str, Any]] = Field(None, description="Additional configuration")


class AgentCreate(AgentBase):
    """Schema for creating a new agent."""

    pass


class AgentUpdate(BaseModel):
    """Schema for updating an agent (all fields optional)."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[AgentStatus] = None
    paper_trading: Optional[bool] = None
    max_position_size: Optional[Decimal] = Field(None, gt=0, decimal_places=2)
    daily_loss_limit: Optional[Decimal] = Field(None, gt=0, decimal_places=2)
    max_drawdown_pct: Optional[Decimal] = Field(None, gt=0, le=100, decimal_places=2)
    config: Optional[dict[str, Any]] = None


class AgentResponse(AgentBase):
    """Schema for agent response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: AgentStatus
    current_capital: Decimal
    created_at: datetime
    updated_at: datetime
    terminated_at: Optional[datetime] = None


class AgentListResponse(BaseModel):
    """Schema for listing agents."""

    agents: list[AgentResponse]
    total: int


# =============================================================================
# Trade Schemas
# =============================================================================


class TradeBase(BaseModel):
    """Base trade schema with common fields."""

    symbol: str = Field(..., min_length=1, max_length=20, description="Trading symbol")
    side: str = Field(..., pattern="^(BUY|SELL)$", description="Trade side (BUY or SELL)")
    quantity: Decimal = Field(..., gt=0, decimal_places=8, description="Trade quantity")
    price: Decimal = Field(..., gt=0, decimal_places=8, description="Trade price")
    commission: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=4)

    # Options-specific fields
    is_option: bool = Field(default=False, description="Whether this is an options trade")
    option_type: Optional[str] = Field(
        None, pattern="^(CALL|PUT)$", description="Option type (CALL or PUT)"
    )
    strike: Optional[Decimal] = Field(None, gt=0, decimal_places=2, description="Strike price")
    expiry: Optional[datetime] = Field(None, description="Option expiry date")

    @field_validator("option_type", "strike", "expiry")
    @classmethod
    def validate_option_fields(cls, v: Any, info: Any) -> Any:
        """Validate that option fields are provided for options trades."""
        return v


class TradeCreate(TradeBase):
    """Schema for creating a new trade."""

    agent_id: UUID = Field(..., description="Associated agent ID")
    order_id: Optional[UUID] = Field(None, description="Associated order ID")
    executed_at: Optional[datetime] = Field(
        None, description="Execution timestamp (defaults to now)"
    )


class TradeResponse(TradeBase):
    """Schema for trade response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    order_id: Optional[UUID] = None
    executed_at: datetime
    created_at: datetime


class TradeListResponse(BaseModel):
    """Schema for listing trades."""

    trades: list[TradeResponse]
    total: int


# =============================================================================
# Order Schemas
# =============================================================================


class OrderResponse(BaseModel):
    """Schema for order response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    broker_order_id: Optional[str] = None
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    status: OrderStatus
    filled_quantity: Decimal
    average_fill_price: Optional[Decimal] = None
    created_at: datetime
    submitted_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None


# =============================================================================
# Leaderboard Schemas
# =============================================================================


class LeaderboardEntry(BaseModel):
    """Schema for a single leaderboard entry."""

    model_config = ConfigDict(from_attributes=True)

    rank: int = Field(..., ge=1, description="Leaderboard rank")
    agent_id: UUID
    agent_name: str
    status: AgentStatus

    # Performance metrics
    initial_capital: Decimal
    current_capital: Decimal
    total_return: Decimal = Field(..., description="Total return in USD")
    total_return_pct: Decimal = Field(..., description="Total return percentage")

    # Trading metrics
    total_trades: int = Field(..., ge=0)
    winning_trades: int = Field(..., ge=0)
    losing_trades: int = Field(..., ge=0)
    win_rate: Optional[Decimal] = Field(None, ge=0, le=100)

    # Risk metrics
    max_drawdown_pct: Optional[Decimal] = Field(None, description="Maximum drawdown percentage")
    sharpe_ratio: Optional[Decimal] = Field(None, description="Sharpe ratio")

    # Time metrics
    days_active: int = Field(..., ge=0)
    created_at: datetime


class LeaderboardResponse(BaseModel):
    """Schema for leaderboard response."""

    entries: list[LeaderboardEntry]
    total: int
    sort_by: str
    sort_order: str


# =============================================================================
# Common Schemas
# =============================================================================


class ErrorResponse(BaseModel):
    """Schema for error responses."""

    detail: str
    code: Optional[str] = None


class SuccessResponse(BaseModel):
    """Schema for generic success responses."""

    message: str
    data: Optional[dict[str, Any]] = None


# =============================================================================
# Tournament Schemas
# =============================================================================


class TournamentCreate(BaseModel):
    """Schema for creating a new tournament."""

    name: str = Field(..., min_length=1, max_length=255, description="Tournament name")
    hypothesis: str = Field(
        ..., min_length=10, description="The hypothesis being tested in this tournament"
    )
    symbols: list[str] = Field(
        ..., min_length=1, description="Trading symbols for this tournament"
    )
    agent_count: int = Field(
        default=10, ge=2, le=50, description="Number of agents per generation"
    )
    generation_duration_hours: int = Field(
        default=168, ge=1, le=720, description="Duration of each generation in hours"
    )
    max_generations: int = Field(
        default=10, ge=2, le=50, description="Maximum number of generations"
    )
    initial_capital_per_agent: Decimal = Field(
        default=Decimal("100000"), gt=0, description="Starting capital for each agent"
    )
    survival_rate: float = Field(
        default=0.1, gt=0, lt=1, description="Fraction of agents that survive each generation"
    )
    use_real_data: bool = Field(
        default=False,
        description="Use real historical market data instead of synthetic mock data",
    )
    timeframe: str = Field(
        default="1h",
        pattern="^(1m|5m|15m|30m|1h|4h|1d|1w|1M)$",
        description="Bar timeframe when using real data",
    )
    asset_type: str = Field(
        default="equity",
        pattern="^(equity|options|mixed)$",
        description="Asset type: equity, options, or mixed",
    )
    start_date: Optional[str] = Field(
        None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Start date (ISO format YYYY-MM-DD)",
    )
    end_date: Optional[str] = Field(
        None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="End date (ISO format YYYY-MM-DD)",
    )

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, v: list[str]) -> list[str]:
        """Validate and sanitize trading symbols."""
        if len(v) > 20:
            raise ValueError("Maximum of 20 symbols allowed per tournament")
        symbol_pattern = re.compile(r"^[A-Za-z0-9\-\.\/\=]{1,20}$")
        cleaned: list[str] = []
        for symbol in v:
            symbol = symbol.strip()
            if not symbol_pattern.match(symbol):
                raise ValueError(
                    f"Invalid symbol '{symbol}': must be 1-20 alphanumeric characters "
                    "(dashes, dots, slashes, and equals signs also allowed)"
                )
            cleaned.append(symbol)
        return cleaned


class TournamentResponse(BaseModel):
    """Schema for tournament response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    hypothesis: str
    status: str
    config: dict
    current_generation_num: int
    max_generations: int
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class TournamentDetailResponse(TournamentResponse):
    """Schema for tournament detail response with generation info."""

    generations: list["GenerationResponse"] = []
    agent_count: int = 0
    best_return_pct: Optional[float] = None
    time_windows: Optional[dict] = Field(
        None, description="Time windows when using real historical data"
    )


class TournamentListResponse(BaseModel):
    """Schema for listing tournaments."""

    tournaments: list[TournamentResponse]
    total: int


class GenerationResponse(BaseModel):
    """Schema for generation response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    generation_num: int
    status: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_hours: int
    agent_count: int
    survivors: int
    best_return_pct: Optional[float] = None
    avg_return_pct: Optional[float] = None
    knowledge_summary: Optional[dict] = None
    data_phase: Optional[str] = Field(
        None, description="Data phase: 'training' or 'exam' when using real data"
    )


class KnowledgeEntryResponse(BaseModel):
    """Schema for knowledge entry response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: str
    insight: str
    confidence: float
    evidence: Optional[dict] = None
    validated_count: int
    invalidated_count: int


class KnowledgeListResponse(BaseModel):
    """Schema for listing knowledge entries."""

    entries: list[KnowledgeEntryResponse]
    total: int


class KnowledgeSummaryResponse(BaseModel):
    """Schema for knowledge summary response."""

    tournament_id: UUID
    total_entries: int
    categories: dict[str, int]
    top_insights: list[KnowledgeEntryResponse]
    avg_confidence: float


class TournamentLeaderboardEntry(BaseModel):
    """Schema for a single tournament leaderboard entry."""

    rank: int
    agent_id: UUID
    agent_name: str
    generation_num: int
    total_return_pct: float
    sharpe_ratio: Optional[float] = None
    max_drawdown_pct: Optional[float] = None
    win_rate: Optional[float] = None
    status: str


class TournamentLeaderboardResponse(BaseModel):
    """Schema for tournament leaderboard response."""

    entries: list[TournamentLeaderboardEntry]
    total: int
    tournament_id: UUID


# =============================================================================
# Playback Schemas
# =============================================================================


class PlaybackBarAgent(BaseModel):
    """Agent state at a single bar for playback."""

    id: str
    equity: float
    cash: float
    positions_count: int
    trade: Optional[dict] = None
    is_dead: bool = False
    drawdown_pct: float = 0.0


class PlaybackBarCandle(BaseModel):
    """OHLCV candle for a single bar."""

    o: float
    h: float
    l: float
    c: float
    v: float


class PlaybackBar(BaseModel):
    """A single bar of playback data."""

    bar_index: int
    timestamp: str
    candles: dict[str, PlaybackBarCandle]
    agents: list[PlaybackBarAgent]


class PlaybackMetadataResponse(BaseModel):
    """Metadata for playback of a generation."""

    total_bars: int
    symbols: list[str]
    agents: list[dict]
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class PlaybackBarsResponse(BaseModel):
    """Paginated playback bars."""

    bars: list[PlaybackBar]
    total_bars: int


class ValidateDatesRequest(BaseModel):
    """Request for date validation."""

    symbols: list[str]
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    timeframe: str = Field(default="1h", pattern="^(1m|5m|15m|30m|1h|4h|1d|1w|1M)$")


class ValidateDatesResponse(BaseModel):
    """Response for date validation."""

    valid: bool
    available_bars: int = 0
    error: Optional[str] = None
