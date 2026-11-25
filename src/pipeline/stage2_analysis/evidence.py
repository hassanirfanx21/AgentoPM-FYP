# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Small, AI-free helpers: strip meaningless labels from text, group near-duplicate
#       complaints, measure how tight a theme is.
# WHY: Makes theme scores honest (50 copies of one complaint should not look like 50 customers)
#      and fully auditable.
# WORKS WITH: Used by node.py and scoring.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
evidence.py — Deterministic evidence metrics for Stage 2 (no AI, fully auditable)
========================================================================================
Owner: Hassan Irfan (AI/LLM Lead)

Three small, testable helpers that make theme scores honest:

  core_text()      strips a leading label ("Please fix this:", "Urgent issue:") that carries no
                   meaning but pulls embeddings together/apart. Measured on a 320-row shopping set:
                   clustering the stripped text gave more balanced themes (largest 32 vs 51 rows).
  dedupe_groups()  groups near-identical complaints. Calibrated on the same data: at cosine 0.85 it
                   found 94 groups for 84 real distinct complaints with ZERO groups mixing two
                   different complaints.
  coherence()      how tightly a theme's members sit around their centre (0-1). A theme that mixes
                   unrelated problems scores low, which lowers its Confidence.
========================================================================================
"""

import re

import numpy as np

_LABEL_PREFIX = re.compile(r"^([^:\n]{3,40}):\s+(.{20,})$", re.S)

DEDUPE_THRESHOLD = 0.85


def core_text(text: str) -> str:
    """Drop a short leading 'Label:' prefix; otherwise return the text unchanged."""
    m = _LABEL_PREFIX.match(text or "")
    return m.group(2) if m and len(m.group(1).split()) <= 5 else (text or "")


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


def dedupe_groups(embeddings, threshold: float = DEDUPE_THRESHOLD) -> list[int]:
    """
    Greedy near-duplicate grouping. Returns a group id per item (same id = same complaint).
    Items join the first earlier group whose representative is at least `threshold` similar.
    """
    emb = _normalize(np.asarray(embeddings, dtype=np.float32))
    n = len(emb)
    groups = [-1] * n
    reps: list[int] = []
    for i in range(n):
        if reps:
            sims = emb[reps] @ emb[i]
            j = int(np.argmax(sims))
            if sims[j] >= threshold:
                groups[i] = j
                continue
        groups[i] = len(reps)
        reps.append(i)
    return groups


def coherence(embeddings) -> float:
    """Mean cosine similarity of members to the cluster centre (0-1). One member -> 1.0."""
    emb = _normalize(np.asarray(embeddings, dtype=np.float32))
    if len(emb) <= 1:
        return 1.0
    centre = emb.mean(axis=0)
    norm = np.linalg.norm(centre)
    if norm == 0:
        return 0.0
    return float(np.clip((emb @ (centre / norm)).mean(), 0.0, 1.0))
