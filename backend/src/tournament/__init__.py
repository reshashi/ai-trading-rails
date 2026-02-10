"""Evolutionary tournament engine for trading agent competitions.

This package implements a genetic-algorithm-inspired tournament system where
populations of trading agents compete across generations. Each generation:

1. Diverse strategies are generated (or evolved from survivors)
2. Agents simulate trading over a price series
3. Agents are ranked by a composite fitness score
4. The top N% survive; the rest are culled
5. Learnings are extracted and accumulated in a knowledge base
6. Survivors' strategies are crossed over, mutated, and supplemented with
   wildcard strategies for the next generation

Key classes:
    TournamentOrchestrator  -- drives the full tournament lifecycle
    StrategyGenerator       -- creates diverse / evolved strategy configs
    TournamentSelector      -- ranks agents and selects survivors
    KnowledgeBase           -- accumulates validated insights across generations

Domain models:
    TournamentConfig        -- tournament-wide settings
    GenerationResult        -- results from one generation
    KnowledgeEntry          -- a single piece of accumulated knowledge
    TournamentStatus        -- tournament lifecycle enum
    GenerationStatus        -- generation lifecycle enum
"""

from .generator import StrategyGenerator
from .historical_data import HistoricalDataManager, TimeWindows
from .knowledge import KnowledgeBase
from .models import (
    AgentBarState,
    AgentSimState,
    BarSnapshot,
    GenerationResult,
    GenerationStatus,
    KnowledgeEntry,
    SimulatedPosition,
    SimulatedTrade,
    TournamentConfig,
    TournamentStatus,
)
from .options_chain import OptionsChainSimulator, SimulatedOptionsChain, SimulatedOptionQuote
from .orchestrator import TournamentOrchestrator
from .selector import TournamentSelector

__all__ = [
    # Orchestrator
    "TournamentOrchestrator",
    # Components
    "StrategyGenerator",
    "TournamentSelector",
    "KnowledgeBase",
    "HistoricalDataManager",
    "OptionsChainSimulator",
    # Models
    "TournamentConfig",
    "TournamentStatus",
    "GenerationStatus",
    "GenerationResult",
    "KnowledgeEntry",
    "AgentSimState",
    "AgentBarState",
    "BarSnapshot",
    "SimulatedPosition",
    "SimulatedTrade",
    "SimulatedOptionsChain",
    "SimulatedOptionQuote",
    "TimeWindows",
]
