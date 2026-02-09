"""Tournament selection and culling logic.

Ranks agents by a composite fitness score, selects survivors,
and extracts structured learnings from each generation's results.
"""

import statistics
from decimal import Decimal
from typing import Any
from uuid import UUID

import structlog

from ..agents.types import PerformanceSummary
from .models import KnowledgeEntry

logger = structlog.get_logger(__name__)

# Composite score weights
WEIGHT_RETURN = 0.40
WEIGHT_SHARPE = 0.25
WEIGHT_DRAWDOWN = 0.20  # Inverted: lower drawdown => higher score
WEIGHT_WIN_RATE = 0.15


def _safe_float(val: Decimal | float | None, default: float = 0.0) -> float:
    """Convert Decimal / None to float safely."""
    if val is None:
        return default
    return float(val)


class TournamentSelector:
    """Ranks agents, culls the bottom performers, and extracts learnings."""

    def compute_composite_score(self, perf: PerformanceSummary) -> float:
        """Compute a single fitness score from a PerformanceSummary.

        Components:
        - Total return % (40 %) -- normalized by magnitude
        - Sharpe ratio   (25 %) -- risk-adjusted return
        - Max drawdown % (20 %) -- inverted so lower is better
        - Win rate       (15 %) -- consistency
        """
        total_return_pct = _safe_float(perf.total_return_pct)
        sharpe = _safe_float(perf.sharpe_ratio, 0.0)
        max_dd_pct = _safe_float(perf.max_drawdown_pct, 0.0)
        win_rate = _safe_float(perf.win_rate, 0.0)

        # Normalize return: use tanh to squash extreme returns into [-1, 1]
        import math
        return_score = math.tanh(total_return_pct / 10.0)  # 10% return -> ~0.76

        # Sharpe: already a ratio; clamp to [-3, 3] then normalize
        sharpe_score = max(-3.0, min(3.0, sharpe)) / 3.0

        # Drawdown: 0 is best (score 1), 100% is worst (score 0)
        drawdown_score = 1.0 - min(abs(max_dd_pct) / 100.0, 1.0)

        # Win rate: 0-100 mapped to 0-1
        win_rate_score = min(win_rate / 100.0, 1.0) if win_rate > 1.0 else win_rate

        composite = (
            WEIGHT_RETURN * return_score
            + WEIGHT_SHARPE * sharpe_score
            + WEIGHT_DRAWDOWN * drawdown_score
            + WEIGHT_WIN_RATE * win_rate_score
        )
        return round(composite, 6)

    def rank_agents(
        self,
        agents_with_performance: list[tuple[UUID, PerformanceSummary]],
    ) -> list[tuple[UUID, int, float]]:
        """Rank agents by composite score, best first.

        Returns
        -------
        list of (agent_id, rank, composite_score)
            rank starts at 1 (best).
        """
        scored: list[tuple[UUID, float]] = []
        for agent_id, perf in agents_with_performance:
            score = self.compute_composite_score(perf)
            scored.append((agent_id, score))

        # Sort descending by score
        scored.sort(key=lambda x: x[1], reverse=True)

        ranked: list[tuple[UUID, int, float]] = []
        for rank_index, (agent_id, score) in enumerate(scored, start=1):
            ranked.append((agent_id, rank_index, score))

        return ranked

    def select_survivors(
        self,
        ranked_agents: list[tuple[UUID, int, float]],
        survival_rate: float = 0.1,
    ) -> tuple[list[UUID], list[UUID]]:
        """Select survivors and culled agents from the ranked list.

        Always keeps at least 1 survivor regardless of the survival rate.

        Returns
        -------
        (survivor_ids, culled_ids)
        """
        if not ranked_agents:
            return [], []

        n_survivors = max(1, round(len(ranked_agents) * survival_rate))
        # Ensure we don't exceed total count
        n_survivors = min(n_survivors, len(ranked_agents))

        survivor_ids = [agent_id for agent_id, _, _ in ranked_agents[:n_survivors]]
        culled_ids = [agent_id for agent_id, _, _ in ranked_agents[n_survivors:]]

        logger.info(
            "selection_complete",
            total=len(ranked_agents),
            survivors=len(survivor_ids),
            culled=len(culled_ids),
            survival_rate=survival_rate,
            cutoff_score=ranked_agents[n_survivors - 1][2] if n_survivors > 0 else None,
        )
        return survivor_ids, culled_ids

    async def extract_learnings(
        self,
        survivor_ids: list[UUID],
        culled_ids: list[UUID],
        all_performance: dict[UUID, PerformanceSummary],
        all_configs: dict[UUID, dict[str, Any]],
    ) -> list[KnowledgeEntry]:
        """Extract structured learnings from this generation.

        Analyses:
        1. What strategies did survivors use? (positive patterns)
        2. What strategies did the worst performers use? (anti-patterns)
        3. What risk parameters correlated with survival?
        4. What entry/exit signals were most effective?
        5. What position sizing methods worked best?
        """
        learnings: list[KnowledgeEntry] = []

        if not survivor_ids or not all_performance:
            return learnings

        generation = 0
        for cfg in all_configs.values():
            g = cfg.get("generation", 0)
            if g > generation:
                generation = g

        # --- 1. Winning strategy types ---
        survivor_types = self._count_field(survivor_ids, all_configs, "strategy_type")
        culled_types = self._count_field(culled_ids, all_configs, "strategy_type")

        for stype, count in survivor_types.items():
            total_of_type = count + culled_types.get(stype, 0)
            survival_pct = count / total_of_type if total_of_type > 0 else 0.0
            if survival_pct > 0.0:
                # Collect performance stats for this type among survivors
                returns_for_type = [
                    _safe_float(all_performance[aid].total_return_pct)
                    for aid in survivor_ids
                    if aid in all_configs
                    and all_configs[aid].get("strategy_type") == stype
                    and aid in all_performance
                ]
                avg_return = statistics.mean(returns_for_type) if returns_for_type else 0.0

                # Collect effective entry signals from survivors using this strategy
                effective_entries = []
                for aid in survivor_ids:
                    cfg = all_configs.get(aid, {})
                    if cfg.get("strategy_type") == stype:
                        effective_entries.extend(cfg.get("entry_signals", []))

                learnings.append(KnowledgeEntry(
                    category="strategy",
                    insight=f"Strategy type '{stype}' had {survival_pct:.0%} survival rate with avg return {avg_return:.2f}%",
                    confidence=min(0.9, 0.4 + survival_pct * 0.5),
                    evidence={
                        "strategy_type": stype,
                        "survival_pct": round(survival_pct, 4),
                        "survivor_count": count,
                        "total_count": total_of_type,
                        "avg_return_pct": round(avg_return, 4),
                        "effective_entry_signals": effective_entries[:3],
                    },
                    source_generation=generation,
                ))

        # --- 2. Anti-patterns from worst performers ---
        worst_ids = culled_ids[-max(1, len(culled_ids) // 3):] if culled_ids else []
        worst_types = self._count_field(worst_ids, all_configs, "strategy_type")
        for stype, count in worst_types.items():
            if count >= 2 or (count >= 1 and stype not in survivor_types):
                worst_returns = [
                    _safe_float(all_performance[aid].total_return_pct)
                    for aid in worst_ids
                    if aid in all_configs
                    and all_configs[aid].get("strategy_type") == stype
                    and aid in all_performance
                ]
                avg_loss = statistics.mean(worst_returns) if worst_returns else 0.0
                learnings.append(KnowledgeEntry(
                    category="anti_pattern",
                    insight=f"Strategy type '{stype}' was over-represented in worst performers (avg return {avg_loss:.2f}%)",
                    confidence=min(0.8, 0.3 + count * 0.15),
                    evidence={
                        "strategy_type": stype,
                        "worst_count": count,
                        "avg_return_pct": round(avg_loss, 4),
                    },
                    source_generation=generation,
                ))

        # --- 3. Risk parameter insights ---
        survivor_risk = self._collect_risk_stats(survivor_ids, all_configs, all_performance)
        culled_risk = self._collect_risk_stats(culled_ids, all_configs, all_performance)

        if survivor_risk and culled_risk:
            for param in ["stop_loss_pct", "take_profit_pct", "max_position_pct"]:
                surv_vals = survivor_risk.get(param, [])
                cull_vals = culled_risk.get(param, [])
                if surv_vals and cull_vals:
                    surv_avg = statistics.mean(surv_vals)
                    cull_avg = statistics.mean(cull_vals)
                    if abs(surv_avg - cull_avg) > 0.005:
                        learnings.append(KnowledgeEntry(
                            category="risk",
                            insight=(
                                f"Survivors had avg {param}={surv_avg:.4f} vs "
                                f"culled avg={cull_avg:.4f}"
                            ),
                            confidence=0.55,
                            evidence={
                                f"optimal_{param}": round(surv_avg, 4),
                                f"suboptimal_{param}": round(cull_avg, 4),
                                "survivor_count": len(survivor_ids),
                                "culled_count": len(culled_ids),
                            },
                            source_generation=generation,
                        ))

        # --- 4. Entry signal effectiveness ---
        survivor_signals = self._count_signals(survivor_ids, all_configs, "entry_signals")
        culled_signals = self._count_signals(culled_ids, all_configs, "entry_signals")
        for sig_type, count in survivor_signals.items():
            culled_count = culled_signals.get(sig_type, 0)
            total = count + culled_count
            if total > 0:
                effectiveness = count / total
                if effectiveness > 0.5:
                    learnings.append(KnowledgeEntry(
                        category="timing",
                        insight=f"Entry signal '{sig_type}' was found in {effectiveness:.0%} of survivors vs all users",
                        confidence=min(0.8, 0.3 + effectiveness * 0.4),
                        evidence={
                            "signal_type": sig_type,
                            "survivor_usage": count,
                            "total_usage": total,
                            "effectiveness": round(effectiveness, 4),
                        },
                        source_generation=generation,
                    ))

        # --- 5. Position sizing insights ---
        survivor_sizing = self._count_field(survivor_ids, all_configs, "position_sizing.method")
        culled_sizing = self._count_field(culled_ids, all_configs, "position_sizing.method")
        for method, count in survivor_sizing.items():
            culled_count = culled_sizing.get(method, 0)
            total = count + culled_count
            if total > 0:
                effectiveness = count / total
                if effectiveness > 0.5:
                    learnings.append(KnowledgeEntry(
                        category="strategy",
                        insight=f"Position sizing method '{method}' found in {effectiveness:.0%} of survivors",
                        confidence=min(0.75, 0.3 + effectiveness * 0.35),
                        evidence={
                            "position_sizing_method": method,
                            "survivor_usage": count,
                            "total_usage": total,
                        },
                        source_generation=generation,
                    ))

        # --- 6. Time horizon effectiveness ---
        survivor_horizons = self._count_field(survivor_ids, all_configs, "time_horizon")
        for horizon, count in survivor_horizons.items():
            culled_count = self._count_field(culled_ids, all_configs, "time_horizon").get(
                horizon, 0
            )
            total = count + culled_count
            if total > 0:
                effectiveness = count / total
                if effectiveness > 0.5:
                    learnings.append(KnowledgeEntry(
                        category="timing",
                        insight=f"Time horizon '{horizon}' was effective ({effectiveness:.0%} survivor rate)",
                        confidence=min(0.75, 0.3 + effectiveness * 0.35),
                        evidence={
                            "effective_time_horizon": horizon,
                            "survivor_count": count,
                            "total_count": total,
                        },
                        source_generation=generation,
                    ))

        logger.info(
            "extracted_learnings",
            generation=generation,
            count=len(learnings),
            categories=[e.category for e in learnings],
        )
        return learnings

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _count_field(
        agent_ids: list[UUID],
        all_configs: dict[UUID, dict[str, Any]],
        field_path: str,
    ) -> dict[str, int]:
        """Count occurrences of a field value among a set of agents.

        Supports dotted paths like 'position_sizing.method'.
        """
        counts: dict[str, int] = {}
        parts = field_path.split(".")
        for aid in agent_ids:
            cfg = all_configs.get(aid, {})
            val = cfg
            for part in parts:
                if isinstance(val, dict):
                    val = val.get(part)
                else:
                    val = None
                    break
            if val is not None:
                key = str(val)
                counts[key] = counts.get(key, 0) + 1
        return counts

    @staticmethod
    def _count_signals(
        agent_ids: list[UUID],
        all_configs: dict[UUID, dict[str, Any]],
        signal_key: str,
    ) -> dict[str, int]:
        """Count entry or exit signal types among a set of agents."""
        counts: dict[str, int] = {}
        for aid in agent_ids:
            cfg = all_configs.get(aid, {})
            signals = cfg.get(signal_key, [])
            for sig in signals:
                if isinstance(sig, dict) and "type" in sig:
                    sig_type = sig["type"]
                    counts[sig_type] = counts.get(sig_type, 0) + 1
        return counts

    @staticmethod
    def _collect_risk_stats(
        agent_ids: list[UUID],
        all_configs: dict[UUID, dict[str, Any]],
        all_performance: dict[UUID, PerformanceSummary],
    ) -> dict[str, list[float]]:
        """Collect risk parameter values for a set of agents."""
        stats: dict[str, list[float]] = {}
        for aid in agent_ids:
            cfg = all_configs.get(aid, {})
            risk_rules = cfg.get("risk_rules", {})
            for param in [
                "stop_loss_pct",
                "take_profit_pct",
                "max_position_pct",
                "max_daily_loss_pct",
            ]:
                val = risk_rules.get(param)
                if val is not None and isinstance(val, (int, float)):
                    stats.setdefault(param, []).append(float(val))
        return stats
