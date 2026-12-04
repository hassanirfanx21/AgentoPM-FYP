# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Regression tests for earlier audit fixes: project id in state, precedent mapping and
#       isolation, conflict alerts, graph compiles.
# WHY: Keeps old bugs from coming back.
# WORKS WITH: pipeline/state.py, graph.py, precedent_store.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import pytest
from src.pipeline.state import PipelineState
from src.models.synthesis import GeneratedPRD, PrecedentStatus, PrecedentEntry
from src.services.precedent_store import PrecedentStore
from src.pipeline.stage3_synthesis.conflict_agent import detect_conflicts
from src.pipeline.graph import build_pipeline


def test_pipeline_state_has_project_id():
    """Verify PipelineState typed dict has project_id."""
    state = PipelineState(
        uploaded_files=["test.csv"],
        project_name="ShopPulse",
        project_context="Ecommerce",
        project_id="proj_shoppulse",
        run_id="run_test_123"
    )
    assert state.get("project_id") == "proj_shoppulse"


def test_record_run_decisions_approval_mapping(tmp_path):
    """Verify approved clusters are stored as APPROVED and rejected as REJECTED."""
    test_json = str(tmp_path / "test_memory.json")
    store = PrecedentStore(memory_file=test_json, db_available=False)

    prd1 = GeneratedPRD(
        cluster_id=1,
        cluster_theme="Mobile Checkout Optimization",
        priority_score=8.5,
        problem_statement="Checkout drops by 20% on mobile devices.",
        goals="Fix checkout flow",
        proposed_solution="1-click checkout"
    )
    prd2 = GeneratedPRD(
        cluster_id=2,
        cluster_theme="Crypto Payment Gateways",
        priority_score=3.2,
        problem_statement="Low demand for crypto payments.",
        goals="Integrate Solana",
        proposed_solution="Solana pay"
    )

    decisions_payload = {
        "decision": "approved",
        "decisions": {
            "1": "APPROVED",
            "2": "REJECTED"
        }
    }

    store.record_run_decisions(
        run_id="run_audit_01",
        prds=[prd1, prd2],
        decisions=decisions_payload,
        project_id="proj_ecommerce"
    )

    precedents = store.get_project_precedents("proj_ecommerce")
    assert len(precedents) == 2

    p1 = next(p for p in precedents if p["theme_name"] == "Mobile Checkout Optimization")
    p2 = next(p for p in precedents if p["theme_name"] == "Crypto Payment Gateways")

    assert p1["status"] == "APPROVED"
    assert p2["status"] == "REJECTED"


def test_project_precedent_isolation(tmp_path, monkeypatch):
    """Verify that workspaces do not leak precedents across project boundaries."""
    test_json = str(tmp_path / "test_memory.json")
    store = PrecedentStore(memory_file=test_json, db_available=False)

    entry_a = PrecedentEntry(
        id="prec_proj_a_1",
        theme_name="Workspace A Feature",
        summary="A exclusive feature",
        status=PrecedentStatus.APPROVED,
        decision_reason="Approved for Workspace A",
        run_id="run_a"
    )
    store.add_precedent(entry_a, project_id="workspace_a")

    # Verify get_project_precedents isolation
    assert len(store.get_project_precedents("workspace_b")) == 0
    assert len(store.get_project_precedents("workspace_a")) == 1

    # Mock Stage 2 LLM verifier to isolate vector/tenancy logic
    monkeypatch.setattr("src.services.precedent_store._llm_verify_precedent", lambda q, e: True)

    # Search for workspace B should NOT return workspace A's precedent
    matches_b = store.search_precedents(
        query_text="Workspace A Feature",
        similarity_threshold=0.5,
        project_id="workspace_b"
    )
    assert len(matches_b) == 0

    # Search for workspace A should return it
    matches_a = store.search_precedents(
        query_text="Workspace A Feature",
        similarity_threshold=0.5,
        project_id="workspace_a"
    )
    assert len(matches_a) == 1
    assert matches_a[0][0].theme_name == "Workspace A Feature"


def test_conflict_agent_precedent_alerts_generate_cards():
    """Verify that precedent alerts create conflict items rather than empty cards."""
    prd1 = GeneratedPRD(
        cluster_id=1,
        cluster_theme="Instant Checkout Redesign",
        priority_score=8.0,
        problem_statement="Checkout issues",
        goals="Simplify flow",
        proposed_solution="New modal"
    )
    # Simulate a precedent alert on the PRD
    prd1.precedent_alert = "Matches past historical decision record"

    report = detect_conflicts([prd1])
    # Single PRD with precedent alert
    assert report.has_conflicts is True
    assert len(report.conflicts) == 1
    assert report.conflicts[0].prd_a_theme == "Instant Checkout Redesign"
    assert report.conflicts[0].prd_b_theme == "Institutional Memory Precedent"


