# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: The web server (FastAPI). It is the front door of the backend: sign-up/login, workspaces,
#       uploading feedback, starting a run, polling progress, the review decision, publishing.
# WHY: The frontend and any client can only reach the pipeline through these routes, so this is
#      also where login checks, rate limits, upload limits and security headers are enforced.
# WORKS WITH: Calls pipeline/graph.py to run the 5 stages, services/security.py + auth.py for who-
#             may-do-what, services/database.py for storage, and is called by the Next.js frontend
#             (frontend/src/lib/http.ts).
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
main.py — API Gateway: Auth, Workspaces, Prioritization & Pipeline Orchestrator
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend Lead) & Hassan Irfan (AI/LLM Lead)
Subsystem: Core FastAPI Web Server & LangGraph Lifecycle Gateway
Standards Alignment:
  - EU AI Act Article 14 (Stage 4 Human-in-the-Loop Review Enforcement)
  - OWASP Top 10 for LLM (LLM06 Excessive Agency, LLM08 Multi-Tenant Vector Namespacing,
    LLM10 Unbounded Consumption)
  - OWASP API Top 10 (BOLA, broken auth, SSRF, resource consumption)
  - NIST AI RMF (Map, Measure, Manage)
  - Pakistan PECA & Draft PDPB 2023 (PII Protection & Data Minimization)

Security model
  * Every route except /health, /api/auth/signup and /api/auth/login requires a Bearer JWT.
  * A caller can only touch workspaces they own, and runs that belong to those workspaces.
    Foreign and unknown ids both answer 404 (no enumeration).
  * Run state is persisted in the `pipeline_runs` table and LangGraph checkpoints are stored
    in SQLite, so a restart never loses a run waiting at the human review gate.
  * Integration secrets are encrypted at rest and never returned by the API.

Run:  uvicorn src.main:app --reload --port 8000     Swagger: http://127.0.0.1:8000/docs
========================================================================================
"""

import os
import re
import uuid
import logging
import shutil
from typing import Optional

from dotenv import load_dotenv

# Load environment variables FIRST
load_dotenv()

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError

from langgraph.types import Command

from src.config import settings
from src.pipeline.graph import build_pipeline
from src.pipeline.stage2_analysis.rice_ahp import (
    AHPMatrixInput,
    AHPWeights,
    PRIORITY_PRESETS,
    RICEScores,
    compute_ahp_composite_priority,
    compute_ahp_weights,
)
from src.services.auth import (
    create_access_token,
    create_project,
    create_user,
    get_user_by_email,
    get_user_projects,
    hash_password,
    password_needs_upgrade,
    update_password_hash,
    validate_password_strength,
    verify_password,
)
from src.services.database import (
    MASK,
    claim_run_for_review,
    count_active_runs,
    create_run_record,
    create_tables,
    delete_project_and_data,
    delete_project_integration,
    get_project_integrations,
    get_audit,
    get_run_feedback,
    get_saved_deliverables,
    list_project_runs,
    mark_interrupted_runs,
    mask_integration_config,
    save_project_integration,
    update_prd_text,
    update_run_record,
    update_ticket_edits,
    write_audit,
)
from src.services.guardrails import check_consumption_limits
from src.services import warmup
from src.services.progress import get_stage, update_stage
from src.services.security import (
    JIRA_ALLOWED_SUFFIXES,
    assert_project_access,
    auth_limiter,
    client_ip,
    current_user,
    enforce_limit,
    require_project,
    require_run,
    run_limiter,
    validate_outbound_url,
)

# ============================================================
# App Setup
# ============================================================

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AgentoPM API",
    description="AI-powered product feedback → development tasks pipeline",
    version="0.3.0",
)

# CORS: explicit origins only (the Next.js dev server proxies /api/backend, so same-origin
# browsers never need CORS; this list serves direct API clients and deployed frontends).
_cors_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


# Compiled LangGraph pipeline (built at startup)
pipeline = None

ALLOWED_UPLOAD_EXTENSIONS = {".csv", ".txt", ".md", ".markdown", ".docx", ".pdf", ".xlsx", ".xls"}
MAX_FILES_PER_RUN = 10
MAX_CONCURRENT_RUNS_PER_USER = 2
VALID_CLUSTER_DECISIONS = {"APPROVED", "REJECTED", "DEFERRED"}


# ============================================================
# Request/Response Models
# ============================================================

class SignupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    username: str = Field(..., min_length=2, max_length=60)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=128)


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    context: str = Field("", max_length=4000)


class PipelineRunResponse(BaseModel):
    run_id: str
    status: str
    message: str


class ReviewRequest(BaseModel):
    decision: str = "approved"  # overall: "approved" | "rejected"
    decisions: Optional[dict[str, str]] = None  # per-cluster: cluster_id -> APPROVED/REJECTED/DEFERRED
    reasons: Optional[dict[str, str]] = None    # per-cluster: why it was rejected / deferred (remembered)

    @field_validator("decision")
    @classmethod
    def _decision_ok(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if v not in ("approved", "rejected"):
            raise ValueError("decision must be 'approved' or 'rejected'")
        return v

    @field_validator("reasons")
    @classmethod
    def _reasons_ok(cls, v):
        if v is None:
            return v
        return {str(k): str(val).strip()[:500] for k, val in v.items() if str(val).strip()}

    @field_validator("decisions")
    @classmethod
    def _decisions_ok(cls, v):
        if v is None:
            return v
        if len(v) > 100:
            raise ValueError("too many cluster decisions")
        clean = {}
        for key, val in v.items():
            val_up = str(val).strip().upper()
            if val_up not in VALID_CLUSTER_DECISIONS:
                raise ValueError(f"invalid decision '{val}' (use APPROVED, REJECTED or DEFERRED)")
            clean[str(key)] = val_up
        return clean


class IntegrationConfigRequest(BaseModel):
    provider: str
    config: dict
    workspace_name: Optional[str] = Field("", max_length=255)

    @field_validator("provider")
    @classmethod
    def _provider_ok(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if v not in ("jira", "notion", "slack"):
            raise ValueError("provider must be jira, notion or slack")
        return v


class IntegrationTestRequest(BaseModel):
    provider: str
    config: dict


class OnDemandPublishRequest(BaseModel):
    approved_cluster_ids: Optional[list[int]] = None


class HealthResponse(BaseModel):
    status: str
    groq_configured: bool
    model: str
    version: str
    models_ready: bool = True


# ============================================================
# Auth
# ============================================================

@app.post("/api/auth/signup")
async def signup(req: SignupRequest, request: Request):
    """Create an account and its first workspace."""
    enforce_limit(auth_limiter, f"signup:{client_ip(request)}", "sign-up attempts")
    weak = validate_password_strength(req.password)
    if weak:
        raise HTTPException(status_code=422, detail=weak)

    if get_user_by_email(req.email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    try:
        user = create_user(req.email, req.username, hash_password(req.password))
    except IntegrityError:
        raise HTTPException(status_code=409, detail="That email or username is already taken.")

    default_proj = create_project(
        user["id"], f"{user['username']}'s Product Workspace", f"Default workspace for {user['username']}"
    )
    token = create_access_token({"sub": user["id"], "email": user["email"]})
    return {"token": token, "user": user, "projects": [default_proj]}


@app.post("/api/auth/login")
async def login(req: LoginRequest, request: Request):
    """Sign in. Rate limited per client IP to slow credential stuffing."""
    enforce_limit(auth_limiter, f"login:{client_ip(request)}", "sign-in attempts")
    user = get_user_by_email(req.email)
    # Same error for unknown email and wrong password (no account enumeration)
    if not user or not verify_password(req.password, user["password_hash"]):
        write_audit(user["id"] if user else None, "login_failed", detail=f"ip={client_ip(request)}")
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if password_needs_upgrade(user["password_hash"]):
        update_password_hash(user["id"], hash_password(req.password))
    write_audit(user["id"], "login", detail=f"ip={client_ip(request)}")

    token = create_access_token({"sub": user["id"], "email": user["email"]})
    return {
        "token": token,
        "user": {"id": user["id"], "email": user["email"], "username": user["username"]},
        "projects": get_user_projects(user["id"]),
    }


@app.get("/api/auth/me")
async def whoami(user: dict = Depends(current_user)):
    """Validate the stored session and return the current user."""
    return {"user": user}


# ============================================================
# Projects / Workspaces
# ============================================================

@app.get("/api/projects")
async def list_projects(user: dict = Depends(current_user)):
    """The caller's own workspaces (identity comes from the token, never from a query param)."""
    return get_user_projects(user["id"])


