# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Measures how much the raters agree (Fleiss' kappa, Kendall's W) and writes the consensus
#       files the components use.
# WHY: Low agreement means the reference labels are shaky, so it must be reported.
# WORKS WITH: Reads filled sheets, writes *_consensus.csv.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
agreement.py: reads the filled rater sheets, reports inter-rater agreement and writes the consensus file the
component runners consume.

  python -m evaluation.annotation_tools.agreement --component c2|c4|c5|c6

c2: label agreement = Fleiss' kappa over normalised labels; consensus = majority label (>=2 of 3), otherwise the
    item goes to an adjudication list (annotation/c2_adjudicate.csv) where a human fills `final`.
c4: per criterion pass = at least 2 of 3 raters (config rule); kappa per criterion.
c5: reference points = median of the 3 raters; Kendall's W + pairwise within-1-step agreement.
c6: label = majority vote; kappa reported; ties go to adjudication.
c4/c5: each criterion / points cell holds the three raters' votes comma-separated (e.g. 1,1,0).
Kappa interpretation bands follow Landis & Koch (metrics.kappa_band). Below the config threshold the report says
"STOP: guidelines need revision" and no consensus file is written.
"""
import argparse

import numpy as np
import pandas as pd

from evaluation.common import metrics
from evaluation.common.ann import ann_dir

ANN_DIR = ann_dir("dev")        # reassigned from --split in main
from evaluation.common.config import load_config

R = ["rater1", "rater2", "rater3"]


def _fleiss(df_cols: list[pd.Series]) -> float:
    """Fleiss kappa over (items x raters) labels."""
    return metrics.fleiss_kappa(pd.concat(df_cols, axis=1).to_numpy())


def _load(name):
    p = ANN_DIR / f"{name}_sheet.csv"
    if not p.exists():
        raise SystemExit(f"{p.name} missing: run export_sheets first.")
    return pd.read_csv(p)


def _filled(df, cols):
    return df.dropna(subset=cols)


def _report(name, kappa, thr):
    band = metrics.kappa_band(kappa)
    print(f"{name}: Fleiss kappa = {kappa:.3f} ({band})")
    if thr is not None and kappa < thr:
        raise SystemExit(f"STOP: kappa {kappa:.2f} < {thr:.2f}. Revise the annotation guidelines and re-annotate; "
                         "no consensus file written.")


def main(component):
    cfg = load_config()
    if component == "c2":
        df = _filled(_load("c2"), R)
        norm = df[R].apply(lambda c: c.astype(str).str.strip().str.lower())
        k = _fleiss([norm[r] for r in R])
        _report("c2 sub-theme labels", k, cfg["components"]["c2_clustering_subtheme"]["kappa_proceed_threshold"])
        maj = norm.mode(axis=1)[0]
        agree = (norm.eq(maj, axis=0).sum(axis=1) >= 2)
        out = df.loc[agree, ["row_id", "category"]].copy()
        out["subtheme"] = maj[agree]
        out.to_csv(ANN_DIR / "c2_consensus.csv", index=False)
        df.loc[~agree, ["row_id", "category", "text"] + R].assign(final="").to_csv(ANN_DIR / "c2_adjudicate.csv", index=False)
        print(f"consensus {len(out)} rows; {int((~agree).sum())} need adjudication")
    elif component == "c4":
        sheet = _load("c4")
        key = pd.read_csv(ANN_DIR / "c4_KEY_do_not_share_with_raters.csv")
        crit = [c for c in sheet.columns if c.endswith("(0/1)")]
        rows, kappas = [], []
        for c in crit:
            votes = sheet[c].astype(str).str.split(",", expand=True).apply(pd.to_numeric, errors="coerce")
            votes = votes.dropna()
            kappas.append(_fleiss([votes[i] for i in votes.columns]))
            for sid, v in zip(sheet.loc[votes.index, "story_id"], votes.sum(axis=1)):
                rows.append({"story_id": sid, "criterion": c.split(" ")[0], "pass": int(v >= 2)})
        print("c4 per-criterion kappa:", [round(k, 2) for k in kappas])
        out = pd.DataFrame(rows).merge(key, on="story_id")
        out.to_csv(ANN_DIR / "c4_consensus.csv", index=False)
    elif component == "c5":
        sheet = _load("c5")
        key = pd.read_csv(ANN_DIR / "c5_KEY_do_not_share_with_raters.csv")
        col = [c for c in sheet.columns if c.startswith("points")][0]
        pts = sheet[col].astype(str).str.split(",", expand=True).apply(pd.to_numeric, errors="coerce").dropna()
        w = metrics.kendalls_w(pts.to_numpy())
        within = metrics.pairwise_within_one(pts.to_numpy())
        print(f"c5 Kendall W = {w:.2f}; pairwise within 1 Fibonacci step = {within:.0f}%")
        out = sheet.loc[pts.index, ["story_id", "summary", "user_story", "acceptance_criteria"]].copy()
        out["points"] = pts.median(axis=1).to_numpy()
        out = out.merge(key, on="story_id")
        out.to_csv(ANN_DIR / "c5_consensus.csv", index=False)
    elif component == "c6":
        sheet = _load("c6")
        key = pd.read_csv(ANN_DIR / "c6_KEY_do_not_share_with_raters.csv")
        df = _filled(sheet, R)
        k = _fleiss([df[r].astype(int) for r in R])
        _report("c6 pair labels", k, None)
        df = df.assign(label=(df[R].astype(int).sum(axis=1) >= 2).astype(int)).merge(key, on="pair_id")
        df[["pair_id", "text_a", "text_b", "cosine", "label"]].to_csv(ANN_DIR / "c6_consensus.csv", index=False)
        print(f"consensus {len(df)} pairs, positives {int(df['label'].sum())}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--component", required=True, choices=["c2", "c4", "c5", "c6"])
    ap.add_argument("--split", default="dev", choices=["dev", "eval"])
    a = ap.parse_args()
    ANN_DIR = ann_dir(a.split)
    main(a.component)
