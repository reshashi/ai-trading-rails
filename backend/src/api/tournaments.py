"""Tournament API routes -- wired to TournamentOrchestrator."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status

from src.api.schemas import (
    ErrorResponse,
    GenerationResponse,
    KnowledgeEntryResponse,
    KnowledgeListResponse,
    KnowledgeSummaryResponse,
    PlaybackBar,
    PlaybackBarAgent,
    PlaybackBarCandle,
    PlaybackBarsResponse,
    PlaybackMetadataResponse,
    SuccessResponse,
    TournamentCreate,
    TournamentDetailResponse,
    TournamentLeaderboardEntry,
    TournamentLeaderboardResponse,
    TournamentListResponse,
    TournamentResponse,
    ValidateDatesRequest,
    ValidateDatesResponse,
)
from src.tournament import TournamentConfig, TournamentOrchestrator, TournamentStatus

logger = structlog.get_logger()

router = APIRouter()


# =============================================================================
# Dependency
# =============================================================================


def _get_orchestrator(request: Request) -> TournamentOrchestrator:
    """Retrieve the singleton TournamentOrchestrator from app state."""
    return request.app.state.orchestrator


def _get_tournament_or_404(orch: TournamentOrchestrator, tournament_id: UUID) -> dict:
    """Get a tournament dict from the orchestrator, raising 404 if missing."""
    try:
        return orch._tournaments[tournament_id]
    except KeyError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament with ID {tournament_id} not found",
        )


def _build_tournament_response(t: dict) -> TournamentResponse:
    """Build a TournamentResponse from an orchestrator tournament dict."""
    config: TournamentConfig = t["config"]
    return TournamentResponse(
        id=t["id"],
        name=t["name"],
        hypothesis=config.hypothesis,
        status=t["status"].value,
        config={
            "symbols": config.symbols,
            "agent_count": config.agent_count,
            "generation_duration_hours": config.generation_duration_hours,
            "initial_capital_per_agent": str(config.initial_capital_per_agent),
            "survival_rate": config.survival_rate,
            "use_real_data": config.use_real_data,
            "timeframe": config.timeframe,
        },
        current_generation_num=t["current_generation"],
        max_generations=config.max_generations,
        created_at=t["created_at"],
        updated_at=t.get("started_at") or t["created_at"],
        completed_at=t.get("completed_at"),
    )


def _build_generation_response(gen_num: int, result: Any) -> GenerationResponse:
    """Build a GenerationResponse from a GenerationResult dataclass."""
    return GenerationResponse(
        id=result.best_agent_id,  # Use best_agent_id as a stable ID
        generation_num=result.generation_num,
        status=result.status.value,
        start_time=result.data_period_start,
        end_time=result.data_period_end,
        duration_hours=int(result.duration_hours),
        agent_count=result.agents_started,
        survivors=result.agents_survived,
        best_return_pct=result.best_return_pct,
        avg_return_pct=result.avg_return_pct,
        knowledge_summary={"learnings_count": len(result.learnings)},
        data_phase=result.data_phase or None,
    )


# =============================================================================
# Background task runner
# =============================================================================


async def _run_tournament_background(orch: TournamentOrchestrator, tournament_id: UUID) -> None:
    """Run a full tournament in the background."""
    try:
        await orch.run_full_tournament(tournament_id)
        logger.info("background_tournament_complete", tournament_id=str(tournament_id))
    except Exception as exc:
        logger.error(
            "background_tournament_failed",
            tournament_id=str(tournament_id),
            error=str(exc),
        )


# =============================================================================
# CRUD Endpoints
# =============================================================================


@router.post(
    "",
    response_model=TournamentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new tournament",
)
async def create_tournament(
    tournament_data: TournamentCreate,
    request: Request,
) -> TournamentResponse:
    """Create a new evolutionary trading tournament."""
    orch = _get_orchestrator(request)

    config = TournamentConfig(
        hypothesis=tournament_data.hypothesis,
        symbols=tournament_data.symbols,
        agent_count=tournament_data.agent_count,
        generation_duration_hours=tournament_data.generation_duration_hours,
        max_generations=tournament_data.max_generations,
        initial_capital_per_agent=tournament_data.initial_capital_per_agent,
        survival_rate=tournament_data.survival_rate,
        use_real_data=tournament_data.use_real_data,
        timeframe=tournament_data.timeframe,
        asset_type=tournament_data.asset_type,
        start_date=tournament_data.start_date,
        end_date=tournament_data.end_date,
    )

    try:
        tournament_id = await orch.create_tournament(
            name=tournament_data.name,
            config=config,
        )
    except ValueError as exc:
        raise HTTPException(status_code=429, detail=str(exc))

    t = orch._tournaments[tournament_id]
    return _build_tournament_response(t)


@router.get(
    "",
    response_model=TournamentListResponse,
    summary="List tournaments",
)
async def list_tournaments(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> TournamentListResponse:
    """List all tournaments with optional filtering."""
    orch = _get_orchestrator(request)

    tournaments = list(orch._tournaments.values())

    if status_filter is not None:
        tournaments = [t for t in tournaments if t["status"].value == status_filter]

    tournaments.sort(key=lambda t: t["created_at"], reverse=True)
    total = len(tournaments)
    tournaments = tournaments[skip : skip + limit]

    return TournamentListResponse(
        tournaments=[_build_tournament_response(t) for t in tournaments],
        total=total,
    )


@router.get(
    "/{tournament_id}",
    response_model=TournamentDetailResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get tournament detail",
)
async def get_tournament(tournament_id: UUID, request: Request) -> TournamentDetailResponse:
    """Get a specific tournament with detail information."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)
    config: TournamentConfig = t["config"]

    # Build generation responses from stored results
    generations = []
    best_return_pct = None
    for gen_num in sorted(t["generation_results"].keys()):
        result = t["generation_results"][gen_num]
        generations.append(_build_generation_response(gen_num, result))
        if best_return_pct is None or result.best_return_pct > best_return_pct:
            best_return_pct = result.best_return_pct

    # Build time_windows dict if available
    time_windows = None
    tw = t.get("time_windows")
    if tw is not None:
        time_windows = tw.to_dict()

    resp = _build_tournament_response(t)
    return TournamentDetailResponse(
        id=resp.id,
        name=resp.name,
        hypothesis=resp.hypothesis,
        status=resp.status,
        config=resp.config,
        current_generation_num=resp.current_generation_num,
        max_generations=resp.max_generations,
        created_at=resp.created_at,
        updated_at=resp.updated_at,
        completed_at=resp.completed_at,
        generations=generations,
        agent_count=len(t.get("all_agent_configs", {})),
        best_return_pct=best_return_pct,
        time_windows=time_windows,
    )


