from neo4j import AsyncGraphDatabase
from config import settings
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

driver = AsyncGraphDatabase.driver(
    settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
)


async def upsert_thought(tx, data: dict):
    """Upsert a THOUGHT node with full schema support."""
    # data = {
    #     "thread_id": "...",
    #     "core_problem": "...",
    #     "sub_issues": [],
    #     "attempted_solutions": [],
    #     "community_responses": [],
    #     "suggested_fixes": [],
    #     "contradictions": [],
    #     "confidence": 0.8,
    #     "needs_clarification": False,
    #     "potential_pattern": "...",
    #     "related_patterns": [],
    #     "author": "...",
    #     "timestamp": "..."
    # }

    query = """
    MERGE (t:Thought {thread_id: $thread_id})
    ON CREATE SET
        t.created_at = datetime(),
        t.version = 1
    ON MATCH SET
        t.version = t.version + 1,
        t.last_updated = datetime()
    SET t.core_problem = $core_problem,
        t.sub_issues = $sub_issues,
        t.confidence = $confidence,
        t.needs_clarification = $needs_clarification,
        t.potential_pattern = $potential_pattern,
        t.related_patterns = $related_patterns,
        t.author = $author,
        t.created_at = datetime($timestamp)
    """

    await tx.run(
        query,
        thread_id=data["thread_id"],
        core_problem=data.get("core_problem", ""),
        sub_issues=data.get("sub_issues", []),
        confidence=data.get("confidence", 0.5),
        needs_clarification=data.get("needs_clarification", False),
        potential_pattern=data.get("potential_pattern", "new"),
        related_patterns=data.get("related_patterns", []),
        author=data.get("author", "unknown"),
        timestamp=data.get("timestamp", datetime.now().isoformat()),
    )

    # Create Fix nodes and relationships
    for fix in data.get("suggested_fixes", []):
        fix_query = """
        MERGE (f:Fix {text: $fix_text})
        WITH f, t
        MERGE (t)-[:SUGGESTS]->(f)
        """
        await tx.run(fix_query, fix_text=fix)

    # Create Contradiction relationships
    for contradiction in data.get("contradictions", []):
        # Try to find related thought with similar pattern
        contra_query = """
        MATCH (t:Thought {thread_id: $thread_id})
        MATCH (other:Thought)
        WHERE other.core_problem CONTAINS $contradiction
        MERGE (t)-[r:CONTRADICTS {resolution: 'pending'}]->(other)
        """
        await tx.run(contra_query, thread_id=data["thread_id"], contradiction=contradiction)

    # Create Similar relationships based on patterns
    for pattern in data.get("related_patterns", []):
        similar_query = """
        MATCH (t:Thought {thread_id: $thread_id})
        MATCH (other:Thought)
        WHERE $pattern IN other.related_patterns
        AND other.thread_id <> t.thread_id
        MERGE (t)-[r:SIMILAR_TO]->(other)
        ON CREATE SET r.score = 0.7
        """
        await tx.run(similar_query, thread_id=data["thread_id"], pattern=pattern)


async def find_similar_thoughts(tx, problem: str, limit: int = 5):
    """Find similar THOUGHT nodes based on core problem."""
    query = """
    MATCH (t:Thought)
    WHERE t.core_problem CONTAINS $problem
    RETURN t.thread_id, t.core_problem, t.confidence, t.suggested_fixes
    ORDER BY t.confidence DESC
    LIMIT $limit
    """
    result = await tx.run(query, problem=problem, limit=limit)
    return [record.data() async for record in result]


async def get_pattern(tx, pattern_name: str):
    """Get all thoughts matching a specific pattern."""
    query = """
    MATCH (t:Thought)
    WHERE $pattern_name IN t.related_patterns
    OR t.potential_pattern = $pattern_name
    RETURN t.thread_id, t.core_problem, t.confidence, t.suggested_fixes
    ORDER BY t.confidence DESC
    """
    result = await tx.run(query, pattern_name=pattern_name)
    return [record.data() async for record in result]


async def resolve_contradiction(tx, thought_id: str, other_id: str, resolution: str):
    """Mark a contradiction as resolved."""
    query = """
    MATCH (t1:Thought {thread_id: $thought_id})-[r:CONTRADICTS]->(t2:Thought {thread_id: $other_id})
    SET r.resolution = $resolution,
        r.resolved_at = datetime()
    """
    await tx.run(query, thought_id=thought_id, other_id=other_id, resolution=resolution)


async def get_thought_history(tx, thread_id: str):
    """Get evolution of a thought over time."""
    query = """
    MATCH (t:Thought {thread_id: $thread_id})
    OPTIONAL MATCH (t)-[r:EVOLVES_TO]->(next)
    RETURN t, next
    """
    result = await tx.run(query, thread_id=thread_id)
    return [record.data() async for record in result]


async def search_graph(tx, query_text: str, limit: int = 10):
    """Full-text search across thought graph."""
    query = """
    MATCH (t:Thought)
    WHERE t.core_problem CONTAINS $query
       OR ANY(sub IN t.sub_issues WHERE sub CONTAINS $query)
    RETURN t.thread_id, t.core_problem, t.confidence, t.potential_pattern
    ORDER BY t.confidence DESC
    LIMIT $limit
    """
    result = await tx.run(query, query=query_text, limit=limit)
    return [record.data() async for record in result]


async def get_all_patterns(tx):
    """Get all unique patterns in the graph."""
    query = """
    MATCH (t:Thought)
    UNWIND t.related_patterns AS pattern
    RETURN DISTINCT pattern, count(*) AS frequency
    ORDER BY frequency DESC
    """
    result = await tx.run(query)
    return [record.data() async for record in result]