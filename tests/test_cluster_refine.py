# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests the cluster clean-up pass: reassign, merge, split and the hard LLM-call budget.
# WHY: Proves the refinement does real work but cannot run away on cost.
# WORKS WITH: stage2_analysis/cluster_refine.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import numpy as np

from src.pipeline.stage2_analysis import cluster_refine as R


def blob(center, n, seed, spread=0.05):
    rng = np.random.default_rng(seed)
    v = np.array(center, float) + rng.normal(0, spread, (n, len(center)))
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def make(blobs):
    emb, clusters, idx = [], {}, 0
    for cid, (c, n, seed) in enumerate(blobs):
        e = blob(c, n, seed)
        clusters[cid] = [(idx + k, f"t{idx + k}") for k in range(n)]
        emb.append(e)
        idx += n
    return clusters, np.vstack(emb)


def test_outlier_is_moved_to_the_closer_cluster():
    clusters, emb = make([([1, 0, 0], 10, 1), ([0, 1, 0], 10, 2)])
    stray = clusters[0].pop()                       # an item of cluster 0 that really looks like cluster 1
    emb[stray[0]] = np.array([0, 1, 0.01]) / np.linalg.norm([0, 1, 0.01])
    clusters[0].append(stray)
    assert R.reassign_outliers(clusters, emb) == 1
    assert stray in clusters[1] and stray not in clusters[0]


def test_near_duplicate_clusters_merge_without_llm_and_distinct_ones_do_not():
    clusters, emb = make([([1, 0, 0], 10, 1), ([1, 0.02, 0], 10, 2), ([0, 0, 1], 10, 3)])
    calls = []
    rep = R.refine_clusters(clusters, emb, lambda a, b: calls.append(1) or False)
    assert rep["merged"] == 1 and len(clusters) == 2 and not calls


def test_llm_budget_is_a_hard_limit():
    clusters, emb = make([([1, 0.0, 0], 8, 1), ([1, 0.5, 0], 8, 2), ([1, 1.0, 0], 8, 3), ([1, 1.5, 0], 8, 4)])
    calls = []
    R.refine_clusters(clusters, emb, lambda a, b: calls.append(1) or False, llm_budget=2, candidate_sim=0.5)
    assert len(calls) <= 2


def test_llm_confirmed_merge_happens():
    clusters, emb = make([([1, 0, 0], 10, 1), ([1, 0.6, 0], 10, 2)])
    rep = R.refine_clusters(clusters, emb, lambda a, b: True, candidate_sim=0.6)
    assert rep["merged"] == 1 and len(clusters) == 1


def test_split_needs_real_geometry_and_llm_confirmation():
    big = np.vstack([blob([1, 0, 0], 20, 1, 0.15), blob([0, 1, 0], 20, 2, 0.15)])
    clusters = {0: [(i, f"t{i}") for i in range(40)]}
    R.refine_clusters(clusters, big, lambda a, b: False, split_check=lambda a, b: False, split_below_coherence=0.8)
    assert len(clusters) == 1                                    # LLM says same problem -> not split
    R.refine_clusters(clusters, big, lambda a, b: False, split_check=lambda a, b: True, split_below_coherence=0.8)
    assert len(clusters) == 2


def test_tight_cluster_is_never_split():
    tight = blob([1, 0, 0], 40, 3, 0.02)
    clusters = {0: [(i, f"t{i}") for i in range(40)]}
    R.refine_clusters(clusters, tight, lambda a, b: False, split_check=lambda a, b: True)
    assert len(clusters) == 1


def test_top_terms_labels_new_clusters():
    members = [(0, "coupon discount total wrong"), (1, "coupon discount raised price")]
    terms = R.top_terms(members, [t for _, t in members] + ["search is slow"])
    assert "coupon" in terms or "discount" in terms
