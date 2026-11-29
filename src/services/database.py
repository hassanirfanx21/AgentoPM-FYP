# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: All database access: tables, saving/loading runs, PRDs, tickets, feedback, precedents,
#       audit log, and encrypted integration settings. Uses Supabase/Postgres, or local SQLite if
#       Postgres is down.
# WHY: One module owns SQL so tenant filters, encryption and error handling are consistent.
#      Integration tokens are encrypted at rest and masked when returned.
# WORKS WITH: Used by almost every service and stage; schema changes are applied by migrations.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
database.py — Module 8 & Infrastructure: Resilient Database Persistence Layer
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend & Infra Lead)
Subsystem: Relational Storage, Authentication Tables & HLD Document Persistence
Standards Alignment:
  - Multi-tenant data segregation (PostgreSQL Cloud with Local SQLite Auto-Fallback)
  - Zero-friction developer setup: Runs locally without Docker if PostgreSQL is unavailable
  - Clean slate reset capabilities: Complete data wiping for fresh runs
========================================================================================
"""

import os
import logging
from typing import Optional
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from src.config import settings

logger = logging.getLogger(__name__)

# Engine and session state
_engine = None
_SessionLocal = None
_is_sqlite = False


def get_engine():
    """
    Get or create the SQLAlchemy engine with automatic resilient fallback:
    1. Tests the configured PostgreSQL / Supabase connection (with 3s timeout).
    2. If PostgreSQL is unreachable or invalid, automatically falls back to
       a self-contained local SQLite database at `data/agentopm.db`.
    """
    global _engine, _is_sqlite
    
    if _engine is not None:
        return _engine
        
    db_url = getattr(settings, "DATABASE_URL", "").strip()
    # USE_SQLITE=true forces the local SQLite engine (dev / tests / offline demos)
    force_sqlite = os.getenv("USE_SQLITE", "").strip().lower() in ("1", "true", "yes")

    # 1. Attempt connection to primary PostgreSQL / Supabase
    if db_url and "postgres" in db_url.lower() and not force_sqlite:
        try:
            logger.info("Attempting connection to PostgreSQL database...")
            test_engine = create_engine(
                db_url,
                echo=False,
                pool_size=3,
                max_overflow=5,
                connect_args={"connect_timeout": 3}
            )
            with test_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("✅ Primary PostgreSQL connected successfully")
            _engine = test_engine
            _is_sqlite = False
            return _engine
        except Exception as e:
            logger.warning(f"⚠️ Primary PostgreSQL connection failed ({e}).")
            logger.warning("🔄 Automatically falling back to local SQLite engine (data/agentopm.db)...")

    # 2. Resilient Local SQLite Fallback
    sqlite_path = os.path.abspath(os.getenv("SQLITE_PATH", "data/agentopm.db"))
    os.makedirs(os.path.dirname(sqlite_path), exist_ok=True)
    sqlite_url = f"sqlite:///{sqlite_path}"
    logger.info(f"📁 Initializing local SQLite database at: {sqlite_path}")
    
    _engine = create_engine(
        sqlite_url,
        echo=False,
        connect_args={"check_same_thread": False}
    )
    _is_sqlite = True
    return _engine


def is_sqlite_active() -> bool:
    """Returns True if the active database is SQLite, False if PostgreSQL."""
    global _is_sqlite
    get_engine()
    return _is_sqlite


def get_session():
    """Get a new database session."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine())
    return _SessionLocal()


