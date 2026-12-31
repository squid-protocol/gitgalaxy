"""#11664: an abend a HANDLE ABEND exit recovered does not end the task, so a LINKed program's COMMAREA, containers
and delay total are still its result and are still compared."""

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
def test_only_an_abend_that_ended_the_task_drops_what_it_left(log, ended, linked):
    events = [*([ABEND] * len(log)), *STATE]
    kept = [e["event"] for e in cc.linked_result({"linked": linked}, events, {"events": log}) if e != ABEND]
    assert kept == ([] if ended else ["CONTAINERS", "DELAYED", *(["COMMAREA"] if linked else [])])


def test_with_no_stub_log_an_abend_event_ends_the_task():
    assert cc.linked_result({"linked": True}, [ABEND, *STATE]) == [ABEND]


@pytest.mark.parametrize("log, ended", [([EXIT], False), ([END], True)], ids=["recovered", "ended"])
def test_a_port_that_left_another_commarea_is_reported_unless_the_task_ended(log, ended):
    case, res = {"linked": True}, {"events": log}
    sides = [cc.linked_result(case, [ABEND, {"event": "COMMAREA", "commarea": {"A": v}}], res) for v in ("a", "b")]
    d = cc.compare_events(*sides)
    assert (d["equal"] == d["events"]) is ended


@pytest.mark.parametrize("log, ended", [([EXIT], False), ([END], True)], ids=["recovered", "ended"])
def test_the_callers_request_object_is_judged_after_a_recovered_abend(log, ended):
    res = {"linked_commarea": {"A": "a"}, "events": log, "screens": [], "text": []}
    java = [ABEND, {"event": "COMMAREA", "commarea": {"A": "b"}, "commarea_dto": True}]
    diff = ec.caller_object_diff({"program": "AAA"}, {"name": "s", "plain_entry": True}, res, java)
    assert (diff is None) is ended
