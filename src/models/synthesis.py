# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Data shapes for Stage 3 output: PRD, Jira stories (with the 4-factor rubric and the points
#       map), why-build doc, conflict report, precedent entry.
# WHY: These are the deliverables the PM reviews and that get published to Jira/Notion, so their
#      structure must be strict. It also holds the rubric-sum -> story-points conversion (using
#      the calibrated map in rubric_calibration.json).
# WORKS WITH: Filled by the stage3_synthesis agents, saved by services/database.py, rendered by
#             the frontend review/PRD pages, scored by the evaluation (C5).
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
synthesis.py — Data models for Stage 3 (Synthesis) output.

These are the deliverables — what the PM reviews and what goes to Jira/Notion.
"""

from pydantic import BaseModel, Field
from typing import Optional


from enum import Enum


# ============================================================
# Institutional Decision Memory / Precedent Models
# ============================================================

class PrecedentStatus(str, Enum):
    """Status of a feature proposal from a historical run."""
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DEFERRED = "DEFERRED"
    SHIPPED = "SHIPPED"


class PrecedentEntry(BaseModel):
    """
    A historical decision entry stored in the Precedent Memory Engine.
    """
    id: str                                    # Unique ID (e.g., prec_123)
    theme_name: str                            # Feature / Cluster theme name
    summary: str                               # High level feature summary
    status: PrecedentStatus                    # Decision status
    decision_reason: str = ""                  # Rationale for approval/rejection/deferral
    run_id: str = ""                           # Run ID when decision was made
    created_at: str = ""                       # Timestamp ISO string
    mention_count_at_decision: int = 0         # User complaint volume when decided
    priority_score_at_decision: float = 0.0    # Priority score when decided
    jira_epic_key: Optional[str] = None        # Existing Jira Epic key if shipped/approved


# ============================================================
# PRD (Product Requirements Document)
# ============================================================

class GeneratedPRD(BaseModel):
    """
    An auto-generated PRD based on a feedback cluster.
    """
    id: Optional[int] = None
    cluster_id: int                           # Which cluster this PRD is for
    cluster_theme: str                        # Theme name for easy reference
    priority_score: float = 0.0
    
    # ── Institutional Precedent Alert ──────────────────────
    precedent_alert: Optional[str] = None      # Historical precedent warning callout if found
    
    # ── Confidence Ledger & Evidence Metrics ──────────────
    confidence_score: float = 0.0               # 0.0 to 1.0 signal strength
    confidence_tier: str = "Medium"            # "HIGH", "MEDIUM", "LOW"
    confidence_ledger: str = ""                # Formatted markdown callout summary
    mention_count: int = 0
    unique_users_count: int = 0
    
    # The 8 PRD sections
    problem_statement: str = ""
    goals: str = ""
    non_goals: str = ""
    proposed_solution: str = ""
    success_metrics: str = ""
    user_stories: str | list[str] = ""
    open_questions: str | list[str] = ""
    evidence_quotes: list[str] = Field(default_factory=list)
    # Ids (F<n>) of the real feedback rows behind the evidence quotes: the traceability link
    evidence_feedback_ids: list[int] = Field(default_factory=list)

    def model_post_init(self, __context):
        """Format list fields into bulleted strings if LLM returns a list."""
        if isinstance(self.user_stories, list):
            self.user_stories = "\n".join(f"- {s}" for s in self.user_stories)
        if isinstance(self.open_questions, list):
            self.open_questions = "\n".join(f"- {q}" for q in self.open_questions)
    
    # Full rendered PRD (all sections combined)
    full_text: str = ""


# ============================================================
# Jira Tickets
# ============================================================

# ── Rubric sum -> Fibonacci story points ─────────────────────────────────────────────────────────────
_DEFAULT_EDGES = [(5, 1), (7, 2), (9, 3), (11, 5)]     # sum <= edge -> points; anything higher -> 8
_calibration_cache: dict = {}


def _load_calibration() -> list:
    """
    Edges come from rubric_calibration.json when present (fitted on real team estimates by
    evaluation/calibration/fit_rubric_map.py, monotonic and Fibonacci-snapped), else the hand-made defaults.
    File format: {"edges": [[sum, points], ...], "above": points_for_larger_sums}.
    """
    import json
    import os
    from pathlib import Path
    path = Path(os.getenv("RUBRIC_CALIBRATION_PATH") or Path(__file__).with_name("rubric_calibration.json"))
    key = (str(path), path.stat().st_mtime if path.exists() else None)
    if key in _calibration_cache:
        return _calibration_cache[key]
    edges, above = list(_DEFAULT_EDGES), 8
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            e = [(int(a), int(b)) for a, b in data["edges"]]
            if e and all(e[i][0] < e[i + 1][0] and e[i][1] <= e[i + 1][1] for i in range(len(e) - 1)):   # monotonic
                edges, above = e, int(data.get("above", 8))
        except Exception:
            pass                       # a damaged file must never break story generation: fall back to the defaults
    _calibration_cache.clear()
    _calibration_cache[key] = (edges, above)
    return _calibration_cache[key]


def points_for_rubric_sum(total_score: int) -> int:
    edges, above = _load_calibration()
    for limit, pts in edges:
        if total_score <= limit:
            return pts
    return above



class JiraStory(BaseModel):
    """A single Jira Story (child of an Epic) with Fibonacci story point rubric."""
    summary: str                              # Story title
    user_story: str = ""                      # "As a <role>, I want <means>, so that <end>" (QUS well-formed)
    acceptance_criteria: list[str] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)  # ["frontend", "backend", "qa"]
    dependency_notes: str = ""                # What must be done first
    # Real feedback rows that motivated this story (ids refer to the run's feedback table)
    source_feedback_ids: list[int] = Field(default_factory=list)
    
    # ── 4-Factor Story Point Rubric (1-3 scale each) ───────
    ac_complexity: int = 1         # 1: Simple AC, 3: Complex validation/edge cases
    technical_unknowns: int = 1    # 1: High clarity, 3: Architecture uncertainty
    system_dependencies: int = 1   # 1: Isolated, 3: Touches 3+ systems/DB
    unfamiliar_tech: int = 1       # 1: Standard stack, 3: New tech/research
    
    # ── Derived Fibonacci Story Points & Time (Set ONLY if HLD context is present) ──
    rubric_reasoning: str = ""                  # AI's one-line justification for the 4 ratings
    story_points: Optional[int] = None          # 1, 2, 3, 5, 8
    derived_days: Optional[float] = None        # Calculated: story_points * 0.5d
    time_estimate: Optional[str] = None         # Formatted string: "3 Story Points (Est. 1.5d)"

    def compute_rubric(self):
        """Compute auditable Fibonacci Story Points and derived calendar time."""
        total_score = self.ac_complexity + self.technical_unknowns + self.system_dependencies + self.unfamiliar_tech
        
        self.story_points = points_for_rubric_sum(total_score)

        self.derived_days = round(self.story_points * 0.5, 1)
        self.time_estimate = f"{self.story_points} Story Points (Est. {self.derived_days} days @ 0.5d/pt)"
        
        # Ensure point label is present
        pt_label = f"points:{self.story_points}"
        if pt_label not in self.labels:
            self.labels.append(pt_label)


class GeneratedTickets(BaseModel):
    """
    Epic + Stories for one feature.
    
    Design decision: No Task-tier below Story — deliberately scoped out
    as extra complexity without much extra demo value.
    """
    id: Optional[int] = None
    cluster_id: int
    prd_id: Optional[int] = None
    
    # The Epic
    epic_summary: str = ""                    # e.g., "Fix Export Flow Issues"
    epic_description: str = ""
    epic_priority: str = "Medium"             # High, Medium, Low
    epic_labels: list[str] = Field(default_factory=list)
    source_feedback_ids: list[int] = Field(default_factory=list)   # evidence behind the whole epic
    
    # 3-5 Stories under this Epic
    stories: list[JiraStory] = Field(default_factory=list)


# ============================================================
# Why-Build-This Document
# ============================================================

class WhyBuildDoc(BaseModel):
    """
    Engineer-facing document explaining WHY this feature matters.
    
    Different persona from PRD — written for developers, uses exact
    user quotes, explains implementation priorities.
    """
    id: Optional[int] = None
    cluster_id: int
    prd_id: Optional[int] = None
    content: str = ""   # Full markdown text


# ============================================================
# Conflict Report
# ============================================================

class ConflictItem(BaseModel):
    """A single detected conflict between two PRDs."""
    prd_a_theme: str
    prd_b_theme: str
    conflict_description: str
    recommended_resolution: str


class ConflictReport(BaseModel):
    """
    Cross-PRD conflict report.
    
    Created ONLY if Stage 3D actually found a conflict this run.
    Never generates an empty artifact.
    """
    has_conflicts: bool = False
    conflicts: list[ConflictItem] = Field(default_factory=list)
    summary: str = ""


# ============================================================
# Stage 3 Complete Output
# ============================================================

class Stage3Output(BaseModel):
    """Everything Stage 3 produces — ready for human review."""
    prds: list[GeneratedPRD] = Field(default_factory=list)
    tickets: list[GeneratedTickets] = Field(default_factory=list)
    whybuild_docs: list[WhyBuildDoc] = Field(default_factory=list)
    conflict_report: Optional[ConflictReport] = None
