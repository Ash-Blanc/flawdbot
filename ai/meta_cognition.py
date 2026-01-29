"""Meta-cognition helpers for FlawdBot.

This module provides a thin layer for recording system-wide meta-learning
observations using the MetaLearning model defined in ai.models.

The initial implementation keeps persistence simple: callers are expected
to translate these objects into graph nodes or logs as needed. This keeps
MetaLearning modeling close to the code while letting storage evolve.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Iterable

from ai.models import MetaLearning
from ai import kg


async def record_meta_learning(observation: MetaLearning) -> None:
    """Record a MetaLearning observation into the graph.

    This is intentionally lightweight: it uses a generic Neo4j node so
    the schema can evolve without frequent code changes.
    """

    async with kg.driver.session() as session:
        await session.run(
            """
            CREATE (m:MetaLearning {
                observation_id: $observation_id,
                category: $category,
                observation: $observation,
                evidence: $evidence,
                recommended_action: $recommended_action,
                implemented: $implemented,
                created_at: $created_at,
                confidence: $confidence
            })
            """,
            **asdict(
                observation,
            ),
        )


async def record_dead_end(thought_ids: Iterable[str], note: str, confidence: float = 0.5) -> MetaLearning:
    """Record that a region of the graph appears to be a dead end.

    This corresponds to the "dead_end" meta-learning category in the
    THOUGHTS.md plan.
    """
    obs = MetaLearning(
        observation_id=f"dead_end:{datetime.utcnow().isoformat()}",
        category="dead_end",
        observation=note,
        evidence=list(thought_ids),
        recommended_action="revisit associated THOUGHTs and patterns; consider new approaches",
        implemented=False,
        confidence=confidence,
    )
    await record_meta_learning(obs)
    return obs


async def record_bias_observation(note: str, evidence_thought_ids: Iterable[str] | None = None, confidence: float = 0.5) -> MetaLearning:
    """Record a potential bias in the system's advice (e.g., overfitting to one solution)."""
    obs = MetaLearning(
        observation_id=f"bias:{datetime.utcnow().isoformat()}",
        category="bias",
        observation=note,
        evidence=list(evidence_thought_ids or []),
        recommended_action="diversify solutions and re-evaluate pattern success rates",
        implemented=False,
        confidence=confidence,
    )
    await record_meta_learning(obs)
    return obs
