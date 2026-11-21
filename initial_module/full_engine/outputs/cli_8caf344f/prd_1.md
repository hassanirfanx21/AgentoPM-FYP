# PRD: SSO Authentication Reliability Issues

> [!IMPORTANT]
> 📊 **CONFIDENCE LEDGER & EVIDENCE AUDIT**
> - **Evidence Confidence Rating**: 🟢 HIGH CONFIDENCE (Strong Signal) (100% Signal Strength)
> - **Evidence Breakdown**: 20 feedback items (20 distinct complaints, theme coherence 71%) (your data has no user ids, so distinct customers are unknown)
> - **Priority Score**: 7.0 / 10.0 | **Business Impact**: CORE_WORKFLOW
> - **PM Action Recommendation**: Strong feedback volume. Validate scope and feasibility with engineering before committing.


> [!NOTE]
> 📌 **FACTS FROM YOUR DATA** (calculated, not written by the AI)
> - **Customer mentions:** 20
> - **Distinct complaints** (near-identical ones merged): 20
> - **Average frustration (sentiment model):** 7.5 / 10
> - **Business impact (classified):** CORE_WORKFLOW
> - **Product usage events matched (SSO Login):** 9200
> - **RICE inputs:** Reach 3.9, Impact 9.3, Confidence 1.00, Effort 5.5


## 1. Problem Statement _(from customer feedback)_
• Frequent SSO authentication failures prevent login [F63] [F60] [F47] [F54] [F45] [F57] [F44] [F64] [F49] [F50] [F52]
• Sessions expire quickly, forcing repeated re‑authentication [F61] [F46]
• New employee onboarding via SSO is blocked by persistent errors [F53]
• Users experience lockouts and require manual IT intervention [F58] [F52]

## 2. Goals _(AI-drafted from the feedback)_
• Customers can log in via SSO without unexpected failures [F63] [F60] [F47] [F54] [F45] [F57] [F44] [F64] [F49] [F50] [F52]
• Reduce frequency of SSO session timeouts and forced re‑logins [F61] [F46]
• Enable new employees to complete SSO setup on first attempt [F53]
• Eliminate lockout situations that require manual IT resets [F58] [F52]

## 3. Non-Goals _(AI suggestion)_
• Does not address non‑SSO authentication methods (email/password)
• Does not redesign the entire Auth & SSO Service architecture beyond the identified reliability fixes
• Will not implement new identity provider integrations beyond existing SAML 2.0 support
• No changes to UI/UX of the dashboard unrelated to login flow

## 4. Proposed Approach _(AI hypothesis — engineering must validate)_
Leverage the existing Auth & SSO Service component. Implement the following high‑level fixes: 
- Add robust retry and back‑off handling for SAML assertion validation to mitigate transient IdP errors. 
- Introduce configurable session timeout and refresh token logic with tolerance for clock‑skew between Nimbus and customer IdPs. 
- Harden certificate validation and automate rotation to prevent certificate‑related login failures. 
- Provide detailed error mapping from SAML response codes to user‑friendly messages, reducing blank screens and redirect loops. 
- Add an admin‑visible audit log and self‑service session reset tool to reduce manual IT interventions. 
All changes will be confined to the Auth & SSO Service and its supporting Redis cache for session state, without touching other services.

## 5. Success Metrics _(suggested targets — baselines still to be measured)_
• Reduction in reported SSO login failure incidents [target to be set]
• Decrease in session timeout complaints [target to be set]
• Lower count of new‑hire onboarding failures via SSO [target to be set]
• Fewer lockout tickets requiring manual IT reset [target to be set]

## 6. User Stories & Evidence Badging
• As a regular user, I want SSO login to succeed consistently so I can access the platform without being blocked [Evidence: High — 10 mentions] [F63] [F60] [F47] [F54] [F45] [F57] [F44] [F64] [F49] [F50] [F52]
• As a user, I want my SSO session to remain active for a reasonable period so I don’t have to re‑authenticate frequently [Evidence: Medium — 2 mentions] [F61] [F46]
• As an IT admin, I want new hires to be able to complete SSO provisioning without errors so onboarding proceeds smoothly [Evidence: Low — 1 mention] [F53]
• As a user, I want clear error messaging instead of blank screens or redirect loops when SSO fails, so I can understand the issue [Evidence: Medium — 3 mentions] [F44] [F49] [F50]

## 7. Open Questions & Assumptions
• What is the current clock‑skew tolerance configuration and how will it be adjusted?
• How will certificate rotation be automated without disrupting active sessions?
• What level of retry logic is safe for SAML assertions without causing duplicate authentication attempts?
• Will the new admin session‑reset tool require additional permission scopes?
• How will we measure baseline incident volume before the fix?

## 8. Evidence — real customer feedback
- **[F63]** "SSO broken again, third time this month for our team"
- **[F61]** "SSO session expires way too fast, having to re-auth constantly is annoying"
- **[F60]** "This is affecting our whole org, nobody can log in through SSO right now"
- **[F58]** "Half our team locked out this week due to SSO issues"
- **[F47]** "Our whole team couldn't log in this morning, SSO was down for like an hour"
- **[F53]** "New employees can't complete SSO setup, stuck at the same error every time"
- **[F54]** "SSO login worked yesterday, completely broken today, nothing changed on our end"
- **[F45]** "SSO login keeps failing with 'authentication error', locked out of the platform"
- **[F57]** "SSO login error: 'invalid assertion', not sure what that means but I can't get in"
- **[F44]** "Can't log in via our company SSO, get stuck on a blank loading screen"
- **[F64]** "Getting an ambiguous 'something went wrong' on the SSO login screen"
- **[F46]** "Getting logged out randomly throughout the day, have to SSO back in constantly"
- **[F49]** "SSO redirect loop, keeps bouncing between our IdP and Nimbus without logging in"
- **[F50]** "Getting an SSO certificate error when trying to log in"
- **[F52]** "Had to have IT manually reset my session, SSO wasn't recognizing me"
