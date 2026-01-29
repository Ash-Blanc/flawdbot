"""Enhanced Neo4j knowledge graph with vector embeddings and semantic search.

This module provides the graph database layer for the THOUGHTS.md system,
supporting vector similarity search, relationship management, and pattern queries.
"""
from neo4j import AsyncGraphDatabase
from sentence_transformers import SentenceTransformer
from config import settings
from ai.models import ThoughtNode, Pattern, Contradiction, LifecycleStatus
import logging
import hashlib
from datetime import datetime
from typing import Optional
import numpy as np

logger = logging.getLogger(__name__)

# Initialize Neo4j driver
driver = AsyncGraphDatabase.driver(
    settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
)

# Initialize embedding model (lazy loading)
_embedding_model: Optional[SentenceTransformer] = None


def get_embedding_model() -> SentenceTransformer:
    """Get or initialize the embedding model."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Loaded embedding model: all-MiniLM-L6-v2")
    return _embedding_model


def generate_embedding(text: str) -> list[float]:
    """Generate embedding vector for text."""
    model = get_embedding_model()
    embedding = model.encode(text, convert_to_numpy=True)
    return embedding.tolist()


def generate_thought_id(core_problem: str, thread_id: str) -> str:
    """Generate unique thought ID from problem + thread."""
    content = f"{core_problem}:{thread_id}"
    return hashlib.sha256(content.encode()).hexdigest()[:16]


# ============================================================================
# Schema Setup
# ============================================================================

async def setup_schema():
    """Create indexes and constraints for the knowledge graph."""
    async with driver.session() as session:
        # Uniqueness constraints
        await session.run("""
            CREATE CONSTRAINT thought_id IF NOT EXISTS
            FOR (t:Thought) REQUIRE t.thought_id IS UNIQUE
        """)
        await session.run("""
            CREATE CONSTRAINT pattern_id IF NOT EXISTS
            FOR (p:Pattern) REQUIRE p.pattern_id IS UNIQUE
        """)
        await session.run("""
            CREATE CONSTRAINT post_id IF NOT EXISTS
            FOR (p:Post) REQUIRE p.post_id IS UNIQUE
        """)
        
        # Full-text search indexes
        await session.run("""
            CREATE FULLTEXT INDEX thought_text IF NOT EXISTS
            FOR (t:Thought) ON EACH [t.core_problem, t.sub_issues, t.suggested_fixes]
        """)
        
        # Vector index for semantic search (Neo4j 5.13+)
        try:
            await session.run("""
                CREATE VECTOR INDEX thought_embedding IF NOT EXISTS
                FOR (t:Thought) ON (t.embedding)
                OPTIONS {indexConfig: {
                    `vector.dimensions`: 384,
                    `vector.similarity_function`: 'cosine'
                }}
            """)
            await session.run("""
                CREATE VECTOR INDEX pattern_embedding IF NOT EXISTS
                FOR (p:Pattern) ON (p.embedding)
                OPTIONS {indexConfig: {
                    `vector.dimensions`: 384,
                    `vector.similarity_function`: 'cosine'
                }}
            """)
            logger.info("Created vector indexes")
        except Exception as e:
            logger.warning(f"Could not create vector index (requires Neo4j 5.13+): {e}")
        
        logger.info("Schema setup complete")


# ============================================================================
# THOUGHT Operations
# ============================================================================

async def upsert_thought(tx, data: dict) -> str:
    """
    Upsert a THOUGHT node with full schema support.
    
    Creates version history if updating existing thought.
    Returns thought_id.
    """
    # Generate embedding from core problem + context
    text_for_embedding = f"{data.get('core_problem', '')} {' '.join(data.get('sub_issues', []))}"
    embedding = generate_embedding(text_for_embedding)
    
    # Generate thought_id if not provided
    thought_id = data.get("thought_id") or generate_thought_id(
        data.get("core_problem", ""),
        data.get("thread_id", "")
    )
    
    # Check if thought exists (for versioning)
    check_query = """
    MATCH (t:Thought {thought_id: $thought_id})
    RETURN t.version as version, t.core_problem as prev_problem, t.confidence as prev_confidence
    """
    result = await tx.run(check_query, thought_id=thought_id)
    existing = await result.single()
    
    if existing:
        # Create version history node before updating
        version_query = """
        MATCH (t:Thought {thought_id: $thought_id})
        CREATE (v:ThoughtVersion {
            thought_id: $thought_id,
            version: $version,
            previous_core_problem: $prev_problem,
            previous_confidence: $prev_confidence,
            changes: $changes,
            trigger_source: $trigger_source,
            timestamp: datetime()
        })
        CREATE (t)-[:HAS_VERSION]->(v)
        """
        await tx.run(
            version_query,
            thought_id=thought_id,
            version=existing["version"],
            prev_problem=existing["prev_problem"],
            prev_confidence=existing["prev_confidence"],
            changes=data.get("evolution_notes", "Updated"),
            trigger_source=data.get("thread_id", "")
        )
        new_version = existing["version"] + 1
    else:
        new_version = 1
    
    # Main upsert query
    query = """
    MERGE (t:Thought {thought_id: $thought_id})
    ON CREATE SET
        t.created_at = datetime(),
        t.version = 1,
        t.lifecycle_status = 'draft'
    ON MATCH SET
        t.version = $version,
        t.updated_at = datetime()
    SET
        t.thread_id = $thread_id,
        t.core_problem = $core_problem,
        t.sub_issues = $sub_issues,
        t.context_summary = $context_summary,
        t.suggested_fixes = $suggested_fixes,
        t.contradictions = $contradictions,
        t.confidence = $confidence,
        t.needs_clarification = $needs_clarification,
        t.uncertainty_areas = $uncertainty_areas,
        t.potential_pattern = $potential_pattern,
        t.related_patterns = $related_patterns,
        t.pattern_match_confidence = $pattern_match_confidence,
        t.thinking_modes_used = $thinking_modes,
        t.meta_observations = $meta_observations,
        t.evolution_notes = $evolution_notes,
        t.author = $author,
        t.embedding = $embedding
    RETURN t.thought_id as id
    """
    
    await tx.run(
        query,
        thought_id=thought_id,
        thread_id=data.get("thread_id", ""),
        version=new_version,
        core_problem=data.get("core_problem", ""),
        sub_issues=data.get("sub_issues", []),
        context_summary=data.get("context_summary", ""),
        suggested_fixes=data.get("suggested_fixes", []),
        contradictions=data.get("contradictions", []),
        confidence=data.get("confidence", 0.5),
        needs_clarification=data.get("needs_clarification", False),
        uncertainty_areas=data.get("uncertainty_areas", []),
        potential_pattern=data.get("potential_pattern", "new"),
        related_patterns=data.get("related_patterns", []),
        pattern_match_confidence=data.get("pattern_match_confidence", 0.0),
        thinking_modes=data.get("thinking_modes_used", []),
        meta_observations=data.get("meta_observations", []),
        evolution_notes=data.get("evolution_notes", ""),
        author=data.get("author", "unknown"),
        embedding=embedding
    )
    
    # Create Post node and SPAWNED_FROM relationship
    if data.get("thread_id"):
        post_query = """
        MERGE (p:Post {post_id: $post_id})
        ON CREATE SET p.created_at = datetime()
        WITH p
        MATCH (t:Thought {thought_id: $thought_id})
        MERGE (p)-[r:SPAWNED]->(t)
        ON CREATE SET r.created_at = datetime()
        """
        await tx.run(post_query, post_id=data["thread_id"], thought_id=thought_id)
    
    # Create SIMILAR_TO relationships based on patterns
    for pattern in data.get("related_patterns", []):
        similar_query = """
        MATCH (t:Thought {thought_id: $thought_id})
        MATCH (other:Thought)
        WHERE $pattern IN other.related_patterns
        AND other.thought_id <> t.thought_id
        MERGE (t)-[r:SIMILAR_TO]->(other)
        ON CREATE SET r.score = 0.7, r.via_pattern = $pattern, r.created_at = datetime()
        """
        await tx.run(similar_query, thought_id=thought_id, pattern=pattern)
    
    logger.info(f"Upserted thought {thought_id} (v{new_version})")
    return thought_id


async def get_thought(tx, thought_id: str) -> Optional[dict]:
    """Get a THOUGHT node by ID."""
    query = """
    MATCH (t:Thought {thought_id: $thought_id})
    RETURN t
    """
    result = await tx.run(query, thought_id=thought_id)
    record = await result.single()
    return dict(record["t"]) if record else None


async def get_thought_history(tx, thought_id: str) -> list[dict]:
    """Get version history of a THOUGHT."""
    query = """
    MATCH (t:Thought {thought_id: $thought_id})-[:HAS_VERSION]->(v:ThoughtVersion)
    RETURN v
    ORDER BY v.version DESC
    """
    result = await tx.run(query, thought_id=thought_id)
    return [dict(record["v"]) async for record in result]


async def update_thought_lifecycle(tx, thought_id: str, status: str):
    """Update lifecycle status of a THOUGHT."""
    query = """
    MATCH (t:Thought {thought_id: $thought_id})
    SET t.lifecycle_status = $status, t.updated_at = datetime()
    """
    await tx.run(query, thought_id=thought_id, status=status)


# ============================================================================
# Semantic Search (Vector)
# ============================================================================

async def find_similar_thoughts(tx, query_text: str, limit: int = 5) -> list[dict]:
    """Find similar THOUGHTs using vector similarity search."""
    return await find_similar_thoughts_vector(tx, query_text, limit)


async def get_all_thought_embeddings(tx, min_confidence: float = 0.6) -> list[dict]:
    """Get embeddings for all high-quality thoughts for clustering."""
    query = """
    MATCH (t:Thought)
    WHERE t.embedding IS NOT NULL 
      AND t.confidence >= $min_confidence
    RETURN 
        t.thought_id as thought_id,
        t.core_problem as core_problem,
        t.suggested_fixes as suggested_fixes,
        t.embedding as embedding
    """
    result = await tx.run(query, min_confidence=min_confidence)
    return [record.data() async for record in result]


async def find_similar_thoughts_vector(
    tx, 
    query_text: str, 
    limit: int = 5,
    min_score: float = 0.5
) -> list[dict]:
    """Find similar THOUGHTs using vector similarity search."""
    embedding = generate_embedding(query_text)
    
    # Use Neo4j vector index if available
    try:
        query = """
        CALL db.index.vector.queryNodes('thought_embedding', $limit, $embedding)
        YIELD node, score
        WHERE score >= $min_score
        RETURN 
            node.thought_id as thought_id,
            node.thread_id as thread_id,
            node.core_problem as core_problem,
            node.confidence as confidence,
            node.suggested_fixes as suggested_fixes,
            node.potential_pattern as pattern,
            score
        ORDER BY score DESC
        """
        result = await tx.run(
            query, 
            embedding=embedding, 
            limit=limit,
            min_score=min_score
        )
        return [record.data() async for record in result]
    except Exception as e:
        logger.warning(f"Vector search failed, falling back to text: {e}")
        return await find_similar_thoughts_text(tx, query_text, limit)


async def find_similar_thoughts_text(tx, problem: str, limit: int = 5) -> list[dict]:
    """Fallback text-based search for similar THOUGHTs."""
    query = """
    MATCH (t:Thought)
    WHERE t.core_problem CONTAINS $problem
    RETURN 
        t.thought_id as thought_id,
        t.thread_id as thread_id,
        t.core_problem as core_problem,
        t.confidence as confidence,
        t.suggested_fixes as suggested_fixes,
        t.potential_pattern as pattern,
        1.0 as score
    ORDER BY t.confidence DESC
    LIMIT $limit
    """
    result = await tx.run(query, problem=problem, limit=limit)
    return [record.data() async for record in result]


# ============================================================================
# Pattern Operations
# ============================================================================

async def upsert_pattern(tx, data: dict) -> str:
    """Create or update a pattern in the graph."""
    text_for_embedding = f"{data.get('name', '')} {data.get('description', '')}"
    embedding = generate_embedding(text_for_embedding)
    
    query = """
    MERGE (p:Pattern {pattern_id: $pattern_id})
    ON CREATE SET
        p.created_at = datetime(),
        p.version = 1
    ON MATCH SET
        p.version = p.version + 1,
        p.updated_at = datetime()
    SET
        p.name = $name,
        p.description = $description,
        p.trigger_conditions = $triggers,
        p.common_symptoms = $symptoms,
        p.successful_approaches = $successes,
        p.failed_approaches = $failures,
        p.occurrence_count = $occurrences,
        p.success_rate = $success_rate,
        p.avg_confidence = $avg_confidence,
        p.embedding = $embedding
    RETURN p.pattern_id as id
    """
    
    result = await tx.run(
        query,
        pattern_id=data.get("pattern_id", hashlib.md5(data["name"].encode()).hexdigest()[:12]),
        name=data["name"],
        description=data.get("description", ""),
        triggers=data.get("trigger_conditions", []),
        symptoms=data.get("common_symptoms", []),
        successes=data.get("successful_approaches", []),
        failures=data.get("failed_approaches", []),
        occurrences=data.get("occurrence_count", 1),
        success_rate=data.get("success_rate", 0.5),
        avg_confidence=data.get("avg_confidence", 0.5),
        embedding=embedding
    )
    record = await result.single()
    return record["id"]


async def get_pattern(tx, pattern_name: str) -> list[dict]:
    """Get all THOUGHTs matching a specific pattern."""
    query = """
    MATCH (t:Thought)
    WHERE $pattern_name IN t.related_patterns
    OR t.potential_pattern = $pattern_name
    RETURN 
        t.thought_id as thought_id,
        t.thread_id as thread_id,
        t.core_problem as core_problem,
        t.confidence as confidence,
        t.suggested_fixes as suggested_fixes
    ORDER BY t.confidence DESC
    """
    result = await tx.run(query, pattern_name=pattern_name)
    return [record.data() async for record in result]


async def get_all_patterns(tx) -> list[dict]:
    """Get all unique patterns and their frequencies."""
    query = """
    MATCH (t:Thought)
    WHERE t.potential_pattern IS NOT NULL AND t.potential_pattern <> 'new'
    WITH t.potential_pattern AS pattern, collect(t) AS thoughts
    RETURN 
        pattern,
        size(thoughts) AS frequency,
        avg([th IN thoughts | th.confidence]) AS avg_confidence,
        [th IN thoughts | th.thought_id][..3] AS example_ids
    ORDER BY frequency DESC
    """
    result = await tx.run(query)
    return [record.data() async for record in result]


async def find_similar_patterns(tx, query_text: str, limit: int = 3) -> list[dict]:
    """Find patterns similar to a query using vector search."""
    embedding = generate_embedding(query_text)
    
    try:
        query = """
        CALL db.index.vector.queryNodes('pattern_embedding', $limit, $embedding)
        YIELD node, score
        RETURN 
            node.pattern_id as pattern_id,
            node.name as name,
            node.description as description,
            node.successful_approaches as approaches,
            node.success_rate as success_rate,
            score
        """
        result = await tx.run(query, embedding=embedding, limit=limit)
        return [record.data() async for record in result]
    except Exception:
        return []


# ============================================================================
# Contradiction Operations
# ============================================================================

async def create_contradiction(tx, thought_a: str, thought_b: str, description: str) -> str:
    """Create a CONTRADICTS relationship between two THOUGHTs."""
    contradiction_id = hashlib.md5(f"{thought_a}:{thought_b}".encode()).hexdigest()[:12]
    
    query = """
    MATCH (a:Thought {thought_id: $thought_a})
    MATCH (b:Thought {thought_id: $thought_b})
    MERGE (a)-[r:CONTRADICTS {contradiction_id: $id}]->(b)
    ON CREATE SET
        r.description = $description,
        r.status = 'pending',
        r.detected_at = datetime()
    RETURN r.contradiction_id as id
    """
    result = await tx.run(
        query,
        thought_a=thought_a,
        thought_b=thought_b,
        id=contradiction_id,
        description=description
    )
    record = await result.single()
    return record["id"] if record else contradiction_id


async def resolve_contradiction(
    tx, 
    contradiction_id: str, 
    resolution: str, 
    reasoning: str
):
    """Mark a contradiction as resolved."""
    query = """
    MATCH ()-[r:CONTRADICTS {contradiction_id: $id}]->()
    SET 
        r.status = 'resolved',
        r.resolution = $resolution,
        r.resolution_reasoning = $reasoning,
        r.resolved_at = datetime()
    """
    await tx.run(
        query,
        id=contradiction_id,
        resolution=resolution,
        reasoning=reasoning
    )


async def get_pending_contradictions(tx, limit: int = 10) -> list[dict]:
    """Get unresolved contradictions."""
    query = """
    MATCH (a:Thought)-[r:CONTRADICTS {status: 'pending'}]->(b:Thought)
    RETURN 
        r.contradiction_id as id,
        a.thought_id as thought_a,
        b.thought_id as thought_b,
        a.core_problem as problem_a,
        b.core_problem as problem_b,
        r.description as description,
        r.detected_at as detected_at
    LIMIT $limit
    """
    result = await tx.run(query, limit=limit)
    return [record.data() async for record in result]


async def check_for_contradictions(tx, thought_id: str, claim: str) -> list[dict]:
    """Check if a claim contradicts existing knowledge."""
    embedding = generate_embedding(claim)
    
    try:
        query = """
        CALL db.index.vector.queryNodes('thought_embedding', 10, $embedding)
        YIELD node, score
        WHERE node.thought_id <> $thought_id
        AND score > 0.7
        RETURN 
            node.thought_id as thought_id,
            node.core_problem as core_problem,
            node.suggested_fixes as suggested_fixes,
            score
        """
        result = await tx.run(query, embedding=embedding, thought_id=thought_id)
        return [record.data() async for record in result]
    except Exception:
        return []


# ============================================================================
# Graph Search & Traversal
# ============================================================================

async def search_graph(tx, query_text: str, limit: int = 10) -> list[dict]:
    """Full-text search across the thought graph."""
    query = """
    MATCH (t:Thought)
    WHERE t.core_problem CONTAINS $query
       OR ANY(sub IN t.sub_issues WHERE sub CONTAINS $query)
    RETURN 
        t.thought_id as thought_id,
        t.thread_id as thread_id,
        t.core_problem as core_problem,
        t.confidence as confidence,
        t.potential_pattern as pattern,
        1.0 as score
    ORDER BY t.confidence DESC
    LIMIT $limit
    """
    result = await tx.run(query, query=query_text, limit=limit)
    return [record.data() async for record in result]


async def get_thought_network(tx, thought_id: str, depth: int = 2) -> dict:
    """Get the network of related THOUGHTs up to a certain depth."""
    query = """
    MATCH (t:Thought {thought_id: $thought_id})
    OPTIONAL MATCH path = (t)-[r:SIMILAR_TO|EVOLVES_TO|CONTRADICTS*1..2]-(related:Thought)
    WITH t, collect(DISTINCT related) as nodes, collect(DISTINCT r) as rels
    RETURN 
        t as center,
        nodes
    """
    result = await tx.run(query, thought_id=thought_id)
    record = await result.single()
    
    if not record:
        return {"center": None, "nodes": [], "relationships": []}
    
    return {
        "center": dict(record["center"]) if record["center"] else None,
        "nodes": [dict(n) for n in record["nodes"] if n],
    }


async def get_graph_stats(tx) -> dict:
    """Get statistics about the knowledge graph."""
    query = """
    MATCH (t:Thought)
    WITH count(t) as thoughts
    OPTIONAL MATCH (p:Pattern)
    WITH thoughts, count(p) as patterns
    OPTIONAL MATCH ()-[r:CONTRADICTS]->()
    WITH thoughts, patterns, count(r) as contradictions
    OPTIONAL MATCH ()-[s:SIMILAR_TO]->()
    RETURN 
        thoughts,
        patterns,
        contradictions,
        count(s) as similarities
    """
    result = await tx.run(query)
    record = await result.single()
    
    if record:
        return {
            "total_thoughts": record["thoughts"],
            "total_patterns": record["patterns"],
            "total_contradictions": record["contradictions"],
            "total_similarities": record["similarities"]
        }
    return {"total_thoughts": 0, "total_patterns": 0}


# ============================================================================
# Feedback & Learning
# ============================================================================

async def record_feedback(tx, thought_id: str, signal_type: str, source: str):
    """Record feedback signal for a THOUGHT."""
    query = """
    MATCH (t:Thought {thought_id: $thought_id})
    CREATE (f:Feedback {
        thought_id: $thought_id,
        signal_type: $signal_type,
        source: $source,
        timestamp: datetime()
    })
    CREATE (t)-[:HAS_FEEDBACK]->(f)
    
    // Update confidence based on feedback
    WITH t, f
    OPTIONAL MATCH (t)-[:HAS_FEEDBACK]->(all_feedback:Feedback)
    WITH t, 
         sum(CASE all_feedback.signal_type 
             WHEN 'helpful' THEN 0.1 
             WHEN 'solved' THEN 0.2
             WHEN 'not_helpful' THEN -0.1
             WHEN 'incorrect' THEN -0.2
             ELSE 0 END) as adjustment
    SET t.confidence = CASE 
        WHEN t.confidence + adjustment > 1.0 THEN 1.0
        WHEN t.confidence + adjustment < 0.0 THEN 0.0
        ELSE t.confidence + adjustment
    END
    """
    await tx.run(
        query,
        thought_id=thought_id,
        signal_type=signal_type,
        source=source
    )


async def get_feedback_stats(tx, thought_id: str) -> dict:
    """Get feedback statistics for a THOUGHT."""
    query = """
    MATCH (t:Thought {thought_id: $thought_id})-[:HAS_FEEDBACK]->(f:Feedback)
    RETURN 
        f.signal_type as type,
        count(*) as count
    """
    result = await tx.run(query, thought_id=thought_id)
    stats = {}
    async for record in result:
        stats[record["type"]] = record["count"]
    return stats