def check_connection() -> bool:
    """Test if database is reachable."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        logger.error(f"Database connection check failed: {e}")
        return False


def create_tables():
    """
    Creates all application tables if they do not exist.
    Detects whether active backend is SQLite or PostgreSQL and executes
    dialect-appropriate DDL.
    """
    engine = get_engine()
    sqlite = is_sqlite_active()
    
    if sqlite:
        create_sql = """
        -- Users table
        CREATE TABLE IF NOT EXISTS users (
            id VARCHAR(100) PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL,
            username VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Projects table (User owns many Projects / Workspaces)
        CREATE TABLE IF NOT EXISTS projects (
            id VARCHAR(100) PRIMARY KEY,
            user_id VARCHAR(100) REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            context TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Project OAuth Integrations
        CREATE TABLE IF NOT EXISTS project_integrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id VARCHAR(100),
            provider VARCHAR(50) NOT NULL,
            access_token TEXT,
            config_json TEXT DEFAULT '{}',
            workspace_name VARCHAR(255),
            connected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Feedback items
        CREATE TABLE IF NOT EXISTS feedback_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            feedback_type VARCHAR(50),
            source VARCHAR(50),
            user_email VARCHAR(255),
            created_at TIMESTAMP,
            metadata TEXT DEFAULT '{}',
            run_id VARCHAR(100)
        );
        
        -- Usage data
        CREATE TABLE IF NOT EXISTS usage_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            feature_name VARCHAR(255) NOT NULL,
            event_count INTEGER NOT NULL,
            time_period VARCHAR(100),
            metadata TEXT DEFAULT '{}',
            run_id VARCHAR(100)
        );
        
        -- Clusters
        CREATE TABLE IF NOT EXISTS clusters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            theme_name VARCHAR(500),
            description TEXT,
            mention_count INTEGER,
            priority_score FLOAT,
            business_impact VARCHAR(50),
            usage_label VARCHAR(50),
            confidence VARCHAR(20),
            keywords TEXT DEFAULT '[]',
            run_id VARCHAR(100)
        );
        
        -- Generated PRDs
        CREATE TABLE IF NOT EXISTS generated_prds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cluster_id INTEGER,
            cluster_theme VARCHAR(500),
            priority_score FLOAT DEFAULT 0.0,
            full_text TEXT,
            problem_statement TEXT,
            goals TEXT,
            non_goals TEXT,
            proposed_solution TEXT,
            success_metrics TEXT,
            user_stories TEXT,
            open_questions TEXT,
            evidence_quotes TEXT DEFAULT '[]',
            evidence_ids TEXT DEFAULT '[]',
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Generated tickets
        CREATE TABLE IF NOT EXISTS generated_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cluster_id INTEGER,
            prd_id INTEGER,
            epic_summary VARCHAR(500),
            epic_description TEXT,
            epic_priority VARCHAR(50) DEFAULT 'Medium',
            stories TEXT DEFAULT '[]',
            source_ids TEXT DEFAULT '[]',
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Generated Why-Build Engineering Docs
        CREATE TABLE IF NOT EXISTS generated_whybuild (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cluster_id INTEGER,
            full_text TEXT,
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Cross-PRD Conflict Reports
        CREATE TABLE IF NOT EXISTS conflict_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id VARCHAR(100) UNIQUE,
            summary TEXT,
            has_conflicts BOOLEAN,
            conflicts_json TEXT DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- High-Level Design (HLD) Architecture Docs
        CREATE TABLE IF NOT EXISTS project_hld_docs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id VARCHAR(100),
            project_name VARCHAR(255),
            file_path VARCHAR(500),
            hld_text TEXT NOT NULL,
            metadata TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            run_id VARCHAR(100)
        );

        -- Institutional Precedent Memory Decisions
        CREATE TABLE IF NOT EXISTS decisions_precedents (
            id VARCHAR(100) PRIMARY KEY,
            project_id VARCHAR(100) DEFAULT 'default_proj',
            theme_name VARCHAR(255) NOT NULL,
            summary TEXT,
            status VARCHAR(50) NOT NULL,
            decision_reason TEXT,
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            mention_count_at_decision INTEGER DEFAULT 0,
            priority_score_at_decision FLOAT DEFAULT 0.0,
            embedding_json TEXT DEFAULT '[]',
            jira_epic_key VARCHAR(100)
        );


        -- Original feedback rows of a run (what stories / PRDs cite as evidence)
        CREATE TABLE IF NOT EXISTS run_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id VARCHAR(100) NOT NULL,
            feedback_id INTEGER NOT NULL,
            cluster_id INTEGER,
            text TEXT NOT NULL,
            sentiment FLOAT,
            source VARCHAR(50)
        );


        -- Append-only audit trail of consequential actions (who decided / published what, when)
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id VARCHAR(100),
            project_id VARCHAR(100),
            run_id VARCHAR(100),
            action VARCHAR(80) NOT NULL,
            detail TEXT
        );

        -- Pipeline runs: the durable run_id -> project/user mapping + status + results
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            run_id VARCHAR(100) PRIMARY KEY,
            project_id VARCHAR(100) NOT NULL,
            user_id VARCHAR(100),
            project_name VARCHAR(255),
            status VARCHAR(50) DEFAULT 'running',
            stage VARCHAR(100),
            error TEXT,
            summary_json TEXT DEFAULT '{}',
            ranked_backlog_json TEXT DEFAULT '[]',
            output_json TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    else:
        create_sql = """
        -- Users table
        CREATE TABLE IF NOT EXISTS users (
            id VARCHAR(100) PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL,
            username VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Projects table
        CREATE TABLE IF NOT EXISTS projects (
            id VARCHAR(100) PRIMARY KEY,
            user_id VARCHAR(100) REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            context TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Project OAuth Integrations
        CREATE TABLE IF NOT EXISTS project_integrations (
            id SERIAL PRIMARY KEY,
            project_id VARCHAR(100) REFERENCES projects(id) ON DELETE CASCADE,
            provider VARCHAR(50) NOT NULL,
            access_token TEXT,
            config_json JSONB DEFAULT '{}'::jsonb,
            workspace_name VARCHAR(255),
            connected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Feedback items
        CREATE TABLE IF NOT EXISTS feedback_items (
            id SERIAL PRIMARY KEY,
            text TEXT NOT NULL,
            feedback_type VARCHAR(50),
            source VARCHAR(50),
            user_email VARCHAR(255),
            created_at TIMESTAMP,
            metadata JSONB DEFAULT '{}'::jsonb,
            run_id VARCHAR(100)
        );
        
        -- Usage data
        CREATE TABLE IF NOT EXISTS usage_data (
            id SERIAL PRIMARY KEY,
            feature_name VARCHAR(255) NOT NULL,
            event_count INTEGER NOT NULL,
            time_period VARCHAR(100),
            metadata JSONB DEFAULT '{}'::jsonb,
            run_id VARCHAR(100)
        );
        
        -- Clusters
        CREATE TABLE IF NOT EXISTS clusters (
            id SERIAL PRIMARY KEY,
            theme_name VARCHAR(500),
            description TEXT,
            mention_count INTEGER,
            priority_score FLOAT,
            business_impact VARCHAR(50),
            usage_label VARCHAR(50),
            confidence VARCHAR(20),
            keywords JSONB DEFAULT '[]'::jsonb,
            run_id VARCHAR(100)
        );
        
        -- Generated PRDs
        CREATE TABLE IF NOT EXISTS generated_prds (
            id SERIAL PRIMARY KEY,
            cluster_id INTEGER,
            cluster_theme VARCHAR(500),
            priority_score FLOAT DEFAULT 0.0,
            full_text TEXT,
            problem_statement TEXT,
            goals TEXT,
            non_goals TEXT,
            proposed_solution TEXT,
            success_metrics TEXT,
            user_stories TEXT,
            open_questions TEXT,
            evidence_quotes JSONB DEFAULT '[]'::jsonb,
            evidence_ids TEXT DEFAULT '[]',
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Generated tickets
        CREATE TABLE IF NOT EXISTS generated_tickets (
            id SERIAL PRIMARY KEY,
            cluster_id INTEGER,
            prd_id INTEGER,
            epic_summary VARCHAR(500),
            epic_description TEXT,
            epic_priority VARCHAR(50) DEFAULT 'Medium',
            stories JSONB DEFAULT '[]'::jsonb,
            source_ids TEXT DEFAULT '[]',
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Generated Why-Build Engineering Docs
        CREATE TABLE IF NOT EXISTS generated_whybuild (
            id SERIAL PRIMARY KEY,
            cluster_id INTEGER,
            full_text TEXT,
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- Cross-PRD Conflict Reports
        CREATE TABLE IF NOT EXISTS conflict_reports (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(100) UNIQUE,
            summary TEXT,
            has_conflicts BOOLEAN,
            conflicts_json JSONB DEFAULT '[]'::jsonb,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- High-Level Design (HLD) Architecture Docs
        CREATE TABLE IF NOT EXISTS project_hld_docs (
            id SERIAL PRIMARY KEY,
            project_id VARCHAR(100),
            project_name VARCHAR(255),
            file_path VARCHAR(500),
            hld_text TEXT NOT NULL,
            metadata JSONB DEFAULT '{}'::jsonb,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            run_id VARCHAR(100)
        );

        -- Decisions Precedents
        CREATE TABLE IF NOT EXISTS decisions_precedents (
            id VARCHAR(100) PRIMARY KEY,
            project_id VARCHAR(100) DEFAULT 'default_proj',
            theme_name VARCHAR(255) NOT NULL,
            summary TEXT,
            status VARCHAR(50) NOT NULL,
            decision_reason TEXT,
            run_id VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            mention_count_at_decision INTEGER DEFAULT 0,
            priority_score_at_decision FLOAT DEFAULT 0.0,
            embedding_json JSONB DEFAULT '[]'::jsonb,
            jira_epic_key VARCHAR(100)
        );


        -- Original feedback rows of a run (what stories / PRDs cite as evidence)
        CREATE TABLE IF NOT EXISTS run_feedback (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(100) NOT NULL,
            feedback_id INTEGER NOT NULL,
            cluster_id INTEGER,
            text TEXT NOT NULL,
            sentiment FLOAT,
            source VARCHAR(50)
        );


        -- Append-only audit trail of consequential actions (who decided / published what, when)
        CREATE TABLE IF NOT EXISTS audit_log (
            id SERIAL PRIMARY KEY,
            ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id VARCHAR(100),
            project_id VARCHAR(100),
            run_id VARCHAR(100),
            action VARCHAR(80) NOT NULL,
            detail TEXT
        );

        -- Pipeline runs: the durable run_id -> project/user mapping + status + results
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            run_id VARCHAR(100) PRIMARY KEY,
            project_id VARCHAR(100) NOT NULL,
            user_id VARCHAR(100),
            project_name VARCHAR(255),
            status VARCHAR(50) DEFAULT 'running',
            stage VARCHAR(100),
            error TEXT,
            summary_json TEXT DEFAULT '{}',
            ranked_backlog_json TEXT DEFAULT '[]',
            output_json TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """

    with engine.connect() as conn:
        # SQLite executes multiple statements via script or individual execute
        if sqlite:
            for statement in create_sql.split(";"):
                stmt = statement.strip()
                if stmt:
                    conn.execute(text(stmt))
        else:
            conn.execute(text(create_sql))
        conn.commit()

    # Ordered, recorded schema migrations (src/services/migrations.py) replace the old hand-written ALTER blocks.
    from src.services.migrations import apply_migrations
    apply_migrations(engine, sqlite)

    db_type = "SQLite (Local)" if sqlite else "PostgreSQL (Cloud)"
    logger.info(f"✅ Database tables created/verified ({db_type})")


