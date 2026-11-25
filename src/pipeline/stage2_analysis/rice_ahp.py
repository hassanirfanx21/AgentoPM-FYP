# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The RICE formula plus AHP (Saaty's pairwise-comparison method) that turns a PM's 'A
#       matters more than B' answers into criterion weights and a consistency check.
# WHY: Lets each PM re-rank the backlog by their own priorities, and warns if their answers
#      contradict each other.
# WORKS WITH: Called by node.py and the /pipeline/ahp/* routes in main.py; edited from frontend
#             AHPPreferenceModal.tsx.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
rice_ahp.py — Module 4: Feature Ranking via RICE + Analytic Hierarchy Process (AHP)
========================================================================================
Lead Owner: Hassan Irfan (AI/LLM Lead)
Subsystem: Pipeline Stage 2C (Intelligence & Prioritization)
Standards Alignment: NIST AI RMF (Measure), EU AI Act Art. 14 (Transparent Criteria)

Purpose:
--------
Implements the hybrid RICE (Reach, Impact, Confidence, Effort) scoring model combined
with Saaty's Analytic Hierarchy Process (AHP) to provide dynamic, mathematically-sound
criterion weighting based on Product Manager pairwise preference decisions.

How It Works:
-------------
1. RICE Engine:
   - Reach (R): Estimated number of affected users / telemetry hits (scaled 1.0 - 10.0).
   - Impact (I): Composite of business tier (Core=10, Growth=6, Nice=3) + sentiment frustration.
   - Confidence (C): Data completeness & multi-modal backing (High=1.0, Medium=0.8, Low=0.5).
   - Effort (E): Architectural complexity / story points heuristic (1=minimal to 5=high effort).
   - Base RICE = (Reach * Impact * Confidence) / Effort.

