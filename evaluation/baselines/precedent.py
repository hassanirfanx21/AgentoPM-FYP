# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The C6 competitor: a fixed cosine-similarity threshold.
# WHY: The simplest possible 'have we seen this before' rule.
# WORKS WITH: Used by c6_precedent/run.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Precedent baseline: plain fixed cosine threshold on embeddings (no LLM verification)."""
import numpy as np


def cosine_scores(a_vecs: np.ndarray, b_vecs: np.ndarray) -> np.ndarray:
    return np.sum(a_vecs * b_vecs, axis=1)          # inputs are L2-normalised
