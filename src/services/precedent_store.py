# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Institutional memory: records every PM decision and, for a new theme, finds past decisions
#       on the same problem and verifies the match.
# WHY: Stops the team re-debating or re-building something already decided, and shows how
#      complaint volume changed since.
# WORKS WITH: Written by Stage 4, read by prd_agent.py; scored by evaluation C6; uses
#             precedent_match.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
precedent_store.py — Module 8: Institutional Memory & Precedent Decision Store
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend Lead) & Hassan Irfan (AI/LLM Lead)
Subsystem: PostgreSQL Historical Decision Store & Vector Similarity Matcher
Standards Alignment:
  - EU AI Act Article 14 (Auditable Decision Trail & Human Agency Accountability)
  - NIST AI RMF (Measure & Manage: Prevents duplicate effort & resurfaces shifts)
  - Telemetry Volume Shift Detection (Current Volume vs Historical Volume at Decision)

Purpose:
--------
Persists and searches institutional product management decisions across pipeline runs:
  - Records decisions (APPROVED, REJECTED, DEFERRED, SHIPPED) and PM rationale in PostgreSQL.
  - Computes cosine similarity (threshold >= 0.65) over sentence embeddings to surface past decisions.
  - Calculates complaint delta (+N mentions) and injects precedent warning banners into PRDs.

How to Debug:
-------------
- Test precedent search: python tests/test_full_precedent_pipeline.py
========================================================================================
"""

import json
import os
import logging
import threading
import numpy as np
from datetime import datetime
from typing import Optional, List, Tuple
from sqlalchemy import text

from src.config import settings
from src.models.synthesis import PrecedentEntry, PrecedentStatus, GeneratedPRD
from src.pipeline.stage2_analysis.embedder import embed_single
from src.services.database import get_engine, check_connection, create_tables

logger = logging.getLogger(__name__)


MEMORY_FILE_PATH = os.path.abspath("data/precedents/precedent_memory.json")
_memory_lock = threading.Lock()


def _cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Calculate cosine similarity between two 1D vectors."""
    a = np.array(vec1)
    b = np.array(vec2)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def _llm_verify_precedent(new_feature: str, historical_entry: PrecedentEntry) -> bool:
    """
    Stage 2 of the two-stage precedent check.

    Vector similarity alone cannot distinguish "CSV export crashes" from "CSV export
    is slow" — both describe the same surface topic but are different decisions.
    This call uses the smallest available Groq model (llama-3.1-8b-instant) at
    temperature=0 to make a fast, deterministic YES/NO judgement.

    Cost: ~1 micro LLM call per candidate that clears the vector threshold.
    In practice, most clusters will have 0 candidates, so this fires rarely.
    Falls back to False (no match) on any error, so the pipeline never breaks.
    """
    from langchain_groq import ChatGroq
    try:
        verifier = ChatGroq(
            api_key=settings.GROQ_API_KEY,
            model="openai/gpt-oss-120b",  # established project model on Groq
            temperature=0,                # fully deterministic yes/no
            max_tokens=150,              # enough for YES/NO + one sentence
            max_retries=2
        )
        prompt = (
            f"You are a senior product manager reviewing feature request history.\n\n"
            f"NEW FEATURE COMPLAINT:\n{new_feature}\n\n"
            f"HISTORICAL FEATURE DECISION:\n"
            f"  Feature Name: {historical_entry.theme_name}\n"
            f"  Summary: {historical_entry.summary}\n"
            f"  Past Decision: {historical_entry.status.value}\n"
            f"  Decision Reason: {historical_entry.decision_reason}\n\n"
            f"TASK: Decide if the new complaint and the historical decision address the "
            f"SAME ROOT CAUSE that would require the SAME TYPE OF FIX.\n"
            f"- Answer YES if: same feature area, same underlying bug or gap, same engineering fix needed.\n"
            f"- Answer NO if: same feature area but different problem (e.g. 'crashes' vs 'is slow' need different fixes).\n"
            f"Reply with exactly YES or NO on the first line, then one sentence of reasoning."
        )
        response = verifier.invoke(prompt)
        answer = response.content.strip()
        # Strip markdown bold/italic and get the first word
        answer_upper = answer.lstrip("*_ ").upper()
        # If the model returned empty content, skip the alert — we cannot confirm
        # a match without a clear YES, so we stay silent rather than surface noise.
        if not answer_upper:
            logger.warning("  [Precedent Verifier] Empty response from model. Skipping match to avoid false positive.")
            return False
        is_match = answer_upper.startswith("YES")
        logger.debug(f"  [Precedent Verifier] '{new_feature[:40]}' vs '{historical_entry.theme_name}' -> {'MATCH' if is_match else 'DIFFERENT'} ({answer[:80]})")
        return is_match
    except Exception as e:
        # Fail open — if verifier errors, we skip the alert rather than crash
        logger.warning(f"  [Precedent Verifier] LLM check failed: {e}. Skipping match.")
        return False


