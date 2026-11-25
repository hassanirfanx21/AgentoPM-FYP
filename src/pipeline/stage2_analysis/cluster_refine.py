# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The clean-up pass after BERTopic: move stray reviews to the nearer theme, merge themes
#       that are really the same (LLM-checked), split themes that mix two problems.
# WHY: BERTopic alone often over-splits or glues things together. This pass fixes that with a hard
#      cap on LLM calls so cost stays bounded.
# WORKS WITH: Called by clusterer.py; tested by tests/test_cluster_refine.py; measured by
#             evaluation C1/C2.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
cluster_refine.py: the "disambiguation" step after BERTopic, made to actually change the clusters.

The old pass only asked the LLM about cluster pairs whose centroid similarity fell inside a narrow 0.77 to 0.92 band
(at most 12 checks), so on real data it almost never fired. This pass does three bounded things:

  1. REASSIGN  items that sit clearly closer to another cluster's centroid than to their own (no LLM).
  2. MERGE     cluster pairs: auto-merge near-duplicates (>= auto_merge_sim), ask the LLM about plausible pairs
               (>= candidate_sim) strongest first, within a call budget.
  3. SPLIT     big, loosely-knit clusters: try 2-means; keep the split only if it is geometrically real (silhouette,
               minimum part size) AND the LLM confirms the two halves are different problems.

Everything is deterministic given the seed, every LLM call is injected (tests use fakes), and the call budget is hard.
"""
import logging
from typing import Callable, Optional

import numpy as np

logger = logging.getLogger(__name__)


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def _centroid(emb: np.ndarray, members: list) -> np.ndarray:
    return _unit(np.mean(emb[[i for i, _ in members]], axis=0))


def reassign_outliers(clusters: dict, emb: np.ndarray, margin: float = 0.08, min_size: int = 6) -> int:
    """Move an item to another cluster when that centroid is closer by more than `margin`. Returns items moved."""
    ids = list(clusters)
    if len(ids) < 2:
        return 0
    cents = {c: _centroid(emb, m) for c, m in clusters.items()}
    C = np.stack([cents[c] for c in ids])
    moves = []
    for ci, members in clusters.items():
        if len(members) <= min_size:
            continue
        for item in members:
            sims = C @ _unit(emb[item[0]])
            own = sims[ids.index(ci)]
            best = int(np.argmax(sims))
            if ids[best] != ci and sims[best] - own > margin:
                moves.append((item, ci, ids[best]))
    for item, src, dst in moves:
        if len(clusters[src]) > min_size:
            clusters[src].remove(item)
            clusters[dst].append(item)
    return len(moves)


def merge_candidates(clusters: dict, emb: np.ndarray, min_sim: float) -> list[tuple[float, int, int]]:
    ids = list(clusters)
    cents = {c: _centroid(emb, m) for c, m in clusters.items()}
    out = []
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            s = float(cents[ids[a]] @ cents[ids[b]])
            if s >= min_sim:
                out.append((s, ids[a], ids[b]))
    return sorted(out, reverse=True)


def coherence(emb: np.ndarray, members: list) -> float:
    c = _centroid(emb, members)
    return float(np.mean(emb[[i for i, _ in members]] @ c)) if members else 0.0


def try_split(members: list, emb: np.ndarray, seed: int = 42, min_part: int = 8, min_silhouette: float = 0.10):
    """2-means on the member embeddings; returns (part_a, part_b) when the split is geometrically real, else None."""
    if len(members) < 2 * min_part:
        return None
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    X = emb[[i for i, _ in members]]
    labels = KMeans(n_clusters=2, n_init=10, random_state=seed).fit_predict(X)
    a = [m for m, l in zip(members, labels) if l == 0]
    b = [m for m, l in zip(members, labels) if l == 1]
    if min(len(a), len(b)) < min_part:
        return None
    if float(silhouette_score(X, labels, metric="cosine")) < min_silhouette:
        return None
    return a, b


def refine_clusters(
    clusters: dict,
    emb: np.ndarray,
    merge_check: Callable[[list[str], list[str]], bool],
    split_check: Optional[Callable[[list[str], list[str]], bool]] = None,
    *,
    auto_merge_sim: float = 0.92,
    candidate_sim: float = 0.68,
    llm_budget: int = 30,
    split_below_coherence: float = 0.62,
    split_min_size: int = 24,
    seed: int = 42,
) -> dict:
    """Refine `clusters` (cluster_id -> [(index, text)]) in place. Returns a report of what changed."""
    report = {"moved": 0, "merged": 0, "split": 0, "llm_calls": 0}
    report["moved"] = reassign_outliers(clusters, emb)

    # ---- merge (strongest candidates first, hard LLM budget) ---------------------------------------
    changed = True
    while changed and len(clusters) > 1:
        changed = False
        for sim, a, b in merge_candidates(clusters, emb, candidate_sim):
            if a not in clusters or b not in clusters:
                continue
            if sim >= auto_merge_sim:
                ok = True
            elif report["llm_calls"] < llm_budget:
                report["llm_calls"] += 1
                ok = bool(merge_check([t for _, t in clusters[a]], [t for _, t in clusters[b]]))
            else:
                continue
            if ok:
                clusters[a].extend(clusters.pop(b))
                report["merged"] += 1
                changed = True
                break                       # centroids changed: recompute candidates

    # ---- split loosely-knit big clusters --------------------------------------------------------------
    if split_check is not None:
        next_id = (max(clusters) + 1) if clusters else 0
        for cid in sorted(list(clusters), key=lambda c: -len(clusters[c])):
            members = clusters[cid]
            if len(members) < split_min_size or coherence(emb, members) >= split_below_coherence:
                continue
            parts = try_split(members, emb, seed)
            if parts is None or report["llm_calls"] >= llm_budget:
                continue
            report["llm_calls"] += 1
            if split_check([t for _, t in parts[0]], [t for _, t in parts[1]]):
                clusters[cid], clusters[next_id] = parts[0], parts[1]
                next_id += 1
                report["split"] += 1
    logger.info(f"   Refinement: moved {report['moved']} items, merged {report['merged']}, split {report['split']} "
                f"({report['llm_calls']} LLM checks)")
    return report


def top_terms(members: list, all_texts: list[str], k: int = 8) -> list[str]:
    """Quick keyword labels for clusters created by a split (BERTopic only knows the original topics)."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    try:
        vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1).fit(all_texts)
        X = vec.transform([t for _, t in members]).mean(axis=0).A1
        terms = np.array(vec.get_feature_names_out())
        return terms[np.argsort(-X)[:k]].tolist()
    except Exception:
        return []
