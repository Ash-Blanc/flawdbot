import dspy
from dspy import ChainOfThought, Example, predict, MIPROv2, BootstrapFewShot
from config import settings
import logging

logger = logging.getLogger(__name__)

# Configure LM with Mistral AI
lm = dspy.Mistral(
    model="mistral-large-latest",
    api_key=settings.mistral_api_key,
)
dspy.settings.configure(lm=lm)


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
    potential_pattern: str = dspy.OutputField(desc="known pattern name or 'new'")
    related_patterns: list[str] = dspy.OutputField(desc="similar patterns from graph")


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


class ThoughtMetric:
    """Evaluate quality of extracted thoughts for DSPy optimization."""

    def __call__(self, example, pred, trace=None):
        """Score thought extraction quality."""
        score = 0.0

        # Core problem extraction (40%)
        if pred.core_problem and len(pred.core_problem) > 10:
            score += 0.4

        # Sub-problems (20%)
        if pred.sub_issues and len(pred.sub_issues) > 0:
            score += 0.2

        # Suggested fixes (20%)
        if pred.suggested_fixes and len(pred.suggested_fixes) > 0:
            score += 0.2

        # Confidence calibration (10%)
        if 0.0 <= pred.confidence <= 1.0:
            score += 0.1

        # Pattern recognition (10%)
        if pred.potential_pattern:
            score += 0.1

        return score


# Optimizer - will be compiled once we have training examples
optimizer = MIPROv2(metric=ThoughtMetric(), auto="medium")

# Global compiled program (None until training)
compiled_extract_program = None


def compile_extractor(trainset):
    """Compile the extractor with training examples."""
    global compiled_extract_program
    logger.info(f"Compiling extractor with {len(trainset)} examples")
    compiled_extract_program = optimizer.compile(extract_program, trainset=trainset)
    return compiled_extract_program


def get_extractor():
    """Get the best available extractor (compiled or base)."""
    return compiled_extract_program if compiled_extract_program else extract_program