"""Tests for trading services."""

import pytest
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

# Import all services
from src.services.brokerage import (
    AccountSummary,
    BrokerOrderStatus,
    MockBrokerageClient,
    Order,
    OrderResult,
    OrderSide,
    OrderStatus,
    OrderType,
    Position,
    create_client,
)
from src.services.market_data import (
    MarketDataService,
    MockMarketDataService,
    OHLCV,
    OptionsChain,
    Quote,
    Timeframe,
    create_market_data_service,
)
from src.services.order_execution import (
    ExecutionResult,
    OrderExecutionEngine,
    OrderState,
    OrderTracker,
    ValidationContext,
    ValidationResult,
    validate_order,
)
from src.services.portfolio import (
    MarginInfo,
    PnLSummary,
    PortfolioService,
    PortfolioSummary,
    PositionSnapshot,
    TradeRecord,
    create_portfolio_service,
)
from src.services.risk import (
    CONSERVATIVE_LIMITS,
    MODERATE_LIMITS,
    RiskCheckResult,
    RiskLimits,
    RiskManager,
    RiskReport,
    RiskState,
    create_risk_manager,
)


# ============================================================================
# Brokerage Tests
# ============================================================================


class TestMockBrokerageClient:
    """Tests for MockBrokerageClient."""

    @pytest.fixture
    def client(self):
        """Create a mock brokerage client."""
        return MockBrokerageClient(initial_balance=Decimal("100000"))

    @pytest.mark.asyncio
    async def test_connect_disconnect(self, client):
        """Test connection lifecycle."""
        # Initially not connected
        assert not await client.is_connected()

        # Connect
        result = await client.connect("127.0.0.1", 7497, 1)
        assert result is True
        assert await client.is_connected()

        # Disconnect
        await client.disconnect()
        assert not await client.is_connected()

    @pytest.mark.asyncio
    async def test_get_account_summary(self, client):
        """Test getting account summary."""
        await client.connect("127.0.0.1", 7497, 1)

        summary = await client.get_account_summary()

        assert isinstance(summary, AccountSummary)
        assert summary.net_liquidation == Decimal("100000")
        assert summary.total_cash == Decimal("100000")
        assert summary.buying_power == Decimal("400000")  # 4x margin
        assert summary.currency == "USD"

    @pytest.mark.asyncio
    async def test_submit_market_order_buy(self, client):
        """Test submitting a market buy order."""
        await client.connect("127.0.0.1", 7497, 1)

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = await client.submit_order(order)

        assert result.success is True
        assert result.order_id is not None
        assert result.status == BrokerOrderStatus.FILLED

        # Check position was created
        positions = await client.get_positions()
        assert len(positions) == 1
        assert positions[0].symbol == "AAPL"
        assert positions[0].quantity == Decimal("10")

    @pytest.mark.asyncio
    async def test_submit_market_order_sell(self, client):
        """Test submitting market sell after buy."""
        await client.connect("127.0.0.1", 7497, 1)

        # Buy first
        buy_order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )
        await client.submit_order(buy_order)

        # Then sell half
        sell_order = Order(
            symbol="AAPL",
            side=OrderSide.SELL,
            quantity=Decimal("5"),
            order_type=OrderType.MARKET,
        )
        result = await client.submit_order(sell_order)

        assert result.success is True

        positions = await client.get_positions()
        assert len(positions) == 1
        assert positions[0].quantity == Decimal("5")

    @pytest.mark.asyncio
    async def test_submit_limit_order_pending(self, client):
        """Test limit order that doesn't fill immediately."""
        await client.connect("127.0.0.1", 7497, 1)

        # Buy limit far below market
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.LIMIT,
            limit_price=Decimal("1.00"),  # Way below market
        )

        result = await client.submit_order(order)

        assert result.success is True
        assert result.status == BrokerOrderStatus.SUBMITTED

    @pytest.mark.asyncio
    async def test_order_validation_errors(self, client):
        """Test order validation catches errors."""
        await client.connect("127.0.0.1", 7497, 1)

        # Negative quantity
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("-10"),
            order_type=OrderType.MARKET,
        )

        result = await client.submit_order(order)
        assert result.success is False
        assert "Quantity must be positive" in result.message

    @pytest.mark.asyncio
    async def test_insufficient_funds(self, client):
        """Test order rejection for insufficient funds."""
        client = MockBrokerageClient(initial_balance=Decimal("100"))
        await client.connect("127.0.0.1", 7497, 1)

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("1000"),
            order_type=OrderType.MARKET,
        )

        result = await client.submit_order(order)
        assert result.success is False
        assert "Insufficient funds" in result.message

    @pytest.mark.asyncio
    async def test_cancel_order(self, client):
        """Test cancelling an open order."""
        await client.connect("127.0.0.1", 7497, 1)

        # Submit limit order that won't fill
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.LIMIT,
            limit_price=Decimal("1.00"),
        )
        result = await client.submit_order(order)

        # Cancel it
        cancelled = await client.cancel_order(result.order_id)
        assert cancelled is True

        # Verify status
        status = await client.get_order_status(result.order_id)
        assert status.status == BrokerOrderStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_not_connected_error(self, client):
        """Test operations fail when not connected."""
        with pytest.raises(ConnectionError):
            await client.get_account_summary()


