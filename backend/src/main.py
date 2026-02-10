"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import agents, leaderboard, tournaments, trades
from src.config import get_settings
from src.database.connection import close_db
from src.tournament import KnowledgeBase, StrategyGenerator, TournamentOrchestrator, TournamentSelector

logger = structlog.get_logger()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan handler for startup/shutdown events."""
    # Startup
    logger.info("Starting Trading Rails API", env=settings.app_env)

    # Initialize tournament orchestrator as singleton on app state
    app.state.orchestrator = TournamentOrchestrator(
        generator=StrategyGenerator(),
        selector=TournamentSelector(),
        knowledge_base=KnowledgeBase(),
    )
    logger.info("Tournament orchestrator initialized")

    yield
    # Shutdown
    logger.info("Shutting down Trading Rails API")
    await close_db()


app = FastAPI(
    title="Trading Rails API",
    description="AI Trading Agent Infrastructure - The Rails",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict[str, str]:
    """Root endpoint."""
    return {"message": "Trading Rails API", "status": "operational"}


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}


# Include API routers
app.include_router(agents.router, prefix="/api/agents", tags=["agents"])
app.include_router(trades.router, prefix="/api/trades", tags=["trades"])
app.include_router(leaderboard.router, prefix="/api/leaderboard", tags=["leaderboard"])
app.include_router(tournaments.router, prefix="/api/tournaments", tags=["tournaments"])
