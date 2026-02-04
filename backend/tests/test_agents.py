"""Tests for the agent framework.

This module contains comprehensive tests for:
- TradingAgent lifecycle and operations
- AgentLifecycleManager state transitions
- DailyReflection framework
- HypothesisLab experiments
- LLM integration
"""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.agents import (
    AgentConfig,
    AgentLifecycleManager,
    AgentState,
    DailyReflection,
    Experiment,
    ExperimentConfig,
    HypothesisLab,
    Improvement,
    InvalidStateTransitionError,
    Learning,
    MockClaudeClient,
    Order,
    OrderSide,
    OrderType,
    PerformanceSummary,
    Position,
    ReflectionConfig,
    Strategy,
    StrategyDelta,
    SuccessMetric,
    TradingAgent,
    create_strategy_delta,
    extract_learnings,
    suggest_improvements,
)


# =============================================================================
# TradingAgent Tests
# =============================================================================


class TestTradingAgent:
    """Tests for the TradingAgent class."""

    @pytest.fixture
    def agent_config(self) -> AgentConfig:
        """Create a test agent configuration."""
        return AgentConfig(
            name="Test Agent",
            strategy_name="test-strategy",
            initial_capital=Decimal("10000"),
            paper_trading=True,
            max_position_size=Decimal("5000"),
            daily_loss_limit=Decimal("500"),
            max_drawdown_pct=Decimal("10"),
            description="Test trading agent",
        )

    @pytest.fixture
    def agent(self, agent_config: AgentConfig) -> TradingAgent:
        """Create a test trading agent."""
        return TradingAgent(agent_config)

    def test_agent_creation(self, agent: TradingAgent, agent_config: AgentConfig):
        """Test that agent is created with correct initial state."""
        assert agent.name == "Test Agent"
        assert agent.current_capital == Decimal("10000")
        assert agent.state == AgentState.INITIALIZING
        assert not agent.is_active
        assert not agent.can_trade

    @pytest.mark.asyncio
    async def test_agent_initialize(self, agent: TradingAgent):
        """Test agent initialization."""
        await agent.initialize()

        assert agent.state == AgentState.RESEARCHING
        assert not agent.can_trade

    @pytest.mark.asyncio
    async def test_agent_lifecycle(self, agent: TradingAgent):
        """Test full agent lifecycle."""
        # Initialize
        await agent.initialize()
        assert agent.state == AgentState.RESEARCHING

        # Activate
        await agent.activate()
        assert agent.state == AgentState.ACTIVE
        assert agent.can_trade
        assert agent.is_active

        # Pause
        await agent.pause("Test pause")
        assert agent.state == AgentState.PAUSED
        assert not agent.can_trade

        # Resume
        await agent.resume()
        assert agent.state == AgentState.ACTIVE
        assert agent.can_trade

        # Terminate
        report = await agent.terminate(liquidate=False)
        assert agent.state == AgentState.TERMINATED
        assert report.agent_id == agent.agent_id

    @pytest.mark.asyncio
    async def test_agent_submit_order(self, agent: TradingAgent):
        """Test order submission."""
        await agent.initialize()
        await agent.activate()

        order = Order(
            symbol="SPY",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.MARKET,
        )

        result = await agent.submit_order(order)

        assert result.status == "FILLED"
        assert result.order_id is not None

    @pytest.mark.asyncio
    async def test_agent_cannot_trade_when_not_active(self, agent: TradingAgent):
        """Test that agent cannot trade when not active."""
        await agent.initialize()
        # Agent is in RESEARCHING state, not ACTIVE

        order = Order(
            symbol="SPY",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
        )

        with pytest.raises(RuntimeError, match="cannot trade"):
            await agent.submit_order(order)

    @pytest.mark.asyncio
    async def test_agent_analyze(self, agent: TradingAgent):
        """Test market analysis."""
        result = await agent.analyze("SPY", ["fibonacci", "elliott_wave"])

        assert result.symbol == "SPY"
        assert "fibonacci" in result.analyses
        assert "elliott_wave" in result.analyses
        assert 0 <= result.confidence <= 1

    @pytest.mark.asyncio
    async def test_agent_reflect(self, agent: TradingAgent):
        """Test agent reflection."""
        await agent.initialize()
        await agent.activate()

        reflection = await agent.reflect("1d")

        assert reflection.agent_id == agent.agent_id
        assert isinstance(reflection.analysis, str)

    @pytest.mark.asyncio
    async def test_agent_update_strategy(self, agent: TradingAgent):
        """Test strategy update."""
        initial_version = agent.get_strategy()["version"]

        delta = StrategyDelta(
            entry_criteria={"new_indicator": "RSI > 70"},
        )

        new_strategy = await agent.update_strategy(delta)

        assert new_strategy.version == initial_version + 1
        assert "new_indicator" in new_strategy.entry_criteria

    @pytest.mark.asyncio
    async def test_agent_terminate_with_liquidation(self, agent: TradingAgent):
        """Test agent termination with position liquidation."""
        await agent.initialize()
        await agent.activate()

        report = await agent.terminate(liquidate=True)

        assert report.termination_reason == "Manual termination"
        assert agent.state == AgentState.TERMINATED

    def test_agent_to_dict(self, agent: TradingAgent):
        """Test agent serialization."""
        data = agent.to_dict()

        assert "id" in data
        assert data["name"] == "Test Agent"
        assert data["state"] == "initializing"
        assert "lifecycle" in data


