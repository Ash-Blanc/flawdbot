"""ForumAgent - Senior community member with graph reasoning."""
import dspy
from dspy import ChainOfThought, ReAct
from ai.dspy_modules import ForumAgentResponse, forum_agent
from ai.kg import (
    driver,
    find_similar_thoughts,
    get_pattern,
    get_all_patterns,
    search_graph,
    check_for_contradictions,
    record_feedback,
)
from config import settings
import logging

logger = logging.getLogger(__name__)


class ForumAgent:
    """
    Agent that acts as a senior community member.

    Uses graph reasoning to provide evidence-backed responses
    based on historical discussions and patterns.
    """

    def __init__(self):
        self.driver = driver
        self.response_module = forum_agent

    async def answer_question(
        self,
        question: str,
        context: str = "",
        max_similar: int = 5,
        min_confidence: float = 0.6
    ) -> dict:
        """
        Answer a forum question using graph reasoning.

        Args:
            question: The user's question
            context: Additional context (thread history, etc.)
            max_similar: Max similar problems to retrieve
            min_confidence: Min confidence threshold for using patterns

        Returns:
            Dict with: analysis, solution, confidence, citations, caveats
        """
        # Step 1: Search graph for similar problems
        similar_problems = await self._find_similar_problems(question, max_similar)

        # Step 2: Identify relevant patterns
        patterns = await self._identify_patterns(similar_problems, min_confidence)

        # Step 3: Generate response using DSPy
        response = self.response_module(
            question=question,
            similar_problems=similar_problems,
            patterns=patterns,
            context=context,
        )

        result = {
            "analysis": response.analysis,
            "solution": response.solution,
            "confidence": response.confidence,
            "citations": response.citations,
            "caveats": response.caveats,
        }

        logger.info(f"Answered question with confidence {response.confidence:.2f}")
        return result

    async def _find_similar_problems(self, question: str, limit: int) -> list[dict]:
        """Find similar problems in the knowledge graph."""
        async with self.driver.session() as session:
            results = await session.execute_read(find_similar_thoughts, question, limit)

        # Results are already simple dicts from ai.kg.find_similar_thoughts
        similar = [
            {
                "thought_id": r.get("thought_id"),
                "thread_id": r.get("thread_id"),
                "core_problem": r.get("core_problem"),
                "confidence": r.get("confidence", 0.5),
                "suggested_fixes": r.get("suggested_fixes", []),
                "pattern": r.get("pattern"),
                "score": r.get("score"),
            }
            for r in results
        ]

        logger.info(f"Found {len(similar)} similar problems")
        return similar

    async def _identify_patterns(self, similar_problems: list[dict], min_conf: float) -> list[dict]:
        """Extract high-confidence patterns from similar problems."""
        patterns = []

        async with self.driver.session() as session:
            all_patterns = await session.execute_read(get_all_patterns)

        # Filter by confidence and build pattern info
        for pattern_data in all_patterns:
            pattern_name = pattern_data["pattern"]
            frequency = pattern_data["frequency"]

            # Check if this pattern appears in similar problems
            relevant = any(
                p.get("potential_pattern") == pattern_name
                for p in similar_problems
            )

            if relevant and frequency >= min_conf:
                # Get examples of this pattern
                async with self.driver.session() as session:
                    examples = await session.execute_read(get_pattern, pattern_name)

                patterns.append({
                    "name": pattern_name,
                    "frequency": frequency,
                    "examples": examples[:3],  # Top 3 examples
                })

        logger.info(f"Identified {len(patterns)} relevant patterns")
        return patterns

    # ------------------------------------------------------------------
    # Tool-like helper methods for ReAct and external callers
    # ------------------------------------------------------------------

    async def search_similar_problems(self, query: str, limit: int = 5) -> list[dict]:
        """Tool: search_similar_problems(query, limit) → list of similar THOUGHTs."""
        return await self._find_similar_problems(query, limit)

    async def get_pattern_examples(self, pattern_name: str) -> list[dict]:
        """Tool: get_pattern_examples(pattern_name) → example THOUGHTs for a pattern."""
        async with self.driver.session() as session:
            examples = await session.execute_read(get_pattern, pattern_name)
        return examples

    async def check_contradictions(self, claim: str, thought_id: str | None = None) -> list[dict]:
        """Tool: check_contradictions(claim) → possibly conflicting THOUGHTs.

        If thought_id is provided, it will be excluded from matches when supported
        by the underlying graph function.
        """
        async with self.driver.session() as session:
            # When no thought_id is known yet, use an empty string placeholder
            results = await session.execute_read(
                check_for_contradictions,
                thought_id or "",
                claim,
            )
        return results

    async def store_learning(self, thought_id: str, signal_type: str, source: str = "explicit") -> None:
        """Tool: store_learning(observation) via feedback signals.

        This is a thin wrapper over record_feedback so higher layers can
        inform the graph about whether an answer was helpful.
        """
        async with self.driver.session() as session:
            await session.execute_write(record_feedback, thought_id, signal_type, source)

    async def get_pattern_summary(self, pattern_name: str) -> dict:
        """Get detailed summary of a specific pattern."""
        async with self.driver.session() as session:
            examples = await session.execute_read(get_pattern, pattern_name)

        if not examples:
            return {"error": "Pattern not found"}

        # Aggregate information
        solutions = []
        confidences = []

        for ex in examples:
            solutions.extend(ex.get("suggested_fixes", []))
            confidences.append(ex.get("confidence", 0.5))

        # Find most common solutions
        from collections import Counter
        top_solutions = Counter(solutions).most_common(5)

        return {
            "pattern_name": pattern_name,
            "occurrences": len(examples),
            "avg_confidence": sum(confidences) / len(confidences),
            "top_solutions": [{"solution": s, "count": c} for s, c in top_solutions],
            "examples": examples[:3],
        }

    async def search_knowledge(self, query: str, limit: int = 10) -> list[dict]:
        """Search the knowledge graph."""
        async with self.driver.session() as session:
            results = await session.execute_read(search_graph, query, limit)

        return [
            {
                "thought_id": r.get("thought_id"),
                "thread_id": r.get("thread_id"),
                "core_problem": r.get("core_problem"),
                "confidence": r.get("confidence", 0.5),
                "pattern": r.get("pattern"),
                "score": r.get("score", 1.0),
            }
            for r in results
        ]


