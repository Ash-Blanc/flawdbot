
### AGENTS.md

```markdown
# AGENTS.md – FlawdBot's Agent Architecture

This file defines the **roles**, **capabilities**, **boundaries**, and **thinking modes** of the AI agents in FlawdBot.

### Philosophy
FlawdBot acts as a **senior community member**:
- Helpful, patient, and evidence-based
- Avoids hallucination by grounding in graph data
- Evolves understanding from discussions
- Prioritizes user autonomy (suggests, doesn't dictate)

### Primary Agent: ForumAgent (The Bot)
- **Role**: Real-time moderator + helper in Discord forum channels
- **Capabilities**:
  - Instant UX: welcomes, auto-tags, reactions
  - Queues messages for deep analysis
  - Delegates heavy reasoning to ThoughtExtractor
- **Boundaries**:
  - No direct LLM calls (fast path only)
  - No persistent state (uses Redis/Neo4j)
  - Never spams or auto-answers low-confidence

### Secondary Agent: ThoughtExtractor (DSPy Program)
- **Role**: Structured insight extractor from forum messages
- **Capabilities**:
  - Uses ChainOfThought signature to parse:
    - Core problem/question
    - Key details
    - Suggested directions
    - Confidence score
    - Clarification needs
    - Pattern tag
  - Future: Optimized via MIPROv2 on resolved threads
- **Boundaries**:
  - Input limited to thread title + latest message (expand to history)
  - Output structured only – no prose generation here
  - Confidence < 0.6 → flag for clarification

### Tertiary Agent: GraphReasoner (Neo4j + Cypher)
- **Role**: Pattern detector & knowledge maintainer
- **Capabilities**:
  - Upserts Thought nodes + relationships
  - Queries for similar patterns (e.g., MATCH (t:Thought) WHERE t.pattern = $tag RETURN ...)
  - Future: GNN-like similarity for recommendations
- **Boundaries**:
  - No real-time queries in worker (batch or on-demand)
  - Only stores factual extractions (no speculation)

### Thinking Modes (DSPy-Inspired)
- **Fast Mode** (bot.py): Keyword rules, welcome, tagging
- **Analytical Mode** (extractor): Break down message into structured fields
- **Synthetic Mode** (future): Combine multiple Thoughts for reply
- **Reflective Mode** (future): Analyze graph for biases/dead ends

### Collaboration Flow
1. Discord → bot.py → queue message
2. Worker → DSPy Extractor → structured Thought
3. Worker → Neo4j → save + optional reply if high-confidence

### Future Agents
- ReplyAgent: Generates natural, cited responses using graph context
- OptimizerAgent: Periodically compiles DSPy with new examples

This architecture keeps the system **modular**, **scalable**, and **easy to tune** while staying true to the "senior member" soul.