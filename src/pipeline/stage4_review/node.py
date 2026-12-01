# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The human review gate. The pipeline stops here until the PM approves, rejects or defers
#       each theme; the decisions are then saved as precedents.
# WHY: Nothing may be written to Jira, Notion or Slack without a person agreeing (EU AI Act Art.
#      14, OWASP LLM06). No AI runs here.
# WORKS WITH: Pauses via LangGraph interrupt(); resumed by main.py /pipeline/review; writes to
#             services/precedent_store.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
node.py — Module 7: Human Review Gate & Institutional Memory Ingress (Stage 4)
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend Lead) & Muneeb Rifaq (Frontend/HCI Lead)
Subsystem: Pipeline Stage 4 (Human-in-the-Loop Agency Enforcement)
Standards Alignment:
  - EU AI Act Article 14 (Mandatory Human Oversight & Agency Control)
  - OWASP LLM06 (Excessive Agency Prevention: Zero autonomous external publishing)
  - Institutional Memory: Commits PM decisions to PostgreSQL precedent database

Purpose:
--------
Serves as an immutable pause checkpoint within the LangGraph StateGraph:
  - Halts automated execution before external third-party write operations (Jira, Notion, Slack).
  - Presents PRDs, user stories, confidence ratings, and cross-conflict reports to human PM.
  - Supports granular per-cluster decisions: APPROVED, REJECTED, or DEFERRED.
  - Archives rationale into Institutional Precedent Memory (`precedent_decisions` table).

How to Debug:
-------------
- Inspect interrupt state in memory checkpointer:
  python -c "from src.pipeline.graph import build_pipeline; p = build_pipeline(); ..."
========================================================================================
"""

import logging
from langgraph.types import interrupt
from src.pipeline.state import PipelineState
from src.services.progress import update_stage


logger = logging.getLogger(__name__)


def run_review(state: PipelineState) -> dict:
    """
    Stage 4 node function — the human review gate.

    Uses LangGraph's interrupt() to pause the pipeline.
    The PM's decision becomes the return value of interrupt().

    Zero AI calls — this is purely a human decision point.
    """
    run_id = state.get("run_id", "run_default")
    update_stage(run_id, "stage4_awaiting_review", "awaiting_review", "Stage 4: Paused for PM review & approval.")

    logger.info("=" * 60)
    logger.info("STAGE 4 — HUMAN REVIEW: Waiting for PM approval...")
    logger.info("=" * 60)

    # ── Pause here — wait for human input ───────────────────
    # The interrupt() call serializes the state and pauses.
    # When the PM approves/rejects via the API, execution resumes
    # and 'review_decision' gets the value they sent.
    review_decision = interrupt(
        # This value is shown to the PM while they review
        value={
            "message": "Pipeline paused for human review. Please review the generated PRDs, tickets, and conflict report. Approve to publish to Jira/Notion, or reject to discard.",
            "current_stage": "stage4_awaiting_review",
        }
    )

    # ── Resume point — PM has made their decision ───────────
    logger.info(f"  PM decision: {review_decision}")
    update_stage(run_id, "stage4_complete", "running", "Stage 4 Complete: PM review submitted.")

    # ── Record PM decision into Precedent Memory Store ──────
    stage3_output = state.get("stage3_output")
    if stage3_output and getattr(stage3_output, "prds", None):
        try:
            from src.services.precedent_store import get_precedent_store
            pstore = get_precedent_store()
            decision_dict = review_decision if isinstance(review_decision, dict) else {"approved": bool(review_decision)}
            project_id = state.get("project_id", "default_proj")
            pstore.record_run_decisions(run_id=run_id, prds=stage3_output.prds, decisions=decision_dict, project_id=project_id)
            logger.info(f"🧠 [Precedent Store] Recorded Stage 4 PM review decisions into institutional memory (project={project_id}).")
        except Exception as e:
            logger.warning(f"⚠️ Failed to record precedents: {e}")

    return {"review_decision": review_decision, "current_stage": "stage4_complete"}
