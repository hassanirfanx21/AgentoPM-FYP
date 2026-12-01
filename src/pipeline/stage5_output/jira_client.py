# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Creates Jira epics and stories (with points and acceptance criteria) through the Jira
#       Cloud REST API.
# WHY: Puts approved work directly in the team's tracker.
# WORKS WITH: Called by stage5 node.py; URL is validated by services/security.py (SSRF
#             protection); text cleaned by guardrails.sanitize_output_for_external_systems.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
jira_client.py — Stage 5: Jira REST API Client

Creates Epics and Stories in Jira using the REST API v3.
Only fires AFTER the PM has approved at Stage 4.

Prerequisites:
    - JIRA_URL: Your Atlassian site (e.g., https://yourteam.atlassian.net)
    - JIRA_EMAIL: Your Atlassian account email
    - JIRA_API_TOKEN: API token from https://id.atlassian.com/manage-profile/security/api-tokens
    - JIRA_PROJECT_KEY: The project code (e.g., "PROD")

API Reference: https://developer.atlassian.com/cloud/jira/platform/rest/v3/
"""

# for this file you have to setup your jira account and get your API token and project key from https://id.atlassian.com/manage-profile/security/api-tokens
# and also you can get your jira url from https://agentopm.atlassian.net/settings/personal-settings/api-tokens

import logging
import requests
from requests.auth import HTTPBasicAuth
from src.config import settings
from src.models.synthesis import GeneratedTickets

logger = logging.getLogger(__name__)


def is_jira_configured(jira_config: dict = None) -> bool:
    """Check if all required Jira settings are present in config or environment."""
    if jira_config is not None:
        return bool(
            jira_config.get("url")
            and jira_config.get("email")
            and jira_config.get("token")
            and jira_config.get("project_key")
        )
    return all(
        [
            settings.JIRA_URL,
            settings.JIRA_EMAIL,
            settings.JIRA_API_TOKEN,
            settings.JIRA_PROJECT_KEY,
        ]
    )


def _normalize_jira_priority(priority: str) -> str:
    """Map synthesis priority names to standard Jira priority names."""
    p_upper = (priority or "").upper()
    if "URGENT" in p_upper or "HIGHEST" in p_upper:
        return "Highest"
    elif "HIGH" in p_upper:
        return "High"
    elif "LOW" in p_upper:
        return "Low"
    return "Medium"


_STORY_POINTS_FIELD_CACHE: dict = {}  # keyed by (site, project) so tenants never share a field id


def _get_story_points_field_id(base_url: str, auth: HTTPBasicAuth, headers: dict, project_key: str = None) -> str | None:
    """Dynamically discover the active field ID for Story Points on the Story screen in this project."""
    pkey = project_key or settings.JIRA_PROJECT_KEY
    cache_key = (base_url, pkey)
    if cache_key in _STORY_POINTS_FIELD_CACHE:
        return _STORY_POINTS_FIELD_CACHE[cache_key]

    try:
        url = f"{base_url}/issue/createmeta?projectKeys={pkey}&expand=projects.issuetypes.fields"
        res = requests.get(url, auth=auth, headers=headers, timeout=15)
        if res.ok:
            data = res.json()
            projects = data.get("projects", [])
            if projects:
                issuetypes = projects[0].get("issuetypes", [])
                for it in issuetypes:
                    if it.get("name") == "Story":
                        fields = it.get("fields", {})
                        for fid, fdef in fields.items():
                            fname = fdef.get("name", "").lower()
                            if "point" in fname or fid in ["storypoints", "customfield_10016", "customfield_10026"]:
                                logger.info(f"  📌 Discovered active Story Points field ID on Story screen: {fid} ('{fdef.get('name')}')")
                                _STORY_POINTS_FIELD_CACHE[cache_key] = fid
                                return fid
    except Exception as e:
        logger.warning(f"Could not query Jira createmeta metadata: {e}")

    _STORY_POINTS_FIELD_CACHE[cache_key] = "customfield_10016"
    return _STORY_POINTS_FIELD_CACHE[cache_key]


def _source_block(ids, lookup, limit: int = 5, heading: str = "Customer feedback behind this") -> str:
    """Plain-text 'evidence' paragraph so a Jira reader can see WHICH customers asked for it."""
    ids = [i for i in (ids or []) if lookup and i in lookup]
    if not ids:
        return ""
    lines = [f'• F{i}: "{lookup[i][:220]}"' for i in ids[:limit]]
    more = f"\n(+{len(ids) - limit} more in AgentoPM)" if len(ids) > limit else ""
    return f"{heading} ({len(ids)} item{'s' if len(ids) != 1 else ''}, ids refer to AgentoPM):\n" + "\n".join(lines) + more


def create_epic_with_stories(
    tickets: GeneratedTickets,
    notion_prd_url: str = None,
    notion_whybuild_url: str = None,
    jira_config: dict = None,
    feedback_lookup: dict = None
) -> dict:
    """
    Create a Jira Epic and its child Stories.

    Args:
        tickets: The GeneratedTickets from Stage 3B
        notion_prd_url: Optional link to Notion PRD page
        notion_whybuild_url: Optional link to Notion Why-Build page
        jira_config: Optional custom Jira credentials (url, email, token, project_key)

    Returns:
        dict with created issue keys and URLs
    """
    if not is_jira_configured(jira_config):
        logger.warning("Jira not configured — skipping ticket creation")
        return {"status": "skipped", "reason": "Jira credentials not configured"}

    j_email = jira_config.get("email") if jira_config else settings.JIRA_EMAIL
    j_token = jira_config.get("token") if jira_config else settings.JIRA_API_TOKEN
    j_url = jira_config.get("url") if jira_config else settings.JIRA_URL
    j_key = jira_config.get("project_key") if jira_config else settings.JIRA_PROJECT_KEY

    auth = HTTPBasicAuth(j_email, j_token)
    headers = {"Content-Type": "application/json"}
    
    jira_domain = j_url.strip().rstrip("/")
    if not jira_domain.startswith("http"):
        jira_domain = f"https://{jira_domain}"
        
    base_url = f"{jira_domain}/rest/api/3"
    result = {"epic_key": None, "story_keys": [], "errors": []}

    # Discover native Story Points field ID
    sp_field_id = _get_story_points_field_id(base_url, auth, headers, project_key=j_key)

    # ── Step 1: Create the Epic ─────────────────────────────
    epic_priority = _normalize_jira_priority(tickets.epic_priority)
    
    # OWASP LLM05: Output sanitization before pushing to external SaaS systems
    from src.services.guardrails import sanitize_output_for_external_systems
    safe_epic_desc = sanitize_output_for_external_systems(tickets.epic_description)
    safe_epic_summary = sanitize_output_for_external_systems(tickets.epic_summary)
    
    # Build ADF content blocks for Epic
    epic_content_blocks = [
        {
            "type": "paragraph",
            "content": [{"type": "text", "text": safe_epic_desc}],
        }
    ]
    
    epic_sources = _source_block(getattr(tickets, "source_feedback_ids", []), feedback_lookup, limit=5,
                                 heading="Evidence from customer feedback")
    if epic_sources:
        epic_content_blocks.append({
            "type": "paragraph",
            "content": [{"type": "text", "text": sanitize_output_for_external_systems(epic_sources)}],
        })

    # Append Notion Cross-Links block if available
    if notion_prd_url or notion_whybuild_url:
        link_items = []
        if notion_prd_url:
            link_items.append(f"• Notion PRD: {notion_prd_url}")
        if notion_whybuild_url:
            link_items.append(f"• Why-Build Engineering Doc: {notion_whybuild_url}")
            
        links_str = "\n".join(link_items)
        epic_content_blocks.append({
            "type": "paragraph",
            "content": [
                {
                    "type": "text",
                    "text": f"\n🔗 DOCUMENTATION LINKS:\n{links_str}",
                    "marks": [{"type": "strong"}]
                }
            ]
        })
        
    epic_payload = {
        "fields": {
            "project": {"key": j_key},
            "summary": tickets.epic_summary,
            "description": {
                "type": "doc",
                "version": 1,
                "content": epic_content_blocks,
            },
            "issuetype": {"name": "Epic"},
            "priority": {"name": epic_priority},
            "labels": tickets.epic_labels,
        }
    }

    try:
        response = requests.post(
            f"{base_url}/issue",
            json=epic_payload,
            auth=auth,
            headers=headers,
            timeout=30,
        )
        if not response.ok:
            logger.error(f"Jira Epic Error Response: {response.text}")
        response.raise_for_status()
        epic_data = response.json()
        epic_key = epic_data["key"]
        result["epic_key"] = epic_key
        logger.info(f"  ✅ Created Epic: {epic_key} — {tickets.epic_summary}")

    except Exception as e:
        logger.error(f"  ❌ Failed to create Epic: {e}")
        result["errors"].append(f"Epic creation failed: {e}")
        return result

    # ── Step 2: Create Stories under the Epic ────────────────
    velocity_rate = getattr(settings, "VELOCITY_DAYS_PER_POINT", 0.5)
    for story in tickets.stories:
        safe_summary = sanitize_output_for_external_systems(story.summary)
        safe_ac_list = [sanitize_output_for_external_systems(ac) for ac in story.acceptance_criteria]
        ac_text = "\n".join([f"• {ac}" for ac in safe_ac_list])
        
        story_content_blocks = [
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": (sanitize_output_for_external_systems(story.user_story) + "\n\n" if getattr(story, "user_story", "") else "") + f"Acceptance Criteria:\n{ac_text}",
                    }
                ],
            }
        ]
        
        story_src = _source_block(getattr(story, "source_feedback_ids", []), feedback_lookup, limit=3,
                                  heading="Why this story (customer feedback)")
        if story_src:
            story_content_blocks.append({
                "type": "paragraph",
                "content": [{"type": "text", "text": sanitize_output_for_external_systems(story_src)}],
            })

        story_summary = safe_summary
        story_labels = list(story.labels or [])

        # Attach Rubric Details ONLY if story_points is present (HLD was provided)
        if story.story_points is not None:
            pt_text = f"{story.story_points} pt" if story.story_points == 1 else f"{story.story_points} pts"
            story_summary = f"[{pt_text}] {story.summary}"
            story_labels.append(f"points:{story.story_points}")

            rubric_breakdown = (
                f"🎯 Story Points: {story.story_points} (Baseline Assumption: ~{story.derived_days} days @ {velocity_rate}d/pt setting)\n"
                f"Rubric Breakdown (1-3 scale against HLD Context):\n"
                f"  - AC Complexity: {story.ac_complexity}/3\n"
                f"  - Technical Unknowns: {story.technical_unknowns}/3\n"
                f"  - System Dependencies: {story.system_dependencies}/3\n"
                f"  - Unfamiliar Tech: {story.unfamiliar_tech}/3"
            )
            story_content_blocks.append({
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": rubric_breakdown,
                    }
                ],
            })

        story_fields = {
            "project": {"key": j_key},
            "summary": story_summary,
            "description": {
                "type": "doc",
                "version": 1,
                "content": story_content_blocks,
            },
            "issuetype": {"name": "Story"},
            "labels": story_labels,
            "parent": {"key": epic_key},
        }

        # Populate Jira's native Story Points field if points exist
        if story.story_points is not None and sp_field_id:
            story_fields[sp_field_id] = float(story.story_points)

        story_payload = {"fields": story_fields}

        try:
            response = requests.post(
                f"{base_url}/issue",
                json=story_payload,
                auth=auth,
                headers=headers,
                timeout=30,
            )
            if not response.ok and sp_field_id in story_fields:
                # If customfield was rejected by screen configuration, retry without customfield
                logger.warning(f"Jira rejected field '{sp_field_id}' for story. Retrying without customfield...")
                del story_fields[sp_field_id]
                response = requests.post(
                    f"{base_url}/issue",
                    json={"fields": story_fields},
                    auth=auth,
                    headers=headers,
                    timeout=30,
                )

            if not response.ok:
                logger.error(f"Jira Story Error Response ('{story.summary}'): {response.text}")
            response.raise_for_status()
            story_data = response.json()
            story_key = story_data["key"]
            result["story_keys"].append(story_key)
            logger.info(f"    ✅ Created Story: {story_key} [{story.story_points} pts] — {story.summary}")

        except Exception as e:
            logger.error(f"    ❌ Failed to create Story '{story.summary}': {e}")
            result["errors"].append(f"Story '{story.summary}' failed: {e}")

    logger.info(f"  Jira: Created {len(result['story_keys'])} stories under {epic_key}")
    return result
