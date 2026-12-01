# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Creates Notion pages for the PRD, why-build doc and conflict report as native Notion
#       blocks.
# WHY: Keeps documentation where the team already reads it.
# WORKS WITH: Called by stage5 node.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
notion_client.py — Stage 5: Notion API Client

Creates PRD pages and Why-Build pages in a Notion database.
Only fires AFTER the PM has approved at Stage 4.

Prerequisites:
    - NOTION_TOKEN: Internal integration token
    - NOTION_DATABASE_ID: The database to add pages to

API Reference: https://developers.notion.com/reference
"""

import logging
import requests
from src.config import settings
from src.models.synthesis import GeneratedPRD, WhyBuildDoc

logger = logging.getLogger(__name__)

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


def is_notion_configured(notion_config: dict = None) -> bool:
    """Check if Notion credentials are present in config or environment."""
    if notion_config is not None:
        return bool(notion_config.get("token") and notion_config.get("database_id"))
    return bool(settings.NOTION_TOKEN and settings.NOTION_DATABASE_ID)


def _get_headers(token: str = None) -> dict:
    """Standard Notion API headers."""
    auth_token = token or settings.NOTION_TOKEN
    return {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION
    }


def _format_database_id(raw_id: str) -> str:
    """Format a 32-character Notion database ID with standard UUID hyphens."""
    cleaned = (raw_id or "").replace("-", "").strip()
    if len(cleaned) == 32:
        return f"{cleaned[:8]}-{cleaned[8:12]}-{cleaned[12:16]}-{cleaned[16:20]}-{cleaned[20:]}"
    return raw_id


def create_prd_page(
    prd: GeneratedPRD,
    whybuild_url: str = None,
    jira_epic_key: str = None,
    jira_epic_url: str = None,
    notion_config: dict = None
) -> dict:
    """
    Create a Notion page for a PRD with optional cross-link callout.
    
    Args:
        prd: The generated PRD
        whybuild_url: Optional link to matching Notion Why-Build page
        jira_epic_key: Optional Jira Epic Key (e.g., KAN-12)
        jira_epic_url: Optional URL to Jira Epic
        notion_config: Optional custom Notion credentials (token, database_id)
    
    Returns:
        dict with page_id and url, or error info
    """
    if not is_notion_configured(notion_config):
        return {"status": "skipped", "reason": "Notion not configured"}
    
    raw_db_id = (notion_config.get("database_id") if notion_config else None) or settings.NOTION_DATABASE_ID
    db_id = _format_database_id(raw_db_id)
    auth_token = (notion_config.get("token") if notion_config else None) or settings.NOTION_TOKEN
    children = _markdown_to_notion_blocks(prd.full_text)
    
    # ── Prepend Precedent Alert & Confidence Ledger Callouts ────
    if prd.precedent_alert:
        precedent_block = {
            "object": "block",
            "type": "callout",
            "callout": {
                "icon": {"type": "emoji", "emoji": "🏛️"},
                "rich_text": [{"type": "text", "text": {"content": prd.precedent_alert.replace("> ", "").strip()}}]
            }
        }
        children.insert(0, precedent_block)

    callout_text = f"📊 CONFIDENCE LEDGER: {prd.confidence_tier} CONFIDENCE ({prd.mention_count} Mentions, {prd.unique_users_count} Users)\n"
    if whybuild_url:
        callout_text += f"• Why-Build Engineering Doc: {whybuild_url}\n"
    if jira_epic_key and jira_epic_url:
        callout_text += f"• Jira Epic: {jira_epic_key} ({jira_epic_url})\n"
        
    callout_block = {
        "object": "block",
        "type": "callout",
        "callout": {
            "icon": {"type": "emoji", "emoji": "📊"},
            "rich_text": [{"type": "text", "text": {"content": callout_text.strip()}}]
        }
    }
    children.insert(0, callout_block)
    
    payload = {
        "parent": {"database_id": db_id},
        "properties": {
            "Name": {
                "title": [{"text": {"content": f"PRD: {prd.cluster_theme}"}}]
            }
        },
        "children": children[:100]  # Notion limit
    }
    
    try:
        response = requests.post(
            f"{NOTION_API}/pages",
            json=payload,
            headers=_get_headers(auth_token),
            timeout=30
        )
        if not response.ok:
            logger.error(f"Notion PRD Creation Error Body: {response.text}")
        response.raise_for_status()
        data = response.json()
        
        page_url = data.get("url", "")
        logger.info(f"  ✅ Notion PRD page created: {page_url}")
        
        return {
            "status": "created",
            "page_id": data["id"],
            "url": page_url
        }
        
    except Exception as e:
        logger.error(f"  ❌ Notion page creation failed: {e}")
        return {"status": "error", "error": str(e)}


def create_whybuild_page(
    doc: WhyBuildDoc,
    theme_name: str,
    prd_url: str = None,
    jira_epic_key: str = None,
    jira_epic_url: str = None,
    notion_config: dict = None
) -> dict:
    """Create a Notion page for a Why-Build document with cross-links."""
    if not is_notion_configured(notion_config):
        return {"status": "skipped", "reason": "Notion not configured"}
    
    raw_db_id = (notion_config.get("database_id") if notion_config else None) or settings.NOTION_DATABASE_ID
    db_id = _format_database_id(raw_db_id)
    auth_token = (notion_config.get("token") if notion_config else None) or settings.NOTION_TOKEN
    children = _markdown_to_notion_blocks(doc.content)
    
    # ── Prepend Cross-Link Callout if links exist ──────────────
    if prd_url or jira_epic_url:
        callout_text = "🔗 RELATED DOCUMENTS:\n"
        if prd_url:
            callout_text += f"• Product Requirements Document (PRD): {prd_url}\n"
        if jira_epic_key and jira_epic_url:
            callout_text += f"• Jira Epic: {jira_epic_key} ({jira_epic_url})\n"
            
        callout_block = {
            "object": "block",
            "type": "callout",
            "callout": {
                "icon": {"type": "emoji", "emoji": "📌"},
                "rich_text": [{"type": "text", "text": {"content": callout_text.strip()}}]
            }
        }
        children.insert(0, callout_block)
    
    payload = {
        "parent": {"database_id": db_id},
        "properties": {
            "Name": {
                "title": [{"text": {"content": f"Why Build: {theme_name}"}}]
            }
        },
        "children": children[:100]
    }
    
    try:
        response = requests.post(
            f"{NOTION_API}/pages",
            json=payload,
            headers=_get_headers(auth_token),
            timeout=30
        )
        if not response.ok:
            logger.error(f"Notion Why-Build Creation Error Body: {response.text}")
        response.raise_for_status()
        data = response.json()
        
        logger.info(f"  ✅ Notion Why-Build page created: {data.get('url', '')}")
        return {"status": "created", "page_id": data["id"], "url": data.get("url", "")}
        
    except Exception as e:
        logger.error(f"  ❌ Notion Why-Build page failed: {e}")
        return {"status": "error", "error": str(e)}


def create_conflict_report_page(
    conflict_report,
    run_id: str = "default_run",
    notion_config: dict = None
) -> dict:
    """Create a dedicated Notion page for the Cross-PRD Conflict & Architectural Risk Report."""
    if not is_notion_configured(notion_config) or not conflict_report:
        return {"status": "skipped", "reason": "Notion not configured or no report"}
    
    raw_db_id = (notion_config.get("database_id") if notion_config else None) or settings.NOTION_DATABASE_ID
    db_id = _format_database_id(raw_db_id)
    auth_token = (notion_config.get("token") if notion_config else None) or settings.NOTION_TOKEN
    
    md = f"# 🚨 Cross-PRD Conflict & Architectural Risk Report\n\n"
    md += f"**Overall Status**: {'⚠️ CONFLICTS DETECTED' if conflict_report.has_conflicts else '✅ CLEAR — NO CONFLICTS DETECTED'}\n\n"
    md += f"### Executive Summary\n{conflict_report.summary}\n\n---\n\n"
    
    if conflict_report.has_conflicts and conflict_report.conflicts:
        md += "### ⚡ Detailed Cross-Feature Conflict Breakdown\n\n"
        for i, item in enumerate(conflict_report.conflicts, 1):
            md += f"#### Conflict #{i}: {item.prd_a_theme} ↔ {item.prd_b_theme}\n"
            md += f"**Description of Contradiction / Bottleneck**:\n{item.conflict_description}\n\n"
            md += f"**Recommended Actionable Resolution**:\n{item.recommended_resolution}\n\n---\n\n"
    else:
        md += "All generated PRDs have been cross-audited for data schema collisions, API contracts, UI flow contradictions, and microservice resource bottlenecks without any conflicts detected.\n"

    children = _markdown_to_notion_blocks(md)
    
    payload = {
        "parent": {"database_id": db_id},
        "properties": {
            "Name": {
                "title": [{"text": {"content": f"Conflict Report: {run_id}"}}]
            }
        },
        "children": children[:100]
    }
    
    try:
        response = requests.post(
            f"{NOTION_API}/pages",
            json=payload,
            headers=_get_headers(auth_token),
            timeout=30
        )
        if not response.ok:
            logger.error(f"Notion Conflict Report Error Body: {response.text}")
        response.raise_for_status()
        data = response.json()
        
        page_url = data.get("url", "")
        logger.info(f"  ✅ Notion Conflict Report page created: {page_url}")
        return {"status": "created", "page_id": data["id"], "url": page_url}
        
    except Exception as e:
        logger.error(f"  ❌ Notion Conflict Report page failed: {e}")
        return {"status": "error", "error": str(e)}


def append_notion_blocks(page_id: str, blocks: list[dict], notion_config: dict = None) -> bool:
    """Append block objects to an existing Notion page."""
    if not is_notion_configured(notion_config) or not page_id:
        return False
        
    auth_token = (notion_config.get("token") if notion_config else None) or settings.NOTION_TOKEN
    try:
        response = requests.patch(
            f"{NOTION_API}/blocks/{page_id}/children",
            json={"children": blocks},
            headers=_get_headers(auth_token),
            timeout=30
        )
        response.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"  ❌ Failed to append Notion blocks to page {page_id}: {e}")
        return False


import re

def _clean_markdown(text: str) -> str:
    """Strip raw markdown formatting symbols (***, **, *, _, `, ~) for clean block text and sanitize (OWASP LLM05)."""
    if not text:
        return ""
    from src.services.guardrails import sanitize_output_for_external_systems
    safe_text = sanitize_output_for_external_systems(text)
    cleaned = re.sub(r'\*{3}(.*?)\*{3}', r'\1', safe_text)
    cleaned = re.sub(r'\*{2}(.*?)\*{2}', r'\1', cleaned)
    cleaned = re.sub(r'\*(.*?)\*', r'\1', cleaned)
    cleaned = re.sub(r'_{2}(.*?)_{2}', r'\1', cleaned)
    cleaned = re.sub(r'_(.*?)_', r'\1', cleaned)
    cleaned = re.sub(r'`(.*?)`', r'\1', cleaned)
    cleaned = re.sub(r'~(.*?)~', r'\1', cleaned)
    return cleaned.strip()


def _markdown_to_notion_blocks(markdown_text: str) -> list[dict]:
    """
    Convert markdown text to native Notion API block format.
    
    Handles headings, blockquotes, bullet points, numbered lists, dividers,
    and cleans raw inline markdown formatting symbols.
    """
    blocks = []
    
    for line in markdown_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        
        # 1. Horizontal Rules / Dividers (---, ***, ___)
        if line in ["---", "***", "___"] or (line.startswith("---") and len(set(line)) == 1):
            blocks.append({
                "object": "block",
                "type": "divider",
                "divider": {}
            })
            continue
            
        # 2. Headings
        if line.startswith("# "):
            blocks.append({
                "object": "block",
                "type": "heading_1",
                "heading_1": {
                    "rich_text": [{"type": "text", "text": {"content": _clean_markdown(line[2:])}}]
                }
            })
        elif line.startswith("## "):
            blocks.append({
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [{"type": "text", "text": {"content": _clean_markdown(line[3:])}}]
                }
            })
        elif line.startswith("### "):
            blocks.append({
                "object": "block",
                "type": "heading_3",
                "heading_3": {
                    "rich_text": [{"type": "text", "text": {"content": _clean_markdown(line[4:])}}]
                }
            })
        # 3. Blockquotes (> text)
        elif line.startswith("> "):
            blocks.append({
                "object": "block",
                "type": "quote",
                "quote": {
                    "rich_text": [{"type": "text", "text": {"content": _clean_markdown(line[2:])}}]
                }
            })
        # 4. Bullet lists (- text or * text)
        elif line.startswith("- ") or line.startswith("* "):
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {
                    "rich_text": [{"type": "text", "text": {"content": _clean_markdown(line[2:])}}]
                }
            })
        # 5. Numbered lists (1. text, 2. text)
        elif re.match(r'^\d+\.\s', line):
            content_part = re.sub(r'^\d+\.\s', '', line)
            blocks.append({
                "object": "block",
                "type": "numbered_list_item",
                "numbered_list_item": {
                    "rich_text": [{"type": "text", "text": {"content": _clean_markdown(content_part)}}]
                }
            })
        else:
            # Plain paragraph (truncate to 2000 chars — Notion limit)
            cleaned_p = _clean_markdown(line)
            if cleaned_p:
                blocks.append({
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [{"type": "text", "text": {"content": cleaned_p[:2000]}}]
                    }
                })
    
    return blocks
