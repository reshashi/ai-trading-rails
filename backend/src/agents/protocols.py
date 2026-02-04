"""Protocol definitions for service interfaces.

These protocols define abstract interfaces that the agent framework uses
to interact with external services (brokerage, market data, etc.).
This allows the agent framework to be developed independently of the
actual service implementations.
"""

from abc import abstractmethod
from collections.abc import AsyncIterator
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable

from .types import Order, OrderResult, Portfolio, Position


@runtime_checkable
class BrokerageProtocol(Protocol):
    """Protocol for brokerage integration."""

    @abstractmethod
    async def connect(self) -> bool:
        """Connect to the brokerage."""
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the brokerage."""
        ...

    @abstractmethod
    async def get_account_summary(self) -> dict:
        """Get account summary."""
        ...

    @abstractmethod
    async def get_positions(self) -> list[Position]:
        """Get current positions."""
        ...

    @abstractmethod
    async def submit_order(self, order: Order) -> OrderResult:
        """Submit an order."""
        ...

    @abstractmethod
    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an order."""
        ...

    @abstractmethod
    async def get_order_status(self, order_id: str) -> str:
        """Get order status."""
        ...


@runtime_checkable
class MarketDataProtocol(Protocol):
    """Protocol for market data service."""

    @abstractmethod
    async def get_quote(self, symbol: str) -> dict:
        """Get current quote for a symbol."""
        ...

    @abstractmethod
    async def stream_quotes(self, symbols: list[str]) -> AsyncIterator[dict]:
        """Stream quotes for multiple symbols."""
        ...

    @abstractmethod
    async def get_historical(
        self, symbol: str, timeframe: str, bars: int
    ) -> list[dict]:
        """Get historical OHLCV data."""
        ...

    @abstractmethod
    async def get_options_chain(self, underlying: str, expiry: date) -> dict:
        """Get options chain for an underlying."""
        ...


@runtime_checkable
class PortfolioProtocol(Protocol):
    """Protocol for portfolio management."""

    @abstractmethod
    async def get_portfolio(self, agent_id: str) -> Portfolio:
        """Get portfolio for an agent."""
        ...

    @abstractmethod
    async def update_position(
        self, agent_id: str, symbol: str, quantity: Decimal, price: Decimal
    ) -> None:
        """Update a position after a trade."""
        ...

    @abstractmethod
    async def calculate_pnl(
        self, agent_id: str, start: datetime, end: datetime
    ) -> dict:
        """Calculate P&L for a period."""
        ...


@runtime_checkable
class RiskProtocol(Protocol):
    """Protocol for risk management."""

    @abstractmethod
    async def check_order(self, agent_id: str, order: Order) -> tuple[bool, str]:
        """Check if an order passes risk checks. Returns (allowed, reason)."""
        ...

    @abstractmethod
    async def get_risk_metrics(self, agent_id: str) -> dict:
        """Get current risk metrics for an agent."""
        ...

    @abstractmethod
    async def check_daily_limit(self, agent_id: str) -> tuple[bool, Decimal]:
        """Check if daily loss limit is reached. Returns (ok, remaining)."""
        ...


@runtime_checkable
class AnalysisProtocol(Protocol):
    """Protocol for the analysis engine."""

    @abstractmethod
    async def analyze(
        self, symbol: str, analyses: list[str], timeframe: str = "1d"
    ) -> dict:
        """Run analyses on a symbol."""
        ...

    @abstractmethod
    async def get_fibonacci_levels(
        self, symbol: str, lookback_days: int = 60
    ) -> dict:
        """Get Fibonacci retracement levels."""
        ...

    @abstractmethod
    async def get_elliott_wave_count(self, symbol: str) -> dict:
        """Get Elliott Wave count."""
        ...


@runtime_checkable
class DatabaseProtocol(Protocol):
    """Protocol for database operations."""

    @abstractmethod
    async def save_agent(self, agent_data: dict) -> str:
        """Save agent to database. Returns agent_id."""
        ...

    @abstractmethod
    async def get_agent(self, agent_id: str) -> dict | None:
        """Get agent by ID."""
        ...

    @abstractmethod
    async def update_agent(self, agent_id: str, updates: dict) -> None:
        """Update agent data."""
        ...

    @abstractmethod
    async def save_trade(self, trade_data: dict) -> str:
        """Save trade to database. Returns trade_id."""
        ...

    @abstractmethod
    async def get_trades(
        self, agent_id: str, start: datetime, end: datetime
    ) -> list[dict]:
        """Get trades for an agent in a time range."""
        ...

    @abstractmethod
    async def save_reflection(self, reflection_data: dict) -> str:
        """Save reflection to database. Returns reflection_id."""
        ...

    @abstractmethod
    async def save_strategy(self, strategy_data: dict) -> str:
        """Save strategy version to database. Returns strategy_id."""
        ...


class MockBrokerage:
    """Mock brokerage for testing and paper trading."""

    def __init__(self) -> None:
        self._connected = False
        self._positions: list[Position] = []
        self._orders: dict[str, dict] = {}

    async def connect(self) -> bool:
        self._connected = True
        return True

    async def disconnect(self) -> None:
        self._connected = False

    async def get_account_summary(self) -> dict:
        return {
            "account_id": "MOCK001",
            "buying_power": Decimal("100000"),
            "cash_balance": Decimal("100000"),
            "portfolio_value": Decimal("100000"),
        }

    async def get_positions(self) -> list[Position]:
        return self._positions

    async def submit_order(self, order: Order) -> OrderResult:
        from uuid import uuid4

        order_id = uuid4()
        # Mock immediate fill for market orders
        if order.order_type.value == "MARKET":
            return OrderResult(
                order_id=order_id,
                broker_order_id=f"MOCK_{order_id.hex[:8]}",
                status="FILLED",
                filled_quantity=order.quantity,
                average_fill_price=Decimal("100.00"),  # Mock price
            )
        return OrderResult(
            order_id=order_id,
            broker_order_id=f"MOCK_{order_id.hex[:8]}",
            status="SUBMITTED",
        )

    async def cancel_order(self, order_id: str) -> bool:
        return True

    async def get_order_status(self, order_id: str) -> str:
        return "FILLED"


