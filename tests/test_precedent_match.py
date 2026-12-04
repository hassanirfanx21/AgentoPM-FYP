# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests the graded precedent score: parsing, clamping, weighting and failure handling.
# WHY: The score must always be a safe number between 0 and 1.
# WORKS WITH: services/precedent_match.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from types import SimpleNamespace

from src.models.synthesis import PrecedentEntry, PrecedentStatus
from src.services import precedent_match as M

ENTRY = PrecedentEntry(id="e", theme_name="CSV export", summary="export crashes on big files", status=PrecedentStatus.REJECTED)


class FakeLLM:
    def __init__(self, text):
        self.text = text

    def invoke(self, prompt):
        return SimpleNamespace(content=self.text)


def test_confidence_parses_the_first_integer_and_clamps():
    assert M.llm_match_confidence("x", ENTRY, FakeLLM("85\nSame crash.")) == 0.85
    assert M.llm_match_confidence("x", ENTRY, FakeLLM("**40** because")) == 0.40
    assert M.llm_match_confidence("x", ENTRY, FakeLLM("250")) == 1.0
    assert M.llm_match_confidence("x", ENTRY, FakeLLM("no idea")) is None


def test_confidence_survives_model_errors():
    class Boom:
        def invoke(self, p):
            raise RuntimeError("down")
    assert M.llm_match_confidence("x", ENTRY, Boom()) is None


def test_combine_weights_and_renormalises():
    assert abs(M.combine(1.0, 0.0, 0.7) - 0.7) < 1e-9
    assert M.combine(None, 0.4) == 0.4 and M.combine(0.9, None) == 0.9
    assert M.combine(None, None) is None


def test_cross_encoder_similarity_is_a_probability():
    r = SimpleNamespace(predict=lambda pairs: [3.0])
    s = M.cross_encoder_similarity("x", ENTRY, reranker=r)
    assert 0.9 < s < 1.0
