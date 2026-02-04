"""Agent reflection framework.

Provides daily reflection capabilities for trading agents to analyze
their performance, extract learnings, and suggest improvements.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

import structlog

from .llm import ClaudeClient, MockClaudeClient
from .types import (
    Improvement,
    Learning,
    PerformanceSummary,
    ReflectionReport,
    StrategyDelta,
)

if TYPE_CHECKING:
    pass

logger = structlog.get_logger()


class AgentProtocol(Protocol):
    """Protocol defining the agent interface needed for reflection."""

    @property
    def agent_id(self) -> UUID:
        ...

    @property
    def current_capital(self) -> Decimal:
        ...

    async def get_trades(
        self, start: datetime, end: datetime
    ) -> list[dict[str, Any]]:
        ...

    def get_strategy(self) -> dict[str, Any]:
        ...


@dataclass
class AnalysisAccuracy:
    """Track accuracy of analysis predictions."""

    analysis_type: str
    predictions: int = 0
    correct: int = 0

    @property
    def accuracy(self) -> float:
        """Calculate accuracy percentage."""
        if self.predictions == 0:
            return 0.0
        return (self.correct / self.predictions) * 100


@dataclass
class ReflectionConfig:
    """Configuration for the reflection framework."""

    min_trades_for_reflection: int = 3
    lookback_days: int = 1
    include_analysis_accuracy: bool = True
    max_learnings: int = 5
    max_improvements: int = 3


class DailyReflection:
    """Generates daily reflections for trading agents.

    The reflection process:
    1. Gather performance data for the period
    2. Summarize trades and outcomes
    3. Use LLM to analyze performance
    4. Extract actionable learnings
    5. Suggest strategy improvements
    """

    def __init__(
        self,
        llm_client: ClaudeClient | MockClaudeClient | None = None,
        config: ReflectionConfig | None = None,
    ) -> None:
        """Initialize the daily reflection framework.

        Args:
            llm_client: Claude client for generating reflections
            config: Reflection configuration
        """
        self._llm = llm_client or MockClaudeClient()
        self._config = config or ReflectionConfig()
        self._analysis_accuracy: dict[str, AnalysisAccuracy] = {}

    async def generate_reflection(
        self,
        agent: AgentProtocol,
        start: datetime,
        end: datetime,
    ) -> ReflectionReport:
        """Generate a reflection for the given period.

        Args:
            agent: The agent to reflect on
            start: Start of the reflection period
            end: End of the reflection period

        Returns:
            ReflectionReport with analysis, learnings, and improvements
        """
        logger.info(
            "Generating reflection",
            agent_id=str(agent.agent_id),
            start=start.isoformat(),
            end=end.isoformat(),
        )

        # Get trades for the period
        trades = await agent.get_trades(start, end)

        # Calculate performance summary
        performance = await self._calculate_performance(agent, trades, start, end)

        # Generate trades summary for the LLM
        trades_summary = self._format_trades_summary(trades)

        # Get strategy context
        strategy = agent.get_strategy()
        strategy_context = self._format_strategy_context(strategy)

        # Generate reflection using LLM
        report = await self._llm.reflect(
            performance=performance,
            trades_summary=trades_summary,
            strategy_context=strategy_context,
        )

        # Limit learnings and improvements
        report.learnings = report.learnings[: self._config.max_learnings]
        report.improvements = report.improvements[: self._config.max_improvements]

        # Add analysis accuracy if configured
        if self._config.include_analysis_accuracy:
            report.analysis_accuracy = self._get_accuracy_summary()

        report.agent_id = agent.agent_id

        logger.info(
            "Reflection generated",
            agent_id=str(agent.agent_id),
            learnings_count=len(report.learnings),
            improvements_count=len(report.improvements),
        )

        return report

    async def _calculate_performance(
        self,
        agent: AgentProtocol,
        trades: list[dict[str, Any]],
        start: datetime,
        end: datetime,
    ) -> PerformanceSummary:
        """Calculate performance summary from trades.

        Args:
            agent: The agent
            trades: List of trades in the period
            start: Period start
            end: Period end

        Returns:
            PerformanceSummary
        """
        if not trades:
            return PerformanceSummary(
                period_start=start,
                period_end=end,
                starting_capital=agent.current_capital,
                ending_capital=agent.current_capital,
                total_return=Decimal("0"),
                total_return_pct=Decimal("0"),
                trades_count=0,
                winning_trades=0,
                losing_trades=0,
                win_rate=Decimal("0"),
                max_drawdown=Decimal("0"),
                max_drawdown_pct=Decimal("0"),
            )

        # Calculate trade statistics
        winning_trades = sum(
            1 for t in trades if Decimal(str(t.get("pnl", 0))) > 0
        )
        losing_trades = sum(
            1 for t in trades if Decimal(str(t.get("pnl", 0))) < 0
        )
        total_pnl = sum(Decimal(str(t.get("pnl", 0))) for t in trades)

        # Get capital figures (would need actual tracking in production)
        starting_capital = Decimal(str(trades[0].get("capital_before", agent.current_capital)))
        ending_capital = starting_capital + total_pnl

        total_return_pct = (
            (total_pnl / starting_capital * 100) if starting_capital > 0 else Decimal("0")
        )

        trades_count = len(trades)
        win_rate = (
            Decimal(str(winning_trades / trades_count * 100))
            if trades_count > 0
            else Decimal("0")
        )

        # Calculate max drawdown (simplified)
        max_drawdown = Decimal("0")
        peak = starting_capital
        for trade in trades:
            pnl = Decimal(str(trade.get("pnl", 0)))
            current = peak + pnl
            if current > peak:
                peak = current
            drawdown = peak - current
            if drawdown > max_drawdown:
                max_drawdown = drawdown

        max_drawdown_pct = (
            (max_drawdown / starting_capital * 100) if starting_capital > 0 else Decimal("0")
        )

        return PerformanceSummary(
            period_start=start,
            period_end=end,
            starting_capital=starting_capital,
            ending_capital=ending_capital,
            total_return=total_pnl,
            total_return_pct=total_return_pct,
            trades_count=trades_count,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            max_drawdown=max_drawdown,
            max_drawdown_pct=max_drawdown_pct,
        )

    def _format_trades_summary(self, trades: list[dict[str, Any]]) -> str:
        """Format trades into a summary for the LLM.

        Args:
            trades: List of trade dictionaries

        Returns:
            Formatted string summary
        """
        if not trades:
            return "No trades executed in this period."

        lines = []
        for i, trade in enumerate(trades, 1):
            symbol = trade.get("symbol", "UNKNOWN")
            side = trade.get("side", "UNKNOWN")
            quantity = trade.get("quantity", 0)
            price = trade.get("price", 0)
            pnl = trade.get("pnl", 0)
            reason = trade.get("reason", "No reason provided")

            lines.append(
                f"{i}. {side} {quantity} {symbol} @ ${price:.2f} "
                f"(P&L: ${pnl:.2f}) - {reason}"
            )

        return "\n".join(lines)

    def _format_strategy_context(self, strategy: dict[str, Any]) -> str:
        """Format strategy into context for the LLM.

        Args:
            strategy: Strategy dictionary

        Returns:
            Formatted string context
        """
        name = strategy.get("name", "Unknown Strategy")
        description = strategy.get("description", "No description")
        entry = strategy.get("entry_criteria", {})
        exit_criteria = strategy.get("exit_criteria", {})
        risk = strategy.get("risk_parameters", {})

        return f"""Strategy: {name}
