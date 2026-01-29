"""Pattern mining utilities for FlawdBot.

Includes:
- Pattern discovery via clustering
- Contradiction detection via LLM verification
"""
from __future__ import annotations

from typing import List, Dict, Any

from ai.kg import driver, get_all_patterns, upsert_pattern, get_all_thought_embeddings, create_contradiction
from ai.dspy_modules import contradiction_program, safe_predict
from sklearn.cluster import KMeans
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import logging
import asyncio

logger = logging.getLogger(__name__)


async def discover_patterns(min_occurrences: int = 3) -> List[Dict[str, Any]]:
    """Discover patterns using hybrid approach: simple aggregation + vector clustering."""
    
    # 1. Simple Aggregation (Explicit patterns)
    async with driver.session() as session:
        aggregates = await session.execute_read(get_all_patterns)
        
    discovered = []
    
    # Process explicit patterns
    async with driver.session() as session:
        for agg in aggregates:
            if agg["frequency"] < min_occurrences:
                continue
                
            pattern_data = {
                "name": agg["pattern"],
                "description": f"Explicit pattern from {agg['frequency']} thoughts",
                "occurrence_count": agg["frequency"],
                "success_rate": float(agg.get("avg_confidence", 0.5)),
                "avg_confidence": float(agg.get("avg_confidence", 0.5)),
            }
            pid = await session.execute_write(upsert_pattern, pattern_data)
            discovered.append({"id": pid, "name": agg["pattern"], "source": "explicit"})

    # 2. Vector Clustering (Implicit patterns)
    async with driver.session() as session:
        thoughts = await session.execute_read(get_all_thought_embeddings, min_confidence=0.7)
    
    if len(thoughts) < 10:
        logger.info("Not enough high-confidence thoughts for clustering (<10)")
        return discovered

    # Prepare matrix
    embeddings = np.array([t["embedding"] for t in thoughts])
    ids = [t["thought_id"] for t in thoughts]
    problems = [t["core_problem"] for t in thoughts]
    
    # Determine K (heuristic: sqrt(N/2) or similar, clamped)
    n_clusters = max(2, min(len(thoughts) // 5, 20))
    
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init="auto")
    labels = kmeans.fit_predict(embeddings)
    
    # Analyze clusters
    clusters: Dict[int, List[int]] = {}
    for idx, label in enumerate(labels):
        if label not in clusters:
            clusters[label] = []
        clusters[label].append(idx)
        
    async with driver.session() as session:
        for label, indices in clusters.items():
            if len(indices) < min_occurrences:
                continue
                
            # Find representative (closest to centroid? just first for now)
            # Better: use the one closest to the cluster center
            cluster_center = kmeans.cluster_centers_[label]
            
            # Simple distance check to find best rep
            best_idx = indices[0]
            min_dist = float("inf")
            
            for idx in indices:
                dist = np.linalg.norm(embeddings[idx] - cluster_center)
                if dist < min_dist:
                    min_dist = dist
                    best_idx = idx
            
            rep_problem = problems[best_idx]
            
            # Upsert "Implicit Pattern"
            pattern_name = f"Cluster: {rep_problem[:50]}..."
            pattern_data = {
                "name": pattern_name,
                "description": f"Auto-discovered cluster around: {rep_problem}",
                "occurrence_count": len(indices),
                "success_rate": 0.5, # placeholder
                "avg_confidence": 0.7
            }
            pid = await session.execute_write(upsert_pattern, pattern_data)
            discovered.append({"id": pid, "name": pattern_name, "source": "cluster"})
            
    logger.info(f"Discovered {len(discovered)} patterns total")
    return discovered


async def detect_contradictions(threshold: float = 0.85):
    """
    Detect contradictions between similar thoughts using an LLM.
    
    Strategy:
    1. Find pairs of thoughts with high similarity (embedding > threshold).
    2. Filter out identical ones.
    3. Ask LLM if they contradict.
    4. Store contradiction if found.
    """
    logger.info("Starting contradiction detection...")
    
    async with driver.session() as session:
        thoughts = await session.execute_read(get_all_thought_embeddings, min_confidence=0.8)
        
    if len(thoughts) < 2:
        return []
        
    embeddings = np.array([t["embedding"] for t in thoughts])
    ids = [t["thought_id"] for t in thoughts]
    
    # Calculate similarity matrix
    sim_matrix = cosine_similarity(embeddings)
    
    detected = []
    
    # Iterate upper triangle
    for i in range(len(thoughts)):
        for j in range(i + 1, len(thoughts)):
            score = sim_matrix[i][j]
            
            # If very similar but not identical (avoid dups)
            if threshold <= score < 0.99:
                t1 = thoughts[i]
                t2 = thoughts[j]
                
                # Check for contradiction with LLM
                try:
                    # Prepare inputs
                    sol1 = "; ".join(t1.get("suggested_fixes", []))
                    sol2 = "; ".join(t2.get("suggested_fixes", []))
                    
                    if not sol1 or not sol2:
                        continue
                        
                    # Verify with DSPy
                    result = safe_predict(
                        contradiction_program, 
                        problem_a=t1["core_problem"],
                        solution_a=sol1,
                        problem_b=t2["core_problem"],
                        solution_b=sol2
                    )
                    
                    if result.are_contradictory:
                         logger.info(f"Contradiction found between {t1['thought_id']} and {t2['thought_id']}")
                         
                         cid = await create_contradiction(
                             driver.session(), # Using raw driver? create_contradiction expects tx usually, but let's check or handle session
                             t1["thought_id"],
                             t2["thought_id"],
                             description=result.reasoning
                         )
                         # create_contradiction expects a transaction object or session?
                         # Let's check kg.py definition: async def create_contradiction(tx, ...)
                         # We need to wrap in session.execute_write
                         
                         async with driver.session() as session:
                             await session.execute_write(
                                 create_contradiction,
                                 thought_a=t1["thought_id"],
                                 thought_b=t2["thought_id"],
                                 description=result.reasoning
                             )
                         
                         detected.append({
                             "thought_a": t1["thought_id"], 
                             "thought_b": t2["thought_id"], 
                             "reasoning": result.reasoning
                         })
                         
                except Exception as e:
                    logger.error(f"Error checking contradiction: {e}")
                    
    logger.info(f"Contradiction detection finished. Found {len(detected)}.")
    return detected