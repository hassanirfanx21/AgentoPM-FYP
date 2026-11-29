# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Keeps the current stage and message of each running pipeline in memory.
# WHY: Lets the frontend show 'Finding themes...' instead of a frozen spinner.
# WORKS WITH: Written by every stage; read by main.py /pipeline/status.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
progress.py — Real-time pipeline stage progress tracking service.

Tracks the granular status of each pipeline stage in-memory so that
the frontend status polling endpoint returns the exact current stage
and human-readable progress messages.
"""

import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# In-memory store: run_id -> { "stage": str, "status": str, "message": str, "details": dict }
_progress_store: Dict[str, Dict[str, Any]] = {}


def update_stage(
    run_id: str,
    stage: str,
    status: str = "running",
    message: str = "",
    details: Optional[Dict[str, Any]] = None
) -> None:
    """
    Update the current stage and progress message for a pipeline run.
    
    Args:
        run_id: The unique run identifier
        stage: Stage code, e.g. "stage1_ingestion", "stage1_complete", "stage2_analysis", etc.
        status: "running" | "awaiting_review" | "completed" | "error"
        message: Human-readable description of current work
        details: Optional dict of metrics/counts (e.g. items parsed, clusters found)
    """
    if not run_id:
        return

    if run_id not in _progress_store:
        _progress_store[run_id] = {}

    _progress_store[run_id]["stage"] = stage
    _progress_store[run_id]["status"] = status
    if message:
        _progress_store[run_id]["message"] = message
    if details is not None:
        _progress_store[run_id]["details"] = details

    logger.info(f"📍 [Pipeline Progress] Run {run_id} | Stage: {stage} ({status}) — {message}")


def get_stage(run_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve the current stage and progress details for a run."""
    return _progress_store.get(run_id)


def clear_stage(run_id: str) -> None:
    """Remove progress state for a run."""
    _progress_store.pop(run_id, None)