class ReactForumAgent(ForumAgent):
    """
    Enhanced ForumAgent using ReAct for complex reasoning.

    Can take multiple reasoning steps:
    - Search graph
    - Analyze patterns
    - Ask clarifying questions
    - Refine understanding
    """

    def __init__(self):
        super().__init__()
        self.react_module = ReAct(
            "question, context -> thought, action, observation, answer"
        )

    async def answer_with_reasoning(
        self,
        question: str,
        context: str = "",
        max_steps: int = 3
    ) -> dict:
        """
        Answer using multi-step reasoning.

        Args:
            question: User's question
            context: Additional context
            max_steps: Max reasoning steps

        Returns:
            Dict with reasoning trace and final answer
        """
        reasoning_trace = []

        for step in range(max_steps):
            # Get current state
            if step == 0:
                current_context = context
            else:
                # Add previous observations
                current_context = "\n".join(
                    [f"Step {i}: {t['observation']}" for i, t in enumerate(reasoning_trace)]
                )

            # Use ReAct to decide next action
            result = self.react_module(
                question=question,
                context=current_context,
            )

            reasoning_trace.append({
                "step": step + 1,
                "thought": result.thought,
                "action": result.action,
                "observation": result.observation,
            })

            # If we have a final answer, break
            if result.answer and len(result.answer) > 10:
                logger.info(f"Got answer after {step + 1} reasoning steps")
                return {
                    "answer": result.answer,
                    "reasoning_trace": reasoning_trace,
                    "steps_taken": step + 1,
                }

        # Fallback to standard answer if no answer found
        logger.warning("ReAct didn't produce answer, falling back to standard")
        return await self.answer_question(question, context)


# Singleton instance
forum_agent_instance = ForumAgent()
react_forum_agent_instance = ReactForumAgent()
