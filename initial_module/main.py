# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# MINI AGENTOPM: run the whole pipeline from the terminal.
#
#   cd initial_module
#   python main.py                       # sample data in data/, asks you at Stage 4
#   python main.py --auto                # approves everything (no questions)
#   python main.py --feedback my.csv --usage my_usage.csv
#   python main.py --focus impact        # AHP preset: balanced | impact | reach | quick_wins
#   python main.py --offline             # no AI at all (templates and rules only)
#   python main.py --fresh               # forget all past decisions first
#
# AI is ON by default (Groq keys from .env, with backup keys and a backup model; see llm.py).
# If no AI provider answers, each AI step falls back to its offline rule and the terminal says so.
#
# WHAT THIS FILE DOES:
#   1. builds the LangGraph graph (graph.py) and the starting state (file paths, options)
#   2. graph.stream(...) runs the nodes one by one; after each node we print its result (show.py)
#   3. at Stage 4 the graph pauses (interrupt). We ask you for a decision per theme, then resume
#      with Command(resume=decisions) and the graph runs Stage 5.
# Run it TWICE: the second run shows PRECEDENT ALERTS for the themes you decided the first time.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import argparse
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))              # so "import stage1_ingestion" works from any folder
warnings.filterwarnings("ignore")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from langgraph.types import Command  # noqa: E402

import llm  # noqa: E402
import precedent_engine  # noqa: E402
import show  # noqa: E402
from graph import build_graph  # noqa: E402

DECISION = {"a": "APPROVED", "r": "REJECTED", "d": "DEFERRED"}


def ask(prompt: str) -> str:
    """input() that also works when answers are piped in, and echoes them so the log is readable."""
    if sys.stdin.isatty():
        return input(prompt).strip()
    answer = (sys.stdin.readline() or "").strip()
    print(prompt + answer)
    return answer


def collect_decisions(payload: dict, auto: bool) -> dict:
    show.stage4_prompt_header(payload)
    decisions = {}
    for item in payload["to_review"]:
        print(f"\n   [{item['theme_id']}] {item['name']}  (priority {item['priority']:.2f})")
        for a in item["alerts"]:
            print(f"       remember: this was {a['decision']} on {a['date']}. Reason: {a['reason']}")
        if auto:
            print("       decision (a/r/d): a   [--auto]")
            decisions[str(item["theme_id"])] = {"decision": "APPROVED", "reason": "Approved with --auto"}
            continue
        choice = ""
        while choice not in DECISION:
            choice = ask("       decision (a/r/d): ").lower()[:1]
            if not choice and not sys.stdin.isatty():
                choice = "d"                                    # no more piped answers: defer
        reason = ""
        while choice == "r" and not reason:
            reason = ask("       reason for rejecting (saved to memory): ")
        decisions[str(item["theme_id"])] = {"decision": DECISION[choice], "reason": reason}
    return decisions


def main() -> int:
    ap = argparse.ArgumentParser(description="Mini AgentoPM: the 5-stage pipeline in the terminal")
    ap.add_argument("--feedback", default=str(HERE / "data" / "feedback.csv"))
    ap.add_argument("--usage", default=str(HERE / "data" / "usage.csv"), help="'none' = no usage data")
    ap.add_argument("--focus", default="balanced", choices=["balanced", "impact", "reach", "quick_wins"])
    ap.add_argument("--auto", action="store_true", help="approve every theme without asking")
    ap.add_argument("--offline", action="store_true", help="turn the AI off (templates and rules only)")
    ap.add_argument("--fresh", action="store_true", help="forget all past decisions first")
    args = ap.parse_args()

    if args.fresh:
        precedent_engine.forget()
    run_id = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    out_dir = HERE / "outputs" / run_id
    state = {"run_id": run_id, "feedback_path": args.feedback,
             "usage_path": "" if args.usage.lower() == "none" else args.usage,
             "out_dir": str(out_dir), "focus": args.focus, "use_llm": not args.offline}
    llm.ENABLED = not args.offline

    show.banner(f"MINI AGENTOPM | {run_id} | memory: {len(precedent_engine.load())} past decision(s)")
    print(f"   feedback: {args.feedback}\n   usage:    {state['usage_path'] or '(none)'}")
    if args.offline:
        print("   AI:       OFF (--offline): templates and rules only")
    else:
        print(f"   AI:       ON, fallback chain of {llm.chain_description()}; offline rules if all fail")

    graph = build_graph()
    config = {"configurable": {"thread_id": run_id}}   # the checkpointer saves this run under its id
    started = time.time()
    current = dict(state)

    def run_until_pause_or_end(graph_input):
        """Stream node updates; return the interrupt payload if the graph paused."""
        for update in graph.stream(graph_input, config, stream_mode="updates"):
            for node, result in update.items():
                if node == "__interrupt__":
                    return result[0].value
                current.update(result or {})
                show.stage(node, result, current)
        return None

    paused = run_until_pause_or_end(state)                 # Stages 1-3, then pause at Stage 4
    if paused is None:
        print("\n   No theme passed the noise gate, so there is nothing to review.")
        return 0
    print(f"\n   graph paused before: {graph.get_state(config).next}  ({time.time() - started:.0f}s so far)")

    decisions = collect_decisions(paused, args.auto)
    run_until_pause_or_end(Command(resume=decisions))       # Stage 4 finishes, then Stage 5

    show.banner("DONE")
    if not args.offline:
        s = llm.STATS
        used = ", ".join(f"{k} x{v}" for k, v in s["used"].items()) or "none"
        print(f"   AI calls answered: {s['ok']} | answered by a backup after a failure: {s['failed_over']} | "
              f"fell back to offline rules: {s['offline_fallbacks']}")
        print(f"   providers used: {used}")
    print(f"   all files of this run: {out_dir}")
    for f in sorted(out_dir.iterdir()):
        print(f"     - {f.name}")
    print(f"   total time {time.time() - started:.0f}s. Run again to see the Precedent Engine recall your decisions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
