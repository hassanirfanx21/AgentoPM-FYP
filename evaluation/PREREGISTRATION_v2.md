# Evaluation protocol v2: changes made after the first evaluation, and why

Written BEFORE the v2 freeze so nobody can say the definitions were bent after seeing the final numbers.
First-pass results (eval-v1, 20 Nov 2026): 0 of 9 targets met. That eval split has been SEEN, so it can no longer be an
independent test. Everything below was tuned on DEV only.

## What counts as independent in v2
| Component | v2 test data | Independent? |
|---|---|---|
| C5 story points | Deep-SE: 6 held-out PROJECTS never used to fit the calibration map | Yes (new real human labels, project-level split) |
| C1, C2, C3, C4, C6 | eval-v1 review split again (no new labelled review dataset was available) | **No: "second look at a used split"**. Every such matrix row is tagged in `notes` |

## Product changes (made on dev evidence)
1. PRD evidence only from the theme's own reviews (a returns quote had appeared in a discount PRD).
2. PRD prompt: problem statement / goals / stories may use only the quotes (no labels, counts, architecture text).
3. Cite-then-verify: every PRD bullet must cite quotes `[#n]`; one batched verification call drops unsupported bullets; tags become feedback ids `[F18]`.
4. Story linter + one repair call (role/means/end, one capability, no vague words, Given/When/Then criteria).
5. Cluster refinement (reassign outliers, LLM-checked merges down to similarity 0.68, geometric+LLM-confirmed splits).
6. Optional taxonomy grouping of themes under PM-defined areas (reported as INFORMATIONAL in C1, never as the official row).
7. Comparative impact ranking when per-theme impact ratings are uniform; usage matches in the 0.40-0.60 band need an LLM confirmation.
8. Graded precedent match score (LLM probability mixed with a cross-encoder similarity) so precision at equal recall is well defined.
9. Calibratable rubric-sum to points map (isotonic, fitted on DEV projects only).

## Measurement changes (and the reason, so they cannot look like cherry-picking)
* **C3 definition changed after dev results.** Inspecting unsupported claims showed Goals written as "Customers can..." were being
  extracted as FACTS and marked unsupported, a scoring artefact against any system that writes goals as desired states. New primary
  metric: faithfulness of the **Problem Statement's factual claims** against ALL the group's reviews. Goals + User Stories are scored
  separately (secondary) on "is it motivated by a problem the reviews report". Both systems are judged identically.
* Judge sees every review of the group (it used to see the first 30, cut to 220 characters); baseline and AgentoPM sample at the same
  temperature (0.3); eval uses 3 repeats per group.
* C5 reference changed from LLM raters to REAL human story points (Deep-SE); the no-rubric LLM baseline is kept.
* C6 uses 150 pairs (was 60); its AgentoPM score is now rankable (see 8).
* C1 official AgentoPM row stays **unsupervised**; the taxonomy-guided variant is informational.
* Annotation is stored per split; `LLM_RATED` tags remain on every C2/C4/C6 row because the raters are three LLMs, not humans.

## Known limits that v2 does NOT fix
* C2/C4/C6 labels come from three LLM raters (gpt-oss-120b, gpt-oss-20b, qwen3.8-27b); one rater shares AgentoPM's generator family.
* No truly fresh labelled review data for C1-C4 and C6 (the Mendeley set appears to be the same reviews).
* C5 uses a stub project context (no architecture document) for external issues, which handicaps the rubric's dependency factor.
* Deep-SE licence was not stated in the repository; it is used for research evaluation only and is not redistributed.
