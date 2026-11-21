# PRD: Inaccurate Dashboard Revenue Data

> [!IMPORTANT]
> 📊 **CONFIDENCE LEDGER & EVIDENCE AUDIT**
> - **Evidence Confidence Rating**: 🟢 HIGH CONFIDENCE (Strong Signal) (91% Signal Strength)
> - **Evidence Breakdown**: 6 feedback items (6 distinct complaints, theme coherence 81%) (your data has no user ids, so distinct customers are unknown)
> - **Priority Score**: 6.5 / 10.0 | **Business Impact**: CORE_WORKFLOW
> - **PM Action Recommendation**: Strong feedback volume. Validate scope and feasibility with engineering before committing.


> [!NOTE]
> 📌 **FACTS FROM YOUR DATA** (calculated, not written by the AI)
> - **Customer mentions:** 6
> - **Distinct complaints** (near-identical ones merged): 6
> - **Average frustration (sentiment model):** 6.5 / 10
> - **Business impact (classified):** CORE_WORKFLOW
> - **Product usage events matched (Main Revenue Dashboard):** 8400
> - **RICE inputs:** Reach 2.1, Impact 9.0, Confidence 0.91, Effort 4.5


## 1. Problem Statement _(from customer feedback)_
• Dashboard totals don't add up correctly, something's off with the calculation [F83]
• Numbers on the revenue widget are just wrong, doesn't match our actual revenue [F85]
• Metrics on the ops dashboard look wrong compared to our internal spreadsheet [F82]
• Metrics displayed do not match source data, we've flagged this to our account manager [F90]
• Revenue numbers on the dashboard don't match what's in our source system [F80]

## 2. Goals _(AI-drafted from the feedback)_
• Customers can rely on dashboard revenue totals to match their source data [F83] [F85] [F80]
• Reduce reports of mismatched metrics on any dashboard widget [F82] [F90]

## 3. Non-Goals _(AI suggestion)_
• Re‑architecting the Analytics Engine's aggregation pipelines
• Replacing the wkhtmltopdf export renderer
• Adding new dashboard widgets or visualizations
• Modifying authentication or SSO flows

## 4. Proposed Approach _(AI hypothesis — engineering must validate)_
Hypothesis: The discrepancy originates from stale or incorrectly calculated materialized views used by the Dashboard Service. The solution will:
1. Add a data‑freshness indicator to each widget, sourced from the Analytics Engine's view refresh timestamps.
2. Implement a reconciliation job that compares aggregated view results with a sampled set of raw source records on an hourly basis and logs any delta.
3. Introduce a validation layer in the Dashboard Service that, before rendering, checks for out‑of‑range differences between the view data and the reconciliation job output; if a delta exceeds a configurable threshold, the widget displays a warning badge.
4. Extend the Export Service to pull the same validated view data used for on‑screen rendering, ensuring exported CSV/PDF numbers are identical to what users see.
5. Provide an internal alert (via the Alerting & Notification Service) when validation failures exceed a threshold, so engineering can investigate promptly.

## 5. Success Metrics _(suggested targets — baselines still to be measured)_
• Reduction in user‑reported dashboard revenue mismatches (target to be set)
• Increase in percentage of dashboards where on‑screen numbers match exported data (target to be set)
• Decrease in support tickets related to metric accuracy (target to be set)

## 6. User Stories & Evidence Badging
• As a finance analyst, I want the revenue widget to display numbers that exactly match the values in my source system, so that I can trust the dashboard for reporting [Evidence: High — 6 mentions] [F83] [F85] [F80]
• As an operations manager, I want the ops dashboard metrics to align with my internal spreadsheets, so that I can make decisions without double‑checking data [Evidence: Medium — 2 mentions] [F82] [F90]
• As a support engineer, I want an alert when dashboard totals diverge from exported CSVs beyond a tolerance, so that I can proactively investigate potential data issues [Evidence: Low — 1 mention] [F87]

## 7. Open Questions & Assumptions
• What specific aggregation logic in the Analytics Engine is causing the mismatch?
• Will adding the reconciliation job impact hourly materialized view refresh performance?
• What tolerance level should trigger a warning badge versus an automatic alert?
• How will we surface data‑freshness information without cluttering the UI?
• Does fixing the view calculations require changes to downstream services like Export Service?

## 8. Evidence — real customer feedback
- **[F83]** "Dashboard totals don't add up correctly, something's off with the calculation"
- **[F85]** "Numbers on the revenue widget are just wrong, doesn't match our actual revenue"
- **[F82]** "Metrics on the ops dashboard look wrong compared to our internal spreadsheet"
- **[F90]** "Metrics displayed do not match source data, we've flagged this to our account manager"
- **[F80]** "Revenue numbers on the dashboard don't match what's in our source system"
- **[F87]** "Found a discrepancy between dashboard totals and our raw exported data"
