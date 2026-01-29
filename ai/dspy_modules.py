import dspy
from dspy import ChainOfThought, Example, predict, MIPROv2, BootstrapFewShot
from config import settings
import logging
from functools import lru_cache
import time
import threading
import asyncio
from dataclasses import dataclass, field
from ai.kg import driver  # Import Neo4j driver

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# DSPy Metrics (thread-safe counters for observability)
# ---------------------------------------------------------------------------

@dataclass
class DSPyMetrics:
    """Simple in-memory metrics for DSPy calls."""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    total_latency_ms: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, success: bool, latency_ms: float) -> None:
        with self._lock:
            self.total_calls += 1
            if success:
                self.successful_calls += 1
            else:
                self.failed_calls += 1
            self.total_latency_ms += latency_ms

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "total_calls": self.total_calls,
                "successful_calls": self.successful_calls,
                "failed_calls": self.failed_calls,
                "success_rate": self.successful_calls / max(self.total_calls, 1),
                "avg_latency_ms": self.total_latency_ms / max(self.total_calls, 1),
            }


dspy_metrics = DSPyMetrics()

@lru_cache(maxsize=1)
def get_lm():
    """Lazy LM initialization - only called when needed."""
    lm = dspy.Mistral(
        model="mistral-large-latest",
        api_key=settings.mistral_api_key,
    )
    dspy.settings.configure(lm=lm)
    logger.info("Configured DSPy LM: mistral-large-latest")
    return lm


def ensure_lm_configured():
    """Ensure the global DSPy LM is configured before use."""
    get_lm()


class DSPyPredictionError(Exception):
    """Custom exception wrapper for DSPy prediction failures."""


def safe_predict(module, **kwargs):
    """Run a DSPy module with basic error handling, latency logging, and metrics."""
    ensure_lm_configured()
    start = time.perf_counter()
    try:
        result = module(**kwargs)
        elapsed_ms = (time.perf_counter() - start) * 1000
        dspy_metrics.record(success=True, latency_ms=elapsed_ms)
        logger.info(
            "DSPy call %s succeeded in %.1f ms",
            getattr(module, "__class__", type(module)).__name__,
            elapsed_ms,
        )
        return result
    except Exception as e:  # pragma: no cover - defensive logging
        elapsed_ms = (time.perf_counter() - start) * 1000
        dspy_metrics.record(success=False, latency_ms=elapsed_ms)
        logger.error(
            "DSPy call %s failed in %.1f ms: %s",
            getattr(module, "__class__", type(module)).__name__,
            elapsed_ms,
            e,
            exc_info=True,
        )
        raise DSPyPredictionError(str(e)) from e


class ExtractThought(dspy.Signature):
    """Extract structured understanding from Discord forum thread message(s)."""

    thread_title: str = dspy.InputField()
    recent_messages: str = dspy.InputField(desc="concatenated recent messages")
    latest_message: str = dspy.InputField()

    core_problem: str = dspy.OutputField()
    sub_issues: list[str] = dspy.OutputField(desc="list of smaller problems")
    attempted_solutions: list[dict] = dspy.OutputField(desc="what they tried and outcome")
    community_responses: list[dict] = dspy.OutputField(desc="suggestions from others")
    suggested_fixes: list[str] = dspy.OutputField()
    contradictions: list[str] = dspy.OutputField(desc="conflicting advice detected")
    confidence: float = dspy.OutputField(desc="0.0 to 1.0")
    needs_clarification: bool = dspy.OutputField()
    uncertainty_areas: list[str] = dspy.OutputField(desc="explicit unknowns / unclear areas")
    potential_pattern: str = dspy.OutputField(desc="known pattern name or 'new'")
    related_patterns: list[str] = dspy.OutputField(desc="similar patterns from graph")
    meta_observations: list[str] = dspy.OutputField(desc="higher-level insights about this thread")
    thinking_modes_used: list[str] = dspy.OutputField(desc="thinking modes used while analyzing (analytical, exploratory, etc.)")
    evolution_notes: str = dspy.OutputField(desc="how understanding evolved while reading the thread")


extract_program = ChainOfThought(ExtractThought)


class ForumAgentResponse(dspy.Signature):
    """Generate evidence-backed response using graph context."""

    question: str = dspy.InputField()
    similar_problems: list[dict] = dspy.InputField(desc="relevant THOUGHT nodes from graph")
    patterns: list[dict] = dspy.InputField(desc="recognized patterns")
    context: str = dspy.InputField(desc="additional relevant discussion")

    analysis: str = dspy.OutputField(desc="breakdown of the problem")
    solution: str = dspy.OutputField(desc="recommended approach")
    confidence: float = dspy.OutputField(desc="0.0 to 1.0")
    citations: list[str] = dspy.OutputField(desc="thread IDs or references")
    caveats: list[str] = dspy.OutputField(desc="limitations or uncertainties")


forum_agent = ChainOfThought(ForumAgentResponse)


class ContradictionCheck(dspy.Signature):
    """Analyze two problem/solution pairs to determine if they contradict."""
    
    problem_a: str = dspy.InputField()
    solution_a: str = dspy.InputField()
    problem_b: str = dspy.InputField()
    solution_b: str = dspy.InputField()
    
    are_contradictory: bool = dspy.OutputField(desc="True if the solutions are mutually exclusive or opposing")
    reasoning: str = dspy.OutputField(desc="Why they differ")
    contradiction_type: str = dspy.OutputField(desc="'direct', 'situational', or 'none'")

