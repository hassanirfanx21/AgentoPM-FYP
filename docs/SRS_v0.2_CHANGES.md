# SRS version 0.2: what changed and why

File: `D:\NUST SEMESTERS STUFF\FYP DOCS\FILES\AgentoPM – Software Requirements Specification (SRS) v0.2.docx`
Based on: `AgentoPM – Software Requirements Specification (SRS).docx` (version 0.1, 17 Nov 2026), which was left untouched.
The Software Design Specification (SDS) was not changed.

## Structure: kept
- Same title page, headings, order and numbering (1 to 6, Appendix A and B). All 106 requirement ids are unchanged: every FR, NFR, EIR and BR id the SDS cites is defined in the SRS, and the SRS defines no id the SDS does not cite (checked by script).
- No requirement was renumbered, removed or added as a new id. New behaviour is written into the existing requirement it belongs to.

## Defects of version 0.1 that were repaired
| Defect | Repair |
|---|---|
| Section 1.5 References was in the contents list but missing from the body (the contents showed "Error! Bookmark not defined"); the SDS cites SRS references [15], [21], [22], [23], [31] and [32] | Section 1.5 restored with the Proposal's reference list, numbered as in the Proposal (the numbers the SDS cites match), plus the SRS template as [34] |
| Contents list was out of date: every entry carried a long "[Source: ...]" tag that most headings no longer had, and page numbers were wrong | Tags removed from the last four headings that still had one; the contents list was rebuilt from the headings |
| "1 Introduction" and "2 Overall Description" had lost their heading style (smaller than sections 3 to 6 and missing from a rebuilt contents list) | Given the same heading style as section 3 |
| Heading "2.4 Operating" had lost the word "Environment" | Restored |
| Three list items in 1.2, 2.4 and 2.5 had a heading style by mistake | Given the list style of their neighbours |
| 1.2 said every heading ends with a source tag "explained on the first page"; neither was true | Replaced by a sentence explaining the FR, NFR, EIR and BR identifiers |
| Glossary lacked terms used in the requirements | Added Checkpoint, Confidence Ledger, JWT, Noise Gate, PBKDF2, Traceability matrix, Usage matrix, Why-Build document, Workspace |
| Title page had no version | Version line added |

## Content brought in line with the built system and the Test Plan
Written into the existing requirement (no new ids):

| Area | Requirement(s) | What was added or corrected |
|---|---|---|
| Precedent search | 3.3 (Pinecone row) | Precedent search compares embeddings stored with each decision in the database; Pinecone is used for RAG only |
| LLM provider | 2.1, 2.4, 3.3 | Release 1.0 uses Groq (openai/gpt-oss-120b, key rotation); Claude is marked a planned alternative (no Claude code exists) |
| Sessions | FR-AUTH-6 | Access tokens last 12 hours (the older draft `docs/SRS.md` said 24); idle timeout is not used |
| Passwords | FR-AUTH-1, 2, NFR-SEC-2 | Weak passwords refused; PBKDF2-HMAC-SHA256 hashes, upgraded at login |
| Tenant isolation | FR-AUTH-4, FR-SEC-5 | Other users' data answered as "not found"; one vector namespace per workspace |
| Uploads | FR-ING-1, 2, 3, 5, EIR-11 | HLD formats (md, txt, docx, pdf); column-name recognition; paragraph splitting; 25 MB and 10 files; unsafe file names |
| PII | FR-ING-7, FR-SEC-2 | Names removed from the list (the masker does not mask names); card numbers, CNIC, e-mail, phone and secret keys added |
| Embeddings | FR-ING-4 | Batched; local vector store when Pinecone is not configured |
| Themes | FR-INT-1, 2, 4, 5 | Cosine UMAP, small-upload fallback, LLM-call budget for refinement, 0 to 1 frustration score, PM-supplied category list |
| Ranking | FR-RNK-1, 2, 4, 6 | Evidence-based RICE, 30/40/30 impact rebalance, CR warning and presets, usage matrix labels, Noise Gate 4.0 |
| PRDs | FR-PRD-1 to 5 | The eight section names, cite-then-verify, Confidence Ledger, re-ranked quotes (up to 15), Why-Build grounding, marked placeholder on failure |
| Tickets | FR-TKT-2, 3, 4 | QUS lint with one repair, four-factor rubric and point map, "not estimated" without HLD, traceability page and CSV |
| Review gate | FR-HIL-1, 2, 3, 6 | Durable pause, single submission, reason required on reject, missing theme is not approved |
| Memory | FR-MEM-1, 2 | Decision values, 0.65 similarity threshold |
| Conflicts | FR-CNF-1, 3 | One batched call; "not checked" after a failure, never "no conflicts" |
| Publishing | FR-INT3P-1, 4, 5 | Kept for later publishing, sanitising rules, saved credentials only, SSRF refusal |
| Guardrails | FR-SEC-1, 2, 5, 6 | Quarantine rules, covered data types, namespace, removal of invented quotes and figures |
| Performance | NFR-PERF-3, 4 | The 50 ms, 300-item (90 s) and top-5 (60 s) targets of the Test Plan |
| Safety / security | NFR-SAF-4, NFR-SEC-5, 6, 7, EIR-9, BR-7, 6 | Restart safety, encrypted and masked tokens, security headers, audit log as built, workspace deletion |
| Appendix B | all TBDs | New "Status in release 1.0" column: TBD-1 to 4, 6, 7, 10, 11 resolved, TBD-5 set, TBD-8 partly resolved, TBD-9 open |

