# PRD: Mobile App Crashing on Dashboard

> [!IMPORTANT]
> 📊 **CONFIDENCE LEDGER & EVIDENCE AUDIT**
> - **Evidence Confidence Rating**: 🟢 HIGH CONFIDENCE (Strong Signal) (93% Signal Strength)
> - **Evidence Breakdown**: 8 feedback items (8 distinct complaints, theme coherence 81%) (your data has no user ids, so distinct customers are unknown)
> - **Priority Score**: 6.2 / 10.0 | **Business Impact**: GROWTH
> - **PM Action Recommendation**: Strong feedback volume. Validate scope and feasibility with engineering before committing.


> [!NOTE]
> 📌 **FACTS FROM YOUR DATA** (calculated, not written by the AI)
> - **Customer mentions:** 8
> - **Distinct complaints** (near-identical ones merged): 8
> - **Average frustration (sentiment model):** 7.9 / 10
> - **Business impact (classified):** GROWTH
> - **Product usage events matched (Mobile App):** 2100
> - **RICE inputs:** Reach 2.4, Impact 6.6, Confidence 0.93, Effort 3.0


## 1. Problem Statement _(from customer feedback)_
• App crashes constantly on mobile, making it unusable [F115] [F112] [F107] [F113]
• Crashes occur during login, preventing access [F109]
• Crashes happen when opening the dashboard tab [F103]
• Crashes when viewing a report [F105]
• Crashes specifically on the revenue widget [F111]

## 2. Goals _(AI-drafted from the feedback)_
• Customers can open the mobile app without it crashing [F115] [F112] [F107] [F113]
• Customers can log in to the mobile app successfully [F109]
• Customers can view the dashboard and its widgets without the app force closing [F103] [F105] [F111]

## 3. Non-Goals _(AI suggestion)_
• Fixing export service PDF rendering issues
• Implementing new dashboard widget types
• Upgrading the web frontend

## 4. Proposed Approach _(AI hypothesis — engineering must validate)_
Investigate crash logs from the Mobile API Gateway and React Native client to identify root‑cause patterns. Hypothesize that the outdated React Native version and memory‑intensive widgets (e.g., revenue widget) are triggering native crashes. Implement a phased remediation: (1) update the mobile codebase to the latest stable React Native release; (2) add defensive error handling around dashboard data loading; (3) instrument client‑side crash reporting (e.g., Sentry) to capture stack traces; (4) perform regression testing on login flow, dashboard navigation, and widget rendering. Coordinate with the Auth & SSO Service team to ensure session handling does not contribute to crashes. Deploy changes behind a feature flag for staged rollout.

## 5. Success Metrics _(suggested targets — baselines still to be measured)_
• Reduction in mobile‑app crash reports from users [target to be set]
• Decrease in login‑failure incidents on mobile [target to be set]
• Increase in successful dashboard view sessions without crash [target to be set]
• User‑reported satisfaction score for mobile stability [target to be set]

## 6. User Stories & Evidence Badging
• As a mobile user, I want the app to launch and stay open so I can access my data, without it crashing [Evidence: High — 4 mentions] [F115] [F112] [F107] [F113]
• As a mobile user, I want to log in successfully so I can reach my account, without the app force‑closing [Evidence: Low — 1 mention] [F109]
• As a mobile user, I want to open the dashboard tab and view any widget without the app crashing, so I can monitor metrics on the go [Evidence: Medium — 2 mentions] [F103] [F111]
• As a mobile user, I want to view a report from the mobile app without the app crashing, so I can analyze detailed data [Evidence: Low — 1 mention] [F105]

## 7. Open Questions & Assumptions
• Is the crash root cause primarily the outdated React Native version or specific widget data payloads?
• Will updating React Native introduce regressions in existing functionality?
• What level of client‑side crash telemetry is currently available?
• Are there any authentication session edge cases that could be contributing to crashes?
• What is the minimal viable set of changes that can be released safely behind a feature flag?

## 8. Evidence — real customer feedback
- **[F115]** "App is basically unusable on mobile right now, crashes constantly"
- **[F112]** "Mobile app hasn't worked properly for us in weeks, keeps crashing on open"
- **[F109]** "Android app keeps crashing on login, can't even get into the app"
- **[F107]** "App crashed 3 times today just trying to check our numbers on the go"
- **[F103]** "Mobile app crashes every time I open the dashboard tab"
- **[F105]** "Mobile app force closes whenever I try to view a report"
- **[F111]** "App crashes specifically when trying to view the revenue widget on mobile"
- **[F113]** "Tried checking the dashboard from my phone during travel, app just crashed"
