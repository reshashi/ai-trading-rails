"""Portfolio-specific models."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID


@dataclass
class PositionSnapshot:
    """Snapshot of a single position."""

    symbol: str
    quantity: Decimal
    average_cost: Decimal
    market_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_percent: Decimal
    realized_pnl: Decimal
    cost_basis: Decimal
    weight: Decimal  # Percentage of portfolio

    # Options-specific
    is_option: bool = False
    option_type: Optional[str] = None
    strike: Optional[Decimal] = None
    expiry: Optional[datetime] = None
    underlying: Optional[str] = None
    delta_exposure: Optional[Decimal] = None

    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class PnLSummary:
    """Profit and loss summary."""

    # Daily P&L
    daily_realized_pnl: Decimal
    daily_unrealized_pnl: Decimal
    daily_total_pnl: Decimal
    daily_pnl_percent: Decimal

    # Total P&L
    total_realized_pnl: Decimal
    total_unrealized_pnl: Decimal
    total_pnl: Decimal
    total_pnl_percent: Decimal

    # Period stats
    period_start: datetime
    period_end: datetime
    starting_value: Decimal
    ending_value: Decimal

    # Trade stats
    winning_trades: int = 0
    losing_trades: int = 0
    total_trades: int = 0
    win_rate: Decimal = Decimal("0")
    average_win: Decimal = Decimal("0")
    average_loss: Decimal = Decimal("0")
    profit_factor: Decimal = Decimal("0")

    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class MarginInfo:
    """Margin and leverage information."""

    # Margin balances
    initial_margin: Decimal
    maintenance_margin: Decimal
    available_margin: Decimal

    # Leverage
    gross_leverage: Decimal  # Total exposure / equity
    net_leverage: Decimal  # Net exposure / equity

    # Buying power
    buying_power: Decimal
    day_trading_buying_power: Decimal

    # Margin usage percentages
    margin_usage_percent: Decimal
    maintenance_excess: Decimal

    # Warnings
    is_margin_call: bool = False
    margin_call_amount: Decimal = Decimal("0")

    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class PortfolioSummary:
    """Complete portfolio summary."""

    agent_id: UUID

    # Values
    total_value: Decimal
    cash_balance: Decimal
    securities_value: Decimal

    # Counts
    position_count: int
    long_positions: int
    short_positions: int

    # Concentration
    largest_position_weight: Decimal
    top_5_concentration: Decimal

    # Exposure
    long_exposure: Decimal
    short_exposure: Decimal
    net_exposure: Decimal
    gross_exposure: Decimal

    # Options exposure
    options_exposure: Decimal
    total_delta: Decimal

    # P&L
    pnl_summary: PnLSummary
    margin_info: MarginInfo

    # Positions
    positions: list[PositionSnapshot]

    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class TradeRecord:
    """Record of an executed trade for P&L calculation."""

    trade_id: str
    symbol: str
    side: str  # BUY, SELL
    quantity: Decimal
    price: Decimal
    commission: Decimal
    executed_at: datetime
    realized_pnl: Decimal = Decimal("0")

    @property
    def total_cost(self) -> Decimal:
        """Total cost including commission."""
        return self.price * self.quantity + self.commission

    @property
    def net_proceeds(self) -> Decimal:
        """Net proceeds after commission."""
        return self.price * self.quantity - self.commission
