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
- **Project Tool**: uv (fast dependency management)
- **LLM Provider**: Mistral AI (mistral-large-latest)

## Quick Start (Local Dev)

1. **Prerequisites**
   - Python 3.13+
   - Docker (for Redis + Neo4j)
   - Mistral AI API key

2. **Spin up dependencies**
   ```bash
   docker run -d -p 6379:6379 redis:latest
   docker run -d -p 7474:7474 -p 7687:7687 \
     -e NEO4J_AUTH=neo4j/password \
     neo4j:latest
   ```

3. **Configure environment**
   ```bash
   # Create .env file
   cat > .env << EOF
   DISCORD_TOKEN=your_discord_bot_token
   FORUM_CHANNEL_ID=your_forum_channel_id
   NEO4J_URI=bolt://localhost:7687
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=password
   MISTRAL_API_KEY=your_mistral_api_key
   REDIS_URL=redis://localhost:6379/0
   EOF
   ```

4. **Install dependencies**
   ```bash
   # Using uv (recommended)
   uv sync

   # Or pip
   pip install -r requirements.txt
   ```

5. **Run the bot**
   ```bash
   python main.py
   ```

The bot will:
- Connect to Discord and monitor the forum channel
- Process messages through the Redis queue
- Extract structured thoughts using DSPy
- Store insights in Neo4j
- Provide evidence-backed responses

## Docker Deployment

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

Services available:
- **Neo4j Browser**: http://localhost:7474
- **API Server**: http://localhost:8000
- **Webhook Server**: http://localhost:8001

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

### List Patterns
```bash
curl http://localhost:8000/patterns
```

## Webhook Configuration

### Discord
Configure Discord webhook to POST to:
```
http://your-server:8001/webhooks/discord
```

### Discourse
Configure Discourse webhook to POST to:
```
http://your-server:8001/webhooks/discourse
```

### Generic Forums
POST to:
```
http://your-server:8001/webhooks/generic
```

With JSON payload:
```json
{
  "thread_id": "123",
  "title": "Problem title",
  "content": "Post content",
  "author": "username",
  "created_at": "2024-01-01T00:00:00Z",
  "recent_messages": "Optional context"
}
```

## Production Deployment

### Render (Recommended)

**Prerequisites:**
- Neo4j AuraDB instance (free tier available)
- Render account
- Mistral AI API key
- Discord bot token

**Steps:**

1. **Create Neo4j AuraDB instance**
   - Go to [Neo4j Aura](https://neo4j.com/cloud/aura/)
   - Create free instance
   - Copy connection URI, username, and password

2. **Configure Render**
   ```bash
   # Install Render CLI
   npm install -g render-cli

   # Login to Render
   render login

   # Deploy from your repo
   render deploy --env prod
   ```

3. **Set environment variables in Render dashboard:**
   - `DISCORD_TOKEN`: Your Discord bot token
   - `FORUM_CHANNEL_ID`: Your forum channel ID
   - `NEO4J_URI`: Your AuraDB connection string
   - `NEO4J_USER`: Your AuraDB username
   - `NEO4J_PASSWORD`: Your AuraDB password
   - `MISTRAL_API_KEY`: Your Mistral API key
   - `DISCORD_WEBHOOK_SECRET`: Optional webhook signature secret

4. **Configure Discord webhooks**
   - Set webhook URL to: `https://your-webhook-service.onrender.com/webhooks/discord`

**Services deployed:**
- `flawdbot-api`: REST API server (web)
- `flawdbot-webhooks`: Webhook ingestion (web)
- `flawdbot-bot`: Discord bot worker (worker)
- `flawdbot-queue-worker`: Queue processor (worker)
- `flawdbot-redis`: Redis for queue (database)

### AWS ECS (Alternative)

See `deploy/aws/ecs-task-definition.json` for AWS deployment configuration.

### GCP Cloud Run (Alternative)

```bash
# Build and push
gcloud builds submit --tag gcr.io/PROJECT_ID/flawdbot

# Deploy
gcloud run deploy flawdbot --image gcr.io/PROJECT_ID/flawdbot --platform managed
```

## Architecture

```
Discord Forum → Bot → Redis Queue → Worker → DSPy Extractor → Neo4j
                              ↓
                         ForumAgent (Graph Reasoning)
                              ↓
                         Evidence-Backed Responses
```

**Three Main Agents:**
1. **ForumAgent** (bot.py): Real-time Discord moderator + helper. Fast path only - no direct LLM calls.
2. **ThoughtExtractor** (DSPy): Structured insight extraction from forum messages using ChainOfThought.
3. **GraphReasoner** (Neo4j): Pattern detector & knowledge maintainer.

## Monitoring

Enable monitoring stack:
```bash
docker-compose --profile monitoring up -d
```

- **Grafana**: http://localhost:3000 (admin/admin)
- **Prometheus**: http://localhost:9090

## Troubleshooting

**Bot not responding?**
- Check Discord token and forum channel ID
- Verify bot has permissions in the forum channel

**DSPy extraction failing?**
- Check Mistral API key
- Verify Neo4j connection

**Graph queries slow?**
- Check Neo4j indexes
- Consider adding more Neo4j memory

## Contributing

See `THOUGHTS.md` for the cognitive architecture and `AGENTS.md` for agent definitions.