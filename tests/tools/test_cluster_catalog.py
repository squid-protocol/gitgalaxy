"""The survivor cell catalog keeps one id per shape and never drops a cell (#11660)."""

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cluster_catalog as cc

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "evidence-refresh.yml"


def _row(i, before="int f1_total = 0;", after="int f1_total = 1;", op="CON"):
    return {"id": i, "op": op, "before": before, "after": after}


def _ledger(**cases):
    return {case: {"survived": rows} for case, rows in cases.items()}


def _only(doc):
    assert len(doc["cells"]) == 1
    return doc["cells"][0]


@pytest.fixture
def cases(tmp_path, monkeypatch):
    for name, corpus in (("a", "estate-1"), ("b", "estate-2")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "case.json").write_text(json.dumps({"corpus": corpus}), encoding="utf-8")
    monkeypatch.setattr(cc.dm, "CASES", tmp_path)
    return tmp_path


def test_the_id_survives_renumbering_and_respacing(cases):
    one = cc.catalog(_ledger(a=[_row("1"), _row("2")]), {})
    other = cc.catalog(
        _ledger(a=[_row("7", "int   f9_total = 0;", "int f9_total = 1;"), _row("8")]), {}
    )  # fmt: skip
    assert _only(one)["id"] == _only(other)["id"]
    assert _only(one)["id"] == cc.cell_id("CON | int fN_total = 0; | int fN_total = 1;")


def test_the_operator_and_the_case_of_the_text_are_part_of_the_id():
    base = cc.cell_id("CON | x | y")
    assert base != cc.cell_id("DEL | x | y")
    assert base != cc.cell_id("CON | X | y")


def test_two_shapes_with_one_id_are_refused(cases, monkeypatch):
    monkeypatch.setattr(cc, "cell_id", lambda key: "c:00000000")
    with pytest.raises(SystemExit, match="share the id"):
        cc.catalog(_ledger(a=[_row("1"), _row("2", op="DEL")]), {})


def test_status_follows_the_verdicts_and_a_gap_stays_open(cases):
    ledger = _ledger(a=[_row("1"), _row("2")])

    def cell(*verdicts):
        stated = {"a": [{"id": str(n), "verdict": v} for n, v in enumerate(verdicts, 1)]}
        return _only(cc.catalog(ledger, stated))

    assert cell()["status"] == "unsolved"
    assert cell("equivalent")["status"] == "partially-solved"
    assert cell("equivalent", "unreachable")["status"] == "solved"
    gap = cell("harness-gap", "case-gap")
    assert (gap["status"], gap["open"], gap["gaps"], gap["accounted"]) == ("unsolved", 2, 2, 0)


def test_a_cell_is_kept_when_it_shrinks_goes_and_returns(cases):
    first = cc.catalog(_ledger(a=[_row("1"), _row("2")]), {})
    one = cc.catalog(_ledger(a=[_row("1")]), {}, first)
    assert (_only(one)["id"], _only(one)["open"]) == (_only(first)["id"], 1)
    gone = cc.catalog(_ledger(a=[]), {}, one)
    assert (_only(gone)["status"], _only(gone)["open"], _only(gone)["case_count"]) == ("gone", 0, 0)
    back = cc.catalog(_ledger(b=[_row("3")]), {}, gone)
    assert (_only(back)["id"], _only(back)["status"]) == (_only(first)["id"], "unsolved")


def test_a_single_survivor_is_only_totalled(cases):
    doc = cc.catalog(_ledger(a=[_row("1")]), {})
    assert doc["cells"] == []
    assert (doc["totals"]["open"], doc["totals"]["uncataloged_shapes"], doc["totals"]["uncataloged_open"]) == (1, 1, 1)


def test_cases_and_estates_are_counted_and_the_order_is_stable(cases):
    rows = [_row("1"), _row("2", op="DEL"), _row("3", op="DEL")]
    doc = cc.catalog(_ledger(b=rows, a=rows, c=[_row("4", op="DEL")]), {})
    assert [c["op"] for c in doc["cells"]] == ["DEL", "CON"]  # most open first
    assert doc["cells"][0]["case_count"] == 3
    assert doc["cells"][0]["estates"] == ["estate-1", "estate-2", "unknown"]
    assert doc == cc.catalog(_ledger(c=[_row("4", op="DEL")], a=rows, b=rows), {})


def test_long_text_is_cut_but_the_id_reads_all_of_it(cases):
    a, b = "x" * 300 + "a", "x" * 300 + "b"
    doc = cc.catalog(_ledger(a=[_row("1", a), _row("2", a), _row("3", b), _row("4", b)]), {})
    assert len({c["id"] for c in doc["cells"]}) == 2
    assert all(len(c["before"]) == cc.SNIPPET + 3 for c in doc["cells"])


@pytest.mark.parametrize(
    "before, issue",
    [
        ("if (to >= 0) return GOTO | to;", 11612),
        ("} else if (ca instanceof FooWs) {", 11612),
        ("Cobol.swapTruncOpt(optBefore);", 11612),
        ("int f1_total = 0;", None),
    ],
)
def test_a_named_family_names_its_issue(before, issue):
    assert cc.family_of(f"DEL | {before} | x")[0] == issue


def test_the_cli_keeps_the_previous_catalog_and_refuses_an_empty_ledger(cases, monkeypatch, tmp_path, capsys):
    out = tmp_path / "catalog.json"
    args = ["--json", "--previous", str(out), "--out", str(out)]
    monkeypatch.setattr(cc.dm, "load_survivors", lambda: {})
    monkeypatch.setattr(cc.dm, "load", lambda: _ledger(a=[_row("1"), _row("2")]))
    assert cc.main(args) == 0  # no previous file yet
    monkeypatch.setattr(cc.dm, "load", lambda: _ledger(a=[]))
    assert cc.main(args) == 0
    kept = out.read_text(encoding="utf-8")
    assert json.loads(kept)["totals"]["gone"] == 1
    monkeypatch.setattr(cc.dm, "load", lambda: {})
    assert cc.main(args) == 1  # a failed fetch must not mark every cell gone
    assert out.read_text(encoding="utf-8") == kept
    assert "no ledger" in capsys.readouterr().err


def test_evidence_refresh_publishes_the_catalog_after_the_runs_with_no_new_permission():
    job = yaml.safe_load(WF.read_text(encoding="utf-8"))["jobs"]["publish-report"]
    assert job["permissions"] == {"contents": "write"}
    runs = [s.get("run", "") for s in job["steps"]]
    at = next(i for i, r in enumerate(runs) if "cluster_catalog.py" in r)
    assert at > next(i for i, r in enumerate(runs) if "--stamp detmut-runs" in r)
    step = runs[at]
    order = [
        "det_mutation.py fetch",
        "generated_branch.py fetch",
        "cluster_catalog.py --json",
        "generated_branch.py publish",
    ]
    assert sorted(order, key=step.index) == order
