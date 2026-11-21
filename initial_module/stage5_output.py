# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# STAGE 5: OUTPUT                                                    (LangGraph node "stage5_output")
#
# WHAT:
#   1. PUBLISH   only APPROVED themes: their epic and stories are written as the payload a
#                tracker like Jira would receive (5_published_to_tracker.json). This mini version
#                does NOT call Jira; the full AgentoPM sends the same payload with real credentials.
#   2. REMEMBER  every decision (approved, rejected with reason, deferred) is saved to the
#                Precedent Engine's memory, so the next run can warn about repeats.
#   3. SUMMARY   run_summary.json lists what happened in every stage.
# WHY:  Rejected or deferred work is never published, but it is never forgotten either.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import json
from pathlib import Path

import precedent_engine


def run(state: dict) -> dict:
    out = Path(state["out_dir"])
    decisions = state["decisions"]

    # 1. PUBLISH (simulated): approved themes only
    payload = []
    for p in state["prds"]:
        if decisions[str(p["theme_id"])]["decision"] != "APPROVED":
            continue
        epic = p["epic"]
        payload.append({
            "issue_type": "Epic", "summary": epic["epic"], "labels": ["agentopm", p["theme"]["usage_label"]],
            "description": f"Theme: {p['theme']['name']}. PRD: {p['file']}",
            "stories": [{"issue_type": "Story", "summary": s["title"],
                         "description": f"As a {s['as_a']}, I want {s['i_want']}, so that {s['so_that']}.",
                         "story_points": s["story_points"], "source_feedback": s["source_feedback"]}
                        for s in epic["stories"]],
        })
    (out / "5_published_to_tracker.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # 2. REMEMBER all decisions
    remembered = precedent_engine.record(state["run_id"], state["prds"], decisions)

    # 3. SUMMARY
    summary = {
        "run_id": state["run_id"],
        "stage1": {"feedback_items": len(state["items"]), "quarantined": len(state["quarantined"]),
                   "pii_masked": state["pii_masked"], "usage_features": len(state["usage"])},
        "stage2": {"themes": [{"id": t["id"], "name": t["name"], "priority": t["priority"],
                               "usage_label": t["usage_label"], "confidence": t["ledger"]["tier"]}
                              for t in state["themes"]],
                   "noise": len(state["noise"]), "ahp": state["ahp"]},
        "stage3": [{"theme_id": p["theme_id"], "prd": p["file"], "grounding_ok": p["grounding"]["ok"],
                    "story_points": p["epic"]["total_points"],
                    "precedent_alerts": [a["theme"] for a in p["alerts"] if a["match"]]} for p in state["prds"]],
        "stage4_decisions": decisions,
        "stage5": {"published_epics": len(payload), "decisions_remembered": remembered},
    }
    (out / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return {"published": [e["summary"] for e in payload], "remembered": remembered}
