"""SOP-003 scoring core: the maths the pilot's numbers rest on (#8863)."""

from __future__ import annotations

import family_labelled_runner as r


def _doc(items, phase="R1"):
    return {
        "protocol": "SOP-003-v1",
        "language": "python",
        "family": "io",
        "phase": phase,
        "prompt_version": "v1",
        "items": items,
    }


def test_wilson_matches_the_protocol_table_and_has_an_upper_bound():
    assert round(100 * r.wilson_lower(10, 10)) == 72
    assert round(100 * r.wilson_lower(40, 40)) == 91
    assert round(100 * r.wilson_lower(19, 20)) == 76
    assert round(100 * r.wilson_lower(36, 40)) == 77
    assert r.wilson(0, 0) is None
    lo, hi = r.wilson(40, 40)
    assert hi == 1.0 and 0.9 < lo < 0.92  # does not collapse to a point at the boundary


def test_recall_comes_only_from_the_recall_sample_and_precision_only_from_fired_items():
    recall_items = [{"file": f"f{i}.py", "start": 1, "label": True} for i in range(10)]
    counts = {(f"f{i}.py", 1): 1 if i < 8 else 0 for i in range(10)}  # fires on 8 of 10 positives
    assert r.recall_side(recall_items, counts)["recall"] == 0.8
    # a precision sample is half non-fired blinding items; they must not touch precision
    p_items = [{"file": f"p{i}.py", "start": 1, "label": i < 3} for i in range(10)]
    p_counts = {(f"p{i}.py", 1): 1 if i < 5 else 0 for i in range(10)}  # 5 fired, 3 of them positive
    out = r.precision_side(p_items, p_counts)
    assert out["n_fired"] == 5 and out["precision"] == 0.6


def test_the_join_tries_the_decorator_line_and_unmatched_is_counted():
    items = [
        {"file": "a.py", "start": 10, "alias_start": 8, "label": True},  # engine keyed on the decorator line
        {"file": "a.py", "start": 20, "label": True},  # no engine row: unmatched
    ]
    counts = {("a.py", 8): 2}
    assert r._engine_count(items[0], counts) == 2
    assert r.unmatched(items, counts) == 1


def test_weights_enter_recall_and_shrink_the_effective_n():
    items = [
        {"file": "a.py", "start": 1, "label": True, "weight": 9.0},
        {"file": "b.py", "start": 1, "label": True, "weight": 1.0},
    ]
    counts = {("a.py", 1): 1, ("b.py", 1): 0}
    out = r.recall_side(items, counts)
    assert out["recall"] == 0.9 and out["n_eff"] < 2.0  # nine-to-one weights: about 1.2 effective draws
    assert r.kish_n([1.0, 1.0, 1.0]) == 3.0


def test_a_family_that_never_fires_scores_zero_recall():
    items = [{"file": f"f{i}.py", "start": 1, "label": True} for i in range(5)]
    assert r.recall_side(items, {(f"f{i}.py", 1): 0 for i in range(5)})["recall"] == 0.0
    assert r.recall_side([], {})["recall"] is None


def test_labels_hash_changes_with_a_label_or_a_pin_and_not_with_order():
    a = _doc([{"file": "a.py", "start": 1, "label": True}, {"file": "b.py", "start": 1, "label": False}])
    b = _doc(list(reversed(a["items"])))
    assert r.labels_hash(a) == r.labels_hash(b)
    flipped = _doc([{"file": "a.py", "start": 1, "label": False}, {"file": "b.py", "start": 1, "label": False}])
    assert r.labels_hash(a) != r.labels_hash(flipped)
    assert r.labels_hash({**a, "prompt_version": "v2"}) != r.labels_hash(a)


def test_score_cell_combines_the_two_samples_and_leaves_a_high_unmatched_rate_unscored():
    rec = _doc([{"file": f"r{i}.py", "start": 1, "label": True} for i in range(20)])
    pre = _doc([{"file": f"p{i}.py", "start": 1, "label": i < 16} for i in range(20)], phase="P")
    counts = {(f"r{i}.py", 1): 1 for i in range(20)}  # recall 1.0
    counts.update({(f"p{i}.py", 1): 1 for i in range(20)})  # 20 fired, 16 positive: precision 0.8
    out = r.score_cell(rec, pre, counts)
    assert out["scored"] and out["recall"] == 1.0 and out["precision"] == 0.8 and out["score"] == 0.8
    lo, hi = out["score_ci95"]
    assert lo < 0.8 < hi
    bad = {k: v for k, v in counts.items() if not k[0].startswith("p0")}
    bad = {k: v for k, v in bad.items() if k[0] not in ("p1.py", "p2.py")}  # 3 of 20 precision items unmatched: 15%
    un = r.score_cell(rec, pre, bad)
    assert un["scored"] is False and "precision sample" in un["reason"]
