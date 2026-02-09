"""Tournament API routes."""

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, HTTPException, Query, status

from src.api.schemas import (
    ErrorResponse,
    GenerationResponse,
    KnowledgeEntryResponse,
    KnowledgeListResponse,
    KnowledgeSummaryResponse,
    SuccessResponse,
    TournamentCreate,
    TournamentDetailResponse,
    TournamentLeaderboardEntry,
    TournamentLeaderboardResponse,
    TournamentListResponse,
    TournamentResponse,
)

logger = structlog.get_logger()

router = APIRouter()

# =============================================================================
# In-memory storage for tournament state
# =============================================================================

MAX_TOURNAMENTS = 100

_tournaments: dict[UUID, dict] = {}
_generations: dict[UUID, list[dict]] = {}
_knowledge: dict[UUID, list[dict]] = {}
_tournament_agents: dict[UUID, list[dict]] = {}


# =============================================================================
# Helper functions
# =============================================================================


def _get_tournament_or_404(tournament_id: UUID) -> dict:
    """Retrieve a tournament from in-memory store or raise 404."""
    tournament = _tournaments.get(tournament_id)
    if tournament is None:
        logger.warning("Tournament not found", tournament_id=str(tournament_id))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament with ID {tournament_id} not found",
        )
    return tournament


def _build_tournament_response(tournament: dict) -> TournamentResponse:
    """Build a TournamentResponse from in-memory tournament dict."""
    return TournamentResponse(
        id=tournament["id"],
        name=tournament["name"],
        hypothesis=tournament["hypothesis"],
        status=tournament["status"],
        config=tournament["config"],
        current_generation_num=tournament["current_generation_num"],
        max_generations=tournament["max_generations"],
        created_at=tournament["created_at"],
        updated_at=tournament["updated_at"],
        completed_at=tournament.get("completed_at"),
    )


def _build_generation_response(generation: dict) -> GenerationResponse:
    """Build a GenerationResponse from in-memory generation dict."""
    return GenerationResponse(
        id=generation["id"],
        generation_num=generation["generation_num"],
        status=generation["status"],
        start_time=generation.get("start_time"),
        end_time=generation.get("end_time"),
        duration_hours=generation["duration_hours"],
        agent_count=generation["agent_count"],
        survivors=generation["survivors"],
        best_return_pct=generation.get("best_return_pct"),
        avg_return_pct=generation.get("avg_return_pct"),
        knowledge_summary=generation.get("knowledge_summary"),
    )


def _build_knowledge_response(entry: dict) -> KnowledgeEntryResponse:
    """Build a KnowledgeEntryResponse from in-memory knowledge dict."""
    return KnowledgeEntryResponse(
        id=entry["id"],
        category=entry["category"],
        insight=entry["insight"],
        confidence=entry["confidence"],
        evidence=entry.get("evidence"),
        validated_count=entry["validated_count"],
        invalidated_count=entry["invalidated_count"],
    )


# =============================================================================
# CRUD Endpoints
# =============================================================================


@router.post(
    "",
    response_model=TournamentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new tournament",
    description="Create a new evolutionary trading tournament with the specified configuration.",
)
async def create_tournament(tournament_data: TournamentCreate) -> TournamentResponse:
    """Create a new evolutionary trading tournament."""
    if len(_tournaments) >= MAX_TOURNAMENTS:
        raise HTTPException(
            status_code=429,
            detail="Maximum tournament limit reached",
        )
    now = datetime.utcnow()
    tournament_id = uuid4()

    config = {
        "symbols": tournament_data.symbols,
        "agent_count": tournament_data.agent_count,
        "generation_duration_hours": tournament_data.generation_duration_hours,
        "initial_capital_per_agent": str(tournament_data.initial_capital_per_agent),
        "survival_rate": tournament_data.survival_rate,
        "use_real_data": tournament_data.use_real_data,
        "timeframe": tournament_data.timeframe,
    }

    tournament = {
        "id": tournament_id,
        "name": tournament_data.name,
        "hypothesis": tournament_data.hypothesis,
        "status": "pending",
        "config": config,
        "current_generation_num": 0,
        "max_generations": tournament_data.max_generations,
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
    }

    _tournaments[tournament_id] = tournament
    _generations[tournament_id] = []
    _knowledge[tournament_id] = []
    _tournament_agents[tournament_id] = []

    logger.info(
        "Created tournament",
        tournament_id=str(tournament_id),
        name=tournament_data.name,
        max_generations=tournament_data.max_generations,
        agent_count=tournament_data.agent_count,
    )

    return _build_tournament_response(tournament)


