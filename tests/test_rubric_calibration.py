# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests that the calibrated points map loads, bad files fall back to defaults, and isotonic
#       fitting is monotone.
# WHY: A broken calibration file must never break estimates.
# WORKS WITH: models/synthesis.py, evaluation/calibration.
# ───────────────────────────────────────────────────────────────────────────────────────────────
import json

import numpy as np
import pandas as pd

from src.models import synthesis as S


def test_default_map_is_unchanged_without_a_calibration_file(monkeypatch, tmp_path):
    monkeypatch.setenv("RUBRIC_CALIBRATION_PATH", str(tmp_path / "missing.json"))
    assert [S.points_for_rubric_sum(x) for x in range(4, 13)] == [1, 1, 2, 2, 3, 3, 5, 5, 8]


def test_calibration_file_is_used(monkeypatch, tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"edges": [[5, 2], [8, 5], [10, 8]], "above": 13}))
    monkeypatch.setenv("RUBRIC_CALIBRATION_PATH", str(p))
    assert [S.points_for_rubric_sum(x) for x in (4, 6, 9, 12)] == [2, 5, 8, 13]


def test_bad_or_non_monotonic_file_falls_back_to_defaults(monkeypatch, tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"edges": [[5, 5], [8, 2]], "above": 3}))          # points go down: refused
    monkeypatch.setenv("RUBRIC_CALIBRATION_PATH", str(p))
    assert S.points_for_rubric_sum(4) == 1
    p.write_text("{not json")
    assert S.points_for_rubric_sum(12) == 8


def test_story_uses_the_mapping(monkeypatch, tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"edges": [[12, 13]], "above": 13}))
    monkeypatch.setenv("RUBRIC_CALIBRATION_PATH", str(p))
    st = S.JiraStory(summary="x", ac_complexity=1, technical_unknowns=1, system_dependencies=1, unfamiliar_tech=1)
    st.compute_rubric()
    assert st.story_points == 13


def test_isotonic_fit_is_monotone_fibonacci_and_beats_default_when_scale_differs():
    from evaluation.calibration import fit_rubric_map as F
    rng = np.random.default_rng(0)
    rows = []
    for proj in "ABCD":
        for s in range(4, 13):
            for _ in range(8):
                rows.append((proj, s, F.snap(2 * (s - 3) + rng.normal(0, 1))))      # this team's points run larger than default
    df = pd.DataFrame(rows, columns=["project", "rubric_sum", "points"])
    m = F.fit_map(df.rubric_sum.to_numpy(float), df.points.to_numpy(float))
    vals = [m[s] for s in range(4, 13)]
    assert vals == sorted(vals) and all(v in F.FIB for v in vals)
    res = F.leave_one_project_out(df)
    assert res["mae_fitted"] < res["mae_default"]
    edges = F.to_edges(m)
    assert edges["edges"] == sorted(edges["edges"])