@app.post("/api/projects")
async def create_new_project(req: ProjectCreateRequest, user: dict = Depends(current_user)):
    return create_project(user["id"], req.name, req.context)


@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: str, user: dict = Depends(require_project)):
    """Delete a workspace and ALL data scoped to it (runs, deliverables, memory, secrets, vectors)."""
    counts = delete_project_and_data(project_id)
    write_audit(user["id"], "project_deleted", project_id=project_id, detail=str(counts))
    # Best-effort cleanup of the tenant's vector namespace and uploaded files
    try:
        from src.services.vector_store import clear_collection

        clear_collection(namespace=f"proj_{project_id}")
    except Exception as e:
        logger.warning(f"Could not purge vector namespace for {project_id}: {e}")
    try:
        from src.services.precedent_store import get_precedent_store

        get_precedent_store().clear_project_precedents(project_id)
    except Exception as e:
        logger.warning(f"Could not purge local precedents for {project_id}: {e}")
    return {"deleted": project_id, "status": "ok", **counts}


@app.get("/api/projects/{project_id}/runs")
async def project_runs(project_id: str, user: dict = Depends(require_project)):
    return {"project_id": project_id, "runs": list_project_runs(project_id)}


# ============================================================
# Integrations (Jira / Notion / Slack)
# ============================================================

def extract_notion_database_id(raw: str) -> str:
    """Accept a pasted Notion URL or id and return the 32-hex database id (or the input unchanged)."""
    raw = (raw or "").strip()
    m = re.search(r"(?<![0-9a-fA-F])([0-9a-fA-F]{32})(?![0-9a-fA-F])", raw)
    if m:
        return m.group(1).lower()
    m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", raw)
    return m.group(1).replace("-", "").lower() if m else raw


def _validate_integration_config(provider: str, config: dict) -> dict:
    """Shape + SSRF validation for stored integration configs. Returns the cleaned config."""
    cfg = {k: (v.strip() if isinstance(v, str) else v) for k, v in (config or {}).items()}
    if any(isinstance(v, str) and len(v) > 2048 for v in cfg.values()):
        raise HTTPException(status_code=422, detail="A configuration value is too long.")

    if provider == "jira" and cfg.get("url"):
        extra = tuple(s.strip() for s in os.getenv("EXTRA_JIRA_HOST_SUFFIXES", "").split(",") if s.strip())
        try:
            cfg["url"] = validate_outbound_url(cfg["url"], JIRA_ALLOWED_SUFFIXES + extra)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=f"Jira URL rejected: {e}")
        if cfg.get("project_key"):
            cfg["project_key"] = cfg["project_key"].upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,19}", cfg["project_key"]):
                raise HTTPException(status_code=422, detail="Jira project key looks invalid (e.g. PROD).")
    if provider == "notion" and cfg.get("database_id"):
        cfg["database_id"] = extract_notion_database_id(cfg["database_id"])
    if provider == "slack" and cfg.get("webhook_url"):
        if not cfg["webhook_url"].startswith("https://hooks.slack.com/"):
            raise HTTPException(status_code=422, detail="Slack webhook must start with https://hooks.slack.com/")
    return cfg


@app.get("/api/projects/{project_id}/integrations")
async def get_integrations(project_id: str, user: dict = Depends(require_project)):
    """Saved integrations. Secrets are masked: the browser never receives stored tokens."""
    stored = get_project_integrations(project_id)
    return {prov: mask_integration_config(cfg) for prov, cfg in stored.items()}


@app.post("/api/projects/{project_id}/integrations")
async def save_integration(project_id: str, req: IntegrationConfigRequest, user: dict = Depends(require_project)):
    cfg = _validate_integration_config(req.provider, req.config)
    if not save_project_integration(project_id, req.provider, cfg, req.workspace_name or ""):
        raise HTTPException(status_code=500, detail="Failed to save integration")
    write_audit(user["id"], "integration_connected", project_id=project_id, detail=req.provider)
    return {"status": "success", "provider": req.provider}


@app.delete("/api/projects/{project_id}/integrations/{provider}")
async def disconnect_integration(project_id: str, provider: str, user: dict = Depends(require_project)):
    if provider not in ("jira", "notion", "slack"):
        raise HTTPException(status_code=404, detail="Unknown provider.")
    delete_project_integration(project_id, provider)
    write_audit(user["id"], "integration_disconnected", project_id=project_id, detail=provider)
    return {"status": "disconnected", "provider": provider}


