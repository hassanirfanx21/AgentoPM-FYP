# Mini AgentoPM: Initial Module Implementation

A small, self-contained version of the AgentoPM pipeline. It is built with **LangGraph**, has **one file per stage**, and runs in the terminal on a small feedback file you give it. **The AI (Groq) is on by default**, with backup keys and a backup model. If no AI provider answers, every AI step falls back to an offline rule and the terminal says so. A run on the sample data takes about 40 seconds.

```
cd initial_module
python selftest.py                                            # 31 PASS/FAIL checks (no quota used)
python main.py --fresh                                        # run 1: you approve / reject / defer at Stage 4
python main.py --feedback data/feedback_next_month.csv        # run 2: the Precedent Engine remembers run 1
python main.py --offline                                      # same pipeline with the AI turned off
```

Use the project's virtual environment (`..\venv\Scripts\activate`). It needs `langgraph`, `groq`, `sentence-transformers`, `scikit-learn` and `numpy`, which are already in `requirements.txt`. The AI reads `GROQ_API_KEY` and `GROQ_API_KEYS` (comma-separated) from the repository's `.env`, and keys are never printed.

## The pipeline (graph.py)

```
START -> stage1_ingestion -> stage2_analysis --(any theme above the noise gate?)--> stage3_synthesis
      -> stage4_review  [PAUSE: interrupt() waits for the PM]  -> stage5_output -> END
```

Each stage is a LangGraph **node**: a plain function that receives the shared state (`state.py`) and returns what it adds. `main.py` streams the graph and prints each node's result as soon as it finishes. At Stage 4 the graph **pauses** with `interrupt()`; your answers resume it with `Command(resume=...)`.

## Where the AI is used, and how it is checked

| Step | AI does | Code checks | If no AI answers |
|---|---|---|---|
| Stage 2 naming | Names every theme and picks its problem type (1 call) | Problem type must be one of the allowed list | Keyword name + keyword rule |
| Stage 3 writing | Writes problem statement, goal, requirements, metric, epic, 3-4 stories with rubric scores (1 call per theme, in parallel) | Citations must be real rows of the theme; evidence quotes are inserted by code; stories are linted; rubric clamped to 1-3; invented source ids dropped | Templates per problem type |
| Precedent gate 2 | "Same root cause? YES/NO" (1 small call per candidate) | Only a YES gives an alert | Same problem type |

The scores themselves (usage matrix, RICE, AHP, Confidence Ledger) are plain arithmetic and never come from the AI.

**Backup chain (llm.py).** The main model `openai/gpt-oss-120b` is tried on key 1, then key 2, and so on. After that comes the backup model `openai/gpt-oss-20b` on every key; it has its own daily quota. A provider that hits its daily limit (HTTP 429) is skipped for the rest of the run, and invalid JSON moves on to the next provider. At the end of the run, the terminal prints which providers answered and how many times a backup was needed.

## Files: what each one does

| File | Module | What it does |
|---|---|---|
| `state.py` | shared state | The dictionary that travels through the graph; every stage's output is listed there |
| `graph.py` | pipeline map | Builds the LangGraph `StateGraph`: 5 nodes, the edges, one conditional edge, `MemorySaver` checkpointer |
| `stage1_ingestion.py` | Stage 1 | Reads CSV/TXT, **quarantines prompt-injection rows**, **masks e-mail, phone, card, CNIC** |
| `stage2_analysis.py` | Stage 2 | MiniLM embeddings, clustering, class-based TF-IDF keywords, **AI theme names**, **usage 2x2 matrix**, **RICE + AHP**, noise gate |
| `confidence_ledger.py` | Confidence Ledger | Score 0-1 from volume, coherence, usage, source diversity, then HIGH, MEDIUM or LOW |
| `stage3_synthesis.py` | Stage 3 | **AI-written PRD, epic and user stories**, **grounding check**, story lint, **story points** from the rubric |
| `precedent_engine.py` | Precedent Engine | Saves every decision; on later runs, gate 1 (cosine ≥ 0.65) and gate 2 (AI root-cause check) |
| `stage4_review.py` | Stage 4 | Human review gate with `interrupt()`; fail-closed (no decision means deferred, a reject needs a reason) |
| `stage5_output.py` | Stage 5 | Publishes approved work only (tracker payload, simulated); saves all decisions to memory |
| `llm.py` | AI layer | Groq calls through the backup chain, untrusted-text wrapping, usage statistics |
| `main.py` | runner | Command-line options, streams the graph, asks a/r/d at the pause, prints the AI summary |
| `show.py` | display | Terminal printing for each stage |
| `common.py` | helpers | `embed()`, `cosine()`, keyword rule `problem_type()` |
| `selftest.py` | proof | 31 checks; the AI chain is tested with fake providers |

## Inputs and outputs

- `data/feedback.csv`: 42 rows (6 problems, 3 off-topic comments, 2 attack rows, 3 rows with personal data).
- `data/feedback_next_month.csv`: 20 reworded rows, used for run 2.
- `data/usage.csv`: monthly events per feature.
- Your own files work too: `--feedback my.csv` (needs a column named text, feedback, comment, body, review or message) and `--usage my_usage.csv` (columns feature, keywords, monthly_events), or `--usage none`.
- Keep files small (tens of rows) so the demo stays fast.

Each run writes `outputs/<run id>/`:

- `1_clean_feedback.csv`, `1_quarantined.csv`
- `2_backlog.csv`
- `3_prd_<n>.md`, `3_tickets_<n>.json`
- `5_published_to_tracker.json`, `run_summary.json`

The Precedent Engine's memory is `memory/precedents.json`.

Options:

| Option | Effect |
|---|---|
| `--auto` | Approve every theme |
| `--focus impact`, `reach` or `quick_wins` | Change the AHP preset |
| `--offline` | No AI |
| `--fresh` | Forget past decisions |

## How it relates to the full AgentoPM (`src/`)

| Part | This mini version | Full AgentoPM |
|---|---|---|
| Stages | Same five LangGraph stages, same pause at Stage 4, same fail-closed rule | Same |
| Precedent Engine | Same two gates | Same |
| Clustering | Agglomerative clustering | BERTopic (UMAP + HDBSCAN) plus LLM refinement |
| Writing | One AI call per theme | Several agents (PRD, tickets, rubric) |
| Publishing | Writes the tracker payload, sends nothing | Sends to real Jira, Notion and Slack |

`full_engine/` contains a terminal wrapper that runs the real `src/` engine instead.

## Proof (22 Nov 2026, AI on)

`proof/` has the unedited terminal output and each run's files:

- `selftest_terminal.txt`: 31/31 checks passed.
- `run1_terminal.txt` and `run1_outputs/`, 39 s:
  - 2 attack rows blocked, 3 personal details masked, 6 AI-named themes.
  - 5 AI-written PRDs and epics, with all citations verified.
  - 6 AI calls answered, 3 of them by a backup key, with 0 offline fallbacks.
- `run2_terminal.txt` and `run2_outputs/`, 41 s:
  - SSO alert at similarity 0.94.
  - Revenue alert at 0.83, with the earlier rejection reason.
  - PDF export, slow versus crashes: similar (0.66) but the AI judged it a different root cause, so no alert.
