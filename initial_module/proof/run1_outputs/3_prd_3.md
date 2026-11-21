# PRD: Mobile App Crashes on Use

Priority 7.6 | usage label LOW_PRIORITY | keywords: mobile, app, mobile app, crashes

## Confidence Ledger
- Confidence: **HIGH (0.85)**
- Volume 0.75 x 0.4 (from 6 mentions) | Coherence 0.85 x 0.3 | Usage 1 x 0.2 | Diversity 1.00 x 0.1 (sources: app_store, support_ticket, survey)

## 1. Problem statement
Customers report that the mobile app crashes immediately after opening the dashboard or other sections such as reports, preventing any use of core features [F23][F24][F27]. The crashes occur across both iOS and Android platforms, including right after login, and have been observed consistently since the latest update [F25][F28][F26].

## 2. Evidence (customers' own words)
- “The mobile app crashes as soon as I open the dashboard” [F23] (app_store)
- “The app keeps crashing when I scroll the dashboard on mobile” [F26] (app_store)
- “Mobile app crash every time I switch to the reports tab” [F27] (survey)
- “Mobile app crashes after login on iPhone” [F25] (support_ticket)
- “App crashes on my Android phone when I open reports” [F24] (app_store)

## 3. Goal
Stabilize the mobile application so that users can navigate to the dashboard, reports, and other primary screens without experiencing crashes.

## 4. Requirements
- R1: The app must launch without crashing on iOS and Android devices.
- R2: Navigating to the dashboard must not cause a crash, even when scrolling.
- R3: Switching to the reports tab must remain stable after login.
- R4: The fix must be verified on the latest OS versions for both platforms.

## 5. Success metric
Reduce mobile app crash events from the current 2100 per month to fewer than 100 per month within 30 days of release.

## 6. Out of scope
Anything not raised in the evidence above.
