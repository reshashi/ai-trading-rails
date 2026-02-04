"""Hypothesis testing framework for trading strategies.

Enables creating and running experiments to test trading hypotheses
in a systematic, measurable way.
"""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional
from uuid import UUID, uuid4

import structlog

from .types import (
    AgentConfig,
    ExperimentResult,
    Hypothesis,
    PerformanceSummary,
)

if TYPE_CHECKING:
    from .base import TradingAgent

logger = structlog.get_logger()


@dataclass
class SuccessMetric:
    """Definition of a success metric for an experiment."""

    name: str
    target_value: float
    comparison: str  # "gte", "lte", "eq", "gt", "lt"
    actual_value: float | None = None
    passed: bool = False

    def evaluate(self, value: float) -> bool:
        """Evaluate if the metric passes.

        Args:
            value: The actual value to evaluate

        Returns:
            True if the metric passes
        """
        self.actual_value = value

        if self.comparison == "gte":
            self.passed = value >= self.target_value
        elif self.comparison == "lte":
            self.passed = value <= self.target_value
        elif self.comparison == "eq":
            self.passed = abs(value - self.target_value) < 0.001
        elif self.comparison == "gt":
            self.passed = value > self.target_value
        elif self.comparison == "lt":
            self.passed = value < self.target_value
        else:
            self.passed = False

        return self.passed


@dataclass
class ExperimentConfig:
    """Configuration for running an experiment."""

    paper_trading: bool = True
    max_concurrent_experiments: int = 5
    checkpoint_interval_hours: int = 24
    auto_terminate_on_loss_limit: bool = True
    loss_limit_pct: float = 20.0


