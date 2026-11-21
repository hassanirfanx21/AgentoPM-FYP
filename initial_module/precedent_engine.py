# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# PRECEDENT ENGINE: the team's memory of past decisions ("institutional memory").
#
# WHAT:
#   record()  after Stage 4, every decision (APPROVED / REJECTED + reason / DEFERRED) is saved to
#             memory/precedents.json together with a vector of the theme's description.
#   search()  when Stage 3 writes a new PRD, it looks for past decisions about the same problem,
#             using TWO GATES:
#               gate 1  meaning: cosine similarity of the descriptions >= 0.65
#               gate 2  root cause: is it the SAME kind of problem? ("export crashes" and
#                       "export is slow" are both about export but need different fixes)
#                       default: ask the AI "same root cause? YES/NO" (llm.py fallback chain);
#                       if no AI answers, or with --offline: same problem type (rule)
#             A theme that passes both gates gets a PRECEDENT ALERT in its PRD, e.g.
#             "REJECTED on 22 Nov: Already fixed in release 4.2".
# WHY:  Teams keep re-discussing the same request. The alert puts the old decision and its
#       reason in front of the PM before they decide again. Same design as the full AgentoPM
#       (src/services/precedent_store.py: threshold 0.65 then an LLM root-cause check).
# ───────────────────────────────────────────────────────────────────────────────────────────────
import json
from datetime import datetime
from pathlib import Path

import llm
from common import cosine, embed

MEMORY_FILE = Path(__file__).parent / "memory" / "precedents.json"
SIMILARITY_THRESHOLD = 0.65


def describe(theme: dict) -> str:
    return f"{theme['name']}: {', '.join(theme['keywords'])}"


def load() -> list[dict]:
    if not MEMORY_FILE.exists():
        return []
    return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))


def forget() -> None:
    if MEMORY_FILE.exists():
        MEMORY_FILE.unlink()


def _same_root_cause(theme: dict, past: dict, use_llm: bool) -> tuple[bool, str]:
    """Gate 2. Returns (same?, how it was decided)."""
    if use_llm:
        answer, who = llm.ask(
            "You compare product problems. Reply YES or NO on the first line, then one short reason.\n"
            f"NEW PROBLEM: {theme['name']} (type: {theme['problem_type']}); examples: "
            + " | ".join(llm.wrap_untrusted(i["text"]) for i in theme["items"][:3])
            + f"\nPAST DECISION about: {past['theme']} (type: {past['problem_type']}), "
            f"decision {past['decision']}, reason: {past['reason']}\n"
            "Do they have the SAME root cause that needs the SAME fix?", max_tokens=80)
        if answer:
            return answer.lstrip("*_ ").upper().startswith("YES"), f"AI ({who})"
    return theme["problem_type"] == past["problem_type"], "rule (same problem type)"


def search(theme: dict, use_llm: bool = True) -> list[dict]:
    """Every past decision that passed gate 1, with gate 2's verdict. 'match' = show an alert."""
    memory = load()
    if not memory:
        return []
    latest = {}                                  # newest decision per theme name
    for m in memory:
        latest[m["theme"].lower()] = m
    query = embed([describe(theme)])[0]

    found = []
    for past in latest.values():
        sim = cosine(query, past["embedding"])
        if sim < SIMILARITY_THRESHOLD:           # gate 1 failed: different topic
            continue
        same, how = _same_root_cause(theme, past, use_llm)
        found.append({"theme": past["theme"], "decision": past["decision"], "reason": past["reason"],
                      "date": past["date"], "run_id": past["run_id"], "similarity": round(sim, 2),
                      "match": same, "gate2": how})
    return sorted(found, key=lambda a: a["similarity"], reverse=True)


def record(run_id: str, prds: list[dict], decisions: dict) -> int:
    """Save this run's decisions. Returns how many were saved."""
    memory = [m for m in load() if m["run_id"] != run_id]   # re-running a run replaces its entries
    today = datetime.now().strftime("%d %b %Y")
    texts, rows = [], []
    for prd in prds:
        d = decisions.get(str(prd["theme_id"]))
        if not d:
            continue
        theme = prd["theme"]
        texts.append(describe(theme))
        rows.append({"theme": theme["name"], "problem_type": theme["problem_type"],
                     "decision": d["decision"], "reason": d["reason"], "run_id": run_id, "date": today})
    if rows:
        for row, vec in zip(rows, embed(texts)):
            row["embedding"] = [round(float(x), 5) for x in vec]
        memory.extend(rows)
        MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        MEMORY_FILE.write_text(json.dumps(memory, indent=1), encoding="utf-8")
    return len(rows)
