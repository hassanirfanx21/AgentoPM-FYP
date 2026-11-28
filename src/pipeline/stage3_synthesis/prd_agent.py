# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Writes an 8-section PRD for a theme using only that theme's own reviews (re-ranked by a
#       cross-encoder), then checks its claims.
# WHY: Keeping evidence inside the theme stops a 'returns' complaint appearing in a 'discount'
#      PRD. It also looks up past decisions on the same topic (precedent) and adds a warning.
# WORKS WITH: Calls services/precedent_store.py, grounding.py, services/guardrails.py and the LLM;
#             scored by evaluation C3.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
prd_agent.py — Stage 3A: PRD Generation Agent

Generates a Product Requirements Document (PRD) for each top cluster.

Two retrieval paths based on cluster size:
    - Small clusters (<20 items): Use ALL member texts directly (no retrieval needed)
    - Large clusters (>=20 items): Use ChromaDB top-50 → cross-encoder rerank → top-15

The cross-encoder reranker takes the BERTopic theme description as a query
and re-scores each candidate feedback item for relevance. This produces
a much higher quality evidence set than simple vector similarity.

Reranker: cross-encoder/ms-marco-MiniLM-L-6-v2
- Size: ~22MB
- Speed: ~478 pairs/sec on CPU
- Much more accurate than embedding cosine similarity for ranking
"""

import json
import logging
from typing import Optional
from src.config import settings
from src.services.llm import get_llm
from src.prompts.prd_generation import PRD_GENERATION_PROMPT
from src.models.synthesis import GeneratedPRD
from src.models.analysis import ScoredCluster
from src.services.guardrails import (
    check_system_prompt_leakage,
    filter_grounded_quotes,
    redact_prompt_leakage,
)

logger = logging.getLogger(__name__)

# Cross-encoder singleton
_reranker = None
import threading
_reranker_lock = threading.Lock()


def get_reranker():
    """Load the cross-encoder reranker model (lazy singleton)."""
    global _reranker
    
    if _reranker is None:
        with _reranker_lock:            # PRDs are generated concurrently: load the model once, not once per thread
            if _reranker is None:
                from sentence_transformers import CrossEncoder
                logger.info(f"Loading reranker: {settings.RERANKER_MODEL}...")
                try:
                    _reranker = CrossEncoder(settings.RERANKER_MODEL, local_files_only=True)
                except Exception:
                    _reranker = CrossEncoder(settings.RERANKER_MODEL)    # first run: download it
                logger.info("✅ Reranker loaded")

    return _reranker


def _ensure_string(val) -> str:
    if isinstance(val, list):
        return "\n".join([f"• {item}" for item in val])
    return str(val or "")


def compute_confidence_ledger(cluster: ScoredCluster) -> dict:
    """
    Computes evidence confidence rating based on volume, unique users, and hybrid priority.
    """
    mentions = cluster.mention_count
    user_ids = set(getattr(m, "user_id", None) for m in cluster.members if getattr(m, "user_id", None))
    # Without user ids in the data we CANNOT know how many distinct customers complained.
    unique_users = len(user_ids) if user_ids else 0
    
    if getattr(cluster, "confidence_score", 0):
        score = round(cluster.confidence_score, 2)        # evidence-based (see stage2_analysis/scoring.py)
    else:
        score = round(min(1.0, mentions / 15.0) * 0.6 + min(1.0, cluster.priority_score / 10.0) * 0.4, 2)
    pct = int(score * 100)
    distinct = getattr(cluster, "distinct_count", 0) or mentions
    coh = getattr(cluster, "coherence", 0.0)
    
    if score >= 0.70:
        tier = "HIGH"
        badge = "🟢 HIGH CONFIDENCE (Strong Signal)"
        recommendation = "Strong feedback volume. Validate scope and feasibility with engineering before committing."
    elif score >= 0.40:
        tier = "MEDIUM"
        badge = "🟡 MODERATE CONFIDENCE (Medium Signal)"
        recommendation = "Solid feedback pattern. Scope and validation recommended prior to sprint commit."
    else:
        tier = "LOW"
        badge = "🔴 LOW CONFIDENCE (Emerging / Sparse Signal)"
        recommendation = "Low evidence volume (sparse complaints). Conduct further user discovery before allocating engineering resources."
        
    ledger_text = (
        f"> [!IMPORTANT]\n"
        f"> 📊 **CONFIDENCE LEDGER & EVIDENCE AUDIT**\n"
        f"> - **Evidence Confidence Rating**: {badge} ({pct}% Signal Strength)\n"
        f"> - **Evidence Breakdown**: {mentions} feedback items ({distinct} distinct complaints, theme coherence {coh:.0%})" + (f" from {unique_users} distinct users" if unique_users else " (your data has no user ids, so distinct customers are unknown)") + "\n"
        f"> - **Priority Score**: {cluster.priority_score:.1f} / 10.0 | **Business Impact**: {cluster.business_impact.value}\n"
        f"> - **PM Action Recommendation**: {recommendation}\n"
    )
    
    return {
        "confidence_score": score,
        "confidence_tier": tier,
        "confidence_ledger": ledger_text,
        "mention_count": mentions,
        "unique_users_count": unique_users
    }


def generate_prd(
    cluster: ScoredCluster,
    project_context: str = "",
    run_id: str = "",
    project_id: str = "default_proj",
    hld_text: str = ""
) -> GeneratedPRD:
    """
    Generate a PRD for one cluster with executive Confidence Ledger audit and Institutional Precedent Alert.
    """
    logger.info(f"  Generating PRD for: {cluster.theme_name} (workspace: {project_id})")
    
    # Compute Confidence Ledger
    ledger = compute_confidence_ledger(cluster)
    
    # ── Step 0: Search Institutional Precedent Memory ───────
    from src.services.precedent_store import get_precedent_store
    precedent_store = get_precedent_store()
    
    precedent_matches = precedent_store.search_precedents(
        query_text=f"{cluster.theme_name}: {cluster.description}",
        similarity_threshold=0.65,
        exclude_run_id=run_id,
        project_id=project_id
    )
    
    precedent_alert = ""
    if precedent_matches:
        top_match, sim_score = precedent_matches[0]
        prev_vol = top_match.mention_count_at_decision
        curr_vol = cluster.mention_count
        if prev_vol is not None and prev_vol > 0:
            diff = curr_vol - prev_vol
            sign = "+" if diff >= 0 else ""
            vol_info = f"Complaints volume: {prev_vol} previously → {curr_vol} now ({sign}{diff} change)."
        else:
            vol_info = f"Current feedback volume: {curr_vol} mention(s)."
        
        precedent_alert = (
            f"> [!WARNING]\n"
            f"> 🏛️ **INSTITUTIONAL PRECEDENT DETECTED ({int(sim_score * 100)}% Match)**\n"
            f"> - **Historical Decision**: `{top_match.status.value}` (Run `{top_match.run_id}`)\n"
            f"> - **Previous Decision Reason**: \"{top_match.decision_reason}\"\n"
            f"> - **Telemetry Shift**: {vol_info}\n"
            f"> - **PM Action Guidance**: Re-evaluate prior decision rationale against current feedback volume before committing sprint engineering resources.\n"
        )
        logger.info(f"  🏛️ Found historical precedent match for '{cluster.theme_name}' (Status: {top_match.status.value})")
    
    # ── Step 1: Gather evidence ─────────────────────────────
    # The evidence is ONLY this theme's own members. (The old run-wide vector search could pull in quotes of other
    # themes - e.g. a returns complaint inside a discount PRD - which made PRDs cite reviews that are not about the theme.)
    all_texts = [m.text for m in cluster.members]
    if cluster.mention_count < 20:
        evidence_texts = _dedupe_texts(all_texts)
        logger.info(f"    Small cluster ({cluster.mention_count} items) - using all distinct texts directly")
    else:
        logger.info(f"    Large cluster ({cluster.mention_count} items) - reranking its own members")
        evidence_texts = _rerank_members(f"{cluster.theme_name}: {cluster.description}", all_texts, n_final=15)

    # ── Step 2: Format evidence for the prompt ──────────────
    evidence_with_scores = []
    for text in evidence_texts:
        matching = [m for m in cluster.members if m.text == text]
        score = matching[0].sentiment_score if matching else 0.5
        evidence_with_scores.append((text, score))
    
    evidence_with_scores.sort(key=lambda x: x[1], reverse=True)
    sorted_evidence = [text for text, _ in evidence_with_scores]
    
    from src.services.guardrails import neutralize_untrusted_text as _nt

    # OWASP LLM01: untrusted text can never close/open a prompt delimiter
    quotes_text = "\n".join([f'{i+1}. "{_nt(q, 400)}"' for i, q in enumerate(sorted_evidence[:15])])

    # ── Step 3: Call LLM to generate PRD ────────────────────
    llm = get_llm(json_mode=True, temperature=0.3)

    prompt = PRD_GENERATION_PROMPT.format(
        theme_name=_nt(cluster.theme_name, 200),
        priority_score=cluster.priority_score,
        usage_label=cluster.usage_label.value,
        business_impact=cluster.business_impact.value,
        mention_count=cluster.mention_count,
        evidence_quotes=quotes_text,
        project_context=_nt(project_context, 1500) or "A software product",
        architecture_context=_nt(hld_text, 4000) or "No architecture document provided."
    )
    
    import time
    
    content = ""
    for attempt in range(4):
        try:
            response = llm.invoke(prompt)
            content = response.content.strip() if response and hasattr(response, 'content') else ""
            if content:
                break
        except Exception as e:
            err_msg = str(e)
            if ("429" in err_msg or "rate_limit" in err_msg.lower()) and attempt < 3:
                wait_sec = (attempt + 1) * 3
                logger.warning(f"  ⚠️ Rate limit hit. Retrying PRD in {wait_sec}s (attempt {attempt+1}/4)...")
                time.sleep(wait_sec)
            elif attempt < 3:
                logger.warning(f"  ⚠️ PRD LLM invoke attempt {attempt+1} failed ({err_msg[:100]}). Retrying without strict JSON mode...")
                llm = get_llm(json_mode=False, temperature=0.1)
                time.sleep(1)
            else:
                logger.error(f"  ❌ All LLM invoke attempts failed for '{cluster.theme_name}': {e}")
                content = ""
        
    try:
        data = {}
        if content:
            # Clean markdown codeblocks
            cleaned = content
            if "```" in cleaned:
                parts = cleaned.split("```")
                for p in parts:
                    p_str = p.strip()
                    if p_str.startswith("json"):
                        p_str = p_str[4:].strip()
                    if p_str.startswith("{") and p_str.endswith("}"):
                        cleaned = p_str
                        break
                if not (cleaned.startswith("{") and cleaned.endswith("}")):
                    cleaned = parts[1].strip()
                    if cleaned.startswith("json"):
                        cleaned = cleaned[4:].strip()

            # Attempt repair if needed
            from src.services.llm import _repair_json_string
            repaired = _repair_json_string(cleaned)
            if repaired:
                data = json.loads(repaired)
            else:
                data = json.loads(cleaned)
        
        REQUIRED = ("problem_statement", "goals", "proposed_solution", "success_metrics", "user_stories")
        if not data or sum(1 for k in REQUIRED if data.get(k)) < 3:
            # The model returned nothing usable. Never present generic filler as a real PRD.
            raise ValueError("LLM returned no usable PRD content")

        # LLM09: keep only evidence quotes that truly occur in the source feedback
        grounded = filter_grounded_quotes(data.get("evidence_quotes") or [], evidence_texts)
        data["evidence_quotes"] = grounded or sorted_evidence[:5]
        evidence_ids = ids_for_quotes(data["evidence_quotes"], cluster.members)

        # LLM07: never let prompt scaffolding leak into a deliverable
        for key in ("problem_statement", "goals", "non_goals", "proposed_solution",
                    "success_metrics", "user_stories", "open_questions"):
            if isinstance(data.get(key), str) and not check_system_prompt_leakage(data[key])[0]:
                data[key] = redact_prompt_leakage(data[key])

        # Cite-then-verify: keep only bullets the cited quotes support, and turn [#n] tags into real row ids ([F18])
        from src.pipeline.stage3_synthesis.grounding import ground_sections
        shown = sorted_evidence[:15]
        fids = [(ids_for_quotes([q], cluster.members) or [None])[0] for q in shown]
        g = ground_sections(data, shown, fids)
        logger.info(f"    Grounding: kept {g['kept']}, dropped {g['dropped']}, uncited {g['uncited']}, checked={g['checked']}")

        # Build full rendered PRD markdown including Confidence Ledger callout and Precedent Alert
        full_text = _render_prd_markdown(
            cluster.theme_name,
            data,
            ledger_text=ledger["confidence_ledger"],
            precedent_alert=precedent_alert,
            facts_md=facts_markdown(cluster),
            evidence_ids=evidence_ids,
        )

        prd = GeneratedPRD(
            cluster_id=cluster.id,
            cluster_theme=cluster.theme_name,
            priority_score=cluster.priority_score,
            precedent_alert=precedent_alert or None,
            confidence_score=ledger["confidence_score"],
            confidence_tier=ledger["confidence_tier"],
            confidence_ledger=ledger["confidence_ledger"],
            mention_count=ledger["mention_count"],
            unique_users_count=ledger["unique_users_count"],
            problem_statement=_ensure_string(data.get("problem_statement", f"User reported issues regarding {cluster.theme_name}")),
            goals=_ensure_string(data.get("goals", "Address user reported issues and restore optimal performance.")),
            non_goals=_ensure_string(data.get("non_goals", "Out-of-scope architectural rewrites not related to this theme.")),
            proposed_solution=_ensure_string(data.get("proposed_solution", f"Resolve root cause of {cluster.theme_name} based on telemetry and customer feedback.")),
            success_metrics=_ensure_string(data.get("success_metrics", "Reduction in related support tickets and increased satisfaction.")),
            user_stories=_ensure_string(data.get("user_stories", "As a user, I want reliable functionality without unexpected failures.")),
            open_questions=_ensure_string(data.get("open_questions", "What is the expected rollout timeline and migration impact?")),
            evidence_quotes=data["evidence_quotes"],
            evidence_feedback_ids=evidence_ids,
            full_text=full_text
        )
        
        logger.info(f"  ✅ PRD generated for '{cluster.theme_name}' (Confidence: {ledger['confidence_tier']})")
        return prd
        
    except Exception as e:
        logger.error(f"  PRD generation failed for '{cluster.theme_name}': {e}")
        return build_fallback_prd(cluster, ledger, precedent_alert, sorted_evidence)


FALLBACK_BANNER = (
    "> [!CAUTION]\n"
    "> ⚠️ **AUTO-GENERATED PLACEHOLDER — NOT AI-WRITTEN.** The language model could not produce this PRD "
    "(rate limit, outage or unusable output). Only the evidence below is real. "
    "**Reject this item or re-run the pipeline; do not publish it as-is.**\n"
)


def build_fallback_prd(cluster, ledger: dict, precedent_alert: str, evidence: list[str]) -> GeneratedPRD:
    """
    Honest placeholder used when the LLM fails. It is loudly labelled so a PM can never mistake
    generic filler for a real, evidence-based PRD, and the confidence is forced to LOW.
    """
    quotes_md = "\n".join(f'- "{q}"' for q in evidence[:5]) or "- (no quotes available)"
    full_text = (
        f"# PRD: {cluster.theme_name}\n\n{FALLBACK_BANNER}\n"
        f"{precedent_alert or ''}\n"
        f"{facts_markdown(cluster)}\n"
        f"## Evidence (real, from {cluster.mention_count} feedback mention(s))\n{quotes_md}\n"
    )
    return GeneratedPRD(
        cluster_id=cluster.id,
        cluster_theme=cluster.theme_name,
        priority_score=cluster.priority_score,
        precedent_alert=precedent_alert or None,
        confidence_score=0.0,
        confidence_tier="LOW",
        confidence_ledger=ledger["confidence_ledger"],
        mention_count=ledger["mention_count"],
        unique_users_count=ledger["unique_users_count"],
        problem_statement=f"[PLACEHOLDER] {cluster.mention_count} users reported: {cluster.theme_name}. "
                          f"AI drafting failed; a human must write this section.",
        goals="[PLACEHOLDER — not drafted]",
        non_goals="[PLACEHOLDER — not drafted]",
        proposed_solution="[PLACEHOLDER — not drafted]",
        success_metrics="[PLACEHOLDER — not drafted]",
        user_stories="[PLACEHOLDER — not drafted]",
        open_questions="Why did AI drafting fail? Re-run the pipeline when the model is available.",
        evidence_quotes=evidence[:5],
        evidence_feedback_ids=ids_for_quotes(evidence[:5], getattr(cluster, "members", [])),
        full_text=full_text,
    )


def _dedupe_texts(texts: list[str]) -> list[str]:
    """Drop exact repeats (after normalisation) but keep the original order."""
    seen, out = set(), []
    for t in texts:
        k = _norm(t)
        if k and k not in seen:
            seen.add(k)
            out.append(t)
    return out


def _rerank_members(query: str, member_texts: list[str], n_final: int = 15) -> list[str]:
    """
    Pick the n_final most relevant DISTINCT reviews of ONE theme with the cross-encoder. The candidates are the
    theme's own members, so nothing from another theme or another run can enter the PRD.
    """
    uniq = _dedupe_texts(member_texts)
    if len(uniq) <= n_final:
        return uniq
    try:
        scores = get_reranker().predict([(query, t) for t in uniq])
    except Exception as e:
        logger.warning(f"  Reranker unavailable ({type(e).__name__}); using the first {n_final} members")
        return uniq[:n_final]
    ranked = sorted(zip(uniq, scores), key=lambda x: float(x[1]), reverse=True)
    top = [t for t, _ in ranked[:n_final]]
    logger.info(f"    Reranked {len(uniq)} -> top {len(top)}")
    return top


def _norm(text: str) -> str:
    import re
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (text or "").lower())).strip()


def ids_for_quotes(quotes: list[str], members) -> list[int]:
    """Map evidence quotes back to the ids of the real feedback rows they came from."""
    index = {}
    for m in members or []:
        index.setdefault(_norm(m.text), m.feedback_item_id)
    found: list[int] = []
    for q in quotes or []:
        nq = _norm(str(q))
        fid = index.get(nq)
        if fid is None and len(nq) >= 12:
            fid = next((i for t, i in index.items() if nq in t or t in nq), None)
        if fid is not None and fid not in found:
            found.append(fid)
    return found


def facts_markdown(cluster) -> str:
    """Deterministic, AI-free facts block: every number here is computed from the uploaded data."""
    def pct(v):
        # the cluster-level score is on a 0-10 scale; per-item scores are 0-1
        return f"{v:.1f} / 10" if v > 1 else f"{v * 100:.0f}%"

    lines = [
        f"- **Customer mentions:** {cluster.mention_count}",
        f"- **Average frustration (sentiment model):** {pct(cluster.sentiment_score)}",
        f"- **Business impact (classified):** {getattr(cluster.business_impact, 'value', cluster.business_impact)}",
    ]
    distinct = getattr(cluster, "distinct_count", 0)
    if distinct:
        lines.insert(1, f"- **Distinct complaints** (near-identical ones merged): {distinct}")
    usage = getattr(cluster, "usage_count", None)
    if usage is not None:
        extra = []
        if getattr(cluster, "usage_users", None):
            extra.append(f"{cluster.usage_users} users")
        if getattr(cluster, "usage_error_rate", None) is not None:
            extra.append(f"{cluster.usage_error_rate:.1%} error rate")
        suffix = f" ({', '.join(extra)})" if extra else ""
        lines.append(f"- **Product usage events matched ({cluster.matched_feature}):** {usage}{suffix}")
    else:
        lines.append("- **Product usage data:** none matched (upload usage data to verify)")
    if getattr(cluster, "effort_source", "heuristic") == "story_points":
        lines.append("- **Effort:** estimated from the story points of this theme's stories")
    parts = []
    for label, key, fmt in (("Reach", "reach_score", "{:.1f}"), ("Impact", "impact_score", "{:.1f}"),
                            ("Confidence", "confidence_score", "{:.2f}"), ("Effort", "effort_score", "{:.1f}")):
        val = getattr(cluster, key, None)
        if val is not None:
            parts.append(f"{label} {fmt.format(val)}")
    if parts:
        lines.append(f"- **RICE inputs:** {', '.join(parts)}")
    return (
        "> [!NOTE]\n> 📌 **FACTS FROM YOUR DATA** (calculated, not written by the AI)\n"
        + "\n".join("> " + ln for ln in lines) + "\n"
    )


def _render_prd_markdown(
    theme_name: str,
    data: dict,
    ledger_text: str = "",
    precedent_alert: str = "",
    facts_md: str = "",
    evidence_ids: list[int] | None = None,
) -> str:
    """Render a PRD. Sections the AI had to guess are labelled as hypotheses; evidence carries feedback ids."""
    sections = [f"# PRD: {theme_name}\n"]
    if precedent_alert:
        sections.append(f"{precedent_alert}\n")
    if ledger_text:
        sections.append(f"{ledger_text}\n")
    if facts_md:
        sections.append(f"{facts_md}\n")

    sections.extend([
        f"## 1. Problem Statement _(from customer feedback)_\n{data.get('problem_statement', 'N/A')}\n",
        f"## 2. Goals _(AI-drafted from the feedback)_\n{data.get('goals', 'N/A')}\n",
        f"## 3. Non-Goals _(AI suggestion)_\n{data.get('non_goals', 'N/A')}\n",
        f"## 4. Proposed Approach _(AI hypothesis — engineering must validate)_\n{data.get('proposed_solution', 'N/A')}\n",
        f"## 5. Success Metrics _(suggested targets — baselines still to be measured)_\n{data.get('success_metrics', 'N/A')}\n",
        f"## 6. User Stories & Evidence Badging\n{data.get('user_stories', 'N/A')}\n",
        f"## 7. Open Questions & Assumptions\n{data.get('open_questions', 'N/A')}\n",
    ])

    quotes = data.get("evidence_quotes", [])
    if quotes:
        ids = evidence_ids or []
        lines = [f'- "{q}"' for q in quotes]
        # attach ids by position when every quote was mapped, otherwise list the ids once
        if len(ids) == len(quotes):
            lines = [f'- **[F{fid}]** "{q}"' for fid, q in zip(ids, quotes)]
        elif ids:
            lines.append("\n_Source rows: " + ", ".join(f"F{i}" for i in ids) + "_")
        sections.append("## 8. Evidence — real customer feedback\n" + "\n".join(lines) + "\n")

    return "\n".join(sections)