class TestOrderModel:
    """Tests for Order model validation."""

    def test_valid_market_order(self):
        """Test valid market order has no validation errors."""
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )
        errors = order.validate()
        assert len(errors) == 0

    def test_limit_order_requires_price(self):
        """Test limit order requires limit price."""
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.LIMIT,
        )
        errors = order.validate()
        assert "Limit price required" in errors[0]

    def test_stop_order_requires_price(self):
        """Test stop order requires stop price."""
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.STOP,
        )
        errors = order.validate()
        assert "Stop price required" in errors[0]

    def test_option_order_validation(self):
        """Test option order requires additional fields."""
        order = Order(
            symbol="AAPL230120C00150000",
            side=OrderSide.BUY,
            quantity=Decimal("1"),
            order_type=OrderType.LIMIT,
            limit_price=Decimal("5.00"),
            is_option=True,
        )
        errors = order.validate()
        assert len(errors) == 3  # option_type, strike, expiry


# ============================================================================
# Market Data Tests
# ============================================================================


class TestMockMarketDataService:
    """Tests for MockMarketDataService."""

    @pytest.fixture
    def service(self):
        """Create mock market data service."""
        return MockMarketDataService(seed=42)

    @pytest.mark.asyncio
    async def test_get_quote(self, service):
        """Test getting a quote."""
        quote = await service.get_quote("AAPL")

        assert isinstance(quote, Quote)
        assert quote.symbol == "AAPL"
        assert quote.bid > 0
        assert quote.ask > 0
        assert quote.ask >= quote.bid
        assert quote.volume > 0

    @pytest.mark.asyncio
    async def test_quote_properties(self, service):
        """Test quote calculated properties."""
        quote = await service.get_quote("SPY")

        assert quote.mid == (quote.bid + quote.ask) / 2
        assert quote.spread == quote.ask - quote.bid
        assert quote.spread_percent >= 0

    @pytest.mark.asyncio
    async def test_get_historical(self, service):
        """Test getting historical data."""
        bars = await service.get_historical(
            symbol="AAPL",
            timeframe=Timeframe.DAY_1,
            bars=10,
        )

        assert len(bars) == 10
        assert all(isinstance(bar, OHLCV) for bar in bars)
        assert all(bar.symbol == "AAPL" for bar in bars)

        # Verify bars are in chronological order
        for i in range(1, len(bars)):
            assert bars[i].timestamp > bars[i - 1].timestamp

    @pytest.mark.asyncio
    async def test_ohlcv_properties(self, service):
        """Test OHLCV calculated properties."""
        bars = await service.get_historical("AAPL", Timeframe.DAY_1, 1)
        bar = bars[0]

        assert bar.range == bar.high - bar.low
        assert bar.body == abs(bar.close - bar.open)

    @pytest.mark.asyncio
    async def test_get_options_chain(self, service):
        """Test getting options chain."""
        expiry = date.today() + timedelta(days=30)
        chain = await service.get_options_chain("AAPL", expiry)

        assert isinstance(chain, OptionsChain)
        assert chain.underlying == "AAPL"
        assert len(chain.calls) > 0
        assert len(chain.puts) > 0

        # Verify Greeks are populated
        for call in chain.calls:
            assert call.greeks is not None
            assert 0 <= call.greeks.delta <= 1

    @pytest.mark.asyncio
    async def test_options_chain_atm_strike(self, service):
        """Test finding ATM strike."""
        expiry = date.today() + timedelta(days=30)
        chain = await service.get_options_chain("SPY", expiry)

        atm = chain.get_atm_strike()
        # ATM should be close to underlying price
        assert abs(atm - chain.underlying_price) < Decimal("10")

    @pytest.mark.asyncio
    async def test_get_market_snapshot(self, service):
        """Test getting market snapshot."""
        snapshot = await service.get_market_snapshot()

        assert snapshot.spy_price > 0
        assert snapshot.vix > 0
        assert snapshot.market_status in ("open", "closed", "pre", "post")

    @pytest.mark.asyncio
    async def test_get_option_expirations(self, service):
        """Test getting option expirations."""
        expirations = await service.get_option_expirations("AAPL")

        assert len(expirations) > 0
        assert all(exp >= date.today() for exp in expirations)
        # Should be sorted
        assert expirations == sorted(expirations)


