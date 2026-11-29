"""SOP-003 scoring core: the maths the pilot's numbers rest on (#8863)."""

from __future__ import annotations

import family_labelled_runner as r


def _doc(items):
    return {
        "protocol": "SOP-003-v1",
        "language": "python",
        "family": "io",
        "phase": "R1",
        "prompt_version": "v1",
        "items": items,
    }


def test_wilson_lower_matches_the_protocol_table():
    assert round(100 * r.wilson_lower(10, 10)) == 72
    assert round(100 * r.wilson_lower(40, 40)) == 91
    assert round(100 * r.wilson_lower(19, 20)) == 76
    assert round(100 * r.wilson_lower(36, 40)) == 77
    assert r.wilson_lower(0, 0) is None


def test_confusion_and_rates_use_presence_and_report_unmatched():
    items = [
        {"file": "a.py", "start": 1, "label": True},  # fired: tp
        {"file": "a.py", "start": 2, "label": True},  # not fired: fn
        {"file": "b.py", "start": 1, "label": False},  # fired: fp
        {"file": "b.py", "start": 2, "label": False},  # not fired: tn
        {"file": "c.py", "start": 1, "label": True},  # no engine entry: unmatched
    ]
    counts = {("a.py", 1): 3, ("a.py", 2): 0, ("b.py", 1): 1, ("b.py", 2): 0}
    c = r.confusion(items, counts)
    assert c == {"tp": 1, "fp": 1, "fn": 1, "tn": 1, "unmatched": 1}
    x = r.rates(c)
    assert x["recall"] == 0.5 and x["precision"] == 0.5 and x["score"] == 0.5


def test_a_family_that_never_fires_where_there_are_positives_scores_zero():
    assert r.rates({"tp": 0, "fp": 0, "fn": 5, "tn": 5, "unmatched": 0})["score"] == 0.0
    assert r.rates({"tp": 0, "fp": 0, "fn": 0, "tn": 5, "unmatched": 0})["score"] is None  # nothing to score


def test_labels_hash_changes_when_a_label_or_a_pin_changes_and_not_with_order():
    a = _doc([{"file": "a.py", "start": 1, "label": True}, {"file": "b.py", "start": 1, "label": False}])
    b = _doc(list(reversed(a["items"])))
    assert r.labels_hash(a) == r.labels_hash(b)
    flipped = _doc([{"file": "a.py", "start": 1, "label": False}, {"file": "b.py", "start": 1, "label": False}])
    assert r.labels_hash(a) != r.labels_hash(flipped)
    assert r.labels_hash({**a, "prompt_version": "v2"}) != r.labels_hash(a)


def test_too_many_unmatched_leaves_the_cell_unscored_with_the_reason():
    items = [{"file": f"f{i}.py", "start": 1, "label": True} for i in range(20)]
    counts = {(f"f{i}.py", 1): 1 for i in range(18)}  # 2 of 20 unmatched = 10%
    out = r.score_cell(_doc(items), counts)
    assert out["scored"] is False and "exceeds 5%" in out["reason"] and out["unmatched"] == 2


def test_cluster_bootstrap_is_seeded_and_resamples_whole_files():
    items = [{"file": f"f{i % 10}.py", "start": i, "label": i % 2 == 0} for i in range(100)]
    counts = {(it["file"], it["start"]): int(it["label"]) for it in items}  # a perfect engine
    out = r.score_cell(_doc(items), counts, bootstrap=200)
    assert out["scored"] and out["recall"] == 1.0 and out["precision"] == 1.0
    assert out["ci_cluster_bootstrap_95"] == r.score_cell(_doc(items), counts, bootstrap=200)["ci_cluster_bootstrap_95"]
    assert out["ci_cluster_bootstrap_95"]["score"] == [1.0, 1.0]
