# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The competitors for C1/C2 (K-means, LDA, BERTopic without refinement) plus wrappers that
#       call AgentoPM's real clusterer.
# WHY: A result only means something next to a simple alternative on the same data.
# WORKS WITH: Used by components c1 and c2; calls src/pipeline/stage2_analysis/clusterer.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Clustering baselines. Every function: (texts, embeddings, seed, k) -> int labels (-1 = noise)."""
import numpy as np


def kmeans(texts, emb, seed, k):
    from sklearn.cluster import KMeans
    return KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(emb)


def lda(texts, emb, seed, k):
    from sklearn.decomposition import LatentDirichletAllocation
    from sklearn.feature_extraction.text import CountVectorizer
    X = CountVectorizer(stop_words="english", min_df=2, max_df=0.5).fit_transform(texts)
    theta = LatentDirichletAllocation(n_components=k, random_state=seed, max_iter=20).fit_transform(X)
    return theta.argmax(axis=1)


def _assign_noise(labels, emb):
    """Category level partitions EVERY review (K-means/LDA do), so HDBSCAN noise goes to the nearest theme centroid.
    Applied identically to AgentoPM and the BERTopic baseline, so it cannot favour either."""
    ids = [c for c in set(labels.tolist()) if c != -1]
    if not ids or (labels == -1).sum() == 0:
        return labels
    cents = np.stack([emb[labels == c].mean(0) for c in ids])
    out = labels.copy()
    for i in np.where(labels == -1)[0]:
        out[i] = ids[int(np.argmax(cents @ emb[i]))]
    return out


def _agentopm(texts, emb, seed, k, disambiguate, taxonomy=None):
    from src.pipeline.stage2_analysis.clusterer import cluster_feedback
    res = cluster_feedback(texts, emb.tolist(), disambiguate=disambiguate, seed=seed, target_topics=k, taxonomy=taxonomy)
    labels = np.full(len(texts), -1)
    area_ids = {}
    for cid, members in res["clusters"].items():
        label = int(cid)
        if taxonomy and res.get("topic_area"):              # reviews inherit their theme's area
            label = area_ids.setdefault(res["topic_area"].get(cid, "Other"), len(area_ids))
        for i, _ in members:
            labels[i] = label
    return _assign_noise(labels, emb)


def bertopic_no_disambiguation(texts, emb, seed, k):
    """Same BERTopic/UMAP/HDBSCAN stack, LLM merge pass switched OFF (the ablation the spec asks for)."""
    return _agentopm(texts, emb, seed, k, disambiguate=False)


def agentopm_full(texts, emb, seed, k):
    """AgentoPM as shipped: BERTopic + refinement (reassign / LLM-checked merge / split). No labels of any kind used."""
    return _agentopm(texts, emb, seed, k, disambiguate=True)


def agentopm_taxonomy(texts, emb, seed, k):
    """AgentoPM + a PM-supplied area list (config c1.taxonomy). It uses side information the baselines do not have, so it
    is reported as an INFORMATIONAL row, never as the official comparison."""
    from evaluation.common.config import load_config
    tax = [(t["name"], t["definition"]) for t in load_config()["components"]["c1_clustering_category"].get("taxonomy", [])]
    return _agentopm(texts, emb, seed, k, disambiguate=True, taxonomy=tax or None)


BASELINES = {"kmeans": kmeans, "lda": lda, "bertopic_no_disambiguation": bertopic_no_disambiguation}
