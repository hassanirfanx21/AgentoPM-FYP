# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Matches each theme to a product feature in the usage/telemetry file and labels it
#       URGENT_FIX, REDESIGN_OR_CUT, KEEP or LOW_PRIORITY.
# WHY: Complaints alone can mislead: a complaint about a feature nobody uses matters less. The
#      label itself is computed by arithmetic; the AI only helps pick the matching feature (and
#      borderline matches are double-checked).
# WORKS WITH: Called by node.py; its result feeds scoring.py (Reach and Impact); tested by
#             tests/test_usage_match.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
usage_matcher.py — Stage 2D: Usage-Feedback Cross-Reference

Matches feedback clusters against product usage telemetry data
to create a 2D classification matrix:

                    High Usage          Low/No Usage
    ─────────────────────────────────────────────────
    High Complaints │ URGENT_FIX         │ REDESIGN_OR_CUT
    Low Complaints  │ KEEP               │ LOW_PRIORITY
    ─────────────────────────────────────────────────
    No Usage Data   │ *_UNVERIFIED        │ *_UNVERIFIED

The _UNVERIFIED suffix means we couldn't find a matching telemetry feature.
This does NOT mean usage is zero — it may just not be instrumented.

ARCHITECTURE NOTE (Fix 3):
The 2×2 label is now computed DETERMINISTICALLY in Python from the actual
mention_count and usage_count numbers. The LLM's only job is to match
the cluster theme to the most relevant telemetry feature_name.
This eliminates label contradictions and mislabelings caused by the LLM
deciding a rule that is purely arithmetic (e.g. Dashboard KEEP vs URGENT_FIX).
"""

import json
import logging
from src.services.llm import get_llm
from src.prompts.usage_matching import USAGE_MATCHING_PROMPT
from src.models.analysis import UsageLabel
from src.models.feedback import UsageDataItem

logger = logging.getLogger(__name__)


# ── Deterministic 2×2 matrix ─────────────────────────────────────────────────
def _compute_label(
    mention_count: int,
    usage_count,          # int or None
    avg_mentions: float,
    avg_usage: float
) -> UsageLabel:
    """
    Apply the 2×2 priority matrix purely in Python.

    High Complaints = mention_count >= avg_mentions
    High Usage      = usage_count is not None AND usage_count >= avg_usage

    No LLM involved — this is a deterministic lookup table.
    """
    high_complaints = mention_count >= avg_mentions
    high_usage = usage_count is not None and usage_count >= avg_usage

    if usage_count is None:
        return UsageLabel.URGENT_FIX_UNVERIFIED if high_complaints else UsageLabel.LOW_PRIORITY_UNVERIFIED

    if high_complaints and high_usage:
        return UsageLabel.URGENT_FIX
    if high_complaints and not high_usage:
        return UsageLabel.REDESIGN_OR_CUT
    if not high_complaints and high_usage:
        return UsageLabel.KEEP
    return UsageLabel.LOW_PRIORITY


STRONG_MATCH_SIM = 0.60
WEAK_MATCH_SIM = 0.40


def _llm_confirms_feature_match(theme_name: str, description: str, feature_name: str, llm=None) -> bool:
    """Borderline matches only: does this telemetry feature measure the product area the complaints are about?
    Fails CLOSED: any doubt or error means 'no match' (an unverified feature is worse than 'unmatched')."""
    from src.services.guardrails import extract_json_object, neutralize_untrusted_text as _nt
    nl = chr(10)
    prompt = ("A customer-feedback theme and a telemetry feature were paired by text similarity. Decide whether the "
              "feature measures the same product flow the complaints are about." + nl + nl
              + f'Theme: "{_nt(theme_name, 160)}"' + nl + f'Description: "{_nt(description, 240)}"' + nl
              + f'Telemetry feature: "{_nt(feature_name, 120)}"' + nl + nl
              + 'Return ONLY JSON: {"same_flow": true|false}. Answer true only if usage of this feature is directly affected by the complaints.')
    try:
        if llm is None:
            from src.services.llm import get_llm
            llm = get_llm(json_mode=True, temperature=0.0)
        data = extract_json_object(llm.invoke(prompt).content or "")
        return bool(isinstance(data, dict) and data.get("same_flow") is True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  Usage-match confirmation failed ({type(e).__name__}); treating as no match")
        return False


def match_usage_for_cluster(
    theme_name: str,
    description: str,
    mention_count: int,
    usage_data: list[UsageDataItem],
    avg_mentions: float,
    avg_usage: float
) -> dict:
    """
    Match a single cluster to the most relevant usage telemetry feature using high-speed
    vector embedding semantic similarity (all-MiniLM-L6-v2), avoiding slow Groq API calls & 429 retries.
    """
    # If no usage data at all, classify from complaint frequency only
    if not usage_data:
        label = _compute_label(mention_count, None, avg_mentions, avg_usage)
        return {"matched_feature": None, "usage_count": None, "usage_label": label}

    try:
        import numpy as np
        from src.pipeline.stage2_analysis.embedder import get_embedding_model

        model = get_embedding_model()
        feature_names = [u.feature_name for u in usage_data]
        feature_texts = [f.replace("_", " ").replace("-", " ") for f in feature_names]

        # Query representation combining theme and description
        query = f"{theme_name}. {description[:120]}"
        query_emb = model.encode([query])[0]
        feat_embs = model.encode(feature_texts)

        # Vector cosine similarity
        norm_q = np.linalg.norm(query_emb)
        norm_f = np.linalg.norm(feat_embs, axis=1)
        sims = np.dot(feat_embs, query_emb) / (norm_f * norm_q + 1e-9)

        best_idx = int(np.argmax(sims))
        best_sim = float(sims[best_idx])

        # Embedding similarity alone mismatched themes to unrelated features (checkout theme -> a 3-D-Secure feature at 0.43).
        # Clearly similar (>= 0.60) is accepted; the borderline band (0.40-0.60) needs an LLM yes/no; below 0.40 is no match.
        users = error_rate = None
        accept = best_sim >= STRONG_MATCH_SIM
        if not accept and best_sim >= WEAK_MATCH_SIM:
            accept = _llm_confirms_feature_match(theme_name, description, feature_names[best_idx])
        if accept:
            matched_item = usage_data[best_idx]
            matched_feature = matched_item.feature_name
            usage_count = matched_item.event_count
            users = matched_item.unique_users
            error_rate = matched_item.error_rate
        else:
            matched_feature = None
            usage_count = None

        usage_label = _compute_label(mention_count, usage_count, avg_mentions, avg_usage)

        logger.info(
            f"  ⚡ Fast vector match for '{theme_name}' (sim={best_sim:.2f}): {usage_label.value} "
            f"(feature={matched_feature}, count={usage_count}, mentions={mention_count})"
        )

        return {
            "matched_feature": matched_feature,
            "usage_count": usage_count,
            "usage_users": users,
            "usage_error_rate": error_rate,
            "usage_match_sim": round(best_sim, 3),
            "usage_label": usage_label
        }

    except Exception as e:
        logger.warning(f"Vector usage match fallback for '{theme_name}': {e}")
        label = _compute_label(mention_count, None, avg_mentions, avg_usage)
        return {"matched_feature": None, "usage_count": None, "usage_label": label}


def compute_thresholds(
    cluster_sizes: list[int],
    usage_data: list[UsageDataItem]
) -> tuple[float, float]:
    """
    Compute the average thresholds for high/low classification.

    Returns:
        (avg_mentions, avg_usage) — used as cutoff points
    """
    import statistics
    avg_mentions = statistics.median(cluster_sizes) if cluster_sizes else 3.0

    if usage_data:
        avg_usage = statistics.median(u.event_count for u in usage_data)
    else:
        avg_usage = 0.0

    return avg_mentions, avg_usage
