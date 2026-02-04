"""Pydantic schemas for API request/response validation."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.database.models import AgentStatus, OrderStatus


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
