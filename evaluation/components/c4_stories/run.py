# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: C4: user-story quality. Stories from AgentoPM vs plain LLM stories, judged on five QUS
#       criteria by three LLM raters.
# WHY: Measures whether stories are well-formed, atomic, minimal, unambiguous and testable.
# WORKS WITH: Uses annotation C4 files and the story_lint criteria.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
C4: story quality = % QUS criteria passed (Lucassen et al.), AgentoPM stories vs plain-LLM stories.
Human scoring (annotation/c4_consensus.csv: story_id, system, criterion, pass) is the official source.
Without it, `--provisional` scores with the judge LLM; those numbers are labelled PROVISIONAL and never
written to the official matrix.
"""
import argparse

import numpy as np

from evaluation.baselines import generation as G
from evaluation.common import adapter, ann, llm, lock, results, stats
from evaluation.common.config import EVAL_DIR, load_config
from evaluation.common.groups import sample_groups

CRITERIA = ["well_formed", "atomic", "minimal", "unambiguous", "testable"]
DEFS = {"well_formed": "has a role, a means and an end (As a ..., I want ..., so that ...)",
        "atomic": "expresses ONE requirement, not several joined together",
        "minimal": "contains only the story, no extra solution detail or rationale text",
        "unambiguous": "has no vague terms ('fast', 'better', 'etc.') and one reading",
        "testable": "the acceptance criteria could be checked pass/fail"}


def collect(split, n_stories, n_groups=20):
    """Stories from both systems on identical groups."""
    hld = (EVAL_DIR / "data" / "synthetic" / "HLD_SYNTHETIC.md").read_text(encoding="utf-8")
    cfg = load_config()["components"]["c3_prd_faithfulness"]
    ours, base = [], []
    for g in sample_groups(split, n_groups, cfg["max_feedback_per_group"]):
        _, tix = adapter.agentopm_prd_and_stories(g["gid"], g["theme"], g["texts"], g["row_ids"], hld)
        ours += [{"story_id": f"A{g['gid']}-{i}", "summary": s.summary, "user_story": s.user_story,
                  "acceptance_criteria": s.acceptance_criteria, "points": s.story_points}
                 for i, s in enumerate(tix.stories)]
        base += [{"story_id": f"B{g['gid']}-{i}", "summary": s.get("summary", ""), "user_story": s.get("user_story", ""),
                  "acceptance_criteria": s.get("acceptance_criteria", [])}
                 for i, s in enumerate(G.plain_llm_stories(g["theme"], g["texts"]))]
        if len(ours) >= n_stories and len(base) >= n_stories:
            break
    return ours[:n_stories], base[:n_stories]


def judge_story(story) -> list[int]:
    p = ("Score ONE user story on each Quality-User-Story criterion (1 = pass, 0 = fail).\n"
         + "\n".join(f"- {k}: {v}" for k, v in DEFS.items())
         + f"\n\nSTORY: {story['user_story'] or story['summary']}\nACCEPTANCE CRITERIA: {story['acceptance_criteria']}\n"
         "Return JSON with exactly these keys: " + ", ".join(CRITERIA))
    d = llm.judge().complete_json(p) or {}
    return [1 if d.get(k) in (1, True, "1") else 0 for k in CRITERIA]


def run(split, provisional=False, demo=False):
    cfg = load_config()
    n = 4 if demo else cfg["components"]["c4_story_quality"]["n_stories_per_system"]
    h = lock.config_hash() if split != "eval" else lock.require_frozen("c4")
    if not provisional and not demo:
        gold = ann.consensus("c4", split)
        if gold is None:
            ann.need("c4", "Export with annotation_tools.export_sheets --component c4, have raters score, then "
                           "agreement --component c4. Or pass --provisional for judge-LLM numbers (not official).")
        ours = gold[gold["system"] == "agentopm"].groupby("story_id")["pass"].mean().tolist()
        base = gold[gold["system"] == "plain_llm"].groupby("story_id")["pass"].mean().tolist()
    else:
        a, b = collect(split, n, 2 if demo else 20)
        ours = [float(np.mean(judge_story(s))) for s in a]
        base = [float(np.mean(judge_story(s))) for s in b]
    m = min(len(ours), len(base))
    r = results.MatrixResult("c4_qus", split, "plain_llm_stories", float(np.mean(ours)) * 100, float(np.mean(base)) * 100,
                             tuple(x * 100 for x in stats.mean_ci(ours)[1]),
                             tuple(x * 100 for x in stats.paired_mean_diff_ci(ours[:m], base[:m])[1]) if m else None,
                             f"{len(ours)} vs {len(base)} stories", "1", decimals=1,
                             notes="PROVISIONAL (judge LLM, not human)" if (provisional or demo) else "")
    row = r.to_row("c4-provisional" if provisional or demo else "c4", h)
    print(row["agentopm_value"], row["baseline_value"], row["difference"], row["meets_target"])
    if provisional and not demo:
        results.append_provisional([row])
    elif not demo:
        results.append_matrix([row])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--provisional", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    run(a.split, a.provisional, a.demo)