def reset_all_data():
    """
    Wipes all users, workspaces, uploaded files, and precedent data for a clean slate.
    """
    engine = get_engine()
    tables = [
        "audit_log", "run_feedback", "pipeline_runs",
        "conflict_reports", "generated_whybuild", "decisions_precedents",
        "project_hld_docs", "generated_tickets", "generated_prds", 
        "clusters", "usage_data", "feedback_items", "project_integrations", 
        "projects", "users"
    ]
    with engine.connect() as conn:
        for t in tables:
            try:
                conn.execute(text(f"DROP TABLE IF EXISTS {t}"))
            except Exception as e:
                logger.warning(f"Could not drop table {t}: {e}")
        conn.commit()
    
    # Recreate tables fresh
    create_tables()
    logger.info("🧹 All database tables reset. Clean slate initialized.")


def save_hld_document(
    run_id: str,
    project_name: str,
    file_path: str,
    hld_text: str,
    metadata: dict = None,
    project_id: str = None
) -> int:
    """Save an HLD architecture document into database."""
    engine = get_engine()
    import json
    meta_json = json.dumps(metadata or {})
    
    try:
        with engine.connect() as conn:
            res = conn.execute(
                text("""
                    INSERT INTO project_hld_docs (project_id, project_name, file_path, hld_text, metadata, run_id)
                    VALUES (:project_id, :project_name, :file_path, :hld_text, :metadata, :run_id)
                """),
                {
                    "project_id": project_id,
                    "project_name": project_name or "Default Project",
                    "file_path": str(file_path or ""),
                    "hld_text": hld_text,
                    "metadata": meta_json,
                    "run_id": run_id or "run_default"
                }
            )
            conn.commit()
            last_id = getattr(res, "lastrowid", 1) or 1
            logger.info(f"✅ Saved HLD Document to database (ID: {last_id})")
            return last_id
    except Exception as e:
        logger.error(f"Failed to save HLD document to database: {e}")
        return -1


