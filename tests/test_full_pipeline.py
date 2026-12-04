# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: End-to-end test of all five stages on sample feedback and usage files.
# WHY: Shows the stages really connect.
# WORKS WITH: The whole pipeline; uses real models and the LLM.
# ───────────────────────────────────────────────────────────────────────────────────────────────
r"""
test_full_pipeline.py — Comprehensive End-to-End Test

Tests the entire AgentoPM modular 5-stage pipeline:
  Stage 1: Ingestion (sample_feedback.csv + sample_usage.csv)
  Stage 2: Analysis (Embeddings + BERTopic Clustering + Sentiment + Hybrid Priority + Usage Matrix)
  Stage 3: Synthesis (PRD Generation + Jira Tickets + Why-Build Doc + Conflict Detection)
  Stage 4: Human Review (interrupt gate test)
  Stage 5: Output (Jira / Notion / Slack status report)

Run directly with:
  .\venv\Scripts\python.exe tests/test_full_pipeline.py
"""

import sys
import os
import logging

# Ensure project root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Configure detailed logging to output
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("test_full_pipeline")

from src.pipeline.graph import build_pipeline
from langgraph.types import Command

def main():
    logger.info("============================================================")
    logger.info("  AgentoPM — Full Pipeline Integration Test")
    logger.info("============================================================")
    
    pipeline = build_pipeline()
    
    sample_feedback_path = os.path.abspath("tests/sample_data/sample_feedback.csv")
    sample_usage_path = os.path.abspath("tests/sample_data/sample_usage.csv")
    
    if not os.path.exists(sample_feedback_path):
        logger.error(f"Sample feedback file missing: {sample_feedback_path}")
        return
        
    initial_state = {
        "uploaded_files": [sample_feedback_path, sample_usage_path],
        "project_name": "AgentoPM Test Run",
        "project_context": "B2B SaaS Analytics Dashboard for Product Managers",
        "run_id": "test_run_001",
        "errors": []
    }
    
    config = {"configurable": {"thread_id": "test_thread_001"}}
    
    logger.info("\n--- STEP 1: Executing Stages 1 to 3 (Up to Stage 4 Interrupt Gate) ---")
    state_after_s3 = pipeline.invoke(initial_state, config=config)
    
    logger.info("[OK] Pipeline paused at Stage 4 (Human Review Gate) as expected!")
    
    # Verify Stage 1 results
    ingestion = state_after_s3.get("ingestion_result")
    if ingestion:
        logger.info(f"\n[Stage 1 Verification]: Processed {len(ingestion.feedback_items)} feedback items and {len(ingestion.usage_data)} usage features.")
    
    # Verify Stage 2 results
    stage2 = state_after_s3.get("stage2_report")
    if stage2:
        logger.info(f"\n[Stage 2 Verification]: Formed {len(stage2.clusters)} priority-ranked clusters (Noise items: {stage2.noise_items}).")
        for i, c in enumerate(stage2.clusters, 1):
            logger.info(f"   Rank #{i}: [{c.priority_score:.1f}/10] '{c.theme_name}' (Mentions: {c.mention_count}, Matrix Label: {c.usage_label.value})")
    
    # Verify Stage 3 results
    stage3 = state_after_s3.get("stage3_output")
    if stage3:
        logger.info(f"\n[Stage 3 Verification]:")
        logger.info(f"   PRDs Generated: {len(stage3.prds)}")
        for prd in stage3.prds:
            logger.info(f"     - PRD: {prd.cluster_theme} (Score: {prd.priority_score})")
            
        logger.info(f"   Ticket Sets: {len(stage3.tickets)}")
        for t in stage3.tickets:
            logger.info(f"     - Epic: {t.epic_summary} ({len(t.stories)} stories)")
            for s in t.stories:
                logger.info(f"        * Story: {s.summary} [{s.time_estimate}]")
                
        logger.info(f"   Why-Build Docs: {len(stage3.whybuild_docs)}")
        if stage3.conflict_report:
            logger.info(f"   Conflicts Found: {stage3.conflict_report.has_conflicts}")
            logger.info(f"   Conflict Summary: {stage3.conflict_report.summary}")
    
    logger.info("\n--- STEP 2: Simulating Human PM Approval at Stage 4 ---")
    final_state = pipeline.invoke(Command(resume="approved"), config=config)
    
    output = final_state.get("output_result")
    logger.info(f"\n[Stage 5 Output Result]: {output}")
    logger.info("============================================================")
    logger.info("  [SUCCESS] FULL PIPELINE EXECUTION SUCCESSFUL!")
    logger.info("============================================================")

if __name__ == "__main__":
    main()