@router.get(
    "",
    response_model=TournamentListResponse,
    summary="List tournaments",
    description="Retrieve a paginated list of tournaments with optional status filtering.",
)
async def list_tournaments(
    status_filter: Optional[str] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> TournamentListResponse:
    """List all tournaments with optional filtering."""
    tournaments = list(_tournaments.values())

    if status_filter is not None:
        tournaments = [t for t in tournaments if t["status"] == status_filter]

    # Sort by creation time descending
    tournaments.sort(key=lambda t: t["created_at"], reverse=True)

    total = len(tournaments)
    tournaments = tournaments[skip : skip + limit]

    logger.info("Listed tournaments", count=len(tournaments), total=total)

    return TournamentListResponse(
        tournaments=[_build_tournament_response(t) for t in tournaments],
        total=total,
    )


@router.get(
    "/{tournament_id}",
    response_model=TournamentDetailResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get tournament detail",
    description="Retrieve a specific tournament by its ID, including generation info.",
)
async def get_tournament(tournament_id: UUID) -> TournamentDetailResponse:
    """Get a specific tournament with detail information."""
    tournament = _get_tournament_or_404(tournament_id)

    generations = _generations.get(tournament_id, [])
    agents = _tournament_agents.get(tournament_id, [])

    # Calculate best return across all generations
    best_return_pct = None
    for gen in generations:
        if gen.get("best_return_pct") is not None:
            if best_return_pct is None or gen["best_return_pct"] > best_return_pct:
                best_return_pct = gen["best_return_pct"]

    logger.info("Retrieved tournament detail", tournament_id=str(tournament_id))

    return TournamentDetailResponse(
        id=tournament["id"],
        name=tournament["name"],
        hypothesis=tournament["hypothesis"],
        status=tournament["status"],
        config=tournament["config"],
        current_generation_num=tournament["current_generation_num"],
        max_generations=tournament["max_generations"],
        created_at=tournament["created_at"],
        updated_at=tournament["updated_at"],
        completed_at=tournament.get("completed_at"),
        generations=[_build_generation_response(g) for g in generations],
        agent_count=len(agents),
        best_return_pct=best_return_pct,
        time_windows=tournament.get("time_windows"),
    )


@router.delete(
    "/{tournament_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Delete a tournament",
    description="Delete a tournament. Only allowed if status is pending or completed.",
)
async def delete_tournament(tournament_id: UUID) -> None:
    """Delete a tournament (only if pending or completed)."""
    tournament = _get_tournament_or_404(tournament_id)

    if tournament["status"] not in ("pending", "completed", "failed"):
        logger.warning(
            "Cannot delete active tournament",
            tournament_id=str(tournament_id),
            status=tournament["status"],
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete tournament with status '{tournament['status']}'. "
            "Only pending, completed, or failed tournaments can be deleted.",
        )

    del _tournaments[tournament_id]
    _generations.pop(tournament_id, None)
    _knowledge.pop(tournament_id, None)
    _tournament_agents.pop(tournament_id, None)

    logger.info("Deleted tournament", tournament_id=str(tournament_id))


# =============================================================================
# Control Endpoints
# =============================================================================


@router.post(
    "/{tournament_id}/start",
    response_model=TournamentResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Start a tournament",
    description="Start a pending tournament, kicking off generation 1.",
)
async def start_tournament(tournament_id: UUID) -> TournamentResponse:
    """Start a pending tournament."""
    tournament = _get_tournament_or_404(tournament_id)

    if tournament["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot start tournament with status '{tournament['status']}'. "
            "Only pending tournaments can be started.",
        )

    now = datetime.utcnow()
    tournament["status"] = "running"
    tournament["current_generation_num"] = 1
    tournament["updated_at"] = now

    # Create generation 1
    config = tournament["config"]
    generation = {
        "id": uuid4(),
        "tournament_id": tournament_id,
        "generation_num": 1,
        "status": "spawning",
        "start_time": now,
        "end_time": None,
        "duration_hours": config["generation_duration_hours"],
        "agent_count": config["agent_count"],
        "survivors": 0,
        "best_return_pct": None,
        "avg_return_pct": None,
        "knowledge_summary": None,
        "created_at": now,
    }

    _generations[tournament_id].append(generation)

    logger.info(
        "Started tournament",
        tournament_id=str(tournament_id),
        generation_num=1,
        agent_count=config["agent_count"],
    )

    return _build_tournament_response(tournament)


@router.post(
    "/{tournament_id}/pause",
    response_model=TournamentResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Pause a running tournament",
    description="Pause a currently running tournament.",
)
async def pause_tournament(tournament_id: UUID) -> TournamentResponse:
    """Pause a running tournament."""
    tournament = _get_tournament_or_404(tournament_id)

    if tournament["status"] != "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot pause tournament with status '{tournament['status']}'. "
            "Only running tournaments can be paused.",
        )

    tournament["status"] = "paused"
    tournament["updated_at"] = datetime.utcnow()

    logger.info("Paused tournament", tournament_id=str(tournament_id))

    return _build_tournament_response(tournament)