def get_latest_hld_document(project_id: str = None) -> str:
    """
    Most recent HLD text for ONE workspace. Scoped strictly by project_id (a display name is
    neither unique nor private). With no project_id nothing is returned: never another tenant's doc.
    """
    if not project_id:
        return ""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            res = conn.execute(
                text("SELECT hld_text FROM project_hld_docs WHERE project_id = :project_id ORDER BY created_at DESC LIMIT 1"),
                {"project_id": project_id},
            ).fetchone()
            if res:
                return res[0]
    except Exception as e:
        logger.error(f"Failed to fetch HLD document from database: {e}")

    return ""


def save_stage3_deliverables(
    run_id: str,
    prds: list,
    tickets: list,
    whybuild_docs: list = None,
    conflict_report = None
) -> dict:
    """
    Persistently stores all Stage 3 deliverables into the database.
    Guarantees that even if Jira or Notion are not attached, all PRDs,
    tickets, and architectural why-build documents are safely recorded
    and can be retrieved, printed, or exported later.
    """
    import json
    engine = get_engine()
    saved_prds_count = 0
    saved_tickets_count = 0
    prd_db_ids: dict = {}      # cluster_id -> generated_prds.id

    try:
        with engine.connect() as conn:
            # 1. Save PRDs
            for prd in prds:
                cluster_id = getattr(prd, "cluster_id", 1)
                cluster_theme = getattr(prd, "cluster_theme", "") or f"Feature #{cluster_id}"
                priority_score = float(getattr(prd, "priority_score", 0.0) or 0.0)
                full_text = getattr(prd, "full_text", "")
                problem_statement = getattr(prd, "problem_statement", "")
                goals = getattr(prd, "goals", "")
                if isinstance(goals, list):
                    goals = "\n".join(goals)
                non_goals = getattr(prd, "non_goals", "")
                if isinstance(non_goals, list):
                    non_goals = "\n".join(non_goals)
                proposed_solution = getattr(prd, "proposed_solution", "")
                success_metrics = getattr(prd, "success_metrics", "")
                if isinstance(success_metrics, list):
                    success_metrics = "\n".join(success_metrics)
                user_stories = getattr(prd, "user_stories", "")
                if isinstance(user_stories, (list, dict)):
                    user_stories = json.dumps(user_stories)
                open_questions = getattr(prd, "open_questions", "")
                if isinstance(open_questions, list):
                    open_questions = "\n".join(open_questions)
                evidence_quotes = getattr(prd, "evidence_quotes", [])
                evidence_json = json.dumps(evidence_quotes) if isinstance(evidence_quotes, list) else str(evidence_quotes or "[]")
                evidence_ids_json = json.dumps([int(i) for i in (getattr(prd, "evidence_feedback_ids", []) or [])])

                new_prd = conn.execute(
                    text("""
                        INSERT INTO generated_prds (
                            cluster_id, cluster_theme, priority_score, full_text,
                            problem_statement, goals, non_goals, proposed_solution,
                            success_metrics, user_stories, open_questions, evidence_quotes, evidence_ids, run_id
                        ) VALUES (
                            :cluster_id, :cluster_theme, :priority_score, :full_text,
                            :problem_statement, :goals, :non_goals, :proposed_solution,
                            :success_metrics, :user_stories, :open_questions, :evidence_quotes, :evidence_ids, :run_id
                        ) RETURNING id
                    """),
                    {
                        "cluster_id": cluster_id,
                        "cluster_theme": cluster_theme,
                        "priority_score": priority_score,
                        "full_text": full_text,
                        "problem_statement": problem_statement,
                        "goals": str(goals or ""),
                        "non_goals": str(non_goals or ""),
                        "proposed_solution": proposed_solution,
                        "success_metrics": str(success_metrics or ""),
                        "user_stories": str(user_stories or ""),
                        "open_questions": str(open_questions or ""),
                        "evidence_quotes": evidence_json,
                        "evidence_ids": evidence_ids_json,
                        "run_id": run_id
                    }
                )
                prd_db_ids[cluster_id] = new_prd.scalar()      # so each ticket set can point at its PRD
                saved_prds_count += 1

            # 2. Save Tickets
            for t in tickets:
                cluster_id = getattr(t, "cluster_id", 1)
                epic_summary = getattr(t, "epic_summary", "")
                epic_description = getattr(t, "epic_description", "")
                epic_priority = getattr(t, "epic_priority", "Medium")
                stories = getattr(t, "stories", [])
                stories_data = []
                for s in stories:
                    if hasattr(s, "model_dump"):
                        stories_data.append(s.model_dump())
                    elif isinstance(s, dict):
                        stories_data.append(s)
                    else:
                        stories_data.append({
                            "summary": getattr(s, "summary", ""),
                            "acceptance_criteria": getattr(s, "acceptance_criteria", []),
                            "story_points": getattr(s, "story_points", None),
                            "time_estimate": getattr(s, "time_estimate", None)
                        })

                conn.execute(
                    text("""
                        INSERT INTO generated_tickets (
                            cluster_id, prd_id, epic_summary, epic_description, epic_priority, stories, source_ids, run_id
                        ) VALUES (
                            :cluster_id, :prd_id, :epic_summary, :epic_description, :epic_priority, :stories, :source_ids, :run_id
                        )
                    """),
                    {
                        "cluster_id": cluster_id,
                        "prd_id": prd_db_ids.get(cluster_id),
                        "epic_summary": epic_summary,
                        "epic_description": epic_description,
                        "epic_priority": epic_priority,
                        "stories": json.dumps(stories_data),
                        "source_ids": json.dumps([int(i) for i in (getattr(t, "source_feedback_ids", []) or [])]),
                        "run_id": run_id
                    }
                )
                saved_tickets_count += 1

            # 3. Save Why-Build Docs (if any)
            if whybuild_docs:
                for wb in whybuild_docs:
                    c_id = getattr(wb, "cluster_id", 1)
                    # WhyBuildDoc stores its markdown in `content` (it has no full_text field)
                    wb_text = getattr(wb, "content", "") or getattr(wb, "full_text", "")
                    conn.execute(
                        text("""
                            INSERT INTO generated_whybuild (cluster_id, full_text, run_id)
                            VALUES (:cluster_id, :full_text, :run_id)
                        """),
                        {"cluster_id": c_id, "full_text": wb_text, "run_id": run_id}
                    )

            # 4. Save Conflict Report (if any)
            if conflict_report:
                has_conf = bool(getattr(conflict_report, "has_conflicts", False))
                summary = getattr(conflict_report, "summary", "")
                conflicts = getattr(conflict_report, "conflicts", [])
                conf_data = [c.model_dump() if hasattr(c, "model_dump") else c for c in conflicts]
                conn.execute(
                    text("""
                        INSERT INTO conflict_reports (run_id, summary, has_conflicts, conflicts_json)
                        VALUES (:run_id, :summary, :has_conflicts, :conflicts_json)
                    """),
                    {
                        "run_id": run_id,
                        "summary": summary,
                        "has_conflicts": has_conf,
                        "conflicts_json": json.dumps(conf_data)
                    }
                )

            conn.commit()
            logger.info(f"✅ Saved Stage 3 Deliverables for run '{run_id}': {saved_prds_count} PRDs, {saved_tickets_count} Ticket sets")
            return {"prds_saved": saved_prds_count, "tickets_saved": saved_tickets_count}
    except Exception as e:
        logger.error(f"Failed to save Stage 3 deliverables to database: {e}", exc_info=True)
        return {"prds_saved": 0, "tickets_saved": 0, "error": str(e)}