# ============================================================================
# Order Execution Tests
# ============================================================================


class TestOrderValidation:
    """Tests for order validation."""

    @pytest.fixture
    def context(self):
        """Create validation context."""
        return ValidationContext(
            account_summary=AccountSummary(
                account_id="TEST123",
                net_liquidation=Decimal("100000"),
                total_cash=Decimal("50000"),
                buying_power=Decimal("200000"),
                gross_position_value=Decimal("50000"),
                maintenance_margin=Decimal("12500"),
                available_funds=Decimal("50000"),
                excess_liquidity=Decimal("40000"),
            ),
            current_positions={"AAPL": Decimal("100")},
            daily_pnl=Decimal("-500"),
            max_position_size=Decimal("25000"),
            daily_loss_limit=Decimal("5000"),
            max_single_order_value=Decimal("10000"),
        )

    def test_valid_order_passes(self, context):
        """Test valid order passes validation."""
        order = Order(
            symbol="MSFT",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = validate_order(order, context, current_price=Decimal("350"))

        assert result.is_valid
        assert len(result.errors) == 0

    def test_insufficient_buying_power(self, context):
        """Test validation fails for insufficient buying power."""
        order = Order(
            symbol="MSFT",
            side=OrderSide.BUY,
            quantity=Decimal("1000"),
            order_type=OrderType.MARKET,
        )

        result = validate_order(order, context, current_price=Decimal("350"))

        assert not result.is_valid
        assert any("buying power" in e.lower() for e in result.errors)

    def test_exceeds_position_limit(self, context):
        """Test validation fails for exceeding position limit."""
        order = Order(
            symbol="MSFT",
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            order_type=OrderType.MARKET,
        )

        result = validate_order(order, context, current_price=Decimal("350"))

        assert not result.is_valid
        assert any("position" in e.lower() for e in result.errors)

    def test_daily_loss_limit_exceeded(self, context):
        """Test validation fails when daily loss limit exceeded."""
        context.daily_pnl = Decimal("-6000")  # Exceeds $5000 limit

        order = Order(
            symbol="MSFT",
            side=OrderSide.BUY,
            quantity=Decimal("1"),
            order_type=OrderType.MARKET,
        )

        result = validate_order(order, context, current_price=Decimal("350"))

        assert not result.is_valid
        assert any("daily loss" in e.lower() for e in result.errors)

    def test_warnings_for_limit_price(self, context):
        """Test warnings generated for distant limit prices."""
        order = Order(
            symbol="MSFT",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.LIMIT,
            limit_price=Decimal("500"),  # Way above current price
        )

        result = validate_order(order, context, current_price=Decimal("350"))

        assert len(result.warnings) > 0


class TestOrderExecutionEngine:
    """Tests for OrderExecutionEngine."""

    @pytest.fixture
    def engine(self):
        """Create order execution engine."""
        broker = MockBrokerageClient()
        market_data = MockMarketDataService()
        return OrderExecutionEngine(broker, market_data)

    @pytest.fixture
    def context(self):
        """Create validation context."""
        return ValidationContext(
            account_summary=AccountSummary(
                account_id="TEST123",
                net_liquidation=Decimal("100000"),
                total_cash=Decimal("100000"),
                buying_power=Decimal("400000"),
                gross_position_value=Decimal("0"),
                maintenance_margin=Decimal("0"),
                available_funds=Decimal("100000"),
                excess_liquidity=Decimal("100000"),
            ),
            current_positions={},
            daily_pnl=Decimal("0"),
        )

    @pytest.mark.asyncio
    async def test_execute_valid_order(self, engine, context):
        """Test executing a valid order."""
        await engine._broker.connect("127.0.0.1", 7497, 1)

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = await engine.execute(order, context)

        assert result.success is True
        assert result.order_id is not None
        assert result.state == OrderState.FILLED

    @pytest.mark.asyncio
    async def test_execute_invalid_order_rejected(self, engine, context):
        """Test invalid order is rejected."""
        await engine._broker.connect("127.0.0.1", 7497, 1)
        context.daily_pnl = Decimal("-10000")
        context.daily_loss_limit = Decimal("5000")

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = await engine.execute(order, context)

        assert result.success is False
        assert result.state == OrderState.REJECTED

    @pytest.mark.asyncio
    async def test_track_order(self, engine, context):
        """Test tracking order state."""
        await engine._broker.connect("127.0.0.1", 7497, 1)

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = await engine.execute(order, context)
        tracker = await engine.track_order(result.order_id)

        assert isinstance(tracker, OrderTracker)
        assert tracker.state == OrderState.FILLED
        assert tracker.filled_quantity == Decimal("10")

    @pytest.mark.asyncio
    async def test_cancel_order(self, engine, context):
        """Test cancelling an order."""
        await engine._broker.connect("127.0.0.1", 7497, 1)

        # Submit limit order that won't fill
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.LIMIT,
            limit_price=Decimal("1.00"),
        )

        result = await engine.execute(order, context)
        cancelled = await engine.cancel_order(result.order_id)

        assert cancelled is True

        tracker = await engine.track_order(result.order_id)
        assert tracker.state == OrderState.CANCELLED

    @pytest.mark.asyncio
    async def test_state_callback(self, engine, context):
        """Test state change callbacks are invoked."""
        await engine._broker.connect("127.0.0.1", 7497, 1)

        state_changes = []

        def callback(tracker):
            state_changes.append(tracker.state)

        engine.register_callback(callback)

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        await engine.execute(order, context)

        # Should have gone through multiple states
        assert len(state_changes) >= 2
        assert OrderState.FILLED in state_changes


