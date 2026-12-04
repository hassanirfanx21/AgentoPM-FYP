# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Writes result rows (official matrix, provisional/informational rows) with their tags and
#       checks them against targets.yaml.
# WHY: One consistent, auditable results file.
# WORKS WITH: Used by every component and report.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
results.py: writes the advisor-facing CSVs with the agreed schema.

evaluation_matrix.csv   one row per metric per component per run, vs the DECISIVE baseline
baseline_details.csv    the same columns, one row per baseline (so nothing is hidden)
stress_results.csv      robustness results (different shape: no baselines)
"""

import csv
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from evaluation.common.config import RESULTS_DIR, load_targets

MATRIX_COLUMNS = [
    "run_id", "run_date", "data_split", "component", "what_is_tested", "metric", "metric_explained",
    "higher_is_better", "compared_against", "baseline_value", "agentopm_value", "difference", "target",
    "target_rule", "meets_target", "agentopm_ci95", "difference_ci95", "statistically_supported",
    "sample_size", "repeats", "human_agreement", "notes", "config_hash",
]

STRESS_COLUMNS = [
    "run_id", "run_date", "area", "scenario", "what_we_did", "metric", "value", "unit", "target",
    "meets_target", "notes", "config_hash",
]


def _fmt(v, nd=3, sign=False) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    s = f"{v:+.{nd}f}" if sign else f"{v:.{nd}f}"
    return s


def _ci(ci: Optional[tuple], nd=3, sign=False) -> str:
    return "" if not ci else f"{_fmt(ci[0], nd, sign)} to {_fmt(ci[1], nd, sign)}"


def check_rule(kind: str, value: float, agentopm: float, baseline: Optional[float]) -> bool:
    if kind in ("abs_ge", "abs_gt"):
        return agentopm >= value if kind == "abs_ge" else agentopm > value
    if baseline is None:
        return False
    diff = agentopm - baseline
    return diff >= value - 1e-12 if kind == "diff_ge" else diff > value


HUMAN_REFERENCE_TARGETS = {"c2_ari", "c4_qus", "c6_precision"}      # C5 uses real human estimates, not LLM raters


@dataclass
class MatrixResult:
    target_id: str
    data_split: str
    compared_against: str
    agentopm_value: float
    baseline_value: Optional[float] = None
    agentopm_ci: Optional[tuple] = None
    difference_ci: Optional[tuple] = None
    sample_size: str = ""
    repeats: str = ""
    human_agreement: str = ""
    notes: str = ""
    decimals: int = 3
    extra: dict = field(default_factory=dict)

    def to_row(self, run_id: str, config_hash: str) -> dict:
        t = load_targets()[self.target_id]
        nd = self.decimals
        diff = None if self.baseline_value is None else self.agentopm_value - self.baseline_value
        meets = check_rule(t["kind"], t["value"], self.agentopm_value, self.baseline_value)
        supported = ""
        if self.difference_ci is not None:
            lo, hi = self.difference_ci
            supported = "YES" if (lo > 0 or hi < 0) else "NO"
        elif t["kind"].startswith("abs") and self.agentopm_ci is not None:
            supported = "YES" if self.agentopm_ci[0] > t["value"] else "NO"
        notes = self.notes
        if self.target_id in HUMAN_REFERENCE_TARGETS and (RESULTS_DIR.parent / "annotation" / self.data_split / "LLM_RATED.flag").exists():
            notes = ("LLM-RATED (3 LLM raters, not humans). " + notes).strip()
        import os
        env_run = os.environ.get("EVAL_RUN_ID")
        run_id = f"{env_run}/{run_id}" if env_run else run_id
        if self.data_split == "eval" and not self.target_id.startswith("c5_") and os.environ.get("EVAL_PROTOCOL") == "v2":
            notes = ("SECOND LOOK at the already-seen eval-v1 split (NOT independent). " + notes).strip()
        return {
            "run_id": run_id, "run_date": dt.date.today().isoformat(), "data_split": self.data_split,
            "component": t["component"], "what_is_tested": t["question"], "metric": t["metric"],
            "metric_explained": t["explained"], "higher_is_better": "yes",
            "compared_against": self.compared_against, "baseline_value": _fmt(self.baseline_value, nd),
            "agentopm_value": _fmt(self.agentopm_value, nd), "difference": _fmt(diff, nd, sign=True),
            "target": t["text"], "target_rule": f"{t['kind']} {t['value']}",
            "meets_target": "YES" if meets else "NO", "agentopm_ci95": _ci(self.agentopm_ci, nd),
            "difference_ci95": _ci(self.difference_ci, nd, sign=True), "statistically_supported": supported,
            "sample_size": self.sample_size, "repeats": self.repeats, "human_agreement": self.human_agreement,
            "notes": notes, "config_hash": config_hash,
        }


def _append(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)


def _mirror_to_run(rows: list[dict]) -> None:
    """Also keep a copy of this run's rows inside its own folder, so a run is self-contained and traceable."""
    import os
    d = os.environ.get("EVAL_RUN_DIR")
    if d:
        _append(Path(d) / "matrix_rows.csv", MATRIX_COLUMNS, rows)


def append_matrix(rows: list[dict], decisive: bool = True) -> Path:
    path = RESULTS_DIR / ("evaluation_matrix.csv" if decisive else "baseline_details.csv")
    _append(path, MATRIX_COLUMNS, rows)
    _mirror_to_run(rows)
    return path


def append_provisional(rows: list[dict]) -> Path:
    """Judge-LLM / dev-only numbers: kept visibly apart from the official matrix."""
    path = RESULTS_DIR / "provisional_results.csv"
    _append(path, MATRIX_COLUMNS, rows)
    _mirror_to_run(rows)
    return path


def append_stress(rows: list[dict]) -> Path:
    path = RESULTS_DIR / "stress_results.csv"
    _append(path, STRESS_COLUMNS, rows)
    return path


def decisive_baseline(target_id: str, baselines: dict[str, float]) -> tuple[str, float]:
    """The hardest baseline to beat: the highest value (all targeted metrics are 'higher is better')."""
    name = max(baselines, key=lambda k: baselines[k])
    return name, baselines[name]
