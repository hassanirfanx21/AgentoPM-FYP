# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests detection of uniform impact ratings and the 30/40/30 tiering.
# WHY: Proves rebalancing only acts when ratings are uniform and falls back safely.
# WORKS WITH: stage2_analysis/impact_rebalance.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from types import SimpleNamespace

from src.models.analysis import BusinessImpact as B
from src.pipeline.stage2_analysis import impact_rebalance as R


def cluster(i, impact=B.CORE_WORKFLOW):
    return SimpleNamespace(id=i, theme_name=f"t{i}", description="d", mention_count=10, business_impact=impact,
                           frequency_score=5.0, sentiment_score=5.0, priority_score=0.0)


class Fake:
    def __init__(self, text):
        self.text = text

    def invoke(self, p):
        return SimpleNamespace(content=self.text)


def test_uniform_detection():
    assert R.is_uniform([B.CORE_WORKFLOW] * 8 + [B.GROWTH] * 2)
    assert not R.is_uniform([B.CORE_WORKFLOW, B.GROWTH, B.NICE_TO_HAVE, B.GROWTH])
    assert not R.is_uniform([B.CORE_WORKFLOW] * 3)                      # too few themes to judge


def test_tiers_from_ranking_30_40_30():
    t = R.tiers_from_ranking(list(range(10)))
    vals = [t[i] for i in range(10)]
    assert vals.count(B.CORE_WORKFLOW) == 3 and vals.count(B.GROWTH) == 4 and vals.count(B.NICE_TO_HAVE) == 3
    assert t[0] == B.CORE_WORKFLOW and t[9] == B.NICE_TO_HAVE


def test_rebalance_spreads_uniform_ratings_and_updates_priority():
    cs = [cluster(i) for i in range(10)]
    changed = R.rebalance_clusters(cs, "shop", Fake('{"ranking": [9,8,7,6,5,4,3,2,1,0]}'))
    assert changed and cs[9].business_impact == B.CORE_WORKFLOW and cs[0].business_impact == B.NICE_TO_HAVE
    assert cs[9].priority_score > cs[0].priority_score


def test_spread_ratings_are_left_alone():
    cs = [cluster(0, B.CORE_WORKFLOW), cluster(1, B.GROWTH), cluster(2, B.NICE_TO_HAVE), cluster(3, B.GROWTH)]
    assert R.rebalance_clusters(cs, "", Fake('{"ranking": [3,2,1,0]}')) is False
    assert [c.business_impact for c in cs] == [B.CORE_WORKFLOW, B.GROWTH, B.NICE_TO_HAVE, B.GROWTH]


def test_bad_or_incomplete_ranking_keeps_originals():
    cs = [cluster(i) for i in range(10)]
    assert R.rebalance_clusters(cs, "", Fake("garbage")) is False
    assert R.rebalance_clusters(cs, "", Fake('{"ranking": [1, 2]}')) is False
    assert all(c.business_impact == B.CORE_WORKFLOW for c in cs)
