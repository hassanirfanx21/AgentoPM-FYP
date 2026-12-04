# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Cached sentence embeddings using the same model and text cleaning as the product.
# WHY: Same representation for product and baselines; cached so re-runs are instant.
# WORKS WITH: Used by C1, C2, C6.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Cached embeddings (same all-MiniLM-L6-v2 model and the same label-stripping AgentoPM uses)."""

import hashlib

import numpy as np

from evaluation.common.config import RESULTS_DIR, load_config

_CFG = load_config()
_DIR = RESULTS_DIR.parent / _CFG["embeddings"]["cache_dir"]


def embed(texts: list[str], core: bool = True) -> np.ndarray:
    """L2-normalised embeddings, cached by content hash. core=True strips 'Label:' prefixes like Stage 2 does."""
    from src.pipeline.stage2_analysis.embedder import embed_texts
    from src.pipeline.stage2_analysis.evidence import core_text

    prepared = [core_text(t) if core else t for t in texts]
    key = hashlib.sha256((_CFG["embeddings"]["model"] + "\x00".join(prepared)).encode()).hexdigest()[:24]
    path = _DIR / f"{key}.npy"
    if path.exists():
        return np.load(path)
    _DIR.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(embed_texts(prepared), dtype=np.float32)
    np.save(path, arr)
    return arr
