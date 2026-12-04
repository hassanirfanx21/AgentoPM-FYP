# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: RAGAS-style faithfulness: a judge model extracts factual claims from a PRD and checks each
#       against the reviews.
# WHY: This is the C3 score: how much of what the PRD says is actually supported by customers.
# WORKS WITH: Used by c3_prd/run.py; judge model is deliberately a different family from the
#             generator.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
RAGAS-style faithfulness, scored on the right unit for each kind of PRD text.

FACTS (primary C3 metric): the Problem Statement states what customers experienced. A judge extracts its atomic FACTUAL
claims and checks each against ALL the group's reviews. Faithfulness = supported / total claims (RAGAS definition).

MOTIVATION (secondary): Goals and User Stories are proposals ("Customers can ...", "As a shopper, I want ..."), not facts, so
they cannot be "true" or "false" against reviews. Scoring them as facts penalised any system that writes goals as desired
states (the judge read "Customers can navigate without confusion" as a claim about the present). They are scored on a
different question: is this goal / story motivated by a problem the reviews actually report? Reported separately, applied
identically to AgentoPM and to the baseline.

Judge = a different model family, temperature 0, cached. Empty output scores 0 (an empty PRD is not faithful).
"""
import re

from evaluation.common import llm

_TAGS = re.compile(r"\s*\[(?:F\d+|#\d+(?:\s*,\s*#?\d+)*)\]")


def clean(text: str) -> str:
    """Remove source tags like [F18] / [#3] so they are not mistaken for content."""
    return _TAGS.sub("", text or "").strip()


def claims_of(text: str) -> list[str]:
    text = clean(text)
    if not text.strip():
        return []
    p = ("Extract the atomic FACTUAL claims the text makes about what customers experienced or reported, or about "
         "the current state of the product. EXCLUDE requirements, desired behaviours, goals, targets, plans and "
         "anything phrased as 'should', 'will', 'can' or 'as a user I want'. Max 12 claims. "
         'Return JSON {"claims": ["..."]}.\n\nTEXT:\n' + text[:3000])
    d = llm.judge().complete_json(p) or {}
    return [str(c) for c in (d.get("claims") or []) if str(c).strip()][:12]


def _evidence_block(evidence: list[str]) -> str:
    return "\n".join(f"- {e[:400]}" for e in evidence)        # the judge sees EVERY review of the group


class JudgeUnavailable(Exception):
    pass


def _flags(prompt: str, n: int) -> list[bool]:
    d = llm.judge().complete_json(prompt) or {}
    v = d.get("supported") if isinstance(d, dict) else None
    if not isinstance(v, list):
        raise JudgeUnavailable("judge returned no usable verdict")
    v = [x is True for x in v][:n]
    return v + [False] * (n - len(v))


def verify_all(claims: list[str], evidence: list[str]) -> list[bool]:
    """One judge call for ALL claims of a document."""
    numbered = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(claims))
    p = (f"Evidence (customer reviews):\n{_evidence_block(evidence)}\n\nClaims:\n{numbered}\n\nFor each claim say whether the "
         "evidence directly supports it. A claim that adds facts the evidence does not contain is NOT supported. "
         'Return JSON {"supported": [true|false, ...]} with exactly one entry per claim, in order.')
    return _flags(p, len(claims))


def verify_motivation(items: list[str], evidence: list[str]) -> list[bool]:
    """Is each goal / user story motivated by a problem the reviews actually report?"""
    numbered = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(items))
    p = (f"Evidence (customer reviews):\n{_evidence_block(evidence)}\n\nProposed goals / user stories:\n{numbered}\n\n"
         "For each item, is it clearly motivated by a problem that at least one review actually reports? An item about a "
         "problem no review mentions is NOT supported. "
         'Return JSON {"supported": [true|false, ...]} with exactly one entry per item, in order.')
    return _flags(p, len(items))


def _bullets(text: str) -> list[str]:
    from src.pipeline.stage3_synthesis.grounding import split_bullets
    return [clean(b) for b in split_bullets(text or "") if clean(b)]


def score_prd(sections: dict[str, str], evidence: list[str]) -> dict:
    """
    Returns {"facts": (score, n_claims), "motivation": (score, n_items)}. A section that is missing scores 0 with 0 items.
    """
    claims = claims_of(sections.get("Problem Statement", ""))
    try:
        facts = (sum(verify_all(claims, evidence)) / len(claims), len(claims)) if claims else (0.0, 0)
    except JudgeUnavailable:
        facts = (0.0, 0)          # infrastructure failure, not a PRD defect: the runner excludes it for both systems
    items = _bullets(sections.get("Goals", "")) + _bullets(sections.get("User Stories", ""))
    try:
        motiv = (sum(verify_motivation(items, evidence)) / len(items), len(items)) if items else (0.0, 0)
    except JudgeUnavailable:
        motiv = (0.0, 0)
    return {"facts": facts, "motivation": motiv}


def faithfulness(sections: dict[str, str], evidence: list[str]) -> tuple[float, int]:
    """Primary C3 number: factual faithfulness of the Problem Statement. (score in [0,1], n_claims)."""
    return score_prd(sections, evidence)["facts"]


# ---- v1 PRIMARY metric, identical to the first evaluation (20 Nov 2026): claims from ALL scored sections (same extraction
# prompt as claims_of), and the judge sees only the first 30 reviews cut to 220 characters. Kept as the primary ruler so that
# before/after numbers are comparable; the Problem-Statement-only metric above is reported as secondary.
def _verify_v1(claims: list[str], evidence: list[str]) -> list[bool]:
    ev = "\n".join(f"- {e[:220]}" for e in evidence[:30])
    numbered = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(claims))
    p = (f"Evidence (customer reviews):\n{ev}\n\nClaims:\n{numbered}\n\nFor each claim say whether the evidence "
         "directly supports it. A claim that adds facts the evidence does not contain is NOT supported. "
         'Return JSON {"supported": [true|false, ...]} with exactly one entry per claim, in order.')
    return _flags(p, len(claims))


def faithfulness_v1(sections: dict[str, str], evidence: list[str]) -> tuple[float, int]:
    """(score, n_claims). No claims -> (0.0, 0); the runner excludes such groups for BOTH systems (a failed generation is not a score).
    A judge outage returns (0.0, 0) too, for the same reason."""
    claims = [c for t in sections.values() for c in claims_of(t)]
    if not claims:
        return 0.0, 0
    try:
        return sum(_verify_v1(claims, evidence)) / len(claims), len(claims)
    except JudgeUnavailable:
        return 0.0, 0