def _resolve_test_config(project_id: str, provider: str, config: dict) -> dict:
    """Allow testing with the already-saved secret when the UI sends the mask."""
    cfg = dict(config or {})
    if any(v == MASK for v in cfg.values()):
        saved = get_project_integrations(project_id).get(provider) or {}
        for k, v in list(cfg.items()):
            if v == MASK:
                cfg[k] = saved.get(k, "")
    return cfg


@app.post("/api/projects/{project_id}/integrations/test")
async def test_integration(project_id: str, req: IntegrationTestRequest, user: dict = Depends(require_project)):
    """Test connection live against Jira or Notion; syntax-check for Slack."""
    import requests

    provider = req.provider.lower()
    config = _resolve_test_config(project_id, provider, req.config)

    if provider == "jira":
        email = (config.get("email") or "").strip()
        token = (config.get("token") or "").strip()
        pkey = (config.get("project_key") or "").strip().upper()
        if not all([config.get("url"), email, token, pkey]):
            return {"success": False, "message": "Missing Jira URL, Email, API Token, or Project Key."}
        try:
            cfg = _validate_integration_config("jira", {**config, "project_key": pkey})
            from requests.auth import HTTPBasicAuth

            res = requests.get(
                f"{cfg['url']}/rest/api/3/project/{pkey}",
                auth=HTTPBasicAuth(email, token),
                headers={"Content-Type": "application/json"},
                timeout=10,
                allow_redirects=False,
            )
            if res.status_code == 200:
                pdata = res.json()
                names = {str(t.get("name", "")).lower() for t in pdata.get("issueTypes", [])}
                msg = f"Connected to Jira. Project: {pdata.get('name', pkey)} ({pkey})."
                missing = [n for n in ("epic", "story") if names and n not in names]
                if missing:
                    return {"success": True, "warning": True,
                            "message": msg + " Heads-up: this project has no "
                                       + " / ".join(m.capitalize() for m in missing)
                                       + " issue type, so publishing will fail. In Jira: Project settings → "
                                         "Issue types → add Epic and Story (or use a Scrum/Kanban template project)."}
                return {"success": True, "message": msg + " Epics and Stories are available."}
            if res.status_code == 401:
                return {"success": False, "message": "Atlassian rejected the email/token (401). Use the email you log in with and a fresh API token from id.atlassian.com → Security → API tokens."}
            if res.status_code == 404:
                return {"success": False, "message": f"Project key '{pkey}' was not found, or this account can't see it. The key is the short code before the issue number (e.g. KAN in KAN-12)."}
            return {"success": False, "message": f"Jira answered with status {res.status_code}."}
        except HTTPException as e:
            return {"success": False, "message": str(e.detail)}
        except Exception as e:
            return {"success": False, "message": f"Could not reach Jira: {type(e).__name__}"}

    if provider == "notion":
        token = (config.get("token") or "").strip()
        if not token:
            return {"success": False, "message": "Missing Notion Internal Integration Secret."}
        try:
            res = requests.get(
                "https://api.notion.com/v1/users/me",
                headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28"},
                timeout=10,
            )
            if res.status_code == 200:
                bot = res.json().get("name", "AgentoPM")
                db_id = extract_notion_database_id(config.get("database_id") or "")
                if not db_id:
                    return {"success": True, "warning": True,
                            "message": f"Token accepted (bot '{bot}'). Now add the database ID, then test again."}
                dres = requests.get(f"https://api.notion.com/v1/databases/{db_id}",
                                    headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28"}, timeout=10)
                if dres.status_code == 200:
                    props = dres.json().get("properties", {})
                    title_props = [k for k, v in props.items() if v.get("type") == "title"]
                    if title_props and title_props[0] != "Name":
                        return {"success": True, "warning": True,
                                "message": f"Connected, but the title column is called '{title_props[0]}'. "
                                           "Rename it to 'Name' in Notion or pages will fail to create."}
                    return {"success": True, "message": f"Connected to Notion as '{bot}' and the database is shared with it."}
                if dres.status_code in (404, 403):
                    return {"success": False,
                            "message": "The token works, but it cannot see that database. In Notion open the database → "
                                       "⋯ menu → Connections → add your integration. Also check the database ID."}
                return {"success": False, "message": f"Notion answered with status {dres.status_code} for the database."}
            if res.status_code == 401:
                return {"success": False, "message": "Invalid Notion token (401). Copy the Internal Integration Secret again from notion.so/my-integrations."}
            return {"success": False, "message": f"Notion answered with status {res.status_code}."}
        except Exception as e:
            return {"success": False, "message": f"Could not reach Notion: {type(e).__name__}"}

    if provider == "slack":
        webhook = (config.get("webhook_url") or "").strip()
        if not webhook.startswith("https://hooks.slack.com/"):
            return {"success": False, "message": "Invalid Slack webhook URL (must begin with https://hooks.slack.com/)."}
        return {
            "success": True,
            "message": "Webhook URL format is valid. Slack cannot be verified without posting; "
                       "the first broadcast after you approve a run will confirm delivery.",
        }

    return {"success": False, "message": f"Unsupported provider: {provider}"}


# ============================================================
# Precedents (institutional memory)
# ============================================================

@app.get("/api/projects/{project_id}/precedents")
async def get_project_precedents_endpoint(project_id: str, user: dict = Depends(require_project)):
    from src.services.precedent_store import get_precedent_store

    return {"project_id": project_id, "precedents": get_precedent_store().get_project_precedents(project_id)}


@app.delete("/api/projects/{project_id}/precedents")
async def clear_project_precedents_endpoint(project_id: str, user: dict = Depends(require_project)):
    from src.services.precedent_store import get_precedent_store

    get_precedent_store().clear_project_precedents(project_id)
    return {"success": True, "message": "Precedent history cleared for this workspace."}


# ============================================================
# Deliverables / Health
# ============================================================

@app.get("/api/runs/{run_id}/deliverables")
async def get_run_deliverables(run_id: str, run: dict = Depends(require_run)):
    """All generated PRDs, tickets, why-build docs and the conflict report for a run."""
    return get_saved_deliverables(run_id)


class PRDEditRequest(BaseModel):
    full_text: str = Field(..., min_length=20, max_length=40000)


class StoryEdit(BaseModel):
    index: int = Field(..., ge=0, le=50)
    summary: Optional[str] = Field(None, min_length=3, max_length=250)
    acceptance_criteria: Optional[list[str]] = Field(None, max_length=15)

    @field_validator("acceptance_criteria")
    @classmethod
    def _ac_ok(cls, v):
        return None if v is None else [a.strip()[:500] for a in v if a.strip()]


class TicketEditRequest(BaseModel):
    epic_summary: Optional[str] = Field(None, min_length=3, max_length=250)
    stories: list[StoryEdit] = Field(default_factory=list, max_length=20)


def _require_editable(run: dict) -> None:
    if run["status"] != "awaiting_review":
        raise HTTPException(status_code=409, detail="Edits are only possible while the run is waiting for your review.")


@app.patch("/api/runs/{run_id}/prds/{cluster_id}")
async def edit_prd(run_id: str, cluster_id: int, req: PRDEditRequest, run: dict = Depends(require_run)):
    """The 'Modify' in Approve / Modify / Reject: the PM corrects the PRD before it can be published."""
    _require_editable(run)
    if not update_prd_text(run_id, cluster_id, req.full_text):
        raise HTTPException(status_code=404, detail="PRD not found for this run.")
    write_audit(run["user_id"], "prd_edited", project_id=run["project_id"], run_id=run_id,
                detail=f"cluster={cluster_id}; chars={len(req.full_text)}")
    return {"status": "saved", "cluster_id": cluster_id}


@app.patch("/api/runs/{run_id}/tickets/{cluster_id}")
async def edit_tickets(run_id: str, cluster_id: int, req: TicketEditRequest, run: dict = Depends(require_run)):
    """Edit the epic title and story titles / acceptance criteria before approval."""
    _require_editable(run)
    edits = {}
    for s_ in req.stories:
        e = {}
        if s_.summary is not None:
            e["summary"] = s_.summary.strip()
        if s_.acceptance_criteria is not None:
            e["acceptance_criteria"] = s_.acceptance_criteria
        if e:
            edits[s_.index] = e
    if not update_ticket_edits(run_id, cluster_id, req.epic_summary.strip() if req.epic_summary else None, edits):
        raise HTTPException(status_code=404, detail="Tickets not found for this run.")
    write_audit(run["user_id"], "tickets_edited", project_id=run["project_id"], run_id=run_id,
                detail=f"cluster={cluster_id}; stories_changed={sorted(edits)}; epic_changed={bool(req.epic_summary)}")
    return {"status": "saved", "cluster_id": cluster_id}


@app.get("/api/runs/{run_id}/feedback")
async def get_run_feedback_rows(run_id: str, cluster_id: Optional[int] = None, unassigned: bool = False,
                                limit: int = 500, offset: int = 0, run: dict = Depends(require_run)):
    """
    The original (PII-masked) feedback rows of a run, optionally for one theme. This is what every
    PRD quote, epic and story points back to via its F<id>.
    """
    return get_run_feedback(run_id, cluster_id=cluster_id, unassigned=unassigned, limit=limit, offset=offset)


def _csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @ at the start of a cell)."""
    text_ = "" if value is None else str(value)
    return "'" + text_ if text_[:1] in ("=", "+", "-", "@", "\t", "\r") else text_


def build_traceability(run_id: str) -> list[dict]:
    """One row per (theme, story): theme -> PRD -> epic -> story -> the exact customer feedback behind it."""
    d = get_saved_deliverables(run_id)
    prds = {p["cluster_id"]: p for p in d["prds"]}
    all_ids = sorted({i for t in d["tickets"] for i in (t.get("source_feedback_ids") or [])
                      + [x for st in t["stories"] for x in (st.get("source_feedback_ids") or [])]
                      + (prds.get(t["cluster_id"], {}).get("evidence_ids") or [])})
    lookup = {r["id"]: r["text"] for r in get_run_feedback(run_id, ids=all_ids, limit=2000)["items"]} if all_ids else {}
    rows = []
    for t in d["tickets"]:
        prd = prds.get(t["cluster_id"], {})
        stories = t["stories"] or [{}]
        for st in stories:
            ids = st.get("source_feedback_ids") or t.get("source_feedback_ids") or []
            rows.append({
                "theme_id": t["cluster_id"],
                "theme": prd.get("cluster_theme", ""),
                "prd_priority": prd.get("priority_score"),
                "epic": t.get("epic_summary", ""),
                "story": st.get("summary", ""),
                "story_points": st.get("story_points"),
                "estimate_basis": "AI rubric vs architecture doc" if st.get("story_points") else "not estimated",
                "feedback_ids": [f"F{i}" for i in ids],
                "feedback_quotes": [lookup.get(i, "") for i in ids[:5]],
                "prd_evidence_ids": [f"F{i}" for i in (prd.get("evidence_ids") or [])],
            })
    return rows


@app.get("/api/runs/{run_id}/traceability")
async def run_traceability(run_id: str, format: str = "json", run: dict = Depends(require_run)):
    """
    The traceability matrix: every story -> the real customer feedback it came from.
    `?format=csv` downloads it for audits / spreadsheets (formula-injection safe).
    """
    rows = build_traceability(run_id)
    if format != "csv":
        return {"run_id": run_id, "rows": rows}
    import csv
    import io
    from fastapi.responses import Response

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Theme ID", "Theme", "PRD priority", "Epic", "Story", "Story points", "Estimate basis",
                "Feedback ids", "Customer quotes", "PRD evidence ids"])
    for r in rows:
        w.writerow([_csv_safe(r["theme_id"]), _csv_safe(r["theme"]), _csv_safe(r["prd_priority"]), _csv_safe(r["epic"]),
                    _csv_safe(r["story"]), _csv_safe(r["story_points"]), _csv_safe(r["estimate_basis"]),
                    _csv_safe(", ".join(r["feedback_ids"])), _csv_safe(" || ".join(r["feedback_quotes"])),
                    _csv_safe(", ".join(r["prd_evidence_ids"]))])
    return Response(content="\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="traceability_{run_id}.csv"'})


@app.get("/api/projects/{project_id}/audit")
async def project_audit(project_id: str, user: dict = Depends(require_project)):
    """Append-only log of reviews, publishes, connections and sign-ins for this workspace."""
    return {"project_id": project_id, "events": get_audit(project_id)}


@app.get("/health", response_model=HealthResponse)
async def health_check():
    groq_ok = bool(settings.GROQ_API_KEY and settings.GROQ_API_KEY != "your-groq-api-key-here")
    return HealthResponse(
        status="healthy" if groq_ok else "degraded",
        groq_configured=groq_ok,
        model=settings.GROQ_MODEL,
        version="0.3.0",
        models_ready=warmup.is_ready(),
    )


# ============================================================
# Pipeline run
# ============================================================

def _safe_filename(raw: str, index: int) -> str:
    """Strip any path component and unsafe characters (path-traversal defence)."""
    base = os.path.basename((raw or "upload").replace("\\", "/"))
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip(".") or "upload"
    return f"{index:02d}_{base[:100]}"


@app.post("/pipeline/run", response_model=PipelineRunResponse)
async def start_pipeline_run(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    project_name: str = Form(default="My Project", max_length=120),
    project_context: str = Form(default="", max_length=4000),
    project_id: str = Form(...),
    priority_focus: str = Form(default="balanced"),
    user: dict = Depends(current_user),
):
    """
    Start a pipeline run for a workspace you own. Stages 1→3 run, then the pipeline
    pauses at the Stage 4 human review gate; nothing is published until you approve.
    """
    assert_project_access(project_id, user)
    if priority_focus not in PRIORITY_PRESETS:
        raise HTTPException(status_code=422, detail="Unknown priority focus.")
    enforce_limit(run_limiter, f"run:{user['id']}", "pipeline runs")
    if count_active_runs(user["id"]) >= MAX_CONCURRENT_RUNS_PER_USER:
        raise HTTPException(status_code=429, detail="You already have runs in progress. Wait for one to finish.")
    if not files or len(files) > MAX_FILES_PER_RUN:
        raise HTTPException(status_code=422, detail=f"Upload between 1 and {MAX_FILES_PER_RUN} files.")

    run_id = f"run_{uuid.uuid4().hex[:12]}"
    upload_dir = os.path.join("data", "uploads", run_id)
    os.makedirs(upload_dir, exist_ok=True)

    max_bytes = 25 * 1024 * 1024
    saved_paths: list[str] = []
    try:
        for i, file in enumerate(files):
            ext = os.path.splitext(file.filename or "")[1].lower()
            if ext not in ALLOWED_UPLOAD_EXTENSIONS:
                raise HTTPException(
                    status_code=415,
                    detail=f"'{file.filename}': unsupported file type. Allowed: "
                           f"{', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}",
                )
            content = await file.read(max_bytes + 1)  # never buffer more than the limit
            is_ok, reason = check_consumption_limits(file_size_bytes=len(content))
            if not is_ok:
                raise HTTPException(status_code=413, detail=reason)
            file_path = os.path.join(upload_dir, _safe_filename(file.filename, i))
            with open(file_path, "wb") as f:
                f.write(content)
            saved_paths.append(file_path)
            logger.info(f"Saved upload: {os.path.basename(file_path)} ({len(content)} bytes)")
    except HTTPException:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise

    initial_state = {
        "uploaded_files": saved_paths,
        "project_name": project_name.strip() or "My Project",
        "project_context": project_context.strip(),
        "project_id": project_id,
        "run_id": run_id,
        "ahp_matrix": PRIORITY_PRESETS[priority_focus],
        "errors": [],
    }
    create_run_record(run_id, project_id, user["id"], initial_state["project_name"])
    background_tasks.add_task(_run_pipeline_background, run_id, initial_state)

    return PipelineRunResponse(
        run_id=run_id,
        status="running",
        message=f"Pipeline started. Processing {len(saved_paths)} file(s).",
    )


# ============================================================
# Status
# ============================================================

def _serialize_ranked_backlog(s2) -> list[dict]:
    """Flatten Stage 2 clusters (with RICE + AHP components) into JSON for persistence."""
    out = []
    for i, c in enumerate(s2.clusters):
        out.append({
            "rank": i + 1,
            "id": getattr(c, "id", i + 1),
            "cluster_id": getattr(c, "id", i + 1),
            "theme": c.theme_name,
            "description": getattr(c, "description", ""),
            "priority_score": c.priority_score,
            "mention_count": c.mention_count,
            "usage_label": c.usage_label.value,
            "business_impact": c.business_impact.value,
            "keywords": list(c.keywords[:5]),
            "reach_score": getattr(c, "reach_score", 0.0),
            "impact_score": getattr(c, "impact_score", 0.0),
            "confidence_score": getattr(c, "confidence_score", 0.0),
            "effort_score": getattr(c, "effort_score", 0.0),
            "base_rice_score": getattr(c, "base_rice_score", 0.0),
            "ahp_priority_score": getattr(c, "ahp_priority_score", c.priority_score),
            "distinct_count": getattr(c, "distinct_count", 0),
            "coherence": getattr(c, "coherence", 0.0),
            "confidence_parts": getattr(c, "confidence_parts", {}),
            "effort_source": getattr(c, "effort_source", "heuristic"),
            "matched_feature": getattr(c, "matched_feature", None),
            "usage_users": getattr(c, "usage_users", None),
            "usage_error_rate": getattr(c, "usage_error_rate", None),
        })
    return out


@app.get("/pipeline/status/{run_id}")
async def get_pipeline_status(run_id: str, run: dict = Depends(require_run)):
    """
    Run status + results. Everything is read from the database, so this keeps working across
    server restarts. While at the review gate it includes PRDs, tickets and conflicts.
    """
    response = {
        "run_id": run_id,
        "project_id": run["project_id"],
        "status": run["status"],
        "stage": run.get("stage") or "unknown",
        "error": run.get("error"),
    }

    # Live progress message (in-memory, only meaningful for the current process)
    prog = get_stage(run_id)
    if prog and run["status"] in ("running", "resuming"):
        response["stage"] = prog.get("stage") or response["stage"]
        if prog.get("message"):
            response["stage_message"] = prog["message"]

    summary = run.get("summary") or {}
    response["total_feedback_items"] = summary.get("total_feedback_items", 0)
    response["total_usage_items"] = summary.get("total_usage_items", 0)
    response["noise_items"] = summary.get("noise_items", 0)
    response["total_clusters"] = summary.get("total_clusters", 0)
    response["ahp_weights"] = summary.get("ahp_weights")
    response["warnings"] = summary.get("warnings", [])
    response["ranked_backlog"] = run.get("ranked_backlog") or []

    deliverables = get_saved_deliverables(run_id)
    if deliverables.get("prds"):
        response["prds"] = deliverables["prds"]
    if deliverables.get("tickets"):
        response["tickets"] = deliverables["tickets"]
    if deliverables.get("whybuild_docs"):
        response["whybuild_docs"] = deliverables["whybuild_docs"]
    if deliverables.get("conflict_report"):
        response["conflict_report"] = deliverables["conflict_report"]

    # Honest fallback for runs created before backlogs were persisted: derive what is known
    # from the PRDs and mark it clearly instead of inventing numbers.
    if response.get("prds") and not response["ranked_backlog"]:
        response["ranked_backlog"] = [
            {
                "rank": i + 1,
                "id": p.get("cluster_id", i + 1),
                "cluster_id": p.get("cluster_id", i + 1),
                "theme": p.get("cluster_theme", f"Theme #{i + 1}"),
                "priority_score": p.get("priority_score", 0.0),
                "mention_count": None,
                "usage_label": "Unknown",
                "business_impact": "Unknown",
                "keywords": [],
                "ahp_priority_score": p.get("priority_score", 0.0),
                "estimated": True,
            }
            for i, p in enumerate(response["prds"])
        ]
        response["total_clusters"] = len(response["prds"])

    if run.get("output"):
        response["output_result"] = run["output"]
    return response


# ============================================================
# Module 4: AHP prioritization
# ============================================================

@app.post("/pipeline/ahp/calculate", response_model=AHPWeights)
async def calculate_ahp_weights_endpoint(matrix: Optional[AHPMatrixInput] = None, user: dict = Depends(current_user)):
    """Saaty AHP weights + consistency ratio from a pairwise comparison matrix."""
    return compute_ahp_weights(matrix)


@app.post("/pipeline/ahp/prioritize/{run_id}")
async def reprioritize_with_ahp(run_id: str, matrix: Optional[AHPMatrixInput] = None, run: dict = Depends(require_run)):
    """Re-rank the persisted backlog with the PM's AHP weights (works after restarts)."""
    backlog = run.get("ranked_backlog") or []
    if not backlog:
        raise HTTPException(status_code=409, detail="This run has no ranked backlog yet.")

    weights = compute_ahp_weights(matrix)
    for item in backlog:
        rice = RICEScores(
            reach=min(max(float(item.get("reach_score") or 0.0), 0.0), 10.0),
            impact=min(max(float(item.get("impact_score") or 0.0), 0.0), 10.0),
            confidence=min(max(float(item.get("confidence_score") or 0.0), 0.0), 1.0),
            effort=min(max(float(item.get("effort_score") or 3.0), 1.0), 10.0),
            base_rice_score=float(item.get("base_rice_score") or 0.0),
            normalized_rice_score=float(item.get("priority_score") or 0.0),
        )
        score = compute_ahp_composite_priority(rice=rice, ahp=weights)
        item["ahp_priority_score"] = score
        item["priority_score"] = score
    backlog.sort(key=lambda it: it["priority_score"], reverse=True)
    for rank, item in enumerate(backlog, 1):
        item["rank"] = rank

    summary = dict(run.get("summary") or {})
    summary["ahp_weights"] = weights.model_dump()
    update_run_record(run_id, ranked_backlog=backlog, summary=summary)

    return {
        "run_id": run_id,
        "ahp_weights": weights.model_dump(),
        "is_consistent": weights.is_consistent,
        "consistency_ratio": weights.consistency_ratio,
        "updated_clusters_count": len(backlog),
    }


