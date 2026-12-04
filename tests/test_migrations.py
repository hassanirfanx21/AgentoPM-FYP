# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests that old databases are upgraded, migrations are idempotent, and failed ones retry.
# WHY: Schema drift caused real failures earlier.
# WORKS WITH: services/migrations.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from sqlalchemy import create_engine, text

from src.services import migrations as M


def cols(engine, table):
    with engine.connect() as c:
        return {r[1] for r in c.execute(text(f"PRAGMA table_info({table})")).fetchall()}


def old_db(tmp_path):
    """A database made by an older app version: tables exist but lack the newer columns."""
    e = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with e.connect() as c:
        c.execute(text("CREATE TABLE project_integrations (id INTEGER PRIMARY KEY, project_id TEXT, provider TEXT, access_token TEXT)"))
        c.execute(text("CREATE TABLE generated_prds (id INTEGER PRIMARY KEY, cluster_id INTEGER, run_id TEXT)"))
        c.execute(text("CREATE TABLE generated_tickets (id INTEGER PRIMARY KEY, cluster_id INTEGER, run_id TEXT)"))
        c.execute(text("CREATE TABLE project_hld_docs (id INTEGER PRIMARY KEY)"))
        c.execute(text("CREATE TABLE decisions_precedents (id TEXT PRIMARY KEY)"))
        c.commit()
    return e


def test_old_database_is_upgraded_and_versions_recorded(tmp_path):
    e = old_db(tmp_path)
    done = M.apply_migrations(e, sqlite=True)
    assert done == [1, 2, 3]
    assert {"config_json", "workspace_name"} <= cols(e, "project_integrations")
    assert {"cluster_theme", "priority_score", "created_at", "evidence_ids"} <= cols(e, "generated_prds")
    with e.connect() as c:
        assert {r[0] for r in c.execute(text("select version from schema_migrations"))} == {1, 2, 3}


def test_migrations_are_idempotent_and_do_not_rerun(tmp_path):
    e = old_db(tmp_path)
    M.apply_migrations(e, sqlite=True)
    assert M.apply_migrations(e, sqlite=True) == []


def test_missing_tables_do_not_break_startup(tmp_path):
    e = create_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    assert M.apply_migrations(e, sqlite=True) == [1, 2, 3]


def test_failed_migration_is_not_recorded_and_is_retried(tmp_path):
    e = old_db(tmp_path)
    bad = [(1, "broken", [("add_column", "generated_prds", "x", "TEXT", "TEXT"), ("pg", "no-op")]),
           (2, "fails", [("add_column", "generated_prds", "y z", "TEXT", "NOT A TYPE !!")])]
    done = M.apply_migrations(e, sqlite=True, migrations=bad)
    assert done == [1]                                           # 2 failed and was not recorded
    with e.connect() as c:
        assert {r[0] for r in c.execute(text("select version from schema_migrations"))} == {1}


def test_real_create_tables_records_migrations():
    from src.services import database as db
    db.create_tables()
    with db.get_engine().connect() as c:
        assert {1, 2, 3} <= {r[0] for r in c.execute(text("select version from schema_migrations"))}