# =============================================================================
# AgentLifecycleManager Tests
# =============================================================================


class TestAgentLifecycleManager:
    """Tests for the AgentLifecycleManager class."""

    @pytest.fixture
    def lifecycle(self) -> AgentLifecycleManager:
        """Create a lifecycle manager."""
        return AgentLifecycleManager(uuid4())

    def test_initial_state(self, lifecycle: AgentLifecycleManager):
        """Test initial state is INITIALIZING."""
        assert lifecycle.state == AgentState.INITIALIZING
        assert not lifecycle.is_active
        assert lifecycle.is_running

    @pytest.mark.asyncio
    async def test_valid_transitions(self, lifecycle: AgentLifecycleManager):
        """Test valid state transitions."""
        # INITIALIZING -> RESEARCHING
        assert lifecycle.can_transition_to(AgentState.RESEARCHING)
        await lifecycle.start_research()
        assert lifecycle.state == AgentState.RESEARCHING

        # RESEARCHING -> ACTIVE
        assert lifecycle.can_transition_to(AgentState.ACTIVE)
        await lifecycle.activate()
        assert lifecycle.state == AgentState.ACTIVE
        assert lifecycle.is_active

        # ACTIVE -> PAUSED
        assert lifecycle.can_transition_to(AgentState.PAUSED)
        await lifecycle.pause()
        assert lifecycle.state == AgentState.PAUSED
        assert not lifecycle.is_active

        # PAUSED -> ACTIVE
        await lifecycle.resume()
        assert lifecycle.state == AgentState.ACTIVE

        # ACTIVE -> TERMINATED
        await lifecycle.terminate()
        assert lifecycle.state == AgentState.TERMINATED
        assert not lifecycle.is_running

    @pytest.mark.asyncio
    async def test_invalid_transition(self, lifecycle: AgentLifecycleManager):
        """Test invalid state transition raises error."""
        # Cannot go from INITIALIZING directly to ACTIVE
        with pytest.raises(InvalidStateTransitionError):
            await lifecycle.transition_to(AgentState.ACTIVE)

    @pytest.mark.asyncio
    async def test_transition_history(self, lifecycle: AgentLifecycleManager):
        """Test that transitions are recorded in history."""
        await lifecycle.start_research("Starting research")
        await lifecycle.activate("Ready to trade")

        history = lifecycle.history
        assert len(history) >= 3  # Initial + 2 transitions
        assert history[-1].to_state == AgentState.ACTIVE
        assert history[-1].reason == "Ready to trade"

    @pytest.mark.asyncio
    async def test_hooks(self, lifecycle: AgentLifecycleManager):
        """Test lifecycle hooks are called."""
        hook_called = {"pre": False, "post": False, "enter": False, "exit": False}

        async def pre_hook(lc, from_state, to_state):
            hook_called["pre"] = True

        async def post_hook(lc, from_state, to_state):
            hook_called["post"] = True

        async def enter_hook(lc, from_state, to_state):
            hook_called["enter"] = True

        async def exit_hook(lc, from_state, to_state):
            hook_called["exit"] = True

        lifecycle.register_hook("pre_transition", pre_hook)
        lifecycle.register_hook("post_transition", post_hook)
        lifecycle.register_hook("on_enter", enter_hook, state=AgentState.RESEARCHING)
        lifecycle.register_hook("on_exit", exit_hook, state=AgentState.INITIALIZING)

        await lifecycle.start_research()

        assert hook_called["pre"]
        assert hook_called["post"]
        assert hook_called["enter"]
        assert hook_called["exit"]

    @pytest.mark.asyncio
    async def test_error_state_recovery(self, lifecycle: AgentLifecycleManager):
        """Test recovery from error state."""
        await lifecycle.start_research()
        await lifecycle.error("Test error", {"details": "Something went wrong"})

        assert lifecycle.state == AgentState.ERROR
        assert not lifecycle.is_running

        # Recover
        await lifecycle.recover()
        assert lifecycle.state == AgentState.INITIALIZING
        assert lifecycle.is_running

    def test_get_duration(self, lifecycle: AgentLifecycleManager):
        """Test duration tracking."""
        # Before starting
        assert lifecycle.get_duration() is None

    @pytest.mark.asyncio
    async def test_started_at_tracking(self, lifecycle: AgentLifecycleManager):
        """Test that started_at is set when entering ACTIVE state."""
        assert lifecycle.started_at is None

        await lifecycle.start_research()
        await lifecycle.activate()

        assert lifecycle.started_at is not None

    def test_to_dict(self, lifecycle: AgentLifecycleManager):
        """Test serialization."""
        data = lifecycle.to_dict()

        assert "agent_id" in data
        assert data["state"] == "initializing"
        assert "history" in data


