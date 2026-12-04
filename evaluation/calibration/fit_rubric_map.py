# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Learns the rubric-sum -> story-points map from real human estimates using isotonic
#       regression, with leave-one-project-out checking.
# WHY: A learned map beats a hand-guessed one, and leave-one-project-out shows it works on
#      projects it never saw.
# WORKS WITH: Used by c5_points/fit.py; writes src/models/rubric_calibration.json.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
fit_rubric_map.py: fit the rubric-sum -> story-points mapping on REAL team estimates.

    python -m evaluation.calibration.fit_rubric_map --data path/to/rubric_scored_issues.csv [--write]

Input CSV columns: project, rubric_sum (4..12, the sum of AgentoPM's four 1-3 ratings for that issue), points (human story points).
Method: isotonic regression (a monotone non-decreasing curve) of points on rubric_sum, snapped to the Fibonacci scale.
Validation: leave-one-PROJECT-out, so no team's estimates are used to score that same team. Reports MAE and Standardized
Accuracy (Shepperd & MacDonell) for the fitted map against the hand-made default map.
--write saves src/models/rubric_calibration.json (the product then uses it). Do this only from DEV projects.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from evaluation.common.config import REPO_ROOT
from evaluation.common import metrics

FIB = [1, 2, 3, 5, 8, 13, 21]
OUT = REPO_ROOT / "src" / "models" / "rubric_calibration.json"


def snap(x: float) -> int:
    return min(FIB, key=lambda f: abs(f - x))


def fit_map(sums: np.ndarray, points: np.ndarray) -> dict[int, int]:
    from sklearn.isotonic import IsotonicRegression
    iso = IsotonicRegression(increasing=True, out_of_bounds="clip").fit(sums, points)
    return {s: snap(float(iso.predict([s])[0])) for s in range(4, 13)}


def default_map() -> dict[int, int]:
    from src.models.synthesis import _DEFAULT_EDGES
    out = {}
    for s in range(4, 13):
        out[s] = next((p for lim, p in _DEFAULT_EDGES if s <= lim), 8)
    return out


def to_edges(mapping: dict[int, int]) -> dict:
    edges, prev = [], None
    for s in range(4, 13):
        if prev is not None and mapping[s] != prev:
            edges.append([s - 1, prev])
        prev = mapping[s]
    return {"edges": edges, "above": prev}


def leave_one_project_out(df: pd.DataFrame) -> dict:
    est_fit, est_def, ref = [], [], []
    dm = default_map()
    for proj in df["project"].unique():
        tr, te = df[df.project != proj], df[df.project == proj]
        if len(tr) < 10 or te.empty:
            continue
        m = fit_map(tr.rubric_sum.to_numpy(float), tr.points.to_numpy(float))
        est_fit += [m[int(s)] for s in te.rubric_sum]
        est_def += [dm[int(s)] for s in te.rubric_sum]
        ref += te.points.tolist()
    return {"n": len(ref),
            "mae_fitted": metrics.mar(est_fit, ref), "mae_default": metrics.mar(est_def, ref),
            "sa_fitted": metrics.standardized_accuracy(est_fit, ref, 1000, 0),
            "sa_default": metrics.standardized_accuracy(est_def, ref, 1000, 0),
            "within1_fitted": metrics.within_one_fibonacci_step(est_fit, ref),
            "within1_default": metrics.within_one_fibonacci_step(est_def, ref)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    df = pd.read_csv(a.data).dropna(subset=["rubric_sum", "points"])
    print(json.dumps(leave_one_project_out(df), indent=2))
    final = fit_map(df.rubric_sum.to_numpy(float), df.points.to_numpy(float))
    print("fitted map (sum -> points):", final)
    if a.write:
        OUT.write_text(json.dumps(to_edges(final), indent=1), encoding="utf-8")
        print("wrote", OUT)
