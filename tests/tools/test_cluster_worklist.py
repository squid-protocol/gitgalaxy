"""The worklist splits open survivors into what the facts pass settles and what needs a fix, and states nothing
(#11660). Fixture ledgers only: nothing is translated."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cluster_worklist as cw

FACT = "no statement of the port reads the field again"


def _row(i, before="int f1_total = 0;", after="int f1_total = 1;", op="CON", line=1):
    return {"id": i, "op": op, "file": "P.java", "line": line, "before": before, "after": after}


def _fact(result="local-unread", fact=FACT):
    return {"result": result, "fact": fact, "date": "2026-01-01"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Cases a (estate-1) and b (estate-2); `facts` maps a mutant id to what `settle` finds; each port is P.java."""
    state = {"facts": {}, "port": "int f1_total = 0;\n", "broken": set(), "ledger": {}, "notes": {}}
    for name, corpus in (("a", "estate-1"), ("b", "estate-2")):
        (tmp_path / "cases" / name).mkdir(parents=True)
        (tmp_path / "cases" / name / "case.json").write_text(json.dumps({"corpus": corpus}), encoding="utf-8")

    def det_port(case, work):
        if case in state["broken"]:
            raise SystemExit("no det port")
        port = work / "det" / case / "port"
        port.mkdir(parents=True, exist_ok=True)
        (port / "P.java").write_text(state["port"], encoding="utf-8")
        return port

    def settle(case, work, survived):
        print("progress")
        return {s["id"]: state["facts"][s["id"]] for s in survived if s["id"] in state["facts"]}, {}, 0, False

    def no_write(*args, **kwargs):
        raise AssertionError("the dry run must write no verdict or attempt")

    monkeypatch.setattr(cw.dm, "CASES", tmp_path / "cases")
    monkeypatch.setattr(cw.dm, "load", lambda *a, **k: state["ledger"])
    monkeypatch.setattr(
        cw.dm,
        "load_survivors",
        lambda path=None, case=None: {c: v for c, v in state["notes"].items() if case in (None, c)},
    )
    monkeypatch.setattr(cw.dm, "translate", lambda cases, work: None)
    for name in ("state", "write_survivors", "write"):
        monkeypatch.setattr(cw.dm, name, no_write)
    monkeypatch.setattr(cw.sa, "add_attempts", no_write)
    monkeypatch.setattr(cw.sa, "det_port", det_port)
    monkeypatch.setattr(cw.sa, "settle", settle)
    state["work"] = tmp_path / "work"
    return state


def _ledger(world, **cases):
    world["ledger"] = {case: {"survived": rows} for case, rows in cases.items()}


def _doc(world):
    measured = cw.measure(world["ledger"], [], world["work"])
    return cw.worklist(world["ledger"], cw.dm.load_survivors(), measured)


def test_a_settled_survivor_is_auto_and_an_unsettled_one_needs_a_fix(world):
    _ledger(world, a=[_row("1"), _row("2")])
    world["facts"] = {"1": _fact()}
    doc = _doc(world)
    cell = doc["cells"][0]
    assert (cell["open"], cell["auto"], cell["fix"], cell["unmeasured"]) == (2, 1, 1, 0)
    assert cell["effort"] == "mixed: attacks per site"
    assert doc["problems"] == {}


def test_an_accounted_survivor_is_not_counted_and_a_stated_gap_is_not_auto(world):
    _ledger(world, a=[_row("1"), _row("2"), _row("3")])
    world["facts"] = {"1": _fact(), "2": _fact(), "3": _fact()}
    world["notes"] = {
        "a": [{"id": "1", "verdict": "equivalent"}, {"id": "2", "verdict": "harness-gap"}],
    }
    doc = _doc(world)
    cell = doc["cells"][0]
    assert (cell["open"], cell["auto"], cell["fix"]) == (2, 1, 1)
    assert doc["totals"]["regap"] == 1


def test_a_moved_line_is_unmeasured_never_auto(world):
    _ledger(world, a=[_row("1", line=2), _row("2")])
    world["facts"] = {"1": _fact(), "2": _fact()}
    cell = _doc(world)["cells"][0]
    assert (cell["auto"], cell["unmeasured"], cell["fix"]) == (1, 1, 0)