# =============================================================================
# DailyReflection Tests
# =============================================================================


class TestDailyReflection:
    """Tests for the DailyReflection class."""

    @pytest.fixture
    def reflection_framework(self) -> DailyReflection:
        """Create a reflection framework."""
        return DailyReflection(
            llm_client=MockClaudeClient(),
            config=ReflectionConfig(min_trades_for_reflection=1),
        )

    @pytest.fixture
    def mock_agent(self) -> "MockAgentForReflection":
        """Create a mock agent for reflection testing."""
        return MockAgentForReflection()

    @pytest.mark.asyncio
    async def test_generate_reflection(
        self,
        reflection_framework: DailyReflection,
        mock_agent: "MockAgentForReflection",
    ):
        """Test reflection generation."""
        end = datetime.utcnow()
        start = end - timedelta(days=1)

        report = await reflection_framework.generate_reflection(mock_agent, start, end)

        assert report.agent_id == mock_agent.agent_id
        assert report.period_start == start
        assert report.period_end == end
        assert isinstance(report.analysis, str)

    def test_track_analysis_prediction(self, reflection_framework: DailyReflection):
        """Test analysis prediction tracking."""
        reflection_framework.track_analysis_prediction("fibonacci", "bullish", "bullish")
        reflection_framework.track_analysis_prediction("fibonacci", "bullish", "bearish")
        reflection_framework.track_analysis_prediction("fibonacci", "neutral", "neutral")

        accuracy = reflection_framework._get_accuracy_summary()
        assert "fibonacci" in accuracy
        assert accuracy["fibonacci"] == pytest.approx(66.67, abs=0.1)

    def test_reset_accuracy_tracking(self, reflection_framework: DailyReflection):
        """Test accuracy reset."""
        reflection_framework.track_analysis_prediction("test", "a", "a")
        reflection_framework.reset_accuracy_tracking()

        assert reflection_framework._get_accuracy_summary() == {}


class MockAgentForReflection:
    """Mock agent for reflection testing."""

    def __init__(self):
        self._agent_id = uuid4()
        self._current_capital = Decimal("10000")
        self._trades = [
            {
                "symbol": "SPY",
                "side": "BUY",
                "quantity": 10,
                "price": 450.0,
                "pnl": 100,
                "executed_at": datetime.utcnow(),
                "capital_before": 10000,
                "reason": "Test trade",
            }
        ]

    @property
    def agent_id(self) -> uuid4:
        return self._agent_id

    @property
    def current_capital(self) -> Decimal:
        return self._current_capital

    async def get_trades(self, start: datetime, end: datetime):
        return self._trades

    def get_strategy(self):
        return {
            "name": "Test Strategy",
            "description": "A test strategy",
            "entry_criteria": {},
            "exit_criteria": {},
            "risk_parameters": {},
        }


