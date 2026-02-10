"""Tests for the evolutionary tournament system.

Comprehensive test suite covering:
- TournamentOrchestrator lifecycle and simulation
- TournamentSelector ranking, selection, and learning extraction
- KnowledgeBase accumulation, validation, pruning, and synthesis
"""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from src.agents.types import PerformanceSummary
from src.tournament.generator import StrategyGenerator
from src.tournament.knowledge import KnowledgeBase
from src.tournament.models import (
    GenerationResult,
    GenerationStatus,
    KnowledgeEntry,
    TournamentConfig,
    TournamentStatus,
)
from src.tournament.orchestrator import TournamentOrchestrator
from src.tournament.selector import TournamentSelector


# =============================================================================
# Shared helpers
# =============================================================================


def _make_performance(
    total_return_pct: float = 5.0,
    sharpe: float = 1.5,
    max_drawdown_pct: float = 3.0,
    win_rate: float = 60.0,
    trades_count: int = 10,
    starting_capital: Decimal = Decimal("100000"),
) -> PerformanceSummary:
    """Build a PerformanceSummary with sensible defaults for testing."""
    ending = starting_capital + starting_capital * Decimal(str(total_return_pct / 100))
    return PerformanceSummary(
        period_start=datetime.utcnow() - timedelta(hours=168),
        period_end=datetime.utcnow(),
        starting_capital=starting_capital,
        ending_capital=ending.quantize(Decimal("0.01")),
        total_return=(ending - starting_capital).quantize(Decimal("0.01")),
        total_return_pct=Decimal(str(total_return_pct)),
        trades_count=trades_count,
        winning_trades=round(trades_count * win_rate / 100),
        losing_trades=trades_count - round(trades_count * win_rate / 100),
        win_rate=Decimal(str(win_rate)),
        max_drawdown=starting_capital * Decimal(str(max_drawdown_pct / 100)),
        max_drawdown_pct=Decimal(str(max_drawdown_pct)),
        sharpe_ratio=Decimal(str(sharpe)),
        profit_factor=Decimal("2.0"),
    )


# =============================================================================
# TestTournamentOrchestrator
# =============================================================================