@router.post(
    "/{tournament_id}/resume",
    response_model=TournamentResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Resume a paused tournament",
    description="Resume a previously paused tournament.",
)
async def resume_tournament(tournament_id: UUID) -> TournamentResponse:
    """Resume a paused tournament."""
    tournament = _get_tournament_or_404(tournament_id)

    if tournament["status"] != "paused":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot resume tournament with status '{tournament['status']}'. "
            "Only paused tournaments can be resumed.",
        )

    tournament["status"] = "running"
    tournament["updated_at"] = datetime.utcnow()

    logger.info("Resumed tournament", tournament_id=str(tournament_id))

    return _build_tournament_response(tournament)


@router.post(
    "/{tournament_id}/advance",
    response_model=TournamentResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Advance to next generation",
    description="Manually advance a running tournament to the next generation.",
)
async def advance_tournament(tournament_id: UUID) -> TournamentResponse:
    """Manually advance a running tournament to the next generation."""
    tournament = _get_tournament_or_404(tournament_id)

    if tournament["status"] != "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot advance tournament with status '{tournament['status']}'. "
            "Only running tournaments can be advanced.",
        )

    current_gen = tournament["current_generation_num"]
    max_gen = tournament["max_generations"]

    if current_gen >= max_gen:
        # Tournament is complete
        now = datetime.utcnow()
        tournament["status"] = "completed"
        tournament["completed_at"] = now
        tournament["updated_at"] = now

        # Mark current generation as complete
        generations = _generations.get(tournament_id, [])
        for gen in generations:
            if gen["generation_num"] == current_gen and gen["status"] != "complete":
                gen["status"] = "complete"
                gen["end_time"] = now

        logger.info(
            "Tournament completed",
            tournament_id=str(tournament_id),
            final_generation=current_gen,
        )

        return _build_tournament_response(tournament)

    now = datetime.utcnow()

    # Mark current generation as complete
    generations = _generations.get(tournament_id, [])
    for gen in generations:
        if gen["generation_num"] == current_gen and gen["status"] != "complete":
            gen["status"] = "complete"
            gen["end_time"] = now

    # Advance to next generation
    next_gen = current_gen + 1
    tournament["current_generation_num"] = next_gen
    tournament["updated_at"] = now

    config = tournament["config"]
    survival_rate = config.get("survival_rate", 0.1)
    agent_count = config["agent_count"]
    survivors = max(1, int(agent_count * survival_rate))

    # Create next generation
    generation = {
        "id": uuid4(),
        "tournament_id": tournament_id,
        "generation_num": next_gen,
        "status": "spawning",
        "start_time": now,
        "end_time": None,
        "duration_hours": config["generation_duration_hours"],
        "agent_count": agent_count,
        "survivors": 0,
        "best_return_pct": None,
        "avg_return_pct": None,
        "knowledge_summary": None,
        "created_at": now,
    }

    # Update previous generation survivors count
    for gen in generations:
        if gen["generation_num"] == current_gen:
            gen["survivors"] = survivors

    _generations[tournament_id].append(generation)

    logger.info(
        "Advanced tournament to next generation",
        tournament_id=str(tournament_id),
        generation_num=next_gen,
        previous_survivors=survivors,
    )

    return _build_tournament_response(tournament)


