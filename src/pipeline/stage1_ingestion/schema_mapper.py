# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Asks the LLM to map unfamiliar CSV column names to our standard ones (the only AI call in
#       Stage 1).
# WHY: Only runs when automatic column detection fails, so most uploads cost zero AI calls.
# WORKS WITH: Called by parsers.py; uses services/llm.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
schema_mapper.py — Optional LLM-based column name mapping.

When a CSV has non-standard column names (e.g., Zendesk uses
"requester" instead of "user_email"), this module uses ONE LLM call
to map them to our expected schema.

This is the ONLY LLM call in Stage 1, and it's conditional —
only fires if auto-detection in parsers.py fails.
"""

import json
import logging
from typing import Optional
from src.services.llm import get_llm

logger = logging.getLogger(__name__)


def map_columns_with_llm(
    csv_columns: list[str],
    expected_columns: dict[str, str]
) -> Optional[dict[str, str]]:
    """
    Use LLM to map unknown CSV columns to expected schema.
    
    Args:
        csv_columns: Actual column names from the uploaded CSV
                     e.g., ["requester", "ticket_title", "body_text", "submitted_at"]
        expected_columns: Our expected schema with descriptions
                         e.g., {"body": "The main feedback text",
                                "user_email": "Email of the person",
                                "created_at": "When it was submitted"}
    
    Returns:
        A mapping dict like {"body_text": "body", "requester": "user_email"}
        or None if the LLM can't figure it out
    
    Cost: 1 LLM call (~$0.01)
    """
    llm = get_llm()
    
    prompt = f"""You are a data schema mapper. A CSV was uploaded with these columns:
{json.dumps(csv_columns)}

Our system expects these columns:
{json.dumps(expected_columns, indent=2)}

Map each CSV column to the closest expected column name.
If a CSV column has no good match, skip it.

Return ONLY valid JSON like this:
{{"csv_column_name": "expected_column_name", ...}}

Important: Do NOT invent columns. Only map what genuinely matches."""

    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        
        # Try to parse the JSON from the response
        # Handle cases where LLM wraps it in ```json ... ```
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
        
        mapping = json.loads(content)
        logger.info(f"  LLM column mapping: {mapping}")
        return mapping
        
    except Exception as e:
        logger.warning(f"  LLM column mapping failed: {e}")
        return None