class HypothesisLab:
    """Laboratory for creating and running trading experiments.

    The HypothesisLab provides a framework for:
    1. Defining trading hypotheses with success metrics
    2. Creating experiments to test hypotheses
    3. Monitoring experiments in progress
    4. Analyzing results and drawing conclusions
    """

    def __init__(
        self,
        config: ExperimentConfig | None = None,
        agent_factory: Callable[[AgentConfig], Coroutine[Any, Any, "TradingAgent"]] | None = None,
    ) -> None:
        """Initialize the hypothesis lab.

        Args:
            config: Experiment configuration
            agent_factory: Factory function to create agents for experiments
        """
        self._config = config or ExperimentConfig()
        self._agent_factory = agent_factory
        self._hypotheses: dict[UUID, Hypothesis] = {}
        self._experiments: dict[UUID, Experiment] = {}
        self._results: dict[UUID, ExperimentResult] = {}

    def create_hypothesis(
        self,
        name: str,
        hypothesis: str,
        success_metrics: list[dict[str, Any]],
        entry_criteria: dict[str, Any],
        exit_criteria: dict[str, Any],
        duration_days: int = 10,
        initial_capital: Decimal = Decimal("10000"),
    ) -> Hypothesis:
        """Create a new hypothesis.

        Args:
            name: Name of the hypothesis
            hypothesis: Description of what is being tested
            success_metrics: List of metrics to evaluate success
            entry_criteria: Entry criteria for the strategy
            exit_criteria: Exit criteria for the strategy
            duration_days: Duration of the experiment
            initial_capital: Starting capital

        Returns:
            The created Hypothesis
        """
        h = Hypothesis(
            id=uuid4(),
            name=name,
            description=hypothesis,
            hypothesis=hypothesis,
            success_metrics=success_metrics,
            entry_criteria=entry_criteria,
            exit_criteria=exit_criteria,
            duration_days=duration_days,
            initial_capital=initial_capital,
            status="pending",
        )

        self._hypotheses[h.id] = h

        logger.info(
            "Hypothesis created",
            hypothesis_id=str(h.id),
            name=name,
            duration_days=duration_days,
        )

        return h

    def get_hypothesis(self, hypothesis_id: UUID) -> Hypothesis | None:
        """Get a hypothesis by ID.

        Args:
            hypothesis_id: The hypothesis ID

        Returns:
            The hypothesis, or None if not found
        """
        return self._hypotheses.get(hypothesis_id)

    def list_hypotheses(self, status: str | None = None) -> list[Hypothesis]:
        """List all hypotheses, optionally filtered by status.

        Args:
            status: Optional status filter

        Returns:
            List of matching hypotheses
        """
        if status:
            return [h for h in self._hypotheses.values() if h.status == status]
        return list(self._hypotheses.values())

    async def start_experiment(
        self,
        hypothesis: Hypothesis,
    ) -> "Experiment":
        """Start an experiment to test a hypothesis.

        Args:
            hypothesis: The hypothesis to test

        Returns:
            The created Experiment
        """
        # Check concurrent experiment limit
        active_count = len([
            e for e in self._experiments.values()
            if e.status == "running"
        ])
        if active_count >= self._config.max_concurrent_experiments:
            raise RuntimeError(
                f"Maximum concurrent experiments ({self._config.max_concurrent_experiments}) reached"
            )

        # Create the experiment
        experiment = Experiment(
            hypothesis=hypothesis,
            config=self._config,
            agent_factory=self._agent_factory,
        )

        self._experiments[experiment.id] = experiment
        hypothesis.status = "running"

        logger.info(
            "Experiment started",
            experiment_id=str(experiment.id),
            hypothesis_id=str(hypothesis.id),
            hypothesis_name=hypothesis.name,
        )

        # Start the experiment
        await experiment.start()

        return experiment

    async def stop_experiment(
        self,
        experiment_id: UUID,
        reason: str = "Manual stop",
    ) -> ExperimentResult:
        """Stop a running experiment.

        Args:
            experiment_id: The experiment ID
            reason: Reason for stopping

        Returns:
            The experiment result
        """
        experiment = self._experiments.get(experiment_id)
        if not experiment:
            raise ValueError(f"Experiment {experiment_id} not found")

        result = await experiment.stop(reason)
        self._results[experiment_id] = result

        # Update hypothesis status
        hypothesis = self._hypotheses.get(experiment.hypothesis.id)
        if hypothesis:
            hypothesis.status = "completed"

        logger.info(
            "Experiment stopped",
            experiment_id=str(experiment_id),
            reason=reason,
            success=result.success,
        )

        return result

    def get_experiment(self, experiment_id: UUID) -> Optional["Experiment"]:
        """Get an experiment by ID.

        Args:
            experiment_id: The experiment ID

        Returns:
            The experiment, or None if not found
        """
        return self._experiments.get(experiment_id)

    def get_result(self, experiment_id: UUID) -> ExperimentResult | None:
        """Get the result of an experiment.

        Args:
            experiment_id: The experiment ID

        Returns:
            The result, or None if not available
        """
        return self._results.get(experiment_id)

    def list_experiments(
        self,
        status: str | None = None,
    ) -> list["Experiment"]:
        """List all experiments, optionally filtered by status.

        Args:
            status: Optional status filter

        Returns:
            List of matching experiments
        """
        if status:
            return [e for e in self._experiments.values() if e.status == status]
        return list(self._experiments.values())

    async def check_experiments(self) -> list[ExperimentResult]:
        """Check all running experiments for completion or issues.

        Returns:
            List of results for experiments that completed
        """
        completed = []

        for experiment in self._experiments.values():
            if experiment.status != "running":
                continue

            # Check if duration exceeded
            if experiment.is_expired():
                result = await self.stop_experiment(
                    experiment.id, "Duration exceeded"
                )
                completed.append(result)
                continue

            # Check loss limit
            if self._config.auto_terminate_on_loss_limit:
                loss_pct = await experiment.get_loss_percentage()
                if loss_pct >= self._config.loss_limit_pct:
                    result = await self.stop_experiment(
                        experiment.id,
                        f"Loss limit reached: {loss_pct:.1f}%"
                    )
                    completed.append(result)

        return completed


