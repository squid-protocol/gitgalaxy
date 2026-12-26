"""Tests for tests/tools/mutant_file_report.py (#11660): fixtures only, no network, no committed counts."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mutant_file_report as mfr

FROZEN = Path(__file__).resolve().parents[1] / "fixtures" / "evidence_report"


def _measured(unaccounted, **extra):
    counts = {"mutants": 90, "chosen": 20, "killed": 12, "survived": 8, "accounted": 8 - unaccounted}
    return {"current": True, "det_port": "raw", "unaccounted": unaccounted, **counts, **extra}


def _program(name, mutation, statements=10):
    return {"program": name, "mutation": mutation, "translation": {"statements": statements}}


def _reports(tmp_path):
    estates = {
        "alpha": [
            _program("src/current.cbl", _measured(3)),
            _program("src/drifted.cbl", _measured(0, drifted=["oracle"])),
            _program("src/stale.cbl", _measured(5, current=False, drifted=["harness"])),
            _program("src/unmeasured.cbl", {"current": False, "det_port": "not measured (no det_mutation/ entry)"}),
        ],
        "a-new-estate": [
            _program("x/scope.cbl", {"current": False, "det_port": "not in scope: ends at L4 (#11407)"}),
            _program("x/old.cbl", {"det_port": "not yet measured (#4628)"}, statements=None),
        ],
    }
    for estate, programs in estates.items():
        path = tmp_path / "reports" / estate / "report.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"estate": estate, "programs": programs}), encoding="utf-8")
    return tmp_path / "reports"


def _rows(tmp_path, loc=lambda _e, _p: None):
    return {r["program"]: r for r in mfr.rows_of(mfr.local_reports(_reports(tmp_path)), loc)}


def test_every_mutation_shape_gets_its_state(tmp_path):
    states = {name: row["state"] for name, row in _rows(tmp_path).items()}
    assert states == {
        "src/current.cbl": "current",
        "src/drifted.cbl": "drifted",
        "src/stale.cbl": "stale",
        "src/unmeasured.cbl": "not-measured",
        "x/scope.cbl": "out-of-scope",
        "x/old.cbl": "not-measured",
    }


def test_a_number_the_report_lacks_is_blank_and_a_zero_stays_zero(tmp_path):
    rows = _rows(tmp_path)
    assert rows["src/drifted.cbl"]["unaccounted"] == 0
    assert rows["src/stale.cbl"]["unaccounted"] == 5
    assert (rows["src/current.cbl"]["mutants"], rows["src/current.cbl"]["chosen"]) == (90, 20)
    for name in ("src/unmeasured.cbl", "x/scope.cbl", "x/old.cbl"):
        assert all(rows[name][k] is None for k in mfr.MUTATION_COUNTS), name
    assert rows["x/old.cbl"]["statements"] is None


def test_loc_counts_the_checkout_file_and_is_blank_when_it_is_not_there(tmp_path):
    source = tmp_path / "corpora" / "alpha" / "src"
    source.mkdir(parents=True)
    (source / "current.cbl").write_bytes(b"one\r\ntwo \xff\xfe\nthree")
    (source / "stale.cbl").write_bytes(b"")
    loc = mfr.corpus_loc(tmp_path / "corpora")
    assert loc("alpha", "src/current.cbl") == 3
    assert loc("alpha", "src/stale.cbl") == 0
    assert loc("alpha", "src/drifted.cbl") is None
    assert loc("a-new-estate", "x/scope.cbl") is None


@pytest.mark.parametrize("by", [s for s in mfr.SORTS if s != "program"])
def test_sorting_is_largest_first_with_blanks_last(tmp_path, by):
    rows = mfr.sort_rows(list(_rows(tmp_path, lambda _e, p: None if "x/" in p else len(p)).values()), by)
    values = [r[by] for r in rows]
    have = [v for v in values if v is not None]
    assert values == sorted(have, reverse=True) + [None] * (len(values) - len(have))


def test_sorting_by_program_is_by_estate_then_name(tmp_path):
    rows = mfr.sort_rows(list(_rows(tmp_path).values()), "program")
    keys = [(r["estate"], r["program"]) for r in rows]
    assert keys == sorted(keys)


def test_totals_skip_blanks_and_stay_blank_with_nothing_to_add(tmp_path):
    sums = {t["estate"]: t for t in mfr.totals(list(_rows(tmp_path).values()))}
    assert sums["alpha"]["unaccounted"] == 8
    assert sums["alpha"]["not-measured"] == 1
    assert sums["a-new-estate"]["unaccounted"] is None
    assert sums["a-new-estate"]["statements"] == 10
    assert sums["all"]["programs"] == 6
    assert sums["all"]["unaccounted"] == 8
    assert sums["all"]["loc_missing"] == 6


def test_main_writes_markdown_and_json(tmp_path, capsys):
    reports = str(_reports(tmp_path))
    assert mfr.main(["--reports", reports, "--no-loc"]) == 0
    text = capsys.readouterr().out
    assert "| alpha | `src/stale.cbl` | stale | 10 |  | 90 | 20 | 12 | 8 | 3 | 5 |" in text
    assert "6 of 6 programs" in text
    out = tmp_path / "rows.json"
    assert mfr.main(["--reports", reports, "--corpora", str(tmp_path), "--json", "--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["rows"][0]["program"] == "src/stale.cbl"
    assert data["totals"][-1]["estate"] == "all"


def test_no_report_is_an_error_not_an_empty_table(tmp_path, capsys, monkeypatch):
    assert mfr.main(["--reports", str(tmp_path)]) == 1
    monkeypatch.setattr(mfr.gb, "fetch_tip", lambda _root: None)
    assert mfr.main([]) == 1
    assert capsys.readouterr().out == ""


def test_published_reports_reads_each_estate_from_the_generated_tip(monkeypatch):
    names = [f"{mfr.PUBLISHED}/notes.txt", f"{mfr.PUBLISHED}/b/report.json", f"{mfr.PUBLISHED}/a/report.json"]
    monkeypatch.setattr(mfr.gb, "fetch_tip", lambda _root: "tip")
    monkeypatch.setattr(mfr.gb, "_git", lambda *_args: "\n".join(names))
    monkeypatch.setattr(mfr.gb, "read_at", lambda _tip, rel, _root: json.dumps({"estate": rel[-13]}).encode())
    assert [r["estate"] for r in mfr.published_reports()] == ["a", "b"]


def test_every_program_of_the_frozen_reports_gets_one_row():
    reports = mfr.local_reports(FROZEN)
    rows = mfr.rows_of(reports, lambda _e, _p: None)
    assert reports
    assert len(rows) == sum(len(r["programs"]) for r in reports)