class MockMarketData:
    """Mock market data for testing."""

    async def get_quote(self, symbol: str) -> dict:
        return {
            "symbol": symbol,
            "bid": Decimal("99.50"),
            "ask": Decimal("100.50"),
            "last": Decimal("100.00"),
            "volume": 1000000,
        }

    async def stream_quotes(self, symbols: list[str]) -> AsyncIterator[dict]:
        for symbol in symbols:
            yield await self.get_quote(symbol)

    async def get_historical(
        self, symbol: str, timeframe: str, bars: int
    ) -> list[dict]:
        return [
            {
                "timestamp": datetime.utcnow(),
                "open": Decimal("99.00"),
                "high": Decimal("101.00"),
                "low": Decimal("98.00"),
                "close": Decimal("100.00"),
                "volume": 1000000,
            }
        ] * bars

    async def get_options_chain(self, underlying: str, expiry: date) -> dict:
        return {"underlying": underlying, "expiry": expiry, "calls": [], "puts": []}


class MockPortfolio:
    """Mock portfolio service for testing."""

    def __init__(self) -> None:
        self._portfolios: dict[str, Portfolio] = {}

    async def get_portfolio(self, agent_id: str) -> Portfolio:
        if agent_id not in self._portfolios:
            self._portfolios[agent_id] = Portfolio(
                total_value=Decimal("100000"),
                cash_balance=Decimal("100000"),
                positions_value=Decimal("0"),
                unrealized_pnl=Decimal("0"),
                realized_pnl=Decimal("0"),
                buying_power=Decimal("100000"),
            )
        return self._portfolios[agent_id]

    async def update_position(
        self, agent_id: str, symbol: str, quantity: Decimal, price: Decimal
    ) -> None:
        pass

    async def calculate_pnl(
        self, agent_id: str, start: datetime, end: datetime
    ) -> dict:
        return {
            "realized_pnl": Decimal("0"),
            "unrealized_pnl": Decimal("0"),
            "total_pnl": Decimal("0"),
        }


class MockRisk:
    """Mock risk service for testing."""

    async def check_order(self, agent_id: str, order: Order) -> tuple[bool, str]:
        return True, "Order approved"

    async def get_risk_metrics(self, agent_id: str) -> dict:
        return {
            "daily_pnl": Decimal("0"),
            "max_drawdown": Decimal("0"),
            "position_concentration": Decimal("0"),
        }

    async def check_daily_limit(self, agent_id: str) -> tuple[bool, Decimal]:
        return True, Decimal("1000")


class MockAnalysis:
    """Mock analysis engine for testing."""

    async def analyze(
        self, symbol: str, analyses: list[str], timeframe: str = "1d"
    ) -> dict:
        return {
            "symbol": symbol,
            "analyses": {name: {"signal": "neutral"} for name in analyses},
            "signals": [],
            "confidence": 0.5,
        }

    async def get_fibonacci_levels(
        self, symbol: str, lookback_days: int = 60
    ) -> dict:
        return {
            "symbol": symbol,
            "levels": {
                "0.0": Decimal("95.00"),
                "0.236": Decimal("96.18"),
                "0.382": Decimal("96.91"),
                "0.5": Decimal("97.50"),
                "0.618": Decimal("98.09"),
                "1.0": Decimal("100.00"),
            },
        }

    async def get_elliott_wave_count(self, symbol: str) -> dict:
        return {
            "symbol": symbol,
            "wave": 3,
            "degree": "intermediate",
            "direction": "up",
        }


class MockDatabase:
    """Mock database for testing."""

    def __init__(self) -> None:
        self._agents: dict[str, dict] = {}
        self._trades: list[dict] = []
        self._reflections: list[dict] = []
        self._strategies: list[dict] = []

    async def save_agent(self, agent_data: dict) -> str:
        from uuid import uuid4

        agent_id = str(uuid4())
        self._agents[agent_id] = {**agent_data, "id": agent_id}
        return agent_id

    async def get_agent(self, agent_id: str) -> dict | None:
        return self._agents.get(agent_id)

    async def update_agent(self, agent_id: str, updates: dict) -> None:
        if agent_id in self._agents:
            self._agents[agent_id].update(updates)

    async def save_trade(self, trade_data: dict) -> str:
        from uuid import uuid4

        trade_id = str(uuid4())
        self._trades.append({**trade_data, "id": trade_id})
        return trade_id

    async def get_trades(
        self, agent_id: str, start: datetime, end: datetime
    ) -> list[dict]:
        return [
            t
            for t in self._trades
            if t.get("agent_id") == agent_id
            and start <= t.get("executed_at", datetime.utcnow()) <= end
        ]

    async def save_reflection(self, reflection_data: dict) -> str:
        from uuid import uuid4

        reflection_id = str(uuid4())
        self._reflections.append({**reflection_data, "id": reflection_id})
        return reflection_id

    async def save_strategy(self, strategy_data: dict) -> str:
        from uuid import uuid4

        strategy_id = str(uuid4())
        self._strategies.append({**strategy_data, "id": strategy_id})
        return strategy_id
