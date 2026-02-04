"""Agent framework for autonomous trading.

This module provides the core infrastructure for building and running
autonomous trading agents. Key components:

- TradingAgent: The main agent class for trading operations
- AgentLifecycleManager: Manages agent state transitions
- DailyReflection: Framework for agent self-reflection
- ClaudeClient: LLM integration for research and analysis
- HypothesisLab: Framework for hypothesis testing and experiments

Example usage:
    from src.agents import TradingAgent, AgentConfig

    config = AgentConfig(
        name="My Trading Agent",
        strategy_name="sell-puts",
        initial_capital=Decimal("10000"),
        paper_trading=True,
    )

    agent = TradingAgent(config)
    await agent.initialize()
    await agent.activate()

    # Analyze and trade
    analysis = await agent.analyze("SPY", ["fibonacci", "elliott_wave"])
    # ... trading logic ...

    # Reflect on performance
    reflection = await agent.reflect("1d")

    # Terminate
    report = await agent.terminate(liquidate=True)
"""

from .base import TradingAgent
from .hypothesis import Experiment, ExperimentConfig, HypothesisLab, SuccessMetric
from .lifecycle import (
    VALID_TRANSITIONS,
    AgentLifecycleManager,
    InvalidStateTransitionError,
    StateTransition,
)
from .llm import ClaudeClient, MockClaudeClient, TokenUsage
from .protocols import (
    AnalysisProtocol,
    BrokerageProtocol,
    DatabaseProtocol,
    MarketDataProtocol,
    MockAnalysis,
    MockBrokerage,
    MockDatabase,
    MockMarketData,
    MockPortfolio,
    MockRisk,
    PortfolioProtocol,
    RiskProtocol,
)
from .reflection import (
    DailyReflection,
    ReflectionConfig,
    create_strategy_delta,
    extract_learnings,
    suggest_improvements,
)
from .types import (
    AgentConfig,
    AgentState,
    AnalysisResult,
    ExperimentResult,
    FinalReport,
    Hypothesis,
    Improvement,
    Learning,
    MarketContext,
    OptionType,
    Order,
    OrderResult,
    OrderSide,
    OrderType,
    PerformanceSummary,
    Portfolio,
    Position,
    ReflectionReport,
    Strategy,
    StrategyDelta,
    TradeDecision,
)

__all__ = [
    # Main classes
    "TradingAgent",
    "AgentLifecycleManager",
    "DailyReflection",
    "ClaudeClient",
    "MockClaudeClient",
    "HypothesisLab",
    "Experiment",
    # Configuration
    "AgentConfig",
    "ReflectionConfig",
    "ExperimentConfig",
    # Types
    "AgentState",
    "Order",
    "OrderResult",
    "OrderSide",
    "OrderType",
    "OptionType",
    "Position",
    "Portfolio",
    "AnalysisResult",
    "Strategy",
    "StrategyDelta",
    "Learning",
    "Improvement",
    "PerformanceSummary",
    "ReflectionReport",
    "FinalReport",
    "MarketContext",
    "TradeDecision",
    "Hypothesis",
    "ExperimentResult",
    "SuccessMetric",
    # Lifecycle
    "StateTransition",
    "InvalidStateTransitionError",
    "VALID_TRANSITIONS",
    "TokenUsage",
    # Protocols
    "BrokerageProtocol",
    "MarketDataProtocol",
    "PortfolioProtocol",
    "RiskProtocol",
    "AnalysisProtocol",
    "DatabaseProtocol",
    # Mock implementations
    "MockBrokerage",
    "MockMarketData",
    "MockPortfolio",
    "MockRisk",
    "MockAnalysis",
    "MockDatabase",
    # Functions
    "extract_learnings",
    "suggest_improvements",
    "create_strategy_delta",
]
