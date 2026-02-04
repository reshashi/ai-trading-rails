"""Brokerage-specific data models."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID


class OrderType(str, Enum):
    """Order type enumeration."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderSide(str, Enum):
    """Order side enumeration."""

    BUY = "BUY"
    SELL = "SELL"


class OrderAction(str, Enum):
    """Order action for options."""

    BUY_TO_OPEN = "BUY_TO_OPEN"
    BUY_TO_CLOSE = "BUY_TO_CLOSE"
    SELL_TO_OPEN = "SELL_TO_OPEN"
    SELL_TO_CLOSE = "SELL_TO_CLOSE"


class BrokerOrderStatus(str, Enum):
    """Broker-side order status."""

    PENDING_SUBMIT = "PENDING_SUBMIT"
    PRE_SUBMITTED = "PRE_SUBMITTED"
    SUBMITTED = "SUBMITTED"
    PENDING_CANCEL = "PENDING_CANCEL"
    CANCELLED = "CANCELLED"
    FILLED = "FILLED"
    INACTIVE = "INACTIVE"
    ERROR = "ERROR"


@dataclass
class AccountSummary:
    """Account summary from broker."""

    account_id: str
    net_liquidation: Decimal
    total_cash: Decimal
    buying_power: Decimal
    gross_position_value: Decimal
    maintenance_margin: Decimal
    available_funds: Decimal
    excess_liquidity: Decimal
    currency: str = "USD"
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Position:
    """Position data from broker."""

    symbol: str
    quantity: Decimal
    average_cost: Decimal
    market_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    account_id: str

    # Options-specific fields
    is_option: bool = False
    option_type: Optional[str] = None  # CALL, PUT
    strike: Optional[Decimal] = None
    expiry: Optional[datetime] = None
    underlying: Optional[str] = None

    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Order:
    """Order to submit to broker."""

    symbol: str
    side: OrderSide
    quantity: Decimal
    order_type: OrderType = OrderType.MARKET

    # Price fields
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None

    # Options-specific
    is_option: bool = False
    option_type: Optional[str] = None
    strike: Optional[Decimal] = None
    expiry: Optional[datetime] = None

    # Metadata
    agent_id: Optional[UUID] = None
    client_order_id: Optional[str] = None
    time_in_force: str = "DAY"  # DAY, GTC, IOC, FOK

    def validate(self) -> list[str]:
        """Validate order parameters. Returns list of validation errors."""
        errors = []

        if self.quantity <= 0:
            errors.append("Quantity must be positive")

        if self.order_type == OrderType.LIMIT and self.limit_price is None:
            errors.append("Limit price required for limit orders")

        if self.order_type == OrderType.STOP and self.stop_price is None:
            errors.append("Stop price required for stop orders")

        if self.order_type == OrderType.STOP_LIMIT:
            if self.stop_price is None:
                errors.append("Stop price required for stop-limit orders")
            if self.limit_price is None:
                errors.append("Limit price required for stop-limit orders")

        if self.is_option:
            if self.option_type not in ("CALL", "PUT"):
                errors.append("Option type must be CALL or PUT")
            if self.strike is None:
                errors.append("Strike price required for options")
            if self.expiry is None:
                errors.append("Expiry date required for options")

        return errors


@dataclass
class OrderResult:
    """Result of order submission."""

    success: bool
    order_id: Optional[str] = None
    broker_order_id: Optional[str] = None
    message: str = ""
    status: BrokerOrderStatus = BrokerOrderStatus.PENDING_SUBMIT
    submitted_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class OrderStatus:
    """Current status of an order."""

    order_id: str
    broker_order_id: Optional[str]
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    filled_quantity: Decimal
    remaining_quantity: Decimal
    average_fill_price: Optional[Decimal]
    status: BrokerOrderStatus
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    commission: Decimal = Decimal("0")
    last_updated: datetime = field(default_factory=datetime.utcnow)

    @property
    def is_active(self) -> bool:
        """Check if order is still active."""
        return self.status in (
            BrokerOrderStatus.PENDING_SUBMIT,
            BrokerOrderStatus.PRE_SUBMITTED,
            BrokerOrderStatus.SUBMITTED,
            BrokerOrderStatus.PENDING_CANCEL,
        )

    @property
    def is_complete(self) -> bool:
        """Check if order is complete (filled or cancelled)."""
        return self.status in (
            BrokerOrderStatus.FILLED,
            BrokerOrderStatus.CANCELLED,
            BrokerOrderStatus.ERROR,
        )
