# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Fills the rating sheets with three different LLM raters (gpt-oss-120b, gpt-oss-20b,
#       qwen3.8-27b) when human raters are not available.
# WHY: Provides reference labels; every such result is tagged LLM-RATED so nobody mistakes it for
#      human ground truth.
# WORKS WITH: Uses common/llm.py; writes annotation/<split>/LLM_RATED.flag.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
llm_raters.py: fills the rater sheets with THREE LLM RATERS instead of three humans.

    python -m evaluation.annotation_tools.llm_raters --component c2|c4|c5|c6

THIS IS NOT HUMAN ANNOTATION. The specification asks for human raters; this is a clearly labelled stand-in so the
pipeline can be exercised end to end. Every output file produced from these ratings carries the tag
LLM-RATED in the notes column (see components/*), and humans should replace them before any claim is published.

Raters: three different Groq models (gpt-oss-120b, gpt-oss-20b, qwen3.8-27b), temperature 0, each sees ONLY the item
(never the system that produced it, never AgentoPM's points/cosine/key files), and answers independently.
Caveat: gpt-oss-120b is also AgentoPM's generator, so rater 1 may favour its own style.
The blank sheet is preserved as <name>_sheet_BLANK.csv.
"""
import argparse
import json
import shutil

import pandas as pd

from evaluation.common import llm as L
from evaluation.common.ann import ann_dir

ANN_DIR = ann_dir("dev")        # reassigned from --split in main
from evaluation.common.config import EVAL_DIR

MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
FIB = [1, 2, 3, 5, 8, 13, 21]


def _raters():
    return [L.CachedLLM(f"rater{i + 1}", m, 0.0, json_mode=True) for i, m in enumerate(MODELS)]


def _load(name):
    p = ANN_DIR / f"{name}_sheet.csv"
    blank = ANN_DIR / f"{name}_sheet_BLANK.csv"
    if not blank.exists():
        shutil.copy(p, blank)
    return pd.read_csv(blank), p


def c2():
    df, out = _load("c2")
    raters = _raters()
    books = {}
    for cat, g in df.groupby("category"):
        sample = "\n".join(f"- {t[:200]}" for t in g["text"].sample(min(60, len(g)), random_state=1))
        d = raters[2].complete_json(
            f"Customer reviews of an app, all in the category '{cat}':\n{sample}\n\nDefine a codebook of 4-8 specific, "
            'mutually exclusive sub-themes (short names, 2-4 words) that cover most reviews. Return JSON {"subthemes": [..]}.') or {}
        books[cat] = [str(x).strip() for x in d.get("subthemes", [])][:8] + ["other"]
    for i, rt in enumerate(raters):
        col = f"rater{i + 1}"
        labels = [""] * len(df)
        for cat, g in df.groupby("category"):
            idx = list(g.index)
            for s in range(0, len(idx), 20):
                chunk = idx[s:s + 20]
                items = "\n".join(f"{k + 1}. {df['text'][j][:200]}" for k, j in enumerate(chunk))
                d = rt.complete_json(
                    f"Assign each review to EXACTLY ONE sub-theme from this list: {books[cat]}.\n{items}\n"
                    'Return JSON {"labels": ["<sub-theme>", ...]} with one entry per review, in order.') or {}
                got = d.get("labels") if isinstance(d, dict) else None
                got = got if isinstance(got, list) else []
                for k, j in enumerate(chunk):
                    v = str(got[k]).strip() if k < len(got) else "other"
                    labels[j] = v if v in books[cat] else "other"
        df[col] = labels
    df.to_csv(out, index=False, encoding="utf-8-sig")
    (ANN_DIR / "c2_codebook.json").write_text(json.dumps(books, indent=1), encoding="utf-8")


def c4():
    df, out = _load("c4")
    crit = [c for c in df.columns if c.endswith("(0/1)")]
    names = [c.split(" ")[0] for c in crit]
    defs = {"well_formed": "has a role, a means and an end (As a ..., I want ..., so that ...)",
            "atomic": "expresses ONE requirement, not several joined by 'and'",
            "minimal": "contains only the story, no solution detail or extra rationale",
            "unambiguous": "no vague terms ('fast', 'better', 'etc.'), one reading",
            "testable": "the acceptance criteria could be checked pass/fail"}
    votes = {c: [[] for _ in range(len(df))] for c in crit}
    for rt in _raters():
        for i, row in df.iterrows():
            d = rt.complete_json(
                "Score one user story on each quality criterion, 1 = pass, 0 = fail.\n"
                + "\n".join(f"- {k}: {v}" for k, v in defs.items())
                + f"\n\nSTORY: {row['user_story'] or row['summary']}\nSUMMARY: {row['summary']}\n"
                  f"ACCEPTANCE CRITERIA: {row['acceptance_criteria']}\nReturn JSON with keys: {', '.join(names)}") or {}
            for c, n in zip(crit, names):
                votes[c][i].append("1" if d.get(n) in (1, True, "1") else "0")
    for c in crit:
        df[c] = [",".join(v) for v in votes[c]]
    df.to_csv(out, index=False, encoding="utf-8-sig")


def c5():
    df, out = _load("c5")
    hld = (EVAL_DIR / "data" / "synthetic" / "HLD_SYNTHETIC.md").read_text(encoding="utf-8")
    col = [c for c in df.columns if c.startswith("points")][0]
    votes = [[] for _ in range(len(df))]
    for rt in _raters():
        for i, row in df.iterrows():
            d = rt.complete_json(
                f"You are a senior engineer doing planning poker. Project context:\n{hld}\n"
                f"Story: {row['user_story'] or row['summary']}\nSummary: {row['summary']}\n"
                f"Acceptance criteria: {row['acceptance_criteria']}\n"
                "Estimate the effort in story points using ONLY the Fibonacci values 1,2,3,5,8,13,21 "
                "(1 = trivial change, 3 = a day or two, 8 = about a sprint, 21 = epic, should be split). "
                'Return JSON {"points": <number>}.') or {}
            try:
                p = int(d.get("points"))
            except (TypeError, ValueError):
                p = 3
            votes[i].append(str(min(FIB, key=lambda f: abs(f - p))))
    df[col] = [",".join(v) for v in votes]
    df.to_csv(out, index=False, encoding="utf-8-sig")


def c6():
    df, out = _load("c6")
    for i, rt in enumerate(_raters()):
        col = f"rater{i + 1}"
        labels = []
        for _, row in df.iterrows():
            d = rt.complete_json(
                "Two customer reviews of an app. Would ONE product decision / ONE engineering fix (same root cause) "
                f"apply to both?\nA: {row['text_a'][:400]}\nB: {row['text_b'][:400]}\n"
                'Answer 1 if the same root cause and same type of fix, 0 if different. Return JSON {"label": 0|1}.') or {}
            labels.append(1 if d.get("label") in (1, True, "1") else 0)
        df[col] = labels
    df.to_csv(out, index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--component", required=True, choices=["c2", "c4", "c5", "c6"])
    ap.add_argument("--split", default="dev", choices=["dev", "eval"])
    a = ap.parse_args()
    ANN_DIR = ann_dir(a.split)
    {"c2": c2, "c4": c4, "c5": c5, "c6": c6}[a.component]()
    (ANN_DIR / "LLM_RATED.flag").write_text("annotation by 3 LLM raters, not humans", encoding="utf-8")
    print("LLM-rated sheet written. These are NOT human annotations.")
