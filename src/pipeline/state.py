# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The shared 'whiteboard' (PipelineState) that every stage reads from and writes to.
# WHY: LangGraph passes this one object from stage to stage, so a stage only returns what it
#      changed and nothing gets lost in between.
# WORKS WITH: Used by graph.py and every stage node.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
state.py — The LangGraph pipeline state.

This is THE central data structure of the entire pipeline.
Every node reads from it and writes back to it.

LangGraph's StateGraph works by:
1. You define a TypedDict with all the data fields
2. Each node function receives the current state
3. Each node returns a dict with only the fields it changed
4. LangGraph merges the updates into the state automatically

Think of it like a shared whiteboard that each stage writes on.
"""

from typing import TypedDict, Optional, Annotated
from src.models.feedback import IngestionResult
from src.models.analysis import Stage2Report
from src.models.synthesis import Stage3Output


def replace_value(old, new):
    """
    Reducer function for LangGraph state updates.
    Simply replaces the old value with the new one.
    (Default behavior, but being explicit is clearer)
    """
    return new


class PipelineState(TypedDict, total=False):
    """
    The full state of one pipeline run.
    
    Each field corresponds to what one stage produces:
    - Stage 1 fills: ingestion_result
    - Stage 2 fills: stage2_report  
    - Stage 3 fills: stage3_output
    - Stage 4 fills: review_decision
    - Stage 5 fills: output_result
    
    total=False means all fields are optional — they get filled
    as the pipeline progresses through stages.
    """

    # ── Stage 0: Input (what the user uploads) ──────────────
    # These are the raw file paths or data provided by the PM
    uploaded_files: list[str]          # Paths to uploaded files
    project_name: str                  # Company/project name for context
    project_context: str               # Brief description of the product
    project_id: str
    ahp_matrix: dict            # pairwise priority answers chosen when the run was started                    # Unique tenant workspace/project ID

    # ── Stage 1: Ingestion Output ───────────────────────────
    ingestion_result: IngestionResult

    # ── Stage 2: Analysis Output ────────────────────────────
    stage2_report: Stage2Report

    # ── Stage 3: Synthesis Output ───────────────────────────
    stage3_output: Stage3Output

    # ── Stage 4: Human Review ───────────────────────────────
    review_decision: str               # "approved" or "rejected"
    review_edits: dict                 # Any edits the PM made

    # ── Stage 5: Output Result ──────────────────────────────
    output_result: dict                # Summary of what was published

    # ── Pipeline Metadata ───────────────────────────────────
    current_stage: str                 # Which stage we're in right now
    errors: list[str]                  # Any errors that occurred
    run_id: str                        # Unique ID for this pipeline run
