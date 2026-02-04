"""Leaderboard API routes."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import LeaderboardEntry, LeaderboardResponse
from src.database.connection import get_db
from src.database.models import Agent, AgentStatus, Trade

logger = structlog.get_logger()

router = APIRouter()

SortField = Literal[
    "total_return_pct",
    "total_return",
    "win_rate",
    "total_trades",
    "current_capital",
    "days_active",
]


@router.get(
    "",
    response_model=LeaderboardResponse,
    summary="Get agent leaderboard",
    description="Retrieve the agent leaderboard with performance metrics and rankings.",
)
async def get_leaderboard(
    db: AsyncSession = Depends(get_db),
    sort_by: SortField = Query("total_return_pct", description="Field to sort by"),
    sort_order: Literal["asc", "desc"] = Query("desc", description="Sort order"),
    status_filter: Optional[AgentStatus] = Query(None, alias="status"),
    paper_trading: Optional[bool] = Query(None, description="Filter by paper trading mode"),
    min_trades: int = Query(0, ge=0, description="Minimum number of trades"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
) -> LeaderboardResponse:
    """Get the agent leaderboard with performance metrics."""
    # Get all agents matching filters
    agent_query = select(Agent)

    if status_filter is not None:
        agent_query = agent_query.where(Agent.status == status_filter)
    else:
        # By default, exclude terminated agents
        agent_query = agent_query.where(Agent.status != AgentStatus.TERMINATED)

    if paper_trading is not None:
        agent_query = agent_query.where(Agent.paper_trading == paper_trading)

    result = await db.execute(agent_query)
    agents = result.scalars().all()

    # Calculate metrics for each agent
    entries: list[LeaderboardEntry] = []

    for agent in agents:
        # Get trade statistics for this agent
        trade_stats = await _get_agent_trade_stats(db, agent.id)

        # Skip agents with fewer trades than minimum
        if trade_stats["total_trades"] < min_trades:
            continue

        # Calculate performance metrics
        total_return = agent.current_capital - agent.initial_capital
        total_return_pct = (
            (total_return / agent.initial_capital * 100) if agent.initial_capital > 0 else Decimal(0)
        )

        # Calculate days active
        end_time = agent.terminated_at or datetime.utcnow()
        days_active = (end_time - agent.created_at).days

        # Calculate win rate
        win_rate = None
        if trade_stats["total_trades"] > 0:
            win_rate = Decimal(trade_stats["winning_trades"] / trade_stats["total_trades"] * 100)

        entry = LeaderboardEntry(
            rank=0,  # Will be set after sorting
            agent_id=agent.id,
            agent_name=agent.name,
            status=agent.status,
            initial_capital=agent.initial_capital,
            current_capital=agent.current_capital,
            total_return=total_return,
            total_return_pct=total_return_pct,
            total_trades=trade_stats["total_trades"],
            winning_trades=trade_stats["winning_trades"],
            losing_trades=trade_stats["losing_trades"],
            win_rate=win_rate,
            max_drawdown_pct=agent.max_drawdown_pct,
            sharpe_ratio=None,  # Would require historical data to calculate
            days_active=days_active,
            created_at=agent.created_at,
        )
        entries.append(entry)

    # Sort entries
    sort_key_map = {
        "total_return_pct": lambda e: e.total_return_pct,
        "total_return": lambda e: e.total_return,
        "win_rate": lambda e: e.win_rate or Decimal(0),
        "total_trades": lambda e: e.total_trades,
        "current_capital": lambda e: e.current_capital,
        "days_active": lambda e: e.days_active,
    }

    entries.sort(
        key=sort_key_map[sort_by],
        reverse=(sort_order == "desc"),
    )

    # Assign ranks
    for i, entry in enumerate(entries, 1):
        entry.rank = i

    # Apply pagination
    total = len(entries)
    entries = entries[skip : skip + limit]

    logger.info(
        "Retrieved leaderboard",
        total=total,
        returned=len(entries),
        sort_by=sort_by,
        sort_order=sort_order,
    )

    return LeaderboardResponse(
        entries=entries,
        total=total,
        sort_by=sort_by,
        sort_order=sort_order,
    )


async def _get_agent_trade_stats(db: AsyncSession, agent_id: UUID) -> dict:
    """Get trade statistics for an agent."""
    # Count total trades
    total_query = select(func.count(Trade.id)).where(Trade.agent_id == agent_id)
    total_result = await db.execute(total_query)
    total_trades = total_result.scalar() or 0

    if total_trades == 0:
        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
        }

    # For a more accurate win/loss calculation, we would need to track
    # the P&L per trade. For now, we'll use a simplified approach
    # based on trade pairs (buy-sell matching).
    # In a production system, this would be calculated from actual P&L.

    # Simplified: count buys as entries, sells as exits
    # This is a placeholder - real implementation would track P&L
    buy_query = select(func.count(Trade.id)).where(
        Trade.agent_id == agent_id,
        Trade.side == "BUY",
    )
    sell_query = select(func.count(Trade.id)).where(
        Trade.agent_id == agent_id,
        Trade.side == "SELL",
    )

    buy_result = await db.execute(buy_query)
    sell_result = await db.execute(sell_query)

    buys = buy_result.scalar() or 0
    sells = sell_result.scalar() or 0

    # Placeholder win rate calculation
    # In production, this would be calculated from actual trade P&L
    completed_trades = min(buys, sells)
    # Assume 50% win rate as placeholder - real implementation needs P&L tracking
    winning_trades = completed_trades // 2
    losing_trades = completed_trades - winning_trades

    return {
        "total_trades": total_trades,
        "winning_trades": winning_trades,
        "losing_trades": losing_trades,
    }
