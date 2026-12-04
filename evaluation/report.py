# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Turns the result CSVs into the plain-language summary results/summary.md.
# WHY: Gives one verdict per target without hand-editing numbers.
# WORKS WITH: Reads results/evaluation_matrix.csv and targets.yaml.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""report.py: turns the result CSVs into results/summary.md (plain language, one verdict per target)."""
import csv
import datetime as dt

from evaluation.common.config import RESULTS_DIR, load_targets


def _read(name):
    p = RESULTS_DIR / name
    if not p.exists():
        return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_report() -> str:
    matrix, stress = _read("evaluation_matrix.csv"), _read("stress_results.csv")
    latest = {}
    for r in matrix:                       # last row per metric wins
        latest[(r["component"], r["metric"])] = r
    out = [f"# AgentoPM evaluation summary ({dt.date.today()})", "",
           "Generated from `evaluation_matrix.csv` / `stress_results.csv`. Nothing here is hand-edited.", "",
           "## Targets vs measured", "", "| Component | Metric | Compared against | Baseline | AgentoPM | Difference | Target | Met | Supported* |",
           "|---|---|---|---|---|---|---|---|---|"]
    seen = set()
    for tid, t in load_targets().items():
        row = next((r for k, r in latest.items() if k == (t["component"], t["metric"])), None)
        seen.add(tid)
        if row is None:
            out.append(f"| {t['component']} | {t['metric']} | - | - | - | - | {t['text']} | NOT RUN / BLOCKED | - |")
        else:
            out.append(f"| {row['component']} | {row['metric']} | {row['compared_against']} | {row['baseline_value']} | "
                       f"{row['agentopm_value']} | {row['difference']} | {row['target']} | {row['meets_target']} | "
                       f"{row['statistically_supported'] or '-'} |")
    out += ["", "*Supported = the 95% bootstrap interval of the difference excludes zero.", "",
            "## Robustness (stress tests)", ""]
    if stress:
        out += ["| Scenario | Metric | Value | Proposed bar | Met |", "|---|---|---|---|---|"]
        out += [f"| {r['scenario']} | {r['metric']} | {r['value']} {r['unit']} | {r['target']} | {r['meets_target']} |" for r in stress]
    else:
        out.append("Not run yet.")
    out += ["", "## Honest limits", "",
            "- Rows marked DEMO / PROVISIONAL never enter the matrix; only frozen, annotated runs do.",
            "- Usage data is SYNTHETIC (see data/synthetic/DESIGN_DOC_SYNTHETIC.md).",
            "- No app column in the labelled dataset: no per-app clustering.",
            "- Components C2, C4, C5, C6 need human annotation before they can produce numbers."]
    path = RESULTS_DIR / "summary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return str(path)


if __name__ == "__main__":
    print(write_report())
