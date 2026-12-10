# AgentoPM — Audit, Security Controls & Known Limitations

_Audit of the code as found at commit `3203a07`, and what was changed. Every claim below is backed by code and, where marked **[test]**, by an automated test in `tests/test_security_hardening.py`._

## 1. Action required from you (not fixable in code)

| Priority | Action | Why |
|---|---|---|
| 🔴 **Now** | **Revoke and re-issue all 4 Groq API keys** that were hard-coded in `src/services/llm.py` (they begin `gsk_z1PI…`, `gsk_9nbk…`, `gsk_zzsf…`, `gsk_ZRaD…`) | They are in git history (commits `fce36fd`, `e9288d8`). Removing them from the file does not remove them from history. Anyone who ever cloned the repo has them. |
| 🔴 **Now** | Set a real `JWT_SECRET` and `APP_ENCRYPTION_KEY` in `.env` | The old fallback JWT secret was a public constant, so anyone could forge a login token. Without `APP_ENCRYPTION_KEY` tokens are encrypted with a key derived from `JWT_SECRET`. |
| 🟠 Soon | If the repo is or becomes public, rewrite history (`git filter-repo` / BFG) after rotating | Rotation is what actually protects you; history rewrite is hygiene. |
| 🟠 Soon | Re-enter Jira/Notion/Slack tokens once | Old rows were stored in plaintext. They are still readable (legacy) and are re-encrypted the next time you save them. |

## 2. "Claimed vs. actually true" findings

| # | What the project/UI claimed | What the code really did | Fix |
|---|---|---|---|
| 1 | "Authentication" | JWTs were issued but **no endpoint checked them**. Identity came from a `?user_id=` query string (default `usr_default`). Anyone could list/delete any workspace. | Bearer-JWT dependency on every route; ownership checks (`require_project`, `require_run`); foreign ids → 404. **[test]** |
| 2 | — | `POST /api/auth/reset-data` was **public and dropped every table**. | Endpoint removed. **[test]** |
| 3 | "Per-tenant isolation (LLM08)" | True for Pinecone. **False for the ChromaDB fallback** (one shared collection; `clear` wiped all tenants). Vector ids `feedback_{i}` collided across runs. HLD architecture docs were looked up by *project name* (default "My Project") → tenants shared them. Slack fell back to the server owner's webhook for **any** workspace without Slack. Jira story-point field cache was global. | Per-tenant Chroma collections, run-scoped ids + `run_id` filter, HLD scoped by `project_id`, env fallbacks off by default, cache keyed by site+project. **[test]** |
| 4 | "Integration tokens stored per project" | Stored **plaintext** in DB, **returned to the browser** by `GET …/integrations`, and also kept in `localStorage`. | Fernet-encrypted at rest, masked in API (`********` round-trips as "keep"), removed from browser storage. **[test]** |
| 5 | "Human oversight — nothing publishes without approval" | The UI **pre-selected APPROVE for every cluster**, Stage 5 treated any cluster missing from the decisions as approved, and a double-click could submit twice. | Decisions start undecided; submit needs all decided + confirmation; Stage 5 is **fail-closed**; atomic `awaiting_review → resuming` claim; payload validated (known cluster ids only). **[test]** |
| 6 | "Prompt-injection defence / untrusted feedback tagging / schema validation / prompt-leak defence" | `wrap_untrusted_input`, `validate_llm_json`, `check_system_prompt_leakage` existed but were **never called**. The injection scanner only *warned* and still sent the text to the LLM. | Wired in: high-risk items are quarantined; all untrusted text is neutralized (`<`/`>` cannot close a delimiter) in every prompt incl. second-order (LLM output re-prompted); output leakage redacted; fabricated evidence quotes dropped. **[test]** |
| 7 | "PRD generated for each theme" | When the LLM failed, **generic filler PRDs/tickets/why-build text were saved and shown as if real** ("Resolve recurring user friction…"). A failed conflict check displayed **"No conflicts"**. | Honest, loudly-marked placeholders (LOW confidence, "not written by the AI", never counted as success); failed conflict analysis is shown as *not checked*. **[test]** |
| 8 | "Why-Build docs generated" | Saved to the DB **empty** (wrong attribute name) and never shown in the UI. | Fixed + new "Why build this?" tab. **[test]** |
| 9 | "Persistent runs" | `run_store` + `MemorySaver` were in-memory; after a restart, a run waiting for review could not be resumed, and a fake `ranked_backlog` with hard-coded numbers (25 mentions, Reach 7.5…) was invented from PRDs. | `pipeline_runs` table, SQLite checkpointer (allow-listed model classes), backlog persisted, interrupted runs flagged on startup, no invented numbers. **[test]** |
| 10 | UI "works" | `lib/api.ts` returned **hard-coded demo data / fake success** whenever the backend failed (fake run, fake "review submitted", fake AHP weights). The UI showed "2 Story Points" for stories that had no estimate, "Approved / Ready" on every printed PRD, a hard-coded model name (wrong for anyone whose `GROQ_MODEL` differs) and a permanent green "Pinecone: Namespaced" badge. | All removed; real errors are shown; estimates say "Not estimated" unless an architecture doc was uploaded. |
| 11 | "Defer" is a decision | Deferred clusters were stored in memory as **REJECTED**. | Stored as DEFERRED. **[test]** |
| 12 | "Conflict banner is dynamic" | Count included "past-decision alerts", so "Systemic Conflicts" were overstated. | Shown separately. |
| 13 | Small CSV works | < ~15 items → HDBSCAN marks everything noise → empty backlog (or UMAP crash for < 5). | Agglomerative fallback; tiny runs still produce themes. **[test]** |
| 14 | RICE ranking | `calculate_reach_score` multiplied the telemetry boost by 3, so **any usage data pushed every theme to Reach ≈ 10** and all priorities collapsed to 8.2–8.7 (observed in the real run). | Formula fixed + regression test. **[test]** |
| 15 | Rate limiting | Groq 429 with a single key raised immediately. | Exponential back-off with jitter. |

