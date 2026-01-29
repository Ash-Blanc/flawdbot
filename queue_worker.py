import asyncio
import json
from redis.asyncio import Redis
from neo4j import AsyncSession
from ai.dspy_modules import extract_program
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

        prediction = extract_program(
            thread_title="unknown",  # fetch if possible
            recent_messages=recent,
            latest_message=payload["content"],
        )

        thought_data = {
            "thread_id": str(thread_id),
            "core_problem": prediction.core_problem,
            "sub_issues": prediction.sub_issues,
            "suggested_fixes": prediction.suggested_fixes,
            "confidence": prediction.confidence,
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