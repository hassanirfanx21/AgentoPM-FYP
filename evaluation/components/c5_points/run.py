# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: C5: story-point accuracy on real human estimates (Deep-SE) from 6 projects the map never
#       saw.
# WHY: The only fully independent test: real labels, held-out projects.
# WORKS WITH: Uses data/deepse.py, calibration map, rubric agent, baselines.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
C5: story points, scored against REAL human estimates (Deep-SE dataset, 16 open-source Jira projects).

For every sampled issue:  AgentoPM rubric (four 1-3 ratings by the real rubric agent) -> rubric sum -> calibrated points map.
Compared with: random guessing (Standardized Accuracy = 0 by definition) and the same LLM asked for points with no rubric.

  dev  : 10 projects. The map is fitted leave-one-PROJECT-out (the map that scores a project never saw that project).
  eval : the 6 held-out projects, run once after the freeze, with the map fitted on the dev projects and saved in
         src/models/rubric_calibration.json (python -m evaluation.components.c5_points.fit --write).

Metrics: Standardized Accuracy (Shepperd & MacDonell), % within one Fibonacci step, MAE.
"""
import argparse

import numpy as np

from evaluation.baselines import generation as G
from evaluation.calibration import fit_rubric_map as F
from evaluation.common import lock, metrics, results, runstate, stats
from evaluation.common.config import load_config
from evaluation.common.itemcache import cached
from evaluation.data import deepse


def _workers() -> int:
    import os
    return max(1, int(os.getenv("EVAL_WORKERS", "6")))


def _stub_context(project: str) -> str:
    return (f"Open-source software project '{project}' tracked in Jira. No architecture document is available: judge the "
            "technical scope, dependencies and uncertainty from the issue text itself.")


def rubric_sums(df, project: str, batch: int) -> list:
    """Real rubric agent on each issue. Returns [{'sum': int, 'ok': bool}], cached per batch (product-code scoped)."""
    from src.models.synthesis import JiraStory
    from src.pipeline.stage3_synthesis.rubric_agent import evaluate_stories_rubric_batch
    from concurrent.futures import ThreadPoolExecutor
    parts = [df.iloc[s:s + batch] for s in range(0, len(df), batch)]

    def one(part):
        def compute(part=part):
            stories = [JiraStory(summary=t[:250], acceptance_criteria=[(d[:500] or "(no description)")])
                       for t, d in zip(part["title"], part["description"])]
            evaluate_stories_rubric_batch(stories, _stub_context(project))
            return [{"sum": st.ac_complexity + st.technical_unknowns + st.system_dependencies + st.unfamiliar_tech,
                     "ok": st.story_points is not None} for st in stories]

        return cached("c5_rubric", [project, list(part["issuekey"])], compute, scope="product",
                      valid=lambda v: all(x["ok"] for x in v))

    with ThreadPoolExecutor(_workers()) as ex:
        out: list = []
        for r in ex.map(one, parts):
            out += r
    return out


def llm_points(df, batch: int) -> list:
    from concurrent.futures import ThreadPoolExecutor
    parts = [df.iloc[s:s + batch] for s in range(0, len(df), batch)]
    one = lambda part: G.llm_points_no_rubric_batch([{"title": t, "description": d} for t, d in zip(part["title"], part["description"])])  # noqa: E731
    with ThreadPoolExecutor(_workers()) as ex:
        out: list = []
        for r in ex.map(one, parts):
            out += r
    return out


def collect(projects: list[str], cfg: dict, split: str = "dev") -> "list[dict]":
    c = cfg["components"]["c5_story_points"]
    seed = cfg["data"]["split_seed"]
    rows: list[dict] = []
    for i, p in enumerate(projects, 1):
        df = deepse.sample(p, c["issues_per_project_eval"] if split == "eval" else c["issues_per_project"], seed)
        sums = rubric_sums(df, p, c["batch_size"])
        llm = llm_points(df, c["batch_size"])
        for (_, r), sm, lp in zip(df.iterrows(), sums, llm):
            rows.append({"project": p, "issuekey": r["issuekey"], "points": int(r["points"]), "rubric_sum": sm["sum"],
                         "rubric_ok": sm["ok"], "llm_points": lp})
        runstate.report("c5", i, len(projects), f"{p}: {len(df)} issues")
    return rows


def run(split: str):
    import pandas as pd
    cfg = load_config()
    c = cfg["components"]["c5_story_points"]
    h = lock.require_frozen("c5") if split == "eval" else lock.config_hash()
    dev_p, test_p = deepse.split_projects(cfg["data"]["split_seed"], c["dev_projects"])
    df = pd.DataFrame(collect(dev_p if split == "dev" else test_p, cfg, split))
    df = df[df["rubric_ok"] & df["llm_points"].notna()].reset_index(drop=True)      # all three systems must have an answer
    if df.empty:
        raise SystemExit("C5: no issue could be scored by the rubric agent (LLM unavailable?)")
    ref = df["points"].to_numpy(float)
    default = F.default_map()
    est_default = np.array([default[int(s)] for s in df["rubric_sum"]], float)

    if split == "dev":
        # leave-one-project-out: the map scoring a project is fitted on the OTHER dev projects
        est = np.zeros(len(df))
        for p in df["project"].unique():
            tr, te = df[df.project != p], df[df.project == p]
            m = F.fit_map(tr["rubric_sum"].to_numpy(float), tr["points"].to_numpy(float))
            est[te.index] = [m[int(s)] for s in te["rubric_sum"]]
        how = "map fitted leave-one-project-out"
    else:
        from src.models.synthesis import points_for_rubric_sum
        if not (F.OUT.exists()):
            raise SystemExit("C5 eval needs the calibration map: run `python -m evaluation.components.c5_points.fit --write` on dev first.")
        est = np.array([points_for_rubric_sum(int(s)) for s in df["rubric_sum"]], float)
        how = "map fitted on the dev projects"
    llm = np.array([deepse.snap(x) for x in df["llm_points"]], float)

    seed, n_sim, n = cfg["data"]["split_seed"], c["random_simulations"], len(df)
    nb = max(200, cfg["statistics"]["bootstrap_resamples"] // 10)
    sa = lambda e, r, k=n_sim: metrics.standardized_accuracy(e, r, k, seed)           # noqa: E731
    sa_ag, sa_llm, sa_def = sa(est, ref), sa(llm, ref), sa(est_default, ref)
    w1_ag, w1_llm = metrics.within_one_fibonacci_step(est, ref), metrics.within_one_fibonacci_step(llm, ref)
    mae_ag, mae_llm, mae_def = metrics.mar(est, ref), metrics.mar(llm, ref), metrics.mar(est_default, ref)
    sa_ci = stats.bootstrap_metric(lambda i: sa(est[i], ref[i], 200), n, nb)[1]
    w1_ci = stats.bootstrap_metric(lambda i: metrics.within_one_fibonacci_step(est[i], ref[i]), n, nb)[1]
    d_ci = stats.paired_bootstrap_diff(lambda i: sa(est[i], ref[i], 200), lambda i: sa(llm[i], ref[i], 200), n, nb)[1]
    where = f"{n} issues, {df['project'].nunique()} projects ({'dev' if split == 'dev' else 'held-out'})"
    note = (f"REAL human estimates (Deep-SE); {how}; MAE agentopm {mae_ag:.2f} / no-rubric LLM {mae_llm:.2f} / default map "
            f"{mae_def:.2f}; SA default map {sa_def:.2f}; within-1 no-rubric LLM {w1_llm:.0f}%")
    rows = [
        results.MatrixResult("c5_sa", split, "random_guessing (SA=0)", sa_ag, 0.0, sa_ci, None, where, "1000 sims", notes=note).to_row("c5", h),
        results.MatrixResult("c5_within1", split, "none (absolute target)", w1_ag, None, w1_ci, None, where, "1", notes=note, decimals=1).to_row("c5", h),
        results.MatrixResult("c5_vs_llm", split, "llm_without_rubric", sa_ag, sa_llm, sa_ci, d_ci, where, "1", notes=note).to_row("c5", h),
    ]
    for r in rows:
        print(r["metric"], r["agentopm_value"], r["baseline_value"], r["meets_target"])
    results.append_matrix(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    run(ap.parse_args().split)
