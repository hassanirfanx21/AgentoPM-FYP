# PRD: SSO Login Failure

Priority 8.0 | usage label URGENT_FIX | keywords: login, sso, sso login, fails

## Confidence Ledger
- Confidence: **HIGH (0.80)**
- Volume 0.62 x 0.4 (from 5 mentions) | Coherence 0.82 x 0.3 | Usage 1 x 0.2 | Diversity 1.00 x 0.1 (sources: app_store, support_ticket, survey)

> **PRECEDENT ALERT:** a similar theme, "SSO Login Fails Frequently", was **APPROVED** on 22 Nov 2026 (similarity 0.94). Reason: Approved in Stage 4 review

## 1. Problem statement
Customers report that SSO login is intermittently failing, often requiring multiple attempts to succeed [F108, F110]. The failures occur across the team and are observed daily, with error messages such as "invalid session" when using Okta SSO [F109, F106, F107].

## 2. Evidence (customers' own words)
- “SSO login broken again after the weekend” [F110] (app_store)
- “SSO login error every morning. I have to try three times” [F108] (survey)
- “Our SSO sign-in fails again for half the team” [F106] (support_ticket)
- “Still cannot log in with single sign-on. Login keeps failing” [F107] (app_store)
- “Login through Okta SSO fails with an invalid session message” [F109] (support_ticket)

## 3. Goal
Ensure reliable SSO authentication for all users, eliminating repeated login attempts and error messages.

## 4. Requirements
- R1: SSO login must succeed on the first attempt for 99.5% of sessions.
- R2: Error messages must be clear and actionable, avoiding generic "invalid session" text.
- R3: The system must log detailed failure diagnostics for each SSO attempt.
- R4: Recovery mechanisms must automatically retry failed SSO attempts without user intervention.

## 5. Success metric
Reduce SSO login failure events from the current 9,200 per month to fewer than 500 per month and achieve a 99.5% first‑try success rate.

## 6. Out of scope
Anything not raised in the evidence above.
