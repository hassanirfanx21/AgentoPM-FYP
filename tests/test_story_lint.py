# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests each story-quality check and that a repair is accepted only when it strictly
#       improves a story.
# WHY: The linter must never make a story worse.
# WORKS WITH: stage3_synthesis/story_lint.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from types import SimpleNamespace

from src.pipeline.stage3_synthesis import story_lint as L

GOOD_AC = ["Given a cart with a voucher When I pay Then the total is reduced",
           "Given an expired voucher When I pay Then an error is shown"]
GOOD = "As a shopper, I want my voucher to reduce the order total, so that I pay the promised price."


def test_clean_story_has_no_failures():
    assert L.lint_story(GOOD, GOOD_AC) == []


def test_each_check_fires():
    assert "well_formed" in L.lint_story("Fix the voucher bug", GOOD_AC)
    assert "atomic" in L.lint_story("As a shopper, I want to apply a voucher and also see my history, so that I save.", GOOD_AC)
    assert "minimal" in L.lint_story("As a shopper, I want my voucher (e.g. SAVE10) to work, so that I save.", GOOD_AC)
    assert "unambiguous" in L.lint_story("As a shopper, I want checkout to be fast, so that I save time.", GOOD_AC)
    assert "testable" in L.lint_story(GOOD, ["Voucher works"])
    assert "testable" in L.lint_story(GOOD, GOOD_AC[:1])


def test_noun_phrase_and_is_not_flagged_as_two_actions():
    s = "As a shopper, I want Apple Pay and Google Pay buttons in the drawer, so that I can pay without typing."
    assert "atomic" not in L.lint_story(s, GOOD_AC)


def _story(us, ac):
    return SimpleNamespace(summary="s", user_story=us, acceptance_criteria=ac)


class FakeLLM:
    def __init__(self, payload):
        self.payload = payload

    def invoke(self, prompt):
        return SimpleNamespace(content=self.payload)


def test_repair_accepts_only_strict_improvements():
    bad = _story("Fix voucher", ["works"])
    ok = _story(GOOD, GOOD_AC)
    payload = '{"stories": [{"user_story": "%s", "acceptance_criteria": ["%s", "%s"]}]}' % (GOOD, GOOD_AC[0], GOOD_AC[1])
    assert L.repair_stories([ok, bad], llm=FakeLLM(payload)) == 1
    assert L.lint_story(bad.user_story, bad.acceptance_criteria) == []


def test_repair_never_makes_a_story_worse_and_survives_garbage():
    bad = _story("Fix voucher", ["works"])
    before = (bad.user_story, list(bad.acceptance_criteria))
    assert L.repair_stories([bad], llm=FakeLLM('{"stories": [{"user_story": "still bad", "acceptance_criteria": ["x"]}]}')) == 0
    assert (bad.user_story, bad.acceptance_criteria) == before
    assert L.repair_stories([bad], llm=FakeLLM("not json")) == 0
    assert (bad.user_story, bad.acceptance_criteria) == before
