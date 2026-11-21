# PRD: PDF Export Failure

> [!IMPORTANT]
> 📊 **CONFIDENCE LEDGER & EVIDENCE AUDIT**
> - **Evidence Confidence Rating**: 🟢 HIGH CONFIDENCE (Strong Signal) (100% Signal Strength)
> - **Evidence Breakdown**: 38 feedback items (37 distinct complaints, theme coherence 70%) (your data has no user ids, so distinct customers are unknown)
> - **Priority Score**: 6.6 / 10.0 | **Business Impact**: GROWTH
> - **PM Action Recommendation**: Strong feedback volume. Validate scope and feasibility with engineering before committing.


> [!NOTE]
> 📌 **FACTS FROM YOUR DATA** (calculated, not written by the AI)
> - **Customer mentions:** 38
> - **Distinct complaints** (near-identical ones merged): 37
> - **Average frustration (sentiment model):** 7.5 / 10
> - **Business impact (classified):** GROWTH
> - **Product usage events matched (PDF & CSV Export):** 6800
> - **RICE inputs:** Reach 5.3, Impact 6.5, Confidence 1.00, Effort 5.0


## 1. Problem Statement _(from customer feedback)_
• PDF export frequently fails or crashes, preventing users from obtaining the document [F24] [F15] [F22] [F6] [F14] [F0] [F8] [F16] [F13]
• Export attempts often result in error messages or silent failures with no clear feedback [F23] [F4] [F8] [F16]
• Export process is extremely slow, especially for larger reports, leading users to abandon the operation [F29] [F36] [F20] [F33]
• Export button is intermittently disabled or greyed out, causing uncertainty about availability [F14]
• Users lose dashboard filters or context when export crashes, requiring them to reapply settings [F22]

## 2. Goals _(AI-drafted from the feedback)_
• Customers can successfully generate a PDF export without crashes or errors [F24] [F15] [F22] [F0] [F8] [F16] [F13]
• Reduce the frequency of export failures and error messages to a target to be set [F23] [F4] [F8]
• Decrease export wait time so that users no longer abandon the operation, target to be set [F29] [F36] [F20] [F33]

## 3. Non-Goals _(AI suggestion)_
• Not addressing CSV export performance or reliability
• Not redesigning dashboard filter persistence or state recovery
• Not adding new export formats such as Excel or PowerPoint in this release

## 4. Proposed Approach _(AI hypothesis — engineering must validate)_
Replace the legacy wkhtmltopdf renderer in the Export Service with a headless‑Chromium based rendering pipeline. The new pipeline will run as a dedicated Celery worker pool, generate PDFs from HTML snapshots of dashboards, and store results in S3 with signed URLs. Add retry logic and timeout handling to abort hung renders. Introduce front‑end UI feedback: progress indicator, clear error messages derived from renderer logs, and automatic re‑enable of the Export button after failures. Instrument metrics for render duration, success/failure counts, and error categories. Phase rollout: feature flag to enable Chromium renderer for a subset of customers, monitor stability, then switch globally.

## 5. Success Metrics _(suggested targets — baselines still to be measured)_
• Reduction in reported PDF export failures (baseline to be measured)
• Decrease in average PDF export completion time (baseline to be measured)
• Increase in successful export rate per user session (baseline to be measured)

## 6. User Stories & Evidence Badging
• As a user, I want to click Export PDF and receive a completed file without the process crashing, so that I can share reports with stakeholders [Evidence: High — 9 mentions] [F24] [F15] [F22] [F6] [F14] [F0] [F8] [F16] [F13]
• As a user, I want the export operation to complete within a reasonable time even for large dashboards, so that I don't have to abandon and resort to screenshots [Evidence: Medium — 4 mentions] [F29] [F36] [F20] [F33]
• As a user, I want clear error feedback if an export cannot be generated, so that I understand what went wrong and can retry [Evidence: Medium — 3 mentions] [F23] [F4] [F8]
• As a user, I want the Export button to be consistently enabled when my session permits exporting, so that I don't experience intermittent greyed‑out states [Evidence: Low — 1 mention] [F14]

## 7. Open Questions & Assumptions
• Will the headless‑Chromium renderer faithfully reproduce all existing dashboard widgets without visual regressions?
• What timeout value should be used for export jobs before marking them failed?
• How should detailed renderer errors be presented to users without exposing internal details?
• Is additional Celery worker capacity required to handle peak concurrent export load?
• How will in‑flight export jobs be handled during the migration from wkhtmltopdf to Chromium?

## 8. Evidence — real customer feedback
- **[F24]** "PDF export is completely unusable right now, please fix asap"
- **[F29]** "PDF export is painfully slow, I usually just give up and screenshot instead"
- **[F15]** "This is the third time this month our export has completely failed"
- **[F22]** "Export crashed again today, had to refresh and lost my dashboard filters too"
- **[F6]** "PDF export has been broken for our team since last week, big blocker"
- **[F14]** "Export button greyed out half the time, other times it crashes"
- **[F23]** "getting 'export failed, please try again' on literally every attempt"
- **[F0]** "PDF export crashes every time I try to download the monthly report."
- **[F36]** "Not a crash but export is just really really slow lately"
- **[F20]** "Our finance team can't get their monthly PDF, export just spins"
- **[F4]** "Export fails silently, no error message, just nothing happens"
- **[F33]** "Export isn't crashing for us but the wait time is brutal on bigger reports"
- **[F8]** "Export to PDF gives a 500 error page instead of downloading"
- **[F16]** "PDF export error: 'failed to render document', no further detail"
- **[F13]** "getting a blank white page when I try to export the monthly summary"
