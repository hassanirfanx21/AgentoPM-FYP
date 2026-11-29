# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Accounts: password hashing (PBKDF2-SHA256), login tokens (JWT), and creating/finding users
#       and their workspaces.
# WHY: Passwords are never stored in readable form, and tokens expire, so a leaked database or
#      token does limited harm.
# WORKS WITH: Used by main.py sign-up/login and services/security.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
auth.py — Module 1: Authentication, Workspace Multi-Tenancy & Project Scoping
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend & Infra Lead)
Subsystem: Security, Identity & Project Isolation Layer
Standards Alignment:
  - Pakistan Prevention of Electronic Crimes Act (PECA 2016) & Draft PDPB 2023
  - OWASP LLM08 (Multi-Tenant Isolation: Scopes users, projects, runs & vector namespaces)
  - PBKDF2 SHA-256 cryptographic password hashing + HS256 JWT tokens
========================================================================================
"""

import os
import uuid
import json
import logging
import hashlib
import hmac
import base64
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from sqlalchemy import text
from src.services.database import get_engine, create_tables, reset_all_data

logger = logging.getLogger(__name__)

# Ensure database tables exist upon module import
try:
    create_tables()
except Exception as e:
    logger.warning(f"Initial create_tables attempt: {e}")

_LEGACY_DEFAULT_SECRET = "agentopm-secret-key-2026-fypproject"  # was hard-coded in git history: never trust it


def _load_secret() -> str:
    secret = os.getenv("JWT_SECRET", "").strip()
    if not secret or secret == _LEGACY_DEFAULT_SECRET:
        import secrets as _secrets
        logger.warning(
            "JWT_SECRET is not set (or is the old public default). Using a random per-process "
            "secret: logins will be invalidated on every restart. Set JWT_SECRET in .env for stable sessions."
        )
        return _secrets.token_urlsafe(48)
    if len(secret) < 32:
        logger.warning("JWT_SECRET is shorter than 32 characters; use a longer random value.")
    return secret


SECRET_KEY = _load_secret()
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 12

MIN_PASSWORD_LENGTH = 8


def validate_password_strength(password: str) -> Optional[str]:
    """Return an error message if the password is too weak, else None."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
    if password.lower() == password or password.upper() == password or not any(c.isdigit() for c in password):
        return "Password must mix upper- and lower-case letters and include at least one number."
    return None


# ============================================================
# Password Hashing Utilities (PBKDF2 SHA256)
# ============================================================

PBKDF2_ITERATIONS = 310_000      # OWASP 2023 guidance for PBKDF2-HMAC-SHA256


def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256 with a random salt. Format: pbkdf2$<iterations>$<salt hex>$<key hex>."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt.hex()}${key.hex()}"


def password_needs_upgrade(hashed_password: str) -> bool:
    """Legacy hashes (100k iterations, 'salt:key') are re-hashed on the next successful login."""
    return not hashed_password.startswith(f"pbkdf2${PBKDF2_ITERATIONS}$")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify against the current or the legacy format."""
    try:
        if hashed_password.startswith("pbkdf2$"):
            _, iters, salt_hex, key_hex = hashed_password.split("$")
            iterations = int(iters)
        elif ":" in hashed_password:
            salt_hex, key_hex = hashed_password.split(":")
            iterations = 100_000
        else:
            return False
        salt = bytes.fromhex(salt_hex)
        expected_key = bytes.fromhex(key_hex)
        computed_key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(computed_key, expected_key)
    except Exception as e:
        logger.error(f"Password verification error: {e}")
        return False


def update_password_hash(user_id: str, new_hash: str) -> None:
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("UPDATE users SET password_hash = :h WHERE id = :id"), {"h": new_hash, "id": user_id})
        conn.commit()


# ============================================================
# JWT Token Generation & Verification
# ============================================================

def create_access_token(data: dict) -> str:
    """Generate a JWT signed token string for user session."""
    payload = data.copy()
    import time
    payload["exp"] = time.time() + TOKEN_EXPIRE_HOURS * 3600
    
    header_json = json.dumps({"alg": "HS256", "typ": "JWT"}).encode('utf-8')
    payload_json = json.dumps(payload).encode('utf-8')
    
    b64_header = base64.urlsafe_b64encode(header_json).decode('utf-8').rstrip('=')
    b64_payload = base64.urlsafe_b64encode(payload_json).decode('utf-8').rstrip('=')
    
    signature_base = f"{b64_header}.{b64_payload}".encode('utf-8')
    signature = hmac.new(SECRET_KEY.encode('utf-8'), signature_base, hashlib.sha256).digest()
    b64_signature = base64.urlsafe_b64encode(signature).decode('utf-8').rstrip('=')
    
    return f"{b64_header}.{b64_payload}.{b64_signature}"


def verify_access_token(token: str) -> Optional[dict]:
    """Verify and decode a JWT token string."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        b64_header, b64_payload, b64_signature = parts
        
        signature_base = f"{b64_header}.{b64_payload}".encode('utf-8')
        expected_sig = hmac.new(SECRET_KEY.encode('utf-8'), signature_base, hashlib.sha256).digest()
        b64_expected_sig = base64.urlsafe_b64encode(expected_sig).decode('utf-8').rstrip('=')
        
        if not hmac.compare_digest(b64_signature, b64_expected_sig):
            return None
            
        padding = '=' * (4 - len(b64_payload) % 4)
        payload_bytes = base64.urlsafe_b64decode(b64_payload + padding)
        payload = json.loads(payload_bytes.decode('utf-8'))
        
        import time
        if not payload.get("exp") or time.time() > payload["exp"]:
            return None  # tokens without an expiry are never accepted
            
        return payload
    except Exception as e:
        logger.warning(f"Token verification failed: {e}")
        return None


