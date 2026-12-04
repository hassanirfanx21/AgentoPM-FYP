# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Fits (and with --write saves) the rubric-sum -> points map on the training projects.
# WHY: Keeps fitting separate from testing so there is no leakage.
# WORKS WITH: Uses calibration/fit_rubric_map.py; writes src/models/rubric_calibration.json.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
fit.py: fit and save the rubric calibration map from the DEV projects only.

    python -m evaluation.components.c5_points.fit [--write]

Runs the real rubric agent on the dev projects' sampled issues (cached), fits an isotonic map from rubric sum to Fibonacci
points on all dev issues, prints leave-one-project-out MAE / Standardized Accuracy (fitted vs the hand-made map), and with
--write saves src/models/rubric_calibration.json, which the product then uses. Never touches the held-out projects.
"""
import argparse
import json

import pandas as pd

from evaluation.calibration import fit_rubric_map as F
from evaluation.common.config import load_config
from evaluation.components.c5_points.run import collect
from evaluation.data import deepse


def main(write: bool):
    cfg = load_config()
    c = cfg["components"]["c5_story_points"]
    dev_p, _ = deepse.split_projects(cfg["data"]["split_seed"], c["dev_projects"])
    df = pd.DataFrame(collect(dev_p, cfg))
    df = df[df["rubric_ok"]].reset_index(drop=True)
    print(f"{len(df)} dev issues from {df['project'].nunique()} projects; rubric sums seen: {sorted(df['rubric_sum'].unique())}")
    print(json.dumps(F.leave_one_project_out(df[["project", "rubric_sum", "points"]]), indent=2))
    final = F.fit_map(df["rubric_sum"].to_numpy(float), df["points"].to_numpy(float))
    print("fitted map (sum -> points):", final)
    if write:
        F.OUT.write_text(json.dumps(F.to_edges(final), indent=1), encoding="utf-8")
        print("wrote", F.OUT)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    main(ap.parse_args().write)
