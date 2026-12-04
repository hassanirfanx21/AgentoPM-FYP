# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: End-to-end test of institutional memory across two runs.
# WHY: Checks a decision in run 1 shows up as a precedent warning in run 2.
# WORKS WITH: precedent_store.py, Stage 3/4.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import sys
import logging

sys.stdout.reconfigure(encoding='utf-8')
logging.basicConfig(level=logging.INFO, format='%(message)s')

from datetime import datetime
from src.models.analysis import ScoredCluster
from src.models.synthesis import PrecedentEntry, PrecedentStatus
from src.services.precedent_store import get_precedent_store
from src.pipeline.stage3_synthesis.prd_agent import generate_prd
from src.pipeline.stage3_synthesis.conflict_agent import detect_conflicts

print("======================================================================")
print("=== END-TO-END PIPELINE TEST: Cluster -> PRD Agent -> Conflict Agent ===")
print("======================================================================\n")

# 1. Seed Precedent Memory
pstore = get_precedent_store()
pstore.add_precedent(PrecedentEntry(
    id='prec_seed_001',
    theme_name='CSV export crashes with error',
    summary='Export feature breaks mid-download causing data loss for users.',
    status=PrecedentStatus.REJECTED,
    decision_reason='Requires full async rewrite of export pipeline. Deprioritised for Q3.',
    run_id='run_2026_01',
    created_at=datetime.now().isoformat(),
    mention_count_at_decision=12,
    priority_score_at_decision=7.5
))

# 2. Define Clusters
cluster_recurrence = ScoredCluster(
    id=1,
    theme_name='CSV export crashes with data loss',
    description='Export breaks mid-download for all users trying to export large tables.',
    mention_count=28,
    priority_score=8.8,
    keywords=['csv', 'export', 'crash', 'download']
)

cluster_distinct = ScoredCluster(
    id=2,
    theme_name='CSV export is too slow',
    description='Large CSV exports take 5+ minutes and time out.',
    mention_count=15,
    priority_score=6.5,
    keywords=['csv', 'slow', 'timeout', 'performance']
)

# 3. Run PRD Agent (calls search_precedents internally)
print("Generating PRD 1 (True Recurrence)...")
prd_recurrence = generate_prd(cluster_recurrence, project_context="")

print("\nGenerating PRD 2 (Distinct Issue)...")
prd_distinct = generate_prd(cluster_distinct, project_context="")

# 4. Check PRD Alert Outputs
print("\n--- PRD ALERT CHECK ---")
print("PRD 1 Precedent Alert present:", bool(prd_recurrence.precedent_alert))
print("PRD 2 Precedent Alert present:", bool(prd_distinct.precedent_alert))

# 5. Run Conflict Agent
print("\nRunning Conflict Detection Agent across both generated PRDs...")
conflict_report = detect_conflicts([prd_recurrence, prd_distinct])

print("\n--- STAGE 3D CONFLICT REPORT SUMMARY ---")
print("Report has_conflicts:", conflict_report.has_conflicts)
print("Report summary:")
print(conflict_report.summary)
print("======================================================================")
