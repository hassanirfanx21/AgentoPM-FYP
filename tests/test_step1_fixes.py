# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests the first product fixes: PRD evidence only from its own theme, loud save failures,
#       PRD-ticket link, JSON columns.
# WHY: Locks in the fixes found in the first audit.
# WORKS WITH: prd_agent.py, stage3 node.py, database.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Regression tests for the step-1 product fixes: PRD evidence scope, loud save failures, PRD<->ticket link, JSON columns."""
import pytest

from src.models.synthesis import GeneratedPRD, GeneratedTickets, JiraStory
from src.services import database as db


# ── B1: evidence comes only from the theme's own members ──────────────────────────────────────────
def test_prd_evidence_never_contains_other_themes(monkeypatch):
    from src.models.analysis import ClusterMember, ScoredCluster
    from src.pipeline.stage3_synthesis import prd_agent

    seen_prompts = []

    class FakeLLM:
        def invoke(self, prompt):
            seen_prompts.append(prompt)

            class R:
                content = ('{"problem_statement":"p","goals":"g","non_goals":"n","proposed_solution":"s",'
                           '"success_metrics":"m","user_stories":"u","open_questions":"q","evidence_quotes":[]}')
            return R()

    monkeypatch.setattr(prd_agent, "get_llm", lambda **k: FakeLLM())
    monkeypatch.setattr(prd_agent, "get_reranker", lambda: type("R", (), {"predict": lambda self, pairs: [1.0] * len(pairs)})())
    # if the old run-wide vector search were still used, this stray quote would be pulled in
    monkeypatch.setattr("src.services.precedent_store.get_precedent_store",
                        lambda: type("S", (), {"search_precedents": lambda self, **k: []})())
    members = [ClusterMember(feedback_item_id=i, text=f"discount voucher raised my total number {i}", sentiment_score=0.5)
               for i in range(25)]
    cluster = ScoredCluster(id=1, theme_name="Discount errors", description="d", mention_count=25, members=members)
    prd_agent.generate_prd(cluster, project_id="p", run_id="r")
    prompt = seen_prompts[0]
    assert "returns" not in prompt.split("<untrusted_user_feedback>")[1]
    assert prompt.count("discount voucher raised my total") <= 15       # n_final cap


def test_rerank_members_dedupes_and_caps(monkeypatch):
    from src.pipeline.stage3_synthesis import prd_agent
    monkeypatch.setattr(prd_agent, "get_reranker", lambda: type("R", (), {"predict": lambda self, pairs: list(range(len(pairs)))})())
    texts = ["same text"] * 5 + [f"unique {i}" for i in range(30)]
    out = prd_agent._rerank_members("q", texts, n_final=10)
    assert len(out) == 10 and len(set(out)) == 10


# ── B2: a failed save must fail the stage, not claim success ──────────────────────────────────────
def test_stage3_raises_when_deliverables_cannot_be_saved():
    from src.pipeline.stage3_synthesis.node import _ensure_saved
    with pytest.raises(RuntimeError, match="could be saved"):
        _ensure_saved([object()], {"prds_saved": 0, "tickets_saved": 0, "error": "boom"})
    with pytest.raises(RuntimeError):
        _ensure_saved([object(), object()], {"prds_saved": 1, "tickets_saved": 1})   # partial save is a failure too
    _ensure_saved([object()], {"prds_saved": 1, "tickets_saved": 1})                 # complete save passes
    _ensure_saved([], {"prds_saved": 0, "tickets_saved": 0})                         # nothing to save is fine


# ── B3: tickets point at their PRD ─────────────────────────────────────────────────────────────────
def test_saved_tickets_are_linked_to_their_prd():
    db.create_tables()
    prd = GeneratedPRD(cluster_id=7, cluster_theme="T", problem_statement="p", goals="g", user_stories="u")
    story = JiraStory(summary="s", user_story="As a x, I want y, so that z", acceptance_criteria=["a"])
    tix = GeneratedTickets(cluster_id=7, epic_summary="E", stories=[story])
    res = db.save_stage3_deliverables(run_id="run_link_test", prds=[prd], tickets=[tix])
    assert res["prds_saved"] == 1 and res["tickets_saved"] == 1 and "error" not in res
    from sqlalchemy import text
    with db.get_engine().connect() as c:
        row = c.execute(text("select t.prd_id, p.id from generated_tickets t join generated_prds p on p.id = t.prd_id "
                             "where t.run_id = 'run_link_test'")).fetchone()
    assert row is not None and row[0] == row[1]


def test_saved_stories_roundtrip_with_user_story_field():
    got = db.get_saved_deliverables("run_link_test")
    st = got["tickets"][0]["stories"]
    assert len(st) == 1 and st[0]["user_story"].startswith("As a x")


# ── B5: JSON columns read the same on Postgres (list/dict) and SQLite (text) ──────────────────────
@pytest.mark.parametrize("raw,default,expected", [
    (None, [], []), ("", {}, {}), ([1, 2], [], [1, 2]), ({"a": 1}, {}, {"a": 1}),
    ('["x"]', [], ["x"]), ('{"k": 2}', {}, {"k": 2}), ("not json", [], []),
])
def test_json_col_handles_both_backends(raw, default, expected):
    assert db.json_col(raw, default) == expected


def test_json_list_rejects_non_lists():
    assert db._json_list('{"a": 1}') == []
    assert db._json_list([{"a": 1}]) == [{"a": 1}]
