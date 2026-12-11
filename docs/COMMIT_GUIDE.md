# Commit guide: who commits what

One command shows every changed file grouped by owner and prints the exact `git add` / `git commit` lines:

```bash
python scripts/commit_plan.py                  # everyone
python scripts/commit_plan.py --owner hassan   # hassan | hadi | muneeb | shared
python scripts/commit_plan.py --list           # files only
```

The script never commits anything itself. Ownership rules are the `OWNERSHIP` list at the top of `scripts/commit_plan.py` (first match wins) and follow `TEAM_CODEBASE_MAP.md`.

## Ownership at a glance

| Owner | Files |
|---|---|
| **Hassan (AI / LLM)** | `src/pipeline/stage2_analysis/*` (clustering, scoring, evidence), `src/pipeline/stage3_synthesis/*` (PRD, tickets, why-build, rubric, conflicts), `src/prompts/*`, `src/services/guardrails.py`, `llm.py`, `vector_store.py`, `src/models/analysis.py`, `synthesis.py` |
| **Hadi (Backend & Infra)** | `src/main.py`, `src/config.py`, `src/services/` (auth, database, security, precedent_store, progress), stage 1 / 4 / 5, `graph.py`, `state.py`, `models/feedback.py`, Docker files, `requirements.txt`, `.env.example` |
| **Muneeb (Frontend & HCI)** | everything under `frontend/` |
| **Shared** | `tests/`, `docs/`, `scripts/`, `*.md`, `.gitignore`, `.claude/` |

## Suggested order (keeps every commit working)

1. **Hadi first**: backend API, DB schema and auth (others depend on it).
2. **Hassan second**: pipeline AI changes (depend on the new models and database helpers).
3. **Muneeb third**: frontend (calls the new endpoints).
4. **Shared last**: tests and docs.

Before each commit: `pytest tests/test_security_hardening.py tests/test_audit_fixes.py -q` and, for the frontend, `cd frontend && npx tsc --noEmit`.

## Cross-owner files (heads-up)

These were changed for one feature but touch more than one owner. Commit them with the owner shown and mention the feature in the message:

- `src/models/synthesis.py` and `analysis.py` (Hassan) are imported by Hadi's `database.py` / `main.py` (traceability ids, scoring fields). Commit Hadi's and Hassan's together if you want a green build in between.
- `src/services/guardrails.py` (Hassan) is used by Stage 1 (Hadi).
- `src/main.py` (Hadi) exposes the feedback / traceability / audit endpoints that `frontend/` (Muneeb) consumes.

## Safety

- Never commit `.env`, `data/` or `*.db` (they are in `.gitignore`).
- The four Groq keys hard-coded earlier are still in git history: rotate them before pushing anywhere public.