class Experiment:
    """A running experiment testing a hypothesis."""

    def __init__(
        self,
        hypothesis: Hypothesis,
        config: ExperimentConfig,
        agent_factory: Callable[[AgentConfig], Coroutine[Any, Any, "TradingAgent"]] | None = None,
    ) -> None:
        """Initialize an experiment.

        Args:
            hypothesis: The hypothesis being tested
            config: Experiment configuration
            agent_factory: Factory to create the trading agent
        """
        self.id = uuid4()
        self.hypothesis = hypothesis
        self.config = config
        self._agent_factory = agent_factory
        self._agent: TradingAgent | None = None
        self.status = "pending"
        self.started_at: datetime | None = None
        self.ended_at: datetime | None = None
        self._metrics: list[SuccessMetric] = []
        self._checkpoints: list[dict[str, Any]] = []
        self._notes: list[str] = []

        # Parse success metrics
        for m in hypothesis.success_metrics:
            self._metrics.append(
                SuccessMetric(
                    name=m.get("name", "unknown"),
                    target_value=float(m.get("target_value", 0)),
                    comparison=m.get("comparison", "gte"),
                )
            )

    @property
    def agent(self) -> Optional["TradingAgent"]:
        """Get the experiment's agent."""
        return self._agent

    async def start(self) -> None:
        """Start the experiment."""
        if self.status == "running":
            raise RuntimeError("Experiment already running")

        self.started_at = datetime.utcnow()
        self.status = "running"

        # Create agent if factory provided
        if self._agent_factory:
            agent_config = AgentConfig(
                name=f"Experiment: {self.hypothesis.name}",
                strategy_name=self.hypothesis.name,
                initial_capital=self.hypothesis.initial_capital,
                paper_trading=self.config.paper_trading,
                description=self.hypothesis.hypothesis,
                duration_days=self.hypothesis.duration_days,
                config={
                    "entry_criteria": self.hypothesis.entry_criteria,
                    "exit_criteria": self.hypothesis.exit_criteria,
                },
            )
            self._agent = await self._agent_factory(agent_config)

        logger.info(
            "Experiment started",
            experiment_id=str(self.id),
            started_at=self.started_at.isoformat(),
        )

    async def stop(self, reason: str = "Completed") -> ExperimentResult:
        """Stop the experiment and generate results.

        Args:
            reason: Reason for stopping

        Returns:
            The experiment result
        """
        self.ended_at = datetime.utcnow()
        self.status = "completed"

        # Get performance if agent exists
        performance = None
        if self._agent:
            try:
                # Get performance summary from agent
                # This would integrate with the actual agent implementation
                performance = PerformanceSummary(
                    period_start=self.started_at or datetime.utcnow(),
                    period_end=self.ended_at,
                    starting_capital=self.hypothesis.initial_capital,
                    ending_capital=self._agent.current_capital,
                    total_return=self._agent.current_capital - self.hypothesis.initial_capital,
                    total_return_pct=(
                        (self._agent.current_capital - self.hypothesis.initial_capital)
                        / self.hypothesis.initial_capital * 100
                    ),
                    trades_count=0,  # Would be populated from agent
                    winning_trades=0,
                    losing_trades=0,
                    win_rate=Decimal("0"),
                    max_drawdown=Decimal("0"),
                    max_drawdown_pct=Decimal("0"),
                )
            except Exception as e:
                logger.error("Failed to get agent performance", error=str(e))

        # Evaluate metrics
        success = self._evaluate_metrics(performance)

        # Generate conclusion
        conclusion = self._generate_conclusion(success, performance)

        self._notes.append(f"Stopped: {reason}")

        result = ExperimentResult(
            hypothesis_id=self.hypothesis.id,
            status="completed",
            start_time=self.started_at or datetime.utcnow(),
            end_time=self.ended_at,
            performance=performance,
            conclusion=conclusion,
            success=success,
            notes=self._notes.copy(),
        )

        logger.info(
            "Experiment completed",
            experiment_id=str(self.id),
            success=success,
            conclusion=conclusion[:100] if conclusion else "No conclusion",
        )

        return result

    def _evaluate_metrics(
        self,
        performance: PerformanceSummary | None,
    ) -> bool:
        """Evaluate all success metrics.

        Args:
            performance: Performance summary

        Returns:
            True if all metrics pass
        """
        if not performance:
            return False

        all_passed = True
        for metric in self._metrics:
            # Map metric names to performance values
            value_map = {
                "return_pct": float(performance.total_return_pct),
                "win_rate": float(performance.win_rate),
                "max_drawdown_pct": float(performance.max_drawdown_pct),
                "trades_count": float(performance.trades_count),
                "profit_factor": float(performance.profit_factor or 0),
                "sharpe_ratio": float(performance.sharpe_ratio or 0),
            }

            value = value_map.get(metric.name, 0)
            passed = metric.evaluate(value)

            if not passed:
                all_passed = False
                self._notes.append(
                    f"Metric '{metric.name}' failed: {value} vs target {metric.target_value}"
                )

        return all_passed

    def _generate_conclusion(
        self,
        success: bool,
        performance: PerformanceSummary | None,
    ) -> str:
        """Generate a conclusion for the experiment.

        Args:
            success: Whether the experiment succeeded
            performance: Performance summary

        Returns:
            Conclusion string
        """
        if not performance:
            return "Experiment ended without performance data."

        status = "SUCCESSFUL" if success else "UNSUCCESSFUL"

        metrics_summary = ", ".join(
            f"{m.name}: {m.actual_value:.2f} (target: {m.target_value})"
            for m in self._metrics
        )

        return (
            f"Experiment {status}. "
            f"Return: {performance.total_return_pct:.2f}%, "
            f"Win Rate: {performance.win_rate:.1f}%, "
            f"Trades: {performance.trades_count}. "
            f"Metrics: {metrics_summary}"
        )

    def is_expired(self) -> bool:
        """Check if the experiment duration has exceeded.

        Returns:
            True if expired
        """
        if not self.started_at:
            return False

        duration = datetime.utcnow() - self.started_at
        return duration.days >= self.hypothesis.duration_days

    async def get_loss_percentage(self) -> float:
        """Get the current loss percentage.

        Returns:
            Loss percentage (0 if no loss or no agent)
        """
        if not self._agent:
            return 0.0

        try:
            initial = float(self.hypothesis.initial_capital)
            current = float(self._agent.current_capital)

            if current >= initial:
                return 0.0

            return ((initial - current) / initial) * 100
        except Exception:
            return 0.0

    def add_note(self, note: str) -> None:
        """Add a note to the experiment.

        Args:
            note: The note to add
        """
        self._notes.append(note)
        logger.debug(
            "Note added to experiment",
            experiment_id=str(self.id),
            note=note,
        )

    def checkpoint(self) -> dict[str, Any]:
        """Create a checkpoint of the current experiment state.

        Returns:
            Checkpoint data
        """
        checkpoint = {
            "timestamp": datetime.utcnow().isoformat(),
            "status": self.status,
            "metrics": [
                {
                    "name": m.name,
                    "target": m.target_value,
                    "actual": m.actual_value,
                    "passed": m.passed,
                }
                for m in self._metrics
            ],
        }

        if self._agent:
            checkpoint["capital"] = float(self._agent.current_capital)

        self._checkpoints.append(checkpoint)
        return checkpoint

    def to_dict(self) -> dict[str, Any]:
        """Serialize the experiment to a dictionary.

        Returns:
            Dictionary representation
        """
        return {
            "id": str(self.id),
            "hypothesis_id": str(self.hypothesis.id),
            "hypothesis_name": self.hypothesis.name,
            "status": self.status,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "metrics": [
                {
                    "name": m.name,
                    "target": m.target_value,
                    "comparison": m.comparison,
                    "actual": m.actual_value,
                    "passed": m.passed,
                }
                for m in self._metrics
            ],
            "checkpoints": self._checkpoints,
            "notes": self._notes,
        }
