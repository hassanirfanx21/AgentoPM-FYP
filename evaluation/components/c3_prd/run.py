# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: C3: PRD faithfulness. For 10 review groups, AgentoPM's PRD vs a single-prompt PRD, scored
#       by claim-by-claim checking against the reviews.
# WHY: Measures whether the PRD sticks to what customers said.
# WORKS WITH: Uses adapter.py, faithfulness.py, baselines/generation.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
C3: PRD faithfulness (RAGAS-style) AgentoPM pipeline vs a single plain LLM prompt, same reviews, same model.
Judge = different model family. Needs the Groq key (live LLM). Results cached on disk.
  python -m evaluation.components.c3_prd.run --split dev --n-groups 3
--demo: only 2 groups and not written to the official matrix.
"""
import argparse

import numpy as np

from evaluation.baselines import generation as G
from evaluation.common import adapter, faithfulness, lock, results, runstate, stats
from evaluation.common.config import EVAL_DIR, load_config
from evaluation.common.groups import sample_groups


def run(split, n_groups=None, demo=False, repeats=None):
    cfg = load_config()
    c = cfg["components"]["c3_prd_faithfulness"]
    h = lock.require_frozen("c3") if split == "eval" else lock.config_hash()
    n = 2 if demo else (n_groups or c["n_groups"])
    reps = 1 if demo else (repeats or (c["repeats_eval"] if split == "eval" else c["repeats_dev"]))
    hld = (EVAL_DIR / "data" / "synthetic" / "HLD_SYNTHETIC.md").read_text(encoding="utf-8")
    ours, base = [], []                     # primary: factual faithfulness (Problem Statement), one value per group
    m_ours, m_base = [], []                 # secondary: motivation grounding of Goals + User Stories
    groups = sample_groups(split, n, c["max_feedback_per_group"])
    total_claims = [0, 0]
    excluded = 0
    def one_group(g):
        o_rep, b_rep, om_rep, bm_rep, claims, skipped = [], [], [], [], [0, 0], 0
        for rep in range(reps):
            prd, tix = adapter.agentopm_prd_and_stories(g["gid"], g["theme"], g["texts"], g["row_ids"], hld, rep=rep)
            a = {"facts": faithfulness.faithfulness_v1(adapter.prd_claim_text(prd, tix), g["texts"]), "motivation": (0.0, 0)}
            b = {"facts": faithfulness.faithfulness_v1(G.single_prompt_prd(g["theme"], g["texts"], rep), g["texts"]), "motivation": (0.0, 0)}
            if a["facts"][1] == 0 or b["facts"][1] == 0:      # a system returned no Problem Statement (API failure): excluded for BOTH
                skipped += 1
                continue
            o_rep.append(a["facts"][0]); b_rep.append(b["facts"][0])
            om_rep.append(a["motivation"][0]); bm_rep.append(b["motivation"][0])
            claims[0] += a["facts"][1]; claims[1] += b["facts"][1]
        return g, o_rep, b_rep, om_rep, bm_rep, claims, skipped

    import os
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max(1, int(os.getenv("EVAL_WORKERS", "4")))) as ex:
        for g, o_rep, b_rep, om_rep, bm_rep, claims, skipped in ex.map(one_group, groups):
            excluded += skipped
            total_claims[0] += claims[0]; total_claims[1] += claims[1]
            if not o_rep:
                continue
            ours.append(float(np.mean(o_rep))); base.append(float(np.mean(b_rep)))
            m_ours.append(float(np.mean(om_rep))); m_base.append(float(np.mean(bm_rep)))
            runstate.report("c3", len(ours), len(groups), f"facts agentopm={ours[-1]:.2f} baseline={base[-1]:.2f}")
            print(f"group {g['gid']}: facts agentopm={ours[-1]:.2f} baseline={base[-1]:.2f} ")
    mean_claims = (total_claims[0] / max(1, len(groups) * reps), total_claims[1] / max(1, len(groups) * reps))
    note = (("DEMO " if demo else "") + f"v1 metric (same ruler as the first evaluation): claims of Problem Statement + Goals + User Stories vs the first 30 reviews; claims/PRD agentopm {mean_claims[0]:.1f}, "
            f"baseline {mean_claims[1]:.1f}; excluded {excluded} generation(s) with no Problem Statement from either system")
    r = results.MatrixResult("c3_faithfulness", split, "single_llm_prompt", float(np.mean(ours)), float(np.mean(base)),
                             stats.mean_ci(ours)[1], stats.paired_mean_diff_ci(ours, base)[1],
                             f"{len(ours)} groups", f"{reps} (temp 0.3 both, judge sees all reviews)", notes=note)
    row = r.to_row("demo" if demo else "c3", h)
    print(row["agentopm_value"], row["baseline_value"], row["difference"], row["meets_target"])
    if not demo:
        results.append_matrix([row])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="dev"); ap.add_argument("--n-groups", type=int)
    ap.add_argument("--demo", action="store_true"); a = ap.parse_args(); run(a.split, a.n_groups, a.demo)
