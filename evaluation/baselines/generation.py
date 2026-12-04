# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The competitors for C3-C5: one-prompt PRD, plain LLM stories, LLM story points without the
#       rubric. Same model as AgentoPM.
# WHY: Isolates what the workflow adds, because the model is identical.
# WORKS WITH: Used by components c3, c4, c5.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Generation baselines. SAME generator model as AgentoPM; they differ only in workflow (no retrieval,
no evidence grounding rules, no rubric)."""
import random

from evaluation.common import llm


def _reviews(texts):
    return "\n".join(f'- "{t[:300]}"' for t in texts)


def single_prompt_prd(theme: str, texts: list[str], rep: int = 0) -> dict[str, str]:
    """One plain prompt: reviews -> PRD sections + user stories. No quote grounding, no ledger."""
    p = (f"You are a product manager. Using these customer reviews about '{theme}', write a short PRD.\n"
         f"{_reviews(texts)}\n\nReturn JSON with keys: problem_statement (string), goals (string), "
         f"user_stories (list of 3-5 strings)." + (f" (sample {rep})" if rep else ""))
    d = llm.generator(json_mode=True).complete_json(p) or {}
    stories = d.get("user_stories") or []
    return {"Problem Statement": str(d.get("problem_statement", "")), "Goals": str(d.get("goals", "")),
            "User Stories": "\n".join(f"- {s}" for s in stories if isinstance(s, str))}


def plain_llm_stories(theme: str, texts: list[str]) -> list[dict]:
    p = (f"Write 3-5 Jira user stories for this customer feedback about '{theme}'.\n{_reviews(texts)}\n\n"
         f'Return JSON: {{"stories":[{{"summary":"...","user_story":"...","acceptance_criteria":["..."]}}]}}')
    d = llm.generator(json_mode=True).complete_json(p) or {}
    return [s for s in (d.get("stories") or []) if isinstance(s, dict)]


def llm_points_no_rubric(story: dict) -> int | None:
    p = (f"Estimate story points (Fibonacci: 1,2,3,5,8,13,21) for this story.\nSummary: {story.get('summary','')}\n"
         f"Story: {story.get('user_story','')}\nAcceptance criteria: {story.get('acceptance_criteria','')}\n"
         f'Return JSON: {{"points": <number>}}')
    d = llm.generator(json_mode=True).complete_json(p) or {}
    try:
        return int(d.get("points"))
    except (TypeError, ValueError):
        return None


def random_points(n: int, fib, seed: int) -> list[int]:
    rng = random.Random(seed)
    return [rng.choice(fib) for _ in range(n)]


def llm_points_no_rubric_batch(items: list[dict]) -> list[int | None]:
    """Same generator model asked directly for Fibonacci points for several issues at once (no rubric)."""
    nl = chr(10)
    blocks = nl.join(f"{i + 1}. {it['title']}{nl}   {it.get('description', '')[:400]}" for i, it in enumerate(items))
    p = ("Estimate story points for each issue using ONLY the Fibonacci values 1,2,3,5,8,13,21." + nl + nl + blocks + nl + nl
         + 'Return JSON: {"points": [<number>, ...]} with exactly one entry per issue, in order.')
    d = llm.generator(json_mode=True).complete_json(p) or {}
    raw = d.get("points") if isinstance(d, dict) else None
    out: list[int | None] = []
    for i in range(len(items)):
        try:
            out.append(int(raw[i]))
        except (TypeError, ValueError, IndexError):
            out.append(None)
    return out