# ============================================================
# Stage 4: human review gate
# ============================================================

@app.post("/pipeline/review/{run_id}")
async def review_pipeline(
    run_id: str, review: ReviewRequest, background_tasks: BackgroundTasks, run: dict = Depends(require_run)
):
    """
    Submit the PM's review decision.

    - decision="approved": Stage 5 publishes ONLY clusters marked APPROVED. A cluster that is
      missing from `decisions` is treated as not approved (fail-closed).
    - decision="rejected": the run ends and nothing is published.
    """
    if run["status"] != "awaiting_review":
        raise HTTPException(
            status_code=409, detail=f"This run is not awaiting review (status: {run['status']})."
        )

    # Every cluster id in the payload must belong to this run (no phantom decisions)
    known_ids = {str(p["cluster_id"]) for p in get_saved_deliverables(run_id).get("prds", [])}
    unknown = [k for k in (review.decisions or {}) if k not in known_ids]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown cluster id(s) for this run: {', '.join(unknown[:5])}")

    # A rejection must say why: the reason becomes institutional memory for the next run
    reasons = review.reasons or {}
    missing = [k for k, v in (review.decisions or {}).items() if v == "REJECTED" and len(reasons.get(k, "")) < 3]
    if missing:
        raise HTTPException(status_code=422, detail="Please give a short reason for every rejected theme.")
    stray = [k for k in reasons if k not in known_ids]
    if stray:
        raise HTTPException(status_code=422, detail=f"Reason given for unknown cluster id(s): {', '.join(stray[:5])}")

    # Atomic claim: only one request can ever move the run past the gate
    if not claim_run_for_review(run_id):
        raise HTTPException(status_code=409, detail="This run was already submitted for review.")

    write_audit(run["user_id"], "review_submitted", project_id=run["project_id"], run_id=run_id,
                detail=f"decision={review.decision}; decisions={review.decisions}; reasons={reasons}")
    decision_payload = {"decision": review.decision, "decisions": review.decisions or {},
                        "rejected_reasons": reasons}
    background_tasks.add_task(_resume_pipeline_background, run_id, decision_payload)

    approved = review.decision == "approved"
    return {
        "run_id": run_id,
        "status": f"review_{review.decision}",
        "message": "Resuming: Stage 5 will publish approved items only." if approved
        else "Run closed: nothing was published.",
    }


