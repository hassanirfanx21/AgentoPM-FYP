# SDS edit guide: make SDS, SRS v0.2 and the Test Plan agree

Do not change: requirement ids, section numbers, the traceability table (section 9) and the quality targets (7.5). They already match the SRS (106 of 106 ids).

Quick search terms in Word (Ctrl+H): `Claude`, `Haiku`, `TBD-`, `idle`, `archive`, `rename`, `cancel`, `trend`, `keywords`, `Pinecone`, `server-sent`, `20 MB`, `version 0.1`, `unless time allows`.

Types: CHANGE = rewrite, REMOVE = delete the words, MOVE = take it out of the design and put it under 10.1 Planned Improvements, UPDATE = a TBD or guess the SRS has since settled.

## Front matter
1. **Revision History**: add a row: AgentoPM team | 2026-11-22 | Aligned with SRS version 0.2 and release 1.0 as built | 0.2.
2. **1.5 References, item 1**: CHANGE "version 0.1, 2026-11-17" to "version 0.2, 2026-11-22".

## 1 Introduction
3. **1.2 Scope, last paragraph**: CHANGE "the optional add-ins unless time allows" to "the optional add-ins, which are not built in release 1.0".

## 3 System Architecture
4. **3.1, External Services bullet**: CHANGE "Groq and Claude LLM APIs" to "the Groq LLM API (the Claude API is a planned alternative) and the Jira Cloud, Notion and Slack APIs".
5. **3.1 and 3.3 (optional note)**: add "Release 1.0 was run and tested locally; deployment to Vercel and Hugging Face Spaces is planned for 22 March to 16 April 2027."
6. **3.2, Stage 1 bullet**: CHANGE "clean feedback items (embeddings, keywords)" to "clean feedback items (embeddings; keywords are produced per theme in Stage 2)".
7. **3.4.1 Actors table**:
   - CHANGE "LLM Services (Groq, Claude)" to "LLM Service (Groq)".
   - CHANGE the Workspace Administrator row: add "In release 1.0 the administrator and the PM are the same person (one role per workspace)"; REMOVE "manages members".
8. **3.4.2 Use cases**:
   - UC-02: CHANGE "created, renamed, switched or archived" to "created, switched or deleted".
   - UC-05: CHANGE "run can be cancelled" to "stage and progress shown".
   - UC-21 and UC-22: keep, they are Low-priority add-ins that are not built.
9. **Figures 1, 3 and 5**: REMOVE the "Claude API" box (or label it "planned").

## 4 Detailed Module Design
10. **4.1 Responsibilities**:
    - CHANGE "Create, rename, switch and archive workspaces" to "Create, switch and delete workspaces".
    - CHANGE "Expire sessions after a configurable idle time (Medium)" to "Expire sessions: signed access tokens with a 12-hour lifetime".
    - REMOVE "Edit profile" (there is no profile API) or MOVE it to 10.1.
    - Components: UPDATE "authentication method is open (TBD-11)" to "own accounts, PBKDF2-HMAC-SHA256 password hashes, signed tokens; Supabase Auth is not used".
11. **4.2**:
    - Responsibilities: CHANGE "and keywords per feedback item" to "per feedback item (keywords are produced per theme in Stage 2)".
    - Add: accept HLD as Markdown, TXT, DOCX or PDF; at most 10 files of 25 MB per run; file names reduced to their base name.
    - Components: UPDATE "Maximum upload size and file count are open (TBD-4)" to "25 MB per file, 10 files per run".
    - Add: when Pinecone is not configured a local ChromaDB store with the same per-workspace separation is used.
12. **4.3**:
    - Responsibilities, grouping levels: add "(the category level uses a list of areas supplied by the PM)".
    - Requirements: CHANGE "BR-3 (Customer Support complaints excluded from clustering)" to "BR-3 (applies to the evaluation dataset only; the product does not filter by source)".
13. **4.4**:
    - Components: UPDATE "exact formula and default weights are open (TBD-1)" to "evidence-based RICE on a 0 to 10 scale; default balanced weights Reach 0.25, Impact 0.30, Confidence 0.22, Effort 0.22".
    - Add: presets (balanced, impact, reach, quick wins) at run start; usage label (URGENT_FIX, REDESIGN_OR_CUT, KEEP, LOW_PRIORITY, with _UNVERIFIED without usage data); Noise Gate 4.0 (below it no PRD).
    - DECIDE: "Map each score to an urgency level: High, Medium or Low" is not built (the product shows usage labels). Reword to the usage label, or keep it and treat as a gap.
