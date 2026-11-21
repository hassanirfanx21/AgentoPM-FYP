# Full-engine wrapper (runs the real AgentoPM engine in src/ from the terminal)

> The simple, self-contained mini version is one folder up: `initial_module/README.md`.

A terminal version of AgentoPM that runs the **real engine** in `src/` on files you give it by path. It needs no web app, no login, no Supabase, Pinecone, Jira, Notion or Slack. Everything is stored in a private sandbox folder, `initial_module/full_engine/.state/`.

## Two ways to run it

The commands below assume you are in the repository root with the virtual environment active (`venv\Scripts\activate`).

### 1. Quick module tour (offline, about 1.5 minutes, no API key)

```
python -m initial_module.full_engine.quick_demo
python -m initial_module.full_engine.quick_demo --skip-ml      # skip the clustering block (about 20 seconds)
```

It runs 21 checks on the first modules and prints PASS or FAIL for each:

| Block | Module | What it proves |
|---|---|---|
| 1 | Stage 1 ingestion + guardrails | CSV parsed; prompt-injection row quarantined; card, phone and CNIC masked; untrusted text cannot close a prompt tag |
| 2 | Stage 2 embedding + clustering | 135 reviews become 384-number vectors; BERTopic finds themes with keywords |
| 3 | Stage 2 usage matrix | `_compute_label` gives URGENT_FIX, REDESIGN_OR_CUT, KEEP, LOW_PRIORITY and `_UNVERIFIED` correctly |
| 4 | Stage 2 RICE + AHP | Worked RICE example matches the formulas; AHP weights sum to 1; contradictory answers are flagged |
| 5 | Stage 3 story quality | Story linter passes a good story and flags a bad one; rubric sum maps to Fibonacci points |

### 2. Full pipeline (all 5 stages, needs `GROQ_API_KEY` in `.env`)

```
python -m initial_module.full_engine.run_pipeline
python -m initial_module.full_engine.run_pipeline --feedback my_feedback.csv --usage my_usage.csv --hld my_design.md
```

Default inputs are the 135-row sample in `tests/sample_data/`. What happens:

1. **Stage 1** reads the files, masks personal data and quarantines attacks.
2. **Stage 2** finds themes and prints the ranked backlog (mentions, usage label, Reach, Impact, Confidence, Effort, priority).
3. **Stage 3** writes a PRD (with its Confidence Ledger), an epic, stories with story points, a why-build note and a conflict check for each top theme.
4. **Stage 4**: the real LangGraph graph pauses. You type `a` (approve), `r` (reject, with a reason) or `d` (defer) for each theme.
5. **Stage 5** publishes only the approved themes. In this sandbox no integrations are connected, so approved work is kept in institutional memory and the output folder.

Every deliverable is written to `initial_module/full_engine/outputs/<run id>/`: `backlog.csv`, `prd_<n>.md`, `tickets_<n>.json`, `whybuild_<n>.md`, `conflicts.md`, `run_summary.json`.

**See the Precedent Engine work:** run the command a second time. Themes you approved or rejected in the first run now carry a `PRECEDENT ENGINE` alert with your earlier decision and reason. `--fresh` forgets all past decisions.

**Check the memory offline:** `python -m initial_module.full_engine.check_memory` lists the stored decisions and runs the Precedent Engine's first gate (vector recall, cosine ≥ 0.65) without an API key. You can pass your own theme names as arguments.

Useful options: `--auto` approves every theme without asking; `--focus impact|reach|quick_wins` changes the AHP priority preset; `--verbose` shows the engine's own logs.

## Files

| File | Purpose |
|---|---|
| `_env.py` | Sandbox: local SQLite, local Chroma, no external publishing; must run before any `src` import |
| `quick_demo.py` | Offline module tour with PASS/FAIL checks |
| `run_pipeline.py` | Full 5-stage run with the terminal review gate |
| `check_memory.py` | Offline look at the Precedent Engine's stored decisions and its vector-recall gate |
| `proof/` | Saved terminal transcripts of real runs (the evidence for the deliverable) |
| `outputs/` | Deliverables written by each run |

## Proof

`proof/quick_demo_terminal.txt`, `proof/run1_terminal.txt` and `proof/memory_check_terminal.txt` are unedited transcripts of real runs on 22 Nov 2026. `proof/NOTES.md` explains them and says why the full second run is not yet recorded.
