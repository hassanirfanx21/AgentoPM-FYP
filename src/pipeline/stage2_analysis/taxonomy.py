# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Optionally files each theme under a PM-defined area list (e.g. Performance, UI/UX).
# WHY: Lets a team see themes in its own vocabulary. Off unless the caller supplies an area list.
# WORKS WITH: Called by clusterer.py; one LLM call per run, tested by tests/test_taxonomy.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
taxonomy.py: group fine-grained themes under a PM-defined list of areas ("Performance", "UI/UX", ...).

One LLM call assigns each THEME (not each review) to one area, using the theme's keywords and a few sample reviews.
Reviews inherit their theme's area. The area list is supplied by the caller (a PM's own taxonomy); without one the
clusterer does nothing here.
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)

OTHER = "Other"


def assign_areas(clusters: dict, keywords: dict, areas: list[tuple[str, str]], llm=None, samples: int = 3) -> dict:
    """clusters: id -> [(index, text)]; areas: [(name, definition)]. Returns {cluster_id: area_name}."""
    if not clusters or not areas:
        return {}
    from src.services.guardrails import extract_json_object, neutralize_untrusted_text as _nt
    nl = chr(10)
    names = [n for n, _ in areas]
    area_lines = nl.join(f"- {n}: {d}" for n, d in areas)
    blocks = []
    for cid, members in clusters.items():
        sample = nl.join('   * "' + _nt(t, 160) + '"' for _, t in members[:samples])
        blocks.append(f"Theme {cid}: keywords {', '.join((keywords.get(cid) or [])[:6])}{nl}{sample}")
    prompt = ("Assign each customer-feedback theme to exactly ONE area from this list." + nl + area_lines + nl + nl
              + nl.join(blocks) + nl + nl
              + 'Return ONLY JSON: {"assignments": {"<theme id>": "<area name>"}} using the exact area names; '
              f'use "{OTHER}" only if no area fits.')
    try:
        if llm is None:
            from src.services.llm import get_llm
            llm = get_llm(json_mode=True, temperature=0.0)
        data = extract_json_object(llm.invoke(prompt).content or "")
        raw = data.get("assignments") if isinstance(data, dict) else None
        if not isinstance(raw, dict):
            raise ValueError("no assignments in reply")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  Taxonomy assignment failed ({type(e).__name__}): {str(e)[:100]}")
        return {cid: OTHER for cid in clusters}
    out = {}
    for cid in clusters:
        name = raw.get(str(cid))
        out[cid] = name if name in names else OTHER
    return out
