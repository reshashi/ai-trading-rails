"""Pre-trade validation for orders."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from ..brokerage.models import AccountSummary, Order, OrderSide


@dataclass
class ValidationResult:
    """Result of order validation."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    estimated_cost: Optional[Decimal] = None
    estimated_commission: Optional[Decimal] = None

    def add_error(self, error: str) -> None:
        """Add an error and mark as invalid."""
        self.errors.append(error)
        self.is_valid = False

    def add_warning(self, warning: str) -> None:
        """Add a warning (doesn't invalidate)."""
        self.warnings.append(warning)


@dataclass
class ValidationContext:
    """Context for validation checks."""

    account_summary: AccountSummary
    current_positions: dict[str, Decimal]  # symbol -> quantity
    daily_pnl: Decimal
    agent_id: Optional[UUID] = None

    # Risk limits
    max_position_size: Decimal = Decimal("10000")
    daily_loss_limit: Decimal = Decimal("1000")
    max_single_order_value: Decimal = Decimal("50000")
    max_portfolio_concentration: Decimal = Decimal("0.20")  # 20% max per position


class OrderValidator:
    """Validates orders before submission."""

    def __init__(self):
        self._validators = [
            self._validate_order_structure,
            self._validate_buying_power,
            self._validate_position_limits,
            self._validate_daily_loss_limit,
            self._validate_concentration_limit,
            self._validate_price_reasonability,
        ]

    def validate(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal] = None,
    ) -> ValidationResult:
        """Run all validations on an order.

        Args:
            order: Order to validate
            context: Validation context with account info and limits
            current_price: Current market price of the symbol

        Returns:
            ValidationResult with any errors or warnings
        """
        result = ValidationResult(is_valid=True)

        # Run basic order validation first
        order_errors = order.validate()
        for error in order_errors:
            result.add_error(error)

        if not result.is_valid:
            return result

        # Run all validators
        for validator in self._validators:
            validator(order, context, current_price, result)

        # Calculate estimated cost if we have a price
        if current_price is not None and result.is_valid:
            result.estimated_cost = current_price * order.quantity
            result.estimated_commission = self._estimate_commission(order)

        return result

    def _validate_order_structure(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal],
        result: ValidationResult,
    ) -> None:
        """Validate basic order structure."""
        if not order.symbol:
            result.add_error("Symbol is required")

        if order.quantity <= 0:
            result.add_error("Quantity must be positive")

        if len(order.symbol) > 20:
            result.add_error("Symbol too long (max 20 characters)")

    def _validate_buying_power(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal],
        result: ValidationResult,
    ) -> None:
        """Validate sufficient buying power for the order."""
        if order.side != OrderSide.BUY:
            return

        if current_price is None:
            result.add_warning("Cannot verify buying power without current price")
            return

        estimated_cost = current_price * order.quantity

        if estimated_cost > context.account_summary.buying_power:
            result.add_error(
                f"Insufficient buying power. Required: ${estimated_cost:.2f}, "
                f"Available: ${context.account_summary.buying_power:.2f}"
            )

        # Warn if using significant portion of buying power
        usage_pct = estimated_cost / context.account_summary.buying_power * 100
        if usage_pct > 50:
            result.add_warning(
                f"Order uses {usage_pct:.1f}% of available buying power"
            )

    def _validate_position_limits(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal],
        result: ValidationResult,
    ) -> None:
        """Validate position size limits."""
        if current_price is None:
            return

        order_value = current_price * order.quantity

        # Check single order limit
        if order_value > context.max_single_order_value:
            result.add_error(
                f"Order value ${order_value:.2f} exceeds maximum "
                f"single order limit of ${context.max_single_order_value:.2f}"
            )

        # Check position size limit
        current_position = context.current_positions.get(order.symbol, Decimal("0"))

        if order.side == OrderSide.BUY:
            new_position_value = (current_position + order.quantity) * current_price
        else:
            new_position_value = abs(current_position - order.quantity) * current_price

        if new_position_value > context.max_position_size:
            result.add_error(
                f"Resulting position value ${new_position_value:.2f} would exceed "
                f"maximum position size of ${context.max_position_size:.2f}"
            )

    def _validate_daily_loss_limit(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal],
        result: ValidationResult,
    ) -> None:
        """Validate daily loss limit hasn't been exceeded."""
        if context.daily_pnl < -context.daily_loss_limit:
            result.add_error(
                f"Daily loss limit exceeded. Current P&L: ${context.daily_pnl:.2f}, "
                f"Limit: -${context.daily_loss_limit:.2f}"
            )

        # Warn if approaching limit
        loss_usage = abs(context.daily_pnl) / context.daily_loss_limit * 100
        if loss_usage > 75 and context.daily_pnl < 0:
            result.add_warning(
                f"Approaching daily loss limit ({loss_usage:.1f}% used)"
            )

    def _validate_concentration_limit(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal],
        result: ValidationResult,
    ) -> None:
        """Validate portfolio concentration limits."""
        if current_price is None:
            return

        portfolio_value = context.account_summary.net_liquidation
        if portfolio_value <= 0:
            return

        current_position = context.current_positions.get(order.symbol, Decimal("0"))

        if order.side == OrderSide.BUY:
            new_quantity = current_position + order.quantity
        else:
            new_quantity = current_position - order.quantity

        new_position_value = abs(new_quantity) * current_price
        concentration = new_position_value / portfolio_value

        if concentration > context.max_portfolio_concentration:
            result.add_error(
                f"Position would represent {concentration * 100:.1f}% of portfolio, "
                f"exceeding {context.max_portfolio_concentration * 100:.0f}% limit"
            )

    def _validate_price_reasonability(
        self,
        order: Order,
        context: ValidationContext,
        current_price: Optional[Decimal],
        result: ValidationResult,
    ) -> None:
        """Validate limit/stop prices are reasonable."""
        if current_price is None:
            return

        if order.limit_price is not None:
            deviation = abs(order.limit_price - current_price) / current_price

            if deviation > Decimal("0.10"):  # 10% deviation
                result.add_warning(
                    f"Limit price ${order.limit_price} is {deviation * 100:.1f}% "
                    f"away from current price ${current_price}"
                )

            # Check for obviously wrong limit prices
            if order.side == OrderSide.BUY and order.limit_price > current_price * Decimal("1.5"):
                result.add_warning(
                    "Buy limit price is significantly above market price"
                )
            elif order.side == OrderSide.SELL and order.limit_price < current_price * Decimal("0.5"):
                result.add_warning(
                    "Sell limit price is significantly below market price"
                )

        if order.stop_price is not None:
            deviation = abs(order.stop_price - current_price) / current_price

            if deviation > Decimal("0.20"):  # 20% deviation
                result.add_warning(
                    f"Stop price ${order.stop_price} is {deviation * 100:.1f}% "
                    f"away from current price ${current_price}"
                )

    def _estimate_commission(self, order: Order) -> Decimal:
        """Estimate commission for an order."""
        if order.is_option:
            # Options: $0.65 per contract
            return order.quantity * Decimal("0.65")
        else:
            # Stocks: $1 flat or $0.005 per share, whichever is greater
            per_share = order.quantity * Decimal("0.005")
            return max(Decimal("1.00"), per_share)


# Singleton instance
_validator = OrderValidator()


def validate_order(
    order: Order,
    context: ValidationContext,
    current_price: Optional[Decimal] = None,
) -> ValidationResult:
    """Convenience function to validate an order.

    Args:
        order: Order to validate
        context: Validation context
        current_price: Current market price

    Returns:
        ValidationResult
    """
    return _validator.validate(order, context, current_price)
