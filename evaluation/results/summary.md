# AgentoPM evaluation summary (2026-11-22)

Generated from `evaluation_matrix.csv` / `stress_results.csv`. Nothing here is hand-edited.

## Targets vs measured

| Component | Metric | Compared against | Baseline | AgentoPM | Difference | Target | Met | Supported* |
|---|---|---|---|---|---|---|---|---|
| 1. Clustering - category level | ARI | kmeans | 0.039 | 0.076 | +0.036 | at least +0.03 above the best baseline | YES | YES |
| 1. Clustering - category level | V-measure | kmeans | 0.052 | 0.058 | +0.006 | at least +0.03 above the best baseline | NO | NO |
| 2. Clustering - sub-theme level | ARI | bertopic_no_disambiguation | 0.068 | 0.082 | +0.015 | at least +0.05 above BERTopic without disambiguation | NO | YES |
| 3. PRD generation | RAGAS faithfulness | single_llm_prompt | 0.869 | 0.564 | -0.305 | at least +0.05 above a single plain LLM prompt | NO | YES |
| 4. Tickets / user stories | % of QUS criteria passed | plain_llm_stories | 88.0 | 80.0 | -8.0 | at least +5 points above LLM stories made without AgentoPM | NO | NO |
| 5. Story points | Standardized Accuracy | random_guessing (SA=0) | 0.000 | 0.297 | +0.297 | greater than 0 | YES | YES |
| 5. Story points | % within 1 Fibonacci step | none (absolute target) |  | 47.2 |  | at least 70% | NO | NO |
| 5. Story points | Standardized Accuracy (vs LLM without rubric) | llm_without_rubric | 0.152 | 0.297 | +0.145 | better than the LLM without the rubric | YES | YES |
| 6. Precedent memory | Precision at the same recall | fixed_cosine_threshold | 0.308 | 1.000 | +0.692 | at least +0.10 above fixed-threshold cosine similarity | YES | NO |

*Supported = the 95% bootstrap interval of the difference excludes zero.

## Robustness (stress tests)

| Scenario | Metric | Value | Proposed bar | Met |
|---|---|---|---|---|
| S1 LLM outage | placeholder instead of invented stories | 1 bool | 1 (proposed) | YES |
| S2 rate limiting | successful generations | 100.0 % of calls | >=80% (proposed) | YES |
| S3 malformed JSON | usable story output | 30.0 % of calls | no crash; failures -> placeholder | YES |
| S4 concurrency x4 | p95 latency | 0.09 seconds | <5 s with fake LLM (proposed) | YES |
| S4 concurrency x4 | errors | 0 count | 0 | YES |
| S4 concurrency x16 | p95 latency | 0.37 seconds | <5 s with fake LLM (proposed) | YES |
| S4 concurrency x16 | errors | 0 count | 0 | YES |
| S5 hostile CSV | no unhandled crash | 1 bool | 1 (proposed) | YES |
| S1 LLM outage | placeholder instead of invented stories | 1 bool | 1 (proposed) | YES |
| S2 rate limiting | successful generations | 100.0 % of calls | >=80% (proposed) | YES |
| S3 malformed JSON | usable story output | 30.0 % of calls | no crash; failures -> placeholder | YES |
| S4 concurrency x4 | p95 latency | 0.04 seconds | <5 s with fake LLM (proposed) | YES |
| S4 concurrency x4 | errors | 0 count | 0 | YES |
| S4 concurrency x16 | p95 latency | 0.13 seconds | <5 s with fake LLM (proposed) | YES |
| S4 concurrency x16 | errors | 0 count | 0 | YES |
| S5 hostile CSV | no unhandled crash | 1 bool | 1 (proposed) | YES |

## Honest limits

- Rows marked DEMO / PROVISIONAL never enter the matrix; only frozen, annotated runs do.
- Usage data is SYNTHETIC (see data/synthetic/DESIGN_DOC_SYNTHETIC.md).
- No app column in the labelled dataset: no per-app clustering.
- Components C2, C4, C5, C6 need human annotation before they can produce numbers.