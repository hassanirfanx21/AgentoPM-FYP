# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Builds the blank rating sheets (C2 sub-themes, C4 stories, C6 pairs) with system names
#       hidden.
# WHY: Raters must not know which system wrote a story, or they would be biased.
# WORKS WITH: Reads splits and outputs; writes annotation/<split>/*_sheet.csv and a secret KEY
#             file.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
export_sheets.py: writes BLANK rater sheets (evaluation/annotation/<component>_sheet.csv).

  python -m evaluation.annotation_tools.export_sheets --component c2|c4|c5|c6 --split dev|eval [--n N]

Each sheet has columns rater1, rater2, rater3 to be filled independently (raters must not see each other's sheet
or any AgentoPM output that is not part of the item). Adjudication happens afterwards in agreement.py.

c2: sampled reviews per category -> raters write a short sub-theme label (free text)
c4: AgentoPM + plain-LLM stories, shuffled and unlabelled by system -> each criterion cell gets the 3 raters' 0/1 votes, e.g. 1,0,1
c5: AgentoPM stories (points hidden) -> raters give Fibonacci story points
c6: review pairs in the cosine band (default 0.55-0.90) -> raters label 1 (same root cause/decision) / 0
"""
import argparse

import numpy as np
import pandas as pd

from evaluation.common.ann import ann_dir

ANN_DIR = ann_dir("dev")        # reassigned from --split in main
from evaluation.common.config import load_config
from evaluation.common.embeddings import embed
from evaluation.data.prepare_data import load_split

RATERS = ["rater1", "rater2", "rater3"]


def _write(name: str, df: pd.DataFrame, key: pd.DataFrame | None = None, rater_cols: bool = True):
    ANN_DIR.mkdir(parents=True, exist_ok=True)
    for r in (RATERS if rater_cols else []):
        df[r] = ""
    df.to_csv(ANN_DIR / f"{name}_sheet.csv", index=False, encoding="utf-8-sig")
    if key is not None:
        key.to_csv(ANN_DIR / f"{name}_KEY_do_not_share_with_raters.csv", index=False, encoding="utf-8-sig")
    print(f"wrote {name}_sheet.csv ({len(df)} rows)")


def c2(split, n):
    cfg = load_config()
    n = n or cfg["components"]["c2_clustering_subtheme"]["sample_size_" + split]
    df = load_split(split, clusterable_only=True)
    parts = [g.sample(min(len(g), n), random_state=cfg["data"]["split_seed"]) for _, g in df.groupby("category")]
    out = pd.concat(parts)[["row_id", "category", "text"]].copy()
    out["subtheme_label"] = ""
    _write("c2", out)


def c6(split, n):
    cfg = load_config()
    c = cfg["components"]["c6_precedent_memory"]
    lo, hi = c["candidate_cosine_band"]
    n = n or c["n_pairs"]
    df = load_split(split, clusterable_only=True).sample(min(2500, 10**9), random_state=1, replace=False) \
        if len(load_split(split, True)) > 2500 else load_split(split, True)
    df = df.reset_index(drop=True)
    emb = embed(df["text"].tolist())
    rng = np.random.default_rng(cfg["data"]["split_seed"])
    cand = []
    for i in rng.permutation(len(df))[:1500]:
        sims = emb @ emb[i]
        for j in np.where((sims >= lo) & (sims <= hi))[0]:
            if j > i:
                cand.append((i, j, float(sims[j])))
    rng.shuffle(cand)
    cand = cand[:n]
    out = pd.DataFrame([{"pair_id": k, "text_a": df["text"][i], "text_b": df["text"][j], "cosine": s,
                         "label_question": "1 = same root cause / same decision would apply; 0 = different"}
                        for k, (i, j, s) in enumerate(cand)])
    _write("c6", out.drop(columns=["cosine"]), key=out[["pair_id", "cosine"]])


def stories(split, n, which):
    from evaluation.components.c4_stories.run import collect
    n = n or load_config()["components"]["c5_story_points" if which == "c5" else "c4_story_quality"].get(
        "n_stories", load_config()["components"]["c4_story_quality"]["n_stories_per_system"])
    a, b = collect(split, n)
    if which == "c4":
        rows = [dict(s, system="agentopm") for s in a] + [dict(s, system="plain_llm") for s in b]
        rng = np.random.default_rng(7)
        rng.shuffle(rows)
        df = pd.DataFrame(rows)
        sheet = df[["story_id", "summary", "user_story", "acceptance_criteria"]].copy()
        for crit in ["well_formed", "atomic", "minimal", "unambiguous", "testable"]:
            sheet[crit + " (0/1)"] = ""
        _write("c4", sheet, key=df[["story_id", "system"]], rater_cols=False)
    else:
        df = pd.DataFrame(a)
        sheet = df[["story_id", "summary", "user_story", "acceptance_criteria"]].copy()
        sheet["points (1,2,3,5,8,13,21)"] = ""
        _write("c5", sheet, key=df[["story_id", "points"]].rename(columns={"points": "agentopm_points"}), rater_cols=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--component", required=True, choices=["c2", "c4", "c5", "c6"])
    ap.add_argument("--split", default="dev", choices=["dev", "eval"])
    ap.add_argument("--n", type=int)
    a = ap.parse_args()
    ANN_DIR = ann_dir(a.split)
    if a.component == "c2":
        c2(a.split, a.n)
    elif a.component == "c6":
        c6(a.split, a.n)
    else:
        stories(a.split, a.n, a.component)
