"""IBKR client wrapper for brokerage integration."""

import asyncio
import logging
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from .models import (
    AccountSummary,
    BrokerOrderStatus,
    Order,
    OrderResult,
    OrderSide,
    OrderStatus,
    OrderType,
    Position,
)

logger = logging.getLogger(__name__)


class BrokerageClient(ABC):
    """Abstract base class for brokerage clients."""

    @abstractmethod
    async def connect(self, host: str, port: int, client_id: int) -> bool:
        """Connect to the brokerage."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the brokerage."""
        pass

    @abstractmethod
    async def is_connected(self) -> bool:
        """Check if connected to the brokerage."""
        pass

    @abstractmethod
    async def get_account_summary(self) -> AccountSummary:
        """Get account summary information."""
        pass

    @abstractmethod
    async def get_positions(self) -> list[Position]:
        """Get all current positions."""
        pass

    @abstractmethod
    async def submit_order(self, order: Order) -> OrderResult:
        """Submit an order to the broker."""
        pass

    @abstractmethod
    async def get_order_status(self, order_id: str) -> OrderStatus:
        """Get the current status of an order."""
        pass

    @abstractmethod
    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order."""
        pass


class IBKRClient(BrokerageClient):
    """Interactive Brokers client wrapper using ib_insync.

    This is a stub implementation. The actual IBKR integration requires
    the ib_insync library and a running TWS/IB Gateway instance.
    """

    def __init__(self):
        self._connected = False
        self._ib = None  # Would be ib_insync.IB instance
        self._host: Optional[str] = None
        self._port: Optional[int] = None
        self._client_id: Optional[int] = None

    async def connect(self, host: str, port: int, client_id: int) -> bool:
        """Connect to TWS/IB Gateway.

        Args:
            host: TWS/Gateway host address
            port: TWS/Gateway port (7497 for paper, 7496 for live)
            client_id: Unique client identifier

        Returns:
            True if connection successful, False otherwise
        """
        try:
            self._host = host
            self._port = port
            self._client_id = client_id

            # Actual implementation would be:
            # from ib_insync import IB
            # self._ib = IB()
            # await self._ib.connectAsync(host, port, clientId=client_id)

            logger.info(f"Connecting to IBKR at {host}:{port} (client_id={client_id})")

            # Simulate connection for now
            await asyncio.sleep(0.1)
            self._connected = True

            logger.info("Successfully connected to IBKR")
            return True

        except Exception as e:
            logger.error(f"Failed to connect to IBKR: {e}")
            self._connected = False
            return False

    async def disconnect(self) -> None:
        """Disconnect from TWS/IB Gateway."""
        if self._ib:
            # self._ib.disconnect()
            pass
        self._connected = False
        logger.info("Disconnected from IBKR")

    async def is_connected(self) -> bool:
        """Check connection status."""
        return self._connected

    async def get_account_summary(self) -> AccountSummary:
        """Get account summary from IBKR."""
        if not self._connected:
            raise ConnectionError("Not connected to IBKR")

        # Actual implementation would query IBKR API
        # account_values = self._ib.accountSummary()

        raise NotImplementedError("IBKR integration not yet implemented")

    async def get_positions(self) -> list[Position]:
        """Get all positions from IBKR."""
        if not self._connected:
            raise ConnectionError("Not connected to IBKR")

        # Actual implementation would be:
        # positions = self._ib.positions()
        # return [self._convert_position(p) for p in positions]

        raise NotImplementedError("IBKR integration not yet implemented")

    async def submit_order(self, order: Order) -> OrderResult:
        """Submit order to IBKR."""
        if not self._connected:
            raise ConnectionError("Not connected to IBKR")

        # Validate order
        errors = order.validate()
        if errors:
            return OrderResult(
                success=False,
                message=f"Validation failed: {', '.join(errors)}",
                status=BrokerOrderStatus.ERROR,
            )

        # Actual implementation would create IBKR order:
        # from ib_insync import Stock, Option, MarketOrder, LimitOrder
        # contract = Stock(order.symbol, 'SMART', 'USD')
        # ibkr_order = MarketOrder(order.side.value, float(order.quantity))
        # trade = self._ib.placeOrder(contract, ibkr_order)

        raise NotImplementedError("IBKR integration not yet implemented")

    async def get_order_status(self, order_id: str) -> OrderStatus:
        """Get order status from IBKR."""
        if not self._connected:
            raise ConnectionError("Not connected to IBKR")

        # Actual implementation would query order status
        raise NotImplementedError("IBKR integration not yet implemented")

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an order in IBKR."""
        if not self._connected:
            raise ConnectionError("Not connected to IBKR")

        # Actual implementation:
        # trade = self._find_trade(order_id)
        # self._ib.cancelOrder(trade.order)

        raise NotImplementedError("IBKR integration not yet implemented")


