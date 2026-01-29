import asyncio
import json
from redis.asyncio import Redis
from neo4j import AsyncSession
from ai.dspy_modules import get_extractor, safe_predict
from ai.kg import driver, upsert_thought
from config import settings
import discord.utils


async def process_queue():
    redis = Redis.from_url(settings.redis_url)

    while True:
        raw = await redis.blpop("flawdbot:incoming", timeout=15)
        if raw is None:
            continue

        _, payload_bytes = raw
        payload = json.loads(payload_bytes)

        thread_id = payload["thread_id"]

        # In real version: fetch thread context via bot reference or HTTP API
        # For simplicity: assume we only have latest message
        recent = "..."  # placeholder – improve later

        extractor = get_extractor()
        prediction = safe_predict(
            extractor,
            thread_title="unknown",  # TODO: fetch real thread title if available
            recent_messages=recent,
            latest_message=payload["content"],
        )

        thought_data = {
            "thread_id": str(thread_id),
            "core_problem": prediction.core_problem,
            "sub_issues": prediction.sub_issues,
            "attempted_solutions": getattr(prediction, "attempted_solutions", []),
            "community_responses": getattr(prediction, "community_responses", []),
            "suggested_fixes": prediction.suggested_fixes,
            "contradictions": getattr(prediction, "contradictions", []),
            "confidence": prediction.confidence,
            "needs_clarification": getattr(prediction, "needs_clarification", False),
            "uncertainty_areas": getattr(prediction, "uncertainty_areas", []),
            "potential_pattern": getattr(prediction, "potential_pattern", "new"),
            "related_patterns": getattr(prediction, "related_patterns", []),
        }

        async with driver.session() as session:  # type: AsyncSession
            await session.execute_write(upsert_thought, thought_data)

        # Optional: send reply if confidence high
        # (needs bot reference passed or webhook)
        # reply = f"Analyzed: {prediction.core_problem} (conf: {prediction.confidence:.0%})"
        # if prediction.needs_clarification:
        #     reply += "\nNeed more info..."

        print(f"Processed thread {thread_id} • {prediction.core_problem}")


async def main_worker():
    await process_queue()


if __name__ == "__main__":
    asyncio.run(main_worker())