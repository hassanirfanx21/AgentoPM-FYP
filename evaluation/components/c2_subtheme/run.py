# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: C2: inside one category, can it separate sub-themes (e.g. 'export crashes' vs 'export
#       slow')? AgentoPM vs BERTopic without refinement, scored by ARI.
# WHY: Tests the same clusterer at the finer zoom level, where the refine pass matters.
# WORKS WITH: Uses annotation C2 consensus labels.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
C2: sub-theme clustering inside one category, AgentoPM vs BERTopic-without-disambiguation.
Gold = human sub-theme labels (annotation/c2_consensus.csv: row_id, category, subtheme). Needs annotation first:
  python -m evaluation.annotation_tools.export_sheets --component c2 --split dev
"""
import argparse

import numpy as np

from evaluation.common import ann, lock, metrics, results, stats
from evaluation.common.config import load_config
from evaluation.common.embeddings import embed
from evaluation.data.prepare_data import load_split
from evaluation.baselines import clustering as B


def run(split, demo=False):
    cfg = load_config()
    h = lock.require_frozen("c2") if split == "eval" else lock.config_hash()
    gold = ann.consensus("c2", split)
    if gold is None:
        ann.need("c2", "Run export_sheets --component c2, have 3 raters label sub-themes, then annotation_tools.agreement --component c2.")
    min_n = cfg["components"]["c2_clustering_subtheme"]["min_eval_reviews_per_subtheme"]
    df = load_split(split, clusterable_only=True)
    seeds = cfg["statistics"]["clustering_seeds"]
    per_seed = {"agentopm": [], "bertopic_no_disambiguation": []}
    for cat, g in gold.groupby("category"):
        counts = g["subtheme"].value_counts()
        g = g[g["subtheme"].isin(counts[counts >= min_n].index)]
        if g["subtheme"].nunique() < 2:
            continue
        pool = df[df["category"] == cat].reset_index(drop=True)
        texts, emb = pool["text"].tolist(), embed(pool["text"].tolist())
        pos = {r: i for i, r in enumerate(pool["row_id"])}
        idx = [pos[r] for r in g["row_id"] if r in pos]
        truth = g.set_index("row_id").loc[[pool["row_id"][i] for i in idx], "subtheme"].tolist()
        for j, s in enumerate(seeds):
            for name, fn in (("agentopm", B.bertopic_no_disambiguation if demo else B.agentopm_full),
                             ("bertopic_no_disambiguation", B.bertopic_no_disambiguation)):
                lab = fn(texts, emb, s, 0)
                per_seed[name].append(metrics.ari(truth, np.asarray(lab)[idx]))
    a, b = per_seed["agentopm"], per_seed["bertopic_no_disambiguation"]
    if not a:
        raise SystemExit("No sub-theme has enough annotated reviews (config min_eval_reviews_per_subtheme).")
    r = results.MatrixResult("c2_ari", split, "bertopic_no_disambiguation", float(np.mean(a)), float(np.mean(b)),
                             stats.mean_ci(a)[1], stats.paired_mean_diff_ci(a, b)[1],
                             f"{len(a)} category-seed runs", f"{len(seeds)} seeds", notes="DEMO" if demo else "")
    row = r.to_row("demo" if demo else "c2", h)
    print(row["agentopm_value"], row["baseline_value"], row["difference"], row["meets_target"])
    if not demo:
        results.append_matrix([row])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="dev"); ap.add_argument("--demo", action="store_true")
    a = ap.parse_args(); run(a.split, a.demo)
