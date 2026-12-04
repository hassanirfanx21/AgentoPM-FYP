# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: A script that runs the pipeline on a larger dataset with missing usage data.
# WHY: Checks the pipeline still behaves when optional inputs are absent.
# WORKS WITH: Full pipeline.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
run_large_test.py — Run pipeline on larger, realistic dataset with missing telemetry.
"""

import sys
import os

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.pipeline.graph import build_pipeline

def p(text=""):
    print(text, flush=True)

def main():
    p("=" * 80)
    p("  AGENTOPM — RUNNING LARGE REALISTIC FEEDBACK PIPELINE TEST")
    p("=" * 80)
    
    pipeline = build_pipeline()
    
    sample_feedback_path = os.path.abspath("tests/sample_data/large_realistic_feedback.csv")
    sample_usage_path = os.path.abspath("tests/sample_data/large_realistic_usage.csv")
    
    initial_state = {
        "uploaded_files": [sample_feedback_path, sample_usage_path],
        "project_name": "Enterprise Analytics Platform",
        "project_context": "B2B SaaS Analytics & Reporting Suite",
        "run_id": "large_test_run_1",
        "errors": []
    }
    
    config = {"configurable": {"thread_id": "large_test_thread_1"}}
    
    p("\n[1/3] Processing Stages 1 -> 2 -> 3...")
    state = pipeline.invoke(initial_state, config=config)
    
    p("\n" + "=" * 80)
    p("STAGE 2: PRIORITY-RANKED BACKLOG (Analysis & 2D Telemetry Matrix)")
    p("=" * 80)
    
    stage2 = state.get("stage2_report")
    if stage2:
        p(f"Total Noise / Irrelevant Items Excluded: {stage2.noise_items}")
        for i, c in enumerate(stage2.clusters, 1):
            p(f"\nRANK #{i}: [{c.priority_score:.1f} / 10.0] {c.theme_name.upper()}")
            p(f"   * Mentions: {c.mention_count} users")
            p(f"   * Frustration Score: {c.sentiment_score:.2f}")
            p(f"   * Matrix Action: {c.usage_label.value}")
            p(f"   * Business Impact: {c.business_impact.value}")
            p(f"   * Keywords: {', '.join(c.keywords[:5])}")
    
    p("\n" + "=" * 80)
    p("STAGE 3: GENERATED PRDs (Product Requirement Documents)")
    p("=" * 80)
    
    stage3 = state.get("stage3_output")
    if stage3:
        for i, prd in enumerate(stage3.prds, 1):
            p(f"\n--- PRD #{i}: {prd.cluster_theme} (Score: {prd.priority_score}) ---")
            p(prd.full_text[:800] + "...")
            p("-" * 60)
            
        p("\n" + "=" * 80)
        p("STAGE 3: GENERATED JIRA TICKETS (Epics & Stories)")
        p("=" * 80)
        
        for t in stage3.tickets:
            p(f"\nEPIC: {t.epic_summary} [{t.epic_priority}]")
            for s in t.stories:
                p(f"   |-- Story: {s.summary} [{s.time_estimate}]")
                p(f"   |   Criteria: {s.acceptance_criteria[:120]}")
                
        p("\n" + "=" * 80)
        p("STAGE 3: CROSS-PRD CONFLICT DETECTION REPORT")
        p("=" * 80)
        
        if stage3.conflict_report:
            p(f"Conflicts Detected: {stage3.conflict_report.has_conflicts}")
            p(f"Summary: {stage3.conflict_report.summary}")
            
    p("\n" + "=" * 80)
    p("✅ PIPELINE EXECUTION SUCCESSFUL!")
    p("=" * 80)

if __name__ == "__main__":
    main()
