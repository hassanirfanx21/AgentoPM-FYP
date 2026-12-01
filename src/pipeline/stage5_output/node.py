# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Stage 5: publishes ONLY the themes the PM approved to Jira, Notion and Slack, and links
#       the Jira epic and Notion page to each other.
# WHY: The safety rule is fail-closed: a theme that is missing from the decisions is NOT
#      published. Each integration can fail on its own without stopping the others.
# WORKS WITH: Uses jira_client.py, notion_client.py, notify.py and each project's own saved
#             (encrypted) integration settings.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
node.py — Module 10: Third-Party Integrations & Live Publishing (Stage 5 Orchestrator)
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend Lead)
Subsystem: Pipeline Stage 5 (Integration Output & Publishing)
Standards Alignment:
  - Zero AI Principle (Deterministic REST API dispatching)
  - OWASP LLM06 (Strictly gated behind Stage 4 human review)
  - Two-Way Hyperlinking: Stitches Jira Epic URLs into Notion and Notion URLs into Jira

Purpose:
--------
Pushes approved product deliverables to enterprise collaboration platforms:
  - Atlassian Jira Cloud REST API v3: Creates Epics, user stories, Gherkin criteria, story points.
  - Notion REST API: Renders native structured blocks (headings, callouts, lists, dividers).
  - Slack Webhook: Broadcasts team alert with direct URLs to approved Notion PRDs and Jira Epics.

How to Debug:
-------------
- Test live publishing: python tests/test_live_integrations.py
- Test Notion standalone: python tests/test_notion_only.py
========================================================================================
"""

import logging
from src.config import settings
from src.pipeline.state import PipelineState
from src.pipeline.stage5_output.jira_client import create_epic_with_stories, is_jira_configured
from src.pipeline.stage5_output.notion_client import (
    create_prd_page,
    create_whybuild_page,
    create_conflict_report_page,
    is_notion_configured
)
from src.pipeline.stage5_output.notify import send_slack_notification
from src.services.progress import update_stage


logger = logging.getLogger(__name__)


def _resolve_slack_url(slack_cfg: dict | None, project_id: str | None) -> str | None:
    """The workspace's own webhook; the global .env one only when explicitly allowed for default_proj."""
    if slack_cfg and slack_cfg.get("webhook_url"):
        return slack_cfg["webhook_url"]
    if settings.ALLOW_ENV_INTEGRATION_FALLBACK and project_id == "default_proj":
        return settings.SLACK_WEBHOOK_URL or None
    return None


