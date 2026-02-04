"""Risk limit definitions."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional


@dataclass
class RiskLimits:
    """Risk limits for an agent or account."""

    # Position limits
    max_position_value: Decimal = Decimal("50000")  # Max value per position
    max_position_quantity: int = 10000  # Max shares per position
    max_total_positions: int = 20  # Max number of positions

    # Portfolio limits
    max_portfolio_concentration: Decimal = Decimal("0.20")  # 20% max per position
    max_sector_concentration: Decimal = Decimal("0.40")  # 40% max per sector
    max_gross_exposure: Decimal = Decimal("2.0")  # 2x leverage
    max_net_exposure: Decimal = Decimal("1.5")  # 1.5x net long/short

    # Loss limits
    daily_loss_limit: Decimal = Decimal("5000")  # Max daily loss
    max_drawdown_percent: Decimal = Decimal("10")  # 10% max drawdown from peak
    trailing_stop_percent: Decimal = Decimal("2")  # 2% trailing stop

    # Order limits
    max_single_order_value: Decimal = Decimal("25000")
    max_orders_per_minute: int = 10
    max_orders_per_day: int = 100

    # Options-specific limits
    max_options_exposure: Decimal = Decimal("0.10")  # 10% of portfolio
    max_delta_exposure: Decimal = Decimal("50000")  # Max dollar delta
    max_contracts_per_order: int = 50

    # Time-based limits
    no_trading_before_open_minutes: int = 5  # Wait 5 min after open
    no_trading_before_close_minutes: int = 15  # Stop 15 min before close

    def __post_init__(self):
        """Validate limits after initialization."""
        if self.max_position_value <= 0:
            raise ValueError("max_position_value must be positive")
        if self.daily_loss_limit <= 0:
            raise ValueError("daily_loss_limit must be positive")
        if not (0 < self.max_drawdown_percent <= 100):
            raise ValueError("max_drawdown_percent must be between 0 and 100")
        if not (0 < self.max_portfolio_concentration <= 1):
            raise ValueError("max_portfolio_concentration must be between 0 and 1")


@dataclass
class RiskState:
    """Current risk state for an agent."""

    # Daily tracking
    daily_pnl: Decimal = Decimal("0")
    daily_orders: int = 0
    orders_this_minute: int = 0

    # Peak tracking for drawdown
    peak_portfolio_value: Decimal = Decimal("0")
    current_portfolio_value: Decimal = Decimal("0")

    # Exposure tracking
    gross_exposure: Decimal = Decimal("0")
    net_exposure: Decimal = Decimal("0")
    options_exposure: Decimal = Decimal("0")
    delta_exposure: Decimal = Decimal("0")

    # Position tracking
    position_count: int = 0
    largest_position_weight: Decimal = Decimal("0")

    # Status flags
    kill_switch_active: bool = False
    trading_halted: bool = False
    halt_reason: Optional[str] = None

    @property
    def current_drawdown_percent(self) -> Decimal:
        """Calculate current drawdown from peak."""
        if self.peak_portfolio_value == 0:
            return Decimal("0")
        return (
            (self.peak_portfolio_value - self.current_portfolio_value)
            / self.peak_portfolio_value
            * 100
        )

    @property
    def daily_loss_percent(self) -> Decimal:
        """Calculate daily loss as percent of starting value."""
        starting = self.current_portfolio_value - self.daily_pnl
        if starting == 0:
            return Decimal("0")
        return abs(min(self.daily_pnl, Decimal("0"))) / starting * 100


@dataclass
class RiskCheckResult:
    """Result of a risk check."""

    passed: bool
    check_name: str
    message: str = ""
    current_value: Optional[Decimal] = None
    limit_value: Optional[Decimal] = None

    @property
    def usage_percent(self) -> Optional[Decimal]:
        """Calculate usage as percent of limit."""
        if self.current_value is None or self.limit_value is None:
            return None
        if self.limit_value == 0:
            return None
        return (self.current_value / self.limit_value * 100).quantize(Decimal("0.01"))


@dataclass
class RiskReport:
    """Comprehensive risk report."""

    timestamp: Decimal = field(default_factory=lambda: Decimal("0"))
    risk_state: RiskState = field(default_factory=RiskState)
    limits: RiskLimits = field(default_factory=RiskLimits)
    checks: list[RiskCheckResult] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        """Check if all risk checks passed."""
        return all(check.passed for check in self.checks)

    @property
    def failed_checks(self) -> list[RiskCheckResult]:
        """Get list of failed checks."""
        return [check for check in self.checks if not check.passed]

    @property
    def warnings(self) -> list[RiskCheckResult]:
        """Get checks that are approaching limits (>75% usage)."""
        warnings = []
        for check in self.checks:
            if check.passed and check.usage_percent is not None:
                if check.usage_percent > 75:
                    warnings.append(check)
        return warnings


# Default risk limit presets
CONSERVATIVE_LIMITS = RiskLimits(
    max_position_value=Decimal("10000"),
    max_portfolio_concentration=Decimal("0.10"),
    daily_loss_limit=Decimal("1000"),
    max_drawdown_percent=Decimal("5"),
    max_gross_exposure=Decimal("1.0"),
    max_options_exposure=Decimal("0.05"),
)

MODERATE_LIMITS = RiskLimits(
    max_position_value=Decimal("25000"),
    max_portfolio_concentration=Decimal("0.15"),
    daily_loss_limit=Decimal("2500"),
    max_drawdown_percent=Decimal("8"),
    max_gross_exposure=Decimal("1.5"),
    max_options_exposure=Decimal("0.10"),
)

AGGRESSIVE_LIMITS = RiskLimits(
    max_position_value=Decimal("50000"),
    max_portfolio_concentration=Decimal("0.25"),
    daily_loss_limit=Decimal("5000"),
    max_drawdown_percent=Decimal("15"),
    max_gross_exposure=Decimal("2.0"),
    max_options_exposure=Decimal("0.20"),
)
