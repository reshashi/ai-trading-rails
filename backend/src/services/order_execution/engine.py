"""Order execution engine with state machine."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Callable, Optional
from uuid import UUID, uuid4

from ..brokerage.client import BrokerageClient
from ..brokerage.models import (
    BrokerOrderStatus,
    Order,
    OrderResult,
    OrderSide,
    OrderStatus,
)
from ..market_data.service import MarketDataService
from .validators import ValidationContext, ValidationResult, validate_order

logger = logging.getLogger(__name__)


class OrderState(str, Enum):
    """Order lifecycle states."""

    CREATED = "created"
    VALIDATING = "validating"
    PENDING = "pending"
    SUBMITTED = "submitted"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    ERROR = "error"


@dataclass
class ExecutionResult:
    """Result of order execution."""

    success: bool
    order_id: str
    state: OrderState
    broker_order_id: Optional[str] = None
    filled_quantity: Decimal = Decimal("0")
    average_price: Optional[Decimal] = None
    commission: Decimal = Decimal("0")
    message: str = ""
    validation_result: Optional[ValidationResult] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class OrderTracker:
    """Tracks order state throughout lifecycle."""

    order_id: str
    order: Order
    state: OrderState
    broker_order_id: Optional[str] = None
    filled_quantity: Decimal = Decimal("0")
    average_price: Optional[Decimal] = None
    commission: Decimal = Decimal("0")
    validation_result: Optional[ValidationResult] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    state_history: list[tuple[OrderState, datetime]] = field(default_factory=list)

    def transition_to(self, new_state: OrderState) -> None:
        """Transition to a new state."""
        self.state_history.append((self.state, self.updated_at))
        self.state = new_state
        self.updated_at = datetime.utcnow()

    @property
    def is_terminal(self) -> bool:
        """Check if order is in a terminal state."""
        return self.state in (
            OrderState.FILLED,
            OrderState.CANCELLED,
            OrderState.REJECTED,
            OrderState.ERROR,
        )


class OrderExecutionEngine:
    """Engine for order validation, execution, and tracking."""

    def __init__(
        self,
        broker_client: BrokerageClient,
        market_data_service: MarketDataService,
    ):
        self._broker = broker_client
        self._market_data = market_data_service
        self._orders: dict[str, OrderTracker] = {}
        self._callbacks: list[Callable[[OrderTracker], None]] = []

    def register_callback(self, callback: Callable[[OrderTracker], None]) -> None:
        """Register a callback for order state changes."""
        self._callbacks.append(callback)

    def _notify_callbacks(self, tracker: OrderTracker) -> None:
        """Notify all registered callbacks of state change."""
        for callback in self._callbacks:
            try:
                callback(tracker)
            except Exception as e:
                logger.error(f"Callback error: {e}")

    async def validate_order(
        self,
        order: Order,
        context: ValidationContext,
    ) -> ValidationResult:
        """Validate an order before execution.

        Args:
            order: Order to validate
            context: Validation context with account info

        Returns:
            ValidationResult with any errors or warnings
        """
        # Get current market price for the symbol
        try:
            quote = await self._market_data.get_quote(order.symbol)
            current_price = quote.last
        except Exception as e:
            logger.warning(f"Could not get quote for {order.symbol}: {e}")
            current_price = None

        return validate_order(order, context, current_price)

    async def execute(
        self,
        order: Order,
        context: ValidationContext,
        skip_validation: bool = False,
    ) -> ExecutionResult:
        """Execute an order through the complete lifecycle.

        Args:
            order: Order to execute
            context: Validation context
            skip_validation: Skip pre-trade validation (use with caution)

        Returns:
            ExecutionResult with execution details
        """
        # Create order tracker
        order_id = str(uuid4())
        tracker = OrderTracker(
            order_id=order_id,
            order=order,
            state=OrderState.CREATED,
        )
        self._orders[order_id] = tracker

        # Validate order
        if not skip_validation:
            tracker.transition_to(OrderState.VALIDATING)
            self._notify_callbacks(tracker)

            validation_result = await self.validate_order(order, context)
            tracker.validation_result = validation_result

            if not validation_result.is_valid:
                tracker.transition_to(OrderState.REJECTED)
                self._notify_callbacks(tracker)

                return ExecutionResult(
                    success=False,
                    order_id=order_id,
                    state=OrderState.REJECTED,
                    message=f"Validation failed: {', '.join(validation_result.errors)}",
                    validation_result=validation_result,
                )

        # Move to pending
        tracker.transition_to(OrderState.PENDING)
        self._notify_callbacks(tracker)

        # Submit to broker
        try:
            result = await self._broker.submit_order(order)

            if not result.success:
                tracker.transition_to(OrderState.REJECTED)
                self._notify_callbacks(tracker)

                return ExecutionResult(
                    success=False,
                    order_id=order_id,
                    state=OrderState.REJECTED,
                    message=result.message,
                    validation_result=tracker.validation_result,
                )

            # Order submitted successfully
            tracker.broker_order_id = result.broker_order_id
            tracker.transition_to(OrderState.SUBMITTED)
            self._notify_callbacks(tracker)

            # Map broker status to our state
            new_state = self._map_broker_status(result.status)
            if new_state != OrderState.SUBMITTED:
                tracker.transition_to(new_state)
                self._notify_callbacks(tracker)

            # If filled immediately, update fill info
            if result.status == BrokerOrderStatus.FILLED:
                broker_status = await self._broker.get_order_status(result.order_id)
                tracker.filled_quantity = broker_status.filled_quantity
                tracker.average_price = broker_status.average_fill_price
                tracker.commission = broker_status.commission

            return ExecutionResult(
                success=True,
                order_id=order_id,
                state=tracker.state,
                broker_order_id=tracker.broker_order_id,
                filled_quantity=tracker.filled_quantity,
                average_price=tracker.average_price,
                commission=tracker.commission,
                message=result.message,
                validation_result=tracker.validation_result,
            )

        except Exception as e:
            logger.error(f"Order execution error: {e}")
            tracker.transition_to(OrderState.ERROR)
            self._notify_callbacks(tracker)

            return ExecutionResult(
                success=False,
                order_id=order_id,
                state=OrderState.ERROR,
                message=str(e),
                validation_result=tracker.validation_result,
            )

    async def track_order(self, order_id: str) -> OrderTracker:
        """Get current state of an order.

        Args:
            order_id: Order ID to track

        Returns:
            OrderTracker with current state
        """
        if order_id not in self._orders:
            raise ValueError(f"Order not found: {order_id}")

        tracker = self._orders[order_id]

        # If order is still active, check broker status
        if not tracker.is_terminal and tracker.broker_order_id:
            try:
                broker_status = await self._broker.get_order_status(tracker.broker_order_id)
                self._update_tracker_from_broker(tracker, broker_status)
            except Exception as e:
                logger.warning(f"Could not get broker status: {e}")

        return tracker

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order.

        Args:
            order_id: Order ID to cancel

        Returns:
            True if cancellation was successful
        """
        if order_id not in self._orders:
            raise ValueError(f"Order not found: {order_id}")

        tracker = self._orders[order_id]

        if tracker.is_terminal:
            logger.warning(f"Cannot cancel order {order_id}: already in terminal state {tracker.state}")
            return False

        if not tracker.broker_order_id:
            # Order not yet submitted to broker
            tracker.transition_to(OrderState.CANCELLED)
            self._notify_callbacks(tracker)
            return True

        try:
            cancelled = await self._broker.cancel_order(tracker.broker_order_id)
            if cancelled:
                tracker.transition_to(OrderState.CANCELLED)
                self._notify_callbacks(tracker)
            return cancelled
        except Exception as e:
            logger.error(f"Error cancelling order: {e}")
            return False

    async def get_active_orders(self) -> list[OrderTracker]:
        """Get all active (non-terminal) orders."""
        return [
            tracker for tracker in self._orders.values()
            if not tracker.is_terminal
        ]

    async def get_orders_by_agent(self, agent_id: UUID) -> list[OrderTracker]:
        """Get all orders for a specific agent."""
        return [
            tracker for tracker in self._orders.values()
            if tracker.order.agent_id == agent_id
        ]

    async def refresh_all_active(self) -> None:
        """Refresh status of all active orders from broker."""
        active_orders = await self.get_active_orders()

        for tracker in active_orders:
            if tracker.broker_order_id:
                try:
                    broker_status = await self._broker.get_order_status(tracker.broker_order_id)
                    self._update_tracker_from_broker(tracker, broker_status)
                except Exception as e:
                    logger.warning(f"Could not refresh order {tracker.order_id}: {e}")

    def _map_broker_status(self, broker_status: BrokerOrderStatus) -> OrderState:
        """Map broker status to internal order state."""
        mapping = {
            BrokerOrderStatus.PENDING_SUBMIT: OrderState.PENDING,
            BrokerOrderStatus.PRE_SUBMITTED: OrderState.PENDING,
            BrokerOrderStatus.SUBMITTED: OrderState.SUBMITTED,
            BrokerOrderStatus.PENDING_CANCEL: OrderState.SUBMITTED,
            BrokerOrderStatus.CANCELLED: OrderState.CANCELLED,
            BrokerOrderStatus.FILLED: OrderState.FILLED,
            BrokerOrderStatus.INACTIVE: OrderState.CANCELLED,
            BrokerOrderStatus.ERROR: OrderState.ERROR,
        }
        return mapping.get(broker_status, OrderState.SUBMITTED)

    def _update_tracker_from_broker(
        self,
        tracker: OrderTracker,
        broker_status: OrderStatus,
    ) -> None:
        """Update tracker from broker status."""
        tracker.filled_quantity = broker_status.filled_quantity
        tracker.average_price = broker_status.average_fill_price
        tracker.commission = broker_status.commission

        new_state = self._map_broker_status(broker_status.status)

        # Handle partial fills
        if (
            broker_status.filled_quantity > 0
            and broker_status.filled_quantity < broker_status.quantity
        ):
            new_state = OrderState.PARTIAL

        if new_state != tracker.state:
            tracker.transition_to(new_state)
            self._notify_callbacks(tracker)


async def create_execution_engine(
    broker_client: BrokerageClient,
    market_data_service: MarketDataService,
) -> OrderExecutionEngine:
    """Factory function to create an order execution engine.

    Args:
        broker_client: Brokerage client instance
        market_data_service: Market data service instance

    Returns:
        Configured OrderExecutionEngine
    """
    return OrderExecutionEngine(broker_client, market_data_service)
