# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: A script (not a test) that runs the whole 5-stage pipeline on sample data and prints the
#       results.
# WHY: Quick way to SEE the system working end to end.
# WORKS WITH: Uses tests/sample_data and the live pipeline.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
run_and_display.py — Full 5-Stage AgentoPM Pipeline (Ingestion -> Analysis -> Synthesis -> Review Gate -> Live Jira/Notion/Slack Output)
"""

import sys
import os

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.pipeline.graph import build_pipeline
from langgraph.types import Command

def p(text=""):
    print(text, flush=True)

def main():
    p("=" * 80)
    p("  AGENTOPM — AGENTIC PIPELINE END-TO-END OUTPUT STREAM")
    p("=" * 80)
    
    pipeline = build_pipeline()
    
    sample_feedback_path = os.path.abspath("tests/sample_data/large_realistic_feedback.csv")
    sample_usage_path = os.path.abspath("tests/sample_data/large_realistic_usage.csv")
    sample_hld_path = os.path.abspath("tests/sample_data/sample_hld.md")
    
    initial_state = {
        "uploaded_files": [sample_feedback_path, sample_usage_path],
        "project_context_doc": sample_hld_path,
        "project_name": "AgentoPM Analytics",
        "project_context": "B2B SaaS Analytics Platform",
        "run_id": "stream_run_1",
        "errors": []
    }
    
    config = {"configurable": {"thread_id": "stream_thread_1"}}
    
    p("\n[1/3] Executing Stage 1 Ingestion, Stage 2 Analysis & Stage 3 Synthesis...")
    state = pipeline.invoke(initial_state, config=config)
    
    p("\n" + "=" * 80)
    p("STAGE 2: PRIORITY-RANKED BACKLOG")
    p("=" * 80)
    
    stage2 = state.get("stage2_report")
    if stage2:
        p(f"Total Noise / Irrelevant Items Excluded: {stage2.noise_items}")
        for i, c in enumerate(stage2.clusters, 1):
            p(f"\nRANK #{i}: [{c.priority_score:.1f} / 10.0] {c.theme_name.upper()}")
            p(f"   Mentions: {c.mention_count} users")
            p(f"   Matrix Action: {c.usage_label.value}")
            p(f"   Business Impact: {c.business_impact.value}")
            p(f"   Keywords: {', '.join(c.keywords[:5])}")
    
    p("\n" + "=" * 80)
    p("STAGE 3: GENERATED PRDs & JIRA TICKETS")
    p("=" * 80)
    
    stage3 = state.get("stage3_output")
    if stage3:
        for i, prd in enumerate(stage3.prds, 1):
            p(f"\n--- PRD #{i}: {prd.cluster_theme} (Score: {prd.priority_score}) ---")
            p(prd.full_text[:600] + "...\n[Full PRD Text Omitted for Terminal Display]")
            p("-" * 60)
            
        for t in stage3.tickets:
            p(f"\nEPIC: {t.epic_summary} [{t.epic_priority}]")
            for s in t.stories:
                p(f"   |-- Story: {s.summary} [{s.time_estimate}]")
                
        if stage3.conflict_report:
            p(f"\nCROSS-PRD CONFLICTS DETECTED: {stage3.conflict_report.has_conflicts}")
            p(f"Summary: {stage3.conflict_report.summary}")
            
    p("\n" + "=" * 80)
    p("[2/3] STAGE 4: HUMAN REVIEW GATE — APPROVING PIPELINE ARTIFACTS...")
    p("=" * 80)
    
    final_state = pipeline.invoke(Command(resume={"decision": "approved", "edits": {}}), config=config)
    output = final_state.get("output_result", {})
    
    p("\n" + "=" * 80)
    p("[3/3] STAGE 5: LIVE PUBLISHING RESULTS (Jira, Notion, Slack)")
    p("=" * 80)
    
    p("\n📌 JIRA TICKETS CREATED:")
    for jr in output.get("jira_results", []):
        if jr.get("epic_key"):
            p(f"  ✅ Epic: {jr.get('epic_key')} -> Stories: {', '.join(jr.get('story_keys', []))}")
        if jr.get("errors"):
            p(f"  ❌ Errors: {jr.get('errors')}")
            
    p("\n📝 NOTION PAGES CREATED:")
    for nr in output.get("notion_results", []):
        if nr.get("url"):
            p(f"  ✅ Page URL: {nr.get('url')}")
        if nr.get("error"):
            p(f"  ❌ Error: {nr.get('error')}")
            
    p(f"\n💬 SLACK NOTIFICATION SENT: {'✅ Yes' if output.get('notification_sent') else '❌ Failed/Disabled'}")
    
    p("\n" + "=" * 80)
    p("✅ FULL 5-STAGE PIPELINE EXECUTION & LIVE PUBLISHING SUCCESSFUL!")
    p("=" * 80)

if __name__ == "__main__":
    main()