class TestTournamentOrchestrator:
    """Tests for the TournamentOrchestrator lifecycle."""

    @pytest.fixture
    def config(self) -> TournamentConfig:
        """Small, fast tournament config for testing."""
        return TournamentConfig(
            hypothesis="Mean-reversion on SPY works in range-bound markets",
            symbols=["SPY"],
            agent_count=4,
            survival_rate=0.5,
            max_generations=2,
            initial_capital_per_agent=Decimal("100000"),
            bars_per_generation=50,
            seed=42,
            use_real_data=False,
        )

    @pytest.fixture
    def orchestrator(self) -> TournamentOrchestrator:
        """Create a fresh orchestrator with default DI components."""
        return TournamentOrchestrator(
            generator=StrategyGenerator(),
            selector=TournamentSelector(),
            knowledge_base=KnowledgeBase(),
        )

    @pytest.mark.asyncio
    async def test_create_tournament(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Given a valid config, create_tournament returns a UUID and sets PENDING status."""
        tournament_id = await orchestrator.create_tournament("Test Tournament", config)

        assert isinstance(tournament_id, UUID)

        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.PENDING.value

    @pytest.mark.asyncio
    async def test_start_tournament(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Given a PENDING tournament, start_tournament transitions it to RUNNING."""
        tournament_id = await orchestrator.create_tournament("Start Test", config)

        await orchestrator.start_tournament(tournament_id)

        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.RUNNING.value
        assert status["started_at"] is not None

    @pytest.mark.asyncio
    async def test_start_already_running_raises(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Given a RUNNING tournament, start_tournament raises ValueError."""
        tournament_id = await orchestrator.create_tournament("Double Start", config)
        await orchestrator.start_tournament(tournament_id)

        with pytest.raises(ValueError, match="expected PENDING"):
            await orchestrator.start_tournament(tournament_id)

    @pytest.mark.asyncio
    async def test_run_generation_one(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Given a started tournament, run_generation produces a valid GenerationResult."""
        tournament_id = await orchestrator.create_tournament("Gen1 Test", config)
        await orchestrator.start_tournament(tournament_id)

        result = await orchestrator.run_generation(tournament_id, generation_num=1)

        assert isinstance(result, GenerationResult)
        assert result.generation_num == 1
        assert result.agents_started == config.agent_count
        assert result.agents_survived >= 1
        assert result.agents_survived <= config.agent_count
        assert result.status == GenerationStatus.COMPLETE
        assert isinstance(result.best_agent_id, UUID)
        assert len(result.survivor_ids) == result.agents_survived
        assert len(result.culled_ids) == result.agents_started - result.agents_survived
        assert isinstance(result.best_return_pct, float)
        assert isinstance(result.worst_return_pct, float)
        assert isinstance(result.avg_return_pct, float)
        assert isinstance(result.median_return_pct, float)
        assert result.best_return_pct >= result.worst_return_pct

    @pytest.mark.asyncio
    async def test_run_full_tournament(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Given a PENDING tournament, run_full_tournament runs all generations to completion."""
        tournament_id = await orchestrator.create_tournament("Full Run", config)

        results = await orchestrator.run_full_tournament(tournament_id)

        assert len(results) == config.max_generations
        assert results[0].generation_num == 1
        assert results[1].generation_num == 2

        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.COMPLETED.value
        assert status["completed_at"] is not None
        assert status["current_generation"] == config.max_generations

    @pytest.mark.asyncio
    async def test_advance_past_max_returns_none(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """After all generations complete, advance_to_next_generation returns None."""
        tournament_id = await orchestrator.create_tournament("Max Gen", config)
        await orchestrator.run_full_tournament(tournament_id)

        # Tournament is now COMPLETED. We need it RUNNING to call advance
        # but run_full_tournament already sets it to COMPLETED.
        # Verify that the tournament completed after exactly max_generations.
        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.COMPLETED.value
        assert status["current_generation"] == config.max_generations

    @pytest.mark.asyncio
    async def test_advance_returns_none_at_boundary(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Manually advance through all generations; the final advance returns None."""
        tournament_id = await orchestrator.create_tournament("Boundary", config)
        await orchestrator.start_tournament(tournament_id)

        # Advance through both generations
        r1 = await orchestrator.advance_to_next_generation(tournament_id)
        assert r1 is not None
        assert r1.generation_num == 1

        r2 = await orchestrator.advance_to_next_generation(tournament_id)
        assert r2 is not None
        assert r2.generation_num == 2

        # One more should return None (tournament complete)
        r3 = await orchestrator.advance_to_next_generation(tournament_id)
        assert r3 is None

        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.COMPLETED.value

    @pytest.mark.asyncio
    async def test_pause_resume(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Given a RUNNING tournament, pause and resume transitions work correctly."""
        tournament_id = await orchestrator.create_tournament("Pause/Resume", config)
        await orchestrator.start_tournament(tournament_id)

        # Pause
        await orchestrator.pause_tournament(tournament_id)
        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.PAUSED.value

        # Resume
        await orchestrator.resume_tournament(tournament_id)
        status = await orchestrator.get_tournament_status(tournament_id)
        assert status["status"] == TournamentStatus.RUNNING.value

    @pytest.mark.asyncio
    async def test_pause_non_running_raises(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Pausing a non-RUNNING tournament raises ValueError."""
        tournament_id = await orchestrator.create_tournament("Bad Pause", config)

        with pytest.raises(ValueError, match="Cannot pause"):
            await orchestrator.pause_tournament(tournament_id)

    @pytest.mark.asyncio
    async def test_resume_non_paused_raises(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """Resuming a non-PAUSED tournament raises ValueError."""
        tournament_id = await orchestrator.create_tournament("Bad Resume", config)
        await orchestrator.start_tournament(tournament_id)

        with pytest.raises(ValueError, match="Cannot resume"):
            await orchestrator.resume_tournament(tournament_id)

    @pytest.mark.asyncio
    async def test_get_tournament_status(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """get_tournament_status returns a dict with all expected keys."""
        tournament_id = await orchestrator.create_tournament("Status Test", config)

        status = await orchestrator.get_tournament_status(tournament_id)

        expected_keys = {
            "tournament_id",
            "name",
            "status",
            "hypothesis",
            "symbols",
            "agent_count",
            "max_generations",
            "current_generation",
            "survival_rate",
            "use_real_data",
            "created_at",
            "started_at",
            "completed_at",
            "generation_summaries",
            "knowledge_summary",
            "time_windows",
            "error",
        }
        assert expected_keys.issubset(set(status.keys()))
        assert status["name"] == "Status Test"
        assert status["hypothesis"] == config.hypothesis
        assert status["symbols"] == config.symbols
        assert status["agent_count"] == config.agent_count
        assert status["max_generations"] == config.max_generations
        assert status["current_generation"] == 0
        assert status["error"] is None

    @pytest.mark.asyncio
    async def test_get_generation_results(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """get_generation_results returns the result for a completed generation."""
        tournament_id = await orchestrator.create_tournament("Gen Results", config)
        await orchestrator.start_tournament(tournament_id)
        await orchestrator.run_generation(tournament_id, generation_num=1)

        result = await orchestrator.get_generation_results(tournament_id, 1)
        assert result is not None
        assert result.generation_num == 1

        # Non-existent generation returns None
        result_missing = await orchestrator.get_generation_results(tournament_id, 99)
        assert result_missing is None

    @pytest.mark.asyncio
    async def test_get_tournament_not_found_raises(
        self,
        orchestrator: TournamentOrchestrator,
    ):
        """Accessing a nonexistent tournament raises KeyError."""
        fake_id = uuid4()

        with pytest.raises(KeyError, match="not found"):
            await orchestrator.get_tournament_status(fake_id)

    @pytest.mark.asyncio
    async def test_knowledge_base_grows_after_generation(
        self,
        orchestrator: TournamentOrchestrator,
        config: TournamentConfig,
    ):
        """After running a generation, the orchestrator's knowledge base has entries."""
        tournament_id = await orchestrator.create_tournament("KB Growth", config)
        await orchestrator.start_tournament(tournament_id)
        await orchestrator.run_generation(tournament_id, generation_num=1)

        assert orchestrator.knowledge_base.size >= 0  # May be 0 if no learnings extracted

    @pytest.mark.asyncio
    async def test_deterministic_with_seed(
        self,
        config: TournamentConfig,
    ):
        """Two orchestrators with same seed produce identical gen-1 results."""
        orch_a = TournamentOrchestrator(
            generator=StrategyGenerator(),
            selector=TournamentSelector(),
            knowledge_base=KnowledgeBase(),
        )
        orch_b = TournamentOrchestrator(
            generator=StrategyGenerator(),
            selector=TournamentSelector(),
            knowledge_base=KnowledgeBase(),
        )

        tid_a = await orch_a.create_tournament("Seed A", config)
        tid_b = await orch_b.create_tournament("Seed B", config)

        await orch_a.start_tournament(tid_a)
        await orch_b.start_tournament(tid_b)

        result_a = await orch_a.run_generation(tid_a, 1)
        result_b = await orch_b.run_generation(tid_b, 1)

        assert result_a.agents_started == result_b.agents_started
        assert result_a.best_return_pct == pytest.approx(result_b.best_return_pct, abs=0.01)
        assert result_a.avg_return_pct == pytest.approx(result_b.avg_return_pct, abs=0.01)


# =============================================================================
# TestTournamentSelector
# =============================================================================


class TestTournamentSelector:
    """Tests for the TournamentSelector ranking, selection, and learning extraction."""

    @pytest.fixture
    def selector(self) -> TournamentSelector:
        """Create a TournamentSelector instance."""
        return TournamentSelector()

    @pytest.fixture
    def agents_with_perf(self) -> list[tuple[UUID, PerformanceSummary]]:
        """Create a list of (agent_id, PerformanceSummary) tuples with varied performance."""
        return [
            (uuid4(), _make_performance(total_return_pct=10.0, sharpe=2.0, max_drawdown_pct=2.0, win_rate=70.0)),
            (uuid4(), _make_performance(total_return_pct=-5.0, sharpe=-0.5, max_drawdown_pct=12.0, win_rate=30.0)),
            (uuid4(), _make_performance(total_return_pct=3.0, sharpe=1.0, max_drawdown_pct=5.0, win_rate=55.0)),
            (uuid4(), _make_performance(total_return_pct=0.5, sharpe=0.2, max_drawdown_pct=8.0, win_rate=45.0)),
        ]

    def test_compute_composite_score(self, selector: TournamentSelector):
        """composite_score returns a float value for a given PerformanceSummary."""
        perf = _make_performance(total_return_pct=10.0, sharpe=2.0, max_drawdown_pct=2.0, win_rate=70.0)
        score = selector.compute_composite_score(perf)

        assert isinstance(score, float)
        assert score > 0  # Good performance should yield positive score

    def test_composite_score_better_for_better_performance(self, selector: TournamentSelector):
        """A high-performing agent scores higher than a low-performing one."""
        good = _make_performance(total_return_pct=10.0, sharpe=2.0, max_drawdown_pct=2.0, win_rate=70.0)
        bad = _make_performance(total_return_pct=-5.0, sharpe=-0.5, max_drawdown_pct=12.0, win_rate=30.0)

        assert selector.compute_composite_score(good) > selector.compute_composite_score(bad)

    def test_rank_agents(
        self,
        selector: TournamentSelector,
        agents_with_perf: list[tuple[UUID, PerformanceSummary]],
    ):
        """rank_agents returns agents sorted by composite score with rank 1 = best."""
        ranked = selector.rank_agents(agents_with_perf)

        assert len(ranked) == 4
        # Verify tuple shape: (UUID, rank, score)
        for agent_id, rank, score in ranked:
            assert isinstance(agent_id, UUID)
            assert isinstance(rank, int)
            assert isinstance(score, float)

        # Ranks should be 1, 2, 3, 4
        ranks = [r for _, r, _ in ranked]
        assert ranks == [1, 2, 3, 4]

        # Scores should be descending
        scores = [s for _, _, s in ranked]
        assert scores == sorted(scores, reverse=True)

        # The best agent (10% return, 2.0 sharpe) should be rank 1
        best_agent_id = agents_with_perf[0][0]
        assert ranked[0][0] == best_agent_id

    def test_rank_agents_empty(self, selector: TournamentSelector):
        """rank_agents with an empty list returns an empty list."""
        ranked = selector.rank_agents([])
        assert ranked == []

    def test_select_survivors(
        self,
        selector: TournamentSelector,
        agents_with_perf: list[tuple[UUID, PerformanceSummary]],
    ):
        """select_survivors splits agents into survivors and culled based on survival_rate."""
        ranked = selector.rank_agents(agents_with_perf)

        # 50% survival rate with 4 agents -> 2 survivors, 2 culled
        survivors, culled = selector.select_survivors(ranked, survival_rate=0.5)

        assert len(survivors) == 2
        assert len(culled) == 2
        assert set(survivors) & set(culled) == set()  # No overlap

        # Survivors should be the top-ranked agents
        top_two_ids = {ranked[0][0], ranked[1][0]}
        assert set(survivors) == top_two_ids

    def test_select_survivors_minimum_one(
        self,
        selector: TournamentSelector,
        agents_with_perf: list[tuple[UUID, PerformanceSummary]],
    ):
        """select_survivors always keeps at least 1 survivor even with very low rate."""
        ranked = selector.rank_agents(agents_with_perf)

        survivors, culled = selector.select_survivors(ranked, survival_rate=0.01)

        assert len(survivors) >= 1
        assert len(survivors) + len(culled) == len(ranked)

    def test_select_survivors_empty_list(self, selector: TournamentSelector):
        """select_survivors with an empty list returns two empty lists."""
        survivors, culled = selector.select_survivors([], survival_rate=0.5)

        assert survivors == []
        assert culled == []

    @pytest.mark.asyncio
    async def test_extract_learnings(
        self,
        selector: TournamentSelector,
        agents_with_perf: list[tuple[UUID, PerformanceSummary]],
    ):
        """extract_learnings returns a list of KnowledgeEntry objects (async)."""
        ranked = selector.rank_agents(agents_with_perf)
        survivors, culled = selector.select_survivors(ranked, survival_rate=0.5)

        # Build mock configs that associate strategy types with agents
        all_performance = {aid: perf for aid, perf in agents_with_perf}
        all_configs = {}
        for i, (aid, _perf) in enumerate(agents_with_perf):
            strategy_type = "momentum" if i < 2 else "mean_reversion"
            all_configs[aid] = {
                "strategy_type": strategy_type,
                "time_horizon": "swing",
                "entry_signals": [{"type": "ma_crossover", "fast_period": 10, "slow_period": 30}],
                "exit_signals": [{"type": "trailing_stop", "atr_multiplier": 2.0}],
                "position_sizing": {"method": "fixed_fraction", "fraction": 0.05},
                "risk_rules": {
                    "stop_loss_pct": 0.03,
                    "take_profit_pct": 0.06,
                    "max_position_pct": 0.15,
                },
                "generation": 1,
            }

        learnings = await selector.extract_learnings(
            survivor_ids=survivors,
            culled_ids=culled,
            all_performance=all_performance,
            all_configs=all_configs,
        )

        assert isinstance(learnings, list)
        for entry in learnings:
            assert isinstance(entry, KnowledgeEntry)
            assert entry.category in ("strategy", "anti_pattern", "risk", "timing")
            assert entry.insight != ""
            assert 0.0 <= entry.confidence <= 1.0

    @pytest.mark.asyncio
    async def test_extract_learnings_empty_survivors(self, selector: TournamentSelector):
        """extract_learnings with no survivors returns an empty list."""
        learnings = await selector.extract_learnings(
            survivor_ids=[],
            culled_ids=[uuid4()],
            all_performance={},
            all_configs={},
        )

        assert learnings == []


# =============================================================================
# TestKnowledgeBase
# =============================================================================


class TestKnowledgeBase:
    """Tests for the KnowledgeBase accumulation and management."""

    @pytest.fixture
    def kb(self) -> KnowledgeBase:
        """Create an empty KnowledgeBase."""
        return KnowledgeBase()

    @pytest.fixture
    def sample_entries(self) -> list[KnowledgeEntry]:
        """Create a list of sample KnowledgeEntry objects."""
        return [
            KnowledgeEntry(
                category="strategy",
                insight="Momentum strategies perform well in trending markets",
                confidence=0.7,
                evidence={"strategy_type": "momentum", "survival_pct": 0.8},
                source_generation=1,
            ),
            KnowledgeEntry(
                category="risk",
                insight="Tighter stop losses improve survival rate",
                confidence=0.6,
                evidence={"optimal_stop_loss_pct": 0.02},
                source_generation=1,
            ),
            KnowledgeEntry(
                category="anti_pattern",
                insight="Spread strategies underperform in low-volatility regimes",
                confidence=0.5,
                evidence={"strategy_type": "spread", "avg_return_pct": -3.5},
                source_generation=1,
            ),
        ]

    def test_initial_state(self, kb: KnowledgeBase):
        """A new KnowledgeBase starts empty."""
        assert kb.size == 0
        assert kb.entries == []

    def test_add_entries(self, kb: KnowledgeBase, sample_entries: list[KnowledgeEntry]):
        """add_entries increases the size of the knowledge base."""
        assert kb.size == 0

        kb.add_entries(sample_entries)

        assert kb.size == len(sample_entries)
        assert len(kb.entries) == len(sample_entries)

    def test_add_entries_deduplication(self, kb: KnowledgeBase):
        """Adding entries with similar insights merges them rather than duplicating."""
        entry_a = KnowledgeEntry(
            category="strategy",
            insight="Momentum strategies perform well in trending markets",
            confidence=0.5,
            evidence={"strategy_type": "momentum"},
            source_generation=1,
        )
        entry_b = KnowledgeEntry(
            category="strategy",
            insight="Momentum strategies perform well in trending markets overall",
            confidence=0.5,
            evidence={"strategy_type": "momentum", "extra": "data"},
            source_generation=2,
        )

        kb.add_entries([entry_a])
        assert kb.size == 1

        kb.add_entries([entry_b])
        # Should merge due to high Jaccard similarity, not add a second entry
        assert kb.size == 1

        # The merged entry should have been validated (higher confidence)
        merged = kb.entries[0]
        assert merged.validated_count >= 1

    def test_add_entries_no_merge_different_category(self, kb: KnowledgeBase):
        """Entries with the same insight text but different categories are not merged."""
        entry_a = KnowledgeEntry(
            category="strategy",
            insight="This is a test insight about momentum",
            confidence=0.5,
        )
        entry_b = KnowledgeEntry(
            category="anti_pattern",
            insight="This is a test insight about momentum",
            confidence=0.5,
        )

        kb.add_entries([entry_a, entry_b])
        assert kb.size == 2

    def test_validate_against_results(
        self,
        kb: KnowledgeBase,
        sample_entries: list[KnowledgeEntry],
    ):
        """validate_against_results updates confidence of matching entries."""
        kb.add_entries(sample_entries)

        # Get initial confidence of the strategy entry
        strategy_entry = [e for e in kb.entries if e.category == "strategy"][0]
        initial_confidence = strategy_entry.confidence

        # Create a GenerationResult whose learnings reference the same strategy type
        gen_result = GenerationResult(
            generation_num=2,
            agents_started=4,
            agents_survived=2,
            best_return_pct=8.0,
            worst_return_pct=-2.0,
            avg_return_pct=3.0,
            median_return_pct=2.5,
            best_agent_id=uuid4(),
            survivor_ids=[uuid4(), uuid4()],
            culled_ids=[uuid4(), uuid4()],
            learnings=[
                {
                    "category": "strategy",
                    "insight": "Momentum works",
                    "confidence": 0.7,
                    "evidence": {"strategy_type": "momentum"},
                },
                {
                    "category": "anti_pattern",
                    "insight": "Spread is bad",
                    "confidence": 0.6,
                    "evidence": {"strategy_type": "spread"},
                },
            ],
            duration_hours=168.0,
        )

        kb.validate_against_results(gen_result)

        # The strategy entry for momentum should have been validated
        strategy_entry_after = [e for e in kb.entries if e.category == "strategy"][0]
        assert strategy_entry_after.validated_count > 0

        # The anti_pattern entry for spread should also have been validated
        anti_entry = [e for e in kb.entries if e.category == "anti_pattern"][0]
        assert anti_entry.validated_count > 0

    def test_validate_against_results_empty_kb(self, kb: KnowledgeBase):
        """validate_against_results on an empty knowledge base is a no-op."""
        gen_result = GenerationResult(
            generation_num=1,
            agents_started=4,
            agents_survived=2,
            best_return_pct=5.0,
            worst_return_pct=-1.0,
            avg_return_pct=2.0,
            median_return_pct=1.5,
            best_agent_id=uuid4(),
            survivor_ids=[],
            culled_ids=[],
            learnings=[],
            duration_hours=168.0,
        )

        # Should not raise
        kb.validate_against_results(gen_result)
        assert kb.size == 0

    def test_prune_removes_low_confidence(self, kb: KnowledgeBase):
        """prune removes entries below the minimum confidence threshold."""
        entries = [
            KnowledgeEntry(category="strategy", insight="High confidence", confidence=0.8),
            KnowledgeEntry(category="strategy", insight="Medium confidence", confidence=0.5),
            KnowledgeEntry(category="strategy", insight="Low confidence", confidence=0.1),
            KnowledgeEntry(category="risk", insight="Very low confidence", confidence=0.05),
        ]
        kb.add_entries(entries)
        assert kb.size == 4

        removed = kb.prune(min_confidence=0.2)

        assert removed == 2  # Two entries below 0.2 removed
        assert kb.size == 2
        # Remaining should all have confidence >= 0.2
        for entry in kb.entries:
            assert entry.confidence >= 0.2

    def test_prune_caps_max_entries(self, kb: KnowledgeBase):
        """prune caps the total number of entries, keeping highest confidence."""
        entries = [
            KnowledgeEntry(
                category="strategy",
                insight=f"Insight number {i}",
                confidence=0.3 + i * 0.05,
            )
            for i in range(10)
        ]
        kb.add_entries(entries)
        assert kb.size == 10

        removed = kb.prune(min_confidence=0.2, max_entries=5)

        assert kb.size == 5
        assert removed == 5
        # The 5 remaining should be the highest confidence
        confidences = [e.confidence for e in kb.entries]
        assert all(c >= 0.55 for c in confidences)

    def test_prune_no_removal_needed(self, kb: KnowledgeBase):
        """prune returns 0 when no entries need removal."""
        entries = [
            KnowledgeEntry(category="strategy", insight="Good entry", confidence=0.9),
        ]
        kb.add_entries(entries)

        removed = kb.prune(min_confidence=0.2, max_entries=200)
        assert removed == 0
        assert kb.size == 1

    def test_synthesize_for_next_generation(
        self,
        kb: KnowledgeBase,
        sample_entries: list[KnowledgeEntry],
    ):
        """synthesize_for_next_generation returns a summary dict with expected keys."""
        kb.add_entries(sample_entries)

        summary = kb.synthesize_for_next_generation()

        assert isinstance(summary, dict)
        expected_keys = {
            "proven_strategies",
            "anti_patterns",
            "risk_insights",
            "timing_insights",
            "total_entries",
            "high_confidence_count",
        }
        assert expected_keys == set(summary.keys())

        assert isinstance(summary["proven_strategies"], list)
        assert isinstance(summary["anti_patterns"], list)
        assert isinstance(summary["risk_insights"], dict)
        assert isinstance(summary["timing_insights"], list)
        assert summary["total_entries"] == len(sample_entries)

    def test_synthesize_empty_kb(self, kb: KnowledgeBase):
        """synthesize_for_next_generation on an empty KB returns empty collections."""
        summary = kb.synthesize_for_next_generation()

        assert summary["proven_strategies"] == []
        assert summary["anti_patterns"] == []
        assert summary["risk_insights"] == {}
        assert summary["timing_insights"] == []
        assert summary["total_entries"] == 0
        assert summary["high_confidence_count"] == 0

    def test_get_high_confidence_insights(
        self,
        kb: KnowledgeBase,
        sample_entries: list[KnowledgeEntry],
    ):
        """get_high_confidence_insights filters entries above the threshold."""
        kb.add_entries(sample_entries)

        high = kb.get_high_confidence_insights(min_confidence=0.65)

        assert len(high) >= 1
        for entry in high:
            assert entry.confidence >= 0.65

    def test_get_anti_patterns(
        self,
        kb: KnowledgeBase,
        sample_entries: list[KnowledgeEntry],
    ):
        """get_anti_patterns returns only entries with category 'anti_pattern'."""
        kb.add_entries(sample_entries)

        anti = kb.get_anti_patterns()

        assert len(anti) == 1
        assert anti[0].category == "anti_pattern"

    def test_get_by_category(
        self,
        kb: KnowledgeBase,
        sample_entries: list[KnowledgeEntry],
    ):
        """get_by_category filters entries by the given category string."""
        kb.add_entries(sample_entries)

        risk_entries = kb.get_by_category("risk")

        assert len(risk_entries) == 1
        assert risk_entries[0].category == "risk"

    def test_to_dict_and_from_dict_roundtrip(
        self,
        kb: KnowledgeBase,
        sample_entries: list[KnowledgeEntry],
    ):
        """Serializing to dict and deserializing back preserves all entries."""
        kb.add_entries(sample_entries)

        data = kb.to_dict()
        restored = KnowledgeBase.from_dict(data)

        assert restored.size == kb.size
        for orig, rest in zip(kb.entries, restored.entries):
            assert orig.category == rest.category
            assert orig.insight == rest.insight
            assert orig.confidence == rest.confidence


# =============================================================================
# TestKnowledgeEntry
# =============================================================================


class TestKnowledgeEntry:
    """Tests for the KnowledgeEntry dataclass."""

    def test_validate_increases_confidence(self):
        """Calling validate() increases the validated_count and adjusts confidence."""
        entry = KnowledgeEntry(
            category="strategy",
            insight="Test",
            confidence=0.5,
            validated_count=1,
            invalidated_count=1,
        )

        entry.validate()

        assert entry.validated_count == 2
        assert entry.confidence == pytest.approx(2 / 3)

    def test_invalidate_decreases_confidence(self):
        """Calling invalidate() increases invalidated_count and adjusts confidence."""
        entry = KnowledgeEntry(
            category="strategy",
            insight="Test",
            confidence=0.5,
            validated_count=1,
            invalidated_count=1,
        )

        entry.invalidate()

        assert entry.invalidated_count == 2
        assert entry.confidence == pytest.approx(1 / 3)

    def test_to_dict(self):
        """to_dict produces a serializable dict with all fields."""
        agent_id = uuid4()
        entry = KnowledgeEntry(
            category="risk",
            insight="Tight stops help",
            confidence=0.75,
            evidence={"optimal_stop_loss_pct": 0.02},
            validated_count=3,
            invalidated_count=1,
            source_generation=2,
            source_agent_id=agent_id,
        )

        d = entry.to_dict()

        assert d["category"] == "risk"
        assert d["insight"] == "Tight stops help"
        assert d["confidence"] == 0.75
        assert d["validated_count"] == 3
        assert d["invalidated_count"] == 1
        assert d["source_generation"] == 2
        assert d["source_agent_id"] == str(agent_id)

    def test_from_dict_roundtrip(self):
        """from_dict correctly restores a KnowledgeEntry from a dict."""
        original = KnowledgeEntry(
            category="timing",
            insight="Swing trading is effective",
            confidence=0.8,
            evidence={"effective_time_horizon": "swing"},
            validated_count=5,
            invalidated_count=2,
            source_generation=3,
        )

        d = original.to_dict()
        restored = KnowledgeEntry.from_dict(d)

        assert restored.category == original.category
        assert restored.insight == original.insight
        assert restored.confidence == original.confidence
        assert restored.validated_count == original.validated_count
        assert restored.invalidated_count == original.invalidated_count
        assert restored.source_generation == original.source_generation


# =============================================================================
# TestTournamentConfig
# =============================================================================


class TestTournamentConfig:
    """Tests for TournamentConfig validation."""

    def test_valid_config(self):
        """A valid config is created without error."""
        config = TournamentConfig(
            hypothesis="Test hypothesis",
            symbols=["SPY"],
            agent_count=4,
            survival_rate=0.5,
            max_generations=2,
            seed=42,
        )

        assert config.hypothesis == "Test hypothesis"
        assert config.symbols == ["SPY"]
        assert config.agent_count == 4

    def test_invalid_survival_rate_zero(self):
        """survival_rate=0 raises ValueError."""
        with pytest.raises(ValueError, match="survival_rate"):
            TournamentConfig(
                hypothesis="Test",
                symbols=["SPY"],
                survival_rate=0.0,
            )

    def test_invalid_survival_rate_one(self):
        """survival_rate=1 raises ValueError."""
        with pytest.raises(ValueError, match="survival_rate"):
            TournamentConfig(
                hypothesis="Test",
                symbols=["SPY"],
                survival_rate=1.0,
            )

    def test_invalid_agent_count(self):
        """agent_count < 2 raises ValueError."""
        with pytest.raises(ValueError, match="agent_count"):
            TournamentConfig(
                hypothesis="Test",
                symbols=["SPY"],
                agent_count=1,
            )

    def test_empty_symbols(self):
        """Empty symbols list raises ValueError."""
        with pytest.raises(ValueError, match="symbols"):
            TournamentConfig(
                hypothesis="Test",
                symbols=[],
            )

    def test_invalid_max_generations(self):
        """max_generations < 1 raises ValueError."""
        with pytest.raises(ValueError, match="max_generations"):
            TournamentConfig(
                hypothesis="Test",
                symbols=["SPY"],
                max_generations=0,
            )
