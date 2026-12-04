# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Tests that the Deep-SE project split is deterministic, disjoint and complete.
# WHY: A leaky train/test split would make the story-point result meaningless.
# WORKS WITH: evaluation/data/deepse.py.
# ───────────────────────────────────────────────────────────────────────────────────────────────
from evaluation.data import deepse


def test_project_split_is_deterministic_disjoint_and_complete():
    dev, test = deepse.split_projects(42, 10)
    assert len(dev) == 10 and len(test) == 6
    assert not set(dev) & set(test) and sorted(dev + test) == deepse.projects()
    assert deepse.split_projects(42, 10) == (dev, test)


def test_snap_and_sample_are_stable():
    assert deepse.snap(4) in (3, 5) and deepse.snap(40) == 21 and deepse.snap(1) == 1
    a, b = deepse.sample("mesos", 30, 42), deepse.sample("mesos", 30, 42)
    assert list(a["issuekey"]) == list(b["issuekey"]) and set(a["points"]) <= set(deepse.FIB)
