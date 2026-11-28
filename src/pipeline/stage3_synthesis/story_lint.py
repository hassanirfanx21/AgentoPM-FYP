# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Quality checks for user stories (well-formed, atomic, minimal, unambiguous, testable) plus
#       one batched repair call.
# WHY: Catches vague or oversized stories automatically. A repair is only kept if it strictly
#      improves the story.
# WORKS WITH: Called by ticket_agent.py; the same five criteria are what evaluation C4 scores;
#             tested by tests/test_story_lint.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
story_lint.py: deterministic quality checks for generated user stories (AQUSA-style, after the Quality User Story
framework of Lucassen et al.) plus ONE batched repair call for the stories that fail.

Checks (the codes are also the criteria the evaluation scores):
  well_formed  "As a <role>, I want <means>, so that <end>"
  atomic       one capability: no two actions joined by and/;/plus in the means clause
  minimal      one short sentence: no parentheses, e.g./i.e., or solution detail dumped into the story
  unambiguous  none of the vague words that cannot be tested ("fast", "easy", "better", "etc." ...)
  testable     at least two acceptance criteria, each in Given / When / Then form

A repair is accepted only if it strictly reduces the number of failed checks, so it can never make a story worse.
"""
import json
import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

CHECKS = ("well_formed", "atomic", "minimal", "unambiguous", "testable")

_FORM = re.compile(r"^\s*as\s+(?:an?|the)\s+(?P<role>.+?),?\s+i\s+(?:want|need|can)\s+(?P<means>.+?),?\s+so\s+that\s+(?P<end>.+?)\.?\s*$",
                   re.I | re.S)
_VERBS = (r"be able to|see|get|receive|have|view|edit|create|update|delete|download|upload|export|import|pay|track|filter|"
          r"search|sort|share|know|choose|select|set|manage|cancel|add|remove|compare|save|retry|find|use|change")
_SECOND_ACTION = re.compile(rf"(?:\band\b|\bplus\b|\bas well as\b|;)\s+(?:also\s+)?(?:to\s+)?(?:{_VERBS})\b", re.I)
_VAGUE = re.compile(
    r"\b(fast(?:er)?|quick(?:ly|er)?|easy|easily|easier|better|improv(?:e|ed|es|ing)|user[- ]friendly|intuitive(?:ly)?|"
    r"seamless(?:ly)?|smooth(?:ly)?|efficient(?:ly)?|proper(?:ly)?|appropriate(?:ly)?|robust|simple|simply|flexible|"
    r"modern|state[- ]of[- ]the[- ]art|as needed|and so on|etc\.?|reliabl[ey]|responsive(?:ly)?)\b", re.I)
_GWT = re.compile(r"\bgiven\b.+\bwhen\b.+\bthen\b", re.I | re.S)


def lint_story(user_story: str, acceptance_criteria: list[str]) -> list[str]:
    """Return the failed check codes (empty list = clean)."""
    fails: list[str] = []
    story = (user_story or "").strip()
    m = _FORM.match(story)
    if not m:
        fails.append("well_formed")
        means = story
    else:
        means = m.group("means")
    if _SECOND_ACTION.search(means):
        fails.append("atomic")
    if len(story.split()) > 40 or re.search(r"\(|\be\.g\.|\bi\.e\.", story):
        fails.append("minimal")
    if _VAGUE.search(story):
        fails.append("unambiguous")
    ac = [a for a in (acceptance_criteria or []) if str(a).strip()]
    if len(ac) < 2 or not all(_GWT.search(str(a)) for a in ac):
        fails.append("testable")
    return fails


_FIXES = {
    "well_formed": 'must read exactly "As a <specific role>, I want <one capability>, so that <benefit>."',
    "atomic": "must describe ONE capability: split any second action off (it can become its own story)",
    "minimal": "must be one short sentence (max 30 words) with no parentheses, examples or implementation detail",
    "unambiguous": "must not use vague words (fast, easy, better, improved, seamless, smooth, properly, etc.): name the observable behaviour",
    "testable": "needs at least two acceptance criteria, each written Given <context> When <action> Then <observable result>",
}


def repair_stories(stories: list, evidence_hint: str = "", llm=None) -> int:
    """
    Rewrite the failing stories in ONE call. `stories` are JiraStory objects (mutated in place). Returns the number of
    stories actually improved. Any failure leaves the originals untouched.
    """
    todo = []
    for i, s in enumerate(stories):
        f = lint_story(s.user_story, s.acceptance_criteria)
        if f:
            todo.append((i, s, f))
    if not todo:
        return 0
    from src.services.guardrails import extract_json_object, neutralize_untrusted_text as _nt
    if llm is None:
        from src.services.llm import get_llm
        llm = get_llm(json_mode=True, temperature=0.1)
    blocks = []
    for n, (_, s, f) in enumerate(todo, 1):
        rules = "; ".join(f"{c}: {_FIXES[c]}" for c in f)
        blocks.append(f'{n}. summary: "{_nt(s.summary, 200)}"\n   current story: "{_nt(s.user_story, 300)}"\n'
                      f'   current acceptance criteria: {json.dumps([str(a)[:200] for a in s.acceptance_criteria])}\n   fix: {rules}')
    prompt = ("Rewrite the following Jira user stories so they pass the listed quality checks. Keep the same intent and do "
              "not add features. Do not invent facts.\n\n" + "\n\n".join(blocks) +
              '\n\nReturn ONLY JSON: {"stories": [{"user_story": "...", "acceptance_criteria": ["Given ... When ... Then ..."]}]} '
              "with exactly one object per item, in order.")
    try:
        data = extract_json_object(llm.invoke(prompt).content or "")
        fixed = data.get("stories") if isinstance(data, dict) else None
        if not isinstance(fixed, list):
            return 0
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  Story repair unavailable ({type(e).__name__}): {str(e)[:100]}")
        return 0
    improved = 0
    for (i, s, before), new in zip(todo, fixed):
        if not isinstance(new, dict):
            continue
        us = str(new.get("user_story") or "").strip()[:400]
        ac = new.get("acceptance_criteria")
        ac = [str(a) for a in ac] if isinstance(ac, list) and ac else list(s.acceptance_criteria)
        after = lint_story(us or s.user_story, ac)
        if us and len(after) < len(before):        # accept only a strict improvement
            s.user_story, s.acceptance_criteria = us, ac
            improved += 1
    return improved