14. **4.5**:
    - Responsibilities: CHANGE "(the eight section names are open, TBD-3)" and the section list to "eight sections: Problem Statement, Goals, Non-Goals, Proposed Solution, Success Metrics, User Stories, Open Questions, Customer Quotes".
    - Add: Confidence Ledger at the top of each PRD; every bullet cites its feedback and unsupported bullets are removed (cite-then-verify); up to 15 re-ranked quotes; marked placeholder if the LLM fails.
15. **4.6 Components**: UPDATE "rubric levels and rules are open (TBD-2)" to "four factors scored 1 to 3 (acceptance criteria, unknowns, dependencies, unfamiliar technology); sums 4 to 12 give 3, 3, 5, 5, 5, 5, 5, 8, 21 points; without an HLD points are shown as not estimated".
16. **4.7 Responsibilities**:
    - MOVE "Let the PM interrupt or cancel a run at any time" to 10.1 (the pause is built, cancel is not).
    - Add: one submission per review (duplicates refused); reject needs a reason; a feature missing from the decisions is not approved.
17. **4.8**:
    - REMOVE "and the complaint trend over time" (also in the Responsibilities line "Show the earlier decision, its reason and the complaint trend") and MOVE trend to 10.1.
    - Components: CHANGE "Pinecone similarity search" to "decision embeddings stored in the database (local file as fallback)". Add the 0.65 similarity threshold.
18. **4.9**: add "one batched LLM call" and "if the check fails the report says conflicts were not checked".
19. **4.10**: add "credentials saved per workspace are the only ones used; credentials in a request are ignored; a Jira address pointing to a private or metadata address is refused; if no integration is configured, approved items are kept for later publishing".
20. **4.11 table, row LLM10**: CHANGE "Cap the number of LLM calls per run, in LangGraph and in API settings" to "Bound LLM calls per component (for example the cluster-refinement budget), limit retries and rate-limit the run endpoint". Note there is no single global cap (move a global cap to 10.1).
21. **4.12 Pipeline Orchestration**:
    - CHANGE "enforces the LLM call cap (FR-SEC-7, NFR-PERF-1)" to "applies the per-component call limits".
    - CHANGE "by polling or server-sent events" to "by polling".
    - Add: run state is saved in a durable SQLite checkpoint, so a pause survives a restart; a run interrupted mid-processing is marked failed.
22. **Figure 9** (precedent check): CHANGE the participant "Pinecone / Supabase" to "Supabase (decision table)", "(Groq / Claude)" to "(Groq)", and REMOVE the "trend" arrows. **Figure 7**: check for a Pinecone link from DecisionMemoryService and for a Claude client.

## 5 Data Design
23. **5.1 Table 7**:
    - Workspace: CHANGE "can be renamed, switched and archived" to "can be created, switched and deleted".
    - User: REMOVE "profile details".
    - Feedback Item: REMOVE "keywords" (move to Theme).
    - Theme: add "keywords".
    - Integration Config: UPDATE "Server-side secrets; other fields TBD" to "tokens encrypted in the database, shown masked in the API".
    - Pipeline Run: UPDATE "TBD" to "durable SQLite checkpoint plus the run table".
    - Conflict Report: UPDATE "TBD" to "stored with the run deliverables".
    - Audit Log (should): UPDATE "TBD" to "database table; records logins, failed logins, integration changes, review decisions, edits, manual publishing, workspace deletion".
24. **5.3 Table 8**:
    - Pinecone row: CHANGE "similarity queries for RAG and precedent search" to "similarity queries for RAG evidence retrieval".
    - Add: "SQLite (development, tests and run checkpoints)" and "local ChromaDB when Pinecone is not configured".
25. **5.4 Data flow, bullet 4**: REMOVE "and trend" from "returns a matching past decision and trend, if any".
26. **5.2**: CHANGE "left to schema design" to "defined in `src/services/database.py`".

## 6 Interface Design
27. **6.2 Table 10**:
    - REMOVE the "Anthropic Claude API" row (or mark it "planned, not used in release 1.0").
    - Pinecone row: CHANGE "similarity queries for RAG and precedent search" to "similarity queries for RAG".
    - Groq row: add "key rotation across several keys".