def run_output(state: PipelineState) -> dict:
    """
    Stage 5 orchestrator — publishes approved artifacts.
    
    Reads: state["review_decision"], state["stage3_output"]
    Writes: state["output_result"]
    """
    run_id = state.get("run_id", "run_default")
    update_stage(run_id, "stage5_publishing", "running", "Stage 5: Publishing approved artifacts to Jira & Notion...")

    logger.info("=" * 60)
    logger.info("STAGE 5 — OUTPUT: Starting...")
    logger.info("=" * 60)
    
    raw_decision = state.get("review_decision", "rejected")
    cluster_decisions = {}
    if isinstance(raw_decision, dict):
        decision_str = str(raw_decision.get("decision", "rejected")).lower()
        cluster_decisions = raw_decision.get("decisions", {}) or {}
    else:
        decision_str = str(raw_decision).lower()
        
    is_approved = decision_str in ["approved", "approve", "yes", "true"]
    stage3 = state.get("stage3_output")
    
    # ── Safety check: only proceed if approved ──────────────
    if not is_approved:
        logger.info(f"  Review decision: '{raw_decision}' (is_approved=False) — skipping output")
        update_stage(run_id, "stage5_complete", "completed", f"Stage 5 Skipped: Review decision was '{decision_str}'.")
        return {
            "output_result": {
                "status": "skipped",
                "reason": f"PM decision: {raw_decision}"
            },
            "current_stage": "stage5_complete"
        }
    
    if not stage3:
        logger.warning("  No Stage 3 output to publish!")
        update_stage(run_id, "stage5_complete", "completed", "Stage 5 Skipped: No synthesis output.")
        return {
            "output_result": {"status": "error", "reason": "No synthesis output"},
            "current_stage": "stage5_complete"
        }
    
    # ── Per-Cluster Decision Filtering ───────────────────────
    def is_cluster_approved(cluster_id: int, theme: str = "") -> bool:
        """
        Fail-closed (EU AI Act Art. 14 / OWASP LLM06): a cluster is published only if the PM
        marked it APPROVED. When per-cluster decisions were sent, a cluster that is missing from
        them is NOT published. Only an overall "approved" with NO per-cluster decisions at all
        (API/legacy callers) approves everything.
        """
        if not cluster_decisions:
            return True
        for key in [str(cluster_id), cluster_id, theme, theme.lower(), theme.upper()]:
            if key in cluster_decisions:
                return str(cluster_decisions[key]).upper() == "APPROVED"
        return False

    # The PM may have edited PRD text / story wording while reviewing: publish THEIR version.
    try:
        from src.services.database import get_saved_deliverables
        saved = get_saved_deliverables(run_id)
        saved_prd = {p["cluster_id"]: p for p in saved.get("prds", [])}
        saved_tix = {t["cluster_id"]: t for t in saved.get("tickets", [])}
        for prd in stage3.prds:
            if prd.cluster_id in saved_prd and saved_prd[prd.cluster_id]["full_text"]:
                prd.full_text = saved_prd[prd.cluster_id]["full_text"]
        for t in stage3.tickets:
            st = saved_tix.get(t.cluster_id)
            if not st:
                continue
            t.epic_summary = st.get("epic_summary") or t.epic_summary
            for i, story in enumerate(t.stories):
                if i < len(st["stories"]):
                    story.summary = st["stories"][i].get("summary") or story.summary
                    story.acceptance_criteria = st["stories"][i].get("acceptance_criteria") or story.acceptance_criteria
    except Exception as e:
        logger.warning(f"Could not apply PM edits before publishing: {e}")

    approved_whybuild_docs = [doc for doc in stage3.whybuild_docs if is_cluster_approved(doc.cluster_id)]
    approved_prds = [prd for prd in stage3.prds if is_cluster_approved(prd.cluster_id, prd.cluster_theme)]
    approved_tickets = [t for t in stage3.tickets if is_cluster_approved(t.cluster_id)]

    logger.info(f"  Approved PRDs: {len(approved_prds)} / {len(stage3.prds)}")
    logger.info(f"  Approved Ticket sets: {len(approved_tickets)} / {len(stage3.tickets)}")
    logger.info(f"  Approved Why-Build docs: {len(approved_whybuild_docs)} / {len(stage3.whybuild_docs)}")

    # Contingency: If all clusters were rejected by PM in review, skip publishing immediately
    if not approved_prds and not approved_tickets:
        logger.info("  All clusters were rejected by PM in review — skipping external SaaS publishing.")
        update_stage(run_id, "stage5_complete", "completed", "Stage 5 Complete: All clusters were rejected by PM in review; nothing published.")
        return {
            "output_result": {
                "status": "skipped",
                "reason": "All clusters were rejected by PM in review.",
                "jira_results": [],
                "notion_results": [],
                "notification_sent": False,
                "integrations": {
                    "jira": {"connected": False, "status": "skipped", "count": 0, "epic_keys": [], "message": "All clusters were rejected by PM. Nothing was published to Jira."},
                    "notion": {"connected": False, "status": "skipped", "count": 0, "urls": [], "message": "All clusters were rejected by PM. Nothing was published to Notion."},
                    "slack": {"connected": False, "status": "skipped", "message": "No artifacts approved; broadcast skipped."}
                }
            },
            "current_stage": "stage5_complete"
        }

    result = {
        "jira_results": [],
        "notion_results": [],
        "notification_sent": False,
        "status": "completed"
    }
    
    # Resolve project integrations from database
    project_id = state.get("project_id")
    from src.services.database import get_project_integrations
    db_integrations = get_project_integrations(project_id) if project_id else {}
    jira_cfg = db_integrations.get("jira")
    notion_cfg = db_integrations.get("notion")
    slack_cfg = db_integrations.get("slack")

    # Strict multi-field credentials check
    has_notion = bool(notion_cfg and notion_cfg.get("token") and notion_cfg.get("database_id"))
    has_jira = bool(
        jira_cfg 
        and jira_cfg.get("url") 
        and jira_cfg.get("email") 
        and jira_cfg.get("token") 
        and jira_cfg.get("project_key")
    )
    has_slack = bool(slack_cfg and slack_cfg.get("webhook_url"))

    # If neither is configured, deliverables remain safely in DB without calling external APIs
    if not has_notion and not has_jira:
        logger.info(f"  No Jira or Notion integrations configured for project '{project_id}' — skipping external SaaS publishing. Deliverables remain safely stored in database.")
        slack_url = _resolve_slack_url(slack_cfg, project_id)
        notification_sent = False
        if slack_url:
            total_stories = sum(len(t.stories) for t in approved_tickets)
            summary = (
                f"AgentoPM: Run {run_id} completed (Saved to Database)!\n"
                f"• {len(approved_prds)} PRDs approved & saved to database\n"
                f"• {total_stories} Jira stories saved to database\n"
                f"• Note: Jira and Notion not connected for this workspace."
            )
            notification_sent = send_slack_notification(
                summary=summary,
                prds_count=len(approved_prds),
                stories_count=total_stories,
                conflicts_found=stage3.conflict_report.has_conflicts if stage3.conflict_report else False,
                webhook_url=slack_url
            )
        update_stage(run_id, "stage5_complete", "completed", "Stage 5 Complete: All approved PRDs and tickets safely saved in institutional memory (No external SaaS integration connected).")
        return {
            "output_result": {
                "status": "saved_offline",
                "reason": "No external integrations configured for project. Deliverables saved in database.",
                "jira_results": [],
                "notion_results": [],
                "notification_sent": notification_sent,
                "integrations": {
                    "jira": {
                        "connected": False,
                        "status": "unconnected",
                        "count": 0,
                        "epic_keys": [],
                        "message": "Jira is not connected for this workspace. User stories remain safely saved in the database only."
                    },
                    "notion": {
                        "connected": False,
                        "status": "unconnected",
                        "count": 0,
                        "urls": [],
                        "message": "Notion is not connected for this workspace. PRDs remain safely saved in the database only."
                    },
                    "slack": {
                        "connected": bool(slack_url),
                        "status": "sent" if notification_sent else "unconnected",
                        "message": "Slack team broadcast sent successfully." if notification_sent else "Slack is not configured for this workspace. Completion broadcast skipped."
                    }
                }
            },
            "current_stage": "stage5_complete"
        }

    # Maps cluster_id -> {"prd_url": ..., "prd_page_id": ..., "whybuild_url": ...}
    cluster_notion_map = {}
    
    # ════════════════════════════════════════════════════════
    # NOTION STEP 1: Create PRD + Why-Build pages
    # ════════════════════════════════════════════════════════
    if has_notion:
        logger.info("─── Step 1: Publishing Pages to Notion ───")
        
        # 1A. Why-Build pages
        for doc in approved_whybuild_docs:
            matching_prd = next((p for p in approved_prds if p.cluster_id == doc.cluster_id), None)
            theme_name = matching_prd.cluster_theme if matching_prd else f"Cluster {doc.cluster_id}"
            notion_wb = create_whybuild_page(doc, theme_name, notion_config=notion_cfg)
            result["notion_results"].append(notion_wb)
            
            if doc.cluster_id not in cluster_notion_map:
                cluster_notion_map[doc.cluster_id] = {}
            if notion_wb.get("url"):
                cluster_notion_map[doc.cluster_id]["whybuild_url"] = notion_wb.get("url")
        
        # 1B. PRD pages
        for prd in approved_prds:
            wb_url = cluster_notion_map.get(prd.cluster_id, {}).get("whybuild_url")
            notion_prd = create_prd_page(prd, whybuild_url=wb_url, notion_config=notion_cfg)
            result["notion_results"].append(notion_prd)
            
            if prd.cluster_id not in cluster_notion_map:
                cluster_notion_map[prd.cluster_id] = {}
            if notion_prd.get("url"):
                cluster_notion_map[prd.cluster_id]["prd_url"] = notion_prd.get("url")
                cluster_notion_map[prd.cluster_id]["prd_page_id"] = notion_prd.get("page_id")
        
        # 1C. Cross-PRD Conflict Report page
        if stage3.conflict_report:
            notion_conflict = create_conflict_report_page(stage3.conflict_report, run_id=run_id, notion_config=notion_cfg)
            result["notion_results"].append(notion_conflict)
    else:
        logger.info("  Notion not configured for project — skipping")
    
    # ════════════════════════════════════════════════════════
    # JIRA STEP 2: Create Epics & Stories (injecting Notion URLs only if Notion is active)
    # ════════════════════════════════════════════════════════
    if has_jira:
        logger.info("─── Step 2: Publishing Epics & Stories to Jira ───")
        from src.services.database import get_run_feedback
        cited = sorted({i for t in approved_tickets for i in (t.source_feedback_ids + [x for st in t.stories for x in st.source_feedback_ids])})
        feedback_lookup = {r["id"]: r["text"] for r in get_run_feedback(run_id, ids=cited, limit=2000)["items"]} if cited else {}
        jira_domain = (jira_cfg.get("url") or "").strip().rstrip("/")
        if not jira_domain.startswith("http"):
            jira_domain = f"https://{jira_domain}"
            
        for tickets in approved_tickets:
            notion_info = cluster_notion_map.get(tickets.cluster_id, {})
            # Only provide Notion cross-links if Notion was genuinely connected and published
            prd_url = notion_info.get("prd_url") if has_notion else None
            wb_url = notion_info.get("whybuild_url") if has_notion else None
            
            jira_res = create_epic_with_stories(
                tickets,
                notion_prd_url=prd_url,
                notion_whybuild_url=wb_url,
                jira_config=jira_cfg,
                feedback_lookup=feedback_lookup
            )
            result["jira_results"].append(jira_res)
            
            # Step 3: Append Jira Epic link back to Notion PRD page ONLY IF Notion is connected
            epic_key = jira_res.get("epic_key")
            prd_page_id = notion_info.get("prd_page_id") if has_notion else None
            if epic_key and prd_page_id and has_notion:
                jira_epic_url = f"{jira_domain}/browse/{epic_key}"
                from src.pipeline.stage5_output.notion_client import append_notion_blocks
                callout_block = [
                    {
                        "object": "block",
                        "type": "callout",
                        "callout": {
                            "icon": {"type": "emoji", "emoji": "🎯"},
                            "rich_text": [
                                {
                                    "type": "text",
                                    "text": {"content": f"Published Jira Epic: {epic_key} ({jira_epic_url})"}
                                }
                            ]
                        }
                    }
                ]
                append_notion_blocks(prd_page_id, callout_block, notion_config=notion_cfg)
    else:
        logger.info("  Jira not configured — skipping")
    
    # ════════════════════════════════════════════════════════
    # SLACK: Send completion notification
    # ════════════════════════════════════════════════════════
    total_stories = sum(len(t.stories) for t in approved_tickets)
    has_conflicts = stage3.conflict_report.has_conflicts if stage3.conflict_report else False
    
    summary = (
        f"Pipeline completed successfully!\n"
        f"• {len(approved_prds)} PRDs approved & generated\n"
        f"• {total_stories} Jira stories created\n"
        f"• {len(approved_whybuild_docs)} Why-Build docs\n"
    )
    
    slack_url = _resolve_slack_url(slack_cfg, project_id)
    result["notification_sent"] = send_slack_notification(
        summary=summary,
        prds_count=len(approved_prds),
        stories_count=total_stories,
        conflicts_found=has_conflicts,
        webhook_url=slack_url
    )
    
    # ── Populate structured per-integration details ───────────
    pub_epics = [r.get("epic_key") for r in result["jira_results"] if r.get("epic_key")]
    pub_prds = [r.get("url") for r in result["notion_results"] if r.get("url")]
    result["integrations"] = {
        "jira": {
            "connected": has_jira,
            "status": "published" if (has_jira and len(pub_epics) > 0) else ("error" if has_jira else "unconnected"),
            "count": len(pub_epics),
            "epic_keys": pub_epics,
            "message": (
                f"Published {len(pub_epics)} Jira Epics."
                if has_jira and len(pub_epics) > 0
                else "Jira is not connected for this workspace. User stories remain safely saved in the database only."
            )
        },
        "notion": {
            "connected": has_notion,
            "status": "published" if (has_notion and len(pub_prds) > 0) else ("error" if has_notion else "unconnected"),
            "count": len(pub_prds),
            "urls": pub_prds,
            "message": (
                f"Published {len(pub_prds)} Notion pages."
                if has_notion and len(pub_prds) > 0
                else "Notion is not connected for this workspace. PRDs remain safely saved in the database only."
            )
        },
        "slack": {
            "connected": has_slack or bool(slack_url),
            "status": "sent" if result["notification_sent"] else "unconnected",
            "message": (
                "Slack team broadcast sent successfully."
                if result["notification_sent"]
                else "Slack webhook is not configured for this workspace. Completion broadcast skipped."
            )
        }
    }

    # ── Summary ─────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STAGE 5 — OUTPUT COMPLETE!")
    logger.info(f"  Jira: {len(pub_epics)} epics published (connected={has_jira})")
    logger.info(f"  Notion: {len(pub_prds)} pages published (connected={has_notion})")
    logger.info(f"  Slack: {'Sent' if result['notification_sent'] else 'Not configured'}")
    logger.info("=" * 60)
    
    update_stage(
        run_id,
        "stage5_complete",
        "completed",
        f"Stage 5 Publishing Complete: Published {len(pub_epics)} Jira epics, {len(pub_prds)} Notion pages."
    )

    return {
        "output_result": result,
        "current_stage": "stage5_complete"
    }
