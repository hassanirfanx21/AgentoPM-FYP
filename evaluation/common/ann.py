# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Finds and reads annotation files for a split.
# WHY: A component can only ever see the annotations of its own split (dev vs eval).
# WORKS WITH: Used by c2, c4, c6.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Access to annotation files. One sub-folder per split (annotation/dev, annotation/eval): a component can never read
the other split's labels. Components refuse to claim final numbers without them."""
from pathlib import Path

import pandas as pd

ANN_ROOT = Path(__file__).resolve().parents[1] / "annotation"


def ann_dir(split: str) -> Path:
    d = ANN_ROOT / split
    d.mkdir(parents=True, exist_ok=True)
    return d


def consensus(name: str, split: str) -> pd.DataFrame | None:
    p = ann_dir(split) / f"{name}_consensus.csv"
    return pd.read_csv(p) if p.exists() else None


def llm_rated(split: str) -> bool:
    return (ANN_ROOT / split / "LLM_RATED.flag").exists()


def need(name: str, how: str):
    raise SystemExit(f"[needs human annotation] {name}_consensus.csv not found for this split in evaluation/annotation/.\n{how}")
