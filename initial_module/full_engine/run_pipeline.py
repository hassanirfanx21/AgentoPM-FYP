# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The whole AgentoPM pipeline in the terminal. You pass feedback, usage and architecture
#       files by path; it runs the REAL LangGraph graph (Stages 1-3), pauses for your decision in
#       the terminal (Stage 4), then runs Stage 5 and writes every deliverable to a folder.
# WHY: The fastest honest way to show the engine working end to end: same code as the web app,
#      without the browser, accounts or cloud services. Run it twice on the same workspace and the
#      second run shows the Precedent Engine recalling your first decisions.
# WORKS WITH: src/pipeline/graph.py (the real 5-stage graph), _env.py (sandbox), outputs/ folder.
#   Run:  python -m initial_module.full_engine.run_pipeline                  (uses the 135-row sample files)
#         python -m initial_module.full_engine.run_pipeline --feedback my.csv --usage usage.csv --hld design.md
#         add --auto to approve every theme without questions, --fresh to forget past decisions
# ───────────────────────────────────────────────────────────────────────────────────────────────
import argparse
import csv
import json
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parents[1] / "tests" / "sample_data"
LINE = "─" * 78


def banner(text: str) -> None:
    print(f"\n{LINE}\n {text}\n{LINE}")


def parse_args():
    ap = argparse.ArgumentParser(description="Run the AgentoPM pipeline on local files from the terminal.")
    ap.add_argument("--feedback", nargs="+", default=[str(SAMPLES / "large_realistic_feedback.csv")],
                    help="feedback files (CSV, XLSX, TXT, DOCX)")
    ap.add_argument("--usage", default=str(SAMPLES / "large_realistic_usage.csv"), help="usage/telemetry CSV (optional, 'none' to skip)")
    ap.add_argument("--hld", default=str(SAMPLES / "sample_hld.md"), help="architecture document (optional, 'none' to skip)")
    ap.add_argument("--project", default="Brightwave Analytics", help="product name used in the documents")
    ap.add_argument("--workspace", default="demo_workspace", help="workspace id; decisions are remembered per workspace")
    ap.add_argument("--focus", default="balanced", choices=["balanced", "impact", "reach", "quick_wins"],
                    help="AHP priority preset")
    ap.add_argument("--out", default=str(HERE / "outputs"), help="folder for the deliverables")
    ap.add_argument("--auto", action="store_true", help="approve every theme without asking")
    ap.add_argument("--fresh", action="store_true", help="forget all past decisions before running")
    ap.add_argument("--verbose", action="store_true", help="show the engine's own log lines")
    a = ap.parse_args()
    files = [Path(p).resolve() for p in a.feedback]
    for opt in (a.usage, a.hld):
        if opt and opt.lower() != "none":
            files.append(Path(opt).resolve())
    missing = [str(p) for p in files if not p.exists()]
    if missing:
        raise SystemExit(f"File not found: {', '.join(missing)}")
    a.files = [str(p) for p in files]
    a.out = str(Path(a.out).resolve())
    return a


def ask_decisions(prds, auto: bool) -> dict:
    decisions, reasons = {}, {}
    if auto:
        print("   --auto: approving every theme.")
        return {"decision": "approved", "decisions": {str(p.cluster_id): "APPROVED" for p in prds}, "rejected_reasons": {}}
    print("   For each theme type a = approve, r = reject, d = defer.")
    piped = not sys.stdin.isatty()          # answers come from a file or pipe: echo them so transcripts show them

    def ask(prompt: str) -> str:
        ans = input(prompt)
        if piped:
            print(ans)
        return ans

    for p in prds:
        while True:
            ans = ask(f"   [{p.cluster_id}] {p.cluster_theme}  (a/r/d): ").strip().lower()[:1]
            if ans in ("a", "r", "d"):
                break
        decisions[str(p.cluster_id)] = {"a": "APPROVED", "r": "REJECTED", "d": "DEFERRED"}[ans]
        if ans == "r":
            reason = ""
            while not reason:
                reason = ask("       reason for rejecting (saved to institutional memory): ").strip()
            reasons[str(p.cluster_id)] = reason
    overall = "approved" if "APPROVED" in decisions.values() else "rejected"
    return {"decision": overall, "decisions": decisions, "rejected_reasons": reasons}


