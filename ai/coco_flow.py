"""CocoIndex flow for incremental forum post processing."""
from cocoindex import flow_def, sources, collectors, FlowBuilder
from ai.dspy_modules import get_extractor, safe_predict
from ai.kg import driver, upsert_thought
from config import settings
import logging
import asyncio

logger = logging.getLogger(__name__)


@flow_def(name="forum_to_knowledge_graph")
def build_forum_flow(flow_builder: FlowBuilder):
    """
    Build CocoIndex flow for processing Discord forum posts.

    This flow:
    1. Ingests new posts from Discord
    2. Extracts structured thoughts using DSPy
    3. Stores in Neo4j knowledge graph
    4. Updates patterns and relationships
    """

    # Source: Discord forum posts (webhook or polling)
    posts = flow_builder.add_source(
        sources.DiscordSource(
            channel_id=str(settings.forum_channel_id),
            webhook_url=settings.discord_webhook_url,
        )
    )

    # Process each post incrementally
    with posts.row() as post:
        # Extract structured thought using optimized DSPy module
        extractor = get_extractor()

        # Prepare inputs for DSPy extraction
        thought = safe_predict(
            extractor,
            thread_title=post["title"],
            recent_messages=post["recent_messages"],
            latest_message=post["content"],
        )

        # Prepare data for Neo4j
        thought_data = {
            "thread_id": post["thread_id"],
            "core_problem": thought.core_problem,
            "sub_issues": thought.sub_issues,
            "attempted_solutions": thought.attempted_solutions,
            "community_responses": thought.community_responses,
            "suggested_fixes": thought.suggested_fixes,
            "contradictions": thought.contradictions,
            "confidence": thought.confidence,
            "needs_clarification": thought.needs_clarification,
            "uncertainty_areas": getattr(thought, "uncertainty_areas", []),
            "potential_pattern": thought.potential_pattern,
            "related_patterns": thought.related_patterns,
            "meta_observations": getattr(thought, "meta_observations", []),
            "thinking_modes_used": getattr(thought, "thinking_modes_used", []),
            "evolution_notes": getattr(thought, "evolution_notes", ""),
            "author": post["author"],
            "timestamp": post["created_at"],
        }

        # Store in Neo4j graph
        async def store_thought():
            async with driver.session() as session:
                await session.execute_write(upsert_thought, thought_data)

        # Execute storage asynchronously
        asyncio.create_task(store_thought())

        # Collect for downstream processing
        post["thought"] = thought_data
        post["extracted_at"] = asyncio.get_event_loop().time()

    # Output: Processed thoughts ready for analysis
    return posts


async def process_single_post(post_data: dict):
    """
    Process a single forum post (for webhook-based ingestion).

    Args:
        post_data: Dict with keys: thread_id, title, content, author, created_at, recent_messages
    """
    extractor = get_extractor()

    # Extract structured thought
    thought = safe_predict(
        extractor,
        thread_title=post_data.get("title", ""),
        recent_messages=post_data.get("recent_messages", ""),
        latest_message=post_data.get("content", ""),
    )

    # Prepare data for Neo4j
    thought_data = {
        "thread_id": post_data["thread_id"],
        "core_problem": thought.core_problem,
        "sub_issues": thought.sub_issues,
        "attempted_solutions": thought.attempted_solutions,
        "community_responses": thought.community_responses,
        "suggested_fixes": thought.suggested_fixes,
        "contradictions": thought.contradictions,
        "confidence": thought.confidence,
        "needs_clarification": thought.needs_clarification,
        "uncertainty_areas": getattr(thought, "uncertainty_areas", []),
        "potential_pattern": thought.potential_pattern,
        "related_patterns": thought.related_patterns,
        "meta_observations": getattr(thought, "meta_observations", []),
        "thinking_modes_used": getattr(thought, "thinking_modes_used", []),
        "evolution_notes": getattr(thought, "evolution_notes", ""),
        "author": post_data.get("author", "unknown"),
        "timestamp": post_data.get("created_at"),
    }

    # Store in Neo4j
    async with driver.session() as session:
        await session.execute_write(upsert_thought, thought_data)

    logger.info(f"Processed post {post_data['thread_id']}: {thought.core_problem}")

    return thought_data


async def batch_process_posts(posts: list[dict]):
    """
    Process multiple posts in batch (for backfilling or bulk updates).

    Args:
        posts: List of post_data dicts
    """
    results = []
    for post in posts:
        try:
            result = await process_single_post(post)
            results.append(result)
        except Exception as e:
            logger.error(f"Failed to process post {post.get('thread_id', 'unknown')}: {e}")

    logger.info(f"Batch processed {len(results)}/{len(posts)} posts successfully")
    return results
