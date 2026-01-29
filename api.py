"""FastAPI server for ClawdBot."""
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from ai.forum_agent import forum_agent_instance, react_forum_agent_instance
from ai.kg import (
    driver,
    search_graph,
    get_pattern,
    get_all_patterns,
    get_thought_history,
    get_graph_stats,
)
from ai.dspy_modules import compile_extractor, ensure_lm_configured, dspy_metrics
from config import settings
from ai.coco_flow import process_single_post, batch_process_posts
from ai.patterns import discover_patterns
import logging
from datetime import datetime
from contextlib import asynccontextmanager
from ai.cron_jobs import start_scheduler
from prometheus_fastapi_instrumentator import Instrumentator

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    start_scheduler()
    Instrumentator().instrument(app).expose(app)
    yield
    # Shutdown (if needed)
    pass

app = FastAPI(title="FlawdBot API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class QuestionRequest(BaseModel):
    question: str
    context: Optional[str] = ""
    max_similar: Optional[int] = 5
    min_confidence: Optional[float] = 0.6
    use_react: Optional[bool] = False


class QuestionResponse(BaseModel):
    analysis: str
    solution: str
    confidence: float
    citations: List[str]
    caveats: List[str]
    reasoning_trace: Optional[List[dict]] = None


class PostData(BaseModel):
    thread_id: str
    title: str
    content: str
    author: str
    created_at: str
    recent_messages: Optional[str] = ""


class SearchRequest(BaseModel):
    query: str
    limit: Optional[int] = 10


@app.get("/")
async def root():
    return {
        "name": "FlawdBot",
        "version": "0.1.0",
        "status": "online",
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/health/dspy")
async def dspy_health():
    """DSPy-specific health check with metrics."""
    try:
        ensure_lm_configured()
        return {
            "status": "healthy",
            "environment": settings.dspy_environment,
            "metrics": dspy_metrics.snapshot(),
        }
    except Exception as e:
        logger.error(f"DSPy health check failed: {e}")
        return {"status": "unhealthy", "error": str(e)}


@app.post("/ask", response_model=QuestionResponse)
async def ask_question(req: QuestionRequest):
    """Ask a question and get an evidence-backed answer."""
    try:
        if req.use_react:
            result = await react_forum_agent_instance.answer_with_reasoning(
                question=req.question,
                context=req.context,
            )
            return QuestionResponse(
                analysis=result.get("answer", ""),
                solution=result.get("answer", ""),
                confidence=0.8,  # ReAct doesn't expose confidence directly
                citations=[],
                caveats=[],
                reasoning_trace=result.get("reasoning_trace"),
            )
        else:
            result = await forum_agent_instance.answer_question(
                question=req.question,
                context=req.context,
                max_similar=req.max_similar,
                min_confidence=req.min_confidence,
            )
            return QuestionResponse(**result)
    except Exception as e:
        logger.error(f"Error answering question: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/ingest", status_code=202)
async def ingest_post(post: PostData, background_tasks: BackgroundTasks):
    """Ingest a forum post into the knowledge graph."""
    background_tasks.add_task(process_single_post, post.dict())
    return {"status": "queued", "thread_id": post.thread_id}


@app.post("/ingest/batch", status_code=202)
async def ingest_batch(posts: List[PostData], background_tasks: BackgroundTasks):
    """Ingest multiple posts in batch."""
    background_tasks.add_task(batch_process_posts, [p.dict() for p in posts])
    return {"status": "queued", "count": len(posts)}


@app.post("/search")
async def search_knowledge(req: SearchRequest):
    """Search the knowledge graph."""
    try:
        results = await forum_agent_instance.search_knowledge(
            query=req.query,
            limit=req.limit,
        )
        return {"results": results, "count": len(results)}
    except Exception as e:
        logger.error(f"Error searching: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/patterns")
async def list_patterns():
    """List all patterns in the knowledge graph."""
    try:
        async with driver.session() as session:
            patterns = await session.execute_read(get_all_patterns)
        return {"patterns": patterns, "count": len(patterns)}
    except Exception as e:
        logger.error(f"Error listing patterns: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/patterns/{pattern_name}")
async def get_pattern_details(pattern_name: str):
    """Get detailed information about a specific pattern."""
    try:
        details = await forum_agent_instance.get_pattern_summary(pattern_name)
        return details
    except Exception as e:
        logger.error(f"Error getting pattern: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/graph/stats")
async def graph_stats():
    """Return high-level statistics about the knowledge graph."""
    try:
        async with driver.session() as session:
            stats = await session.execute_read(get_graph_stats)
        return stats
    except Exception as e:
        logger.error(f"Error getting graph stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/thoughts/{thought_id}/history")
async def thought_history(thought_id: str):
    """Return version history for a given THOUGHT."""
    try:
        async with driver.session() as session:
            history = await session.execute_read(get_thought_history, thought_id)
        return {"thought_id": thought_id, "history": history}
    except Exception as e:
        logger.error(f"Error getting thought history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/patterns/discover")
async def discover_patterns_endpoint(background_tasks: BackgroundTasks, min_occurrences: int = 3):
    """Trigger pattern discovery over the existing graph.

    Runs in the background and returns a queued status.
    """

    async def _run_discovery() -> None:
        try:
            patterns = await discover_patterns(min_occurrences=min_occurrences)
            logger.info(f"Discovered/updated {len(patterns)} patterns")
        except Exception as e:  # pragma: no cover - background log only
            logger.error(f"Error during pattern discovery: {e}")

    background_tasks.add_task(_run_discovery)
    return {"status": "queued", "min_occurrences": min_occurrences}


@app.post("/optimizer/train")
async def train_optimizer(trainset: List[dict]):
    """Train the DSPy optimizer with labeled examples."""
    try:
        compiled = compile_extractor(trainset)
        return {
            "status": "success",
            "message": f"Optimizer trained with {len(trainset)} examples",
        }
    except Exception as e:
        logger.error(f"Error training optimizer: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