def json_col(raw, default):
    """
    Read a JSON column regardless of backend: Postgres JSONB returns Python lists/dicts, SQLite TEXT returns a
    string. Anything unusable yields `default` (never an exception, never a silent mis-parse).
    """
    import json
    if raw is None or raw == "":
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return default


def _json_list(raw) -> list:
    val = json_col(raw, [])
    return val if isinstance(val, list) else []


def save_run_feedback(run_id: str, rows: list[dict]) -> int:
    """Persist the (PII-masked) feedback rows of a run so every claim can be traced back to them."""
    if not rows:
        return 0
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(
                text("""INSERT INTO run_feedback (run_id, feedback_id, cluster_id, text, sentiment, source)
                        VALUES (:run_id, :feedback_id, :cluster_id, :text, :sentiment, :source)"""),
                [{"run_id": run_id, "feedback_id": r["feedback_id"], "cluster_id": r.get("cluster_id"),
                  "text": r["text"], "sentiment": r.get("sentiment"), "source": r.get("source")} for r in rows],
            )
            conn.commit()
        return len(rows)
    except Exception as e:
        logger.error(f"Failed to save run feedback for {run_id}: {e}")
        return 0


def get_run_feedback(run_id: str, cluster_id: int | None = None, ids: list[int] | None = None,
                     limit: int = 500, offset: int = 0, unassigned: bool = False) -> dict:
    """Feedback rows of a run (optionally one theme / specific ids), plus the total count."""
    engine = get_engine()
    where, params = "run_id = :run_id", {"run_id": run_id}
    if cluster_id is not None:
        where += " AND cluster_id = :cluster_id"
        params["cluster_id"] = cluster_id
    if unassigned:
        where += " AND cluster_id IS NULL"
    if ids:
        placeholders = ", ".join(f":i{n}" for n in range(len(ids)))
        where += f" AND feedback_id IN ({placeholders})"
        params.update({f"i{n}": int(v) for n, v in enumerate(ids)})
    try:
        with engine.connect() as conn:
            total = conn.execute(text(f"SELECT COUNT(*) FROM run_feedback WHERE {where}"), params).fetchone()[0]
            rows = conn.execute(
                text(f"""SELECT feedback_id, cluster_id, text, sentiment, source FROM run_feedback
                         WHERE {where} ORDER BY feedback_id ASC LIMIT :lim OFFSET :off"""),
                {**params, "lim": max(1, min(limit, 2000)), "off": max(0, offset)},
            ).fetchall()
        return {
            "total": int(total),
            "items": [{"id": r[0], "cluster_id": r[1], "text": r[2],
                       "sentiment": float(r[3]) if r[3] is not None else None, "source": r[4]} for r in rows],
        }
    except Exception as e:
        logger.error(f"Failed to read run feedback for {run_id}: {e}")
        return {"total": 0, "items": []}


def update_prd_text(run_id: str, cluster_id: int, full_text: str) -> bool:
    """PM edit of a PRD's markdown (the 'Modify' in Approve / Modify / Reject)."""
    engine = get_engine()
    with engine.connect() as conn:
        res = conn.execute(
            text("UPDATE generated_prds SET full_text = :t WHERE run_id = :r AND cluster_id = :c"),
            {"t": full_text, "r": run_id, "c": cluster_id},
        )
        conn.commit()
        return (res.rowcount or 0) > 0


def update_ticket_edits(run_id: str, cluster_id: int, epic_summary: str | None, story_edits: dict[int, dict]) -> bool:
    """Apply PM edits (epic title, story title / acceptance criteria by position) to the stored tickets."""
    import json
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, stories FROM generated_tickets WHERE run_id = :r AND cluster_id = :c"),
            {"r": run_id, "c": cluster_id},
        ).fetchone()
        if not row:
            return False
        stories = _json_list(row[1])
        for idx, edit_ in story_edits.items():
            if 0 <= idx < len(stories):
                if "summary" in edit_:
                    stories[idx]["summary"] = edit_["summary"]
                if "acceptance_criteria" in edit_:
                    stories[idx]["acceptance_criteria"] = edit_["acceptance_criteria"]
        if epic_summary is not None:
            conn.execute(text("UPDATE generated_tickets SET epic_summary = :e, stories = :s WHERE id = :id"),
                         {"e": epic_summary, "s": json.dumps(stories), "id": row[0]})
        else:
            conn.execute(text("UPDATE generated_tickets SET stories = :s WHERE id = :id"),
                         {"s": json.dumps(stories), "id": row[0]})
        conn.commit()
        return True


