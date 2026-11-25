# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: If the AI labelled almost every theme 'core workflow', this re-ranks the themes against
#       each other and assigns tiers (top 30% core, next 40% growth, rest nice-to-have).
# WHY: Priorities were all within 0.2-0.3 points of each other, which is useless for ranking.
# WORKS WITH: Called by node.py after naming/scoring; tested by tests/test_impact_rebalance.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
impact_rebalance.py: stop "everything is CORE_WORKFLOW".

Rating each theme alone made the model call most themes core (8 of 10 themes scored 10.0, so priorities only differed by
0.2-0.3 points). When the per-theme ratings are too uniform, ONE comparative call ranks all themes against each other and the
ranking is turned into tiers deterministically: top 30% core, next 40% growth, the rest nice-to-have.
Ratings that already look spread out are left alone (they carry real information), and any failure keeps the originals.
"""
import logging
import math
from collections import Counter
from typing import Optional

from src.models.analysis import BusinessImpact

logger = logging.getLogger(__name__)

UNIFORM_SHARE = 0.60        # rebalance when one tier holds at least this share of the themes
MIN_THEMES = 4
CORE_SHARE, GROWTH_SHARE = 0.30, 0.40


def is_uniform(impacts: list) -> bool:
    if len(impacts) < MIN_THEMES:
        return False
    return max(Counter(impacts).values()) / len(impacts) >= UNIFORM_SHARE


def tiers_from_ranking(ranked_ids: list) -> dict:
    n = len(ranked_ids)
    n_core = max(1, math.ceil(n * CORE_SHARE))
    n_growth = max(1, round(n * GROWTH_SHARE))
    out = {}
    for pos, cid in enumerate(ranked_ids):
        out[cid] = (BusinessImpact.CORE_WORKFLOW if pos < n_core
                    else BusinessImpact.GROWTH if pos < n_core + n_growth
                    else BusinessImpact.NICE_TO_HAVE)
    return out


def rank_themes(themes: list[tuple], project_context: str = "", llm=None) -> Optional[list]:
    """themes: [(id, name, description, mention_count)]. Returns ids most-critical first, or None on any failure."""
    from src.services.guardrails import extract_json_object, neutralize_untrusted_text as _nt
    nl = chr(10)
    lines = nl.join(f'{cid}: "{_nt(name, 120)}" - {_nt(desc, 200)} ({n} mentions)' for cid, name, desc, n in themes)
    prompt = ("Rank these customer-feedback themes from MOST to LEAST business-critical for the product. Criteria: harm to "
              "revenue or checkout, account access and security, core workflows, then breadth of customers affected; "
              "cosmetic or rarely used areas rank last. Every id must appear exactly once." + nl + nl
              + f"Product: {_nt(project_context, 300) or 'a software product'}" + nl + nl + lines + nl + nl
              + 'Return ONLY JSON: {"ranking": [<id>, ...]}')
    try:
        if llm is None:
            from src.services.llm import get_llm
            llm = get_llm(json_mode=True, temperature=0.0)
        data = extract_json_object(llm.invoke(prompt).content or "")
        ranking = data.get("ranking") if isinstance(data, dict) else None
        valid = {t[0] for t in themes}
        ranking = [r for r in (ranking or []) if r in valid]
        seen, ordered = set(), []
        for r in ranking:
            if r not in seen:
                seen.add(r)
                ordered.append(r)
        if len(ordered) < len(valid) * 0.8:          # an incomplete ranking is not trustworthy
            return None
        ordered += [t[0] for t in themes if t[0] not in seen]   # any omitted theme goes last, in input order
        return ordered
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  Impact rebalancing failed ({type(e).__name__}): {str(e)[:100]}")
        return None


def rebalance_clusters(clusters: list, project_context: str = "", llm=None) -> bool:
    """Mutates cluster.business_impact (and priority_score) when ratings are uniform. Returns True if changed."""
    from src.pipeline.stage2_analysis.scorer import IMPACT_SCORES, compute_priority
    if not is_uniform([c.business_impact for c in clusters]):
        return False
    ranked = rank_themes([(c.id, c.theme_name, c.description, c.mention_count) for c in clusters], project_context, llm)
    if ranked is None:
        return False
    tiers = tiers_from_ranking(ranked)
    for c in clusters:
        c.business_impact = tiers[c.id]
        c.priority_score = compute_priority(c.frequency_score, c.sentiment_score, IMPACT_SCORES[c.business_impact])
    logger.info("   Impact tiers rebalanced by comparative ranking: "
                + ", ".join(f"{c.theme_name[:28]}={c.business_impact.value}" for c in clusters))
    return True
