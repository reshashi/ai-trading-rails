"""Knowledge base manager for evolutionary tournaments.

Manages accumulated knowledge across tournament generations.
Knowledge entries have confidence scores that increase when validated
across multiple generations and decrease when contradicted.
"""

from typing import Any

import structlog

from .models import GenerationResult, KnowledgeEntry

logger = structlog.get_logger(__name__)

# Similarity threshold for deduplication (Jaccard similarity on words)
_SIMILARITY_THRESHOLD = 0.6


def _word_set(text: str) -> set[str]:
    """Extract a lowercased word set from a string for similarity comparison."""
    return set(text.lower().split())


def _jaccard_similarity(a: str, b: str) -> float:
    """Compute Jaccard similarity between two strings based on word sets."""
    set_a = _word_set(a)
    set_b = _word_set(b)
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)


class KnowledgeBase:
    """Manages accumulated knowledge across tournament generations.

    Knowledge entries have confidence scores that increase when validated
    across multiple generations and decrease when contradicted.
    """

    def __init__(self) -> None:
        self._entries: list[KnowledgeEntry] = []

    @property
    def entries(self) -> list[KnowledgeEntry]:
        """Read-only access to all entries."""
        return list(self._entries)

    @property
    def size(self) -> int:
        """Number of entries in the knowledge base."""
        return len(self._entries)

    def add_entries(self, entries: list[KnowledgeEntry]) -> None:
        """Add new knowledge entries, deduplicating similar insights.

        If a new entry is sufficiently similar to an existing one
        (same category + high word overlap in insight text), the existing
        entry is updated (validated) rather than creating a duplicate.
        """
        for new_entry in entries:
            merged = False
            for existing in self._entries:
                if existing.category != new_entry.category:
                    continue
                similarity = _jaccard_similarity(existing.insight, new_entry.insight)
                if similarity >= _SIMILARITY_THRESHOLD:
                    # Merge: treat as a validation of the existing entry
                    existing.validate()
                    # Merge evidence dicts
                    for k, v in new_entry.evidence.items():
                        if k not in existing.evidence:
                            existing.evidence[k] = v
                    merged = True
                    logger.debug(
                        "knowledge_merged",
                        existing_id=str(existing.id),
                        new_insight=new_entry.insight[:60],
                        similarity=round(similarity, 3),
                    )
                    break
            if not merged:
                self._entries.append(new_entry)

        logger.info(
            "knowledge_entries_added",
            new_count=len(entries),
            total_count=len(self._entries),
        )

    def validate_against_results(
        self,
        generation_results: GenerationResult,
    ) -> None:
        """Update confidence scores based on new generation results.

        Heuristic validation rules:
        - Strategy insights: check if the strategy type of the best agent
          matches the insight's strategy type.
        - Risk insights: check if survivors used risk parameters closer
          to the recommended values.
        - Anti-patterns: validate if the flagged strategy type is again
          absent among survivors.
        - Timing insights: check if time horizons match survivors.
        """
        if not self._entries:
            return

        learnings_data = generation_results.learnings

        # Build a lookup of this generation's learnings by category
        gen_strategy_types: set[str] = set()
        gen_anti_patterns: set[str] = set()
        gen_time_horizons: set[str] = set()

        for learning_dict in learnings_data:
            category = learning_dict.get("category", "")
            evidence = learning_dict.get("evidence", {})
            if category == "strategy":
                st = evidence.get("strategy_type")
                if st:
                    gen_strategy_types.add(st)
            elif category == "anti_pattern":
                st = evidence.get("strategy_type")
                if st:
                    gen_anti_patterns.add(st)
            elif category == "timing":
                th = evidence.get("effective_time_horizon")
                if th:
                    gen_time_horizons.add(th)

        for entry in self._entries:
            if entry.category == "strategy":
                stype = entry.evidence.get("strategy_type")
                if stype and stype in gen_strategy_types:
                    entry.validate()
                elif stype and stype in gen_anti_patterns:
                    entry.invalidate()

            elif entry.category == "anti_pattern":
                bad_type = entry.evidence.get("strategy_type")
                if bad_type and bad_type in gen_anti_patterns:
                    entry.validate()
                elif bad_type and bad_type in gen_strategy_types:
                    entry.invalidate()

            elif entry.category == "timing":
                th = entry.evidence.get("effective_time_horizon")
                if th and th in gen_time_horizons:
                    entry.validate()

            elif entry.category == "risk":
                # Risk insights are harder to auto-validate, just age them slightly
                # If the generation was profitable on average, mildly validate
                if generation_results.avg_return_pct > 0:
                    entry.validate()
                else:
                    entry.invalidate()

        logger.info(
            "knowledge_validated",
            entries_count=len(self._entries),
            gen_strategy_types=list(gen_strategy_types),
            gen_anti_patterns=list(gen_anti_patterns),
        )

    def get_high_confidence_insights(
        self,
        min_confidence: float = 0.7,
    ) -> list[KnowledgeEntry]:
        """Get insights with confidence above threshold."""
        return [e for e in self._entries if e.confidence >= min_confidence]

    def get_anti_patterns(self) -> list[KnowledgeEntry]:
        """Get entries categorized as anti-patterns."""
        return [e for e in self._entries if e.category == "anti_pattern"]

    def get_by_category(self, category: str) -> list[KnowledgeEntry]:
        """Get all entries in a specific category."""
        return [e for e in self._entries if e.category == category]

    def synthesize_for_next_generation(self) -> dict[str, Any]:
        """Create a summary of knowledge for seeding next generation.

        Returns dict with:
        - proven_strategies: list of validated strategy patterns
        - anti_patterns: list of things to avoid
        - risk_insights: optimal risk parameters based on data
        - timing_insights: entry/exit timing patterns
        """
        high_conf = self.get_high_confidence_insights(min_confidence=0.6)

        proven_strategies: list[dict[str, Any]] = []
        anti_patterns: list[dict[str, Any]] = []
        risk_insights: dict[str, Any] = {}
        timing_insights: list[dict[str, Any]] = []

        for entry in high_conf:
            entry_data = {
                "insight": entry.insight,
                "confidence": entry.confidence,
                "evidence": entry.evidence,
            }

            if entry.category == "strategy":
                proven_strategies.append(entry_data)
            elif entry.category == "anti_pattern":
                anti_patterns.append(entry_data)
            elif entry.category == "risk":
                # Aggregate risk parameters: take the highest-confidence values
                for key in [
                    "optimal_stop_loss_pct",
                    "optimal_take_profit_pct",
                    "recommended_max_position_pct",
                ]:
                    val = entry.evidence.get(key)
                    if val is not None:
                        existing_conf = risk_insights.get(f"{key}_confidence", 0.0)
                        if entry.confidence > existing_conf:
                            risk_insights[key] = val
                            risk_insights[f"{key}_confidence"] = entry.confidence
            elif entry.category == "timing":
                timing_insights.append(entry_data)

        # Clean up confidence metadata from risk_insights
        clean_risk: dict[str, Any] = {
            k: v for k, v in risk_insights.items() if not k.endswith("_confidence")
        }

        return {
            "proven_strategies": proven_strategies,
            "anti_patterns": anti_patterns,
            "risk_insights": clean_risk,
            "timing_insights": timing_insights,
            "total_entries": len(self._entries),
            "high_confidence_count": len(high_conf),
        }

    def prune(self, min_confidence: float = 0.2, max_entries: int = 200) -> int:
        """Remove low-confidence entries and cap total size.

        Returns the number of entries removed.
        """
        before = len(self._entries)
        # Remove very low confidence entries
        self._entries = [e for e in self._entries if e.confidence >= min_confidence]
        # If still too many, keep the highest confidence
        if len(self._entries) > max_entries:
            self._entries.sort(key=lambda e: e.confidence, reverse=True)
            self._entries = self._entries[:max_entries]
        removed = before - len(self._entries)
        if removed > 0:
            logger.info("knowledge_pruned", removed=removed, remaining=len(self._entries))
        return removed

    def to_dict(self) -> dict[str, Any]:
        """Serialize knowledge base to dict for DB storage."""
        return {
            "entries": [entry.to_dict() for entry in self._entries],
            "version": 1,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeBase":
        """Deserialize knowledge base from DB storage."""
        kb = cls()
        entries_data = data.get("entries", [])
        for entry_dict in entries_data:
            kb._entries.append(KnowledgeEntry.from_dict(entry_dict))
        return kb