def get_saved_deliverables(run_id: str) -> dict:
    """Retrieve saved PRDs and tickets for a specific run from the database."""
    import json
    engine = get_engine()
    result = {"prds": [], "tickets": [], "whybuild_docs": [], "conflict_report": None}

    try:
        with engine.connect() as conn:
            # PRDs
            rows = conn.execute(
                text("SELECT id, cluster_id, cluster_theme, priority_score, full_text, problem_statement, goals, non_goals, proposed_solution, success_metrics, user_stories, open_questions, evidence_quotes, evidence_ids FROM generated_prds WHERE run_id = :run_id ORDER BY id ASC"),
                {"run_id": run_id}
            ).fetchall()
            for r in rows:
                m = r._mapping
                # Postgres JSONB columns come back as Python lists, SQLite TEXT as strings: handle both
                quotes = _json_list(m["evidence_quotes"])
                if not quotes and isinstance(m["evidence_quotes"], str) and m["evidence_quotes"].strip():
                    quotes = [m["evidence_quotes"]]
                result["prds"].append({
                    "id": m["id"],
                    "cluster_id": m["cluster_id"],
                    "cluster_theme": m["cluster_theme"] or f"Feature #{m['cluster_id']}",
                    "priority_score": float(m["priority_score"] or 0.0),
                    "full_text": m["full_text"] or "",
                    "problem_statement": m["problem_statement"] or "",
                    "goals": m["goals"] or "",
                    "non_goals": m["non_goals"] or "",
                    "proposed_solution": m["proposed_solution"] or "",
                    "success_metrics": m["success_metrics"] or "",
                    "user_stories": m["user_stories"] or "",
                    "open_questions": m["open_questions"] or "",
                    "evidence_quotes": quotes,
                    "evidence_ids": _json_list(m["evidence_ids"])
                })

            # Tickets
            t_rows = conn.execute(
                text("SELECT id, cluster_id, epic_summary, epic_description, epic_priority, stories, source_ids FROM generated_tickets WHERE run_id = :run_id ORDER BY id ASC"),
                {"run_id": run_id}
            ).fetchall()
            for r in t_rows:
                m = r._mapping
                stories = _json_list(m["stories"])   # JSONB -> list on Postgres, JSON text on SQLite
                result["tickets"].append({
                    "id": m["id"],
                    "cluster_id": m["cluster_id"],
                    "epic_summary": m["epic_summary"] or "",
                    "epic_description": m["epic_description"] or "",
                    "epic_priority": m["epic_priority"] or "Medium",
                    "stories": stories,
                    "source_feedback_ids": _json_list(m["source_ids"])
                })

            # Why-Build docs
            wb_rows = conn.execute(
                text("SELECT id, cluster_id, full_text FROM generated_whybuild WHERE run_id = :run_id ORDER BY id ASC"),
                {"run_id": run_id}
            ).fetchall()
            for r in wb_rows:
                m = r._mapping
                result["whybuild_docs"].append({
                    "id": m["id"], "cluster_id": m["cluster_id"], "content": m["full_text"] or ""
                })

            # Conflicts
            c_row = conn.execute(
                text("SELECT summary, has_conflicts, conflicts_json FROM conflict_reports WHERE run_id = :run_id LIMIT 1"),
                {"run_id": run_id}
            ).fetchone()
            if c_row:
                cm = c_row._mapping
                raw_conflicts = _json_list(cm["conflicts_json"])
                conflicts_list = []
                for item in raw_conflicts:
                    a_name = item.get("prd_a") or item.get("prd_a_theme") or ""
                    b_name = item.get("prd_b") or item.get("prd_b_theme") or ""
                    desc = item.get("description") or item.get("conflict_description") or ""
                    res = item.get("resolution") or item.get("recommended_resolution") or ""
                    conflicts_list.append({
                        "prd_a": a_name,
                        "prd_b": b_name,
                        "description": desc,
                        "resolution": res,
                        "prd_a_theme": a_name,
                        "prd_b_theme": b_name,
                        "conflict_description": desc,
                        "recommended_resolution": res
                    })
                result["conflict_report"] = {
                    "summary": cm["summary"] or "",
                    "has_conflicts": bool(cm["has_conflicts"]),
                    "conflicts": conflicts_list
                }
    except Exception as e:
        logger.error(f"Failed to fetch saved deliverables from database: {e}")

    return result


# ============================================================
# Secret handling: integration credentials are encrypted at rest
# ============================================================

SECRET_FIELDS = ("token", "access_token", "webhook_url", "api_key")
MASK = "********"
_ENC_PREFIX = "enc:v1:"


def _fernet():
    """Fernet cipher keyed from APP_ENCRYPTION_KEY (or derived from JWT_SECRET)."""
    import base64
    import hashlib
    from cryptography.fernet import Fernet

    raw = os.getenv("APP_ENCRYPTION_KEY") or os.getenv("JWT_SECRET") or "agentopm-dev-only-key"
    key = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_config(config: dict) -> str:
    """Serialize + encrypt an integration config dict for storage."""
    import json
    try:
        return _ENC_PREFIX + _fernet().encrypt(json.dumps(config).encode("utf-8")).decode("utf-8")
    except Exception as e:  # cryptography missing: never silently store plaintext
        logger.error(f"Could not encrypt integration config: {e}")
        raise


def decrypt_config(stored: str) -> dict:
    """Decrypt a stored config string. Also reads legacy plaintext JSON rows."""
    import json
    if not stored:
        return {}
    if stored.startswith('"' + _ENC_PREFIX):  # JSON-quoted ciphertext
        try:
            stored = json.loads(stored)
        except Exception:
            return {}
    if stored.startswith(_ENC_PREFIX):
        try:
            return json.loads(_fernet().decrypt(stored[len(_ENC_PREFIX):].encode("utf-8")).decode("utf-8"))
        except Exception as e:
            logger.error(f"Could not decrypt integration config (wrong APP_ENCRYPTION_KEY?): {e}")
            return {}
    try:
        return json.loads(stored)
    except Exception:
        return {}


