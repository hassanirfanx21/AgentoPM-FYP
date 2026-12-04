# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: A live test that publishes to real Jira, Notion and Slack.
# WHY: Only for manual use with real credentials; not part of the normal run.
# WORKS WITH: Stage 5 clients.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
test_live_integrations.py — Complete end-to-end test with live Jira, Notion, and Slack publishing.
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
    p("  AGENTOPM — STAGE 4 & 5 LIVE INTEGRATIONS TEST (Jira, Notion, Slack)")
    p("=" * 80)
    
    pipeline = build_pipeline()
    
    sample_feedback_path = os.path.abspath("tests/sample_data/large_realistic_feedback.csv")
    sample_usage_path = os.path.abspath("tests/sample_data/large_realistic_usage.csv")
    
    initial_state = {
        "uploaded_files": [sample_feedback_path, sample_usage_path],
        "project_name": "Enterprise Analytics Platform",
        "project_context": "B2B SaaS Analytics & Reporting Suite",
        "run_id": "live_test_run_1",
        "errors": []
    }
    
    config = {"configurable": {"thread_id": "live_test_thread_1"}}
    
    p("\n[1/2] Processing Stages 1 -> 2 -> 3...")
    state = pipeline.invoke(initial_state, config=config)
    
    p("\n[2/2] Stage 4 Gate Interrupted! Simulating PM Approval -> Executing Stage 5 Output...")
    final_state = pipeline.invoke(Command(resume={"decision": "approved", "edits": {}}), config=config)
    
    output = final_state.get("output_result", {})
    
    p("\n" + "=" * 80)
    p("STAGE 5 LIVE OUTPUT RESULTS")
    p("=" * 80)
    
    p("\n📌 JIRA RESULTS:")
    for jr in output.get("jira_results", []):
        p(f"  * Epic Key: {jr.get('epic_key')}")
        p(f"    Story Keys ({len(jr.get('story_keys', []))}): {', '.join(jr.get('story_keys', []))}")
        if jr.get("errors"):
            p(f"    Errors: {jr.get('errors')}")
            
    p("\n📝 NOTION RESULTS:")
    for nr in output.get("notion_results", []):
        p(f"  * Status: {nr.get('status')}")
        p(f"    URL: {nr.get('url')}")
        if nr.get("error"):
            p(f"    Error: {nr.get('error')}")
            
    p(f"\n💬 SLACK NOTIFICATION SENT: {output.get('notification_sent')}")
    
    p("\n" + "=" * 80)
    p("✅ LIVE STAGE 5 PUBLISHING COMPLETE!")
    p("=" * 80)

if __name__ == "__main__":
    main()
