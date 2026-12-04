# AgentoPM evaluation: final results of the improved product (eval split, 22 Nov 2026)

Source of truth: `evaluation_matrix.csv` rows with `data_split = eval` from runs `20261122-011403-f85d` (C1, C6),
`20261122-144129-a452` (C5, C4, C3), `20261122-145252-c07b` (C2). Freeze lock `0d6d5d3b7b96bdfc`, each component run once.
Each run folder under `results/runs/` holds its manifest, progress, log and matrix rows. `provisional_results.csv` holds
informational rows (C1 taxonomy variant, C6 150-pair sheet). `stress_results.csv` holds robustness tests.

**How to read this.** Same tests and same sizes as the first evaluation (20 Nov); only the product changed.
The scoring definitions of the first evaluation were restored for C1-C4 and C6. C5 now uses real human story points
(Deep-SE) instead of LLM raters, which is a change of the reference, not of the product.

**Targets met: 4 of 9 (was 0 of 9), but one of the four (C6) is not statistically supported.**

| C | What | Baseline | Baseline value | Yesterday (before) | Today (after) | Diff | 95% interval of diff | Target | Met |
|---|---|---|---|---|---|---|---|---|---|
| C1 | Category clustering, ARI | K-means | 0.039 | 0.017 | 0.076 | +0.036 | +0.006 to +0.056 | +0.03 | **Yes** |
| C1 | Category clustering, V-measure | K-means | 0.052 | 0.016 | 0.058 | +0.006 | -0.012 to +0.016 | +0.03 | No (tied) |
| C2 | Sub-theme clustering, ARI | BERTopic, no merge | 0.068 | 0.070 | 0.082 | +0.015 | +0.003 to +0.028 | +0.05 | No (small, real gain) |
| C3 | PRD faithfulness | single plain prompt | 0.869 | 0.774 | 0.564 | -0.305 | -0.472 to -0.129 | +0.05 | No (clearly worse) |
| C4 | Story quality, % criteria passed | plain LLM stories | 88.0 | 92.0 | 80.0 | -8.0 | -18.0 to +1.0 | +5 pts | No (leans worse) |
| C5 | Story points, Standardized Accuracy | random guessing | 0.000 | -0.884 | 0.297 | +0.297 | n/a | > 0 | **Yes** |
| C5 | SA vs LLM without rubric | no-rubric LLM | 0.152 | -0.008 | 0.297 | +0.145 | +0.042 to +0.253 | better | **Yes** |
| C5 | % within 1 Fibonacci step | (absolute) | - | 20.0 | 47.2 | - | - | >= 70% | No |
| C6 | Precedent precision at same recall | fixed cosine threshold | 0.308 | 0.333 | 1.000 | +0.692 | -0.083 to +0.750 | +0.10 | Yes on paper, **not statistically supported** |

"Yesterday" columns for C5 are not like-for-like: yesterday's C5 compared against LLM-rated reference points, today's against real human estimates.

## What improved, and why we believe it
* **C5 is the clearest improvement and the only independent one.** Real human estimates (Deep-SE), 180 issues from 6 projects that
  were never used to fit the points map. Calibrating the rubric sum to points (isotonic map fitted on 10 other projects) moved the
  result from worse-than-random to clearly above random and above the same LLM asked without the rubric.
* **C1 ARI** passed its target with an interval above zero (+0.006 to +0.056). V-measure is level with K-means.
* **C2** is a small but real gain (interval above zero) that is still far under the +0.05 target.

## What did not improve
* **C3 got worse than yesterday (0.564 vs 0.774; baseline 0.869).** No generation failed and all 10 groups were scored.
  Only groups 3 and 7 beat the baseline. Unverified hypothesis: the v1 judge reads only the first 30 reviews cut to 220
  characters, while the improved PRD agent now chooses its evidence from the whole group, so correct details can look unsupported
  to the judge. A judge that sees every review would test this; it was not run on eval (it would be a second, different test).
* **C4 is lower than yesterday (80 vs 92).** 20 stories per system, wide interval; per-criterion rater agreement is low for three of five criteria.
* **C6's 1.000 is not a general improvement:** it holds at a very low recall (0.19) and the AUC of both scorers is about 0.5.
  The interval of the difference includes zero.

## Caveats (keep these with any number above)
1. **C1-C4 and C6 on this split are a SECOND LOOK at a split already seen in the first evaluation (not independent).** The product was
   tuned after seeing the first results; these rows are optimistic by construction. Only C5 is a fair held-out test.
2. **C2, C4, C6 reference labels come from three LLM raters, not humans** (one rater shares the generator family). C3 uses an LLM judge.
   Replace with human ratings before publishing any claim.
3. C4 rater agreement (per-criterion kappa): 1.00, 0.66, -0.06, 0.07, -0.07, so only the first two criteria are reliable.
4. C5 evaluates the rubric agent on external issues with a stub project context (no architecture document), which handicaps the
   dependency factor. The Deep-SE licence is not stated; it is used for research evaluation and not redistributed.
5. Test sizes are small (10 groups, 20 stories, 60 pairs): several intervals are wide.
6. Three measurement fixes were made after the first evaluation and apply equally to both systems: failed generations (API fallback)
   are no longer scored as zero or cached; empty judge answers are not cached; a group is skipped for both systems if either returns no claims
   (0 skipped in the final C3 run).
7. The Groq daily token limit interrupted the first pass; the run was stopped cleanly, resumed, and C2 was run in a separate run.
   Nothing was edited between the freeze and the final run.

## Informational rows (not official)
* C1 taxonomy-guided variant and the C6 150-pair sheet are in `provisional_results.csv` / `summary.md`.
* Stress test (fake LLM): see `stress_results.csv`. Test suite: 175 passed.

## Still open
Revoke every Groq key pasted in chat or leaked earlier; B14 (384-dim Pinecone index) and B11 (more keys) are not done; nothing is committed.
