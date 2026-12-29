"""The time-to-L5 estimate (#11660): the open backlog over the yield of merged PRs, always with its assumptions.
Fixture ledgers only."""

import datetime
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import l5_eta as eta

TODAY = datetime.date(2027, 1, 1)


def _catalog(cells=(), small=0):
    """Open recurring cells of the given sizes, plus `small` one-survivor shapes."""
    return {
        "cells": [{"id": f"c:{i}", "open": n} for i, n in enumerate(cells)],
        "totals": {"open": sum(cells) + small, "uncataloged_open": small},
    }


def _worklist(auto=0, unmeasured=0, fix=(), open_=0):
    return {
        "format": eta.cw.FORMAT,
        "measured": "Dry run of 2027-01-01 at commit abc",
        "totals": {"auto": auto, "unmeasured": unmeasured, "open": open_},
        "cells": [{"id": f"c:{i}", "fix": n} for i, n in enumerate(fix)],
    }


def _prs(doc):
    return doc["low"]["prs"], doc["high"]["prs"], doc["ceiling"]["prs"]


def test_nothing_open_needs_nothing():
    doc = eta.estimate(_catalog([0, 0]), TODAY)
    assert _prs(doc) == (0, 0, 0)
    assert doc["low"]["date"] == "2027-01-01"
    assert doc["top_cells"] == {"50": 0, "80": 0}


@pytest.mark.parametrize("fix, low, high", [(144, 1, 1), (145, 1, 2), (799, 1, 6), (800, 2, 6)])
def test_each_yield_boundary_rounds_up(fix, low, high):
    doc = eta.estimate(_catalog([1] * fix), TODAY)
    assert _prs(doc) == (low, high, fix)


def test_one_shape_is_never_more_than_one_pr():
    assert _prs(eta.estimate(_catalog([5000]), TODAY)) == (1, 1, 1)


def test_small_shapes_raise_the_ceiling_one_pr_each():
    doc = eta.estimate(_catalog([10], small=300), TODAY)
    assert _prs(doc) == (1, 3, 301)
    assert doc["backlog"]["small_shapes_open"] == 300


@pytest.mark.parametrize("auto, facts_prs", [(1, 1), (415, 1), (416, 2), (830, 2)])
def test_facts_only_work_is_counted_at_the_facts_pass_yield(auto, facts_prs):
    doc = eta.estimate(_catalog([auto]), TODAY, worklist=_worklist(auto=auto, fix=[0]))
    assert doc["facts_prs"] == facts_prs
    assert _prs(doc) == (facts_prs,) * 3


def test_a_stale_worklist_never_settles_or_holds_more_than_is_open_now():
    doc = eta.estimate(_catalog([3]), TODAY, worklist=_worklist(auto=50, fix=[90], open_=140))
    assert (doc["backlog"]["facts"], doc["backlog"]["fix"]) == (3, 0)
    assert _prs(doc) == (1, 1, 1)


def test_without_a_worklist_everything_is_fix_work_and_the_output_says_so():
    doc = eta.estimate(_catalog([10]), TODAY)
    assert (doc["backlog"]["facts"], doc["backlog"]["fix"], doc["facts_prs"]) == (None, 10, 0)
    assert "No worklist given" in eta.render(doc)


def test_the_ranked_head_counts_the_largest_cells_and_says_when_they_are_too_few():
    assert eta.estimate(_catalog([1, 6, 3]), TODAY)["top_cells"] == {"50": 1, "80": 2}
    doc = eta.estimate(_catalog([6], small=4), TODAY)
    assert doc["top_cells"] == {"50": 1, "80": None}
    assert "all the cells together hold less" in eta.render(doc)


def test_the_calendar_follows_the_rate():
    doc = eta.estimate(_catalog([1] * 799), TODAY, rate=4.0)
    assert (doc["high"]["days"], doc["high"]["date"]) == (2, "2027-01-03")


def test_mutant_file_totals_caveat_the_estimate_and_a_blank_number_is_not_zero():
    every = {"estate": "all", "programs": 9, "unaccounted": None, "stale": 2, "drifted": 1, "not-measured": 3}
    doc = eta.estimate(_catalog([10]), TODAY, mutant_files={"totals": [{"estate": "x"}, every]})
    assert "may be older): unknown unaccounted across 9 programs; 2 stale, 1 drifted, 3 not measured" in eta.render(doc)


@pytest.fixture
def ledgers(tmp_path, monkeypatch):
    rows = [{"id": str(i), "op": "CON", "before": "a = 0;", "after": "a = 1;"} for i in range(3)]
    state = {"ledger": {"case": {"survived": rows}}}
    monkeypatch.setattr(eta.dm, "CASES", tmp_path / "cases")
    monkeypatch.setattr(eta.dm, "load", lambda *a, **k: state["ledger"])
    monkeypatch.setattr(eta.dm, "load_survivors", lambda *a, **k: {})
    return state


def test_main_writes_markdown_and_json_with_the_calibration_and_assumptions(ledgers, tmp_path, capsys):
    (tmp_path / "w.json").write_text(json.dumps(_worklist(auto=1, open_=3)), encoding="utf-8")
    out = tmp_path / "out" / "eta.json"
    args = ["--today", "2027-01-01", "--worklist", str(tmp_path / "w.json")]
    assert eta.main([*args, "--json", "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert (doc["format"], doc["backlog"]["open"], doc["backlog"]["facts"]) == (eta.FORMAT, 3, 1)
    assert eta.main(args) == 0
    text = capsys.readouterr().out
    assert all(a in text for a in eta.ASSUMPTIONS)
    assert "#11644" in text and "#11639" in text and "#11623" in text


@pytest.mark.parametrize("rate", ["0", "-1", "nan", "inf"])
def test_a_rate_that_gives_no_date_is_refused(ledgers, rate):
    assert eta.main(["--prs-per-day", rate]) == 1


def test_no_ledger_is_not_read_as_nothing_left(ledgers, capsys):
    ledgers["ledger"] = {}
    assert eta.main([]) == 1
    assert "no ledger" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["--worklist", "--mutant-files"])
@pytest.mark.parametrize("content", [None, "not json", "[]", "{}", '{"format": "other", "totals": []}'])
def test_a_bad_input_file_stops_the_run(ledgers, tmp_path, flag, content):
    path = tmp_path / "in.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit, match="l5_eta:"):
        eta.main([flag, str(path)])
