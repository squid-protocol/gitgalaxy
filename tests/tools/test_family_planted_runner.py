# ruff: noqa: S101, ARG005
"""Tests for tests/tools/family_planted_runner.py (SOP-004): scoring maths, row schema, byte-safe merge, and a mutant check.

The mutant check is the point of the last two tests: a runner that cannot go red proves nothing, so the live pipeline is
run once clean (must score 1.0 on a plain branch case set) and once with the python `branch` rule replaced by one that
never matches (must score 0 and fail every plant).
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from tests.tools import family_planted_runner as fpr

ROW_KEYS = {
    "protocol", "recall", "precision", "score", "side", "n_plants", "n_fakeouts", "n_mixed", "hits", "extra",
    "added_after_run", "recall_ci", "precision_ci", "case_set_sha256", "classes",
}  # fmt: skip

CASES = [
    ("p1", "P1_minimal", 1, "def f(x):\n    if x:\n        return 1\n    return 0\n"),
    ("p2", "P2_two", 2, "def g(x):\n    if x:\n        return 1\n    else:\n        return 0\n"),
    ("f1", "F1_comment", 0, "def h(x):\n    # if x\n    return x\n"),
    ("f2", "F4_ident", 0, "def i(elif_count):\n    return elif_count\n"),
]


def fake(counts):
    return lambda lang, fam, code: counts[code]


def test_wilson_known_values():
    assert fpr.wilson(0, 0) == [0.0, 1.0]
    lo, hi = fpr.wilson(5, 5)
    assert lo == pytest.approx(0.566, abs=0.001) and hi == 1.0  # "5 plants: perfect recall has a lower bound of 57%"
    lo, hi = fpr.wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.278, abs=0.001)


def test_perfect_run_and_row_schema():
    counts = {c[3]: c[2] for c in CASES}
    row = fpr.score_cases("python", "branch", CASES, [], fake(counts))
    assert set(row) == ROW_KEYS
    assert row["protocol"] == "SOP-004-v1" and row["score"] == 1.0 and row["recall"] == 1.0 and row["precision"] == 1.0
    assert (row["n_plants"], row["n_fakeouts"], row["n_mixed"], row["hits"], row["extra"]) == (2, 2, 0, 3, 0)
    assert set(row["classes"].values()) == {"pass"} and row["added_after_run"] == 0
    assert re.fullmatch(r"[0-9a-f]{64}", row["case_set_sha256"])


def test_miss_and_false_hit_are_scored_on_the_right_side():
    counts = {c[3]: c[2] for c in CASES}
    miss = dict(counts)
    miss[CASES[1][3]] = 0  # the k=2 plant is missed
    r = fpr.score_cases("python", "branch", CASES, [], fake(miss))
    assert r["recall"] == pytest.approx(0.333, abs=0.001) and r["precision"] == 1.0 and r["side"] == "R"
    assert r["score"] == r["recall"] and r["classes"]["P2_two"] == "fail"
    leak = dict(counts)
    leak[CASES[2][3]] = 2  # a fake-out fires twice; found beyond k counts as false hits
    r = fpr.score_cases("python", "branch", CASES, [], fake(leak))
    assert r["recall"] == 1.0 and r["extra"] == 2 and r["side"] == "P" and r["score"] == r["precision"] == 0.6
    assert r["classes"]["F1_comment"] == "fail"


def test_nothing_fired_scores_zero():
    r = fpr.score_cases("python", "branch", CASES, [], lambda *a: 0)
    assert r["score"] == 0.0 and r["precision"] is None and r["recall"] == 0.0 and r["side"] == "R"


def test_added_cases_do_not_move_the_headline_or_the_hash():
    counts = {c[3]: c[2] for c in CASES}
    extra_case = ("a1", "F9_added", 0, "def j():\n    return 1\n")
    counts[extra_case[3]] = 5
    a = fpr.score_cases("python", "branch", CASES, [], fake(counts))
    b = fpr.score_cases("python", "branch", CASES, [extra_case], fake(counts))
    assert b["added_after_run"] == 1 and {k: v for k, v in b.items() if k != "added_after_run"} == {
        k: v for k, v in a.items() if k != "added_after_run"
    }


def test_merge_leaves_other_sections_byte_identical(tmp_path):
    base = {"cells": {"python": {"branch": {"recall": 1.0}}}, "decoys": {"c": {}}, "schema": 1}
    text = json.dumps(base, indent=1, sort_keys=True) + "\n"
    path = tmp_path / "baseline.json"
    path.write_text(text)
    row = fpr.score_cases("python", "branch", CASES, [], fake({c[3]: c[2] for c in CASES}))
    out = fpr.merge_planted(path, {"python": {"branch": row}})
    assert json.loads(out)["planted"]["python"]["branch"] == row
    without = json.loads(out)
    del without["planted"]
    assert json.dumps(without, indent=1, sort_keys=True) + "\n" == text


def test_real_baseline_is_in_the_serialisation_the_merge_writes():
    """If this fails, `--write` would reformat the whole baseline instead of adding one key."""
    text = fpr.BASELINE.read_text(encoding="utf-8")
    assert json.dumps(json.loads(text), indent=1, sort_keys=True) + "\n" == text


def test_live_pipeline_clean_run_scores_one():
    row = fpr.score_cases("python", "branch", CASES, [])
    assert row["score"] == 1.0 and row["hits"] == 3 and row["extra"] == 0


def test_mutant_rule_makes_the_live_run_go_red(monkeypatch):
    """Replace python's `branch` rule with one that never matches: the same case set must now fail every plant."""
    rules = LANGUAGE_DEFINITIONS["python"]["rules"]
    mutant = copy.copy(rules)
    mutant["branch"] = re.compile(r"(?!x)x")
    monkeypatch.setitem(LANGUAGE_DEFINITIONS["python"], "rules", mutant)
    fpr._EXTRACTORS.clear()  # extractors cache compiled rules
    try:
        row = fpr.score_cases("python", "branch", CASES, [])
    finally:
        monkeypatch.undo()
        fpr._EXTRACTORS.clear()
    assert row["score"] == 0.0 and row["hits"] == 0 and row["classes"]["P1_minimal"] == "fail"


