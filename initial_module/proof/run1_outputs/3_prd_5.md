# PRD: Revenue Numbers Display Incorrectly

Priority 6.72 | usage label KEEP | keywords: revenue, wrong, numbers, shows

## Confidence Ledger
- Confidence: **HIGH (0.76)**
- Volume 0.50 x 0.4 (from 4 mentions) | Coherence 0.85 x 0.3 | Usage 1 x 0.2 | Diversity 1.00 x 0.1 (sources: app_store, support_ticket, survey)

## 1. Problem statement
Customers report that revenue numbers displayed on the dashboard do not match their invoices or finance reports, indicating a data discrepancy [F34][F35]. The issue also appears in historical views, with wrong figures shown for the last quarter and duplicated charge entries on the revenue chart [F36][F37].

## 2. Evidence (customers' own words)
- “Revenue numbers on the dashboard are wrong. They do not match our invoices” [F34] (support_ticket)
- “Dashboard revenue figures are wrong for last quarter” [F36] (support_ticket)
- “The revenue total shown is incorrect compared to the finance report” [F35] (survey)
- “Revenue chart shows wrong numbers. My card [CARD_PROTECTED] was charged once but it shows twice” [F37] (app_store)

## 3. Goal
Ensure that all revenue figures shown in the dashboard accurately reflect the underlying invoicing and finance data for any selected time period.

## 4. Requirements
- R1: The dashboard must retrieve revenue totals directly from the validated finance data source.
- R2: Revenue totals must be consistent across summary widgets, detailed tables, and chart visualizations.
- R3: Historical revenue views (e.g., last quarter) must display the same numbers as the finance system for that period.
- R4: Duplicate charge entries must be de‑duplicated before aggregation.
- R5: Any discrepancy between displayed and source data must trigger an alert for the data integrity team.

## 5. Success metric
Revenue figures on the dashboard match finance reports and invoices with <1% variance for 99% of user sessions over a 30‑day monitoring period.

## 6. Out of scope
Anything not raised in the evidence above.
