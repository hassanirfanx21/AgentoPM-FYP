# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests metric formulas (ARI, V-measure, standardized accuracy, precision at recall...),
#       target rules and the freeze lock.
# WHY: If a metric were implemented wrongly, every result would be wrong.
# WORKS WITH: evaluation/common/metrics.py, lock.py, results.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Unit tests for the evaluation framework's own plumbing (metrics, rules, lock). No LLM, no network."""
import numpy as np
import pytest

from evaluation.common import lock, metrics, results


def test_ari_perfect_and_noise_penalised():
    truth = ["a", "a", "b", "b"]
    assert metrics.ari(truth, [0, 0, 1, 1]) == pytest.approx(1.0)
    # noise (-1) becomes singletons: cannot score as a perfect cluster
    assert metrics.ari(truth, [-1, -1, -1, -1]) < 1.0


def test_v_measure_bounds():
    h, c, v = metrics.v_measure(["a", "a", "b", "b"], [0, 0, 1, 1])
    assert v == pytest.approx(1.0)


def test_within_one_fibonacci_step():
    assert metrics.within_one_fibonacci_step([3, 5, 13], [3, 3, 3]) == pytest.approx(200 / 3)


def test_standardized_accuracy_perfect_beats_random():
    ref = [1, 2, 3, 5, 8, 13, 3, 5]
    assert metrics.standardized_accuracy(ref, ref, 200, 0) > 0.9


def test_precision_at_recall_reaches_target():
    y = [1, 1, 0, 0, 1]
    s = [0.9, 0.8, 0.7, 0.2, 0.1]
    prec, rec = metrics.precision_at_recall(y, s, 2 / 3)
    assert rec >= 2 / 3 - 1e-9 and prec == pytest.approx(1.0)


def test_fleiss_kappa_perfect_agreement():
    labels = np.array([[1, 1, 1], [0, 0, 0], [1, 1, 1], [0, 0, 0]])   # items x raters
    assert metrics.fleiss_kappa(labels) == pytest.approx(1.0)


def test_check_rule_kinds():
    assert results.check_rule("diff_ge", 0.03, 0.50, 0.47)
    assert not results.check_rule("diff_ge", 0.03, 0.49, 0.47)
    assert results.check_rule("abs_ge", 0.7, 0.71, None)
    assert not results.check_rule("diff_ge", 0.03, 0.9, None)      # no baseline -> cannot meet a relative target
    assert not results.check_rule("diff_gt", 0.0, 0.5, 0.5)         # strictly greater


def test_decisive_baseline_is_the_hardest():
    assert results.decisive_baseline("x", {"kmeans": 0.2, "lda": 0.1, "bertopic": 0.3}) == ("bertopic", 0.3)


def test_freeze_blocks_eval_when_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK_FILE", tmp_path / "FREEZE.lock")
    monkeypatch.setattr(lock, "ACCESS_LOG", tmp_path / "access.log")
    with pytest.raises(SystemExit):
        lock.require_frozen("c1")                                   # nothing frozen
    lock.freeze()
    assert lock.require_frozen("c1") == lock.current_hash()
    assert "component=c1" in (tmp_path / "access.log").read_text()
    monkeypatch.setattr(lock, "current_hash", lambda: "changed")
    with pytest.raises(SystemExit):
        lock.require_frozen("c1")                                   # changed after the freeze