# ---- `args` is scored from the function-level arity (owner ruling 2026-12-01), not from `equations['args']` ----


def test_args_counts_parameters_not_parameter_lists():
    assert fpr.run_snippet("python", "args", "def f():\n    return 1\n") == 0  # an empty list is zero parameters
    assert fpr.run_snippet("python", "args", "def g(a, b, c):\n    return a\n") == 3
    two = "def f(a):\n    return a\n\ndef g(b, c):\n    return b\n"
    assert fpr.run_snippet("python", "args", two) == 3  # summed over the snippet's functions


def test_args_counter_is_the_sum_of_function_arities():
    res = {"functions": [{"args": 2}, {"args": 0}, {"args": None}, {}], "equations": {"args": 99}}
    assert fpr._args_from_functions(res) == 2
    assert fpr._args_from_functions({}) == 0


def test_calls_out_counter_reads_the_call_graph_surface():
    # calls_out is never an `equations` entry: the count is the distinct callees each function names (#12187)
    res = {
        "functions": [{"calls_out_to": ["compute", "send"]}, {"calls_out_to": []}, {}],
        "equations": {"calls_out": 99},
    }
    assert fpr._calls_out_from_functions(res) == 2
    assert fpr._calls_out_from_functions({}) == 0
    assert fpr.run_snippet("python", "calls_out", "def f():\n    x = compute(y)\n    client.send(x)\n") == 2


def test_args_mutant_counter_makes_the_live_run_go_red(monkeypatch):
    """A counter that counts parameter LISTS (one per function) must fail the 3-parameter plant."""
    cases = [("p1", "P1_minimal", 3, "def g(a, b, c):\n    return a\n")]
    assert fpr.score_cases("python", "args", cases, [])["score"] == 1.0
    monkeypatch.setitem(fpr.FAMILY_COUNTERS, "args", lambda res: len(res.get("functions") or []))
    row = fpr.score_cases("python", "args", cases, [])
    assert row["hits"] == 1 and row["recall"] < 1.0 and row["classes"]["P1_minimal"] == "fail"


def test_other_families_still_read_equations(monkeypatch):
    assert set(fpr.FAMILY_COUNTERS) == {"args", "calls_out"}
    code = CASES[0][3]
    monkeypatch.setitem(fpr.FAMILY_COUNTERS, "args", lambda res: 12345)  # must not leak into another family
    assert fpr.run_snippet("python", "branch", code) == 1


def test_runner_sums_literals_with_named_units():
    assert fpr._args_from_functions({"functions": [{"args": 2}], "anonymous_literals": [{"args": 3}]}) == 5
    assert fpr._args_from_functions({"functions": [{"args": 2}]}) == 2
