# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Estimates story points: the AI rates four factors (AC complexity, unknowns, dependencies,
#       unfamiliar tech) from 1-3 against the uploaded architecture doc, and the sum is converted
#       to Fibonacci points.
# WHY: Gives estimates a visible, repeatable reason instead of a single guessed number. With no
#      architecture doc it says 'not estimated' rather than invent a number.
# WORKS WITH: Called by ticket_agent.py; conversion in models/synthesis.py; scored by evaluation
#             C5.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
rubric_agent.py — Grounded Story Point Rubric Scoring Agent

Evaluates a generated JiraStory against the uploaded Project Context (HLD Document)
to score 4 objective sub-factors (1-3 scale):
- ac_complexity: Acceptance criteria edge cases (1-3)
- technical_unknowns: Architectural ambiguity (1-3)
- system_dependencies: Number of system modules touched according to HLD (1-3)
- unfamiliar_tech: Tech stack familiarity according to HLD (1-3)

Calls story.compute_rubric() to compute Fibonacci story points (1, 2, 3, 5, 8).
"""

import json
from src.services.guardrails import neutralize_untrusted_text as _nt
import logging
from src.services.llm import get_llm
from src.models.synthesis import JiraStory

logger = logging.getLogger(__name__)


def _rating(v) -> int:
    """Ratings must be integers 1-3; anything else is clamped."""
    try:
        return min(3, max(1, int(v)))
    except (TypeError, ValueError):
        return 1


def _clear_estimate(story: JiraStory, why: str) -> None:
    """No trustworthy rating -> NO estimate (never a silent default of 1 point)."""
    story.story_points = None
    story.derived_days = None
    story.time_estimate = None
    story.rubric_reasoning = why

RUBRIC_SCORING_PROMPT = """You are a Lead Software Architect scoring story complexity against a High-Level Design (HLD) document.

[ROLE & OBJECTIVE]
Score the 4 complexity sub-factors for a Jira story by comparing it against the HLD modules and tech stack below.

[HLD PROJECT CONTEXT]
<hld_context>
{hld_text}
</hld_context>

[JIRA STORY]
Title: {story_summary}
Acceptance Criteria:
{ac_text}

[SCORING SCALE — Rate EACH factor 1 to 3]
1. ac_complexity:       1 = Simple pass/fail validation;  2 = 2-4 conditional paths;  3 = Complex state machine / error recovery
2. technical_unknowns:  1 = Well-understood standard pattern; 2 = Moderate refactoring risk; 3 = Research/spike required or high uncertainty
3. system_dependencies: 1 = Touches 1 isolated module in HLD; 2 = Touches 2 HLD modules; 3 = Touches 3+ HLD modules or shared DBs
4. unfamiliar_tech:     1 = Fully covered by current HLD stack; 2 = Requires a new library/extension; 3 = Entirely new or unproven tech

[CALIBRATION EXAMPLES — use these as reference anchors]

Example → 1 point (Sum = 4, trivial):
  Story: "Add tooltip description text to the Export PDF button"
  → ac_complexity=1, technical_unknowns=1, system_dependencies=1, unfamiliar_tech=1

Example → 3 points (Sum = 8, medium):
  Story: "Build date-range filter component with start/end validation and preset options"
  → ac_complexity=2, technical_unknowns=1, system_dependencies=2, unfamiliar_tech=1

Example → 8 points (Sum = 12, very complex):
  Story: "Provision async job queue (RabbitMQ/SQS), build retry worker with dead-letter queue, store outputs in S3, integrate with 3 backend services"
  → ac_complexity=3, technical_unknowns=3, system_dependencies=3, unfamiliar_tech=2

[OWASP LLM09 — HALLUCINATION BOUNDARY]
Only reference modules and technologies that are EXPLICITLY listed in the HLD context above.
Do NOT invent dependencies or assume unknown systems exist.

[EXECUTION INSTRUCTIONS]
Return ONLY valid JSON:
{{
  "ac_complexity": 2,
  "technical_unknowns": 1,
  "system_dependencies": 2,
  "unfamiliar_tech": 1,
  "reasoning": "1-sentence justification citing the specific HLD modules touched."
}}
"""

BATCH_RUBRIC_SCORING_PROMPT = """You are a Lead Software Architect scoring story complexity against a High-Level Design (HLD) document.

[ROLE & OBJECTIVE]
Score the 4 complexity sub-factors for ALL Jira stories listed below by comparing each against the HLD modules and tech stack.

[HLD PROJECT CONTEXT]
<hld_context>
{hld_text}
</hld_context>

[JIRA STORIES TO SCORE]
{stories_text}

[SCORING SCALE — Rate EACH factor 1 to 3]
1. ac_complexity:       1 = Simple pass/fail validation;  2 = 2-4 conditional paths;  3 = Complex state machine / error recovery
2. technical_unknowns:  1 = Well-understood standard pattern; 2 = Moderate refactoring risk; 3 = Research/spike required or high uncertainty
3. system_dependencies: 1 = Touches 1 isolated module in HLD; 2 = Touches 2 HLD modules; 3 = Touches 3+ HLD modules or shared DBs
4. unfamiliar_tech:     1 = Fully covered by current HLD stack; 2 = Requires a new library/extension; 3 = Entirely new or unproven tech

