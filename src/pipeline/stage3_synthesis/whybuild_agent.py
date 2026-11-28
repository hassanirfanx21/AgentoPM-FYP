# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Writes the engineer-facing 'why should we build this' note using real customer quotes and
#       computed figures.
# WHY: Engineers often push back on feature requests; this gives them the customer voice directly.
# WORKS WITH: Called by stage3 node.py; published to Notion by stage5_output.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
whybuild_agent.py — Stage 3C: Why-Build-This Document Agent

Generates an engineer-facing document explaining WHY a feature matters.
Different persona from PRD — written for developers, uses exact user quotes,
explains implementation priorities.

This is the "convince the team" document. Engineers often push back on
feature requests; this doc gives them the user voice directly.
"""

import logging
from src.services.llm import get_llm
from src.prompts.whybuild import WHYBUILD_PROMPT
from src.models.synthesis import WhyBuildDoc
from src.models.analysis import ScoredCluster

logger = logging.getLogger(__name__)


def generate_whybuild(cluster: ScoredCluster, total_items: int = 0) -> WhyBuildDoc:
    """
    Generate a "Why Build This?" document for one cluster.
    
    Args:
        cluster: The scored cluster from Stage 2
    
    Returns:
        WhyBuildDoc with markdown content
    
    Cost: 1 LLM call per cluster (~$0.01-0.02)
    """
    logger.info(f"  Generating Why-Build doc for: {cluster.theme_name}")
    
    # Format evidence quotes
    from src.services.guardrails import (
        ground_generated_text,
        check_system_prompt_leakage,
        neutralize_untrusted_text as _nt,
        redact_prompt_leakage,
    )

    quotes_text = "\n".join([f'- "{_nt(q, 400)}"' for q in cluster.evidence_sample[:10]])

    llm = get_llm(temperature=0.4)  # Slightly higher temp for creative writing

    facts_lines = [
        f"- Feedback items in this theme: {cluster.mention_count}",
        f"- Distinct complaints (duplicates merged): {getattr(cluster, 'distinct_count', 0) or cluster.mention_count}",
        f"- Average frustration: {cluster.sentiment_score:.1f} out of 10",
    ]
    if total_items:
        facts_lines.append(f"- Share of all feedback: {cluster.mention_count / total_items * 100:.0f}%")
    if getattr(cluster, "usage_count", None) is not None:
        facts_lines.append(f"- Matched product usage events ({cluster.matched_feature}): {cluster.usage_count}")
    if getattr(cluster, "usage_error_rate", None) is not None:
        facts_lines.append(f"- Error rate of that feature: {cluster.usage_error_rate * 100:.1f}%")

    prompt = WHYBUILD_PROMPT.format(
        facts="\n".join(facts_lines),
        theme_name=_nt(cluster.theme_name, 200),
        priority_score=cluster.priority_score,
        business_impact=cluster.business_impact.value,
        usage_label=cluster.usage_label.value,
        mention_count=cluster.mention_count,
        evidence_quotes=quotes_text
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
                logger.warning(f"  ⚠️ Rate limit hit. Retrying Why-Build in {wait_sec}s (attempt {attempt+1}/4)...")
                time.sleep(wait_sec)
            elif attempt < 3:
                logger.warning(f"  ⚠️ Why-Build attempt {attempt+1} failed ({err_msg[:100]}). Retrying...")
                time.sleep(1)
            else:
                logger.error(f"  ❌ All LLM invoke attempts failed for Why-Build '{cluster.theme_name}': {e}")
                content = ""

    if not content:
        content = (
            f"# Why Build: {cluster.theme_name}\n\n"
            "> ⚠️ **AUTO-GENERATED PLACEHOLDER.** The AI could not write this justification. "
            f"The only facts available: {cluster.mention_count} feedback mention(s), "
            f"business impact {cluster.business_impact.value}."
        )
    elif not check_system_prompt_leakage(content)[0]:
        content = redact_prompt_leakage(content)

    # LLM09: quotes and customer figures must be verifiable against the data, or they are removed
    if content and "AUTO-GENERATED PLACEHOLDER" not in content:
        allowed = [cluster.mention_count, getattr(cluster, "distinct_count", 0), getattr(cluster, "usage_count", None),
                   getattr(cluster, "usage_users", None)]
        if total_items:
            allowed.append(round(cluster.mention_count / total_items * 100))
        if getattr(cluster, "usage_error_rate", None) is not None:
            allowed.append(round(cluster.usage_error_rate * 100, 1))
        content, g = ground_generated_text(content, [m.text for m in cluster.members], allowed)
        if g["quotes_removed"] or g["figures_removed"]:
            logger.warning(f"  Why-Build grounding for '{cluster.theme_name}': {g}")
            content += (f"\n\n> ⚠️ Automatic check removed {g['quotes_removed']} unverifiable quote(s) and "
                        f"{g['figures_removed']} figure(s) that were not in your data.\n")
        from src.pipeline.stage3_synthesis.prd_agent import facts_markdown
        content += "\n\n" + facts_markdown(cluster)

    try:
        doc = WhyBuildDoc(
            cluster_id=cluster.id,
            content=content
        )
        
        logger.info(f"  ✅ Why-Build doc generated for '{cluster.theme_name}'")
        return doc
        
    except Exception as e:
        logger.error(f"  Why-Build generation failed for '{cluster.theme_name}': {e}")
        return WhyBuildDoc(
            cluster_id=cluster.id,
            content=f"# Why Build: {cluster.theme_name}\n\nGeneration failed: {e}"
        )
