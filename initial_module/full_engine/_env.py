# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Prepares a private sandbox for the terminal demo BEFORE any src/ module is imported.
# WHY: The real engine reads its settings at import time. Pointing it at a local SQLite file and a
#      local Chroma folder means the demo can never touch Supabase, Pinecone, Jira, Notion or Slack,
#      and runs on a laptop with no accounts except a Groq key for the AI steps.
# WORKS WITH: imported first by quick_demo.py and run_pipeline.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = Path(__file__).resolve().parent / ".state"


def setup(fresh: bool = False) -> Path:
    """Isolate the demo. With fresh=True the remembered decisions (precedents) are wiped first."""
    if fresh and STATE_DIR.exists():
        import shutil
        shutil.rmtree(STATE_DIR)
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    os.environ["USE_SQLITE"] = "true"                                  # never Supabase
    os.environ["SQLITE_PATH"] = str(STATE_DIR / "agentopm_demo.db")
    os.environ["CHECKPOINT_DB_PATH"] = str(STATE_DIR / "checkpoints.db")
    os.environ["VECTOR_STORE_TYPE"] = "chroma"                         # never Pinecone
    os.environ["CHROMA_PERSIST_DIR"] = str(STATE_DIR / "chroma")
    os.environ["ALLOW_ENV_INTEGRATION_FALLBACK"] = "false"             # never the .env Jira/Notion/Slack
    os.environ["DISABLE_WARMUP"] = "true"
    os.environ.setdefault("JWT_SECRET", "initial-module-demo-secret-" + "x" * 24)
    os.environ.setdefault("APP_ENCRYPTION_KEY", "initial-module-demo-key-" + "y" * 24)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("TQDM_DISABLE", "1")                         # no model-loading progress bars
    try:                                                               # some libraries force a bar on
        import tqdm
        _orig_init = tqdm.tqdm.__init__

        def _quiet_init(self, *a, **k):
            k["disable"] = True
            _orig_init(self, *a, **k)
        tqdm.tqdm.__init__ = _quiet_init
    except Exception:  # noqa: BLE001
        pass
    import warnings
    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=DeprecationWarning)

    # Relative paths inside the engine (for example data/precedents/) now land in the sandbox.
    os.chdir(STATE_DIR)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    # Windows consoles default to cp1252; the engine prints a few non-ASCII characters.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    # Create the sandbox database tables (the web server normally does this at start-up).
    from src.services.database import create_tables
    create_tables()
    return STATE_DIR