# =============================================================================
# Reflection Helper Functions Tests
# =============================================================================


class TestReflectionHelpers:
    """Tests for reflection helper functions."""

    @pytest.mark.asyncio
    async def test_extract_learnings(self):
        """Test extracting high-confidence learnings."""
        from src.agents.types import ReflectionReport

        report = ReflectionReport(
            learnings=[
                Learning("entry_timing", "Insight 1", "Evidence 1", 0.9, True),
                Learning("risk_management", "Insight 2", "Evidence 2", 0.3, True),
                Learning("exit_strategy", "Insight 3", "Evidence 3", 0.7, True),
            ]
        )

        learnings = await extract_learnings(report, min_confidence=0.5)

        assert len(learnings) == 2
        assert all(l.confidence >= 0.5 for l in learnings)

    @pytest.mark.asyncio
    async def test_suggest_improvements(self):
        """Test suggesting improvements from learnings."""
        learnings = [
            Learning("entry_timing", "Better entry", "Evidence", 0.8, True),
            Learning("risk_management", "Tighter stops", "Evidence", 0.7, True),
        ]

        improvements = await suggest_improvements(learnings, {"entry_criteria": {}})

        assert len(improvements) == 2
        assert improvements[0].target == "entry_criteria"
        assert improvements[1].target == "risk_parameters"

    def test_create_strategy_delta(self):
        """Test creating strategy delta from improvements."""
        improvements = [
            Improvement(
                "entry_criteria",
                "old",
                "new",
                "Better signals",
                "10% improvement",
                "high",
            ),
            Improvement(
                "risk_parameters",
                "old",
                "new",
                "Tighter risk",
                "5% improvement",
                "medium",
            ),
        ]

        delta = create_strategy_delta(improvements)

        assert delta.entry_criteria is not None
        assert delta.risk_parameters is not None
        assert len(delta.entry_criteria) == 1
        assert len(delta.risk_parameters) == 1


# =============================================================================
# HypothesisLab Tests
# =============================================================================


class TestHypothesisLab:
    """Tests for the HypothesisLab class."""

    @pytest.fixture
    def lab(self) -> HypothesisLab:
        """Create a hypothesis lab."""
        return HypothesisLab(
            config=ExperimentConfig(max_concurrent_experiments=3)
        )

    def test_create_hypothesis(self, lab: HypothesisLab):
        """Test hypothesis creation."""
        hypothesis = lab.create_hypothesis(
            name="Test Hypothesis",
            hypothesis="Selling puts on SPY is profitable",
            success_metrics=[
                {"name": "return_pct", "target_value": 5.0, "comparison": "gte"}
            ],
            entry_criteria={"delta": 0.3},
            exit_criteria={"profit_pct": 50},
            duration_days=10,
            initial_capital=Decimal("10000"),
        )

        assert hypothesis.name == "Test Hypothesis"
        assert hypothesis.status == "pending"
        assert len(hypothesis.success_metrics) == 1

    def test_list_hypotheses(self, lab: HypothesisLab):
        """Test listing hypotheses."""
        lab.create_hypothesis(
            name="H1",
            hypothesis="Test 1",
            success_metrics=[],
            entry_criteria={},
            exit_criteria={},
        )
        lab.create_hypothesis(
            name="H2",
            hypothesis="Test 2",
            success_metrics=[],
            entry_criteria={},
            exit_criteria={},
        )

        all_hypotheses = lab.list_hypotheses()
        assert len(all_hypotheses) == 2

    @pytest.mark.asyncio
    async def test_start_experiment(self, lab: HypothesisLab):
        """Test starting an experiment."""
        hypothesis = lab.create_hypothesis(
            name="Test",
            hypothesis="Testing",
            success_metrics=[
                {"name": "return_pct", "target_value": 0, "comparison": "gte"}
            ],
            entry_criteria={},
            exit_criteria={},
            duration_days=1,
        )

        experiment = await lab.start_experiment(hypothesis)

        assert experiment.status == "running"
        assert experiment.hypothesis.id == hypothesis.id
        assert hypothesis.status == "running"

    @pytest.mark.asyncio
    async def test_stop_experiment(self, lab: HypothesisLab):
        """Test stopping an experiment."""
        hypothesis = lab.create_hypothesis(
            name="Test",
            hypothesis="Testing",
            success_metrics=[],
            entry_criteria={},
            exit_criteria={},
        )

        experiment = await lab.start_experiment(hypothesis)
        result = await lab.stop_experiment(experiment.id, "Manual stop")

        assert result.status == "completed"
        assert any("Manual stop" in note for note in result.notes)

    @pytest.mark.asyncio
    async def test_max_concurrent_experiments(self, lab: HypothesisLab):
        """Test concurrent experiment limit."""
        # Start 3 experiments (max)
        for i in range(3):
            h = lab.create_hypothesis(
                name=f"H{i}",
                hypothesis=f"Test {i}",
                success_metrics=[],
                entry_criteria={},
                exit_criteria={},
            )
            await lab.start_experiment(h)

        # Try to start a 4th
        h4 = lab.create_hypothesis(
            name="H4",
            hypothesis="Test 4",
            success_metrics=[],
            entry_criteria={},
            exit_criteria={},
        )

        with pytest.raises(RuntimeError, match="Maximum concurrent experiments"):
            await lab.start_experiment(h4)


