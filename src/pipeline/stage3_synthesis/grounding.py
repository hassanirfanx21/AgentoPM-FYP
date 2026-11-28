# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: 'Cite then verify': every PRD bullet must cite which customer quote supports it; one
#       batched AI check removes bullets the quotes do not support.
# WHY: Reduces made-up statements (hallucination) and rewrites the tags as real feedback row ids
#      so the PRD stays traceable.
# WORKS WITH: Called by prd_agent.py; tested by tests/test_grounding.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
grounding.py: "cite, then verify" for the evidence-bearing PRD sections.

The PRD prompt asks the model to end every bullet of problem_statement / goals / user_stories with source tags such as
[#3] or [#2,#7] (the numbers of the customer quotes it was shown). This module then
  1. parses the bullets and their tags,
  2. asks the model, in ONE batched call, whether each bullet is supported by the quotes it cites (or by all quotes when
     it cited none or cited a quote that does not exist),
  3. drops the unsupported bullets (never leaves a section empty: if everything fails the original is kept and flagged),
  4. rewrites the tags as real feedback-row ids ([F18]) so the PRD stays traceable to the feedback.
It is fail-open on infrastructure errors (an LLM outage must not erase a PRD) but reports `checked=False` so callers
and logs can see that the check did not run.
"""
import json
import logging
import re
from typing import Callable, Optional

logger = logging.getLogger(__name__)

SECTIONS = ("problem_statement", "goals", "user_stories")
_TAG = re.compile(r"\[\s*#?\s*(\d+(?:\s*,\s*#?\s*\d+)*)\s*\]")
_BULLET_START = re.compile(r"^\s*(?:[•\-\*]|\d+[\.\)])\s+")


def split_bullets(text: str) -> list[str]:
    """Split a section into bullets; prose without bullets counts as one bullet per non-empty line."""
    if not isinstance(text, str):
        return []
    out: list[str] = []
    for line in text.replace("\r", "").split("\n"):
        if not line.strip():
            continue
        if _BULLET_START.match(line) or not out:
            out.append(_BULLET_START.sub("", line).strip())
        else:                                   # continuation of the previous bullet
            out[-1] += " " + line.strip()
    return out


def cited_indices(bullet: str, n_evidence: int) -> list[int]:
    """1-based evidence numbers cited in a bullet that actually exist (the model must not invent sources)."""
    found: list[int] = []
    for m in _TAG.finditer(bullet):
        for num in re.findall(r"\d+", m.group(1)):
            i = int(num)
            if 1 <= i <= n_evidence and i not in found:
                found.append(i)
    return found


def strip_tags(bullet: str) -> str:
    return re.sub(r"\s{2,}", " ", _TAG.sub("", bullet)).strip()


def _verify_with_llm(items: list[dict]) -> Optional[list[bool]]:
    """One batched call. items: [{"kind", "claim", "quotes": [str]}]. Returns a bool per item or None on failure."""
    from src.services.guardrails import extract_json_object, neutralize_untrusted_text as _nt
    from src.services.llm import get_llm

    blocks = []
    for i, it in enumerate(items, 1):
        quotes = "\n".join(f'    - "{_nt(q, 300)}"' for q in it["quotes"])
        rule = ("is the factual statement directly supported by the quotes?" if it["kind"] == "problem_statement"
                else "is this goal / story clearly motivated by a problem the quotes actually report?")
        blocks.append(f'{i}. [{it["kind"]}] "{_nt(it["claim"], 400)}"\n   Question: {rule}\n   Quotes:\n{quotes}')
    prompt = (
        "You are a strict fact checker for a product document. For each numbered item decide whether the quotes support "
        "it. A statement that adds facts, consequences (churn, revenue), devices, versions or numbers that the quotes do "
        "not contain is NOT supported.\n\n" + "\n\n".join(blocks) +
        '\n\nReturn ONLY JSON: {"supported": [true|false, ...]} with exactly one entry per item, in order.')
    try:
        resp = get_llm(json_mode=True, temperature=0.0).invoke(prompt)
        data = extract_json_object(resp.content or "") or json.loads(resp.content)
        flags = data.get("supported") if isinstance(data, dict) else None
        if not isinstance(flags, list):
            return None
        flags = [f is True for f in flags][:len(items)]
        return flags + [False] * (len(items) - len(flags))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  Grounding check unavailable ({type(e).__name__}): {str(e)[:100]}")
        return None


def ground_sections(data: dict, evidence: list[str], feedback_ids: Optional[list[Optional[int]]] = None,
                    verifier: Callable[[list[dict]], Optional[list[bool]]] = _verify_with_llm) -> dict:
    """
    Mutates `data` (problem_statement / goals / user_stories) and returns a report:
      {"checked": bool, "kept": n, "dropped": n, "uncited": n, "invalid_tags": n}
    `evidence` is the numbered quote list shown to the model (index 1 = evidence[0]); `feedback_ids[i]` is the
    feedback row id of evidence[i] (None when unknown).
    """
    feedback_ids = feedback_ids or [None] * len(evidence)
    parsed: dict[str, list[dict]] = {}
    items: list[dict] = []
    report = {"checked": False, "kept": 0, "dropped": 0, "uncited": 0, "invalid_tags": 0}

    for sec in SECTIONS:
        bullets = split_bullets(data.get(sec) or "")
        parsed[sec] = []
        for b in bullets:
            idx = cited_indices(b, len(evidence))
            raw_tags = _TAG.findall(b)
            if not idx:
                report["uncited"] += 1
            if raw_tags and not idx:
                report["invalid_tags"] += 1
            entry = {"sec": sec, "text": strip_tags(b), "idx": idx, "keep": True}
            parsed[sec].append(entry)
            quotes = [evidence[i - 1] for i in idx] or list(evidence)
            items.append({"kind": sec, "claim": entry["text"], "quotes": quotes, "entry": entry})

    flags = verifier([{k: v for k, v in it.items() if k != "entry"} for it in items]) if items else []
    if flags is not None and items:
        report["checked"] = True
        for it, ok in zip(items, flags):
            it["entry"]["keep"] = bool(ok)

    for sec in SECTIONS:
        entries = parsed[sec]
        if not entries:
            continue
        kept = [e for e in entries if e["keep"]]
        if not kept:                              # never erase a whole section: keep the first bullet and flag it
            kept = entries[:1]
            logger.warning(f"  Grounding: every {sec} bullet failed the check; keeping the first one")
        report["kept"] += len(kept)
        report["dropped"] += len(entries) - len(kept)
        lines = []
        for e in kept:
            tags = "".join(f" [F{feedback_ids[i - 1]}]" for i in e["idx"] if feedback_ids[i - 1] is not None)
            lines.append(f"• {e['text']}{tags}")
        data[sec] = "\n".join(lines)
    return report