# ============================================================
# On-demand publish (explicit PM action from the PRD page)
# ============================================================

@app.post("/pipeline/publish/{run_id}")
async def on_demand_publish(run_id: str, req: OnDemandPublishRequest, run: dict = Depends(require_run)):
    """
    Publish saved deliverables of a run to the workspace's CONNECTED Jira/Notion/Slack.
    Credentials always come from the workspace's stored (encrypted) integrations, never from
    the request body, so a caller cannot make the server contact arbitrary hosts.
    """
    from src.models.synthesis import GeneratedPRD, GeneratedTickets, JiraStory
    from src.pipeline.stage5_output.jira_client import create_epic_with_stories
    from src.pipeline.stage5_output.notion_client import append_notion_blocks, create_prd_page

    project_id = run["project_id"]
    deliverables = get_saved_deliverables(run_id)
    raw_prds = deliverables.get("prds", [])
    raw_tickets = deliverables.get("tickets", [])
    if not raw_prds and not raw_tickets:
        raise HTTPException(status_code=404, detail="No generated deliverables found for this run.")

    integrations = get_project_integrations(project_id)
    jira_cfg, notion_cfg, slack_cfg = integrations.get("jira"), integrations.get("notion"), integrations.get("slack")

    if req.approved_cluster_ids:
        ids = set(req.approved_cluster_ids)
        raw_prds = [p for p in raw_prds if p.get("cluster_id") in ids]
        raw_tickets = [t for t in raw_tickets if t.get("cluster_id") in ids]
        if not raw_prds and not raw_tickets:
            raise HTTPException(status_code=404, detail="None of the selected clusters exist in this run.")

    has_notion = bool(notion_cfg and notion_cfg.get("token") and notion_cfg.get("database_id"))
    has_jira = bool(jira_cfg and jira_cfg.get("url") and jira_cfg.get("email")
                    and jira_cfg.get("token") and jira_cfg.get("project_key"))
    has_slack = bool(slack_cfg and slack_cfg.get("webhook_url"))

    result = {
        "run_id": run_id, "project_id": project_id, "jira_results": [], "notion_results": [],
        "status": "completed", "published_prds_count": 0, "published_epics_count": 0, "messages": [],
    }

    if not has_notion and not has_jira:
        result["status"] = "unconnected"
        result["messages"] = [
            "Jira and Notion are not connected for this workspace.",
            "Everything stays saved in AgentoPM. Connect them in Project Settings to publish.",
        ]
        result["integrations"] = {
            "jira": {"connected": False, "status": "unconnected", "count": 0, "epic_keys": [],
                     "message": "Jira is not connected for this workspace."},
            "notion": {"connected": False, "status": "unconnected", "count": 0, "urls": [],
                       "message": "Notion is not connected for this workspace."},
            "slack": {"connected": has_slack, "status": "unconnected",
                      "message": "Nothing was published, so no Slack broadcast was sent."},
        }
        return result

    cluster_notion_map: dict = {}
    if has_notion:
        for p in raw_prds:
            try:
                prd = GeneratedPRD(
                    cluster_id=p.get("cluster_id", 1), cluster_theme=p.get("cluster_theme", ""),
                    priority_score=p.get("priority_score", 0.0), problem_statement=p.get("problem_statement", ""),
                    goals=p.get("goals", ""), non_goals=p.get("non_goals", ""),
                    proposed_solution=p.get("proposed_solution", ""), success_metrics=p.get("success_metrics", ""),
                    user_stories=p.get("user_stories", ""), open_questions=p.get("open_questions", ""),
                    evidence_quotes=p.get("evidence_quotes", []), full_text=p.get("full_text", ""),
                )
                n_res = create_prd_page(prd, notion_config=notion_cfg)
                result["notion_results"].append(n_res)
                if n_res.get("url"):
                    cluster_notion_map[prd.cluster_id] = {"url": n_res["url"], "page_id": n_res.get("page_id")}
                    result["published_prds_count"] += 1
            except Exception as e:
                logger.error(f"Notion publish failed: {e}")
                result["messages"].append(f"Notion error for '{p.get('cluster_theme', '?')}': {type(e).__name__}")

    if has_jira:
        jira_domain = jira_cfg["url"].strip().rstrip("/")
        if not jira_domain.startswith("http"):
            jira_domain = f"https://{jira_domain}"
        cited = sorted({i for t in raw_tickets for i in (t.get("source_feedback_ids") or [])
                        + [x for st in t.get("stories", []) for x in (st.get("source_feedback_ids") or [])]})
        feedback_lookup = ({r["id"]: r["text"] for r in get_run_feedback(run_id, ids=cited, limit=2000)["items"]}
                           if cited else {})
        for t in raw_tickets:
            try:
                c_id = t.get("cluster_id", 1)
                stories = [
                    JiraStory(
                        summary=s.get("summary", ""), acceptance_criteria=s.get("acceptance_criteria", []),
                        story_points=s.get("story_points"), time_estimate=s.get("time_estimate"),
                        source_feedback_ids=s.get("source_feedback_ids", []),
                    )
                    for s in t.get("stories", [])
                ]
                ticket_set = GeneratedTickets(
                    cluster_id=c_id, epic_summary=t.get("epic_summary", ""),
                    epic_description=t.get("epic_description", ""),
                    epic_priority=t.get("epic_priority", "Medium"), stories=stories,
                    source_feedback_ids=t.get("source_feedback_ids", []),
                )
                prd_url = cluster_notion_map.get(c_id, {}).get("url") if has_notion else None
                j_res = create_epic_with_stories(ticket_set, notion_prd_url=prd_url, jira_config=jira_cfg,
                                                 feedback_lookup=feedback_lookup)
                result["jira_results"].append(j_res)
                epic_key = j_res.get("epic_key")
                if epic_key:
                    result["published_epics_count"] += 1
                page_id = cluster_notion_map.get(c_id, {}).get("page_id") if has_notion else None
                if epic_key and page_id:
                    block = [{
                        "object": "block", "type": "callout",
                        "callout": {"icon": {"type": "emoji", "emoji": "🎯"},
                                    "rich_text": [{"type": "text", "text": {
                                        "content": f"Published Jira Epic: {epic_key} ({jira_domain}/browse/{epic_key})"}}]},
                    }]
                    try:
                        append_notion_blocks(page_id, block, notion_config=notion_cfg)
                    except Exception as e:
                        logger.warning(f"Could not append Jira link to Notion page: {e}")
            except Exception as e:
                logger.error(f"Jira publish failed: {e}")
                result["messages"].append(f"Jira error for '{t.get('epic_summary', '?')}': {type(e).__name__}")

    write_audit(run["user_id"], "manual_publish", project_id=project_id, run_id=run_id,
                detail=f"clusters={req.approved_cluster_ids}; prds={result['published_prds_count']}; epics={result['published_epics_count']}")
    slack_sent = False
    if has_slack and (result["published_prds_count"] or result["published_epics_count"]):
        from src.pipeline.stage5_output.notify import send_slack_notification

        slack_sent = send_slack_notification(
            summary=(f"AgentoPM publish completed: {result['published_prds_count']} Notion page(s), "
                     f"{result['published_epics_count']} Jira epic(s)."),
            prds_count=result["published_prds_count"],
            stories_count=sum(len(t.get("stories", [])) for t in raw_tickets),
            conflicts_found=False,
            webhook_url=slack_cfg["webhook_url"],
        )

    pub_epics = [r.get("epic_key") for r in result["jira_results"] if r.get("epic_key")]
    pub_pages = [r.get("url") for r in result["notion_results"] if r.get("url")]
    result["integrations"] = {
        "jira": {
            "connected": has_jira,
            "status": "published" if pub_epics else ("error" if has_jira else "unconnected"),
            "count": len(pub_epics), "epic_keys": pub_epics,
            "message": f"Published {len(pub_epics)} Jira epic(s)." if pub_epics
            else ("Jira publishing failed. Check the connection in Project Settings." if has_jira
                  else "Jira is not connected for this workspace."),
        },
        "notion": {
            "connected": has_notion,
            "status": "published" if pub_pages else ("error" if has_notion else "unconnected"),
            "count": len(pub_pages), "urls": pub_pages,
            "message": f"Published {len(pub_pages)} Notion page(s)." if pub_pages
            else ("Notion publishing failed. Check the connection in Project Settings." if has_notion
                  else "Notion is not connected for this workspace."),
        },
        "slack": {
            "connected": has_slack, "status": "sent" if slack_sent else ("error" if has_slack else "unconnected"),
            "message": "Slack broadcast sent." if slack_sent
            else ("Slack broadcast failed." if has_slack else "Slack is not connected for this workspace."),
        },
    }
    return result


