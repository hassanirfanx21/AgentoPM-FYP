# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests that area assignments are validated and garbage replies degrade safely.
# WHY: A bad AI reply must not crash clustering.
# WORKS WITH: stage2_analysis/taxonomy.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from types import SimpleNamespace

from src.pipeline.stage2_analysis import taxonomy as T

AREAS = [("Performance", "crashes and slowness"), ("UI", "layout and design")]
CLUSTERS = {0: [(0, "app crashes"), (1, "freezes")], 1: [(2, "button hidden")], 2: [(3, "weird")]}
KW = {0: ["crash"], 1: ["button"], 2: []}


class Fake:
    def __init__(self, text):
        self.text = text

    def invoke(self, prompt):
        self.prompt = prompt
        return SimpleNamespace(content=self.text)


def test_assignments_are_validated_against_the_area_list():
    llm = Fake('{"assignments": {"0": "Performance", "1": "UI", "2": "Made Up Area"}}')
    out = T.assign_areas(CLUSTERS, KW, AREAS, llm)
    assert out == {0: "Performance", 1: "UI", 2: "Other"}
    assert "crashes and slowness" in llm.prompt


def test_garbage_reply_degrades_to_other_not_a_crash():
    assert T.assign_areas(CLUSTERS, KW, AREAS, Fake("nonsense")) == {0: "Other", 1: "Other", 2: "Other"}


def test_no_taxonomy_means_no_assignment():
    assert T.assign_areas(CLUSTERS, KW, [], Fake("{}")) == {}