# ============================================================================
# Portfolio Tests
# ============================================================================


class TestPortfolioService:
    """Tests for PortfolioService."""

    @pytest.fixture
    def service(self):
        """Create portfolio service with mock dependencies."""
        broker = MockBrokerageClient()
        market_data = MockMarketDataService()
        return PortfolioService(broker, market_data)

    @pytest.mark.asyncio
    async def test_get_positions_empty(self, service):
        """Test getting positions when none exist."""
        await service._broker.connect("127.0.0.1", 7497, 1)

        positions = await service.get_positions(uuid4())

        assert isinstance(positions, list)
        assert len(positions) == 0

    @pytest.mark.asyncio
    async def test_get_positions_with_holdings(self, service):
        """Test getting positions after trades."""
        await service._broker.connect("127.0.0.1", 7497, 1)

        # Create a position
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )
        await service._broker.submit_order(order)

        positions = await service.get_positions(uuid4())

        assert len(positions) == 1
        assert positions[0].symbol == "AAPL"
        assert positions[0].quantity == Decimal("10")
        assert isinstance(positions[0], PositionSnapshot)

    @pytest.mark.asyncio
    async def test_calculate_pnl(self, service):
        """Test P&L calculation."""
        await service._broker.connect("127.0.0.1", 7497, 1)
        agent_id = uuid4()

        # Create a position
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )
        await service._broker.submit_order(order)

        pnl = await service.calculate_pnl(agent_id)

        assert isinstance(pnl, PnLSummary)
        assert pnl.period_start is not None
        assert pnl.period_end is not None

    @pytest.mark.asyncio
    async def test_get_margin_usage(self, service):
        """Test margin usage calculation."""
        await service._broker.connect("127.0.0.1", 7497, 1)

        margin = await service.get_margin_usage(uuid4())

        assert isinstance(margin, MarginInfo)
        assert margin.buying_power > 0
        assert margin.is_margin_call is False

    @pytest.mark.asyncio
    async def test_portfolio_summary(self, service):
        """Test getting complete portfolio summary."""
        await service._broker.connect("127.0.0.1", 7497, 1)
        agent_id = uuid4()

        summary = await service.get_portfolio_summary(agent_id)

        assert isinstance(summary, PortfolioSummary)
        assert summary.agent_id == agent_id
        assert summary.total_value > 0
        assert summary.pnl_summary is not None
        assert summary.margin_info is not None

    def test_record_trade(self, service):
        """Test recording trades."""
        agent_id = uuid4()

        trade = TradeRecord(
            trade_id="T001",
            symbol="AAPL",
            side="BUY",
            quantity=Decimal("10"),
            price=Decimal("150"),
            commission=Decimal("1"),
            executed_at=datetime.utcnow(),
        )

        service.record_trade(agent_id, trade)

        assert agent_id in service._trades
        assert len(service._trades[agent_id]) == 1


