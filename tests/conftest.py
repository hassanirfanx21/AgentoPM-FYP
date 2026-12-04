# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Test set-up that runs before everything else: points the app at a throw-away database and
#       switches off real Pinecone/Postgres.
# WHY: Tests must never touch the developer's real data or quota.
# WORKS WITH: Applies to every test file.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
conftest.py — test isolation.

Tests must NEVER touch the developer's real Supabase/Postgres database, Pinecone index or
checkpoint file. These environment variables are set BEFORE any `src` module is imported
(config.py / database.py read them at import time).
"""

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="agentopm_tests_")

os.environ["USE_SQLITE"] = "true"
os.environ["DISABLE_WARMUP"] = "true"
os.environ["SQLITE_PATH"] = os.path.join(_TMP, "test.db")
os.environ["CHECKPOINT_DB_PATH"] = os.path.join(_TMP, "checkpoints.db")
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["APP_ENCRYPTION_KEY"] = "test-encryption-key-" + "y" * 20
os.environ["VECTOR_STORE_TYPE"] = "chroma"
os.environ["CHROMA_PERSIST_DIR"] = os.path.join(_TMP, "chroma")
os.environ["ALLOW_ENV_INTEGRATION_FALLBACK"] = "false"
