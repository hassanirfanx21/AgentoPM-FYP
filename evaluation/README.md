# AgentoPM evaluation framework

Measures six components against baselines with a frozen protocol. Everything runs from the repo root with the
project venv. Evaluation uses its own isolated SQLite / Chroma / checkpoint stores (set in `common/config.py`),
so it never touches the app's data.

## Components

| # | Tests | Baselines (same model unless noted) | Target | Needs human annotation |
|---|---|---|---|---|
| C1 | category-level clustering (ARI, V-measure) | K-means, LDA, BERTopic without LLM disambiguation | +0.03 over the best baseline | no (dataset label is the truth) |
| C2 | sub-theme clustering (ARI) | BERTopic without disambiguation | +0.05 | yes (3 raters, sub-theme labels) |
| C3 | PRD faithfulness (RAGAS-style, judge = other model family) | one plain LLM prompt | +0.05 | no |
| C4 | story quality, % of QUS criteria | plain LLM stories | +5 points | yes (official); `--provisional` uses the judge LLM |
| C5 | story points: Standardized Accuracy, % within 1 Fibonacci step | random guessing, LLM without the rubric | SA > 0, >= 70%, beats no-rubric LLM | no (real human estimates, Deep-SE) |
| C6 | precedent memory precision at the same recall | fixed cosine threshold | +0.10 | yes (labelled pairs) |

Targets live in `config/targets.yaml` and are checked by code, not by eye. Security / cost evaluation (PINT) is out of scope.

## Protocol

1. `python -m evaluation.run_all split` — dedupe, then fixed-seed (42) stratified 70/30 dev/eval split (`data/splits/`).
2. Tune and debug on **dev** only: `python -m evaluation.run_all run --split dev --all` (or `--only c3`; components needing annotation report BLOCKED).
3. Annotate: `python -m evaluation.annotation_tools.export_sheets --component c2|c4|c6 --split dev|eval` (C5 needs none), three raters fill the sheets
   independently, then `python -m evaluation.annotation_tools.agreement --component ...` (Fleiss kappa / Kendall W, consensus file).
4. `python -m evaluation.run_all freeze` hashes config, targets, prompts and component/pipeline code.
5. `python -m evaluation.run_all run --split eval --all` (or `--only c2`, `--resume`; `status`, `stop`, `list` also exist) runs the **eval** split once; it refuses if anything changed since the freeze and logs
   every access in `results/eval_access.log`.
6. `python -m evaluation.run_all stress` (fake Groq server, no quota) and `python -m evaluation.run_all report`.

## Outputs (`results/`)

`evaluation_matrix.csv` (one row per target vs the hardest baseline), `baseline_details.csv`, `stress_results.csv`,
`summary.md`. Demo / provisional runs are never written to the matrix.

## Honest limits

* The labelled review file has no app column: no per-app stratification or clustering. Customer Support is excluded from clustering.
* Usage data and the project context are SYNTHETIC (`data/synthetic/DESIGN_DOC_SYNTHETIC.md`).
* The judge LLM and annotators are not perfect; faithfulness is a model-judged score, QUS/points need humans.
* Groq free-tier rate limits make full C3/C4/C5 runs slow; results are cached on disk and resume after interruption.
* Restart-resume, review-gate race and tenant isolation are covered by `tests/test_security_hardening.py`, not by the stress harness.
* "Proposed addition" items (not in the specification): synthetic data design, stress bars, the `user_story` field added to tickets
  so QUS "well-formed" can be scored, provisional judge scoring.

Parallel LLM keys: set `LLM_ROUND_ROBIN=1` and `EVAL_WORKERS=5` before a run. See `results/FINAL_RESULTS.md` and `PREREGISTRATION_v2.md`.