# ============================================================================
# Risk Management Tests
# ============================================================================


class TestRiskLimits:
    """Tests for RiskLimits."""

    def test_default_limits(self):
        """Test default limit values."""
        limits = RiskLimits()

        assert limits.max_position_value == Decimal("50000")
        assert limits.daily_loss_limit == Decimal("5000")
        assert limits.max_drawdown_percent == Decimal("10")

    def test_custom_limits(self):
        """Test custom limit values."""
        limits = RiskLimits(
            max_position_value=Decimal("10000"),
            daily_loss_limit=Decimal("1000"),
        )

        assert limits.max_position_value == Decimal("10000")
        assert limits.daily_loss_limit == Decimal("1000")

    def test_invalid_limits_raise_error(self):
        """Test invalid limits raise ValueError."""
        with pytest.raises(ValueError):
            RiskLimits(max_position_value=Decimal("-100"))

        with pytest.raises(ValueError):
            RiskLimits(max_drawdown_percent=Decimal("150"))

    def test_preset_limits(self):
        """Test preset limit configurations."""
        assert CONSERVATIVE_LIMITS.max_position_value < MODERATE_LIMITS.max_position_value
        assert MODERATE_LIMITS.daily_loss_limit < CONSERVATIVE_LIMITS.daily_loss_limit * 3


class TestRiskState:
    """Tests for RiskState."""

    def test_drawdown_calculation(self):
        """Test drawdown percentage calculation."""
        state = RiskState(
            peak_portfolio_value=Decimal("100000"),
            current_portfolio_value=Decimal("90000"),
        )

        assert state.current_drawdown_percent == Decimal("10")

    def test_daily_loss_percent(self):
        """Test daily loss percentage calculation."""
        state = RiskState(
            daily_pnl=Decimal("-1000"),
            current_portfolio_value=Decimal("99000"),
        )

        # Starting value was 99000 + 1000 = 100000
        # Loss of 1000 / 100000 = 1%
        assert state.daily_loss_percent == Decimal("1")