The six items you listed as "fixed earlier" were re-checked: #1 (partly — see row 3), #2 ✔ (UI success logic was still wrong, row 5/10), #3 ✔, #4 ✔ (but Deferred was mislabeled, row 11), #5 ✔ (but footer said "Approved / Ready"), #6 (banner logic, row 12).

## 3. Other security fixes

* **Passwords**: min 8 chars with mixed case + digit; sign-in/sign-up rate limited per IP (10 / 5 min); identical error for unknown user and wrong password; JWT lifetime 72 h → 12 h, tokens without `exp` rejected, `exp` no longer depends on the server's time zone. **[test]**
* **Upload hardening**: extension allow-list, ≤ 10 files, reads at most 25 MB + 1 byte (no unbounded buffering), filenames sanitized (path traversal), per-user concurrent-run and hourly-run caps (OWASP LLM10). **[test]**
* **SSRF**: Jira URL must be https, `*.atlassian.net` (extend with `EXTRA_JIRA_HOST_SUFFIXES`), no credentials in URL, must resolve to a public IP; no redirects. Slack webhooks must be `https://hooks.slack.com/…`. The publish endpoint no longer accepts credentials in the request body. **[test]**
* **CORS** restricted to `CORS_ORIGINS`; security headers on API (`nosniff`, `DENY` framing, `no-store`) and on the Next.js app (CSP in production, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
* **PII masking** is now Luhn-checked for cards (order numbers and versions are no longer destroyed), covers API-key formats (`gsk_`, `sk-`, `ghp_`, `AKIA`, `xox*`, JWTs), IBAN, IPv4, and phone formats are stricter. **[test]**
* **Error hygiene**: user-visible errors no longer include stack text or provider messages.
* **Logout** removes *every* cached `agentopm_*` browser key (shared-computer safety).

## 4. OWASP Top 10 for LLM Applications — control map

| Risk | Control | Where | Test |
|---|---|---|---|
| LLM01 Prompt injection | Risk-tiered scanner (quarantine high-risk, keep ordinary complaints), NFKC + zero-width-aware matching, structural isolation (`neutralize_untrusted_text`) in **all** prompts incl. second-order | `services/guardrails.py`, stage 2/3 agents, `stage1_ingestion/node.py` | `test_high_risk_injection_is_quarantined`, `test_legitimate_complaints_are_not_dropped`, `test_untrusted_text_cannot_close_a_prompt_delimiter`, `test_stage1_quarantines_injection_and_masks_pii` |
| LLM02 Sensitive info | PII + secret masking before storage/embedding/LLM; secrets encrypted at rest and never returned by the API | `guardrails.mask_pii`, `database.encrypt_config` | `test_pii_masking*`, `test_integration_secrets_are_encrypted…` |
| LLM03 Supply chain | Checkpoint deserialization limited to an explicit allow-list of our model classes (no arbitrary class instantiation) | `graph._checkpoint_serializer` | `test_checkpointer_is_durable…` |
| LLM04 Data poisoning | Quarantine of injected rows; noise rejection by clustering | stage 1/2 | — |
| LLM05 Improper output handling | Pydantic-validated stories, schema/JSON extraction, active-content stripping before Jira/Notion/Slack | `guardrails.sanitize_output_for_external_systems`, `ticket_agent` | `test_output_sanitization…`, `test_llm_json_extraction…` |
| LLM06 Excessive agency | Mandatory review gate, fail-closed approvals, atomic single submission, confirmation dialog, no tools exposed to the LLM | stage 4/5, `main.review_pipeline`, `ui/review` | `test_stage5_publishes_only_explicitly_approved_clusters`, `test_review_validation_and_atomic_single_submission` |
| LLM07 System prompt leakage | Marker scan + line redaction of model output | `check_system_prompt_leakage`, `redact_prompt_leakage` | `test_prompt_leakage…` |
| LLM08 Vector/embedding weaknesses | Pinecone namespace **and** per-tenant Chroma collections; per-run filter; tenant purge on workspace delete | `services/vector_store.py` | `test_chroma_fallback_isolates_tenants` |
| LLM09 Misinformation | Evidence quotes must exist in the source feedback; failed generations are labelled placeholders, never passed off as AI work; story points only with an architecture doc | `filter_grounded_quotes`, `build_fallback_prd` | `test_fabricated_evidence_quotes_are_dropped`, `test_failed_llm_never_produces_a_fake_looking_prd` |
| LLM10 Unbounded consumption | File/size/count caps, per-user run limits, concurrent-run cap, exponential back-off, item cap per run | `main.py`, `guardrails.py`, `llm.py` | `test_upload_*`, `test_consumption_limits` |

## 5. Known limitations (honest list)

1. **Pipeline stages 1–3 run in the API process.** A restart while a run is *processing* cannot resume it (it is marked failed on startup, with a clear message). Only the *review gate* survives restarts. Production fix: a worker queue (Celery/RQ/Arq) + the same `pipeline_runs` table.
2. **Rate limiters are in-process memory.** Fine for one server; use Redis for multi-instance.
3. **JWT is kept in `localStorage`** (readable by any XSS). The production CSP reduces risk; the stronger design is an `HttpOnly; SameSite=Strict` cookie + CSRF token. There is no refresh-token rotation, server-side logout/revocation, email verification or password reset.
4. **`default_proj`** legacy handling remains behind `ALLOW_ENV_INTEGRATION_FALLBACK` (off).
5. **Slack "Test connection" only validates the URL format** (posting a test message would be a side effect); the first real broadcast confirms delivery.
6. **Injection detection is heuristic.** Structural isolation is the real defence; the PINT benchmark in your evaluation plan has **not** been run.
7. Conflict detection and precedent verification are LLM judgements and can be wrong; the UI says so.
8. Evaluation targets in the proposal (ARI/V-measure, RAGAS, QUS, story-point accuracy, injection success rate) are **not implemented in the repo**; only functional/regression tests exist.
9. Hugging Face Spaces / Docker: without a mounted persistent volume for `data/`, SQLite data and checkpoints reset when the container restarts.
10. `datetime.utcnow()` / FastAPI `on_event` deprecation warnings remain (cosmetic).


## 6. Update: evidence-based scoring, traceability and audit (round 4)

**Scoring v2** (`src/pipeline/stage2_analysis/scoring.py`, `evidence.py`): every score is derived from the uploaded data and documented.

| Score | Formula |
|---|---|
| Reach | 70% sqrt(theme share of all feedback) + 30% log-scaled real `unique_users` of the matched feature (only if the usage match similarity is at least 0.45) |
| Impact | 55% business class + 25% frustration + 20% matched feature `error_rate` (saturating at 15%); without error data 70% / 30% |
| Confidence | 0.2 + 0.8 x (45% distinct complaints, 30% theme coherence, 15% usage corroboration, 10% source diversity) |
| Effort | heuristic (impact class + breadth + scatter) until Stage 3; then 1 + 0.5 x total story points (only when every story of the theme was estimated) and the backlog is re-ranked |

**Duplicates**: near-identical complaints are grouped (cosine 0.85 on label-stripped text; calibrated on a 320-row set: 94 groups for 84 true complaints, 0 mixed groups). Mentions stay raw counts; Confidence uses distinct complaints.

**Clustering**: embeddings use label-stripped text ("Please fix this:" removed); topic cap scales with data size (n/12, max 30; the old cap of 10 produced a 167-row mega-theme); LLM merge checks are bounded to 12; candidate themes are ranked by size x frustration so small angry themes are not ignored.

**Why-Build grounding**: quotes must exist in the source feedback and customer figures must be computed from data, otherwise they are replaced by explicit markers; a deterministic facts block is appended.

**Traceability**: `GET /api/runs/{id}/traceability` (JSON or `?format=csv`, formula-injection safe) and a Traceability page; stories, epics and PRD quotes carry feedback ids.

**Audit**: append-only `audit_log` (sign-in, failed sign-in, review submissions with decisions and reasons, manual publishes, integration changes, workspace deletion), readable only by the workspace owner.

**Passwords**: PBKDF2-SHA256 at 310k iterations; legacy 100k hashes are upgraded transparently on next login.

**Developer workflow**: `scripts/commit_plan.py` and `docs/COMMIT_GUIDE.md` group changed files by owner and print the exact commit commands.
