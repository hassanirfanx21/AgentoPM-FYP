# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests the usage-matching rules: strong match accepted, borderline asks the LLM, weak never
#       matches.
# WHY: Keeps theme-to-feature matching cheap and conservative.
# WORKS WITH: stage2_analysis/usage_matcher.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from types import SimpleNamespace

import numpy as np

from src.models.feedback import UsageDataItem
from src.pipeline.stage2_analysis import usage_matcher as U


class FakeModel:
    """encode() returns fixed vectors so the cosine similarity is exactly what each test needs."""
    def __init__(self, sim):
        self.sim = sim

    def encode(self, texts):
        out = []
        for t in texts:
            if t.startswith("THEME"):
                out.append(np.array([1.0, 0.0]))
            else:
                out.append(np.array([self.sim, (1 - self.sim ** 2) ** 0.5]))
        return np.array(out)


def run(monkeypatch, sim, llm_answer=None):
    monkeypatch.setattr("src.pipeline.stage2_analysis.embedder.get_embedding_model", lambda: FakeModel(sim))
    calls = []

    def fake_confirm(theme, desc, feat, llm=None):
        calls.append(feat)
        return llm_answer

    monkeypatch.setattr(U, "_llm_confirms_feature_match", fake_confirm)
    usage = [UsageDataItem(feature_name="payment_3ds", event_count=100, unique_users=10, error_rate=0.1)]
    res = U.match_usage_for_cluster("THEME checkout", "d", 20, usage, 10.0, 50.0)
    return res, calls


def test_strong_similarity_is_accepted_without_asking_the_llm(monkeypatch):
    res, calls = run(monkeypatch, 0.70)
    assert res["matched_feature"] == "payment_3ds" and not calls


def test_borderline_needs_the_llm_and_respects_its_answer(monkeypatch):
    res, calls = run(monkeypatch, 0.45, llm_answer=True)
    assert res["matched_feature"] == "payment_3ds" and calls
    res, _ = run(monkeypatch, 0.45, llm_answer=False)
    assert res["matched_feature"] is None


def test_weak_similarity_never_matches_and_never_calls_the_llm(monkeypatch):
    res, calls = run(monkeypatch, 0.20, llm_answer=True)
    assert res["matched_feature"] is None and not calls


class FakeLLM:
    def __init__(self, text):
        self.text = text

    def invoke(self, p):
        return SimpleNamespace(content=self.text)


def test_confirmation_fails_closed():
    assert U._llm_confirms_feature_match("t", "d", "f", FakeLLM('{"same_flow": true}')) is True
    assert U._llm_confirms_feature_match("t", "d", "f", FakeLLM('{"same_flow": false}')) is False
    assert U._llm_confirms_feature_match("t", "d", "f", FakeLLM("maybe")) is False

    class Boom:
        def invoke(self, p):
            raise RuntimeError("x")
    assert U._llm_confirms_feature_match("t", "d", "f", Boom()) is False
