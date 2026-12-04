# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Picks the same review groups / stories for every system, deterministically.
# WHY: Fair comparison: product and baseline see identical inputs.
# WORKS WITH: Used by C3-C5.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Deterministic sampling of review groups / stories shared by C3-C5 so every system sees identical inputs."""
import numpy as np

from evaluation.common.config import load_config
from evaluation.data.prepare_data import load_split


def sample_groups(split: str, n_groups: int, max_per_group: int):
    """Round-robin over clusterable categories; each group = up to max_per_group reviews of ONE category."""
    cfg = load_config()
    df = load_split(split, clusterable_only=True)
    rng = np.random.default_rng(cfg["data"]["split_seed"])
    cats = sorted(df["category"].unique())
    pools = {c: df[df["category"] == c].sample(frac=1, random_state=int(rng.integers(1e6))).reset_index(drop=True)
             for c in cats}
    groups, used = [], {c: 0 for c in cats}
    i = 0
    while len(groups) < n_groups:
        c = cats[i % len(cats)]
        i += 1
        chunk = pools[c].iloc[used[c]:used[c] + max_per_group]
        if len(chunk) < 8:
            if i > 10 * n_groups:
                break
            continue
        used[c] += max_per_group
        groups.append({"gid": len(groups), "theme": c, "row_ids": chunk["row_id"].tolist(), "texts": chunk["text"].tolist()})
    return groups
