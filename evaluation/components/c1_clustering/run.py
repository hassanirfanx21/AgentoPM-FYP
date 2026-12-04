# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: C1: do broad categories come out right? AgentoPM vs K-means, LDA and BERTopic, scored with
#       ARI and V-measure against the dataset's own category labels.
# WHY: Tests the clustering at the 'big topic' zoom level.
# WORKS WITH: Uses baselines/clustering.py, data/prepare_data.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
C1: category-level clustering. AgentoPM (BERTopic + LLM disambiguation) vs K-means, LDA, BERTopic-no-disambiguation.
Gold = the dataset `category` label. Customer Support excluded. Noise counted as singletons (honest).

  python -m evaluation.components.c1_clustering.run --split dev [--max-items N] [--demo]
--demo : AgentoPM runs WITHOUT the LLM merge step and results are NOT written to the official matrix.
--split eval requires the freeze lock.
"""
import argparse

import numpy as np

from evaluation.common import lock, metrics, results, runstate, stats
from evaluation.common.config import load_config
from evaluation.common.embeddings import embed
from evaluation.data.prepare_data import load_split
from evaluation.baselines import clustering as B


def run(split: str, max_items: int | None = None, demo: bool = False):
    cfg = load_config()
    c = cfg["components"]["c1_clustering_category"]
    h = lock.require_frozen("c1") if split == "eval" else lock.config_hash()
    df = load_split(split, clusterable_only=True)
    n = max_items or c["max_items"]
    if len(df) > n:
        df = df.sample(n, random_state=cfg["data"]["split_seed"]).reset_index(drop=True)
    texts, truth = df["text"].tolist(), df["category"].tolist()
    emb = embed(texts)
    k = len(set(truth))
    seeds = cfg["statistics"]["clustering_seeds"]
    runners = dict(B.BASELINES)
    runners["agentopm"] = B.bertopic_no_disambiguation if demo else B.agentopm_full
    with_tax = bool(c.get("taxonomy")) and not demo
    if with_tax:
        runners["agentopm_taxonomy"] = B.agentopm_taxonomy
    preds = {}
    for name, fn in runners.items():
        preds[name] = []
        for j, s in enumerate(seeds, 1):
            preds[name].append(fn(texts, emb, s, k))
            runstate.report("c1", j, len(seeds), name)

    def scores(name, fn):
        return [fn(truth, noise_pred) for noise_pred in preds[name]]

    ari_s = {nm: scores(nm, metrics.ari) for nm in preds}
    v_s = {nm: scores(nm, lambda t, p: metrics.v_measure(t, p)[2]) for nm in preds}
    out = {}
    for tid, table in (("c1_ari", ari_s), ("c1_vmeasure", v_s)):
        base = {nm: float(np.mean(v)) for nm, v in table.items() if nm not in ("agentopm", "agentopm_taxonomy")}
        best, bval = results.decisive_baseline(tid, base)
        a = float(np.mean(table["agentopm"]))
        lo, hi = stats.paired_mean_diff_ci(table["agentopm"], table[best], n_boot=cfg["statistics"]["bootstrap_resamples"])[1]
        out[tid] = results.MatrixResult(tid, split, best, a, bval, stats.mean_ci(table["agentopm"])[1], (lo, hi),
                                        f"{len(df)} reviews, {k} categories", f"{len(seeds)} seeds",
                                        notes="DEMO: no LLM merge" if demo else "")
    rows = [r.to_row("demo" if demo else "c1", h) for r in out.values()]
    for r in rows:
        print({k_: r[k_] for k_ in ("metric", "compared_against", "baseline_value", "agentopm_value", "difference", "meets_target")})
    if not demo:
        results.append_matrix(rows)
    if with_tax:                                  # informational only: uses the category definitions as side information
        info = []
        for tid, table in (("c1_ari", ari_s), ("c1_vmeasure", v_s)):
            base = {nm: float(np.mean(v)) for nm, v in table.items() if nm not in ("agentopm", "agentopm_taxonomy")}
            best, bval = results.decisive_baseline(tid, base)
            a = float(np.mean(table["agentopm_taxonomy"]))
            ci = stats.paired_mean_diff_ci(table["agentopm_taxonomy"], table[best], n_boot=cfg["statistics"]["bootstrap_resamples"])[1]
            info.append(results.MatrixResult(tid, split, best, a, bval, None, ci, f"{len(df)} reviews, {k} categories",
                                             f"{len(seeds)} seeds", notes="INFORMATIONAL: AgentoPM given the category definitions").to_row("c1-taxonomy", h))
        results.append_provisional(info)
        for r in info:
            print("taxonomy-guided:", {k_: r[k_] for k_ in ("metric", "baseline_value", "agentopm_value", "difference")})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "eval"])
    ap.add_argument("--max-items", type=int)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    run(a.split, a.max_items, a.demo)