class TestRiskManager:
    """Tests for RiskManager."""

    @pytest.fixture
    def manager(self):
        """Create risk manager with mock dependencies."""
        broker = MockBrokerageClient()
        market_data = MockMarketDataService()
        portfolio = PortfolioService(broker, market_data)
        return RiskManager(portfolio)

    @pytest.fixture
    def agent_id(self):
        """Create agent ID."""
        return uuid4()

    def test_set_get_limits(self, manager, agent_id):
        """Test setting and getting limits."""
        custom_limits = RiskLimits(max_position_value=Decimal("20000"))

        manager.set_limits(agent_id, custom_limits)
        retrieved = manager.get_limits(agent_id)

        assert retrieved.max_position_value == Decimal("20000")

    def test_get_default_limits(self, manager, agent_id):
        """Test getting default limits for unknown agent."""
        limits = manager.get_limits(agent_id)

        assert limits == manager._default_limits

    def test_check_position_limit_passes(self, manager, agent_id):
        """Test position limit check passes for valid order."""
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = manager.check_position_limit(
            order, agent_id, current_price=Decimal("150")
        )

        assert result.passed is True

    def test_check_position_limit_fails(self, manager, agent_id):
        """Test position limit check fails for oversized order."""
        manager.set_limits(agent_id, RiskLimits(max_position_value=Decimal("1000")))

        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            order_type=OrderType.MARKET,
        )

        result = manager.check_position_limit(
            order, agent_id, current_price=Decimal("150")
        )

        assert result.passed is False
        assert "exceeds" in result.message.lower()

    def test_check_daily_loss_limit_passes(self, manager, agent_id):
        """Test daily loss limit check passes."""
        state = manager.get_state(agent_id)
        state.daily_pnl = Decimal("-1000")

        result = manager.check_daily_loss_limit(agent_id)

        assert result.passed is True

    def test_check_daily_loss_limit_fails(self, manager, agent_id):
        """Test daily loss limit check fails when exceeded."""
        state = manager.get_state(agent_id)
        state.daily_pnl = Decimal("-6000")  # Exceeds default $5000 limit

        result = manager.check_daily_loss_limit(agent_id)

        assert result.passed is False

    def test_check_max_drawdown_passes(self, manager, agent_id):
        """Test max drawdown check passes."""
        state = manager.get_state(agent_id)
        state.peak_portfolio_value = Decimal("100000")
        state.current_portfolio_value = Decimal("95000")  # 5% drawdown

        result = manager.check_max_drawdown(agent_id)

        assert result.passed is True

    def test_check_max_drawdown_fails(self, manager, agent_id):
        """Test max drawdown check fails when exceeded."""
        state = manager.get_state(agent_id)
        state.peak_portfolio_value = Decimal("100000")
        state.current_portfolio_value = Decimal("85000")  # 15% drawdown

        result = manager.check_max_drawdown(agent_id)

        assert result.passed is False

    def test_check_order_rate_passes(self, manager, agent_id):
        """Test order rate check passes."""
        result = manager.check_order_rate(agent_id)

        assert result.passed is True

    def test_check_order_rate_fails_minute(self, manager, agent_id):
        """Test order rate check fails for minute limit."""
        manager.set_limits(agent_id, RiskLimits(max_orders_per_minute=2))

        # Record orders
        for _ in range(3):
            manager.record_order(agent_id)

        result = manager.check_order_rate(agent_id)

        assert result.passed is False
        assert "rate" in result.message.lower()

    @pytest.mark.asyncio
    async def test_kill_switch(self, manager, agent_id):
        """Test kill switch activation."""
        await manager.kill_switch(agent_id, "Test halt")

        state = manager.get_state(agent_id)

        assert state.kill_switch_active is True
        assert state.trading_halted is True
        assert state.halt_reason == "Test halt"

    @pytest.mark.asyncio
    async def test_reset_kill_switch(self, manager, agent_id):
        """Test kill switch reset."""
        await manager.kill_switch(agent_id)
        await manager.reset_kill_switch(agent_id)

        state = manager.get_state(agent_id)

        assert state.kill_switch_active is False
        assert state.trading_halted is False

    @pytest.mark.asyncio
    async def test_run_all_checks(self, manager, agent_id):
        """Test running all risk checks."""
        await manager._portfolio._broker.connect("127.0.0.1", 7497, 1)

        report = await manager.run_all_checks(agent_id)

        assert isinstance(report, RiskReport)
        assert len(report.checks) > 0
        assert report.all_passed is True

    @pytest.mark.asyncio
    async def test_run_all_checks_with_kill_switch(self, manager, agent_id):
        """Test all checks fail when kill switch active."""
        await manager._portfolio._broker.connect("127.0.0.1", 7497, 1)
        await manager.kill_switch(agent_id)

        report = await manager.run_all_checks(agent_id)

        assert report.all_passed is False
        assert any(c.check_name == "kill_switch" for c in report.failed_checks)

    def test_record_order(self, manager, agent_id):
        """Test recording orders updates counters."""
        state = manager.get_state(agent_id)
        initial_orders = state.daily_orders

        manager.record_order(agent_id)

        assert state.daily_orders == initial_orders + 1

    def test_reset_daily_counters(self, manager, agent_id):
        """Test resetting daily counters."""
        state = manager.get_state(agent_id)
        state.daily_orders = 50
        state.daily_pnl = Decimal("-1000")

        manager.reset_daily_counters(agent_id)

        assert state.daily_orders == 0
        assert state.daily_pnl == Decimal("0")


