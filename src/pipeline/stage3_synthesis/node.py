# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Stage 3 orchestrator. For each top theme it runs the PRD agent, ticket agent and why-build
#       agent in parallel, then checks all PRDs for conflicts and saves everything.
# WHY: This is the 'writing' step that produces the deliverables. It drops weak themes (noise
#      gate) and refuses to hide a failed save.
# WORKS WITH: Calls prd_agent, ticket_agent, whybuild_agent, conflict_agent; saves through
#             services/database.py; output goes to the review gate.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
node.py — Modules 5, 6 & 9: Multi-Agent Synthesis Engine (Stage 3 Orchestrator)
========================================================================================
Lead Owner: Hassan Irfan (AI/LLM Lead)
Subsystem: Pipeline Stage 3 (Multi-Agent Synthesis Engine)
Standards Alignment:
  - OWASP LLM01: Input Isolation (<prd_summary>, <feature_theme> tags)
  - OWASP LLM05: Pydantic Schema Validation & Sanitization
  - OWASP LLM09: Anti-Hallucination & HLD Grounding Guardrail (Critical Module Check)
  - OWASP LLM10: Token Cost Optimization (Batched multi-PRD cross-conflict detector)

Purpose:
--------
Orchestrates generative LLM agents to convert Stage 2 intelligence into sprint-ready deliverables:
  - 3A: PRD Agent (RTCE Framework, 8-Section PRD with Confidence Ledger & Precedents)
  - 3B: Ticket Agent (Jira Epics + User Stories with Given/When/Then Acceptance Criteria & 4-Factor Rubric)
  - 3C: Why-Build Agent (Engineer-facing justification, technical debt, and cost of inaction)
  - 3D: Conflict Agent (Batched cross-PRD architectural contradiction and shared table contention)