class PrecedentStore:
    """
    Service for saving and retrieving institutional decision precedent memory.
    Supports PostgreSQL storage with thread-safe local JSON fallback.
    """
    def __init__(self, memory_file: str = MEMORY_FILE_PATH, db_available: Optional[bool] = None):
        self.memory_file = memory_file
        if db_available is not None:
            self.db_available = db_available
        else:
            self.db_available = False
            self._check_db()

    def _check_db(self):
        """Check if PostgreSQL is available and tables exist."""
        try:
            if check_connection():
                create_tables()
                self.db_available = True
                logger.info("🧠 [Precedent Store] Connected to PostgreSQL primary database.")
            else:
                self.db_available = False
                logger.info("ℹ️ [Precedent Store] PostgreSQL unreachable. Using thread-safe local storage.")
        except Exception as e:
            self.db_available = False
            logger.warning(f"⚠️ [Precedent Store] DB check error: {e}. Using local storage fallback.")

    def _load_local_entries(self) -> list[dict]:
        """Thread-safe loading of local JSON entries."""
        with _memory_lock:
            if not os.path.exists(self.memory_file):
                return []
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("precedents", [])
            except Exception as e:
                logger.warning(f"⚠️ [Precedent Store] Could not read local memory file: {e}")
                return []

    def _save_local_entries(self, entries: list[dict]):
        """Thread-safe saving of local JSON entries."""
        with _memory_lock:
            try:
                os.makedirs(os.path.dirname(self.memory_file), exist_ok=True)
                tmp_file = self.memory_file + ".tmp"
                with open(tmp_file, "w", encoding="utf-8") as f:
                    json.dump({"precedents": entries}, f, indent=2, ensure_ascii=False)
                os.replace(tmp_file, self.memory_file)
            except Exception as e:
                logger.error(f"❌ [Precedent Store] Failed to save local memory file: {e}")

    def add_precedent(self, entry: PrecedentEntry, project_id: str = "default_proj") -> bool:
        """
        Add or update a decision entry in PostgreSQL or thread-safe local storage.
        Scoped to project_id for multi-tenancy.
        """
        embed_text = f"{entry.theme_name}: {entry.summary}. Decision Reason: {entry.decision_reason}"
        embedding = embed_single(embed_text)

        # ── Strategy 1: Save to PostgreSQL ──────────────────────
        if self.db_available:
            try:
                engine = get_engine()
                query = text("""
                    INSERT INTO decisions_precedents (
                        id, project_id, theme_name, summary, status, decision_reason, run_id, created_at,
                        mention_count_at_decision, priority_score_at_decision, embedding_json, jira_epic_key
                    ) VALUES (
                        :id, :project_id, :theme_name, :summary, :status, :decision_reason, :run_id, :created_at,
                        :mention_count, :priority_score, :embedding, :jira_epic_key
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        status = EXCLUDED.status,
                        decision_reason = EXCLUDED.decision_reason,
                        mention_count_at_decision = EXCLUDED.mention_count_at_decision,
                        embedding_json = EXCLUDED.embedding_json;
                """)
                with engine.connect() as conn:
                    conn.execute(query, {
                        "id": entry.id,
                        "project_id": project_id,
                        "theme_name": entry.theme_name,
                        "summary": entry.summary,
                        "status": entry.status.value,
                        "decision_reason": entry.decision_reason,
                        "run_id": entry.run_id,
                        "created_at": entry.created_at or datetime.now().isoformat(),
                        "mention_count": entry.mention_count_at_decision,
                        "priority_score": entry.priority_score_at_decision,
                        "embedding": json.dumps(embedding),
                        "jira_epic_key": entry.jira_epic_key
                    })
                    conn.commit()
                logger.info(f"🧠 [Precedent Store] Persisted precedent '{entry.theme_name}' (project={project_id}) to PostgreSQL.")
                return True
            except Exception as e:
                logger.error(f"❌ [Precedent Store] DB insert error: {e}. Falling back to local storage.")

        # ── Strategy 2: Save to Thread-Safe Local File ─────────
        entries = self._load_local_entries()
        record = {
            "entry": entry.model_dump(),
            "project_id": project_id,
            "embedding": embedding,
            "updated_at": datetime.now().isoformat()
        }

        # Overwrite if exists
        updated = False
        for i, item in enumerate(entries):
            if item["entry"]["id"] == entry.id or (
                item["entry"]["theme_name"].lower() == entry.theme_name.lower() and item["entry"]["run_id"] == entry.run_id
            ):
                entries[i] = record
                updated = True
                break

        if not updated:
            entries.append(record)

        self._save_local_entries(entries)
        logger.info(f"🧠 [Precedent Store] Saved precedent '{entry.theme_name}' ({entry.status.value}) locally.")
        return True

    def search_precedents(
        self,
        query_text: str,
        top_k: int = 3,
        similarity_threshold: float = 0.65,
        exclude_run_id: str = "",
        project_id: str = ""
    ) -> List[Tuple[PrecedentEntry, float]]:
        """
        Two-stage precedent search with run_id exclusion and project_id scoping.
        """
        try:
            query_embedding = embed_single(query_text)
            records = []

            # ── Stage 1a: Pull records from Postgres (strictly filtered by project_id) ─────
            if self.db_available:
                try:
                    engine = get_engine()
                    sql_query = (
                        "SELECT id, theme_name, summary, status, decision_reason, run_id, "
                        "created_at, mention_count_at_decision, priority_score_at_decision, "
                        "embedding_json, jira_epic_key FROM decisions_precedents"
                    )
                    params = {}
                    if project_id:
                        sql_query += " WHERE project_id = :project_id"
                        params["project_id"] = project_id

                    with engine.connect() as conn:
                        res = conn.execute(text(sql_query), params)
                        rows = res.fetchall()
                        for r in rows:
                            emb = json.loads(r[9]) if isinstance(r[9], str) else r[9]
                            records.append({
                                "entry": PrecedentEntry(
                                    id=r[0], theme_name=r[1], summary=r[2] or "",
                                    status=PrecedentStatus(r[3]), decision_reason=r[4] or "",
                                    run_id=r[5] or "", created_at=str(r[6]),
                                    mention_count_at_decision=r[7] or 0,
                                    priority_score_at_decision=r[8] or 0.0,
                                    jira_epic_key=r[10]
                                ),
                                "embedding": emb
                            })
                except Exception as db_e:
                    logger.warning(f"⚠️ Could not fetch from PostgreSQL: {db_e}")

            # ── Stage 1b: Fall back to local JSON if no DB records ─
            if not records:
                raw_local = self._load_local_entries()
                for item in raw_local:
                    item_proj = item.get("project_id") or "default_proj"
                    if project_id and item_proj != project_id:
                        continue
                    if "entry" in item and "embedding" in item:
                        records.append({
                            "entry": PrecedentEntry(**item["entry"]),
                            "embedding": item["embedding"]
                        })

            if not records:
                return []

            # ── Stage 1c: Vector cosine filter ───────────────────
            vector_candidates = []
            for item in records:
                entry = item["entry"]
                if exclude_run_id and entry.run_id == exclude_run_id:
                    continue  # Skip self-referential entries from current run
                emb = item["embedding"]
                if not emb:
                    continue
                sim = _cosine_similarity(query_embedding, emb)
                if sim >= similarity_threshold:
                    vector_candidates.append((entry, sim))

            vector_candidates.sort(key=lambda x: x[1], reverse=True)
            
            # Deduplicate candidates by theme_name (keep highest similarity)
            seen_themes = set()
            unique_candidates = []
            for entry, sim in vector_candidates:
                t_lower = entry.theme_name.strip().lower()
                if t_lower not in seen_themes:
                    seen_themes.add(t_lower)
                    unique_candidates.append((entry, sim))
            
            vector_candidates = unique_candidates[:top_k]

            if not vector_candidates:
                return []

            logger.info(f"  [Precedent] {len(vector_candidates)} vector candidate(s) found — running LLM verifier...")

            # ── Stage 2: LLM verification ────────────────────────
            # Each candidate that clears the vector gate gets one fast micro-call.
            # This distinguishes "same topic" from "same decision" correctly.
            confirmed = []
            for entry, sim in vector_candidates:
                if _llm_verify_precedent(query_text, entry):
                    confirmed.append((entry, sim))
                    logger.info(f"  [Precedent] Confirmed match: '{entry.theme_name}' ({sim*100:.0f}%)")
                else:
                    logger.info(f"  [Precedent] Rejected by verifier: '{entry.theme_name}' ({sim*100:.0f}%) — different decision, same topic")

            return confirmed

        except Exception as e:
            logger.error(f"⚠️ [Precedent Store] Error during precedent search: {e}")
            return []

    def record_run_decisions(
        self,
        run_id: str,
        prds: List[GeneratedPRD],
        decisions: dict,
        project_id: str = "default_proj"
    ):
        """
        Batch record PM review decisions for a completed run, strictly isolated to project_id.
        """
        overall_str = str(decisions.get("decision", "")).lower()
        overall_approved = overall_str in ["approved", "approve", "yes", "true"] or bool(decisions.get("approved", False))
        cluster_decisions = decisions.get("decisions", {}) or {}
        approved_ids = set(decisions.get("approved_cluster_ids", []))
        rejected_reasons = decisions.get("rejected_reasons", {})

        for prd in prds:
            cid = prd.cluster_id
            c_val = cluster_decisions.get(str(cid)) or cluster_decisions.get(cid)
            if c_val is not None:
                c_up = str(c_val).upper()
                status = (PrecedentStatus.APPROVED if c_up == "APPROVED"
                          else PrecedentStatus.DEFERRED if c_up == "DEFERRED"
                          else PrecedentStatus.REJECTED)
            elif cluster_decisions:
                # Per-cluster decisions were sent but this cluster is absent: it was not approved
                status = PrecedentStatus.DEFERRED
            else:
                status = (PrecedentStatus.APPROVED if (cid in approved_ids or overall_approved)
                          else PrecedentStatus.REJECTED)

            reason = rejected_reasons.get(str(cid)) or {
                PrecedentStatus.APPROVED: "Approved during Stage 4 review",
                PrecedentStatus.DEFERRED: "Deferred by PM during Stage 4 review",
                PrecedentStatus.REJECTED: "Rejected by PM during Stage 4 review",
            }[status]
            
            entry = PrecedentEntry(
                id=f"prec_{run_id}_{cid}",
                theme_name=prd.cluster_theme,
                summary=prd.problem_statement[:200],
                status=status,
                decision_reason=reason,
                run_id=run_id,
                created_at=datetime.now().isoformat(),
                mention_count_at_decision=getattr(prd, "mention_count", None) or getattr(prd, "mention_count_at_decision", 0),
                priority_score_at_decision=getattr(prd, "priority_score", 0.0)
            )
            self.add_precedent(entry, project_id=project_id)

    def get_project_precedents(self, project_id: str) -> list[dict]:
        """Fetch all precedents for a specific workspace/project with strict isolation."""
        results = []
        if self.db_available:
            try:
                engine = get_engine()
                with engine.connect() as conn:
                    rows = conn.execute(
                        text("""
                            SELECT id, theme_name, summary, status, decision_reason, run_id,
                                   created_at, mention_count_at_decision, priority_score_at_decision, jira_epic_key
                            FROM decisions_precedents
                            WHERE project_id = :project_id
                            ORDER BY created_at DESC
                        """),
                        {"project_id": project_id}
                    ).fetchall()
                    for r in rows:
                        results.append({
                            "id": r[0],
                            "theme_name": r[1],
                            "summary": r[2] or "",
                            "status": r[3],
                            "decision_reason": r[4] or "",
                            "run_id": r[5] or "",
                            "created_at": str(r[6]),
                            "mention_count_at_decision": r[7] or 0,
                            "priority_score_at_decision": float(r[8] or 0.0),
                            "jira_epic_key": r[9]
                        })
                    if results:
                        return results
            except Exception as e:
                logger.warning(f"⚠️ Could not fetch project precedents from DB: {e}")

        # Local fallback if DB is empty or unreachable
        raw_local = self._load_local_entries()
        for item in raw_local:
            item_proj = item.get("project_id") or "default_proj"
            if item_proj == project_id and "entry" in item:
                results.append(item["entry"])
        return results

    def clear_project_precedents(self, project_id: str) -> bool:
        """Clear only historical precedent records belonging to a specific project/workspace."""
        if self.db_available:
            try:
                engine = get_engine()
                with engine.connect() as conn:
                    conn.execute(
                        text("DELETE FROM decisions_precedents WHERE project_id = :project_id;"),
                        {"project_id": project_id}
                    )
                    conn.commit()
                logger.info(f"🧹 [Precedent Store] Cleared DB precedents for project '{project_id}'.")
            except Exception as e:
                logger.warning(f"⚠️ Could not clear project precedents from DB: {e}")

        with _memory_lock:
            try:
                entries = self._load_local_entries()
                filtered = [e for e in entries if (e.get("project_id") or "default_proj") != project_id]
                self._save_local_entries(filtered)
                logger.info(f"🧹 [Precedent Store] Cleared local precedents for project '{project_id}'.")
            except Exception as e:
                logger.warning(f"⚠️ Could not clear local project precedents: {e}")
        return True

    def clear_all_precedents(self):
        """Clear all historical precedent records from DB and local storage."""
        if self.db_available:
            try:
                engine = get_engine()
                with engine.connect() as conn:
                    conn.execute(text("TRUNCATE TABLE decisions_precedents;"))
                    conn.commit()
                logger.info("🧹 [Precedent Store] Truncated PostgreSQL decisions_precedents table.")
            except Exception as e:
                logger.warning(f"⚠️ Could not truncate PostgreSQL table: {e}")

        with _memory_lock:
            try:
                if os.path.exists(self.memory_file):
                    os.remove(self.memory_file)
                logger.info("🧹 [Precedent Store] Removed local precedent JSON file.")
            except Exception as e:
                logger.warning(f"⚠️ Could not remove local precedent JSON file: {e}")


# Singleton instance
_precedent_store: Optional[PrecedentStore] = None

def get_precedent_store() -> PrecedentStore:
    """Get global PrecedentStore singleton instance."""
    global _precedent_store
    if _precedent_store is None:
        _precedent_store = PrecedentStore()
    return _precedent_store