def write_outputs(out: Path, result: dict) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    s2, s3 = result.get("stage2_report"), result.get("stage3_output")
    if s2:
        with open(out / "backlog.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["rank", "theme", "mentions", "distinct", "usage_label", "matched_feature", "reach", "impact",
                        "confidence", "effort", "rice", "ahp_priority", "keywords"])
            for i, c in enumerate(sorted(s2.clusters, key=lambda c: -c.priority_score), 1):
                w.writerow([i, c.theme_name, c.mention_count, c.distinct_count, c.usage_label.value, c.matched_feature or "",
                            c.reach_score, c.impact_score, c.confidence_score, c.effort_score, c.base_rice_score,
                            round(c.priority_score, 2), " ".join(c.keywords[:6])])
        written.append("backlog.csv")
    if s3:
        for p in s3.prds:
            (out / f"prd_{p.cluster_id}.md").write_text(p.full_text or "", encoding="utf-8")
            written.append(f"prd_{p.cluster_id}.md")
        for t in s3.tickets:
            (out / f"tickets_{t.cluster_id}.json").write_text(json.dumps(t.model_dump(), indent=2, default=str), encoding="utf-8")
            written.append(f"tickets_{t.cluster_id}.json")
        for d in s3.whybuild_docs:
            (out / f"whybuild_{d.cluster_id}.md").write_text(d.content or "", encoding="utf-8")
            written.append(f"whybuild_{d.cluster_id}.md")
        if s3.conflict_report:
            cr = s3.conflict_report
            lines = [f"# Conflict report\n\nConflicts found: {cr.has_conflicts}\n\n{cr.summary or ''}\n"]
            for c in cr.conflicts:
                lines.append(f"- {json.dumps(c.model_dump(), default=str)}")
            (out / "conflicts.md").write_text("\n".join(lines), encoding="utf-8")
            written.append("conflicts.md")
    return written


