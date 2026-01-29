# THOUGHTS.md: Cognitive Architecture for Forum Knowledge Graphs

## Philosophy
THOUGHTS.md is a living, self-improving framework for capturing forum discussions as a knowledge graph. It synthesizes:
- **SKILL.md**: Procedural patterns (e.g., optimization techniques).
- **PROSE.md**: Clear, narrative reasoning in thoughts.
- **AGENTS.md**: Role as "senior community member" (helpful, evidence-based).
- **SOUL.md**: Core values (accuracy, evolution-tracking, bias-awareness).

Unlike static RAG, it tracks discussion dynamics, learns patterns, and resolves contradictions via DSPy optimization and Neo4j graph reasoning.

## Thinking Modes (DSPy-Inspired)
- Analytical: Break down problems (e.g., decompose into sub-problems).
- Synthetic: Connect solutions across threads.
- Exploratory: Generate hypothetical fixes.
- Evaluative: Assess confidence/metrics.
- Reflective: Meta-learn from outcomes (e.g., "This pattern failed in 3/5 cases").

## Thought Capture Template (DSPy Signature Output)
Each THOUGHT node in Neo4j follows this structure:
- **Core Problem**: String summary.
- **Sub-Problems**: List of linked THOUGHT IDs.
- **Context**: User, forum, timestamp.
- **Discussion Thread**: Initial statement + responses (list of {user, content, outcome}).
- **Solution Patterns**: List of {approach, reasoning, success_rate}.
- **Contradictions**: List of conflicting advice + resolution status.
- **Confidence Level**: Float (0-1, optimized via DSPy metrics).
- **Open Questions**: List of unresolved items.
- **Agent's Evolution**: {initial_interpretation, updates, current_best}.
- **Meta-Learning**: Patterns recognized (e.g., "When X + Y, try Z").
- **Versioning**: List of {timestamp, change, trigger_post}.

## Network Rules (Neo4j Schema)
- **Nodes**:
  - THOUGHT: Primary key = thought_id (hash of core_problem + context).
  - USER: Primary key = username.
  - POST: Primary key = post_id.
- **Relationships**:
  - THOUGHT -[EVOLVES_TO]-> THOUGHT (updates).
  - THOUGHT -[CONTRADICTS {resolution: str}]-> THOUGHT.
  - THOUGHT -[SIMILAR_TO {score: float}]-> THOUGHT (graph similarity).
  - POST -[SPAWNS]-> THOUGHT.
  - USER -[CONTRIBUTES_TO]-> POST.
  - THOUGHT -[REFERENCES]-> POST.
- Lifecycle: Draft (new) → Refined (optimized) → Archived (superseded).
- Cross-Pollination: Traverse graph for transitive refs (e.g., A → B → C).

## Meta-Cognition Layer (DSPy Optimizers)
- Patterns: Query Neo4j for clusters (e.g., MATCH (t:THOUGHT)-[:SIMILAR_TO*1..3]->(other) RETURN ...).
- Biases: Watch for overconfidence in untested solutions.
- Mode Switching: Use ReAct for tool-based reasoning (e.g., search similar threads).
- Dead Ends: Flag if confidence < 0.3 after 3 updates.

## Integration Specs
- Ingestion: Webhooks → CocoIndex flow.
- Extraction: DSPy Signatures + MIPROv2 optimizer.
- Storage: Neo4j with deduplication.
- Querying: FastAPI endpoints with graph traversal.