"""#11193: an all-text CALL case is driven through the port's byte areas (withCallAreas) as well as its CobolRef
arguments. Before, handleCall's area copies were never taken for such a case, so a mutant in them always survived."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_call as call  # noqa: E402
import mutation as mu  # noqa: E402

CASE = {
    "name": "t",
    "kind": "call",
    "program": "SUBP",
    "clock": "2022/07/18 10:30:15.00",
    "using": [{"name": "LS-A", "size": 2}, {"name": "LS-B", "size": 3}],
    "calls": [{"name": "one", "args": ["ab", ""]}, {"name": "two", "args": ["cd", "x"]}],
}
AREAS_SVC = "    public void withCallAreas(byte[]... areas) {\n"
RECORDS = b"abOK +0000cdOK +0004"


def test_a_port_with_areas_is_driven_through_them_on_a_fresh_service():
    java = call.java_test(CASE, AREAS_SVC)
    assert "subpService.handleCall(a0, a1)" in java  # the CobolRef pass stays
    assert "fresh = beans.createBean(" in java and "fresh.withCallAreas(areas);" in java
    # blank arguments: only the bytes can carry the input
    assert 'fresh.handleCall(CobolRef.of(""), CobolRef.of(""))' in java
    assert java.count("{") == java.count("}")


@pytest.mark.parametrize(
    "change,svc",
    [
        ({}, ""),
        ({"datasets": {"F": {}}}, AREAS_SVC),
        ({"using": [{"name": "G", "size": 2, "record": {"copybook": "g.cpy", "name": "G"}}]}, AREAS_SVC),
    ],
)
def test_who_is_not_driven_through_areas(change, svc):
    assert call.drives_areas(CASE, AREAS_SVC)
    assert not call.drives_areas({**CASE, **change}, svc)


def _prove(monkeypatch, tmp_path, areas):
    def run_java(case, corpus, work, *a):
        work.mkdir(parents=True)
        if areas is not None:
            (work / "AREAS.out").write_bytes(areas)
        return RECORDS

    monkeypatch.setattr(call, "run_cobol", lambda *a: RECORDS)
    monkeypatch.setattr(call, "run_java", run_java)
    monkeypatch.setattr(call.common, "program_file", lambda *a: tmp_path / "SUBP.cbl")
    monkeypatch.setattr(call.common, "read_program", lambda *a: ("", "latin-1"))
    monkeypatch.setattr(call.common, "compile_options", lambda *a: ("", ""))
    monkeypatch.setattr(call, "_lower_hlasm", lambda case, corpus, source: source)
    monkeypatch.setattr(call.cov, "write_run_coverage", lambda *a, **k: None)
    monkeypatch.setattr(call.equivalence_oracle, "for_case", lambda case: {})
    rc = call.run_case(CASE, tmp_path, tmp_path / "w")
    return rc, json.loads((tmp_path / "w" / "report.json").read_text(encoding="utf-8"))


def test_equal_areas_prove_and_are_reported(monkeypatch, tmp_path):
    rc, report = _prove(monkeypatch, tmp_path, RECORDS)
    assert rc == 0 and report["proven"] and report["outputs"]["AREAS"]["equal"] == 2


def test_a_port_with_no_areas_is_judged_on_its_calls_alone(monkeypatch, tmp_path):
    rc, report = _prove(monkeypatch, tmp_path, None)
    assert rc == 0 and set(report["outputs"]) == {"CALLS"}


@pytest.mark.parametrize("areas,killer", [(b"abOK +0000cdNO +0004", "call 2 [areas]"), (RECORDS[:10], "call 2 [areas]"),
                                          (b"", "call 1 [areas]")])  # fmt: skip
def test_a_difference_or_a_missing_record_in_the_areas_refutes(monkeypatch, tmp_path, areas, killer):
    rc, report = _prove(monkeypatch, tmp_path, areas)
    assert rc == 1 and not report["proven"] and report["feedback"]
    assert killer in mu.killers(report) and "call 2" not in mu.killers(report)


def test_a_call_may_state_a_caller_with_shorter_items():
    one = {"name": "one", "args": ["a", "xyz"]}
    assert call.caller_areas(CASE, Path(), one) == [b"a ", b"xyz"]
    assert call.caller_areas(CASE, Path(), {**one, "area_sizes": [1, 3]}) == [b"a", b"xyz"]
    for bad in ([1], [0, 3], [3, 3], [True, 3], [1, 2]):  # the last would drop the z, which the COBOL side passes
        with pytest.raises(call.Unsupported):
            call.caller_areas(CASE, Path(), {**one, "area_sizes": bad})