class MockBrokerageClient(BrokerageClient):
    """Mock brokerage client for paper trading and testing."""

    def __init__(self, initial_balance: Decimal = Decimal("100000")):
        self._connected = False
        self._account_id = "DU" + str(uuid4())[:8].upper()
        self._cash = initial_balance
        self._positions: dict[str, Position] = {}
        self._orders: dict[str, OrderStatus] = {}  # Indexed by order_id
        self._broker_order_index: dict[str, str] = {}  # broker_order_id -> order_id
        self._order_counter = 0

    async def connect(self, host: str, port: int, client_id: int) -> bool:
        """Simulate connection."""
        logger.info(f"Mock broker: connecting to {host}:{port}")
        await asyncio.sleep(0.05)  # Simulate network latency
        self._connected = True
        return True

    async def disconnect(self) -> None:
        """Simulate disconnection."""
        self._connected = False
        logger.info("Mock broker: disconnected")

    async def is_connected(self) -> bool:
        """Check mock connection status."""
        return self._connected

    async def get_account_summary(self) -> AccountSummary:
        """Get mock account summary."""
        if not self._connected:
            raise ConnectionError("Not connected to mock broker")

        # Calculate position values
        gross_position_value = sum(
            p.market_value for p in self._positions.values()
        )
        net_liquidation = self._cash + gross_position_value

        return AccountSummary(
            account_id=self._account_id,
            net_liquidation=net_liquidation,
            total_cash=self._cash,
            buying_power=self._cash * Decimal("4"),  # 4x margin
            gross_position_value=gross_position_value,
            maintenance_margin=gross_position_value * Decimal("0.25"),
            available_funds=self._cash,
            excess_liquidity=self._cash * Decimal("0.8"),
        )

    async def get_positions(self) -> list[Position]:
        """Get mock positions."""
        if not self._connected:
            raise ConnectionError("Not connected to mock broker")
        return list(self._positions.values())

    async def submit_order(self, order: Order) -> OrderResult:
        """Submit order to mock broker with instant fill simulation."""
        if not self._connected:
            raise ConnectionError("Not connected to mock broker")

        # Validate order
        errors = order.validate()
        if errors:
            return OrderResult(
                success=False,
                message=f"Validation failed: {', '.join(errors)}",
                status=BrokerOrderStatus.ERROR,
            )

        # Generate order ID
        self._order_counter += 1
        order_id = f"MOCK-{self._order_counter:08d}"
        broker_order_id = f"IBKR-{uuid4().hex[:8].upper()}"

        # Simulate market price (would come from market data in real impl)
        simulated_price = self._get_simulated_price(order)

        # Check buying power for buys
        if order.side == OrderSide.BUY:
            required_funds = simulated_price * order.quantity
            if required_funds > self._cash:
                return OrderResult(
                    success=False,
                    order_id=order_id,
                    message="Insufficient funds",
                    status=BrokerOrderStatus.ERROR,
                )

        # Create order status (instant fill for market orders in mock)
        fill_price = simulated_price
        if order.order_type == OrderType.LIMIT:
            # Only fill if limit is favorable
            if order.side == OrderSide.BUY and order.limit_price < simulated_price:
                # Buy limit below market - don't fill immediately
                order_status = OrderStatus(
                    order_id=order_id,
                    broker_order_id=broker_order_id,
                    symbol=order.symbol,
                    side=order.side,
                    order_type=order.order_type,
                    quantity=order.quantity,
                    filled_quantity=Decimal("0"),
                    remaining_quantity=order.quantity,
                    average_fill_price=None,
                    status=BrokerOrderStatus.SUBMITTED,
                    limit_price=order.limit_price,
                )
                self._orders[order_id] = order_status
                self._broker_order_index[broker_order_id] = order_id
                return OrderResult(
                    success=True,
                    order_id=order_id,
                    broker_order_id=broker_order_id,
                    message="Order submitted (pending fill)",
                    status=BrokerOrderStatus.SUBMITTED,
                )
            fill_price = order.limit_price or simulated_price

        # Instant fill for market orders
        order_status = OrderStatus(
            order_id=order_id,
            broker_order_id=broker_order_id,
            symbol=order.symbol,
            side=order.side,
            order_type=order.order_type,
            quantity=order.quantity,
            filled_quantity=order.quantity,
            remaining_quantity=Decimal("0"),
            average_fill_price=fill_price,
            status=BrokerOrderStatus.FILLED,
            limit_price=order.limit_price,
            stop_price=order.stop_price,
            commission=Decimal("1.00"),  # Flat $1 commission
        )

        self._orders[order_id] = order_status
        self._broker_order_index[broker_order_id] = order_id

        # Update positions and cash
        self._update_position(order, fill_price)

        return OrderResult(
            success=True,
            order_id=order_id,
            broker_order_id=broker_order_id,
            message="Order filled",
            status=BrokerOrderStatus.FILLED,
        )

    def _resolve_order_id(self, order_id: str) -> str:
        """Resolve order_id or broker_order_id to internal order_id."""
        # Check if it's a broker_order_id that needs mapping
        if order_id in self._broker_order_index:
            return self._broker_order_index[order_id]
        # Otherwise assume it's already an order_id
        return order_id

    async def get_order_status(self, order_id: str) -> OrderStatus:
        """Get mock order status."""
        if not self._connected:
            raise ConnectionError("Not connected to mock broker")

        resolved_id = self._resolve_order_id(order_id)
        if resolved_id not in self._orders:
            raise ValueError(f"Order not found: {order_id}")

        return self._orders[resolved_id]

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel a mock order."""
        if not self._connected:
            raise ConnectionError("Not connected to mock broker")

        resolved_id = self._resolve_order_id(order_id)
        if resolved_id not in self._orders:
            raise ValueError(f"Order not found: {order_id}")

        order_status = self._orders[resolved_id]
        if order_status.is_complete:
            return False

        order_status.status = BrokerOrderStatus.CANCELLED
        return True

    def _get_simulated_price(self, order: Order) -> Decimal:
        """Get a simulated market price for an order."""
        # In a real implementation, this would come from market data
        # For testing, use a simple hash-based price
        import hashlib

        hash_val = int(hashlib.md5(order.symbol.encode()).hexdigest()[:8], 16)
        base_price = Decimal(str((hash_val % 900) + 100))  # Price between 100-999
        return base_price

    def _update_position(self, order: Order, fill_price: Decimal) -> None:
        """Update positions after a fill."""
        symbol = order.symbol
        quantity = order.quantity if order.side == OrderSide.BUY else -order.quantity
        cost = fill_price * abs(quantity)

        if symbol in self._positions:
            pos = self._positions[symbol]
            old_quantity = pos.quantity
            new_quantity = old_quantity + quantity

            if new_quantity == 0:
                # Position closed
                del self._positions[symbol]
            else:
                # Update position
                if quantity > 0:
                    # Adding to position - calculate new average cost
                    total_cost = pos.average_cost * old_quantity + cost
                    pos.average_cost = total_cost / new_quantity
                pos.quantity = new_quantity
                pos.market_price = fill_price
                pos.market_value = abs(new_quantity) * fill_price
                pos.unrealized_pnl = (fill_price - pos.average_cost) * new_quantity
        else:
            # New position
            if quantity != 0:
                self._positions[symbol] = Position(
                    symbol=symbol,
                    quantity=quantity,
                    average_cost=fill_price,
                    market_price=fill_price,
                    market_value=abs(quantity) * fill_price,
                    unrealized_pnl=Decimal("0"),
                    realized_pnl=Decimal("0"),
                    account_id=self._account_id,
                )

        # Update cash
        if order.side == OrderSide.BUY:
            self._cash -= cost + Decimal("1")  # Include commission
        else:
            self._cash += cost - Decimal("1")

    def set_position_price(self, symbol: str, price: Decimal) -> None:
        """Update market price for a position (for testing)."""
        if symbol in self._positions:
            pos = self._positions[symbol]
            pos.market_price = price
            pos.market_value = abs(pos.quantity) * price
            pos.unrealized_pnl = (price - pos.average_cost) * pos.quantity


def create_client(paper_trading: bool = True) -> BrokerageClient:
    """Factory function to create appropriate brokerage client.

    Args:
        paper_trading: If True, use mock client. If False, use real IBKR client.

    Returns:
        BrokerageClient instance
    """
    if paper_trading:
        logger.info("Creating mock brokerage client for paper trading")
        return MockBrokerageClient()
    else:
        logger.info("Creating IBKR client for live trading")
        return IBKRClient()