# =============================================================================
# Generation Endpoints
# =============================================================================


@router.get(
    "/{tournament_id}/generations",
    response_model=list[GenerationResponse],
    responses={404: {"model": ErrorResponse}},
    summary="List all generations",
    description="Retrieve all generations for a specific tournament.",
)
async def list_generations(tournament_id: UUID) -> list[GenerationResponse]:
    """List all generations for a tournament."""
    _get_tournament_or_404(tournament_id)

    generations = _generations.get(tournament_id, [])
    generations_sorted = sorted(generations, key=lambda g: g["generation_num"])

    logger.info(
        "Listed generations",
        tournament_id=str(tournament_id),
        count=len(generations_sorted),
    )

    return [_build_generation_response(g) for g in generations_sorted]


@router.get(
    "/{tournament_id}/generations/{gen_num}",
    response_model=GenerationResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get generation detail",
    description="Retrieve a specific generation by its number within a tournament.",
)
async def get_generation(tournament_id: UUID, gen_num: int) -> GenerationResponse:
    """Get a specific generation by number."""
    _get_tournament_or_404(tournament_id)

    generations = _generations.get(tournament_id, [])
    generation = next((g for g in generations if g["generation_num"] == gen_num), None)

    if generation is None:
        logger.warning(
            "Generation not found",
            tournament_id=str(tournament_id),
            generation_num=gen_num,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation {gen_num} not found in tournament {tournament_id}",
        )

    logger.info(
        "Retrieved generation",
        tournament_id=str(tournament_id),
        generation_num=gen_num,
    )

    return _build_generation_response(generation)


@router.get(
    "/{tournament_id}/generations/{gen_num}/agents",
    response_model=list[TournamentLeaderboardEntry],
    responses={404: {"model": ErrorResponse}},
    summary="Get agents for a generation",
    description="Retrieve all agents participating in a specific generation.",
)
async def get_generation_agents(
    tournament_id: UUID, gen_num: int
) -> list[TournamentLeaderboardEntry]:
    """Get agents for a specific generation."""
    _get_tournament_or_404(tournament_id)

    # Verify generation exists
    generations = _generations.get(tournament_id, [])
    generation = next((g for g in generations if g["generation_num"] == gen_num), None)

    if generation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation {gen_num} not found in tournament {tournament_id}",
        )

    # Filter agents for this generation
    agents = _tournament_agents.get(tournament_id, [])
    gen_agents = [a for a in agents if a.get("generation_num") == gen_num]

    # Sort by return descending and assign ranks
    gen_agents.sort(key=lambda a: a.get("total_return_pct", 0), reverse=True)

    entries = []
    for rank, agent in enumerate(gen_agents, 1):
        entries.append(
            TournamentLeaderboardEntry(
                rank=rank,
                agent_id=agent["agent_id"],
                agent_name=agent["agent_name"],
                generation_num=gen_num,
                total_return_pct=agent.get("total_return_pct", 0.0),
                sharpe_ratio=agent.get("sharpe_ratio"),
                max_drawdown_pct=agent.get("max_drawdown_pct"),
                win_rate=agent.get("win_rate"),
                status=agent.get("status", "active"),
            )
        )

    logger.info(
        "Retrieved generation agents",
        tournament_id=str(tournament_id),
        generation_num=gen_num,
        count=len(entries),
    )

    return entries


# =============================================================================
# Knowledge Endpoints
# =============================================================================


