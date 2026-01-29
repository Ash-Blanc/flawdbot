"""Pattern mining utilities for FlawdBot.

Initial, lightweight implementation focused on:
- discovering frequently recurring solutions across THOUGHTs
- delegating persistence to ai.kg.upsert_pattern

This is intentionally simple and can be evolved into richer
embedding-based clustering later.
"""
from __future__ import annotations

from typing import List, Dict, Any

from ai.kg import driver, get_all_patterns, upsert_pattern


async def discover_patterns(min_occurrences: int = 3) -> List[Dict[str, Any]]:
    """Discover or refresh high-level patterns from existing THOUGHTs.

    Currently this delegates aggregation to `get_all_patterns`, which
    groups THOUGHTs by `potential_pattern` and returns frequencies and
    example IDs. For each such aggregate we ensure there is a Pattern
    node via `upsert_pattern`.
    """
    async with driver.session() as session:
        aggregates = await session.execute_read(get_all_patterns)

        discovered: List[Dict[str, Any]] = []
        for agg in aggregates:
            if agg["frequency"] < min_occurrences:
                continue

            pattern_name = agg["pattern"]
            pattern_data = {
                "name": pattern_name,
                "description": f"Auto-discovered pattern from {agg['frequency']} THOUGHTs",
                "trigger_conditions": [],
                "common_symptoms": [],
                "successful_approaches": [],
                "failed_approaches": [],
                "occurrence_count": agg["frequency"],
                "success_rate": float(agg.get("avg_confidence", 0.5)),
                "avg_confidence": float(agg.get("avg_confidence", 0.5)),
            }

            pattern_id = await session.execute_write(upsert_pattern, pattern_data)
            discovered.append({
                "pattern_id": pattern_id,
                "name": pattern_name,
                "occurrences": agg["frequency"],
                "avg_confidence": float(agg.get("avg_confidence", 0.5)),
                "example_ids": agg.get("example_ids", []),
            })

    return discovered