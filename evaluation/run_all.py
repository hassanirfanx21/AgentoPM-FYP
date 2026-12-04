# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The single command-line entry point for the whole evaluation: run, status, stop, resume,
#       list, freeze, stress, report.
# WHY: One place to start everything, so the procedure is the same for every component and easy to
#      repeat.
# WORKS WITH: Calls each components/cN_*/run.py, common/lock.py, common/runstate.py,
#             stress/run_stress.py and report.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
run_all.py: single entry point for the whole evaluation.

  python -m evaluation.run_all run --split dev --only c3            one component
  python -m evaluation.run_all run --split dev --only c1,c3,c4      several
  python -m evaluation.run_all run --split dev --all                everything that can run on that split
  python -m evaluation.run_all run --split eval --all               the one-shot official pass (needs the freeze lock)
  python -m evaluation.run_all run --resume                         continue the last unfinished/stopped run
  python -m evaluation.run_all status                               live progress of the active run (flags stalls)
  python -m evaluation.run_all stop                                 stop the active run cleanly (resume later)
  python -m evaluation.run_all list                                 every past run, newest last
  python -m evaluation.run_all split | freeze | stress | report     data split, freeze lock, robustness tests, summary.md

Every run gets results/runs/<run_id>/ (manifest, progress, log, matrix_rows.csv). Every matrix row's run_id points there.
Components needing human annotation report BLOCKED instead of failing.
"""
import argparse
import importlib
import sys
import traceback

COMPONENTS = {"c1": "evaluation.components.c1_clustering.run", "c2": "evaluation.components.c2_subtheme.run",
              "c3": "evaluation.components.c3_prd.run", "c4": "evaluation.components.c4_stories.run",
              "c5": "evaluation.components.c5_points.run", "c6": "evaluation.components.c6_precedent.run"}
# cheap first, the long PRD generation last
ORDER = ["c1", "c6", "c2", "c5", "c4", "c3"]


class _Tee:
    def __init__(self, stream, path):
        self.stream, self.file = stream, open(path, "a", encoding="utf-8")

    def write(self, data):
        self.stream.write(data)
        self.file.write(data)
        self.file.flush()

    def flush(self):
        self.stream.flush()


def run_components(split: str, names: list[str], resume: bool) -> int:
    from evaluation.common import runstate
    resume_id = runstate.latest_unfinished() if resume else None
    if resume and not resume_id:
        print("Nothing to resume.")
        return 1
    import os
    os.environ["EVAL_PROTOCOL"] = "v2"          # see evaluation/PREREGISTRATION_v2.md
    ctx = runstate.start_run(split, names, resume_id)
    sys.stdout = _Tee(sys.__stdout__, ctx.dir / "log.txt")
    print(f"=== run {ctx.run_id} | split={split} | components={names} | freeze={ctx.manifest['freeze_hash']}")
    failed = 0
    try:
        for name in names:
            prior = (ctx.progress_state.get("components") or {}).get(name, {})
            if resume and prior.get("status") in ("done", "blocked"):
                print(f"--- {name}: already {prior['status']} in this run, skipping")
                continue
            ctx.set_component(name, "running", 0, 0)
            print(f"--- {name}")
            try:
                importlib.import_module(COMPONENTS[name]).run(split)
                ctx.set_component(name, "done", 1, 1, "finished")
            except SystemExit as e:
                msg = str(e)
                if "needs human annotation" in msg:
                    ctx.set_component(name, "blocked", 0, 0, "needs annotation")
                    print(f"    BLOCKED: {msg.splitlines()[0]}")
                else:
                    ctx.set_component(name, "refused", 0, 0, msg[:120])
                    print(f"    REFUSED: {msg[:300]}")
                    failed += 1
            except Exception as e:  # noqa: BLE001
                failed += 1
                ctx.set_component(name, "failed", 0, 0, f"{type(e).__name__}: {str(e)[:100]}")
                print(f"    FAILED: {type(e).__name__}: {e}")
                traceback.print_exc()
        ctx.finish("failed" if failed else "done")
    except KeyboardInterrupt:
        ctx.finish("stopped")
        print("Interrupted. Resume with: python -m evaluation.run_all run --resume")
        return 130
    finally:
        sys.stdout = sys.__stdout__
    print(f"Run {ctx.run_id} finished: {'with failures' if failed else 'ok'}. Folder: evaluation/results/runs/{ctx.run_id}")
    return 1 if failed else 0


def list_runs() -> None:
    from evaluation.common import runstate
    for d in sorted(runstate.runs_dir().glob("2*")):
        m = runstate._read_json(d / "manifest.json") or {}
        print(f"{d.name}  {m.get('split', '?'):5s} {m.get('status', '?'):8s} {','.join(m.get('components', []))}  commit={m.get('git_commit')}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", default="dev")
    r.add_argument("--only", help="comma list, e.g. c1,c3")
    r.add_argument("--all", action="store_true")
    r.add_argument("--resume", action="store_true")
    for c in ("status", "stop", "list", "split", "freeze", "stress", "report"):
        sub.add_parser(c)
    a = ap.parse_args()

    if a.cmd == "run":
        if a.resume and not (a.only or a.all):
            from evaluation.common import runstate
            rid = runstate.latest_unfinished()
            m = runstate._read_json(runstate.runs_dir() / rid / "manifest.json") if rid else {}
            names, split = (m or {}).get("components", ORDER), (m or {}).get("split", a.split)
        else:
            names = ORDER if a.all or not a.only else [x.strip().lower() for x in a.only.split(",")]
            bad = [n for n in names if n not in COMPONENTS]
            if bad:
                raise SystemExit(f"Unknown component(s): {bad}. Choose from {sorted(COMPONENTS)}")
            names = [n for n in ORDER if n in names]
            split = a.split
        return run_components(split, names, a.resume)
    if a.cmd == "status":
        from evaluation.common import runstate
        print(runstate.status_text())
    elif a.cmd == "stop":
        from evaluation.common import runstate
        print(runstate.stop_active())
    elif a.cmd == "list":
        list_runs()
    elif a.cmd == "split":
        from evaluation.common.config import load_config
        from evaluation.data.prepare_data import split
        split(load_config())
    elif a.cmd == "freeze":
        from evaluation.common import lock
        print(lock.freeze())
    elif a.cmd == "stress":
        from evaluation.stress.run_stress import main as s
        s()
    elif a.cmd == "report":
        from evaluation.report import write_report
        print(write_report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
