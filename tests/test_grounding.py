# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests cite-then-verify: tags parsed, invented citations ignored, unsupported bullets
#       dropped, sections never emptied.
# WHY: Grounding must never erase a PRD by accident.
# WORKS WITH: stage3_synthesis/grounding.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Cite-then-verify grounding of PRD sections (no network: the verifier is injected)."""
from src.pipeline.stage3_synthesis import grounding as g

EVIDENCE = ["coupon makes total go up", "refund ignores the promo", "search lags on scrolling"]
FIDS = [18, 156, 264]


def test_split_bullets_and_tags():
    text = "• Customers report totals rising [#1]\n• Refunds ignore promos [#2,#3]\ncontinues here"
    b = g.split_bullets(text)
    assert len(b) == 2 and b[1].endswith("continues here")
    assert g.cited_indices(b[1], 3) == [2, 3]


def test_invented_citations_are_ignored():
    assert g.cited_indices("Something [#9]", 3) == []          # quote 9 does not exist
    assert g.cited_indices("x [#1] [#1,#2]", 3) == [1, 2]


def test_unsupported_bullets_are_dropped_and_tags_become_row_ids():
    data = {"problem_statement": "• Coupons raise totals [#1]\n• Causes customer churn [#1]",
            "goals": "• Customers can apply coupons [#1]", "user_stories": "• As a shopper, I want x, so that y [#2]"}
    seen = {}

    def verifier(items):
        seen["items"] = items
        return [("churn" not in it["claim"]) for it in items]

    rep = g.ground_sections(data, EVIDENCE, FIDS, verifier)
    assert rep["checked"] and rep["dropped"] == 1
    assert "churn" not in data["problem_statement"]
    assert data["problem_statement"] == "• Coupons raise totals [F18]"
    assert data["user_stories"].endswith("[F156]")
    # the verifier only saw the cited quote, not the whole evidence list
    assert seen["items"][0]["quotes"] == [EVIDENCE[0]]


def test_uncited_bullet_is_checked_against_all_evidence():
    data = {"problem_statement": "• Search is slow", "goals": "", "user_stories": ""}
    captured = {}
    g.ground_sections(data, EVIDENCE, FIDS, lambda items: captured.setdefault("q", items[0]["quotes"]) and [True])
    assert captured["q"] == EVIDENCE


def test_section_is_never_emptied():
    data = {"problem_statement": "• a [#1]\n• b [#2]", "goals": "", "user_stories": ""}
    rep = g.ground_sections(data, EVIDENCE, FIDS, lambda items: [False] * len(items))
    assert data["problem_statement"].count("•") == 1 and rep["kept"] == 1


def test_verifier_outage_keeps_everything_but_reports_unchecked():
    data = {"problem_statement": "• a [#1]\n• b [#2]", "goals": "• g [#1]", "user_stories": ""}
    rep = g.ground_sections(data, EVIDENCE, FIDS, lambda items: None)
    assert rep["checked"] is False and rep["dropped"] == 0
    assert data["problem_statement"].count("•") == 2