@router.delete(
    "/{tournament_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Delete a tournament",
)
async def delete_tournament(tournament_id: UUID, request: Request) -> None:
    """Delete a tournament (only if pending or completed)."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    allowed = {TournamentStatus.PENDING, TournamentStatus.COMPLETED, TournamentStatus.FAILED}
    if t["status"] not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete tournament with status '{t['status'].value}'. "
            "Only pending, completed, or failed tournaments can be deleted.",
        )

    del orch._tournaments[tournament_id]
    logger.info("Deleted tournament", tournament_id=str(tournament_id))


# =============================================================================
# Control Endpoints
# =============================================================================


@router.post(
    "/{tournament_id}/start",
    response_model=TournamentResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Start a tournament",
)
async def start_tournament(
    tournament_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
) -> TournamentResponse:
    """Start a pending tournament and run it in the background."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    if t["status"] != TournamentStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot start tournament with status '{t['status'].value}'. "
            "Only pending tournaments can be started.",
        )

    await orch.start_tournament(tournament_id)

    # Run the full tournament in the background
    background_tasks.add_task(_run_tournament_background, orch, tournament_id)

    return _build_tournament_response(t)


@router.post(
    "/{tournament_id}/pause",
    response_model=TournamentResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Pause a running tournament",
)
async def pause_tournament(tournament_id: UUID, request: Request) -> TournamentResponse:
    """Pause a running tournament."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    try:
        await orch.pause_tournament(tournament_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    return _build_tournament_response(t)


@router.post(
    "/{tournament_id}/resume",
    response_model=TournamentResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Resume a paused tournament",
)
async def resume_tournament(tournament_id: UUID, request: Request) -> TournamentResponse:
    """Resume a paused tournament."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    try:
        await orch.resume_tournament(tournament_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    return _build_tournament_response(t)


@router.post(
    "/{tournament_id}/advance",
    response_model=TournamentResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Advance to next generation",
)
async def advance_tournament(tournament_id: UUID, request: Request) -> TournamentResponse:
    """Manually advance a running tournament to the next generation."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    if t["status"] != TournamentStatus.RUNNING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot advance tournament with status '{t['status'].value}'. "
            "Only running tournaments can be advanced.",
        )

    try:
        result = await orch.advance_to_next_generation(tournament_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Generation failed: {exc}",
        )

    return _build_tournament_response(t)


# =============================================================================
# Generation Endpoints
# =============================================================================


@router.get(
    "/{tournament_id}/generations",
    response_model=list[GenerationResponse],
    responses={404: {"model": ErrorResponse}},
    summary="List all generations",
)
async def list_generations(tournament_id: UUID, request: Request) -> list[GenerationResponse]:
    """List all generations for a tournament."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    results = []
    for gen_num in sorted(t["generation_results"].keys()):
        result = t["generation_results"][gen_num]
        results.append(_build_generation_response(gen_num, result))

    return results


@router.get(
    "/{tournament_id}/generations/{gen_num}",
    response_model=GenerationResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get generation detail",
)
async def get_generation(
    tournament_id: UUID, gen_num: int, request: Request
) -> GenerationResponse:
    """Get a specific generation by number."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    result = await orch.get_generation_results(tournament_id, gen_num)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation {gen_num} not found in tournament {tournament_id}",
        )

    return _build_generation_response(gen_num, result)


@router.get(
    "/{tournament_id}/generations/{gen_num}/agents",
    response_model=list[TournamentLeaderboardEntry],
    responses={404: {"model": ErrorResponse}},
    summary="Get agents for a generation",
)
async def get_generation_agents(
    tournament_id: UUID, gen_num: int, request: Request
) -> list[TournamentLeaderboardEntry]:
    """Get agents for a specific generation."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    result = await orch.get_generation_results(tournament_id, gen_num)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation {gen_num} not found in tournament {tournament_id}",
        )

    # Build leaderboard from all_performance for agents in this generation
    all_perf = t.get("all_performance", {})
    all_configs = t.get("all_agent_configs", {})

    # Collect agent IDs from this generation's result
    gen_agent_ids = list(result.survivor_ids) + list(result.culled_ids)

    entries = []
    for rank, aid in enumerate(gen_agent_ids, 1):
        perf = all_perf.get(aid)
        cfg = all_configs.get(aid, {})
        if perf is None:
            continue
        is_survivor = aid in result.survivor_ids
        entries.append(
            TournamentLeaderboardEntry(
                rank=rank,
                agent_id=aid,
                agent_name=cfg.get("strategy_type", "unknown"),
                generation_num=gen_num,
                total_return_pct=float(perf.total_return_pct),
                sharpe_ratio=float(perf.sharpe_ratio) if perf.sharpe_ratio else None,
                max_drawdown_pct=float(perf.max_drawdown_pct) if perf.max_drawdown_pct else None,
                win_rate=float(perf.win_rate) if perf.win_rate else None,
                status="survived" if is_survivor else "culled",
            )
        )

    # Sort by return descending and re-rank
    entries.sort(key=lambda e: e.total_return_pct, reverse=True)
    for i, entry in enumerate(entries):
        entry.rank = i + 1

    return entries


