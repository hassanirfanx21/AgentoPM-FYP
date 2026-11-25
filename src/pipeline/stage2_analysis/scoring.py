# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: RICE v2: computes Reach, Impact, Confidence and Effort for a theme from the data, and
#       records WHY each number is what it is.
# WHY: Replaced hand-picked constants with documented formulas so the UI can explain every score
#      and a teacher can check the maths.
# WORKS WITH: Called by node.py after usage matching; uses evidence.py output; Effort is updated
#             after Stage 3 story points exist.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
scoring.py — RICE inputs v2: every number is derived from the uploaded data
========================================================================================
Owner: Hassan Irfan (AI/LLM Lead)

Replaces the old heuristics (confidence = "5+ items => HIGH", effort = a constant per impact
class, usage columns ignored) with documented formulas. Each score also records WHY, so the UI
can explain it.

  Reach       how many customers are affected
              70% complaint share (concave: sqrt of the theme's share of all feedback)
              30% real user base of the matched product feature (unique_users, log-scaled)
  Impact      how badly it hurts
              business class (AI-classified, 55%) + customer frustration (25%) + the matched
              feature's measured error rate (20%). Without error data: 70% / 30%.
  Confidence  how much to trust the theme (0.2-1.0)
              distinct complaints (45%), theme coherence (30%), usage corroboration (15%),
              number of data sources (10%)
  Effort      1-10. Initially a heuristic (impact class + theme breadth); once Stage 3 has
              estimated story points it is REPLACED by 1 + 0.5 x total story points and the
              backlog is re-ranked (`refine_backlog_effort`).
========================================================================================
"""

import math
from typing import Optional

from src.models.analysis import BusinessImpact, Confidence, ScoredCluster
from src.pipeline.stage2_analysis.rice_ahp import (
    AHPWeights,
    RICEScores,
    compute_ahp_composite_priority,
    compute_rice,
)

USAGE_MATCH_TRUST = 0.45          # below this similarity a usage match is not used for scoring
ERROR_RATE_SATURATION = 0.15      # a 15% error rate counts as maximum pain


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def reach_score(mention_count: int, total_items: int, usage_users: Optional[int] = None,
                max_users: Optional[int] = None, usage_trusted: bool = False) -> float:
    share = mention_count / total_items if total_items > 0 else 0.0
    complaint = 10.0 * min(1.0, math.sqrt(share))
    if usage_trusted and usage_users and max_users and max_users > 0:
        base = 10.0 * math.log10(usage_users + 1) / math.log10(max_users + 1)
        reach = 0.7 * complaint + 0.3 * base
    else:
        reach = complaint
    return round(_clamp(reach, 1.0, 10.0), 2)


def impact_score(business_score: float, frustration: float, error_rate: Optional[float] = None) -> float:
    """business_score and frustration are 0-10; error_rate is a 0-1 fraction."""
    if error_rate is not None:
        err = 10.0 * min(1.0, error_rate / ERROR_RATE_SATURATION)
        impact = 0.55 * business_score + 0.25 * frustration + 0.20 * err
    else:
        impact = 0.70 * business_score + 0.30 * frustration
    return round(_clamp(impact, 1.0, 10.0), 2)


def confidence_score(distinct_count: int, coherence: float, usage_corroborated: bool,
                     sources_count: int) -> tuple[float, dict]:
    volume = min(1.0, distinct_count / 8.0)
    coh = _clamp((coherence - 0.30) / 0.40, 0.0, 1.0)
    corroboration = 1.0 if usage_corroborated else 0.4
    diversity = min(1.0, max(0, sources_count - 1) / 2.0)
    score = 0.2 + 0.8 * (0.45 * volume + 0.30 * coh + 0.15 * corroboration + 0.10 * diversity)
    parts = {
        "distinct_complaints": round(volume, 2),
        "coherence": round(coh, 2),
        "usage_corroboration": round(corroboration, 2),
        "source_diversity": round(diversity, 2),
    }
    return round(_clamp(score, 0.2, 1.0), 2), parts


def confidence_tier(score: float) -> Confidence:
    return Confidence.HIGH if score >= 0.7 else Confidence.MEDIUM if score >= 0.5 else Confidence.LOW


def effort_heuristic(business_tier: str, distinct_count: int, coherence: float) -> float:
    """Before any story-point estimate exists: bigger, broader themes cost more."""
    base = {"CORE_WORKFLOW": 4.5, "GROWTH": 3.0}.get((business_tier or "").upper(), 2.0)
    breadth = min(2.0, max(0.0, (distinct_count - 8) / 12.0))
    scatter = 1.0 * (1.0 - _clamp((coherence - 0.30) / 0.40, 0.0, 1.0))
    return round(_clamp(base + breadth + scatter, 1.0, 10.0), 1)


def effort_from_story_points(total_points: float) -> float:
    return round(_clamp(1.0 + 0.5 * total_points, 1.0, 10.0), 1)


def score_cluster(cluster: ScoredCluster, total_items: int, sources_count: int,
                  max_users: Optional[int], weights: AHPWeights) -> None:
    """Compute and store Reach/Impact/Confidence/Effort and the AHP priority on the cluster."""
    trusted = (
        cluster.usage_match_sim is not None
        and cluster.usage_match_sim >= USAGE_MATCH_TRUST
        and cluster.matched_feature is not None
    )
    business = (
        10.0 if cluster.business_impact == BusinessImpact.CORE_WORKFLOW
        else 6.0 if cluster.business_impact == BusinessImpact.GROWTH else 3.0
    )
    reach = reach_score(cluster.mention_count, total_items, cluster.usage_users, max_users, trusted)
    impact = impact_score(business, cluster.sentiment_score, cluster.usage_error_rate if trusted else None)
    conf, parts = confidence_score(cluster.distinct_count or cluster.mention_count, cluster.coherence,
                                   trusted, sources_count)
    effort = effort_heuristic(cluster.business_impact.value, cluster.distinct_count or cluster.mention_count,
                              cluster.coherence)

    rice = compute_rice(reach=reach, impact=impact, confidence=conf, effort=effort)
    cluster.reach_score = rice.reach
    cluster.impact_score = rice.impact
    cluster.confidence_score = rice.confidence
    cluster.effort_score = rice.effort
    cluster.effort_source = "heuristic"
    cluster.confidence_parts = parts
    cluster.confidence = confidence_tier(conf)
    cluster.base_rice_score = rice.base_rice_score
    cluster.ahp_priority_score = compute_ahp_composite_priority(rice=rice, ahp=weights)
    cluster.priority_score = cluster.ahp_priority_score


def refine_backlog_effort(backlog: list[dict], tickets: list, weights: AHPWeights | dict | None) -> list[dict]:
    """
    After Stage 3: replace heuristic effort by the story-point estimate (when available) and
    re-rank. Themes without estimated stories keep their heuristic and are flagged as such.
    """
    if weights is None:
        return backlog
    w = weights if isinstance(weights, AHPWeights) else AHPWeights(**{
        k: v for k, v in weights.items() if k in AHPWeights.model_fields})
    points = {}
    for t in tickets or []:
        pts = [s.story_points for s in t.stories if s.story_points]
        if pts and len(pts) == len(t.stories):          # only when EVERY story was estimated
            points[t.cluster_id] = sum(pts)
    for item in backlog:
        cid = item.get("cluster_id", item.get("id"))
        if cid in points:
            item["effort_score"] = effort_from_story_points(points[cid])
            item["effort_source"] = "story_points"
            item["story_points_total"] = points[cid]
            rice = compute_rice(
                reach=_clamp(float(item.get("reach_score") or 1.0), 0.0, 10.0),
                impact=_clamp(float(item.get("impact_score") or 1.0), 0.0, 10.0),
                confidence=_clamp(float(item.get("confidence_score") or 0.2), 0.0, 1.0),
                effort=item["effort_score"],
            )
            item["base_rice_score"] = rice.base_rice_score
            item["ahp_priority_score"] = item["priority_score"] = compute_ahp_composite_priority(rice=rice, ahp=w)
    backlog.sort(key=lambda it: it["priority_score"], reverse=True)
    for rank, item in enumerate(backlog, 1):
        item["rank"] = rank
    return backlog
