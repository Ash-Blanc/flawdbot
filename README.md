# FlawdBot – Real-Time Discord Forum Agent

FlawdBot is a **senior community member** AI bot for Discord forum channels. It:

- Reacts instantly to new forum posts with welcoming messages and light UX (tags, reactions)
- Queues messages for deep analysis
- Uses DSPy + Mistral AI to extract structured "thoughts" (core problems, suggestions, confidence)
- Builds a living knowledge graph in Neo4j
- Learns patterns over time and provides evidence-based, high-confidence replies

The system is **real-time**, **self-improving**, and balances fast Discord reactivity with heavy AI work in the background.

## Features
- Fast welcome messages and auto-tagging on thread creation
- Keyword-based quick reactions (e.g., ✅ on "solved")
- Background DSPy extraction of discussion insights
- Incremental Neo4j knowledge graph updates (Thread → Thought nodes)
- Extensible for DSPy optimization (add few-shot examples from solved threads)
- Redis queue for decoupling Discord events from AI processing
- Graph reasoning for pattern recognition and contradiction resolution
- REST API for querying knowledge graph
- Webhook support for Discord, Discourse, and generic forums

## Tech Stack
- **Discord**: discord.py (async)
- **AI**: DSPy (structured extraction + Mistral AI optimizers)
- **Graph DB**: Neo4j (async driver)
- **Queue**: Redis (simple task queue)
- **Config**: pydantic-settings + .env
- **Project Tool**: [uv](https://github.com/astral-sh/uv) (fast dependency management)
- **LLM Provider**: Mistral AI (mistral-large-latest)

## Quick Start (Local Dev)

1. **Prerequisites**
   - [uv](https://github.com/astral-sh/uv) installed
   - Docker (for Redis + Neo4j)
   - Mistral AI API key

2. **Spin up dependencies**
   ```bash
   docker run -d -p 6379:6379 --name flawdbot-redis redis:latest
   docker run -d -p 7474:7474 -p 7687:7687 \
     --name flawdbot-neo4j \
     -e NEO4J_AUTH=neo4j/password \
     neo4j:latest
   ```

3. **Configure environment**
   ```bash
   # Create .env file
   cp .env.example .env
   
   # Edit .env with your credentials
   # DISCORD_TOKEN=...
   # FORUM_CHANNEL_ID=...
   # MISTRAL_API_KEY=...
   ```

4. **Install and Run**
   We use `uv` for lightning-fast setups.

   ```bash
   # Sync dependencies
   uv sync

   # Run the bot (loads .env automatically)
   uv run bot.py
   
   # (In a separate terminal) Run the queue worker
   uv run queue_worker.py
   
   # (In a separate terminal) Run the API server
   uv run uvicorn api:app --reload
   ```

## Production Deployment: Render (Recommended)

This project is configured for one-click deployment on Render using `render.yaml`.
It utilizes the blueprint spec to deploy four services and a Redis instance:

1. **flawdbot-api**: The REST API for the knowledge graph.
2. **flawdbot-webhooks**: Endpoint for ingesting external forum events.
3. **flawdbot-bot**: The Discord bot process.
4. **flawdbot-queue-worker**: The background worker processing AI tasks.
5. **flawdbot-redis**: Managed Redis instance for the job queue.

### Prerequisites
- [Neo4j AuraDB](https://neo4j.com/cloud/aura/) instance (Free tier works great).
- Render account.

### Deploy Steps

1. **Push to GitHub**: Ensure this repo is on your GitHub.
2. **Neo4j Setup**:
   - Create a free instance on Neo4j Aura.
   - Note down the `Connect URI` (e.g., `neo4j+s://xxx.databases.neo4j.io`), `Username` (usually `neo4j`), and `Password`.
3. **Render Blueprints**:
   - Go to the [Render Dashboard](https://dashboard.render.com/).
   - Click **New +** -> **Blueprint**.
   - Connect your repository.
   - Render will detect `render.yaml`.
4. **Environment Variables**:
   - You will be prompted to input your environment variables (secrets). Fill in:
     - `DISCORD_TOKEN`
     - `FORUM_CHANNEL_ID`
     - `MISTRAL_API_KEY`
     - `NEO4J_URI` (from AuraDB)
     - `NEO4J_USER` (from AuraDB)
     - `NEO4J_PASSWORD` (from AuraDB)
     - `DISCORD_WEBHOOK_SECRET` (optional)
5. **Apply**: Click **Apply**. Render will deploy all services automatically.

## API Usage

### Ask a Question
```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "How do I optimize DSPy modules?",
    "use_react": false
  }'
```

### Search Knowledge Graph
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "DSPy optimization",
    "limit": 10
  }'
```

## Contributing

See `THOUGHTS.md` for the cognitive architecture and `AGENTS.md` for agent definitions.