# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# STAGE 4: HUMAN REVIEW GATE                                         (LangGraph node "stage4_review")
#
# WHAT: The graph STOPS here and waits for the product manager.
#       interrupt(...) is LangGraph's pause button: it saves the whole state (checkpointer) and
#       hands the list of PRDs to main.py, which asks you in the terminal:
#           a = approve    r = reject (a reason is required)    d = defer
#       main.py then resumes the graph with Command(resume=<your decisions>), and this node
#       continues from the interrupt line with those decisions.
# WHY:  Nothing reaches the team's tracker without a human yes ("human in the loop").
#       FAIL-CLOSED: a theme with no valid decision is treated as DEFERRED, never as approved, and a
#       rejection without a reason is not accepted (the reason is what the Precedent Engine remembers).
# ───────────────────────────────────────────────────────────────────────────────────────────────
from langgraph.types import interrupt

VALID = {"APPROVED", "REJECTED", "DEFERRED"}


def run(state: dict) -> dict:
    to_review = [{"theme_id": p["theme_id"], "name": p["theme"]["name"], "priority": p["theme"]["priority"],
                  "alerts": [a for a in p["alerts"] if a["match"]]} for p in state["prds"]]

    answers = interrupt({"to_review": to_review})          # <- the graph pauses here

    decisions = {}
    for item in to_review:
        key = str(item["theme_id"])
        given = answers.get(key) or {}
        decision = str(given.get("decision", "")).upper()
        reason = str(given.get("reason", "")).strip()
        if decision not in VALID:
            decision, reason = "DEFERRED", "No decision given (fail-closed)"
        if decision == "REJECTED" and not reason:
            decision, reason = "DEFERRED", "Rejected without a reason, so kept as deferred (fail-closed)"
        decisions[key] = {"decision": decision, "reason": reason or f"{decision.title()} in Stage 4 review"}
    return {"decisions": decisions}