28. **6.3**:
    - EIR-11: CHANGE "default guess 20 MB per file; TBD-4" to "25 MB per file, at most 10 files per run".
    - EIR-12: CHANGE "polling or server-sent events" to "polling".

## 7 Non-Functional Design Mapping
29. **7.1 Table 11, row 3**: add the SRS targets: status endpoints 50 ms; 300 items through Stages 1 and 2 in 90 s; top 5 themes through Stage 3 in 60 s (not counting rate-limit waits); measured in the Test Plan (NF-01 to NF-04). Change "targets to confirm, TBD-5" to "targets set in SRS NFR-PERF-3 to 5".
30. **7.3 Table 13**:
    - Audit-log row: CHANGE "Log logins, uploads, decisions and publishing events" to "Release 1.0 logs logins, failed logins, integration changes, review decisions, edits, manual publishing and workspace deletion (uploads are not logged)".
    - Password row: CHANGE "Salted hashes" to "PBKDF2-HMAC-SHA256 salted hashes".
    - API-keys row: add "integration tokens encrypted at rest and masked in API responses; security headers on responses".

## 8 Design Constraints
31. **8.1**:
    - Cost bullet: CHANGE to "Release 1.0 runs on the Groq free tier. The cost model (60 calls, USD 0.50 per run) uses Claude Haiku 3.5 prices as a reference."
    - Free-tier bullet: CHANGE "the Groq free quota" to "the Groq free quota (200,000 tokens per day for the model used)".
32. **8.3, last bullet**: CHANGE "(BR-7 is a guess to confirm)" to "(BR-7 confirmed: deleting a workspace removes its runs, deliverables, memory, secrets and vectors)".

## 10 and 11
33. **10.1 Planned Improvements**: add bullets for the items moved out of the design:
    - rename and archive workspaces
    - cancel a run
    - complaint trend in the precedent alert
    - Claude as an alternative LLM provider
    - keywords at ingestion
    - audit entries for uploads
    - a single global LLM call cap
    - profile editing
34. **11.1 Summary**: CHANGE "items the SRS leaves open are listed in Appendix A" to "items still open are listed in Appendix A".

## Appendix A
35. **Open Design Items**: add a column "Status" or rewrite the rows to match SRS Appendix B:
    - TBD-1, 2, 3, 4, 7, 10, 11: resolved (as in fixes 10 to 15).
    - TBD-5: targets set in SRS NFR-PERF-3 to 5.
    - TBD-6: one role (workspace owner = PM) in release 1.0.
    - TBD-8: deleting a workspace removes all its data; audit-log retention period open.
    - TBD-9: open (no separate UI specification).
    - SDS-1: resolved (`src/services/database.py`).
    - SDS-2: resolved (fixes 23).
    - SDS-3: resolved (FastAPI OpenAPI page).

## Optional (only if you also edit the SRS)
- The product has two screens that neither document lists: Traceability and Conflicts. Add them to SRS 3.1 and SDS 6.1 (Table 9) together.
- Add the Test Plan to SDS 1.5 References.

## Decision for you
Fixes 3, 12, 16, 17 and 33 treat rename/archive, cancel and trend as "not in release 1.0". If you would rather build them, skip those and leave the SDS wording as it is. The SRS still requires them either way (see Test Plan 6.5).

## Status check of `AgentoPM_SE Design Doc (SDS) (1).docx` (version of 22 Nov 2026, 9:06 PM)
The IDs match the SRS (106 of 106). Most fixes above are already applied. Two numbers are still out of line with the SRS and the real data files:

| # | SDS location | Says now | Change to |
|---|---|---|---|
| 36 | 8.3 Evaluation data bullet | "9,000 labelled reviews, split 70/30 with a fixed seed" | "8,999 labelled one- and two-star reviews (8,086 after removing short and duplicate texts), split 70/30 by category with a fixed seed (5,660 development, 2,426 evaluation)" |
| 37 | 7.5 Table 15, row Precedent memory | "Precision at same recall (30 pairs)" | "Precision at same recall (60 labelled pairs)" |

The remaining "Claude", "Haiku", "cancel", "archive" and "trend" mentions are correct: they say Claude is a planned alternative, give the cost model, and list items moved to 10.1.
