"""Command-line interface for the trading agent.

Usage:
    python -m src.agents.cli run --strategy "sell-puts" --capital 10000 --duration 10d
    python -m src.agents.cli status --agent-id <uuid>
    python -m src.agents.cli stop --agent-id <uuid>
    python -m src.agents.cli list
    python -m src.agents.cli reflect --agent-id <uuid> --period 1d
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime
from decimal import Decimal
from typing import Any

import structlog

from .base import TradingAgent
from .hypothesis import HypothesisLab
from .types import AgentConfig

logger = structlog.get_logger()

# Global registry for running agents (in production, this would be Redis/database)
_running_agents: dict[str, TradingAgent] = {}


def parse_duration(duration_str: str) -> int:
    """Parse a duration string like '10d' into days.

    Args:
        duration_str: Duration string (e.g., "10d", "2w", "1m")

    Returns:
        Number of days
    """
    duration_str = duration_str.strip().lower()

    if duration_str.endswith("d"):
        return int(duration_str[:-1])
    elif duration_str.endswith("w"):
        return int(duration_str[:-1]) * 7
    elif duration_str.endswith("m"):
        return int(duration_str[:-1]) * 30
    else:
        return int(duration_str)


async def run_agent(
    strategy: str,
    capital: float,
    duration: str,
    paper: bool = True,
    name: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Run a new trading agent.

    Args:
        strategy: Strategy name
        capital: Initial capital
        duration: Duration string (e.g., "10d")
        paper: Whether to paper trade
        name: Optional agent name
        description: Optional description

    Returns:
        Agent info dictionary
    """
    duration_days = parse_duration(duration)

    config = AgentConfig(
        name=name or f"Agent-{strategy}-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        strategy_name=strategy,
        initial_capital=Decimal(str(capital)),
        paper_trading=paper,
        description=description,
        duration_days=duration_days,
    )

    agent = TradingAgent(config)

    # Initialize the agent
    await agent.initialize()

    # Activate for trading
    await agent.activate()

    # Store in registry
    _running_agents[str(agent.agent_id)] = agent

    logger.info(
        "Agent started",
        agent_id=str(agent.agent_id),
        name=config.name,
        strategy=strategy,
        capital=capital,
        duration_days=duration_days,
        paper=paper,
    )

    return agent.to_dict()


async def get_agent_status(agent_id: str) -> dict[str, Any]:
    """Get the status of an agent.

    Args:
        agent_id: The agent UUID

    Returns:
        Agent status dictionary
    """
    agent = _running_agents.get(agent_id)

    if agent:
        return agent.to_dict()

    # Agent not in memory, try database (mock for now)
    return {
        "id": agent_id,
        "status": "unknown",
        "message": "Agent not found in memory. May need database lookup.",
    }


async def stop_agent(
    agent_id: str,
    liquidate: bool = False,
) -> dict[str, Any]:
    """Stop a running agent.

    Args:
        agent_id: The agent UUID
        liquidate: Whether to liquidate positions

    Returns:
        Final report dictionary
    """
    agent = _running_agents.get(agent_id)

    if not agent:
        return {
            "error": f"Agent {agent_id} not found",
            "status": "not_found",
        }

    report = await agent.terminate(liquidate=liquidate)

    # Remove from registry
    del _running_agents[agent_id]

    logger.info(
        "Agent stopped",
        agent_id=agent_id,
        liquidate=liquidate,
        final_capital=float(report.final_capital),
    )

    return {
        "id": str(report.agent_id),
        "status": "terminated",
        "final_capital": float(report.final_capital),
        "total_return": float(report.total_return),
        "total_return_pct": float(report.total_return_pct),
        "total_trades": report.total_trades,
        "win_rate": float(report.win_rate),
        "reflections_count": report.reflections_count,
    }


async def list_agents() -> list[dict[str, Any]]:
    """List all running agents.

    Returns:
        List of agent info dictionaries
    """
    return [agent.to_dict() for agent in _running_agents.values()]


async def run_reflection(
    agent_id: str,
    period: str = "1d",
) -> dict[str, Any]:
    """Generate a reflection for an agent.

    Args:
        agent_id: The agent UUID
        period: Reflection period ("1d", "1w", "1m")

    Returns:
        Reflection report dictionary
    """
    agent = _running_agents.get(agent_id)

    if not agent:
        return {
            "error": f"Agent {agent_id} not found",
            "status": "not_found",
        }

    report = await agent.reflect(period=period)

    return {
        "id": str(report.id),
        "agent_id": str(report.agent_id),
        "period_start": report.period_start.isoformat(),
        "period_end": report.period_end.isoformat(),
        "analysis": report.analysis,
        "learnings_count": len(report.learnings),
        "improvements_count": len(report.improvements),
        "learnings": [
            {
                "category": learning.category,
                "insight": learning.insight,
                "confidence": learning.confidence,
            }
            for learning in report.learnings
        ],
        "improvements": [
            {
                "target": improvement.target,
                "priority": improvement.priority,
                "rationale": improvement.rationale,
            }
            for improvement in report.improvements
        ],
    }