# ============================================================
# Background pipeline execution
# ============================================================

def _run_pipeline_background(run_id: str, initial_state: dict):
    """Run Stages 1→3, then pause at the Stage 4 review gate (interrupt_before)."""
    try:
        config = {"configurable": {"thread_id": run_id}}
        logger.info(f"[{run_id}] Starting pipeline...")
        update_stage(run_id, "stage1_ingestion", "running", "Pipeline started: initializing Stage 1...")

        result = pipeline.invoke(initial_state, config=config)

        s2 = result.get("stage2_report")
        ing = result.get("ingestion_result")
        summary = {
            "total_feedback_items": getattr(s2, "total_feedback_items", 0) if s2 else 0,
            "total_usage_items": getattr(ing, "total_usage_features", 0) if ing else 0,
            "noise_items": getattr(s2, "noise_items", 0) if s2 else 0,
            "total_clusters": getattr(s2, "total_clusters", 0) if s2 else 0,
            "ahp_weights": getattr(s2, "ahp_weights", None) if s2 else None,
            "warnings": list(getattr(ing, "warnings", []) or [])[:20] if ing else [],
            "priority_focus": next((k for k, v in PRIORITY_PRESETS.items() if v == (initial_state.get("ahp_matrix") or {})), "custom"),
        }
        backlog = _serialize_ranked_backlog(s2) if s2 else []
        if backlog and result.get("stage3_output"):
            from src.pipeline.stage2_analysis.scoring import refine_backlog_effort
            backlog = refine_backlog_effort(backlog, result["stage3_output"].tickets, summary.get("ahp_weights"))
        has_output = bool(result.get("stage3_output") and result["stage3_output"].prds)

        if not has_output:
            # Nothing to review (e.g. too little feedback or everything filtered as noise)
            reason = ("No actionable themes were found. Upload more feedback (15+ items works best) "
                      "or check that the file has a feedback text column.")
            update_run_record(run_id, status="completed", stage="stage3_complete", error=None,
                              summary=summary, ranked_backlog=backlog,
                              output={"status": "no_actionable_themes", "reason": reason})
            update_stage(run_id, "stage3_complete", "completed", reason)
            logger.warning(f"[{run_id}] Finished with no actionable themes")
            return

        update_run_record(run_id, status="awaiting_review", stage="stage4_awaiting_review",
                          summary=summary, ranked_backlog=backlog)
        update_stage(run_id, "stage4_awaiting_review", "awaiting_review",
                     "Pipeline paused at Stage 4 — awaiting PM review")
        logger.info(f"[{run_id}] Pipeline paused at Stage 4 — awaiting PM review")

    except Exception as e:
        logger.error(f"[{run_id}] Pipeline failed: {e}", exc_info=True)
        update_run_record(run_id, status="error", stage="error",
                          error="The pipeline failed while processing your data. Check the server log for details.")
        update_stage(run_id, "error", "error", "Pipeline failed.")


