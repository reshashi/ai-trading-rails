"""Risk management service."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from ..brokerage.models import Order, OrderSide
from ..portfolio.service import PortfolioService
from .limits import (
    RiskCheckResult,
    RiskLimits,
    RiskReport,
    RiskState,
)

logger = logging.getLogger(__name__)


class RiskManager:
    """Risk management and limit enforcement."""

    def __init__(
        self,
        portfolio_service: PortfolioService,
        default_limits: Optional[RiskLimits] = None,
    ):
        self._portfolio = portfolio_service
        self._default_limits = default_limits or RiskLimits()
        self._agent_limits: dict[UUID, RiskLimits] = {}
        self._agent_states: dict[UUID, RiskState] = {}
        self._order_timestamps: dict[UUID, list[datetime]] = {}

    def set_limits(self, agent_id: UUID, limits: RiskLimits) -> None:
        """Set risk limits for an agent.

        Args:
            agent_id: Agent identifier
            limits: Risk limits to apply
        """
        self._agent_limits[agent_id] = limits
        logger.info(f"Updated risk limits for agent {agent_id}")

    def get_limits(self, agent_id: UUID) -> RiskLimits:
        """Get risk limits for an agent.

        Args:
            agent_id: Agent identifier

        Returns:
            Risk limits (agent-specific or default)
        """
        return self._agent_limits.get(agent_id, self._default_limits)

    def get_state(self, agent_id: UUID) -> RiskState:
        """Get current risk state for an agent.

        Args:
            agent_id: Agent identifier

        Returns:
            Current risk state
        """
        if agent_id not in self._agent_states:
            self._agent_states[agent_id] = RiskState()
        return self._agent_states[agent_id]

    async def update_state(self, agent_id: UUID) -> RiskState:
        """Update risk state from current portfolio.

        Args:
            agent_id: Agent identifier

        Returns:
            Updated risk state
        """
        state = self.get_state(agent_id)

        try:
            summary = await self._portfolio.get_portfolio_summary(agent_id)

            state.current_portfolio_value = summary.total_value
            state.peak_portfolio_value = max(
                state.peak_portfolio_value,
                summary.total_value,
            )
            state.daily_pnl = summary.pnl_summary.daily_total_pnl
            state.gross_exposure = summary.gross_exposure
            state.net_exposure = summary.net_exposure
            state.options_exposure = summary.options_exposure
            state.delta_exposure = summary.total_delta
            state.position_count = summary.position_count
            state.largest_position_weight = summary.largest_position_weight

        except Exception as e:
            logger.error(f"Error updating risk state for {agent_id}: {e}")

        return state

    def check_position_limit(
        self,
        order: Order,
        agent_id: UUID,
        current_price: Optional[Decimal] = None,
    ) -> RiskCheckResult:
        """Check if order violates position limits.

        Args:
            order: Order to check
            agent_id: Agent identifier
            current_price: Current market price

        Returns:
            RiskCheckResult
        """
        limits = self.get_limits(agent_id)
        state = self.get_state(agent_id)

        # Check if we'd exceed max positions
        if order.side == OrderSide.BUY and state.position_count >= limits.max_total_positions:
            return RiskCheckResult(
                passed=False,
                check_name="max_positions",
                message=f"Would exceed maximum positions ({limits.max_total_positions})",
                current_value=Decimal(state.position_count),
                limit_value=Decimal(limits.max_total_positions),
            )

        # Check position value if we have a price
        if current_price is not None:
            order_value = current_price * order.quantity

            if order_value > limits.max_position_value:
                return RiskCheckResult(
                    passed=False,
                    check_name="position_value",
                    message=f"Order value ${order_value:.2f} exceeds max position value ${limits.max_position_value:.2f}",
                    current_value=order_value,
                    limit_value=limits.max_position_value,
                )

            if order_value > limits.max_single_order_value:
                return RiskCheckResult(
                    passed=False,
                    check_name="single_order_value",
                    message=f"Order value ${order_value:.2f} exceeds max single order ${limits.max_single_order_value:.2f}",
                    current_value=order_value,
                    limit_value=limits.max_single_order_value,
                )

        # Check quantity
        if order.quantity > limits.max_position_quantity:
            return RiskCheckResult(
                passed=False,
                check_name="position_quantity",
                message=f"Order quantity {order.quantity} exceeds max {limits.max_position_quantity}",
                current_value=order.quantity,
                limit_value=Decimal(limits.max_position_quantity),
            )

        # Options checks
        if order.is_option:
            if order.quantity > limits.max_contracts_per_order:
                return RiskCheckResult(
                    passed=False,
                    check_name="options_contracts",
                    message=f"Option contracts {order.quantity} exceeds max {limits.max_contracts_per_order}",
                    current_value=order.quantity,
                    limit_value=Decimal(limits.max_contracts_per_order),
                )

        return RiskCheckResult(
            passed=True,
            check_name="position_limits",
            message="Position limits check passed",
        )

    def check_daily_loss_limit(self, agent_id: UUID) -> RiskCheckResult:
        """Check if daily loss limit has been exceeded.

        Args:
            agent_id: Agent identifier

        Returns:
            RiskCheckResult
        """
        limits = self.get_limits(agent_id)
        state = self.get_state(agent_id)

        daily_loss = abs(min(state.daily_pnl, Decimal("0")))

        if daily_loss >= limits.daily_loss_limit:
            return RiskCheckResult(
                passed=False,
                check_name="daily_loss",
                message=f"Daily loss ${daily_loss:.2f} exceeds limit ${limits.daily_loss_limit:.2f}",
                current_value=daily_loss,
                limit_value=limits.daily_loss_limit,
            )

        return RiskCheckResult(
            passed=True,
            check_name="daily_loss",
            message="Daily loss within limits",
            current_value=daily_loss,
            limit_value=limits.daily_loss_limit,
        )

    def check_max_drawdown(self, agent_id: UUID) -> RiskCheckResult:
        """Check if max drawdown has been exceeded.

        Args:
            agent_id: Agent identifier

        Returns:
            RiskCheckResult
        """
        limits = self.get_limits(agent_id)
        state = self.get_state(agent_id)

        current_dd = state.current_drawdown_percent

        if current_dd >= limits.max_drawdown_percent:
            return RiskCheckResult(
                passed=False,
                check_name="max_drawdown",
                message=f"Drawdown {current_dd:.2f}% exceeds limit {limits.max_drawdown_percent:.2f}%",
                current_value=current_dd,
                limit_value=limits.max_drawdown_percent,
            )

        return RiskCheckResult(
            passed=True,
            check_name="max_drawdown",
            message="Drawdown within limits",
            current_value=current_dd,
            limit_value=limits.max_drawdown_percent,
        )

    def check_order_rate(self, agent_id: UUID) -> RiskCheckResult:
        """Check if order rate limits are exceeded.

        Args:
            agent_id: Agent identifier

        Returns:
            RiskCheckResult
        """
        limits = self.get_limits(agent_id)
        state = self.get_state(agent_id)
        now = datetime.utcnow()

        # Initialize order tracking
        if agent_id not in self._order_timestamps:
            self._order_timestamps[agent_id] = []

        # Clean old timestamps
        one_minute_ago = now - timedelta(minutes=1)
        self._order_timestamps[agent_id] = [
            ts for ts in self._order_timestamps[agent_id]
            if ts > one_minute_ago
        ]

        orders_this_minute = len(self._order_timestamps[agent_id])

        if orders_this_minute >= limits.max_orders_per_minute:
            return RiskCheckResult(
                passed=False,
                check_name="order_rate_minute",
                message=f"Order rate {orders_this_minute}/min exceeds limit {limits.max_orders_per_minute}/min",
                current_value=Decimal(orders_this_minute),
                limit_value=Decimal(limits.max_orders_per_minute),
            )

        if state.daily_orders >= limits.max_orders_per_day:
            return RiskCheckResult(
                passed=False,
                check_name="order_rate_daily",
                message=f"Daily orders {state.daily_orders} exceeds limit {limits.max_orders_per_day}",
                current_value=Decimal(state.daily_orders),
                limit_value=Decimal(limits.max_orders_per_day),
            )

        return RiskCheckResult(
            passed=True,
            check_name="order_rate",
            message="Order rate within limits",
            current_value=Decimal(orders_this_minute),
            limit_value=Decimal(limits.max_orders_per_minute),
        )

    def check_concentration(self, agent_id: UUID) -> RiskCheckResult:
        """Check portfolio concentration limits.

        Args:
            agent_id: Agent identifier

        Returns:
            RiskCheckResult
        """
        limits = self.get_limits(agent_id)
        state = self.get_state(agent_id)

        max_weight = state.largest_position_weight / 100  # Convert from percent

        if max_weight > limits.max_portfolio_concentration:
            return RiskCheckResult(
                passed=False,
                check_name="concentration",
                message=f"Position concentration {max_weight * 100:.1f}% exceeds limit {limits.max_portfolio_concentration * 100:.0f}%",
                current_value=max_weight * 100,
                limit_value=limits.max_portfolio_concentration * 100,
            )

        return RiskCheckResult(
            passed=True,
            check_name="concentration",
            message="Concentration within limits",
            current_value=max_weight * 100,
            limit_value=limits.max_portfolio_concentration * 100,
        )

    def check_exposure(self, agent_id: UUID) -> RiskCheckResult:
        """Check portfolio exposure limits.

        Args:
            agent_id: Agent identifier

        Returns:
            RiskCheckResult
        """
        limits = self.get_limits(agent_id)
        state = self.get_state(agent_id)

        if state.current_portfolio_value == 0:
            return RiskCheckResult(
                passed=True,
                check_name="exposure",
                message="No portfolio value to check",
            )

        gross_leverage = state.gross_exposure / state.current_portfolio_value

        if gross_leverage > limits.max_gross_exposure:
            return RiskCheckResult(
                passed=False,
                check_name="gross_exposure",
                message=f"Gross exposure {gross_leverage:.2f}x exceeds limit {limits.max_gross_exposure:.2f}x",
                current_value=gross_leverage,
                limit_value=limits.max_gross_exposure,
            )

        net_leverage = abs(state.net_exposure) / state.current_portfolio_value

        if net_leverage > limits.max_net_exposure:
            return RiskCheckResult(
                passed=False,
                check_name="net_exposure",
                message=f"Net exposure {net_leverage:.2f}x exceeds limit {limits.max_net_exposure:.2f}x",
                current_value=net_leverage,
                limit_value=limits.max_net_exposure,
            )

        return RiskCheckResult(
            passed=True,
            check_name="exposure",
            message="Exposure within limits",
            current_value=gross_leverage,
            limit_value=limits.max_gross_exposure,
        )

    async def run_all_checks(
        self,
        agent_id: UUID,
        order: Optional[Order] = None,
        current_price: Optional[Decimal] = None,
    ) -> RiskReport:
        """Run all risk checks and return a report.

        Args:
            agent_id: Agent identifier
            order: Optional order to validate
            current_price: Current market price for order

        Returns:
            RiskReport with all check results
        """
        # Update state first
        state = await self.update_state(agent_id)
        limits = self.get_limits(agent_id)

        checks = []

        # Check kill switch
        if state.kill_switch_active:
            checks.append(RiskCheckResult(
                passed=False,
                check_name="kill_switch",
                message=f"Kill switch active: {state.halt_reason or 'Manual halt'}",
            ))
            return RiskReport(
                risk_state=state,
                limits=limits,
                checks=checks,
            )

        # Run standard checks
        checks.append(self.check_daily_loss_limit(agent_id))
        checks.append(self.check_max_drawdown(agent_id))
        checks.append(self.check_concentration(agent_id))
        checks.append(self.check_exposure(agent_id))
        checks.append(self.check_order_rate(agent_id))

        # Order-specific checks
        if order is not None:
            checks.append(self.check_position_limit(order, agent_id, current_price))

        return RiskReport(
            risk_state=state,
            limits=limits,
            checks=checks,
        )

    async def kill_switch(self, agent_id: UUID, reason: Optional[str] = None) -> None:
        """Activate kill switch to halt all trading for an agent.

        Args:
            agent_id: Agent identifier
            reason: Reason for activating kill switch
        """
        state = self.get_state(agent_id)
        state.kill_switch_active = True
        state.trading_halted = True
        state.halt_reason = reason or "Kill switch activated"

        logger.critical(
            f"KILL SWITCH ACTIVATED for agent {agent_id}: {state.halt_reason}"
        )

        # In a real implementation, this would also:
        # 1. Cancel all open orders
        # 2. Optionally close all positions
        # 3. Send alerts to administrators

    async def reset_kill_switch(self, agent_id: UUID) -> None:
        """Reset kill switch and allow trading to resume.

        Args:
            agent_id: Agent identifier
        """
        state = self.get_state(agent_id)
        state.kill_switch_active = False
        state.trading_halted = False
        state.halt_reason = None

        logger.info(f"Kill switch reset for agent {agent_id}")

    def record_order(self, agent_id: UUID) -> None:
        """Record an order for rate limiting.

        Args:
            agent_id: Agent identifier
        """
        state = self.get_state(agent_id)
        state.daily_orders += 1

        if agent_id not in self._order_timestamps:
            self._order_timestamps[agent_id] = []
        self._order_timestamps[agent_id].append(datetime.utcnow())

    def reset_daily_counters(self, agent_id: UUID) -> None:
        """Reset daily counters (call at start of each trading day).

        Args:
            agent_id: Agent identifier
        """
        state = self.get_state(agent_id)
        state.daily_orders = 0
        state.daily_pnl = Decimal("0")
        self._order_timestamps[agent_id] = []

        logger.info(f"Reset daily counters for agent {agent_id}")


def create_risk_manager(
    portfolio_service: PortfolioService,
    default_limits: Optional[RiskLimits] = None,
) -> RiskManager:
    """Factory function to create risk manager.

    Args:
        portfolio_service: Portfolio service instance
        default_limits: Default risk limits

    Returns:
        Configured RiskManager
    """
    return RiskManager(portfolio_service, default_limits)