def mask_integration_config(config: dict | None) -> dict | None:
    """Return a copy safe to send to a browser: secrets replaced by a mask."""
    if not config:
        return config
    safe = dict(config)
    for field in SECRET_FIELDS:
        if safe.get(field):
            safe[field] = MASK
    return safe


def save_project_integration(project_id: str, provider: str, config: dict, workspace_name: str = "") -> bool:
    """Save or update an integration for a project. Secrets are encrypted at rest."""
    import json
    engine = get_engine()
    config = dict(config or {})
    # A masked value from the UI means "keep the existing secret".
    if any(config.get(f) == MASK for f in SECRET_FIELDS):
        existing = get_project_integrations(project_id).get(provider) or {}
        for f in SECRET_FIELDS:
            if config.get(f) == MASK:
                if existing.get(f):
                    config[f] = existing[f]
                else:
                    config.pop(f, None)
    token = ""  # the plaintext token is never duplicated into its own column
    try:
        # JSON-quote the ciphertext so it is valid for both TEXT (SQLite) and JSONB (Postgres) columns
        config_str = json.dumps(encrypt_config(config))
    except Exception:
        return False
    try:
        with engine.connect() as conn:
            existing = conn.execute(
                text("SELECT id FROM project_integrations WHERE project_id = :project_id AND provider = :provider"),
                {"project_id": project_id, "provider": provider}
            ).fetchone()
            if existing:
                conn.execute(
                    text("UPDATE project_integrations SET access_token = :token, config_json = :config_json, workspace_name = :workspace_name WHERE id = :id"),
                    {"token": token, "config_json": config_str, "workspace_name": workspace_name, "id": existing[0]}
                )
            else:
                conn.execute(
                    text("""
                        INSERT INTO project_integrations (project_id, provider, access_token, config_json, workspace_name)
                        VALUES (:project_id, :provider, :token, :config_json, :workspace_name)
                    """),
                    {"project_id": project_id, "provider": provider, "token": token, "config_json": config_str, "workspace_name": workspace_name}
                )
            conn.commit()
            return True
    except Exception as e:
        logger.error(f"Failed to save integration for project {project_id}: {e}")
        return False


def get_project_integrations(project_id: str) -> dict:
    """Fetch all configured integrations for a project."""
    import json
    engine = get_engine()
    integrations = {"notion": None, "jira": None, "slack": None}
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("SELECT provider, access_token, config_json, workspace_name FROM project_integrations WHERE project_id = :project_id"),
                {"project_id": project_id}
            ).fetchall()
            for r in rows:
                m = r._mapping
                provider = m["provider"]
                raw = m["config_json"]
                if not isinstance(raw, str):  # Postgres JSONB comes back as a dict
                    raw = json.dumps(raw) if raw else ""
                conf = decrypt_config(raw)
                if not conf and m["access_token"]:
                    conf = {"token": m["access_token"]}
                if provider in integrations:
                    integrations[provider] = conf
    except Exception as e:
        logger.error(f"Failed to fetch integrations for project {project_id}: {e}")
    return integrations


def delete_project_integration(project_id: str, provider: str) -> bool:
    """Disconnect (delete) one integration of a project."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(
                text("DELETE FROM project_integrations WHERE project_id = :p AND provider = :prov"),
                {"p": project_id, "prov": provider},
            )
            conn.commit()
        return True
    except Exception as e:
        logger.error(f"Failed to delete integration {provider} for {project_id}: {e}")
        return False


# ============================================================
# Pipeline run registry (durable run_id -> project/user mapping)
# ============================================================

_RUN_JSON_FIELDS = {
    "summary": "summary_json",
    "ranked_backlog": "ranked_backlog_json",
    "output": "output_json",
}
_RUN_PLAIN_FIELDS = {"status", "stage", "error"}


def create_run_record(run_id: str, project_id: str, user_id: str, project_name: str = "") -> None:
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO pipeline_runs (run_id, project_id, user_id, project_name, status, stage)
                VALUES (:run_id, :project_id, :user_id, :project_name, 'running', 'stage1_ingestion')
            """),
            {"run_id": run_id, "project_id": project_id, "user_id": user_id, "project_name": project_name},
        )
        conn.commit()


def update_run_record(run_id: str, **fields) -> None:
    """Update status/stage/error and JSON blobs (summary, ranked_backlog, output) of a run."""
    import json
    sets, params = [], {"run_id": run_id}
    for key, value in fields.items():
        if key in _RUN_PLAIN_FIELDS:
            sets.append(f"{key} = :{key}")
            params[key] = None if value is None else str(value)[:4000]
        elif key in _RUN_JSON_FIELDS:
            col = _RUN_JSON_FIELDS[key]
            sets.append(f"{col} = :{col}")
            params[col] = json.dumps(value, default=str)
    if not sets:
        return
    sets.append("updated_at = CURRENT_TIMESTAMP")
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text(f"UPDATE pipeline_runs SET {', '.join(sets)} WHERE run_id = :run_id"), params)
            conn.commit()
    except Exception as e:
        logger.error(f"Failed to update run record {run_id}: {e}")


