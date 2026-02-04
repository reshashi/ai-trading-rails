"""Trade API routes."""

from datetime import datetime
from typing import Optional
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import (
    ErrorResponse,
    TradeCreate,
    TradeListResponse,
    TradeResponse,
)
from src.database.connection import get_db
from src.database.models import Agent, Trade

logger = structlog.get_logger()

router = APIRouter()


@router.get(
    "",
    response_model=TradeListResponse,
    summary="List all trades",
    description="Retrieve a paginated list of trades with optional filtering.",
)
async def list_trades(
    db: AsyncSession = Depends(get_db),
    agent_id: Optional[UUID] = Query(None, description="Filter by agent ID"),
    symbol: Optional[str] = Query(None, description="Filter by trading symbol"),
    side: Optional[str] = Query(None, pattern="^(BUY|SELL)$", description="Filter by side"),
    is_option: Optional[bool] = Query(None, description="Filter by option trades"),
    start_date: Optional[datetime] = Query(None, description="Filter trades after this date"),
    end_date: Optional[datetime] = Query(None, description="Filter trades before this date"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> TradeListResponse:
    """List all trades with optional filtering."""
    # Build query
    query = select(Trade)

    if agent_id is not None:
        query = query.where(Trade.agent_id == agent_id)

    if symbol is not None:
        query = query.where(Trade.symbol == symbol.upper())

    if side is not None:
        query = query.where(Trade.side == side.upper())

    if is_option is not None:
        query = query.where(Trade.is_option == is_option)

    if start_date is not None:
        query = query.where(Trade.executed_at >= start_date)

    if end_date is not None:
        query = query.where(Trade.executed_at <= end_date)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Apply pagination and ordering
    query = query.order_by(Trade.executed_at.desc()).offset(skip).limit(limit)

    result = await db.execute(query)
    trades = result.scalars().all()

    logger.info("Listed trades", count=len(trades), total=total)

    return TradeListResponse(
        trades=[TradeResponse.model_validate(trade) for trade in trades],
        total=total,
    )


@router.get(
    "/{trade_id}",
    response_model=TradeResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get trade by ID",
    description="Retrieve a specific trade by its ID.",
)
async def get_trade(
    trade_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> TradeResponse:
    """Get a specific trade by ID."""
    query = select(Trade).where(Trade.id == trade_id)
    result = await db.execute(query)
    trade = result.scalar_one_or_none()

    if trade is None:
        logger.warning("Trade not found", trade_id=str(trade_id))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trade with ID {trade_id} not found",
        )

    logger.info("Retrieved trade", trade_id=str(trade_id), symbol=trade.symbol)
    return TradeResponse.model_validate(trade)


@router.post(
    "",
    response_model=TradeResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}},
    summary="Create a new trade",
    description="Record a new trade execution for an agent.",
)
async def create_trade(
    trade_data: TradeCreate,
    db: AsyncSession = Depends(get_db),
) -> TradeResponse:
    """Create a new trade record."""
    # Verify agent exists
    agent_query = select(Agent).where(Agent.id == trade_data.agent_id)
    agent_result = await db.execute(agent_query)
    agent = agent_result.scalar_one_or_none()

    if agent is None:
        logger.warning("Agent not found for trade", agent_id=str(trade_data.agent_id))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent with ID {trade_data.agent_id} not found",
        )

    # Validate option fields
    if trade_data.is_option:
        if not trade_data.option_type or not trade_data.strike or not trade_data.expiry:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Option trades require option_type, strike, and expiry fields",
            )

    # Create trade
    trade = Trade(
        agent_id=trade_data.agent_id,
        order_id=trade_data.order_id,
        symbol=trade_data.symbol.upper(),
        side=trade_data.side.upper(),
        quantity=trade_data.quantity,
        price=trade_data.price,
        commission=trade_data.commission,
        is_option=trade_data.is_option,
        option_type=trade_data.option_type,
        strike=trade_data.strike,
        expiry=trade_data.expiry,
        executed_at=trade_data.executed_at or datetime.utcnow(),
    )

    db.add(trade)
    await db.flush()
    await db.refresh(trade)

    logger.info(
        "Created trade",
        trade_id=str(trade.id),
        agent_id=str(trade.agent_id),
        symbol=trade.symbol,
        side=trade.side,
        quantity=str(trade.quantity),
        price=str(trade.price),
    )

    return TradeResponse.model_validate(trade)
