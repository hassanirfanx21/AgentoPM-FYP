# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: C6: precedent matching. Scores 60 labelled pairs (primary) and 150 pairs (secondary) with
#       the product's graded score vs a fixed cosine threshold; compares precision at equal
#       recall.
# WHY: Measures whether 'we have seen this before' is right.
# WORKS WITH: Uses services/precedent_match.py and baselines/precedent.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
C6: precedent memory precision at the SAME recall.

AgentoPM  = cosine gate + a graded match score (LLM same-root-cause probability mixed with a cross-encoder similarity,
            src/services/precedent_match.py). The score ranks the pairs, so "precision at the baseline's recall" is a
            well-defined point on a real precision/recall curve (a YES/NO verifier has only one point).
Baseline  = a fixed cosine threshold on the embeddings.

Labelled pairs (annotation/<split>/c6_consensus.csv): pair_id, text_a, text_b, cosine, label (1 = same root cause / same fix).
Also reports AUC of both scorers in the notes (threshold-free comparison).
"""
import argparse

import numpy as np

from evaluation.common import ann, lock, metrics, results, runstate, stats
from evaluation.common.config import load_config
from evaluation.common.itemcache import cached


def _score(a: str, b: str) -> float:
    from src.models.synthesis import PrecedentEntry, PrecedentStatus
    from src.services.precedent_match import precedent_match_score
    entry = PrecedentEntry(id="pair", theme_name=b[:80], summary=b, status=PrecedentStatus.REJECTED, decision_reason="")
    s = precedent_match_score(a, entry)
    return float(s) if s is not None else 0.0          # no usable answer = no evidence of a match


def _v1_pairs(split):
    """The ORIGINAL 60 pairs of the first evaluation (same ruler for before/after)."""
    import pandas as pd
    p = ann.ANN_ROOT / "v1_archive" / split / "c6_consensus.csv"
    return pd.read_csv(p) if p.exists() else None


def run(split):
    h = lock.require_frozen("c6") if split == "eval" else lock.config_hash()
    g1 = _v1_pairs(split)
    if g1 is not None:
        _evaluate(split, g1, h, primary=True)             # official row: identical pairs to the first evaluation
    g2 = ann.consensus("c6", split)
    if g2 is not None:
        _evaluate(split, g2, h, primary=False)            # secondary: 150-pair sheet, informational row
    if g1 is None and g2 is None:
        ann.need("c6", f"Export candidate pairs with annotation_tools.export_sheets --component c6 --split {split} and have raters label them.")


def _evaluate(split, g, h, primary: bool):
    cfg = load_config()
    gate = cfg["components"]["c6_precedent_memory"]["agentopm_vector_gate"]
    if g is None:
        ann.need("c6", f"Export candidate pairs with annotation_tools.export_sheets --component c6 --split {split} and have raters label them.")
    y = g["label"].astype(int).to_numpy()
    cos = g["cosine"].astype(float).to_numpy()
    base_pred = (cos >= gate).astype(int)
    p_b, r_b = metrics.precision_recall(y, base_pred)

    scores = []
    for i, (a, b) in enumerate(zip(g["text_a"], g["text_b"]), 1):
        scores.append(cached("c6_score", [a, b], lambda a=a, b=b: _score(a, b)))
        runstate.report("c6", i, len(g), "scoring pairs")
    score = np.array(scores) * (cos >= gate) + cos * 0.001      # the cosine gate still applies; cosine only breaks ties

    p_a, r_a = metrics.precision_at_recall(y, score, r_b)
    auc_a, auc_b = metrics.auc(y, score), metrics.auc(y, cos)
    n = len(y)
    nb = max(200, cfg["statistics"]["bootstrap_resamples"] // 10)
    d_ci = stats.paired_bootstrap_diff(lambda i: metrics.precision_at_recall(y[i], score[i], r_b)[0],
                                       lambda i: metrics.precision_recall(y[i], base_pred[i])[0], n, nb)[1]
    r = results.MatrixResult("c6_precision", split, "fixed_cosine_threshold", p_a, p_b, None, d_ci,
                             f"{n} pairs", "1",
                             notes=f"at baseline recall {r_b:.2f} (AgentoPM recall {r_a:.2f}); AUC agentopm {auc_a:.2f} vs cosine {auc_b:.2f}")
    row = r.to_row("c6", h)
    print(row["agentopm_value"], row["baseline_value"], row["difference"], row["meets_target"], row["notes"])
    if primary:
        results.append_matrix([row])
    else:
        row["notes"] = "SECONDARY (150-pair sheet, informational): " + str(row["notes"])
        results.append_provisional([row])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    run(ap.parse_args().split)