# =============================================================================
# Knowledge Endpoints
# =============================================================================


@router.get(
    "/{tournament_id}/knowledge",
    response_model=KnowledgeListResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get knowledge base entries",
)
async def get_knowledge(
    tournament_id: UUID,
    request: Request,
    category: Optional[str] = Query(None),
    min_confidence: Optional[float] = Query(None, ge=0, le=1),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> KnowledgeListResponse:
    """Get knowledge base entries for a tournament."""
    orch = _get_orchestrator(request)
    _get_tournament_or_404(orch, tournament_id)

    all_entries = orch.knowledge_base.entries

    if category is not None:
        all_entries = [e for e in all_entries if e.category == category]

    if min_confidence is not None:
        all_entries = [e for e in all_entries if e.confidence >= min_confidence]

    all_entries.sort(key=lambda e: e.confidence, reverse=True)
    total = len(all_entries)
    page = all_entries[skip : skip + limit]

    return KnowledgeListResponse(
        entries=[
            KnowledgeEntryResponse(
                id=e.id,
                category=e.category,
                insight=e.insight,
                confidence=e.confidence,
                evidence=e.evidence,
                validated_count=e.validated_count,
                invalidated_count=e.invalidated_count,
            )
            for e in page
        ],
        total=total,
    )


@router.get(
    "/{tournament_id}/knowledge/summary",
    response_model=KnowledgeSummaryResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get knowledge summary",
)
async def get_knowledge_summary(tournament_id: UUID, request: Request) -> KnowledgeSummaryResponse:
    """Get synthesized knowledge summary for a tournament."""
    orch = _get_orchestrator(request)
    _get_tournament_or_404(orch, tournament_id)

    summary = orch.knowledge_base.synthesize_for_next_generation()
    all_entries = orch.knowledge_base.entries

    # Calculate category counts
    categories: dict[str, int] = {}
    total_confidence = 0.0
    for entry in all_entries:
        categories[entry.category] = categories.get(entry.category, 0) + 1
        total_confidence += entry.confidence

    avg_confidence = total_confidence / len(all_entries) if all_entries else 0.0

    # Top insights by confidence
    sorted_entries = sorted(all_entries, key=lambda e: e.confidence, reverse=True)[:10]

    return KnowledgeSummaryResponse(
        tournament_id=tournament_id,
        total_entries=len(all_entries),
        categories=categories,
        top_insights=[
            KnowledgeEntryResponse(
                id=e.id,
                category=e.category,
                insight=e.insight,
                confidence=e.confidence,
                evidence=e.evidence,
                validated_count=e.validated_count,
                invalidated_count=e.invalidated_count,
            )
            for e in sorted_entries
        ],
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
)
async def get_tournament_leaderboard(
    tournament_id: UUID,
    request: Request,
    generation_num: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
) -> TournamentLeaderboardResponse:
    """Get tournament-specific leaderboard."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    all_perf = t.get("all_performance", {})
    all_configs = t.get("all_agent_configs", {})
    gen_results = t.get("generation_results", {})

    # Build a mapping of agent_id -> generation_num
    agent_gen_map: dict[UUID, int] = {}
    for gn, result in gen_results.items():
        for aid in list(result.survivor_ids) + list(result.culled_ids):
            agent_gen_map[aid] = gn

    # Build entries
    raw_entries = []
    for aid, perf in all_perf.items():
        gn = agent_gen_map.get(aid, 0)
        if generation_num is not None and gn != generation_num:
            continue
        cfg = all_configs.get(aid, {})
        raw_entries.append({
            "agent_id": aid,
            "agent_name": cfg.get("strategy_type", "unknown"),
            "generation_num": gn,
            "total_return_pct": float(perf.total_return_pct),
            "sharpe_ratio": float(perf.sharpe_ratio) if perf.sharpe_ratio else None,
            "max_drawdown_pct": float(perf.max_drawdown_pct) if perf.max_drawdown_pct else None,
            "win_rate": float(perf.win_rate) if perf.win_rate else None,
        })

    # Sort by return descending
    raw_entries.sort(key=lambda e: e["total_return_pct"], reverse=True)
    total = len(raw_entries)
    paginated = raw_entries[skip : skip + limit]

    entries = []
    for rank, e in enumerate(paginated, start=skip + 1):
        entries.append(
            TournamentLeaderboardEntry(
                rank=rank,
                agent_id=e["agent_id"],
                agent_name=e["agent_name"],
                generation_num=e["generation_num"],
                total_return_pct=e["total_return_pct"],
                sharpe_ratio=e["sharpe_ratio"],
                max_drawdown_pct=e["max_drawdown_pct"],
                win_rate=e["win_rate"],
                status="active",
            )
        )

    return TournamentLeaderboardResponse(
        entries=entries,
        total=total,
        tournament_id=tournament_id,
    )


# =============================================================================
# Date Validation Endpoint
# =============================================================================


@router.post(
    "/validate-dates",
    response_model=ValidateDatesResponse,
    summary="Validate date range for tournament",
)
async def validate_dates(body: ValidateDatesRequest) -> ValidateDatesResponse:
    """Check if sufficient data is available for the given date range."""
    from src.tournament.historical_data import HistoricalDataManager

    try:
        mgr = HistoricalDataManager()
        tw = await mgr.initialize_with_dates(
            symbols=body.symbols,
            start_date=body.start_date,
            end_date=body.end_date,
            timeframe=body.timeframe,
        )
        return ValidateDatesResponse(
            valid=True,
            available_bars=tw.training_bars,
        )
    except Exception as exc:
        return ValidateDatesResponse(
            valid=False,
            available_bars=0,
            error=str(exc),
        )


# =============================================================================
# Playback Endpoints
# =============================================================================


@router.get(
    "/{tournament_id}/playback/metadata",
    response_model=PlaybackMetadataResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get playback metadata",
)
async def get_playback_metadata(
    tournament_id: UUID,
    request: Request,
    gen: int = Query(1, ge=1, description="Generation number"),
) -> PlaybackMetadataResponse:
    """Get metadata needed to initialize playback for a generation."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)
    config: TournamentConfig = t["config"]

    bar_snapshots = t.get("bar_snapshots", {}).get(gen)
    if not bar_snapshots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No playback data for generation {gen}",
        )

    # Build agent info from configs
    all_configs = t.get("all_agent_configs", {})
    gen_result = t.get("generation_results", {}).get(gen)
    gen_agent_ids = []
    if gen_result:
        gen_agent_ids = list(gen_result.survivor_ids) + list(gen_result.culled_ids)

    agents = []
    for aid in gen_agent_ids:
        cfg = all_configs.get(aid, {})
        agents.append({
            "id": str(aid),
            "name": cfg.get("strategy_type", "unknown"),
            "strategy_type": cfg.get("strategy_type", "unknown"),
            "is_options": cfg.get("is_options", False),
        })

    start_time = bar_snapshots[0].timestamp.isoformat() if bar_snapshots else None
    end_time = bar_snapshots[-1].timestamp.isoformat() if bar_snapshots else None

    return PlaybackMetadataResponse(
        total_bars=len(bar_snapshots),
        symbols=config.symbols,
        agents=agents,
        start_time=start_time,
        end_time=end_time,
    )


