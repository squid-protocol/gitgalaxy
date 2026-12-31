"""#11664: an abend a HANDLE ABEND exit recovered does not end the task, so a LINKed program's containers and delay
total are still its result and are still compared. Its COMMAREA is its caller's storage, so it is compared after an
abend that ended the task too (#4534)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as ec  # noqa: E402

cc = ec.cics_compare

EXIT = "ABEND abcode=HCX1 cause=ABEND outcome=exit exit=HCSUB.SUB-ABEND"
END = "ABEND abcode=AEYH cause=CONDITION outcome=terminated"
ABEND = {"event": "ABEND", "abcode": "HCX1"}
STATE = [{"event": e} for e in ("CONTAINERS", "DELAYED", "COMMAREA")]
ENDS = {"none": ([], False), "recovered": ([EXIT], False), "ended": ([END], True), "then-ended": ([EXIT, END], True)}


@pytest.mark.parametrize("linked", [True, False], ids=["linked", "not-linked"])
@pytest.mark.parametrize("log, ended", ENDS.values(), ids=ENDS)
def test_an_abend_that_ended_the_task_drops_what_it_left_but_a_linked_callers_commarea(log, ended, linked):
    events = [*([ABEND] * len(log)), *STATE]
    kept = [e["event"] for e in cc.linked_result({"linked": linked}, events, {"events": log}) if e != ABEND]
    assert kept == [*([] if ended else ["CONTAINERS", "DELAYED"]), *(["COMMAREA"] if linked else [])]


def test_with_no_stub_log_an_abend_event_ends_the_task():
    assert cc.linked_result({"linked": True}, [ABEND, *STATE]) == [ABEND, STATE[-1]]
    assert cc.linked_result({}, [ABEND, *STATE]) == [ABEND]


@pytest.mark.parametrize("log", [[EXIT], [END]], ids=["recovered", "ended"])
def test_a_port_that_left_another_commarea_is_reported_whether_or_not_the_task_ended(log):
    case, res = {"linked": True}, {"events": log}
    sides = [cc.linked_result(case, [ABEND, {"event": "COMMAREA", "commarea": {"A": v}}], res) for v in ("a", "b")]
    d = cc.compare_events(*sides)
    assert d["equal"] < d["events"]


@pytest.mark.parametrize("log, ended", [([EXIT], False), ([END], True)], ids=["recovered", "ended"])
def test_the_callers_request_object_is_judged_after_a_recovered_abend(log, ended):
    res = {"linked_commarea": {"A": "a"}, "events": log, "screens": [], "text": []}
    java = [ABEND, {"event": "COMMAREA", "commarea": {"A": "b"}, "commarea_dto": True}]
    diff = ec.caller_object_diff({"program": "AAA"}, {"name": "s", "plain_entry": True}, res, java)
    assert (diff is None) is ended


@pytest.mark.parametrize("linked", [True, False], ids=["linked", "not-linked"])
def test_the_harness_says_a_linked_cases_commarea_is_its_callers(linked):
    """The port's `abended()` writes the area back when `callerCommarea()`: any LINKed level, or this flag on the
    level-1 task a `linked` case runs its program as."""
    case = {"linked": linked}
    assert ec.caller_commarea(case).startswith(".withCallerCommarea()") is linked


def test_the_runtime_copies_the_commarea_back_when_a_caller_shares_it():
    root = Path(__file__).resolve().parents[2] / "gitgalaxy" / "tools" / "cobol_to_java"
    runtime = (root / "det" / "cobolrt" / "cics" / "DetCics.java").read_text(encoding="utf-8")
    body = runtime.split("T abended(CicsTask task, Runnable caBack")[1].split("return goback.get();")[0]
    assert "if (task.callerCommarea()) {" in body
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_transaction_forge import CICS_TASK_JAVA

    assert "return level > 1 || callerCommarea;" in CICS_TASK_JAVA


@pytest.mark.parametrize("length, java_kept", [(0, False), (20, True), (None, True)], ids=["none", "20", "whole"])
def test_a_scenario_that_passes_no_area_has_no_commarea_to_leave(length, java_kept):
    sc = {"commarea": {"A": "a"}, **({} if length is None else {"commarea_length": length})}
    left = {"event": "COMMAREA", "commarea": {"A": "a"}}
    cev, jev = ec.mask_absent_commarea(sc, [ABEND], [ABEND, left], [0])
    assert cev == [ABEND] and (left in jev) is java_kept
    assert ec.mask_absent_commarea(sc, [ABEND, left], [ABEND], [0])[0] == [ABEND, left]  # COBOL's is never dropped
