# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Turns a PRD into one Jira epic and 3-5 user stories with Given/When/Then acceptance
#       criteria.
# WHY: Gives engineers something they can pick up directly. Stories are checked and, if weak,
#      repaired before story points are estimated.
# WORKS WITH: Calls story_lint.py, rubric_agent.py and the LLM; output is published by
#             stage5_output/jira_client.py; scored by evaluation C4.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
ticket_agent.py — Stage 3B: Jira Ticket Generation Agent

For each PRD, generates:
- 1 Epic (the feature-level container)
- 3-5 Stories (independently deliverable sprint items)
- Acceptance criteria per Story
- Time estimates and labels

Design decision: No Task-tier below Story — deliberately scoped out.
Epics contain Stories directly, which is the most common Jira pattern.
"""

import json
import logging
from src.services.llm import get_llm
from src.prompts.ticket_generation import TICKET_GENERATION_PROMPT
from src.models.synthesis import GeneratedTickets, JiraStory, GeneratedPRD

logger = logging.getLogger(__name__)


from src.pipeline.stage3_synthesis.rubric_agent import evaluate_stories_rubric_batch, evaluate_story_rubric


def generate_tickets(prd: GeneratedPRD, hld_text: str = None,
                     evidence: list[tuple[int, str]] | None = None) -> GeneratedTickets:
    """
    Generate Jira tickets (Epic + Stories) from a PRD.
    
    Args:
        prd: The generated PRD for this feature
        hld_text: Optional Project Context (HLD text). If present, story points are computed.
                  If missing, story point estimation is SKIPPED entirely.
    
    Returns:
        GeneratedTickets with epic and 3-5 stories
    """
    logger.info(f"  Generating tickets for: {prd.cluster_theme}")
    
    # Create a concise PRD summary for the prompt (avoid token waste)
    from src.services.guardrails import neutralize_untrusted_text as _nt

    # The PRD text was written by an LLM from untrusted feedback: neutralize it (second-order injection)
    prd_summary = f"""Problem: {_nt(prd.problem_statement, 900)}
Goals: {_nt(prd.goals, 900)}
Solution: {_nt(prd.proposed_solution, 700)}"""

    llm = get_llm(json_mode=True, temperature=0.3)

    evidence = list(evidence or [])
    allowed_ids = {fid for fid, _ in evidence}
    numbered = "\n".join(f'[F{fid}] "{_nt(text, 300)}"' for fid, text in evidence) or "(no feedback rows available)"

    def _valid_ids(raw) -> list[int]:
        """Keep only ids that really exist in the evidence list (the model must not invent sources)."""
        out: list[int] = []
        for v in raw if isinstance(raw, list) else []:
            try:
                n = int(str(v).lstrip("Ff"))
            except (TypeError, ValueError):
                continue
            if n in allowed_ids and n not in out:
                out.append(n)
        return out

    prompt = TICKET_GENERATION_PROMPT.format(
        numbered_feedback=numbered,
        theme_name=_nt(prd.cluster_theme, 200),
        priority_score=prd.priority_score,
        prd_summary=prd_summary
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
                logger.warning(f"  ⚠️ Rate limit hit. Retrying tickets in {wait_sec}s (attempt {attempt+1}/4)...")
                time.sleep(wait_sec)
            elif attempt < 3:
                logger.warning(f"  ⚠️ Ticket LLM attempt {attempt+1} failed ({err_msg[:100]}). Retrying without strict JSON mode...")
                llm = get_llm(json_mode=False, temperature=0.1)
                time.sleep(1)
            else:
                logger.error(f"  ❌ All LLM invoke attempts failed for tickets '{prd.cluster_theme}': {e}")
                content = ""

    try:
        data = {}
        if content:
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

            from src.services.llm import _repair_json_string
            repaired = _repair_json_string(cleaned)
            if repaired:
                data = json.loads(repaired)
            else:
                data = json.loads(cleaned)
        
        # Build JiraStory objects from the parsed data (each validated by the Pydantic model; LLM05)
        stories = []
        for story_data in (data.get("stories") or [])[:8]:
            if not isinstance(story_data, dict):
                continue
            try:
                ac = story_data.get("acceptance_criteria", [])
                story = JiraStory(
                    summary=str(story_data.get("summary") or "Untitled Story")[:250],
                    user_story=str(story_data.get("user_story") or "")[:400],
                    acceptance_criteria=[str(a) for a in ac] if isinstance(ac, list) else [str(ac)],
                    labels=[str(l) for l in story_data.get("labels", [])] if isinstance(story_data.get("labels"), list) else [],
                    dependency_notes=str(story_data.get("dependency_notes") or ""),
                    source_feedback_ids=_valid_ids(story_data.get("source_ids"))
                )
                stories.append(story)
            except Exception as se:
                logger.warning(f"  Dropped malformed story for '{prd.cluster_theme}': {se}")

        if not stories:
            raise ValueError("LLM returned no usable user stories")
            
        # Quality gate: lint every story (role/means/end, one capability, no vague words, Given/When/Then criteria) and
        # rewrite the failing ones in one batched call. A rewrite is kept only if it strictly reduces the failures.
        from src.pipeline.stage3_synthesis.story_lint import repair_stories
        fixed_n = repair_stories(stories)
        if fixed_n:
            logger.info(f"  Story lint: improved {fixed_n}/{len(stories)} stories for '{prd.cluster_theme}'")

        # ── CONTINGENCY RULE & BATCH OPTIMIZATION ───────────────
        # Evaluate complexity for ALL stories in 1 batched LLM call per feature!
        if hld_text and hld_text.strip():
            evaluate_stories_rubric_batch(stories, hld_text)
        else:
            for story in stories:
                story.story_points = None
                story.derived_days = None
                story.time_estimate = None
        
        tickets = GeneratedTickets(
            cluster_id=prd.cluster_id,
            prd_id=prd.id,
            epic_summary=data.get("epic_summary", prd.cluster_theme),
            epic_description=data.get("epic_description", prd.problem_statement[:200]),
            epic_priority=data.get("epic_priority", "Medium"),
            epic_labels=data.get("epic_labels", []),
            stories=stories
        )
        # Epic evidence = what the model cited + everything its stories cite; if it cited nothing
        # fall back to the strongest feedback of the theme (clearly "theme-level" evidence).
        epic_ids = _valid_ids(data.get("source_ids"))
        for st in stories:
            for fid in st.source_feedback_ids:
                if fid not in epic_ids:
                    epic_ids.append(fid)
        tickets.source_feedback_ids = epic_ids or [fid for fid, _ in evidence[:5]]
        for st in stories:
            if not st.source_feedback_ids:
                st.source_feedback_ids = list(tickets.source_feedback_ids[:3])
        
        logger.info(f"  ✅ Generated {len(stories)} stories for '{prd.cluster_theme}'")
        return tickets
        
    except Exception as e:
        logger.error(f"  Ticket generation failed for '{prd.cluster_theme}': {e}")
        # Honest placeholder: no invented stories, clearly marked, so nothing misleading reaches Jira.
        return GeneratedTickets(
            cluster_id=prd.cluster_id,
            prd_id=prd.id,
            epic_summary=f"[PLACEHOLDER] {prd.cluster_theme}"[:250],
            epic_description=("AUTO-GENERATED PLACEHOLDER: the AI could not draft user stories for this theme. "
                              "Write the stories manually or re-run the pipeline before publishing."),
            source_feedback_ids=[fid for fid, _ in evidence[:5]],
            stories=[]
        )