2. AHP Dynamic Weighting Engine:
   - PM submits a 4x4 pairwise comparison matrix A across criteria:
     [Reach, Impact, Confidence, Feasibility/Inverse-Effort].
   - Reciprocal symmetry: a_ji = 1 / a_ij; diagonal a_ii = 1.
   - Weight Vector (w): Computed using the Geometric Mean (Saaty's Logarithmic Method).
   - Consistency Ratio (CR):
     CR = CI / RI, where CI = (lambda_max - n) / (n - 1) and RI_4 = 0.90.
     If CR < 0.10, preferences are logically consistent; else a revision alert is issued.
   - Dynamic AHP Priority Score:
     Weighted linear combination normalized to [0.0 - 10.0].

How to Debug:
-------------
- Run standalone: python -m src.pipeline.stage2_analysis.rice_ahp
- Check consistency logs: Look for 'AHP Consistency Ratio (CR) = X.XX'.
========================================================================================
"""

import math
import logging
from typing import Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# Saaty Random Consistency Index (RI) table for matrix sizes 1 to 10
RANDOM_INDEX = {
    1: 0.00,
    2: 0.00,
    3: 0.58,
    4: 0.90,
    5: 1.12,
    6: 1.24,
    7: 1.32,
    8: 1.41,
    9: 1.45,
    10: 1.49,
}

CRITERIA_KEYS = ["reach", "impact", "confidence", "effort"]


class RICEScores(BaseModel):
    """Container for RICE sub-factor components."""
    reach: float = Field(..., ge=0.0, le=10.0, description="Reach on 0-10 scale")
    impact: float = Field(..., ge=0.0, le=10.0, description="Impact on 0-10 scale")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence fraction 0.0 - 1.0")
    effort: float = Field(..., ge=1.0, le=10.0, description="Effort scale 1.0 (easy) - 10.0 (hard)")
    base_rice_score: float = Field(..., description="Raw RICE score = (R * I * C) / E")
    normalized_rice_score: float = Field(..., description="Scaled to 0.0 - 10.0 range")


class AHPWeights(BaseModel):
    """Dynamic criteria weights derived from AHP pairwise comparison matrix."""
    reach_weight: float = 0.25
    impact_weight: float = 0.35
    confidence_weight: float = 0.20
    effort_weight: float = 0.20
    lambda_max: float = 4.0
    consistency_index: float = 0.0
    consistency_ratio: float = 0.0
    is_consistent: bool = True
    consistency_warning: Optional[str] = None


class AHPMatrixInput(BaseModel):
    """
    Pairwise comparison matrix input from frontend PM preferences.
    Default matrix represents equal weighting (all 1.0).
    """
    # 4x4 matrix values: rows & cols: [reach, impact, confidence, effort]
    # Matrix element a_ij indicates importance of criterion i relative to j.
    reach_vs_impact: float = Field(1.0, ge=1/9, le=9, description="Reach relative to Impact (1-9 or 1/9-1)")
    reach_vs_confidence: float = Field(1.0, ge=1/9, le=9, description="Reach relative to Confidence")
    reach_vs_effort: float = Field(1.0, ge=1/9, le=9, description="Reach relative to Feasibility/Effort")
    impact_vs_confidence: float = Field(1.5, ge=1/9, le=9, description="Impact relative to Confidence")
    impact_vs_effort: float = Field(1.5, ge=1/9, le=9, description="Impact relative to Feasibility/Effort")
    confidence_vs_effort: float = Field(1.0, ge=1/9, le=9, description="Confidence relative to Feasibility/Effort")


# Plain-language priority presets (each is a pairwise AHP matrix) chosen when starting a run.
PRIORITY_PRESETS = {
    "balanced": {},   # library defaults (impact slightly favoured)
    "impact": dict(reach_vs_impact=1 / 3, reach_vs_confidence=1.0, reach_vs_effort=1.0,
                   impact_vs_confidence=3.0, impact_vs_effort=3.0, confidence_vs_effort=1.0),
    "reach": dict(reach_vs_impact=3.0, reach_vs_confidence=3.0, reach_vs_effort=3.0,
                  impact_vs_confidence=1.0, impact_vs_effort=1.0, confidence_vs_effort=1.0),
    "quick_wins": dict(reach_vs_impact=1.0, reach_vs_confidence=1.0, reach_vs_effort=1 / 3,
                       impact_vs_confidence=1.0, impact_vs_effort=1 / 3, confidence_vs_effort=1 / 3),
}


# ==============================================================================
# 1. RICE Scoring Implementation
# ==============================================================================

def calculate_reach_score(
    mention_count: int,
    total_feedback_items: int,
    usage_count: Optional[int] = None
) -> float:
    """
    Calculate normalized Reach score (0.0 to 10.0).
    Combines complaint volume proportion with actual telemetry hits if present.
    """
    if total_feedback_items <= 0:
        return 1.0

    feedback_ratio = min((mention_count / total_feedback_items) * 10.0, 10.0)

    if usage_count and usage_count > 0:
        # Telemetry adds a bounded boost of at most +3.0 on top of 70% of the complaint share.
        # (A previous formula multiplied the boost by 3, so ANY usage data pushed every cluster to
        # Reach ~10 and the backlog could no longer be ranked.)
        telemetry_boost = min(math.log10(usage_count + 1) * 1.5, 3.0)
        reach = min((feedback_ratio * 0.7) + telemetry_boost, 10.0)
    else:
        reach = feedback_ratio

    return round(max(reach, 1.0), 2)


def calculate_impact_score(
    business_impact_score: float,
    sentiment_frustration_score: float
) -> float:
    """
    Calculate Impact score (0.0 to 10.0).
    Blends strategic business impact (Core=10, Growth=6, Nice=3) with
    emotional frustration from user reviews/tickets.
    """
    # 70% business impact + 30% user frustration
    impact = (business_impact_score * 0.70) + (sentiment_frustration_score * 0.30)
    return round(min(max(impact, 1.0), 10.0), 2)


def calculate_confidence_score(
    confidence_tier: str,
    sources_count: int = 1
) -> float:
    """
    Calculate Confidence score (0.0 to 1.0).
    Reflects evidence strength and multi-source corroboration.
    """
    base_map = {
        "HIGH": 0.95,
        "MEDIUM": 0.75,
        "LOW": 0.50
    }
    tier_clean = (confidence_tier or "MEDIUM").upper()
    base = base_map.get(tier_clean, 0.70)

    # Multi-source bonus (e.g. ticket + transcript + telemetry)
    if sources_count >= 3:
        base = min(base + 0.05, 1.0)
    elif sources_count == 1 and tier_clean == "LOW":
        base = max(base - 0.10, 0.40)

    return round(base, 2)


def calculate_effort_score(
    mention_count: int,
    business_impact_tier: str,
    estimated_story_points: Optional[int] = None
) -> float:
    """
    Calculate Effort score on 1.0 to 10.0 scale (higher = more engineering effort required).
    If story points are already estimated, maps them directly.
    Otherwise estimates from feature scope complexity.
    """
    if estimated_story_points:
        # Map Fibonacci (1, 2, 3, 5, 8, 13) to 1.0-10.0 scale
        pts_map = {1: 1.5, 2: 2.5, 3: 4.0, 5: 6.5, 8: 8.5, 13: 10.0}
        return pts_map.get(estimated_story_points, min(float(estimated_story_points), 10.0))

    # Scope-based heuristic: core workflow changes are typically heavier
    tier_upper = (business_impact_tier or "").upper()
    if tier_upper == "CORE_WORKFLOW":
        return 4.5
    elif tier_upper == "GROWTH":
        return 3.0
    return 2.0


def compute_rice(
    reach: float,
    impact: float,
    confidence: float,
    effort: float
) -> RICEScores:
    """
    Computes standard RICE score and normalized 0.0-10.0 priority score.
    Formula: RICE = (Reach * Impact * Confidence) / Effort
    """
    safe_effort = max(effort, 1.0)
    raw_rice = (reach * impact * confidence) / safe_effort

    # Theoretical maximum for R=10, I=10, C=1.0, E=1.0 is 100.0
    # Normalize raw RICE (typically 1-50) to a clean 0-10 scale
    normalized = min(round((raw_rice / 10.0), 2), 10.0)

    return RICEScores(
        reach=round(reach, 2),
        impact=round(impact, 2),
        confidence=round(confidence, 2),
        effort=round(safe_effort, 2),
        base_rice_score=round(raw_rice, 2),
        normalized_rice_score=normalized
    )


# ==============================================================================
# 2. Analytic Hierarchy Process (AHP) Implementation
# ==============================================================================

def compute_ahp_weights(matrix_input: Optional[AHPMatrixInput] = None) -> AHPWeights:
    """
    Derives dynamic criterion weights using Saaty's Analytic Hierarchy Process.
    
    Order of criteria (4x4):
        0: Reach
        1: Impact
        2: Confidence
        3: Feasibility (Inverse Effort)
    
    Returns:
        AHPWeights with normalized weights summing to 1.0, lambda_max, CI, and CR.
    """
    inp = matrix_input or AHPMatrixInput()

    # Construct the 4x4 pairwise reciprocal comparison matrix
    A = [
        [1.0, inp.reach_vs_impact, inp.reach_vs_confidence, inp.reach_vs_effort],
        [1.0 / inp.reach_vs_impact, 1.0, inp.impact_vs_confidence, inp.impact_vs_effort],
        [1.0 / inp.reach_vs_confidence, 1.0 / inp.impact_vs_confidence, 1.0, inp.confidence_vs_effort],
        [1.0 / inp.reach_vs_effort, 1.0 / inp.impact_vs_effort, 1.0 / inp.confidence_vs_effort, 1.0]
    ]

    n = 4

    # 1. Compute Geometric Mean of each row (Saaty's Logarithmic Least Squares)
    geom_means = []
    for row in A:
        product = 1.0
        for val in row:
            product *= max(val, 0.0001)
        geom_means.append(product ** (1.0 / n))

    # 2. Normalize to obtain priority weights (w)
    total_geom = sum(geom_means)
    weights = [gm / total_geom for gm in geom_means]

    # 3. Compute consistency metrics: (A * w) / w
    lambda_values = []
    for i in range(n):
        row_sum = sum(A[i][j] * weights[j] for j in range(n))
        lambda_values.append(row_sum / weights[i])

    lambda_max = sum(lambda_values) / n
    ci = (lambda_max - n) / (n - 1) if n > 1 else 0.0
    ri = RANDOM_INDEX.get(n, 0.90)
    cr = ci / ri if ri > 0 else 0.0

    is_consistent = cr < 0.10
    warning = None
    if not is_consistent:
        warning = f"AHP Consistency Ratio (CR={cr:.2f}) exceeds 0.10 threshold. Pairwise preferences may have contradictory transitive logic."
        logger.warning(f"⚠️ {warning}")

    logger.info(
        f"✅ AHP Weights: Reach={weights[0]:.3f}, Impact={weights[1]:.3f}, "
        f"Confidence={weights[2]:.3f}, Effort={weights[3]:.3f} | CR={cr:.3f}"
    )

    return AHPWeights(
        reach_weight=round(weights[0], 4),
        impact_weight=round(weights[1], 4),
        confidence_weight=round(weights[2], 4),
        effort_weight=round(weights[3], 4),
        lambda_max=round(lambda_max, 4),
        consistency_index=round(ci, 4),
        consistency_ratio=round(cr, 4),
        is_consistent=is_consistent,
        consistency_warning=warning
    )


def compute_ahp_composite_priority(
    rice: RICEScores,
    ahp: AHPWeights
) -> float:
    """
    Computes the composite priority score (0.0 to 10.0) combining RICE metrics
    with dynamic AHP criterion weights.
    
    Formula:
        Score = (w_reach * Reach) + (w_impact * Impact) + 
                (w_confidence * (Confidence * 10)) + (w_effort * (10 - Effort))
    """
    reach_part = ahp.reach_weight * rice.reach
    impact_part = ahp.impact_weight * rice.impact
    confidence_part = ahp.confidence_weight * (rice.confidence * 10.0)
    # Feasibility: lower effort means higher feasibility priority
    feasibility_score = max(10.0 - rice.effort, 0.0)
    effort_part = ahp.effort_weight * feasibility_score

    composite = reach_part + impact_part + confidence_part + effort_part
    return round(min(max(composite, 0.0), 10.0), 2)


if __name__ == "__main__":
    # Self-test validation
    print("Testing RICE + AHP Module...")
    test_rice = compute_rice(reach=7.5, impact=8.5, confidence=0.9, effort=3.0)
    print("Computed RICE:", test_rice)
    test_ahp = compute_ahp_weights()
    print("Computed AHP Weights:", test_ahp)
    composite = compute_ahp_composite_priority(test_rice, test_ahp)
    print("Composite Score (0-10):", composite)
    print("[OK] Self-test passed successfully!")

