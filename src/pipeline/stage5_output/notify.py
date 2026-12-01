# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Sends a short summary to a Slack incoming webhook after publishing.
# WHY: Tells the team the work is ready, with links.
# WORKS WITH: Called by stage5 node.py; webhook URL checked by services/security.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
notify.py — Stage 5: Slack/Email Notifications

Sends a summary notification when the pipeline completes.
Currently supports Slack via incoming webhooks.

Slack webhook setup:
1. Go to api.slack.com → Create App → Incoming Webhooks
2. Add webhook to a channel
3. Copy the webhook URL to SLACK_WEBHOOK_URL in .env
"""

import logging
import requests
from src.config import settings

logger = logging.getLogger(__name__)


def send_slack_notification(
    summary: str,
    prds_count: int = 0,
    stories_count: int = 0,
    conflicts_found: bool = False,
    webhook_url: str = None
) -> bool:
    """
    Send a pipeline completion summary to Slack.
    
    Returns True if sent successfully, False otherwise.
    """
    # Tenant safety: only the workspace's own webhook is used. The global .env webhook is a
    # local-testing convenience and must be explicitly enabled.
    target_url = webhook_url
    if not target_url and settings.ALLOW_ENV_INTEGRATION_FALLBACK:
        target_url = settings.SLACK_WEBHOOK_URL
    if not target_url:
        logger.info("  Slack not configured — skipping notification")
        return False
    if not str(target_url).startswith("https://hooks.slack.com/"):
        logger.warning("  Slack webhook rejected: must start with https://hooks.slack.com/")
        return False
    
    emoji = "⚠️" if conflicts_found else "✅"
    
    message = {
        "text": f"{emoji} AgentoPM Pipeline Complete",
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} AgentoPM Pipeline Complete"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": summary
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*PRDs Generated:*\n{prds_count}"},
                    {"type": "mrkdwn", "text": f"*Stories Created:*\n{stories_count}"},
                    {"type": "mrkdwn", "text": f"*Conflicts:*\n{'Yes ⚠️' if conflicts_found else 'None ✅'}"}
                ]
            }
        ]
    }
    
    try:
        response = requests.post(
            target_url,
            json=message,
            timeout=10,
            allow_redirects=False
        )
        response.raise_for_status()
        logger.info("  ✅ Slack notification sent")
        return True
        
    except Exception as e:
        logger.error(f"  ❌ Slack notification failed: {type(e).__name__}")
        return False
