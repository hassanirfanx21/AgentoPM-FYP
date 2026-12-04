# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Paths and config loading; also isolates the evaluation from real databases/vector stores.
# WHY: Guarantees an evaluation can never read or write production data.
# WORKS WITH: Imported by everything in evaluation/.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Paths + config loading. Importing this module also ISOLATES the evaluation from real data:
it points the application at a throw-away SQLite DB and a local Chroma store before any `src` import."""

import os
import sys
from pathlib import Path

import yaml

EVAL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EVAL_DIR.parent
RESULTS_DIR = EVAL_DIR / "results"
RUNS_DIR = RESULTS_DIR / "runs"
DATA_DIR = EVAL_DIR / "data"
CONFIG_DIR = EVAL_DIR / "config"

# --- isolation: never touch the developer's real Supabase / Pinecone -----------------------------
_ISO = RUNS_DIR / "_isolated_app_state"
_ISO.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("USE_SQLITE", "true")
os.environ.setdefault("SQLITE_PATH", str(_ISO / "eval_app.db"))
os.environ.setdefault("CHECKPOINT_DB_PATH", str(_ISO / "eval_ckpt.db"))
os.environ.setdefault("VECTOR_STORE_TYPE", "chroma")
os.environ.setdefault("CHROMA_PERSIST_DIR", str(_ISO / "chroma"))
os.environ.setdefault("DISABLE_WARMUP", "true")
os.environ.setdefault("PYTHONHASHSEED", "0")

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def load_config() -> dict:
    with open(CONFIG_DIR / "eval_config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_targets() -> dict:
    with open(CONFIG_DIR / "targets.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
