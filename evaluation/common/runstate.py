# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Run folders, live progress, stall warnings, a one-run-at-a-time lock and resume support.
# WHY: A long evaluation must be observable, stoppable and resumable.
# WORKS WITH: Used by run_all.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
runstate.py: one folder per evaluation run, live progress, a single-run lock, and stop/status support.

    results/runs/<run_id>/manifest.json   what ran (git commit, freeze hash, split, models, components, status)
    results/runs/<run_id>/progress.json   updated after every item; `status` reads it (heartbeat = updated_at)
    results/runs/<run_id>/matrix_rows.csv every matrix row this run produced (mirrors evaluation_matrix.csv)
    results/runs/<run_id>/log.txt         console output of the run
    results/.run.lock                     {pid, run_id}: only ONE run at a time (two chains once corrupted a pass)

Components stay unaware of all this: they call `report(component, done, total)` which is a no-op outside a run.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from evaluation.common import config as _cfg

RESULTS_DIR = _cfg.RESULTS_DIR
STALL_SECONDS = 300


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _lock_path() -> Path:
    return RESULTS_DIR / ".run.lock"


def runs_dir() -> Path:
    return RESULTS_DIR / "runs"


def pid_alive(pid: int) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


class RunContext:
    def __init__(self, run_id: str, directory: Path, manifest: dict):
        self.run_id, self.dir, self.manifest = run_id, directory, manifest
        self.progress_state = {"run_id": run_id, "components": {}, "updated_at": _now()}

    # ---- progress -------------------------------------------------------------------------
    def set_component(self, name: str, status: str, done: int = 0, total: int = 0, note: str = "") -> None:
        self.progress_state["components"][name] = {"status": status, "done": done, "total": total, "note": note,
                                                  "updated_at": _now()}
        self.progress_state["updated_at"] = _now()
        _write_json(self.dir / "progress.json", self.progress_state)

    def finish(self, status: str) -> None:
        self.manifest["status"] = status
        self.manifest["finished_at"] = _now()
        _write_json(self.dir / "manifest.json", self.manifest)
        release_lock(self.run_id)


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=_cfg.REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def _key_count() -> int:
    try:
        from src.services import llm
        return len(llm._key_pool)
    except Exception:
        return -1


def acquire_lock(run_id: str) -> None:
    lock = _read_json(_lock_path())
    if lock and pid_alive(int(lock.get("pid", 0))) and int(lock["pid"]) != os.getpid():
        raise SystemExit(f"Another evaluation run is active (run {lock['run_id']}, pid {lock['pid']}). "
                         "Use `run_all status` to watch it or `run_all stop` to end it.")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(_lock_path(), {"pid": os.getpid(), "run_id": run_id, "started_at": _now()})


def release_lock(run_id: str) -> None:
    lock = _read_json(_lock_path())
    if lock and lock.get("run_id") == run_id:
        _lock_path().unlink(missing_ok=True)


def start_run(split: str, components: list[str], resume_id: str | None = None) -> RunContext:
    """Create (or reopen) a run folder, take the lock, and export the env vars the result writers read."""
    from evaluation.common import lock as freeze_lock
    cfg = _cfg.load_config()
    run_id = resume_id or (dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4])
    acquire_lock(run_id)
    directory = runs_dir() / run_id
    directory.mkdir(parents=True, exist_ok=True)
    manifest = (_read_json(directory / "manifest.json") if resume_id else None) or {}
    manifest.update({
        "run_id": run_id, "split": split, "components": components, "status": "running",
        "started_at": manifest.get("started_at", _now()), "git_commit": _git_commit(),
        "freeze_hash": freeze_lock.config_hash(), "generator": "settings.GROQ_MODEL",
        "judge_model": cfg["models"]["judge_model"], "api_keys_in_pool": _key_count(),   # a count, never the keys
        "python": sys.version.split()[0],
    })
    _write_json(directory / "manifest.json", manifest)
    os.environ["EVAL_RUN_ID"] = run_id
    os.environ["EVAL_RUN_DIR"] = str(directory)
    ctx = RunContext(run_id, directory, manifest)
    old = _read_json(directory / "progress.json")
    if old:
        ctx.progress_state = old
    return ctx


def latest_unfinished() -> str | None:
    best = None
    for d in sorted(runs_dir().glob("2*"), reverse=True):
        m = _read_json(d / "manifest.json")
        if m and m.get("status") in ("running", "stopped", "failed"):
            best = d.name
            break
    return best


# ---- used by components -----------------------------------------------------------------------
def report(component: str, done: int, total: int, note: str = "") -> None:
    """Cheap progress hook; silent no-op when no run is active."""
    d = os.environ.get("EVAL_RUN_DIR")
    if not d:
        return
    path = Path(d) / "progress.json"
    state = _read_json(path) or {"run_id": os.environ.get("EVAL_RUN_ID"), "components": {}}
    state.setdefault("components", {})[component] = {
        "status": "running" if done < total else "done", "done": done, "total": total, "note": note, "updated_at": _now()}
    state["updated_at"] = _now()
    _write_json(path, state)
    print(f"  [{component}] {done}/{total} {note}", flush=True)


# ---- CLI helpers --------------------------------------------------------------------------------
def status_text() -> str:
    lock = _read_json(_lock_path())
    lines = []
    if lock and pid_alive(int(lock.get("pid", 0))):
        run_id = lock["run_id"]
        lines.append(f"ACTIVE run {run_id} (pid {lock['pid']}, started {lock['started_at']})")
    else:
        run_id = latest_unfinished() or (sorted(p.name for p in runs_dir().glob("2*"))[-1:] or [None])[0]
        lines.append("No active run." + (f" Last run: {run_id}" if run_id else ""))
        if lock:
            lines.append("(stale lock found: the last run died without finishing; `run_all run --resume` continues it)")
    if not run_id:
        return "\n".join(lines)
    d = runs_dir() / run_id
    m, p = _read_json(d / "manifest.json") or {}, _read_json(d / "progress.json") or {}
    lines.append(f"split={m.get('split')} status={m.get('status')} commit={m.get('git_commit')} freeze={m.get('freeze_hash')}")
    age = None
    if p.get("updated_at"):
        age = (dt.datetime.now() - dt.datetime.fromisoformat(p["updated_at"])).total_seconds()
    for name, c in (p.get("components") or {}).items():
        lines.append(f"  {name}: {c['status']:8s} {c['done']}/{c['total']} {c.get('note', '')}")
    if age is not None and lock and pid_alive(int(lock.get("pid", 0))) and age > STALL_SECONDS:
        lines.append(f"WARNING: no progress for {int(age // 60)} min. It may be waiting on Groq rate limits or stuck.")
    return "\n".join(lines)


def stop_active() -> str:
    lock = _read_json(_lock_path())
    if not lock or not pid_alive(int(lock.get("pid", 0))):
        _lock_path().unlink(missing_ok=True)
        return "Nothing is running."
    pid = int(lock["pid"])
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)   # only the recorded run process
    else:
        os.kill(pid, 15)
    m = _read_json(runs_dir() / lock["run_id"] / "manifest.json") or {}
    m["status"] = "stopped"
    m["finished_at"] = _now()
    _write_json(runs_dir() / lock["run_id"] / "manifest.json", m)
    _lock_path().unlink(missing_ok=True)
    return f"Stopped run {lock['run_id']} (pid {pid}). Resume with: python -m evaluation.run_all run --resume"