def get_run_record(run_id: str) -> Optional[dict]:
    import json
    engine = get_engine()
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("""SELECT run_id, project_id, user_id, project_name, status, stage, error,
                               summary_json, ranked_backlog_json, output_json, created_at
                        FROM pipeline_runs WHERE run_id = :run_id"""),
                {"run_id": run_id},
            ).fetchone()
    except Exception as e:
        logger.error(f"Failed to read run record {run_id}: {e}")
        return None
    if not row:
        return None
    m = row._mapping

    def _j(val, default):
        if val is None or val == "":
            return default
        if not isinstance(val, str):
            return val
        try:
            return json.loads(val)
        except Exception:
            return default

    return {
        "run_id": m["run_id"],
        "project_id": m["project_id"],
        "user_id": m["user_id"],
        "project_name": m["project_name"],
        "status": m["status"],
        "stage": m["stage"],
        "error": m["error"],
        "summary": _j(m["summary_json"], {}),
        "ranked_backlog": _j(m["ranked_backlog_json"], []),
        "output": _j(m["output_json"], {}),
        "created_at": str(m["created_at"]),
    }


def list_project_runs(project_id: str, limit: int = 20) -> list[dict]:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("""SELECT run_id, status, stage, created_at FROM pipeline_runs
                        WHERE project_id = :p ORDER BY created_at DESC LIMIT :n"""),
                {"p": project_id, "n": limit},
            ).fetchall()
        return [
            {"run_id": r[0], "status": r[1], "stage": r[2], "created_at": str(r[3])} for r in rows
        ]
    except Exception as e:
        logger.error(f"Failed to list runs for {project_id}: {e}")
        return []


def count_active_runs(user_id: str) -> int:
    """Number of runs of this user that are currently executing (cost / DoS guard)."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT COUNT(*) FROM pipeline_runs WHERE user_id = :u AND status IN ('running', 'resuming')"),
                {"u": user_id},
            ).fetchone()
        return int(row[0]) if row else 0
    except Exception as e:
        logger.error(f"Failed to count active runs: {e}")
        return 0


def claim_run_for_review(run_id: str) -> bool:
    """
    Atomically move a run awaiting_review -> resuming. Returns True for exactly one caller,
    so a double-click or replayed request can never publish the same run twice.
    """
    engine = get_engine()
    with engine.connect() as conn:
        res = conn.execute(
            text("""UPDATE pipeline_runs SET status = 'resuming', updated_at = CURRENT_TIMESTAMP
                    WHERE run_id = :r AND status = 'awaiting_review'"""),
            {"r": run_id},
        )
        conn.commit()
        return (res.rowcount or 0) == 1


def write_audit(user_id: str | None, action: str, project_id: str | None = None,
                run_id: str | None = None, detail: str = "") -> None:
    """Append one audit record. Never raises: auditing must not break the action it records."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(
                text("""INSERT INTO audit_log (user_id, project_id, run_id, action, detail)
                        VALUES (:u, :p, :r, :a, :d)"""),
                {"u": user_id, "p": project_id, "r": run_id, "a": action[:80], "d": (detail or "")[:1500]},
            )
            conn.commit()
    except Exception as e:
        logger.error(f"Audit write failed ({action}): {e}")


def get_audit(project_id: str, limit: int = 100) -> list[dict]:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("""SELECT ts, user_id, run_id, action, detail FROM audit_log
                        WHERE project_id = :p ORDER BY id DESC LIMIT :n"""),
                {"p": project_id, "n": max(1, min(limit, 500))},
            ).fetchall()
        return [{"ts": str(r[0]), "user_id": r[1], "run_id": r[2], "action": r[3], "detail": r[4]} for r in rows]
    except Exception as e:
        logger.error(f"Audit read failed: {e}")
        return []


def mark_interrupted_runs() -> int:
    """On server start: runs left 'running' can never finish (their thread died)."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            res = conn.execute(
                text("""UPDATE pipeline_runs SET status = 'error',
                        error = 'Server restarted while this run was processing. Please start a new run.'
                        WHERE status IN ('running', 'resuming')""")
            )
            conn.commit()
            return res.rowcount or 0
    except Exception as e:
        logger.error(f"Failed to mark interrupted runs: {e}")
        return 0


# ============================================================
# Ownership checks (multi-tenant authorization)
# ============================================================

def get_project_owner(project_id: str) -> Optional[str]:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT user_id FROM projects WHERE id = :id"), {"id": project_id}).fetchone()
        return str(row[0]) if row else None
    except Exception as e:
        logger.error(f"Failed to look up project owner: {e}")
        return None


def delete_project_and_data(project_id: str) -> dict:
    """Delete a workspace and everything scoped to it (runs, deliverables, memory, secrets)."""
    engine = get_engine()
    counts = {"runs": 0}
    with engine.connect() as conn:
        run_ids = [r[0] for r in conn.execute(
            text("SELECT run_id FROM pipeline_runs WHERE project_id = :p"), {"p": project_id}
        ).fetchall()]
        for rid in run_ids:
            for table in ("generated_prds", "generated_tickets", "generated_whybuild",
                          "conflict_reports", "feedback_items", "usage_data", "clusters", "project_hld_docs", "run_feedback"):
                conn.execute(text(f"DELETE FROM {table} WHERE run_id = :rid"), {"rid": rid})
        counts["runs"] = len(run_ids)
        conn.execute(text("DELETE FROM audit_log WHERE project_id = :p"), {"p": project_id})
        conn.execute(text("DELETE FROM project_hld_docs WHERE project_id = :p"), {"p": project_id})
        conn.execute(text("DELETE FROM pipeline_runs WHERE project_id = :p"), {"p": project_id})
        conn.execute(text("DELETE FROM decisions_precedents WHERE project_id = :p"), {"p": project_id})
        conn.execute(text("DELETE FROM project_integrations WHERE project_id = :p"), {"p": project_id})
        conn.execute(text("DELETE FROM projects WHERE id = :p"), {"p": project_id})
        conn.commit()
    return counts


if __name__ == "__main__":
    import sys
    if "--reset" in sys.argv:
        reset_all_data()
        print("Database successfully wiped and reset.")
    else:
        create_tables()
        print(f"Database initialized. Engine: {get_engine().url}")
