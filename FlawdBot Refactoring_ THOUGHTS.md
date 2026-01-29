# FlawdBot Refactoring Plan
## Overview
Refactor the codebase to fully implement the THOUGHTS\.md cognitive architecture \- a self\-improving forum knowledge graph that learns patterns, resolves contradictions, and acts as a "senior community member\."
## Current State
* Basic DSPy signatures and ChainOfThought modules
* Placeholder CocoIndex flow \(not using proper incremental processing\)
* Simple Neo4j schema without embeddings or proper relationship tracking
* ForumAgent with basic ReAct \(no tool integration\)
* Missing: versioning, meta\-learning, pattern mining, vector search
## Architecture Goals
```warp-runnable-command
Discord/Webhooks → CocoIndex Flow → DSPy Extraction → Neo4j Graph
                                          ↓
                              ForumAgent (ReAct + Graph Tools)
                                          ↓
                              Evidence-Backed Responses + Meta-Learning
```
## Phase 1: Enhanced Data Models & Neo4j Schema
**Files:** `ai/models.py` \(new\), `ai/kg.py`
1. Create rich Pydantic/dataclass models for THOUGHT nodes:
    * `ThoughtNode`: core\_problem, sub\_issues, confidence, lifecycle\_status
    * `ThoughtVersion`: timestamp, changes, trigger\_source
    * `PatternMatch`: pattern\_name, success\_rate, examples
    * `Contradiction`: node\_a, node\_b, resolution\_status
2. Add vector embedding support to Neo4j:
    * Store embeddings for semantic similarity search
    * Use sentence\-transformers for embedding generation
3. Enhanced relationships:
    * `EVOLVES_TO` with diff tracking
    * `SIMILAR_TO` with cosine similarity score
    * `CONTRADICTS` with resolution state
    * `SPAWNED_FROM` linking to original posts
## Phase 2: DSPy Module Refactoring
**Files:** `ai/dspy_modules.py`, `ai/signatures.py` \(new\)
1. Richer ExtractThought signature with:
    * `evolution_notes`: Track understanding changes
    * `meta_observations`: What patterns recognized
    * `uncertainty_areas`: Explicit unknowns
2. Create graph\-integrated ReAct agent with tools:
    * `search_similar_problems(query, limit)` → Neo4j vector search
    * `get_pattern_examples(pattern_name)` → Fetch successful solutions
    * `check_contradictions(claim)` → Find conflicting advice
    * `store_learning(observation)` → Update meta\-knowledge
3. Improved metrics for MIPROv2 optimization:
    * Resolution rate: Did the advice help?
    * Confidence calibration: Predicted vs actual outcomes
    * Pattern accuracy: Correct pattern identification
## Phase 3: CocoIndex Flow Rewrite
**Files:** `ai/coco_flow.py`, `ai/flow_runner.py` \(new\)
1. Proper incremental flow with Neo4j export:
    * Use `cocoindex.targets.Neo4j` for direct graph export
    * Collectors for Thought nodes, relationships, patterns
    * Embedding generation within flow
2. Source adapters:
    * Discord source \(webhook\-based\)
    * Generic forum source \(polling or webhook\)
3. Real\-time processing with refresh intervals
## Phase 4: Pattern Mining & Meta\-Cognition
**Files:** `ai/patterns.py`, `ai/meta_cognition.py` \(new\)
1. Pattern mining module:
    * Cluster similar problems by embedding distance
    * Identify recurring solution approaches
    * Track success rates per pattern
2. Meta\-cognition layer:
    * Self\-assessment of confidence calibration
    * Bias detection \(e\.g\., over\-recommending certain solutions\)
    * Dead\-end recognition \(confidence < 0\.3 after N updates\)
3. Contradiction resolution:
    * Detect conflicting advice
    * Track resolution history
    * Learn resolution strategies
## Phase 5: Enhanced API & Visualization
**Files:** `api.py`, `ai/visualization.py` \(new\)
1. New API endpoints:
    * `/graph/visualize` \- Knowledge graph visualization data
    * `/thoughts/{id}/history` \- Evolution of a thought
    * `/patterns/discover` \- Run pattern mining
    * `/meta/stats` \- System self\-assessment
2. WebSocket support for real\-time updates
3. Export formats for graph visualization \(D3, Cytoscape\)
## Phase 6: Bot Integration & UX
**Files:** `bot.py`, `ai/bot_agent.py` \(new\)
1. Smart response generation:
    * Use ReAct with tools for complex questions
    * Show evidence links \(similar problems, patterns\)
    * Express uncertainty appropriately
2. Proactive suggestions:
    * "This looks similar to 12 resolved threads\.\.\."
    * "FYI: There's conflicting advice on this topic\.\.\."
3. Feedback collection:
    * Reactions to track if advice helped
    * Update confidence scores based on outcomes
## Implementation Priority
1. Phase 1 \(Data Models\) \- Foundation
2. Phase 2 \(DSPy\) \- Core intelligence
3. Phase 3 \(CocoIndex\) \- Real\-time processing
4. Phase 4 \(Patterns\) \- Self\-improvement
5. Phase 5 \(API\) \- Usability
6. Phase 6 \(Bot\) \- User experience
## Key Dependencies
* `sentence-transformers` for embeddings
* `neo4j>=6.1` with vector index support
* `dspy-ai>=3.1` for latest signatures/optimizers
* `cocoindex>=0.3.28` for Neo4j targets
