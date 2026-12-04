# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: All metric formulas in one place: ARI, V-measure, standardized accuracy, within-one-
#       Fibonacci-step, MAE, precision at recall, AUC.
# WHY: Every component computes each metric identically.
# WORKS WITH: Used by all components; tested by tests/test_evaluation_framework.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""All metric definitions in one place so every component computes them identically."""

from typing import Sequence

import numpy as np
from scipy import stats as sps
from sklearn.metrics import (adjusted_rand_score, homogeneity_completeness_v_measure, roc_auc_score)

FIB = [1, 2, 3, 5, 8, 13, 21]


# ----------------------------------------------------------------------------- clustering
def noise_as_singletons(labels: Sequence[int]) -> np.ndarray:
    """HDBSCAN noise (-1) becomes one private cluster per item, so noise is penalised, not hidden."""
    out = np.asarray(labels, dtype=int).copy()
    nxt = (out.max() if out.size else 0) + 1
    for i in np.where(out == -1)[0]:
        out[i] = nxt
        nxt += 1
    return out


def ari(truth: Sequence, pred: Sequence[int]) -> float:
    return float(adjusted_rand_score(truth, noise_as_singletons(pred)))


def v_measure(truth: Sequence, pred: Sequence[int]) -> tuple[float, float, float]:
    """(homogeneity, completeness, v_measure)."""
    h, c, v = homogeneity_completeness_v_measure(truth, noise_as_singletons(pred))
    return float(h), float(c), float(v)


def coverage(pred: Sequence[int]) -> float:
    p = np.asarray(pred)
    return float((p != -1).mean()) if p.size else 0.0


# ----------------------------------------------------------------------------- story points
def snap_to_fibonacci_index(points: float) -> int:
    return int(np.argmin([abs(points - f) for f in FIB]))


def within_one_fibonacci_step(est: Sequence[float], ref: Sequence[float]) -> float:
    """Percentage (0-100) of estimates at most one planning-poker step from the reference."""
    e = np.array([snap_to_fibonacci_index(x) for x in est])
    r = np.array([snap_to_fibonacci_index(x) for x in ref])
    return float((np.abs(e - r) <= 1).mean() * 100)


def mar(est: Sequence[float], ref: Sequence[float]) -> float:
    return float(np.mean(np.abs(np.asarray(est, float) - np.asarray(ref, float))))


def standardized_accuracy(est: Sequence[float], ref: Sequence[float], n_sim: int = 1000, seed: int = 0) -> float:
    """
    SA = 1 - MAR / MAR_random (Shepperd & MacDonell 2012). Random guessing: each item gets the actual
    value of a RANDOM OTHER item; averaged over n_sim simulations. SA > 0 means better than guessing.
    """
    ref_a = np.asarray(ref, float)
    n = len(ref_a)
    if n < 2:
        return float("nan")
    rng = np.random.default_rng(seed)
    sims = []
    for _ in range(n_sim):
        guess = np.empty(n)
        for i in range(n):
            j = rng.integers(0, n - 1)
            guess[i] = ref_a[j if j < i else j + 1]
        sims.append(np.mean(np.abs(guess - ref_a)))
    mar_p0 = float(np.mean(sims))
    return float(1 - mar(est, ref_a) / mar_p0) if mar_p0 > 0 else float("nan")


def random_guess_estimates(ref: Sequence[float], seed: int = 0) -> np.ndarray:
    """One random-guess estimate vector (used as the 'random' baseline row)."""
    ref_a = np.asarray(ref, float)
    n = len(ref_a)
    rng = np.random.default_rng(seed)
    out = np.empty(n)
    for i in range(n):
        j = rng.integers(0, n - 1)
        out[i] = ref_a[j if j < i else j + 1]       # another item's actual value, never its own
    return out


# ----------------------------------------------------------------------------- precedent memory
def precision_recall(y_true: Sequence[int], y_pred: Sequence[int]) -> tuple[float, float]:
    t, p = np.asarray(y_true, bool), np.asarray(y_pred, bool)
    tp = int((t & p).sum())
    prec = tp / p.sum() if p.sum() else float("nan")
    rec = tp / t.sum() if t.sum() else float("nan")
    return float(prec), float(rec)


def precision_at_recall(y_true: Sequence[int], scores: Sequence[float], target_recall: float) -> tuple[float, float]:
    """
    Precision of a score-ranked method at the HIGHEST threshold that still reaches `target_recall`.
    Returns (precision, achieved_recall). This is how a fixed-threshold cosine baseline is made
    comparable with a yes/no system: both are read at the same recall.
    """
    t = np.asarray(y_true, bool)
    s = np.asarray(scores, float)
    if t.sum() == 0:
        return float("nan"), float("nan")
    for thr in sorted(set(s), reverse=True):
        pred = s >= thr
        prec, rec = precision_recall(t, pred)
        if rec >= target_recall - 1e-9:
            return prec, rec
    return precision_recall(t, np.ones_like(t))


def auc(y_true: Sequence[int], scores: Sequence[float]) -> float:
    try:
        return float(roc_auc_score(y_true, scores))
    except ValueError:
        return float("nan")


# ----------------------------------------------------------------------------- agreement
def fleiss_kappa(ratings: np.ndarray) -> float:
    """
    ratings: array (n_items, n_raters) of category labels (any hashable / int codes).
    Landis & Koch: <0.2 slight, 0.2-0.4 fair, 0.4-0.6 moderate, 0.6-0.8 substantial, >0.8 almost perfect.
    """
    r = np.asarray(ratings)
    n_items, n_raters = r.shape
    cats = np.unique(r)
    counts = np.zeros((n_items, len(cats)))
    for j, c in enumerate(cats):
        counts[:, j] = (r == c).sum(axis=1)
    p_j = counts.sum(axis=0) / (n_items * n_raters)
    P_i = ((counts ** 2).sum(axis=1) - n_raters) / (n_raters * (n_raters - 1))
    P_bar, P_e = P_i.mean(), (p_j ** 2).sum()
    return float((P_bar - P_e) / (1 - P_e)) if P_e < 1 else 1.0


def kappa_band(k: float) -> str:
    if np.isnan(k):
        return "n/a"
    for hi, name in [(0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial"), (1.01, "almost perfect")]:
        if k < hi:
            return name
    return "almost perfect"


def kendalls_w(ratings: np.ndarray) -> float:
    """ratings: (n_raters, n_items) numeric. W in [0,1]; 1 = perfect agreement on the ranking."""
    r = np.asarray(ratings, float)
    m, n = r.shape
    ranks = np.vstack([sps.rankdata(row) for row in r])
    R = ranks.sum(axis=0)
    S = ((R - R.mean()) ** 2).sum()
    return float(12 * S / (m ** 2 * (n ** 3 - n)))


def pairwise_within_one(ratings: np.ndarray) -> float:
    """Mean % of rater pairs whose story-point estimates are within one Fibonacci step."""
    r = np.asarray(ratings, float)
    m, n = r.shape
    vals = []
    for a in range(m):
        for b in range(a + 1, m):
            vals.append(within_one_fibonacci_step(r[a], r[b]))
    return float(np.mean(vals))


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    return float(sps.spearmanr(a, b).statistic)
