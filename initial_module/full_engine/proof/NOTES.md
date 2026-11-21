# Proof transcripts (22 Nov 2026)

These are unedited terminal transcripts of real runs. Generated files for each pipeline run are in `../outputs/<run id>/`.

| File | Command | Result |
|---|---|---|
| `quick_demo_terminal.txt` | `python -m initial_module.full_engine.quick_demo` | 21/21 checks passed in 88 s, offline |
| `run1_terminal.txt` | `python -m initial_module.full_engine.run_pipeline --fresh` with scripted answers (approve, approve, reject with reason, defer, approve) | All 5 stages; run `cli_8caf344f`; Stages 1 to 3 took 666 s |
| `memory_check_terminal.txt` | `python -m initial_module.full_engine.check_memory` (offline, after run 1) | All 5 run-1 decisions stored with reasons; each run-1 theme recalled at cosine 0.78 to 0.85 (gate 1 passes); unrelated control theme "Add Dark Mode Option" scores 0.10 (no alert) |

## Run 2 (full Precedent Engine with the LLM check) is not yet recorded

A second full run was started about 40 minutes after run 1. Groq's daily cap is a rolling 24-hour window, so the quota had not recovered: the story-point rubric calls failed with HTTP 429 and the run was stopped by its time limit before it finished. No transcript is kept from it.

This matters for how to read a run under quota pressure: when the precedent verifier (gate 2) fails, it returns "no match" by design, so the run would show no PRECEDENT ENGINE alerts even though the memory is there. `memory_check_terminal.txt` proves gate 1 and the stored memory offline. To record gate 2, run `python -m initial_module.full_engine.run_pipeline --auto` after a full day without other Groq use, and save the terminal output here as `run2_terminal.txt`.

## Known issue in run 1

The final conflict check of run 1 hit the Groq free tier's daily token cap (200,000 tokens per day). The engine recorded this correctly in `outputs/cli_8caf344f/conflicts.md` ("conflicts were NOT checked"). The runner's summary line printed "no conflicts" because it read only the `has_conflicts` flag. That display bug was fixed after run 1: the runner now prints "NOT CHECKED" when the report says the analysis failed. The transcript is kept as it was produced.

In run 1 the review answers were piped in, so the answers themselves do not appear after the prompts; they are recorded in `run_summary.json` (`decisions`). The runner now echoes piped answers.