def main() -> None:
    args = parse_args()
    from initial_module.full_engine import _env
    _env.setup(fresh=args.fresh)
    import logging
    logging.basicConfig(level=logging.INFO if args.verbose else logging.ERROR, format="   log: %(message)s")
    if not args.verbose:
        logging.disable(logging.WARNING)

    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.types import Command

    from src.config import settings
    from src.pipeline.graph import build_pipeline
    from src.pipeline.stage2_analysis.rice_ahp import PRIORITY_PRESETS

    run_id = "cli_" + uuid.uuid4().hex[:8]
    out = Path(args.out) / run_id
    banner(f"AgentoPM initial module | run {run_id} | workspace '{args.workspace}'")
    print(f"   model: {settings.GROQ_MODEL} | storage: local sandbox ({_env.STATE_DIR.name}/) | no external publishing")
    for f in args.files:
        print(f"   input: {f}")

    graph = build_pipeline(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": run_id}}
    state = {"uploaded_files": args.files, "project_name": args.project, "project_context": "",
             "project_id": args.workspace, "run_id": run_id, "ahp_matrix": PRIORITY_PRESETS[args.focus], "errors": []}

    t0 = time.time()
    print("\n   Running Stages 1-3 (reading files, finding themes, writing PRDs and stories)...")
    result = graph.invoke(state, config=config)
    t_auto = time.time() - t0

    ing = result.get("ingestion_result")
    banner("STAGE 1  Ingestion")
    if ing:
        print(f"   feedback items {ing.total_feedback_count} | usage features {ing.total_usage_features} | "
              f"documents {ing.total_documents} | architecture context: {'yes' if ing.has_project_context else 'no'}")
        for w in ing.warnings[:5]:
            print(f"   warning: {w}")

    s2 = result.get("stage2_report")
    banner("STAGE 2  Analysis: ranked backlog")
    if s2:
        w = s2.ahp_weights or {}
        w = w if isinstance(w, dict) else w.model_dump()
        weights = (f" (R {w['reach_weight']:.2f} I {w['impact_weight']:.2f} C {w['confidence_weight']:.2f} "
                   f"E {w['effort_weight']:.2f})") if "reach_weight" in w else ""
        print(f"   {s2.total_feedback_items} items -> {s2.total_clusters} themes, {s2.noise_items} noise | "
              f"AHP focus '{args.focus}'{weights}")
        print(f"   {'#':>2}  {'theme':<38} {'ment':>4} {'usage label':<22} {'R':>4} {'I':>4} {'C':>4} {'E':>4} {'prio':>5}")
        for i, c in enumerate(sorted(s2.clusters, key=lambda c: -c.priority_score), 1):
            print(f"   {i:>2}  {c.theme_name[:38]:<38} {c.mention_count:>4} {c.usage_label.value[:22]:<22} "
                  f"{c.reach_score:>4.1f} {c.impact_score:>4.1f} {c.confidence_score:>4.2f} {c.effort_score:>4.1f} {c.priority_score:>5.2f}")

    s3 = result.get("stage3_output")
    banner("STAGE 3  Synthesis: PRDs, stories, story points, conflicts")
    if not s3 or not s3.prds:
        print("   No theme passed the noise gate, so nothing was written. Try more feedback.")
        return
    tickets = {t.cluster_id: t for t in s3.tickets}
    for p in s3.prds:
        t = tickets.get(p.cluster_id)
        pts = [s.story_points for s in (t.stories if t else []) if s.story_points]
        print(f"\n   [{p.cluster_id}] {p.cluster_theme}  (priority {p.priority_score:.2f})")
        print(f"       Confidence Ledger: {p.confidence_tier} ({p.confidence_score:.2f}), {p.mention_count} mentions, "
              f"{len(p.evidence_quotes)} verified quotes, cites feedback rows {p.evidence_feedback_ids[:6]}")
        if p.precedent_alert:
            print(f"       PRECEDENT ENGINE: {p.precedent_alert.strip().splitlines()[0][:150]}")
        if t:
            print(f"       Epic: {t.epic_summary}")
            for s in t.stories:
                print(f"         - {s.summary}  [{s.story_points or 'not estimated'} pts]")
            if pts:
                print(f"       total story points: {sum(pts)}")
    cr = s3.conflict_report
    if cr:
        from src.pipeline.stage3_synthesis.conflict_agent import CONFLICT_ANALYSIS_FAILED
        if (cr.summary or "").startswith(CONFLICT_ANALYSIS_FAILED):
            print("\n   Conflict check: NOT CHECKED (the AI service was unavailable); review the PRDs manually")
        else:
            print(f"\n   Conflict check: {'conflicts found' if cr.has_conflicts else 'no conflicts'}"
                  + (f" ({len(cr.conflicts)})" if cr.has_conflicts else ""))
        n_placeholder = sum(1 for p in s3.prds if "PLACEHOLDER" in (p.full_text or "") or "not written by the AI" in (p.full_text or ""))
        if n_placeholder:
            print(f"   Note: {n_placeholder} PRD(s) are marked placeholders because the AI service failed for them.")
    written = write_outputs(out, result)
    print(f"\n   Stages 1-3 took {t_auto:.0f}s. Deliverables written to {out}")

    snapshot = graph.get_state(config)
    banner("STAGE 4  Human review gate (the graph is paused here)")
    print(f"   paused before: {list(snapshot.next)}  <- nothing is published until you decide")
    payload = ask_decisions(s3.prds, args.auto)

    final = graph.invoke(Command(resume=payload), config=config)
    banner("STAGE 5  Output")
    res = final.get("output_result") or {}
    print(f"   status: {res.get('status', 'unknown')}")
    for k in ("message", "reason"):
        if res.get(k):
            print(f"   {k}: {str(res[k])[:300]}")
    print("   Jira / Notion / Slack: not connected in this sandbox, so approved work is kept in")
    print("   institutional memory and in the output folder. The web app publishes with real credentials.")

    summary = {"run_id": run_id, "workspace": args.workspace, "inputs": args.files, "model": settings.GROQ_MODEL,
               "seconds_stages_1_3": round(t_auto, 1), "decisions": payload, "stage5": res, "files": written}
    (out / "run_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"\n   Done. Summary: {out / 'run_summary.json'}")
    print("   Run the same command again: themes you just decided on will carry a PRECEDENT ENGINE alert.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
