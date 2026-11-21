# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Shows what the Precedent Engine remembers in the sandbox and runs its FIRST gate (vector
#       recall, cosine >= 0.65) for some theme names. Offline: no LLM call is made.
# WHY: The full second run needs Groq quota for the LLM root-cause check (gate 2). This proves,
#      without any API key, that past decisions were saved and are found again by meaning, and
#      that an unrelated theme is not matched.
# WORKS WITH: _env.py (sandbox), src/services/precedent_store.py (_cosine_similarity, same
#             threshold), src/pipeline/stage2_analysis/embedder.py (same embedding model).
#   Run:  python -m initial_module.full_engine.check_memory                 (default theme names)
#         python -m initial_module.full_engine.check_memory "CSV export slow" "Login keeps failing"
# ───────────────────────────────────────────────────────────────────────────────────────────────
import json
import sys

from initial_module.full_engine import _env

_env.setup(fresh=False)

from sqlalchemy import text  # noqa: E402

from src.pipeline.stage2_analysis.embedder import embed_single  # noqa: E402
from src.services.database import get_engine  # noqa: E402
from src.services.precedent_store import _cosine_similarity  # noqa: E402

THRESHOLD = 0.65  # same value as PrecedentStore.search_precedents

DEFAULT_QUERIES = [
    "SSO Authentication Reliability Issues",
    "PDF Export Failure",
    "Inaccurate Dashboard Revenue Data",
    "Dashboard Load Performance",
    "Mobile App Crashing on Dashboard",
    "Add Dark Mode Option",  # not decided in run 1: control case
]


def main() -> int:
    queries = sys.argv[1:] or DEFAULT_QUERIES
    with get_engine().connect() as conn:
        rows = conn.execute(text(
            "SELECT theme_name, status, decision_reason, run_id, project_id, embedding_json "
            "FROM decisions_precedents")).fetchall()

    print(f"stored precedents in sandbox: {len(rows)}")
    for r in rows:
        print(f"  - {r[0]} | {r[1]} | run {r[3]} | project {r[4]} | reason: {r[2] or '-'}")
    if not rows:
        print("Nothing stored yet. Run python -m initial_module.full_engine.run_pipeline first.")
        return 1

    print(f"\nvector gate (threshold {THRESHOLD}), best stored match per theme:")
    for q in queries:
        qe = embed_single(q)
        scored = []
        for r in rows:
            emb = json.loads(r[5]) if isinstance(r[5], str) else r[5]
            if emb:
                scored.append((_cosine_similarity(qe, emb), r[0], r[1]))
        scored.sort(reverse=True)
        sim, name, status = scored[0]
        gate = "PASS -> goes to LLM verifier" if sim >= THRESHOLD else "below threshold, no alert"
        print(f"  {q:<40} best: {name} ({status}) cos={sim:.2f}  {gate}")
    print("\nGate 2 (LLM same-root-cause check) is not run here; it needs GROQ_API_KEY and quota.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