def test_build_pipeline_graph_compiles():
    """Verify LangGraph 5-stage pipeline compiles with all stages wired."""
    graph = build_pipeline()
    nodes = list(graph.get_graph().nodes.keys())
    assert "stage1_ingestion" in nodes
    assert "stage2_analysis" in nodes
    assert "stage3_synthesis" in nodes
    assert "stage4_review" in nodes
    assert "stage5_output" in nodes


def test_is_jira_and_notion_configured_with_empty_dict():
    """Verify that an empty dict config is NOT treated as configured via .env fallback."""
    from src.pipeline.stage5_output.jira_client import is_jira_configured
    from src.pipeline.stage5_output.notion_client import is_notion_configured

    assert is_jira_configured({}) is False
    assert is_notion_configured({}) is False


def test_stage5_all_clusters_rejected():
    """Verify Stage 5 skips publishing cleanly when PM rejected all clusters in Stage 4."""
    from src.pipeline.stage5_output.node import run_output
    from src.models.synthesis import Stage3Output, GeneratedTickets, WhyBuildDoc

    prd1 = GeneratedPRD(
        cluster_id=1,
        cluster_theme="Cluster One",
        priority_score=5.0,
        problem_statement="Problem 1",
        goals="Goal 1",
        proposed_solution="Sol 1"
    )
    s3 = Stage3Output(
        prds=[prd1],
        tickets=[GeneratedTickets(cluster_id=1, epic_summary="Epic 1", epic_description="Desc 1", stories=[])],
        whybuild_docs=[WhyBuildDoc(cluster_id=1, content="Why build 1")],
        conflict_report=None
    )

    state = {
        "run_id": "test_run_rejected",
        "project_id": "test_proj",
        "stage3_output": s3,
        "review_decision": {
            "decision": "approved",
            "decisions": {"1": "REJECTED"}
        }
    }

    res = run_output(state)
    assert res["output_result"]["status"] == "skipped"
    assert "All clusters were rejected" in res["output_result"]["reason"]
    assert res["output_result"]["integrations"]["jira"]["status"] == "skipped"
    assert res["output_result"]["integrations"]["notion"]["status"] == "skipped"


def test_stage5_offline_save_when_no_integrations(monkeypatch):
    """Verify Stage 5 saves offline and does not call external SaaS when integrations are not configured."""
    from src.pipeline.stage5_output.node import run_output
    from src.models.synthesis import Stage3Output, GeneratedTickets, WhyBuildDoc

    # Mock get_project_integrations to return empty for this project
    monkeypatch.setattr("src.services.database.get_project_integrations", lambda pid: {})

    prd1 = GeneratedPRD(
        cluster_id=1,
        cluster_theme="Feature A",
        priority_score=7.0,
        problem_statement="Problem A",
        goals="Goal A",
        proposed_solution="Sol A"
    )
    s3 = Stage3Output(
        prds=[prd1],
        tickets=[GeneratedTickets(cluster_id=1, epic_summary="Epic A", epic_description="Desc A", stories=[])],
        whybuild_docs=[WhyBuildDoc(cluster_id=1, content="Why build A")],
        conflict_report=None
    )

    state = {
        "run_id": "test_run_offline",
        "project_id": "unconnected_proj_123",
        "stage3_output": s3,
        "review_decision": {
            "decision": "approved",
            "decisions": {"1": "APPROVED"}
        }
    }

    res = run_output(state)
    assert res["output_result"]["status"] == "saved_offline"
    assert res["output_result"]["integrations"]["jira"]["connected"] is False
    assert res["output_result"]["integrations"]["notion"]["connected"] is False


def test_precedent_store_default_proj_fallback_for_legacy_entries(tmp_path):
    """Verify legacy entries without project_id in JSON fall back to default_proj and isolate from other projects."""
    import json
    test_json = tmp_path / "legacy_memory.json"
    legacy_data = {
        "precedents": [
            {
                "entry": {
                    "id": "prec_legacy_001",
                    "theme_name": "Legacy Unscoped Feature",
                    "summary": "Old feature without project_id",
                    "status": "APPROVED",
                    "decision_reason": "Pre-tenancy decision",
                    "run_id": "run_old",
                    "created_at": "2026-01-01T00:00:00",
                    "mention_count_at_decision": 5,
                    "priority_score_at_decision": 8.0,
                    "jira_epic_key": None
                },
                "embedding": [0.1] * 384
            }
        ]
    }
    test_json.write_text(json.dumps(legacy_data))

    store = PrecedentStore(memory_file=str(test_json), db_available=False)

    # default_proj should find it via fallback
    default_precs = store.get_project_precedents("default_proj")
    assert len(default_precs) == 1
    assert default_precs[0]["theme_name"] == "Legacy Unscoped Feature"

    # A custom project should NOT see this legacy default entry
    custom_precs = store.get_project_precedents("my_new_workspace")
    assert len(custom_precs) == 0