Description: {description}
Entry Criteria: {entry}
Exit Criteria: {exit_criteria}
Risk Parameters: {risk}"""

    def track_analysis_prediction(
        self,
        analysis_type: str,
        predicted: str,
        actual: str,
    ) -> None:
        """Track a prediction for accuracy measurement.

        Args:
            analysis_type: Type of analysis (e.g., "fibonacci", "elliott_wave")
            predicted: The predicted outcome
            actual: The actual outcome
        """
        if analysis_type not in self._analysis_accuracy:
            self._analysis_accuracy[analysis_type] = AnalysisAccuracy(
                analysis_type=analysis_type
            )

        acc = self._analysis_accuracy[analysis_type]
        acc.predictions += 1
        if predicted == actual:
            acc.correct += 1

        logger.debug(
            "Analysis prediction tracked",
            analysis_type=analysis_type,
            predicted=predicted,
            actual=actual,
            accuracy=acc.accuracy,
        )

    def _get_accuracy_summary(self) -> dict[str, float]:
        """Get accuracy summary for all tracked analyses.

        Returns:
            Dictionary of analysis_type -> accuracy percentage
        """
        return {
            name: acc.accuracy for name, acc in self._analysis_accuracy.items()
        }

    def reset_accuracy_tracking(self) -> None:
        """Reset accuracy tracking."""
        self._analysis_accuracy = {}


async def extract_learnings(
    reflection: ReflectionReport,
    min_confidence: float = 0.5,
) -> list[Learning]:
    """Extract high-confidence learnings from a reflection.

    Args:
        reflection: The reflection report
        min_confidence: Minimum confidence threshold

    Returns:
        List of learnings above the confidence threshold
    """
    return [
        learning
        for learning in reflection.learnings
        if learning.confidence >= min_confidence
    ]


async def suggest_improvements(
    learnings: list[Learning],
    current_strategy: dict[str, Any],
) -> list[Improvement]:
    """Suggest strategy improvements based on learnings.

    Args:
        learnings: List of learnings
        current_strategy: Current strategy configuration

    Returns:
        List of suggested improvements
    """
    improvements = []

    for learning in learnings:
        if not learning.actionable:
            continue

        # Map learning categories to strategy targets
        category_to_target = {
            "entry_timing": "entry_criteria",
            "exit_strategy": "exit_criteria",
            "risk_management": "risk_parameters",
            "position_sizing": "risk_parameters",
            "market_reading": "entry_criteria",
        }

        target = category_to_target.get(learning.category, "general")
        current_value = current_strategy.get(target, {})

        improvements.append(
            Improvement(
                target=target,
                current_value=str(current_value),
                suggested_value=learning.insight,
                rationale=learning.evidence,
                expected_impact=f"Based on learning with {learning.confidence:.0%} confidence",
                priority="high" if learning.confidence > 0.8 else "medium",
            )
        )

    return improvements


def create_strategy_delta(improvements: list[Improvement]) -> StrategyDelta:
    """Create a strategy delta from improvements.

    Args:
        improvements: List of improvements to apply

    Returns:
        StrategyDelta that can be applied to update the strategy
    """
    delta = StrategyDelta()

    for improvement in improvements:
        if improvement.target == "entry_criteria":
            if delta.entry_criteria is None:
                delta.entry_criteria = {}
            delta.entry_criteria[f"improvement_{len(delta.entry_criteria)}"] = {
                "suggestion": improvement.suggested_value,
                "rationale": improvement.rationale,
            }
        elif improvement.target == "exit_criteria":
            if delta.exit_criteria is None:
                delta.exit_criteria = {}
            delta.exit_criteria[f"improvement_{len(delta.exit_criteria)}"] = {
                "suggestion": improvement.suggested_value,
                "rationale": improvement.rationale,
            }
        elif improvement.target == "risk_parameters":
            if delta.risk_parameters is None:
                delta.risk_parameters = {}
            delta.risk_parameters[f"improvement_{len(delta.risk_parameters)}"] = {
                "suggestion": improvement.suggested_value,
                "rationale": improvement.rationale,
            }

    return delta
