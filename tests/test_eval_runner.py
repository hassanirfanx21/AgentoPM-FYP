# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests the evaluation runner: run folders, single-run lock, progress, stall warning, stale
#       lock.
# WHY: The evaluation machinery must be trustworthy too.
# WORKS WITH: evaluation/common/runstate.py and run_all.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""Tests for the evaluation runner plumbing (no LLM, no network)."""
import json

import pytest

from evaluation.common import itemcache, runstate


@pytest.fixture()
def tmp_results(tmp_path, monkeypatch):
    monkeypatch.setattr(runstate, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(itemcache, "CACHE_DIR", tmp_path / "runs" / "_item_cache")
    for k in ("EVAL_RUN_ID", "EVAL_RUN_DIR"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def test_run_creates_folder_manifest_and_releases_lock(tmp_results):
    ctx = runstate.start_run("dev", ["c1"])
    assert (ctx.dir / "manifest.json").exists()
    manifest = json.loads((ctx.dir / "manifest.json").read_text())
    assert manifest["status"] == "running" and manifest["split"] == "dev"
    assert isinstance(manifest["api_keys_in_pool"], int)               # a count, never the keys
    assert "gsk_" not in json.dumps(manifest)
    ctx.finish("done")
    assert not (tmp_results / ".run.lock").exists()


def test_second_concurrent_run_is_refused(tmp_results, monkeypatch):
    runstate.start_run("dev", ["c1"])
    monkeypatch.setattr(runstate.os, "getpid", lambda: 999999)         # pretend we are a different process
    monkeypatch.setattr(runstate, "pid_alive", lambda pid: True)
    with pytest.raises(SystemExit, match="Another evaluation run"):
        runstate.start_run("dev", ["c3"])


def test_progress_and_status_and_stall_warning(tmp_results, monkeypatch):
    ctx = runstate.start_run("dev", ["c3"])
    runstate.report("c3", 2, 10, "x")
    state = json.loads((ctx.dir / "progress.json").read_text())
    assert state["components"]["c3"]["done"] == 2
    assert "c3" in runstate.status_text() and "2/10" in runstate.status_text()
    state["updated_at"] = "2000-01-01T00:00:00"
    (ctx.dir / "progress.json").write_text(json.dumps(state))
    assert "no progress" in runstate.status_text()


def test_report_is_a_noop_outside_a_run(tmp_results):
    runstate.report("c3", 1, 2)          # must not raise or write anything


def test_stale_lock_does_not_block_a_new_run(tmp_results, monkeypatch):
    (tmp_results / ".run.lock").write_text(json.dumps({"pid": 123456789, "run_id": "old", "started_at": "x"}))
    ctx = runstate.start_run("dev", ["c1"])
    assert ctx.run_id != "old"


def test_item_cache_computes_once_and_depends_on_inputs(tmp_results, monkeypatch):
    monkeypatch.setattr("evaluation.common.lock.current_hash", lambda: "h1")
    calls = []
    f = lambda: (calls.append(1), {"v": 1})[1]  # noqa: E731
    assert itemcache.cached("ns", ["a"], f) == {"v": 1}
    assert itemcache.cached("ns", ["a"], f) == {"v": 1}
    assert len(calls) == 1
    itemcache.cached("ns", ["b"], f)
    assert len(calls) == 2
    monkeypatch.setattr("evaluation.common.lock.current_hash", lambda: "h2")      # product code changed -> recompute
    itemcache.cached("ns", ["a"], f)
    assert len(calls) == 3


def test_matrix_rows_carry_run_id(tmp_results, monkeypatch):
    from evaluation.common import results
    monkeypatch.setenv("EVAL_RUN_ID", "20260101-000000-abcd")
    row = results.MatrixResult("c1_ari", "dev", "kmeans", 0.1, 0.05).to_row("c1", "hash")
    assert row["run_id"] == "20260101-000000-abcd/c1"


def test_product_scoped_cache_survives_evaluation_code_changes_only(tmp_results, monkeypatch):
    monkeypatch.setattr("evaluation.common.lock.current_hash", lambda: "eval-v1")
    monkeypatch.setattr("evaluation.common.lock.product_hash", lambda: "prod-v1")
    calls = []
    f = lambda: (calls.append(1), {"v": 1})[1]  # noqa: E731
    itemcache.cached("gen", ["a"], f, scope="product")
    monkeypatch.setattr("evaluation.common.lock.current_hash", lambda: "eval-v2")     # only evaluation code changed
    itemcache.cached("gen", ["a"], f, scope="product")
    assert len(calls) == 1
    monkeypatch.setattr("evaluation.common.lock.product_hash", lambda: "prod-v2")     # the product changed
    itemcache.cached("gen", ["a"], f, scope="product")
    assert len(calls) == 2