# ============================================================================
# Integration Tests
# ============================================================================


class TestServiceIntegration:
    """Integration tests for all services working together."""

    @pytest.fixture
    def services(self):
        """Create all services."""
        broker = MockBrokerageClient(initial_balance=Decimal("100000"))
        market_data = MockMarketDataService(seed=42)
        portfolio = PortfolioService(broker, market_data)
        risk = RiskManager(portfolio)
        execution = OrderExecutionEngine(broker, market_data)

        return {
            "broker": broker,
            "market_data": market_data,
            "portfolio": portfolio,
            "risk": risk,
            "execution": execution,
        }

    @pytest.mark.asyncio
    async def test_full_trading_workflow(self, services):
        """Test complete trading workflow from quote to execution."""
        broker = services["broker"]
        market_data = services["market_data"]
        portfolio = services["portfolio"]
        risk = services["risk"]
        execution = services["execution"]

        await broker.connect("127.0.0.1", 7497, 1)
        agent_id = uuid4()

        # 1. Get market data
        quote = await market_data.get_quote("AAPL")
        assert quote.last > 0

        # 2. Create order
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
            agent_id=agent_id,
        )

        # 3. Check risk limits
        risk_report = await risk.run_all_checks(agent_id, order, quote.last)
        assert risk_report.all_passed

        # 4. Create validation context
        account = await broker.get_account_summary()
        context = ValidationContext(
            account_summary=account,
            current_positions={},
            daily_pnl=Decimal("0"),
        )

        # 5. Execute order
        result = await execution.execute(order, context)
        assert result.success
        assert result.state == OrderState.FILLED

        # 6. Record order for risk tracking
        risk.record_order(agent_id)

        # 7. Check portfolio
        positions = await portfolio.get_positions(agent_id)
        assert len(positions) == 1
        assert positions[0].symbol == "AAPL"

        # 8. Get P&L
        pnl = await portfolio.calculate_pnl(agent_id)
        assert pnl is not None

    @pytest.mark.asyncio
    async def test_risk_blocks_excessive_order(self, services):
        """Test risk manager blocks order that exceeds limits."""
        broker = services["broker"]
        risk = services["risk"]

        await broker.connect("127.0.0.1", 7497, 1)
        agent_id = uuid4()

        # Set very conservative limits
        risk.set_limits(agent_id, CONSERVATIVE_LIMITS)

        # Try to place large order
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("1000"),
            order_type=OrderType.MARKET,
        )

        result = risk.check_position_limit(order, agent_id, Decimal("150"))

        assert result.passed is False

    @pytest.mark.asyncio
    async def test_kill_switch_halts_trading(self, services):
        """Test kill switch prevents new orders."""
        broker = services["broker"]
        risk = services["risk"]

        await broker.connect("127.0.0.1", 7497, 1)
        agent_id = uuid4()

        # Activate kill switch
        await risk.kill_switch(agent_id, "Emergency halt")

        # Try to run risk checks
        order = Order(
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        report = await risk.run_all_checks(agent_id, order, Decimal("150"))

        assert report.all_passed is False
        assert "kill_switch" in [c.check_name for c in report.failed_checks]


# ============================================================================
# Factory Function Tests
# ============================================================================


class TestFactoryFunctions:
    """Tests for service factory functions."""

    def test_create_client_paper_trading(self):
        """Test creating paper trading client."""
        client = create_client(paper_trading=True)
        assert isinstance(client, MockBrokerageClient)

    def test_create_market_data_service_mock(self):
        """Test creating mock market data service."""
        service = create_market_data_service(use_mock=True)
        assert isinstance(service, MockMarketDataService)

    def test_create_portfolio_service(self):
        """Test creating portfolio service."""
        broker = MockBrokerageClient()
        market_data = MockMarketDataService()
        service = create_portfolio_service(broker, market_data)
        assert isinstance(service, PortfolioService)

    def test_create_risk_manager(self):
        """Test creating risk manager."""
        broker = MockBrokerageClient()
        market_data = MockMarketDataService()
        portfolio = PortfolioService(broker, market_data)
        manager = create_risk_manager(portfolio, MODERATE_LIMITS)
        assert isinstance(manager, RiskManager)
        assert manager._default_limits == MODERATE_LIMITS
