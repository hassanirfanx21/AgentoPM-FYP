# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Data shapes for what goes INTO the pipeline: one feedback item, one usage row, one
#       uploaded document, and the Stage 1 result.
# WHY: Typed (Pydantic) objects catch bad data early, so later stages never have to guess what a
#      field is called.
# WORKS WITH: Created by stage1_ingestion, read by stage2_analysis, stored through
#             services/database.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
feedback.py — Data models for Stage 1 (Ingestion).

These are the "raw material" schemas — what goes INTO the pipeline.
Every piece of feedback, usage data, or document is stored as one of these.

Design note: We keep these simple on purpose. Complex processing
happens in the pipeline nodes, not in the data models.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


# ============================================================
# Enums — the fixed categories used across the pipeline
# ============================================================

class FeedbackType(str, Enum):
    """What kind of feedback this item came from."""
    TRANSCRIPT = "transcript"     # Interview transcript
    TICKET = "ticket"             # Support ticket (Zendesk, Intercom, etc.)
    SURVEY = "survey"             # Survey response
    REVIEW = "review"             # App store review
    OTHER = "other"


class DataSource(str, Enum):
    """Where the data was uploaded from."""
    CSV_UPLOAD = "csv_upload"         # Manual CSV file
    ZENDESK_API = "zendesk_api"       # Zendesk API with comments
    INTERCOM_API = "intercom_api"     # Intercom API
    POSTHOG = "posthog"               # PostHog export
    MIXPANEL = "mixpanel"             # Mixpanel export
    MANUAL = "manual"                 # Typed in directly


# ============================================================
# Core Models
# ============================================================

class FeedbackItem(BaseModel):
    """
    A single piece of user feedback.
    
    This is the atomic unit of the whole pipeline — every complaint,
    feature request, or observation becomes one FeedbackItem.
    
    Examples:
        - "The export button doesn't work on Chrome"
        - "I wish I could filter reports by date range"
        - "Loading takes forever when I have 500+ items"
    """
    id: Optional[int] = None                   # Auto-set by database
    text: str = Field(..., description="The actual feedback text")
    feedback_type: FeedbackType = FeedbackType.TICKET
    source: DataSource = DataSource.CSV_UPLOAD
    user_email: Optional[str] = None           # Optional — may be anonymized
    created_at: Optional[datetime] = None      # When the feedback was given
    metadata: dict = Field(default_factory=dict)  # Any extra fields from CSV

    class Config:
        # Allow creating from dict (useful for pandas rows)
        from_attributes = True


class UsageDataItem(BaseModel):
    """
    Usage data for a single feature.
    
    This is what gets cross-referenced with feedback clusters in Stage 2D.
    Comes from PostHog, Mixpanel, GA4, or a plain CSV.
    
    Example:
        feature_name="btn_export_click", event_count=1523
    """
    feature_name: str = Field(..., description="Feature/event name from analytics")
    event_count: int = Field(..., description="How many times this was triggered")
    time_period: Optional[str] = None   # e.g., "last_30_days"
    unique_users: Optional[int] = None  # distinct users who triggered it (real reach)
    error_rate: Optional[float] = None  # 0-1 fraction of failures (real pain)
    metadata: dict = Field(default_factory=dict)


class DocumentItem(BaseModel):
    """
    An existing document (PRD, README, spec) uploaded for context.
    
    Used by Stage 3A (PRD Agent) to understand what already exists,
    so generated PRDs don't duplicate or contradict existing docs.
    """
    id: Optional[int] = None
    title: str
    content: str                   # Full text content
    doc_type: str = "prd"          # "prd", "readme", "spec", "other"
    source_file: Optional[str] = None   # Original filename


# ============================================================
# Ingestion Output — what Stage 1 produces
# ============================================================

class IngestionResult(BaseModel):
    """
    The complete output of Stage 1.
    This is what gets passed to Stage 2.
    """
    feedback_items: list[FeedbackItem] = Field(default_factory=list)
    usage_data: list[UsageDataItem] = Field(default_factory=list)
    documents: list[DocumentItem] = Field(default_factory=list)
    
    # Stats for the PM to see
    total_feedback_count: int = 0
    total_usage_features: int = 0
    total_documents: int = 0
    sources_used: list[str] = Field(default_factory=list)
    
    # Project Context (HLD / Architecture / Tech Stack Document)
    has_project_context: bool = False
    project_context_text: str = ""

    # Any warnings (e.g., "CSV had no 'body' column, used 'description' instead")
    warnings: list[str] = Field(default_factory=list)
