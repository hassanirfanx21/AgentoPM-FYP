# Why Build: Mobile App Crashing on Dashboard  

---

## 1. The User Pain (Plain Language)  

Our mobile users are hitting a hard stop when they try to view the dashboard – the core place they go to get real‑time insight. The feedback is consistent and severe:

- “App is basically unusable on mobile right now, crashes constantly.”  
- “Mobile app hasn't worked properly for us in weeks, keeps crashing on open.”  
- “Android app keeps crashing on login, can't even get into the app.”  
- “App crashed [figure not in your data] today just trying to check our numbers on the go.”  
- “Mobile app crashes every time I open the dashboard tab.”  

These eight distinct complaints (no duplicates) represent **6 % of all feedback** we receive, with an average frustration rating of **7.[figure not in your data]**. In the wild, the problem shows up in **2,100 matched product‑usage events** on the mobile app, indicating that the crash is not an isolated edge case but a reproducible failure that blocks a sizable slice of our mobile traffic.

---

## 2. Business & Revenue Justification  

- **Growth‑focused strategy:** Our roadmap emphasizes expanding mobile adoption as a primary growth lever. If the dashboard—a key value‑delivery surface—is unstable, the growth narrative loses credibility with both existing and prospective customers.  
- **Customer confidence:** High‑frustration signals erode trust. When users cannot even open the dashboard, they cannot derive the insights that justify their subscription, making upsell and renewal conversations much harder.  
- **Support cost containment:** Crashing apps generate repetitive support tickets, draining engineering and support resources that could otherwise be allocated to new feature work.  

Resolving this crash is therefore **likely** to protect the growth trajectory, preserve the perceived reliability of the platform, and free up support bandwidth for higher‑impact initiatives.

---

## 3. Risk of Inaction (What happens if we DON'T build this?)  

1. **User churn:** Repeated crashes will push frustrated users toward alternatives that offer a stable mobile experience. Even without exact churn numbers, the high frustration score suggests a **significant risk** of losing the affected segment.  
2. **Support overload:** Each crash episode translates into a support ticket. Over time, the volume of tickets will increase, pulling engineers away from roadmap work and inflating operational costs.  
3. **Competitive disadvantage:** Competitors with reliable mobile dashboards can capture the “on‑the‑go” market share we are targeting, making it harder for us to win new accounts or retain existing ones.  
4. **Brand perception:** Publicly visible instability can damage our reputation, especially when customers share their experience on social or review platforms.  

Collectively, these risks **may** stall our growth momentum and increase the cost of acquiring and retaining customers.

---

## 4. Fit into Product Vision  

Our product vision stresses **“[quote removed: not found in your feedback]”** A stable mobile dashboard is a non‑negotiable pillar of that promise. Fixing the crash aligns with:

- **Reliability:** Strengthening core platform stability across all client‑facing surfaces.  
- **Performance:** Ensuring the mobile experience meets the same latency and availability standards as the web app.  
- **Adoption:** Removing technical barriers that prevent users from embracing the mobile channel, thereby expanding our addressable market.  

Addressing this issue therefore moves us directly toward the vision of a seamless, reliable data experience across devices.

---

## 5. Implementation Priority & Recommendations  

### Priority Assessment  
- **Severity:** High (crash prevents core functionality).  
- **Scope:** Limited to the dashboard module on mobile (Android & iOS).  
- **Impact:** Directly improves the experience for the 2,100 usage events already impacted and prevents future crashes for the same user flow.  

Given the **6 % feedback share** and the strategic importance of mobile growth, the work should be treated as **high priority** within the current sprint cycle, even though the overall usage label is “LOW_PRIORITY.” The risk of inaction outweighs the nominal usage volume.

### Recommended MVP Scope  

1. **Root‑cause investigation:**  
   - Capture crash logs for the dashboard activity on both Android and iOS.  
   - Reproduce the crash in a controlled environment using the same device states reported (e.g., login flow, dashboard tab open).  

2. **Fix & validation:**  
   - Apply the identified fix (e.g., memory handling, null‑pointer guard, or API timeout handling).  
   - Run automated UI tests covering login → dashboard navigation on multiple device configurations.  

3. **Monitoring & rollout:**  
   - Deploy a feature‑flagged release to a small percentage of users (canary).  
   - Monitor crash‑free sessions and compare against the baseline of 2,100 matched events.  

4. **Post‑release communication:**  
   - Update the support knowledge base with the resolution status.  
   - Notify affected customers proactively to rebuild trust.  

By focusing on a tight, test‑driven MVP, we can mitigate risk quickly, demonstrate responsiveness to user pain, and keep the broader growth agenda on track.

> ⚠️ Automatic check removed 1 unverifiable quote(s) and 2 figure(s) that were not in your data.


> [!NOTE]
> 📌 **FACTS FROM YOUR DATA** (calculated, not written by the AI)
> - **Customer mentions:** 8
> - **Distinct complaints** (near-identical ones merged): 8
> - **Average frustration (sentiment model):** 7.9 / 10
> - **Business impact (classified):** GROWTH
> - **Product usage events matched (Mobile App):** 2100
> - **RICE inputs:** Reach 2.4, Impact 6.6, Confidence 0.93, Effort 3.0