How to Debug:
-------------
- Test PRD generation: python -c "from src.pipeline.stage3_synthesis.prd_agent import generate_prd; ..."
- Test conflict detection: python -c "from src.pipeline.stage3_synthesis.conflict_agent import detect_conflicts; ..."
========================================================================================
"""

import logging
import time
from src.pipeline.state import PipelineState
from src.pipeline.stage3_synthesis.prd_agent import generate_prd
from src.pipeline.stage3_synthesis.ticket_agent import generate_tickets
from src.pipeline.stage3_synthesis.whybuild_agent import generate_whybuild
from src.pipeline.stage3_synthesis.conflict_agent import detect_conflicts

from src.config import settings
from src.models.synthesis import Stage3Output
from src.services.progress import update_stage

logger = logging.getLogger(__name__)



def _ensure_saved(prds: list, saved: dict) -> None:
    """Never report "stored" when nothing was written: a silent failure here once left the review page empty."""
    if saved.get("error") or (prds and saved.get("prds_saved", 0) != len(prds)):
        raise RuntimeError(
            f"Stage 3 generated {len(prds)} PRDs but only {saved.get('prds_saved', 0)} could be saved to the database "
            f"({saved.get('error', 'unknown error')}). Fix the database problem and re-run."
        )


def run_synthesis(state: PipelineState) -> dict:
    """
    Stage 3 orchestrator — generates all PM deliverables.
    
    Reads: state["stage2_report"] (ranked clusters from Stage 2)
    Writes: state["stage3_output"] (PRDs, tickets, docs, conflicts)
    """
    run_id = state.get("run_id", "")
    update_stage(run_id, "stage3_synthesis", "running", "Stage 3: Generating PRDs, Jira tickets, and Why-Build docs...")

    logger.info("=" * 60)
    logger.info("STAGE 3 — SYNTHESIS: Starting...")
    logger.info("=" * 60)
    
    report = state.get("stage2_report")
    project_context = state.get("project_context", "")
    
    if not report or not report.clusters:
        logger.warning("No clusters to synthesize!")
        update_stage(run_id, "stage3_complete", "running", "Stage 3: Completed (no clusters).")
        return {
            "stage3_output": Stage3Output(),
            "current_stage": "stage3_complete"
        }
    
    # Only generate for top-N clusters (configurable in .env)
    top_n = settings.TOP_N_CLUSTERS
    top_clusters = report.clusters[:top_n]

    # ── NOISE GATE ───────────────────────────────────────────
    # Clusters below MIN_SCORE_THRESHOLD are noise (praise, pricing
    # questions, off-topic items). Skip them entirely — no PRD,
    # no Jira tickets, no Notion pages. Default threshold = 4.0 / 10.
    threshold = settings.MIN_SCORE_THRESHOLD
    actionable = [c for c in top_clusters if c.priority_score >= threshold]
    skipped    = [c for c in top_clusters if c.priority_score < threshold]

    for c in skipped:
        logger.info(
            f"  🚫 NOISE GATE: Skipping '{c.theme_name}' "
            f"(score {c.priority_score:.1f} < {threshold} threshold)"
        )

    if not actionable:
        logger.warning("All clusters filtered by noise gate. Nothing to synthesize.")
        return {
            "stage3_output": Stage3Output(),
            "current_stage": "stage3_complete"
        }

    logger.info(
        f"Generating deliverables for {len(actionable)}/{len(top_clusters)} "
        f"clusters (noise gate removed {len(skipped)})..."
    )

    from concurrent.futures import ThreadPoolExecutor

    # ════════════════════════════════════════════════════════
    # STEP 3A: PRD GENERATION (Concurrent Batching)
    # ════════════════════════════════════════════════════════
    run_id = state.get("run_id", "")
    project_id = state.get("project_id", "default_proj")

    # Extract HLD / Project Context from state or ingestion_result
    ingestion = state.get("ingestion_result")
    hld_text = ""
    if ingestion and getattr(ingestion, "has_project_context", False):
        hld_text = getattr(ingestion, "project_context_text", "")
    # NOTE: the free-text product description is NOT an architecture document, so it must never
    # switch on story-point estimation or be presented as architecture context.

    def _gen_prd_task(c):
        try:
            update_stage(run_id, "stage3_synthesis", "running", f"Stage 3: Synthesizing PRD for '{c.theme_name}'...")
            res = generate_prd(c, project_context, run_id=run_id, project_id=project_id, hld_text=hld_text)
            time.sleep(0.3)
            return res
        except Exception as e:
            logger.error(f"  ❌ Unhandled error in PRD task for '{c.theme_name}': {e}")
            from src.pipeline.stage3_synthesis.prd_agent import build_fallback_prd
            return build_fallback_prd(
                c,
                {"confidence_ledger": "", "mention_count": c.mention_count, "unique_users_count": 0},
                "",
                list(getattr(c, "evidence_sample", []) or [])
            )

    from src.services.llm import get_llm_concurrency
    workers = get_llm_concurrency()

    def _gen_whybuild_task(c):
        try:
            update_stage(run_id, "stage3_synthesis", "running", f"Stage 3: Generating Why-Build doc for '{c.theme_name}'...")
            res = generate_whybuild(c, total_items=getattr(report, 'total_feedback_items', 0))
            time.sleep(0.3)
            return res
        except Exception as e:
            logger.error(f"  ❌ Unhandled error in Why-Build task for '{c.theme_name}': {e}")
            from src.models.synthesis import WhyBuildDoc
            return WhyBuildDoc(
                cluster_id=c.id,
                content=f"# Why Build: {c.theme_name}\n\n> ⚠️ **AUTO-GENERATED PLACEHOLDER** — the AI could not write "
                        f"this justification. Known facts: {c.mention_count} feedback mention(s)."
            )

    

    # Why-Build docs only need the cluster, not the PRD, so they are generated at the same time.

    with ThreadPoolExecutor(max_workers=workers) as executor:
        prd_futures = [executor.submit(_gen_prd_task, c) for c in actionable]
        wb_futures = [executor.submit(_gen_whybuild_task, c) for c in actionable]
        prds = [f.result() for f in prd_futures]
        whybuild_docs = [f.result() for f in wb_futures]
    
    logger.info(f"  ✅ Generated {len(prds)} PRDs")
    

    # ════════════════════════════════════════════════════════
    # STEP 3B: TICKET GENERATION (Concurrent Batching)
    # ════════════════════════════════════════════════════════
    logger.info("─── 3B: Generating Jira tickets (Concurrent Batching) ───")
    if hld_text:
        logger.info("  📌 HLD Project Context detected — Story Point Rubric evaluation ENABLED.")
    else:
        logger.info("  ⚠️  No HLD Project Context — Story Point estimation SKIPPED per contingency rule.")
    
    cluster_by_id = {c.id: c for c in actionable}

    def _evidence_for(cluster_id: int) -> list[tuple[int, str]]:
        """Strongest (most frustrated) feedback rows of a theme: the pool stories may cite."""
        c = cluster_by_id.get(cluster_id)
        if not c:
            return []
        ranked = sorted(c.members, key=lambda m: m.sentiment_score, reverse=True)
        return [(m.feedback_item_id, m.text) for m in ranked[:12]]

    def _gen_tickets_task(p):
        try:
            update_stage(run_id, "stage3_synthesis", "running", f"Stage 3: Generating Jira user stories for '{p.cluster_theme}'...")
            res = generate_tickets(p, hld_text=hld_text, evidence=_evidence_for(p.cluster_id))
            time.sleep(0.3)
            return res
        except Exception as e:
            logger.error(f"  ❌ Unhandled error in ticket task for '{p.cluster_theme}': {e}")
            from src.models.synthesis import GeneratedTickets
            return GeneratedTickets(
                cluster_id=p.cluster_id,
                prd_id=p.id,
                epic_summary=f"[PLACEHOLDER] {p.cluster_theme}"[:250],
                epic_description="AUTO-GENERATED PLACEHOLDER: the AI could not draft user stories. "
                                 "Write them manually or re-run the pipeline before publishing.",
                source_feedback_ids=[fid for fid, _ in _evidence_for(p.cluster_id)[:5]],
                stories=[]
            )

    with ThreadPoolExecutor(max_workers=workers) as executor:
        all_tickets = list(executor.map(_gen_tickets_task, prds))
    
    logger.info(f"  ✅ Generated tickets for {len(all_tickets)} features")
    
    # ════════════════════════════════════════════════════════
    # STEP 3C: WHY-BUILD DOCUMENTS (Concurrent Batching)
    # ════════════════════════════════════════════════════════
    logger.info(f"  ✅ Generated {len(whybuild_docs)} Why-Build docs")
    
    # ════════════════════════════════════════════════════════
    # STEP 3D: CONFLICT DETECTION
    # One batched LLM call across ALL PRDs
    # ════════════════════════════════════════════════════════
    logger.info("─── 3D: Checking for cross-PRD conflicts ───")
    
    conflict_report = detect_conflicts(prds)
    
    # ── Build the complete Stage 3 output ───────────────────
    output = Stage3Output(
        prds=prds,
        tickets=all_tickets,
        whybuild_docs=whybuild_docs,
        conflict_report=conflict_report
    )
    
    # ── Save deliverables persistently to database ─────────
    # Guarantees that even if Notion/Jira are not yet connected,
    # all PRDs, Jira epics, user stories, and why-build docs are stored.
    from src.services.database import save_stage3_deliverables
    saved = save_stage3_deliverables(
        run_id=run_id,
        prds=prds,
        tickets=all_tickets,
        whybuild_docs=whybuild_docs,
        conflict_report=conflict_report
    )
    _ensure_saved(prds, saved)

    # ── Summary ─────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STAGE 3 — SYNTHESIS COMPLETE!")
    logger.info(f"  PRDs generated: {len(prds)}")
    logger.info(f"  Ticket sets: {len(all_tickets)}")
    total_stories = sum(len(t.stories) for t in all_tickets)
    logger.info(f"  Total stories: {total_stories}")
    logger.info(f"  Why-Build docs: {len(whybuild_docs)}")
    logger.info(f"  Conflicts found: {'Yes' if conflict_report.has_conflicts else 'No'}")
    logger.info("=" * 60)
    
    update_stage(
        run_id,
        "stage3_complete",
        "running",
        f"Stage 3 Synthesis Complete: Generated {len(prds)} PRDs, {total_stories} Jira stories. Stored in database."
    )

    return {
        "stage3_output": output,
        "current_stage": "stage3_complete"
    }
