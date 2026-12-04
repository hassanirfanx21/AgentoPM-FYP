# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Bootstrap confidence intervals, including paired differences between two systems.
# WHY: A difference only counts if its interval excludes zero.
# WORKS WITH: Used by all components.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Bootstrap confidence intervals (single metric and PAIRED differences between two methods)."""

from typing import Callable, Sequence

import numpy as np


def percentile_ci(samples: Sequence[float], level: float = 0.95) -> tuple[float, float]:
    a = (1 - level) / 2
    lo, hi = np.nanpercentile(np.asarray(samples, dtype=float), [100 * a, 100 * (1 - a)])
    return float(lo), float(hi)


def bootstrap_metric(metric: Callable[[np.ndarray], float], n_items: int, n_boot: int = 10000,
                     level: float = 0.95, seed: int = 0) -> tuple[float, tuple[float, float]]:
    """metric(indices) -> value. Items are resampled with replacement; returns (point estimate, CI)."""
    rng = np.random.default_rng(seed)
    point = float(metric(np.arange(n_items)))
    vals = [metric(rng.integers(0, n_items, n_items)) for _ in range(n_boot)]
    return point, percentile_ci(vals, level)


def paired_bootstrap_diff(metric_a: Callable[[np.ndarray], float], metric_b: Callable[[np.ndarray], float],
                          n_items: int, n_boot: int = 10000, level: float = 0.95,
                          seed: int = 0) -> tuple[float, tuple[float, float]]:
    """
    CI of metric_a - metric_b where BOTH are computed on the SAME resampled items (paired), so the
    interval reflects the difference between methods, not the noise of the dataset.
    """
    rng = np.random.default_rng(seed)
    point = float(metric_a(np.arange(n_items)) - metric_b(np.arange(n_items)))
    diffs = []
    for _ in range(n_boot):
        idx = rng.integers(0, n_items, n_items)
        diffs.append(metric_a(idx) - metric_b(idx))
    return point, percentile_ci(diffs, level)


def mean_ci(values: Sequence[float], n_boot: int = 10000, level: float = 0.95, seed: int = 0):
    """Mean with bootstrap CI (for per-seed / per-app / per-item scores)."""
    v = np.asarray(values, dtype=float)
    return bootstrap_metric(lambda idx: v[idx].mean(), len(v), n_boot, level, seed)


def paired_mean_diff_ci(a: Sequence[float], b: Sequence[float], n_boot: int = 10000, level: float = 0.95, seed: int = 0):
    a_, b_ = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return paired_bootstrap_diff(lambda i: a_[i].mean(), lambda i: b_[i].mean(), len(a_), n_boot, level, seed)