async def run_experiment(
    name: str,
    hypothesis: str,
    capital: float,
    duration: str,
    entry_criteria: str,
    exit_criteria: str,
    success_metrics: str,
) -> dict[str, Any]:
    """Run an experiment to test a hypothesis.

    Args:
        name: Experiment name
        hypothesis: Hypothesis description
        capital: Initial capital
        duration: Duration string
        entry_criteria: JSON string of entry criteria
        exit_criteria: JSON string of exit criteria
        success_metrics: JSON string of success metrics

    Returns:
        Experiment info dictionary
    """
    lab = HypothesisLab()

    try:
        entry = json.loads(entry_criteria)
        exit_crit = json.loads(exit_criteria)
        metrics = json.loads(success_metrics)
    except json.JSONDecodeError as e:
        return {"error": f"Invalid JSON: {e}"}

    h = lab.create_hypothesis(
        name=name,
        hypothesis=hypothesis,
        success_metrics=metrics,
        entry_criteria=entry,
        exit_criteria=exit_crit,
        duration_days=parse_duration(duration),
        initial_capital=Decimal(str(capital)),
    )

    experiment = await lab.start_experiment(h)

    return experiment.to_dict()


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser.

    Returns:
        Configured ArgumentParser
    """
    parser = argparse.ArgumentParser(
        prog="trading-agent",
        description="AI Trading Agent CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Start a new agent
  python -m src.agents.cli run --strategy "sell-puts" --capital 10000 --duration 10d

  # Check agent status
  python -m src.agents.cli status --agent-id abc123

  # Stop an agent
  python -m src.agents.cli stop --agent-id abc123 --liquidate

  # List all agents
  python -m src.agents.cli list

  # Generate reflection
  python -m src.agents.cli reflect --agent-id abc123 --period 1d
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Run command
    run_parser = subparsers.add_parser("run", help="Start a new trading agent")
    run_parser.add_argument(
        "--strategy",
        "-s",
        required=True,
        help="Trading strategy name",
    )
    run_parser.add_argument(
        "--capital",
        "-c",
        type=float,
        required=True,
        help="Initial capital",
    )
    run_parser.add_argument(
        "--duration",
        "-d",
        required=True,
        help="Trading duration (e.g., 10d, 2w, 1m)",
    )
    run_parser.add_argument(
        "--name",
        "-n",
        help="Agent name (optional)",
    )
    run_parser.add_argument(
        "--description",
        help="Agent description (optional)",
    )
    run_parser.add_argument(
        "--live",
        action="store_true",
        help="Use live trading (default is paper)",
    )

    # Status command
    status_parser = subparsers.add_parser("status", help="Get agent status")
    status_parser.add_argument(
        "--agent-id",
        "-a",
        required=True,
        help="Agent UUID",
    )

    # Stop command
    stop_parser = subparsers.add_parser("stop", help="Stop a running agent")
    stop_parser.add_argument(
        "--agent-id",
        "-a",
        required=True,
        help="Agent UUID",
    )
    stop_parser.add_argument(
        "--liquidate",
        "-l",
        action="store_true",
        help="Liquidate all positions before stopping",
    )

    # List command
    subparsers.add_parser("list", help="List all running agents")

    # Reflect command
    reflect_parser = subparsers.add_parser("reflect", help="Generate agent reflection")
    reflect_parser.add_argument(
        "--agent-id",
        "-a",
        required=True,
        help="Agent UUID",
    )
    reflect_parser.add_argument(
        "--period",
        "-p",
        default="1d",
        choices=["1d", "1w", "1m"],
        help="Reflection period",
    )

    # Experiment command
    exp_parser = subparsers.add_parser("experiment", help="Run a hypothesis experiment")
    exp_parser.add_argument(
        "--name",
        "-n",
        required=True,
        help="Experiment name",
    )
    exp_parser.add_argument(
        "--hypothesis",
        required=True,
        dest="hypothesis_text",
        help="Hypothesis description",
    )
    exp_parser.add_argument(
        "--capital",
        "-c",
        type=float,
        required=True,
        help="Initial capital",
    )
    exp_parser.add_argument(
        "--duration",
        "-d",
        required=True,
        help="Experiment duration",
    )
    exp_parser.add_argument(
        "--entry",
        required=True,
        help="Entry criteria (JSON string)",
    )
    exp_parser.add_argument(
        "--exit",
        required=True,
        help="Exit criteria (JSON string)",
    )
    exp_parser.add_argument(
        "--metrics",
        required=True,
        help="Success metrics (JSON string)",
    )

    return parser


async def main_async(args: argparse.Namespace) -> int:
    """Main async entry point.

    Args:
        args: Parsed arguments

    Returns:
        Exit code
    """
    result: dict[str, Any] = {}

    if args.command == "run":
        result = await run_agent(
            strategy=args.strategy,
            capital=args.capital,
            duration=args.duration,
            paper=not args.live,
            name=args.name,
            description=args.description,
        )

    elif args.command == "status":
        result = await get_agent_status(args.agent_id)

    elif args.command == "stop":
        result = await stop_agent(
            agent_id=args.agent_id,
            liquidate=args.liquidate,
        )

    elif args.command == "list":
        agents = await list_agents()
        result = {"agents": agents, "count": len(agents)}

    elif args.command == "reflect":
        result = await run_reflection(
            agent_id=args.agent_id,
            period=args.period,
        )

    elif args.command == "experiment":
        result = await run_experiment(
            name=args.name,
            hypothesis=args.hypothesis_text,
            capital=args.capital,
            duration=args.duration,
            entry_criteria=args.entry,
            exit_criteria=args.exit,
            success_metrics=args.metrics,
        )

    else:
        print("No command specified. Use --help for usage.")
        return 1

    # Output result as JSON
    print(json.dumps(result, indent=2, default=str))
    return 0


def main() -> int:
    """Main entry point.

    Returns:
        Exit code
    """
    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