class TestSuccessMetric:
    """Tests for the SuccessMetric class."""

    def test_evaluate_gte(self):
        """Test greater-than-or-equal comparison."""
        metric = SuccessMetric("return_pct", 5.0, "gte")

        assert metric.evaluate(5.0) is True
        assert metric.evaluate(10.0) is True
        assert metric.evaluate(4.9) is False

    def test_evaluate_lte(self):
        """Test less-than-or-equal comparison."""
        metric = SuccessMetric("max_drawdown", 10.0, "lte")

        assert metric.evaluate(10.0) is True
        assert metric.evaluate(5.0) is True
        assert metric.evaluate(10.1) is False

    def test_evaluate_gt(self):
        """Test greater-than comparison."""
        metric = SuccessMetric("win_rate", 50.0, "gt")

        assert metric.evaluate(50.1) is True
        assert metric.evaluate(50.0) is False

    def test_evaluate_lt(self):
        """Test less-than comparison."""
        metric = SuccessMetric("losses", 100.0, "lt")

        assert metric.evaluate(99.9) is True
        assert metric.evaluate(100.0) is False


class TestExperiment:
    """Tests for the Experiment class."""

    @pytest.fixture
    def experiment(self) -> Experiment:
        """Create a test experiment."""
        from src.agents.types import Hypothesis

        hypothesis = Hypothesis(
            name="Test Experiment",
            hypothesis="Testing hypothesis",
            success_metrics=[
                {"name": "return_pct", "target_value": 5.0, "comparison": "gte"}
            ],
            entry_criteria={},
            exit_criteria={},
            duration_days=10,
            initial_capital=Decimal("10000"),
        )

        return Experiment(
            hypothesis=hypothesis,
            config=ExperimentConfig(),
        )

    @pytest.mark.asyncio
    async def test_experiment_start(self, experiment: Experiment):
        """Test experiment start."""
        await experiment.start()

        assert experiment.status == "running"
        assert experiment.started_at is not None

    @pytest.mark.asyncio
    async def test_experiment_stop(self, experiment: Experiment):
        """Test experiment stop."""
        await experiment.start()
        result = await experiment.stop("Completed")

        assert experiment.status == "completed"
        assert experiment.ended_at is not None
        assert result.status == "completed"

    def test_experiment_is_expired(self, experiment: Experiment):
        """Test expiration check."""
        # Not started yet
        assert experiment.is_expired() is False

    def test_experiment_add_note(self, experiment: Experiment):
        """Test adding notes."""
        experiment.add_note("Test note 1")
        experiment.add_note("Test note 2")

        assert len(experiment._notes) == 2

    def test_experiment_checkpoint(self, experiment: Experiment):
        """Test checkpoint creation."""
        checkpoint = experiment.checkpoint()

        assert "timestamp" in checkpoint
        assert "status" in checkpoint
        assert "metrics" in checkpoint

    def test_experiment_to_dict(self, experiment: Experiment):
        """Test experiment serialization."""
        data = experiment.to_dict()

        assert "id" in data
        assert "hypothesis_id" in data
        assert "hypothesis_name" in data
        assert data["status"] == "pending"


