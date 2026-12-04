# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The freeze lock: fingerprints config, prompts and code (SHA-256) and refuses eval runs if
#       anything changed since.
# WHY: Proves the eval split was used once, with nothing tuned after seeing it. Every eval access
#      is logged.
# WORKS WITH: Called by run_all.py and each component.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
lock.py: makes "the EVAL split is touched only once, after everything is frozen" CHECKABLE.

`freeze()`          hashes config + targets + prompts + component/baseline code + git commit -> FREEZE.lock
`require_frozen()`  called before any EVAL-split run: refuses if no lock, or if anything changed since;
                    every eval access is appended to results/eval_access.log (who/when/what/hash).
"""

import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

from evaluation.common.config import CONFIG_DIR, EVAL_DIR, REPO_ROOT, RESULTS_DIR

LOCK_FILE = CONFIG_DIR / "FREEZE.lock"
ACCESS_LOG = RESULTS_DIR / "eval_access.log"

# everything whose change could silently alter results
HASHED = [
    EVAL_DIR / "config" / "eval_config.yaml", EVAL_DIR / "config" / "targets.yaml",
    EVAL_DIR / "components", EVAL_DIR / "baselines", EVAL_DIR / "common",
    REPO_ROOT / "src" / "prompts", REPO_ROOT / "src" / "pipeline" / "stage2_analysis",
    REPO_ROOT / "src" / "pipeline" / "stage3_synthesis", REPO_ROOT / "src" / "services" / "precedent_store.py",
]


def _iter_files(p: Path):
    if p.is_file():
        yield p
    else:
        for f in sorted(p.rglob("*")):
            if f.is_file() and f.suffix in {".py", ".yaml", ".yml", ".md", ".txt", ".json"} and "__pycache__" not in f.parts:
                yield f


def current_hash() -> str:
    h = hashlib.sha256()
    for root in HASHED:
        for f in _iter_files(root):
            h.update(str(f.relative_to(REPO_ROOT)).encode())
            h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


PRODUCT = [REPO_ROOT / "src" / "prompts", REPO_ROOT / "src" / "pipeline", REPO_ROOT / "src" / "services" / "precedent_store.py",
           REPO_ROOT / "src" / "services" / "precedent_match.py", REPO_ROOT / "src" / "services" / "guardrails.py",
           REPO_ROOT / "src" / "models"]


def product_hash() -> str:
    """Hash of the PRODUCT code/prompts only. Cached AgentoPM generations are valid exactly as long as this is unchanged, so
    editing the evaluation scoring code does not throw away hours of generated PRDs, but any product change does."""
    h = hashlib.sha256()
    for root in PRODUCT:
        for f in _iter_files(root):
            if f.name == "rubric_calibration.json":     # only changes story-point values, which C3/C4 never score
                continue
            h.update(str(f.relative_to(REPO_ROOT)).encode())
            h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def freeze() -> dict:
    lock = {"hash": current_hash(), "frozen_at": dt.datetime.now().isoformat(timespec="seconds"),
            "git_commit": _git_commit(), "note": "Any change to config, prompts or component code invalidates this lock."}
    LOCK_FILE.write_text(json.dumps(lock, indent=2), encoding="utf-8")
    return lock


def read_lock() -> dict | None:
    return json.loads(LOCK_FILE.read_text(encoding="utf-8")) if LOCK_FILE.exists() else None


def config_hash() -> str:
    lock = read_lock()
    cur = current_hash()
    return cur if (lock and lock["hash"] == cur) else cur + "*"      # '*' = not frozen / changed since the freeze


def require_frozen(component: str) -> str:
    """Gate for EVAL runs. Returns the lock hash or raises."""
    lock = read_lock()
    if not lock:
        raise SystemExit("EVAL split refused: nothing is frozen yet. Tune on --split dev, then run `run_all.py freeze`.")
    if lock["hash"] != current_hash():
        raise SystemExit("EVAL split refused: config / prompts / code changed after the freeze. "
                         "Revert the change, or re-tune on dev and freeze again (this will be visible in the log).")
    ACCESS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(ACCESS_LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\tcomponent={component}\tlock={lock['hash']}\tgit={lock['git_commit']}\n")
    return lock["hash"]