@router.get(
    "/{tournament_id}/playback/bars",
    response_model=PlaybackBarsResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get playback bars",
)
async def get_playback_bars(
    tournament_id: UUID,
    request: Request,
    gen: int = Query(1, ge=1, description="Generation number"),
    start: int = Query(0, ge=0, alias="from", description="Start bar index"),
    end: int = Query(50, ge=1, alias="to", description="End bar index (exclusive)"),
) -> PlaybackBarsResponse:
    """Get a range of playback bars for streaming playback."""
    orch = _get_orchestrator(request)
    t = _get_tournament_or_404(orch, tournament_id)

    bar_snapshots = t.get("bar_snapshots", {}).get(gen)
    if not bar_snapshots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No playback data for generation {gen}",
        )

    total_bars = len(bar_snapshots)
    clamped_end = min(end, total_bars)
    selected = bar_snapshots[start:clamped_end]

    bars: list[PlaybackBar] = []
    for snap in selected:
        candles = {
            sym: PlaybackBarCandle(**ohlcv)
            for sym, ohlcv in snap.ohlcv.items()
        }
        agents = [
            PlaybackBarAgent(
                id=str(a.agent_id),
                equity=a.equity,
                cash=a.cash,
                positions_count=len(a.positions),
                trade=a.trade_this_bar,
                is_dead=a.is_dead,
                drawdown_pct=a.drawdown_pct,
            )
            for a in snap.agents
        ]
        bars.append(PlaybackBar(
            bar_index=snap.bar_index,
            timestamp=snap.timestamp.isoformat(),
            candles=candles,
            agents=agents,
        ))

    return PlaybackBarsResponse(bars=bars, total_bars=total_bars)