@router.get(
    "/{tournament_id}/knowledge",
    response_model=KnowledgeListResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get knowledge base entries",
    description="Retrieve knowledge base entries for a tournament with optional filtering.",
)
async def get_knowledge(
    tournament_id: UUID,
    category: Optional[str] = Query(None, description="Filter by category"),
    min_confidence: Optional[float] = Query(None, ge=0, le=1, description="Minimum confidence"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> KnowledgeListResponse:
    """Get knowledge base entries for a tournament."""
    _get_tournament_or_404(tournament_id)

    entries = _knowledge.get(tournament_id, [])

    if category is not None:
        entries = [e for e in entries if e["category"] == category]

    if min_confidence is not None:
        entries = [e for e in entries if e["confidence"] >= min_confidence]

    # Sort by confidence descending
    entries.sort(key=lambda e: e["confidence"], reverse=True)

    total = len(entries)
    entries = entries[skip : skip + limit]

    logger.info(
        "Retrieved knowledge entries",
        tournament_id=str(tournament_id),
        count=len(entries),
        total=total,
    )

    return KnowledgeListResponse(
        entries=[_build_knowledge_response(e) for e in entries],
        total=total,
    )


@router.get(
    "/{tournament_id}/knowledge/summary",
    response_model=KnowledgeSummaryResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get knowledge summary",
    description="Get a synthesized summary of all knowledge entries for a tournament.",
)
async def get_knowledge_summary(tournament_id: UUID) -> KnowledgeSummaryResponse:
    """Get synthesized knowledge summary for a tournament."""
    _get_tournament_or_404(tournament_id)

    entries = _knowledge.get(tournament_id, [])

    # Calculate category counts
    categories: dict[str, int] = {}
    total_confidence = 0.0

    for entry in entries:
        cat = entry["category"]
        categories[cat] = categories.get(cat, 0) + 1
        total_confidence += entry["confidence"]

    # Get top insights (highest confidence)
    sorted_entries = sorted(entries, key=lambda e: e["confidence"], reverse=True)
    top_entries = sorted_entries[:10]

    avg_confidence = total_confidence / len(entries) if entries else 0.0

    logger.info(
        "Retrieved knowledge summary",
        tournament_id=str(tournament_id),
        total_entries=len(entries),
        categories=categories,
    )

    return KnowledgeSummaryResponse(
        tournament_id=tournament_id,
        total_entries=len(entries),
        categories=categories,
        top_insights=[_build_knowledge_response(e) for e in top_entries],
        avg_confidence=round(avg_confidence, 4),
    )


# =============================================================================
# Leaderboard Endpoint
# =============================================================================


@router.get(
    "/{tournament_id}/leaderboard",
    response_model=TournamentLeaderboardResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Tournament leaderboard",
    description="Get the leaderboard for a specific tournament across all generations.",
)
async def get_tournament_leaderboard(
    tournament_id: UUID,
    generation_num: Optional[int] = Query(None, description="Filter by generation number"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
) -> TournamentLeaderboardResponse:
    """Get tournament-specific leaderboard."""
    _get_tournament_or_404(tournament_id)

    agents = _tournament_agents.get(tournament_id, [])

    if generation_num is not None:
        agents = [a for a in agents if a.get("generation_num") == generation_num]

    # Sort by return descending
    agents.sort(key=lambda a: a.get("total_return_pct", 0), reverse=True)

    total = len(agents)
    paginated = agents[skip : skip + limit]

    entries = []
    for rank, agent in enumerate(paginated, start=skip + 1):
        entries.append(
            TournamentLeaderboardEntry(
                rank=rank,
                agent_id=agent["agent_id"],
                agent_name=agent["agent_name"],
                generation_num=agent.get("generation_num", 0),
                total_return_pct=agent.get("total_return_pct", 0.0),
                sharpe_ratio=agent.get("sharpe_ratio"),
                max_drawdown_pct=agent.get("max_drawdown_pct"),
                win_rate=agent.get("win_rate"),
                status=agent.get("status", "active"),
            )
        )

    logger.info(
        "Retrieved tournament leaderboard",
        tournament_id=str(tournament_id),
        total=total,
        returned=len(entries),
    )

    return TournamentLeaderboardResponse(
        entries=entries,
        total=total,
        tournament_id=tournament_id,
    )