def _resume_pipeline_background(run_id: str, decision_payload: dict):
    """Resume after the PM's decision; Stage 5 publishes only what was approved."""
    try:
        config = {"configurable": {"thread_id": run_id}}
        logger.info(f"[{run_id}] Resuming pipeline with decision: {decision_payload}")
        update_stage(run_id, "stage5_publishing", "running", "Review submitted: starting Stage 5 publishing...")

        result = pipeline.invoke(Command(resume=decision_payload), config=config)

        update_run_record(run_id, status="completed", stage="stage5_complete", error=None,
                          output=result.get("output_result") or {})
        update_stage(run_id, "stage5_complete", "completed", "Pipeline completed.")
        logger.info(f"[{run_id}] Pipeline completed")

    except Exception as e:
        logger.error(f"[{run_id}] Pipeline resume failed: {e}", exc_info=True)
        update_run_record(run_id, status="error", stage="error",
                          error="Publishing failed. Your PRDs and tickets are still saved; check the server log.")
        update_stage(run_id, "error", "error", "Pipeline resume failed.")


# ============================================================
# Startup
# ============================================================

@app.on_event("startup")
async def startup():
    global pipeline

    logger.info("=" * 60)
    logger.info("  AgentoPM API starting...")
    logger.info(f"  Model: {settings.GROQ_MODEL}")
    logger.info("=" * 60)

    for issue in settings.validate():
        logger.warning(f"  ⚠️  {issue}")

    try:
        create_tables()
    except Exception as e:
        logger.error(f"Database schema initialization failed: {e}")

    interrupted = mark_interrupted_runs()
    if interrupted:
        logger.warning(f"  Marked {interrupted} interrupted run(s) as errored")

    pipeline = build_pipeline()
    logger.info("  ✅ Pipeline ready")
    if os.getenv("DISABLE_WARMUP", "").lower() not in ("1", "true", "yes"):
        warmup.start_warmup()          # load ML models in the background (first run is otherwise ~100 s slower)


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    logger.info(f"🚀 Starting AgentoPM server on http://127.0.0.1:{port} ...")
    uvicorn.run("src.main:app", host="0.0.0.0", port=port, reload=False)
