"""#11193: a CALL case plans file-status faults (`file_faults`), as a batch case's fault run does.

A CALL case runs every call in ONE process, so a fault's NTH counts that operation on that DD across the calls
before it. The plan is the same `DD OP NTH STATUS` file both runtimes read (ggfault.c on the COBOL side, CobolFiles on
the Java side); a fault no call reached is refused, so a miscounted NTH cannot pass as a call that tested nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_call as call  # noqa: E402


def _case(*faults: dict) -> dict:
    return {"datasets": {"TRNXFILE": {}, "XREFFILE": {}}, "file_faults": list(faults)}


def test_a_case_with_no_faults_plans_nothing():
    assert call.file_fault_plan({"datasets": {}}) == []


def test_the_plan_is_the_line_format_both_runtimes_read():
    case = _case({"dd": "TRNXFILE", "op": "OPEN", "nth": 7, "status": "35"},
                 {"dd": "XREFFILE", "op": "READ", "nth": "*", "status": "46"})  # fmt: skip
    assert call.file_fault_plan(case) == ["TRNXFILE OPEN 7 35", "XREFFILE READ * 46"]


@pytest.mark.parametrize(
    "fault",
    [
        {"dd": "NOSUCH", "op": "OPEN", "nth": 1, "status": "35"},  # a DD the case does not declare
        {"dd": "TRNXFILE", "op": "OPENN", "nth": 1, "status": "35"},  # a misspelt operation
        {"dd": "TRNXFILE", "op": "OPEN", "nth": 0, "status": "35"},
        {"dd": "TRNXFILE", "op": "OPEN", "nth": "2", "status": "35"},
        {"dd": "TRNXFILE", "op": "OPEN", "nth": 1, "status": "3"},
        {"dd": "TRNXFILE", "op": "OPEN", "nth": 1, "status": 35},
    ],
)
def test_a_fault_that_could_plan_nothing_is_refused(fault):
    with pytest.raises(call.Unsupported):
        call.file_fault_plan(_case(fault))


def test_a_planned_fault_the_run_never_reached_is_refused(tmp_path):
    case = _case({"dd": "TRNXFILE", "op": "OPEN", "nth": 7, "status": "35"})
    log = tmp_path / "FAULTS"
    with pytest.raises(RuntimeError, match="never fired on the Java side"):
        call.check_faults_fired(case, log, "Java")  # no log at all
    log.write_text("TRNXFILE OPEN 6 35\n", encoding="ascii")  # the 6th, not the 7th
    with pytest.raises(RuntimeError, match="never fired"):
        call.check_faults_fired(case, log, "Java")
    log.write_text("TRNXFILE OPEN 6 35\nTRNXFILE OPEN 7 35\n", encoding="ascii")
    call.check_faults_fired(case, log, "Java")


def test_a_star_fault_is_met_by_any_count(tmp_path):
    case = _case({"dd": "XREFFILE", "op": "READ", "nth": "*", "status": "46"})
    log = tmp_path / "FAULTS"
    log.write_text("XREFFILE READ 3 46\n", encoding="ascii")
    call.check_faults_fired(case, log, "COBOL")
