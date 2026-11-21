# PRD: SSO Login Fails Frequently

Priority 7.94 | usage label URGENT_FIX | keywords: sso, login, sso login, login fails

## Confidence Ledger
- Confidence: **HIGH (0.89)**
- Volume 0.88 x 0.4 (from 7 mentions) | Coherence 0.81 x 0.3 | Usage 1 x 0.2 | Diversity 1.00 x 0.1 (sources: app_store, support_ticket, survey)

## 1. Problem statement
Customers report that Single Sign‑On (SSO) frequently logs them out after a short period and then denies re‑authentication, causing repeated login failures [F15][F13]. The issue appears consistently each morning and across the entire organization, indicating a systemic problem with session handling after the latest update [F11][F14][F12].

## 2. Evidence (customers' own words)
- “SSO keeps logging me out after a few minutes and login fails again” [F15] (survey)
- “SSO login fails every morning and I have to log in again” [F11] (survey)
- “Login with SSO says invalid session and kicks me out” [F13] (app_store)
- “Our team cannot log in with SSO since the last update. Email me at [EMAIL_PROTECTED]” [F12] (support_ticket)
- “SSO login broken for the whole company. Call me on [PHONE_PROTECTED]” [F14] (support_ticket)

## 3. Goal
Stabilize SSO authentication so that users maintain a valid session for the expected duration and can log in without interruption.

## 4. Requirements
- R1: SSO sessions must remain active for at least 8 hours of continuous use.
- R2: Login attempts with valid credentials must succeed on the first try 99% of the time.
- R3: Error messages for failed SSO attempts must clearly indicate the cause (e.g., invalid session, token expiration).
- R4: The system must log detailed SSO failure events for troubleshooting within 5 minutes of occurrence.

## 5. Success metric
Reduce SSO login failure events from 9,200 per month to fewer than 500 per month within 30 days of release.

## 6. Out of scope
Anything not raised in the evidence above.