## Where the SRS now says something the SDS does not (SDS was not changed)
- SDS Appendix A still lists TBD-1 to TBD-11 as open; SRS Appendix B now records how each stands. The SDS lists them because it was derived from SRS version 0.1.
- SDS 6.3 says "default guess 20 MB per file"; SRS EIR-11 now says 25 MB per file and 10 files (the code value).
- SDS 4.1 says sessions expire "after a configurable idle time"; SRS FR-AUTH-6 says a fixed 12-hour token lifetime.
- SDS 4.2 says ingestion creates keywords per feedback item; the code creates keywords per theme (SRS FR-ING-4 keeps the original wording; listed as a gap in Test Plan 6.5).
- SDS references "SRS version 0.1, 2026-11-17"; the SRS is now version 0.2.

## Requirements the SRS still states that release 1.0 does not provide
FR-AUTH-3 (rename and archive a workspace), FR-HIL-5 (cancel a run), FR-MEM-3 (complaint trend), FR-OPT-1 to 3 (add-ins, Low), a Claude provider, keywords per item at ingestion, and the audit-log entries for uploads. They are kept because the SDS designs them; the Test Plan section 6.5 lists them as gaps.

## Test Plan
The Test Plan was re-keyed from the old `REQ-*` identifiers (taken from an older SRS draft, `docs/SRS.md` version 1.1.0) to the FR, NFR, EIR and BR identifiers, and section 6.5 (requirement coverage) was added.

Old `REQ-*` to SRS 0.2: INGEST-01 to 04 = FR-ING-1 to 3, 6; SEC-01 to 03 = FR-ING-7, FR-SEC-2; SEC-04 = FR-SEC-1; VEC-01 = FR-ING-4; VEC-03, 04 = FR-AUTH-4, FR-SEC-5; CLUS-01 to 04 = FR-INT-1, 3; SENT-01 to 03 = FR-INT-4; PRIOR-01 = FR-RNK-1; PRIOR-02 to 04 = FR-RNK-2; PRIOR-05 = FR-RNK-6; PRD-01 to 04 = FR-PRD-1 to 4; TICK-01 to 04 = FR-TKT-1 to 3; CONF-01 to 03 = FR-CNF-1 to 3; REV-01 to 04 = FR-HIL-1, 2, 3, 6; PUB-01 to 05 = FR-INT3P-2 to 5; AUTH-01 to 03 = FR-AUTH-1, 2, 4, 6; SAFE-01, 02 = NFR-SAF-1, 4; SEC-05 (token storage) = NFR-SEC-5; PERF-01, 02 = NFR-PERF-4; PERF-03, 04 = NFR-PERF-3.

## Added on 22 Nov (evening)
- 2.7, 6 and the quality-target table now give the real evaluation data sizes: 8,999 reviews (8,086 after cleaning), 5,660 development and 2,426 evaluation, and 60 labelled precedent pairs. The earlier text said 9,000 reviews, 6,300 / 2,700 and 30 pairs, which did not match the files or the Test Plan.
