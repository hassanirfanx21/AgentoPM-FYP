# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Data shapes for Stage 2 output: a scored cluster (theme), its RICE numbers, its usage
#       label and the Stage 2 report.
# WHY: Gives Stage 3 one clean, validated object per theme to write a PRD from.
# WORKS WITH: Built in stage2_analysis/node.py, consumed by stage3_synthesis, shown by the
#             frontend backlog.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
analysis.py — Data models for Stage 2 (Analysis).

These represent the output of clustering, scoring, and usage matching.
They are the "processed intelligence" that Stage 3 uses to write PRDs.
"""

from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


# ============================================================
# Enums for Stage 2 outputs
# ============================================================

class BusinessImpact(str, Enum):
    """
    How critical this cluster is to the product's core value.
    Determined by 1 LLM call per cluster (Stage 2C).
    """
    CORE_WORKFLOW = "CORE_WORKFLOW"   # Breaks the main thing users pay for
    GROWTH = "GROWTH"                 # Important for growth, not core
    NICE_TO_HAVE = "NICE_TO_HAVE"  # Would be nice, not critical


class UsageLabel(str, Enum):
    """
    The 6-category usage label from Stage 2D.
    Combines complaint frequency with actual product usage data.
    
    The _UNVERIFIED suffix means no usage data was found for this feature
    (maybe it was never instrumented) — NOT that usage is zero.
    """
    URGENT_FIX = "URGENT_FIX"                     # High complaints + High usage
    REDESIGN_OR_CUT = "REDESIGN_OR_CUT"           # High complaints + Low usage
    KEEP = "KEEP"                                  # Low complaints + High usage
    LOW_PRIORITY = "LOW_PRIORITY"                  # Low complaints + Low usage
    URGENT_FIX_UNVERIFIED = "URGENT_FIX_UNVERIFIED"       # High complaints, no usage data
    LOW_PRIORITY_UNVERIFIED = "LOW_PRIORITY_UNVERIFIED"    # Low complaints, no usage data


class Confidence(str, Enum):
    """How confident we are in this cluster's scoring."""
    HIGH = "HIGH"       # All data sources present
    MEDIUM = "MEDIUM"   # Missing usage data
    LOW = "LOW"         # Very few feedback items


# ============================================================
# Core Analysis Models
# ============================================================

class ClusterMember(BaseModel):
    """A single feedback item assigned to a cluster."""
    feedback_item_id: int
    text: str
    sentiment_score: float = 0.0   # From local classifier (0-1, higher = more negative)


class ScoredCluster(BaseModel):
    """
    A fully processed cluster — the main unit of Stage 2's output.
    
    This is what the PM sees in the dashboard and what Stage 3 
    uses to generate PRDs.
    """
    id: int
    theme_name: str                           # LLM-generated name (e.g., "Export Flow Issues")
    description: str                          # LLM-generated 1-2 sentence summary
    mention_count: int                        # How many feedback items in this cluster
    
    # Scoring components
    frequency_score: float = 0.0              # (cluster_size / total) * 10
    sentiment_score: float = 0.0              # Average of all members' sentiment
    business_impact: BusinessImpact = BusinessImpact.NICE_TO_HAVE
    priority_score: float = 0.0               # Final: freq*0.35 + sent*0.35 + biz*0.30
    
    # Usage cross-reference
    usage_label: UsageLabel = UsageLabel.LOW_PRIORITY_UNVERIFIED
    matched_feature: Optional[str] = None     # Feature name from usage data, or null
    usage_count: Optional[int] = None         # Usage count if matched
    usage_users: Optional[int] = None         # Distinct users of the matched feature
    usage_error_rate: Optional[float] = None  # Failure rate (0-1) of the matched feature
    usage_match_sim: Optional[float] = None   # How well the feature name matched the theme (0-1)

    # Evidence quality (deterministic, see stage2_analysis/evidence.py)
    distinct_count: int = 0                   # Mentions after merging near-identical complaints
    coherence: float = 0.0                    # How tightly the members belong together (0-1)
    confidence_parts: dict = Field(default_factory=dict)
    effort_source: str = "heuristic"           # 'heuristic' or 'story_points'
    
    # Confidence & evidence
    confidence: Confidence = Confidence.MEDIUM
    evidence_sample: list[str] = Field(default_factory=list)  # Top quotes for PM
    
    # Members
    members: list[ClusterMember] = Field(default_factory=list)

    # Keywords from c-TF-IDF (before LLM naming)
    keywords: list[str] = Field(default_factory=list)

    # RICE & AHP Prioritization (FYDP-I Oct 2026 update)
    reach_score: float = 0.0                  # Reach metric (0-10)
    impact_score: float = 0.0                 # Impact metric (0-10)
    confidence_score: float = 0.0             # Confidence metric (0-1.0)
    effort_score: float = 0.0                 # Effort metric (1-10)
    base_rice_score: float = 0.0              # (Reach * Impact * Confidence) / Effort
    ahp_priority_score: float = 0.0           # Dynamically weighted priority via AHP


# ============================================================
# Stage 2 Final Report — the JSON handoff to Stage 3
# ============================================================

class Stage2Report(BaseModel):
    """
    The complete output of Stage 2.
    
    This JSON is the ONLY thing Stage 3 reads.
    Stage 2 and Stage 3 never share DB access directly.
    """
    sources_used: list[str] = Field(default_factory=list)     # ["transcripts", "tickets", "usage_data"]
    sources_missing: list[str] = Field(default_factory=list)  # ["usage_data"]
    total_feedback_items: int = 0
    total_clusters: int = 0
    noise_items: int = 0   # Items HDBSCAN correctly flagged as outliers
    
    # Active AHP criterion weights used for ranking
    ahp_weights: Optional[dict] = None
    
    # The ranked list of clusters (sorted by priority_score descending)
    clusters: list[ScoredCluster] = Field(default_factory=list)

