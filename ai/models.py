"""Data models for the THOUGHTS.md knowledge graph system.

These models represent the cognitive architecture for capturing forum discussions
as a self-improving knowledge graph.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class LifecycleStatus(str, Enum):
    """Lifecycle status of a THOUGHT node."""
    DRAFT = "draft"           # New, needs refinement
    ACTIVE = "active"         # Refined, being used for reasoning
    SUPERSEDED = "superseded" # Replaced by newer understanding
    ARCHIVED = "archived"     # Historical, no longer relevant


class ThinkingMode(str, Enum):
    """Thinking modes for THOUGHT extraction (DSPy-inspired)."""
    ANALYTICAL = "analytical"       # Breaking down, dissecting
    SYNTHETIC = "synthetic"         # Connecting, building up
    EXPLORATORY = "exploratory"     # What-if, divergent
    EVALUATIVE = "evaluative"       # Assessing, judging
    REFLECTIVE = "reflective"       # Meta-cognitive, examining


class ContradictionStatus(str, Enum):
    """Status of a contradiction between thoughts."""
    PENDING = "pending"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
    IRRECONCILABLE = "irreconcilable"


# ============================================================================
# Core THOUGHT Models
# ============================================================================

@dataclass
class ThoughtVersion:
    """Track evolution of a THOUGHT node over time."""
    version: int
    timestamp: datetime
    changes: str                     # What changed
    trigger_source: str              # Post ID or event that triggered update
    previous_core_problem: str       # Before change
    previous_confidence: float
    reasoning: str                   # Why the change was made


@dataclass
class AttemptedSolution:
    """A solution attempt from a forum discussion."""
    description: str
    outcome: str                     # "success", "partial", "failure", "unknown"
    confidence: float                # How sure we are about the outcome
    source_post_id: str
    reported_by: str


@dataclass
class CommunityResponse:
    """A response from community member."""
    author: str
    content_summary: str
    sentiment: str                   # "helpful", "neutral", "incorrect"
    upvotes: int = 0
    is_solution_marked: bool = False


class ThoughtNode(BaseModel):
    """
    Core THOUGHT node in the knowledge graph.
    
    Represents structured understanding extracted from forum discussion(s).
    """
    # Identity
    thought_id: str = Field(description="Unique hash of core_problem + context")
    thread_id: str
    
    # Core Understanding
    core_problem: str = Field(description="Main issue being discussed")
    sub_issues: list[str] = Field(default_factory=list, description="Decomposed problems")
    context_summary: str = Field(default="", description="Background context")
    
    # Discussion Dynamics
    attempted_solutions: list[dict] = Field(default_factory=list)
    community_responses: list[dict] = Field(default_factory=list)
    suggested_fixes: list[str] = Field(default_factory=list)
    
    # Contradiction Handling
    contradictions: list[str] = Field(default_factory=list, description="Conflicting advice detected")
    contradiction_resolution: Optional[str] = None
    
    # Confidence & Quality
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    needs_clarification: bool = False
    uncertainty_areas: list[str] = Field(default_factory=list)
    
    # Pattern Recognition
    potential_pattern: str = Field(default="new", description="Known pattern or 'new'")
    related_patterns: list[str] = Field(default_factory=list)
    pattern_match_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    
    # Meta-Learning
    thinking_modes_used: list[str] = Field(default_factory=list)
    meta_observations: list[str] = Field(default_factory=list, description="Higher-level insights")
    evolution_notes: str = Field(default="", description="How understanding changed")
    
    # Lifecycle
    lifecycle_status: str = Field(default=LifecycleStatus.DRAFT.value)
    version: int = Field(default=1)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    
    # Provenance
    author: str = Field(default="unknown")
    source_posts: list[str] = Field(default_factory=list)
    
    # Embedding (for vector search)
    embedding: Optional[list[float]] = None


class Pattern(BaseModel):
    """
    A recognized pattern across multiple THOUGHTs.
    
    Patterns represent recurring problem-solution relationships.
    """
    pattern_id: str
    name: str
    description: str
    
    # Pattern Characteristics
    trigger_conditions: list[str] = Field(default_factory=list, description="When this pattern applies")
    common_symptoms: list[str] = Field(default_factory=list)
    successful_approaches: list[str] = Field(default_factory=list)
    failed_approaches: list[str] = Field(default_factory=list)
    
    # Statistics
    occurrence_count: int = 0
    success_rate: float = Field(ge=0.0, le=1.0, default=0.5)
    avg_confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    
    # Examples
    example_thought_ids: list[str] = Field(default_factory=list)
    
    # Evolution
    first_seen: datetime = Field(default_factory=datetime.now)
    last_updated: datetime = Field(default_factory=datetime.now)
    version: int = Field(default=1)
    
    # Embedding for pattern matching
    embedding: Optional[list[float]] = None


class Contradiction(BaseModel):
    """Track contradiction between two THOUGHTs or pieces of advice."""
    contradiction_id: str
    thought_a_id: str
    thought_b_id: str
    
    # Description
    description: str
    nature: str = Field(default="factual", description="factual, methodological, contextual")
    
    # Resolution
    status: str = Field(default=ContradictionStatus.PENDING.value)
    resolution: Optional[str] = None
    resolution_reasoning: Optional[str] = None
    resolved_by: Optional[str] = None  # Post ID that resolved it
    resolved_at: Optional[datetime] = None
    
    # Meta
    detected_at: datetime = Field(default_factory=datetime.now)
    detection_confidence: float = Field(ge=0.0, le=1.0, default=0.7)


class MetaLearning(BaseModel):
    """System-wide meta-learning observations."""
    observation_id: str
    category: str  # "bias", "pattern", "calibration", "dead_end"
    
    observation: str
    evidence: list[str] = Field(default_factory=list, description="Thought IDs supporting this")
    
    # Impact
    recommended_action: Optional[str] = None
    implemented: bool = False
    
    # Tracking
    created_at: datetime = Field(default_factory=datetime.now)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)


# ============================================================================
# Query/Response Models
# ============================================================================

class ForumQuestion(BaseModel):
    """Input for asking a question."""
    question: str
    context: str = ""
    thread_id: Optional[str] = None
    author: Optional[str] = None


class ForumAnswer(BaseModel):
    """Structured answer from the ForumAgent."""
    analysis: str
    solution: str
    confidence: float
    
    # Evidence
    citations: list[str] = Field(default_factory=list, description="Thread IDs")
    similar_problems: list[dict] = Field(default_factory=list)
    patterns_applied: list[str] = Field(default_factory=list)
    
    # Caveats
    caveats: list[str] = Field(default_factory=list)
    uncertainty_notes: list[str] = Field(default_factory=list)
    contradictions_found: list[str] = Field(default_factory=list)
    
    # Reasoning trace (for ReAct)
    reasoning_trace: Optional[list[dict]] = None


class FeedbackSignal(BaseModel):
    """Feedback on an answer to improve the system."""
    thought_id: str
    signal_type: str  # "helpful", "not_helpful", "incorrect", "solved"
    source: str       # "reaction", "explicit", "thread_resolved"
    
    details: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.now)


# ============================================================================
# Graph Relationship Models
# ============================================================================

@dataclass
class ThoughtRelationship:
    """Relationship between two THOUGHTs."""
    source_id: str
    target_id: str
    rel_type: str  # EVOLVES_TO, SIMILAR_TO, CONTRADICTS, SPAWNED_FROM
    
    # Metadata
    score: float = 1.0        # Similarity score, etc.
    created_at: datetime = field(default_factory=datetime.now)
    properties: dict = field(default_factory=dict)


@dataclass 
class PostToThought:
    """Relationship from a forum post to extracted THOUGHT."""
    post_id: str
    thought_id: str
    extraction_confidence: float
    extracted_at: datetime = field(default_factory=datetime.now)
