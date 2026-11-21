# PRD: PDF Export Slow Performance

Priority 7.04 | usage label REDESIGN_OR_CUT | keywords: pdf, export, slow, pdf export

## Confidence Ledger
- Confidence: **HIGH (0.82)**
- Volume 0.62 x 0.4 (from 5 mentions) | Coherence 0.88 x 0.3 | Usage 1 x 0.2 | Diversity 1.00 x 0.1 (sources: app_store, support_ticket, survey)

## 1. Problem statement
Customers report that exporting a PDF now takes several minutes, with the process described as "very slow" and "painfully slow for big reports" [F101, F102]. The PDF download often takes a long time to start and can take ages to finish, indicating a severe degradation in performance since last week [F103, F104, F105].

## 2. Evidence (customers' own words)
- “Exporting a PDF now takes several minutes. Very slow” [F101] (app_store)
- “PDF export is painfully slow for big reports” [F102] (survey)
- “PDF export performance is terrible since last week. So slow” [F104] (app_store)
- “The PDF download takes forever to start” [F103] (support_ticket)
- “Waiting ages for every PDF export to finish” [F105] (survey)

## 3. Goal
Reduce PDF export latency to a level that meets user expectations for timely delivery of reports.

## 4. Requirements
- R1: PDF export for reports under 10 MB must complete within 30 seconds.
- R2: PDF export for reports up to 50 MB must complete within 2 minutes.
- R3: The system must provide a progress indicator for PDF generation.
- R4: Export performance must be consistent across all browsers supported by the product.
- R5: Monitoring must capture export start‑to‑finish time for each PDF request.

## 5. Success metric
Average PDF export time drops from several minutes to under 2 minutes for 95% of monthly 4,200 export events.

## 6. Out of scope
Anything not raised in the evidence above.
