# Resume notes (written 22 Nov 2026, 03:25)

State: v1-definition evaluation of the IMPROVED product, split=eval, frozen lock 0d6d5d3b7b96bdfc, run 20261122-011403-f85d
(order c1, c6, c2, c5, c4, c3). C1 and C6 finished. Rows are appended to evaluation_matrix.csv as each component ends.

If the run stopped (rate limit / crash / reboot):
1. `python -m evaluation.run_all status`          -> what is done
2. `python -m evaluation.run_all run --resume`    -> continues the same run; finished components are skipped,
   and per-item caches (generated PRDs, rubric batches, C6 scores, LLM answers) make restarts cheap.
   Use `$env:LLM_ROUND_ROBIN="1"; $env:EVAL_WORKERS="5"` first for parallel keys.
3. Do NOT edit config, prompts, components, baselines or product code: the freeze lock refuses eval runs after any change.
   (If an edit is unavoidable: re-freeze and start the eval pass again, and say so in FINAL_RESULTS.md.)

After the run ends: `python -m evaluation.run_all report`, then `python -m evaluation.run_all stress`,
then update FINAL_RESULTS.md (yesterday's numbers beside today's) and README. Nothing is committed yet.

Caveats to keep in the write-up: C1-C4 and C6 on this split are a SECOND LOOK (not independent, product tuned after seeing v1);
C2/C4/C6 reference labels are three LLM raters (not humans); C4 per-criterion kappa low for 3 of 5 criteria;
C6 gain is precision at very low recall (AUC ~0.5 for both); C5 uses real Deep-SE human estimates on 6 held-out projects (independent).
Revoke every Groq key that was pasted in chat or leaked earlier.

## UPDATE 22 Nov 2026, 06:00: stopped on purpose (Groq daily token limit)
All 8 keys were at ~199k/200k daily tokens on openai/gpt-oss-120b, so C2 (LLM merge/split checks) was silently waiting and could have
produced degraded results. Run 20261122-011403-f85d was stopped cleanly. Finished and saved: C1 and C6 (eval rows in evaluation_matrix.csv).
NOT done: C2 (no partial cache, restarts from the beginning), C5, C4, C3.
To continue (any time quota is back: new keys from SEPARATE Groq accounts in GROQ_API_KEYS in .env, or after the 24h window frees ~19:00-01:00):
    $env:LLM_ROUND_ROBIN="1"; $env:EVAL_WORKERS="5"
    python -m evaluation.run_all run --resume
Do not change config/code (freeze). Quick quota check: send one ~3000-word prompt per key; "429 used X/200000" means exhausted.
