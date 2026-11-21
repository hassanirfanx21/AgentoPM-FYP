# PRD: Revenue Dashboard Wrong Data

Priority 7.34 | usage label KEEP | keywords: revenue, wrong, numbers, dashboard

## Confidence Ledger
- Confidence: **HIGH (0.77)**
- Volume 0.50 x 0.4 (from 4 mentions) | Coherence 0.89 x 0.3 | Usage 1 x 0.2 | Diversity 1.00 x 0.1 (sources: app_store, support_ticket, survey)

> **PRECEDENT ALERT:** a similar theme, "Revenue Numbers Display Incorrectly", was **REJECTED** on 22 Nov 2026 (similarity 0.83). Reason: Already fixed in release 4.2, waiting for rollout

## 1. Problem statement
Customers report that the revenue totals displayed on the finance dashboard are incorrect, with figures that do not align with their accounting records [F112]. Multiple users have observed that the revenue chart is off by thousands and that the dashboard shows wrong revenue numbers each month [F113, F114, F111].

## 2. Evidence (customers' own words)
- “Wrong revenue totals on the finance dashboard” [F113] (support_ticket)
- “Revenue chart is incorrect. Numbers are off by thousands” [F114] (app_store)
- “The revenue figures do not match our accounting numbers” [F112] (survey)
- “Revenue on the dashboard is wrong again this month” [F111] (support_ticket)

## 3. Goal
Ensure that the Revenue Dashboard accurately reflects the true revenue numbers as recorded in the underlying financial system.

## 4. Requirements
- R1: The dashboard must pull revenue data directly from the validated accounting data source.
- R2: Revenue totals displayed must match the monthly aggregated revenue of 8,000 events as reported in the Revenue Report.
- R3: Any discrepancy greater than $1,000 must trigger an alert to the finance team.
- R4: Data refresh on the dashboard must occur at least once per day.

## 5. Success metric
Revenue figures on the dashboard match the accounting system within a $100 variance for 95% of months in a rolling 6‑month period.

## 6. Out of scope
Anything not raised in the evidence above.
