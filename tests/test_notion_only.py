# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Fast isolated test of Notion page creation (no AI).
# WHY: Debug Notion output in seconds.
# WORKS WITH: notion_client.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
test_notion_only.py — Fast isolated test for Notion page creation.
Runs in 2 seconds without executing embeddings or LLM calls.
"""

import sys
import os

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.pipeline.stage5_output.notion_client import create_prd_page, is_notion_configured
from src.models.synthesis import GeneratedPRD

def p(text=""):
    print(text, flush=True)

def main():
    p("=" * 80)
    p("  AGENTOPM — ISOLATED NOTION CREATION TEST")
    p("=" * 80)
    
    if not is_notion_configured():
        p("❌ Notion is not configured in .env!")
        return
        
    p("Testing Notion API connection...")
    dummy_prd = GeneratedPRD(
        cluster_id=1,
        cluster_theme="Okta SSO Login Failures",
        priority_score=6.4,
        full_text="# PRD: Okta SSO Login Failures\n\n## 1. Problem Statement\nEnterprise users cannot log in.\n\n## 2. Goals\n- Fix SSO login within 30 days."
    )
    
    res = create_prd_page(dummy_prd)
    p(f"\nResult Status: {res.get('status')}")
    if res.get("url"):
        p(f"✅ Notion Page Created Successfully!")
        p(f"URL: {res.get('url')}")
    if res.get("error"):
        p(f"❌ Error: {res.get('error')}")

if __name__ == "__main__":
    main()
