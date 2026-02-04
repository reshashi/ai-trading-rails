"""Agent API routes."""

from typing import Optional
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import (
    AgentCreate,
    AgentListResponse,
    AgentResponse,
    AgentUpdate,
    ErrorResponse,
)
from src.database.connection import get_db
from src.database.models import Agent, AgentStatus

logger = structlog.get_logger()

router = APIRouter()


@router.get(
    "",
    response_model=AgentListResponse,
    summary="List all agents",
    description="Retrieve a paginated list of all trading agents with optional filtering.",
)
async def list_agents(
    db: AsyncSession = Depends(get_db),
    status_filter: Optional[AgentStatus] = Query(None, alias="status"),
    paper_trading: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> AgentListResponse:
    """List all agents with optional filtering."""
    # Build query
    query = select(Agent)

    if status_filter is not None:
        query = query.where(Agent.status == status_filter)

    if paper_trading is not None:
        query = query.where(Agent.paper_trading == paper_trading)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Apply pagination and ordering
    query = query.order_by(Agent.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(query)
    agents = result.scalars().all()

    logger.info("Listed agents", count=len(agents), total=total)

    return AgentListResponse(
        agents=[AgentResponse.model_validate(agent) for agent in agents],
        total=total,
    )


@router.get(
    "/{agent_id}",
    response_model=AgentResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get agent by ID",
    description="Retrieve a specific trading agent by its ID.",
)
async def get_agent(
    agent_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Get a specific agent by ID."""
    query = select(Agent).where(Agent.id == agent_id)
    result = await db.execute(query)
    agent = result.scalar_one_or_none()

    if agent is None:
        logger.warning("Agent not found", agent_id=str(agent_id))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent with ID {agent_id} not found",
        )

    logger.info("Retrieved agent", agent_id=str(agent_id), name=agent.name)
    return AgentResponse.model_validate(agent)


@router.post(
    "",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new agent",
    description="Create a new trading agent with the specified configuration.",
)
async def create_agent(
    agent_data: AgentCreate,
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Create a new trading agent."""
    agent = Agent(
        name=agent_data.name,
        description=agent_data.description,
        initial_capital=agent_data.initial_capital,
        current_capital=agent_data.initial_capital,  # Start with initial capital
        paper_trading=agent_data.paper_trading,
        max_position_size=agent_data.max_position_size,
        daily_loss_limit=agent_data.daily_loss_limit,
        max_drawdown_pct=agent_data.max_drawdown_pct,
        config=agent_data.config,
        status=AgentStatus.INITIALIZING,
    )

    db.add(agent)
    await db.flush()
    await db.refresh(agent)

    logger.info("Created agent", agent_id=str(agent.id), name=agent.name)
    return AgentResponse.model_validate(agent)


@router.put(
    "/{agent_id}",
    response_model=AgentResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Update an agent",
    description="Update an existing trading agent's configuration.",
)
async def update_agent(
    agent_id: UUID,
    agent_data: AgentUpdate,
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    """Update an existing agent."""
    query = select(Agent).where(Agent.id == agent_id)
    result = await db.execute(query)
    agent = result.scalar_one_or_none()

    if agent is None:
        logger.warning("Agent not found for update", agent_id=str(agent_id))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent with ID {agent_id} not found",
        )

    # Update only provided fields
    update_data = agent_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(agent, field, value)

    await db.flush()
    await db.refresh(agent)

    logger.info("Updated agent", agent_id=str(agent_id), updated_fields=list(update_data.keys()))
    return AgentResponse.model_validate(agent)


@router.delete(
    "/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"model": ErrorResponse}},
    summary="Delete an agent",
    description="Delete a trading agent. This will terminate the agent and mark it as deleted.",
)
async def delete_agent(
    agent_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete (terminate) an agent."""
    query = select(Agent).where(Agent.id == agent_id)
    result = await db.execute(query)
    agent = result.scalar_one_or_none()

    if agent is None:
        logger.warning("Agent not found for deletion", agent_id=str(agent_id))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent with ID {agent_id} not found",
        )

    # Soft delete by setting status to terminated
    from datetime import datetime

    agent.status = AgentStatus.TERMINATED
    agent.terminated_at = datetime.utcnow()

    await db.flush()

    logger.info("Terminated agent", agent_id=str(agent_id), name=agent.name)