[CALIBRATION EXAMPLES — use these as reference anchors]
Example 1 (Sum = 4, 1 pt): Tooltip/label text change → ac_complexity=1, technical_unknowns=1, system_dependencies=1, unfamiliar_tech=1
Example 2 (Sum = 8, 3 pts): Filter component with validation → ac_complexity=2, technical_unknowns=1, system_dependencies=2, unfamiliar_tech=1
Example 3 (Sum = 12, 8 pts): Async queue worker + S3 + 3 backend services → ac_complexity=3, technical_unknowns=3, system_dependencies=3, unfamiliar_tech=2

[OWASP LLM09 — HALLUCINATION BOUNDARY]
Only reference modules and technologies that are EXPLICITLY listed in the HLD context above. Do NOT invent dependencies or assume unknown systems exist.

[EXECUTION INSTRUCTIONS]
Return ONLY valid JSON containing an array "scores" with one object per story matching the order of stories provided:
{{
  "scores": [
    {{
      "story_index": 1,
      "ac_complexity": 2,
      "technical_unknowns": 1,
      "system_dependencies": 2,
      "unfamiliar_tech": 1,
      "reasoning": "1-sentence justification citing the specific HLD modules touched."
    }}
  ]
}}
"""

def evaluate_stories_rubric_batch(stories: list[JiraStory], hld_text: str) -> list[JiraStory]:
    """
    Evaluate story complexity for ALL stories in a feature/Epic using 1 batched LLM call.
    
    Args:
        stories: List of JiraStory objects under the same feature
        hld_text: High-Level Design document text
        
    Returns:
        Updated list of JiraStory objects with story_points, derived_days, and time_estimate populated.
        
    Cost: 1 LLM call per feature/Epic (instead of 1 call per story).
    """
    if not stories:
        return stories
        
    if not hld_text or not hld_text.strip():
        logger.info(f"    No HLD context provided — skipping story points for {len(stories)} stories")
        for s in stories:
            s.story_points = None
            s.derived_days = None
            s.time_estimate = None
        return stories

    formatted_stories = []
    for idx, story in enumerate(stories, 1):
        ac_str = "\n".join(f"  - {ac}" for ac in story.acceptance_criteria)
        formatted_stories.append(
            f"Story #{idx}: {story.summary}\n"
            f"Acceptance Criteria:\n{ac_str}\n"
        )
    stories_text = "\n".join(formatted_stories)
    
    llm = get_llm(json_mode=True, temperature=0.1)
    prompt = BATCH_RUBRIC_SCORING_PROMPT.format(
        hld_text=_nt(hld_text, 5000),
        stories_text=stories_text
    )
    
    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
            
        data = json.loads(content)
        scores_list = data.get("scores", [])
        
        for idx, story in enumerate(stories):
            match_score = scores_list[idx] if idx < len(scores_list) else None
            
            if not match_score:
                _clear_estimate(story, "The AI returned no rating for this story, so it is not estimated.")
                continue
            story.ac_complexity = _rating(match_score.get("ac_complexity"))
            story.technical_unknowns = _rating(match_score.get("technical_unknowns"))
            story.system_dependencies = _rating(match_score.get("system_dependencies"))
            story.unfamiliar_tech = _rating(match_score.get("unfamiliar_tech"))
            story.rubric_reasoning = str(match_score.get("reasoning") or "")[:300]
            story.compute_rubric()
            logger.info(f"    🎯 [Batched Rubric] '{story.summary}' -> {story.story_points} pts (Rubric: {story.ac_complexity}+{story.technical_unknowns}+{story.system_dependencies}+{story.unfamiliar_tech})")

        return stories

    except Exception as e:
        logger.error(f"    ❌ Batched Rubric evaluation failed: {e}. Falling back to per-story evaluation.")
        for story in stories:
            evaluate_story_rubric(story, hld_text)
        return stories


def evaluate_story_rubric(story: JiraStory, hld_text: str) -> JiraStory:
    """
    Fallback: Evaluate story complexity individually for a single JiraStory using HLD project context.
    """
    if not hld_text or not hld_text.strip():
        logger.info(f"    No HLD context provided — skipping story points for '{story.summary}'")
        story.story_points = None
        story.derived_days = None
        story.time_estimate = None
        return story
        
    ac_text = "\n".join(f"- {ac}" for ac in story.acceptance_criteria)
    
    llm = get_llm(json_mode=True, temperature=0.1)
    prompt = RUBRIC_SCORING_PROMPT.format(
        hld_text=_nt(hld_text, 5000),
        story_summary=_nt(story.summary, 250),
        ac_text=ac_text
    )
    
    try:
        response = llm.invoke(prompt)
        content = response.content.strip()
        
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
            
        data = json.loads(content)
        story.ac_complexity = _rating(data.get("ac_complexity"))
        story.technical_unknowns = _rating(data.get("technical_unknowns"))
        story.system_dependencies = _rating(data.get("system_dependencies"))
        story.unfamiliar_tech = _rating(data.get("unfamiliar_tech"))
        story.rubric_reasoning = str(data.get("reasoning") or "")[:300]
        story.compute_rubric()
        logger.info(f"    🎯 Evaluated '{story.summary}' -> {story.story_points} pts (Rubric: {story.ac_complexity}+{story.technical_unknowns}+{story.system_dependencies}+{story.unfamiliar_tech})")
        return story
        
    except Exception as e:
        logger.error(f"    ❌ Rubric evaluation failed for '{story.summary}': {e}")
        _clear_estimate(story, "The estimate could not be computed (AI unavailable), so this story is not estimated.")
        return story