def test_a_case_that_does_not_translate_is_listed_and_the_others_are_measured(world):
    _ledger(world, a=[_row("1"), _row("2")], b=[_row("3")])
    world["facts"] = {"3": _fact()}
    world["broken"] = {"a"}
    doc = _doc(world)
    cell = doc["cells"][0]
    assert (cell["auto"], cell["unmeasured"], cell["fix"]) == (1, 2, 0)
    assert cell["effort"] == "not measured"
    assert list(doc["problems"]) == ["a"]


def test_a_reason_state_would_refuse_refuses_the_whole_case(world):
    _ledger(world, a=[_row("1"), _row("2")])
    # `unreachable` with a reason about the tests is what `dm.reason_problems` refuses
    world["facts"] = {"1": _fact("no-entry-path", "no test ever reaches it"), "2": _fact()}
    doc = _doc(world)
    assert doc["totals"]["auto"] == 0 and doc["totals"]["fix"] == 2
    assert "refuse all 2 verdicts" in doc["problems"]["a"]


@pytest.mark.parametrize(
    "row, label",
    [
        ({"fix": 0, "auto": 3}, "facts pass only"),
        ({"fix": 0, "auto": 3, "unmeasured": 2}, "not measured"),
        ({"fix": 2, "auto": 1}, "mixed: attacks per site"),
        ({"fix": 2, "mixed": True}, "mixed: attacks per site"),
        ({"fix": 2, "fix_cases": 1}, "one case: attack"),
        ({"fix": 2, "fix_cases": 2}, "likely 1 PR"),
    ],
)
def test_effort_labels(row, label):
    assert cw.effort({"auto": 0, "unmeasured": 0, "mixed": False, "fix_cases": 2, **row}) == label


def test_most_to_fix_first_then_most_open_then_id(world):
    big = [_row(f"b{i}", "return x;", "return y;") for i in range(3)]
    facts_only = [_row(f"c{i}", "i++;", "i--;") for i in range(4)]
    ties = [_row(f"d{i}", "a();", "b();") for i in range(2)] + [_row(f"e{i}", "c();", "d();") for i in range(2)]
    _ledger(world, a=[*big, *facts_only, *ties])
    world["facts"] = {r["id"]: _fact() for r in facts_only}
    world["port"] = "return x;\n"
    cells = _doc(world)["cells"]
    # only `return x;` is a line of the port, so only it can need a fix: it leads although another cell has more open
    assert [(c["fix"], c["open"]) for c in cells] == [(3, 3), (0, 4), (0, 2), (0, 2)]
    assert cells[2]["id"] < cells[3]["id"]


def test_the_report_goes_to_stdout_alone_and_every_cell_is_in_the_json(world, capfd):
    _ledger(world, a=[_row("1"), _row("2")])
    world["facts"] = {"1": _fact()}
    assert cw.main(["--work", str(world["work"]), "--no-solver", "--json"]) == 0
    out = capfd.readouterr()
    doc = json.loads(out.out)
    assert doc["totals"] == {**doc["totals"], "cells": 1, "open": 2, "auto": 1, "fix": 1, "unmeasured": 0}
    assert "progress" in out.err


def test_the_list_names_the_cell_and_is_written_to_out(world, tmp_path):
    _ledger(world, a=[_row("1", "a || b;", "a && b;"), _row("2", "a || b;", "a && b;")])
    out = tmp_path / "list.txt"
    assert cw.main(["--work", str(world["work"]), "--no-solver", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert f"[{_doc(world)['cells'][0]['id']}]" in text
    assert "`a \\|\\| b;`" in text
    assert "No verdict was stated" in text


def test_long_lines_are_shown_where_they_differ():
    same = "x" * 80
    before, after = cw.snippets(same + "OLD", same + "NEW")
    assert before != after and before.startswith("...") and before.endswith("OLD")


def test_no_ledger_is_an_error(world, capsys):
    assert cw.main(["--work", str(world["work"]), "--no-solver"]) == 1
    assert "fetch" in capsys.readouterr().err


def test_without_z3_it_refuses_unless_told(world, monkeypatch, capsys):
    monkeypatch.setattr(cw.importlib.util, "find_spec", lambda name: None)
    assert cw.main(["--work", str(world["work"])]) == 1
    assert "solver" in capsys.readouterr().err