# =============================================================================
# LLM Client Tests
# =============================================================================


class TestMockClaudeClient:
    """Tests for the MockClaudeClient."""

    @pytest.fixture
    def client(self) -> MockClaudeClient:
        """Create a mock client."""
        return MockClaudeClient()

    @pytest.mark.asyncio
    async def test_research(self, client: MockClaudeClient):
        """Test research method."""
        result = await client.research("options trading strategies")

        assert "Mock research" in result
        assert "options trading strategies" in result

    @pytest.mark.asyncio
    async def test_analyze_trade(self, client: MockClaudeClient):
        """Test trade analysis."""
        from src.agents.types import MarketContext

        position = Position(
            symbol="SPY",
            quantity=Decimal("10"),
            average_cost=Decimal("450"),
            market_value=Decimal("4600"),
            unrealized_pnl=Decimal("100"),
        )

        market = MarketContext(
            symbol="SPY",
            current_price=Decimal("460"),
            bid=Decimal("459.90"),
            ask=Decimal("460.10"),
            volume=1000000,
            daily_high=Decimal("462"),
            daily_low=Decimal("455"),
            daily_open=Decimal("458"),
            prev_close=Decimal("455"),
            timestamp=datetime.utcnow(),
        )

        decision = await client.analyze_trade(position, market)

        assert decision.action == "hold"
        assert 0 <= decision.confidence <= 1

    @pytest.mark.asyncio
    async def test_reflect(self, client: MockClaudeClient):
        """Test reflection generation."""
        performance = PerformanceSummary(
            period_start=datetime.utcnow() - timedelta(days=1),
            period_end=datetime.utcnow(),
            starting_capital=Decimal("10000"),
            ending_capital=Decimal("10500"),
            total_return=Decimal("500"),
            total_return_pct=Decimal("5.0"),
            trades_count=10,
            winning_trades=7,
            losing_trades=3,
            win_rate=Decimal("70"),
            max_drawdown=Decimal("200"),
            max_drawdown_pct=Decimal("2.0"),
        )

        report = await client.reflect(performance)

        assert report.performance == performance
        assert len(report.learnings) > 0
        assert len(report.improvements) > 0

    def test_token_usage(self, client: MockClaudeClient):
        """Test token usage tracking."""
        usage = client.get_token_usage()

        assert usage.total_tokens == 0

        client.reset_token_usage()
        assert client.get_token_usage().total_tokens == 0


# =============================================================================
# Type Tests
# =============================================================================


class TestTypes:
    """Tests for agent types."""

    def test_agent_config_defaults(self):
        """Test AgentConfig default values."""
        config = AgentConfig(
            name="Test",
            strategy_name="test",
            initial_capital=Decimal("10000"),
        )

        assert config.paper_trading is True
        assert config.max_position_size == Decimal("10000")
        assert config.daily_loss_limit == Decimal("1000")

    def test_order_creation(self):
        """Test Order creation."""
        order = Order(
            symbol="SPY",
            side=OrderSide.BUY,
            quantity=Decimal("10"),
            order_type=OrderType.LIMIT,
            limit_price=Decimal("450.00"),
        )

        assert order.symbol == "SPY"
        assert order.side == OrderSide.BUY
        assert order.limit_price == Decimal("450.00")

    def test_position_creation(self):
        """Test Position creation."""
        position = Position(
            symbol="SPY",
            quantity=Decimal("10"),
            average_cost=Decimal("450"),
            market_value=Decimal("4600"),
            unrealized_pnl=Decimal("100"),
        )

        assert position.symbol == "SPY"
        assert position.unrealized_pnl == Decimal("100")
        assert position.is_option is False

    def test_strategy_delta(self):
        """Test StrategyDelta creation."""
        delta = StrategyDelta(
            entry_criteria={"indicator": "RSI"},
            risk_parameters={"max_loss": 500},
        )

        assert delta.entry_criteria is not None
        assert delta.exit_criteria is None
        assert delta.risk_parameters is not None