# ============================================================
# Database Operations: Users (Multi-Platform SQLite / Postgres)
# ============================================================

def create_user(email: str, username: str, password_hash: str) -> dict:
    """Create a new user account."""
    user_id = f"usr_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    engine = get_engine()
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO users (id, email, username, password_hash, created_at)
                VALUES (:id, :email, :username, :hash, :created_at)
            """),
            {
                "id": user_id,
                "email": email.strip().lower(),
                "username": username.strip(),
                "hash": password_hash,
                "created_at": now
            }
        )
        conn.commit()
        
    return {
        "id": user_id,
        "email": email.strip().lower(),
        "username": username.strip(),
        "created_at": now
    }


def get_user_by_email(email: str) -> Optional[dict]:
    """Fetch user by email address."""
    engine = get_engine()
    query = text("SELECT id, email, username, password_hash, created_at FROM users WHERE LOWER(email) = :email")
    try:
        with engine.connect() as conn:
            result = conn.execute(query, {"email": email.strip().lower()})
            row = result.fetchone()
            if not row:
                return None
            m = row._mapping
            return {
                "id": str(m["id"]),
                "email": str(m["email"]),
                "username": str(m["username"]),
                "password_hash": str(m["password_hash"]),
                "created_at": str(m["created_at"])
            }
    except Exception as e:
        logger.error(f"Error fetching user by email: {e}")
        return None


def get_user_by_id(user_id: str) -> Optional[dict]:
    """Fetch a user (without password hash) by id."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT id, email, username, created_at FROM users WHERE id = :id"), {"id": user_id}
            ).fetchone()
        if not row:
            return None
        m = row._mapping
        return {"id": str(m["id"]), "email": str(m["email"]), "username": str(m["username"]),
                "created_at": str(m["created_at"])}
    except Exception as e:
        logger.error(f"Error fetching user by id: {e}")
        return None


# ============================================================
# Database Operations: Projects / Workspaces
# ============================================================

def create_project(user_id: str, name: str, context: str = "") -> dict:
    """Create a new project workspace scoped to user_id."""
    project_id = f"proj_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    engine = get_engine()
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO projects (id, user_id, name, context, created_at)
                VALUES (:id, :user_id, :name, :context, :created_at)
            """),
            {
                "id": project_id,
                "user_id": user_id,
                "name": name.strip(),
                "context": context.strip(),
                "created_at": now
            }
        )
        conn.commit()
        
    return {
        "id": project_id,
        "user_id": user_id,
        "name": name.strip(),
        "context": context.strip(),
        "created_at": now
    }


def get_user_projects(user_id: str) -> List[dict]:
    """Fetch all project workspaces owned strictly by user_id."""
    engine = get_engine()
    query = text("SELECT id, user_id, name, context, created_at FROM projects WHERE user_id = :user_id ORDER BY created_at DESC")
    try:
        with engine.connect() as conn:
            result = conn.execute(query, {"user_id": user_id})
            rows = result.fetchall()
            return [
                {
                    "id": str(r._mapping["id"]),
                    "user_id": str(r._mapping["user_id"]),
                    "name": str(r._mapping["name"]),
                    "context": str(r._mapping["context"] or ""),
                    "created_at": str(r._mapping["created_at"])
                }
                for r in rows
            ]
    except Exception as e:
        logger.error(f"Error fetching user projects: {e}")
        return []


def get_project_by_id(project_id: str) -> Optional[dict]:
    """Fetch project workspace by ID."""
    engine = get_engine()
    query = text("SELECT id, user_id, name, context, created_at FROM projects WHERE id = :id")
    try:
        with engine.connect() as conn:
            result = conn.execute(query, {"id": project_id})
            row = result.fetchone()
            if not row:
                return None
            m = row._mapping
            return {
                "id": str(m["id"]),
                "user_id": str(m["user_id"]),
                "name": str(m["name"]),
                "context": str(m["context"] or ""),
                "created_at": str(m["created_at"])
            }
    except Exception as e:
        logger.error(f"Error fetching project: {e}")
        return None