contradiction_program = dspy.ChainOfThought(ContradictionCheck)


class ThoughtMetric:
    """Evaluate quality of extracted thoughts for DSPy optimization."""


    def __call__(self, example, pred, trace=None):
        """Score thought extraction quality against ground truth or heuristics."""
        score = 0.0
        
        # If we have ground truth (example has label), use it
        if hasattr(example, "core_problem") and example.core_problem:
             # Exact match on core problem is hard, but we can check semantic overlap if we had an embedding function available here
             # For now, we trust the optimizer to use the trace to improve.
             pass

        # Heuristic scoring (Quality checks)
        
        # 1. Core Problem: Specificity check (heuristic: length)
        if pred.core_problem and len(pred.core_problem) > 20:
            score += 0.3
        
        # 2. Structure: Check for sub-issues and suggested fixes
        if pred.sub_issues and len(pred.sub_issues) > 0:
            score += 0.2
        if pred.suggested_fixes and len(pred.suggested_fixes) > 0:
            score += 0.2
            
        # 3. Contradiction detection (High value)
        if pred.contradictions and len(pred.contradictions) > 0:
            score += 0.2
            
        # 4. Calibration
        if 0.0 <= pred.confidence <= 1.0:
            score += 0.1
            
        return min(1.0, score)


# Optimizer - will be compiled once we have training examples
optimizer = MIPROv2(metric=ThoughtMetric(), auto="medium")

# Global compiled program (None until training)
compiled_extract_program = None


def compile_extractor(trainset):
    """Compile the extractor with training examples."""
    global compiled_extract_program
    ensure_lm_configured()
    logger.info(f"Compiling extractor with {len(trainset)} examples")
    compiled_extract_program = optimizer.compile(extract_program, trainset=trainset)
    return compiled_extract_program



def get_extractor():
    """Get the best available extractor (compiled or base)."""
    ensure_lm_configured()
    return compiled_extract_program if compiled_extract_program else extract_program


async def extract_resolved_threads(limit: int = 50) -> list[Example]:
    """
    Fetch high-quality 'resolved' threads from Neo4j to use as training examples.
    
    A 'resolved' thread is one where:
    - We have high confidence (> 0.8)
    - There are suggested fixes
    - It has been marked as 'solved' or valid via feedback (future)
    """
    query = """
    MATCH (t:Thought)
    WHERE t.confidence > 0.8 
      AND size(t.suggested_fixes) > 0
      AND t.core_problem IS NOT NULL
    RETURN 
        t.thread_id as thread_id,
        t.core_problem as core_problem,
        t.sub_issues as sub_issues,
        t.suggested_fixes as suggested_fixes,
        t.contradictions as contradictions
    ORDER BY t.created_at DESC
    LIMIT $limit
    """
    
    # We need the original inputs for these thoughts. 
    # Ideally, we should have stored the inputs (title, recent_messages, latest_message)
    # on the Thought node or linked Post node.
    # Assuming the Post node has this info.
    
    input_query = """
    MATCH (p:Post)-[:SPAWNED]->(t:Thought)
    WHERE t.confidence > 0.8 
      AND size(t.suggested_fixes) > 0
    RETURN
        p.title as thread_title,
        p.recent_messages as recent_messages,
        p.content as latest_message,
        t.core_problem as core_problem,
        t.sub_issues as sub_issues,
        t.suggested_fixes as suggested_fixes,
        t.contradictions as contradictions
    LIMIT $limit
    """
    
    examples = []
    async with driver.session() as session:
        result = await session.run(input_query, limit=limit)
        async for record in result:
            # Create DSPy Example
            # Inputs
            inputs = {
                "thread_title": record["thread_title"],
                "recent_messages": record["recent_messages"] or "",
                "latest_message": record["latest_message"] or ""
            }
            # Labels (Ground Truth assumption)
            labels = {
                "core_problem": record["core_problem"],
                "sub_issues": record["sub_issues"],
                "suggested_fixes": record["suggested_fixes"],
                "contradictions": record.get("contradictions", [])
            }
            
            ex = Example(**inputs, **labels).with_inputs("thread_title", "recent_messages", "latest_message")
            examples.append(ex)
            
    logger.info(f"Extracted {len(examples)} training examples from graph")
    return examples


async def optimize_extractor_job():
    """Background job to optimize the extractor using collected examples."""
    logger.info("Starting extractor optimization job...")
    try:
        # 1. Fetch training data
        trainset = await extract_resolved_threads(limit=100)
        
        if len(trainset) < 10:
            logger.info("Not enough training data yet (< 10 examples). Skipping optimization.")
            return

        # 2. Run optimization (this is blocking, so maybe run in thread params)
        # However, MIPROv2 can be heavy. We'll run it directly for now but in production 
        # this should be a separate worker.
        
        def _run_optimization():
             compile_extractor(trainset)
             
        # Offload to thread to not block async loop
        await asyncio.to_thread(_run_optimization)
        
        logger.info("Optimization job completed successfully.")
        
    except Exception as e:
        logger.error(f"Optimization job failed: {e}")

