"""#9630 (X26): the proof compares the UCTRANST a task leaves on its terminal after SET TERMINAL.

Neither side reported what the task left on its terminal, so SET TERMINAL UCTRANST(450) and (451) on the
task's own terminal looked alike. The stub and the Java harness now record one `UCTRANST-LEFT` event at the task's end,
only when a SET succeeded; it is taken as not backed out by an abend (register X26), so an abended task keeps it."""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "tools"))
import cics_crucible_compare  # noqa: E402
import equivalence_cics_compare as cc  # noqa: E402

NAMES = ("UCTRAN", "NOUCTRAN", "TRANIDONLY")


def _left(name):
    return {"event": "UCTRANST-LEFT", "uctranst": name}


@pytest.mark.parametrize("name", NAMES)
def test_the_stub_event_is_parsed_and_equal_values_are_equal(name):
    events = cc.cobol_events({"events": [f"UCTRANST-LEFT uctranst={name}"], "screens": [], "text": []})
    assert events == [_left(name)]
    assert not cc.compare_events(events, [_left(name)])["diffs"]


@pytest.mark.parametrize("cobol,java", [(a, b) for a in NAMES for b in NAMES if a != b])
def test_a_differing_value_is_a_difference(cobol, java):
    out = cc.compare_events([_left(cobol)], [_left(java)])
    assert out["diffs"][0]["fields"][0]["field"] == "uctranst"


@pytest.mark.parametrize("cobol,java", [([_left("UCTRAN")], []), ([], [_left("UCTRAN")])])
def test_a_set_on_one_side_only_is_a_difference(cobol, java):
    assert cc.compare_events(cobol, java)["diffs"]


def test_it_is_an_end_state_an_abended_task_keeps():
    assert "UCTRANST-LEFT" in cc._STATE_EVENTS
    events = [{"event": "ABEND", "abcode": "ABCD"}, {"event": "DELAYED", "millis": 1000}, _left("UCTRAN")]
    assert [e["event"] for e in cc.linked_result({}, events)] == ["ABEND", "UCTRANST-LEFT"]
    assert cc.executed_commands(events) == ["ABEND"]


def test_the_stub_and_the_runtime_record_it_only_after_a_successful_set():
    stub = (ROOT / "tests/equivalence/cics/ggcics_taskcontrol.c").read_text(encoding="utf-8")
    assert "if (!uctranst_set) return;" in stub
    assert 'snprintf(line, sizeof line, "UCTRANST-LEFT uctranst=%s", names[uctranst_cvda - 450]);' in stub
    assert 'static const char *const names[] = {"UCTRAN", "NOUCTRAN", "TRANIDONLY"};' in stub
    runtime = (ROOT / "gitgalaxy/tools/cobol_to_java/cics_task_uctranst.py").read_text(encoding="utf-8")
    assert "return root().uctranstSet ? root().uctranst : null;" in runtime
    harness = (ROOT / "tests/tools/equivalence_cics.py").read_text(encoding="utf-8")
    assert 'uctranstEvent.put("event", "UCTRANST-LEFT");' in harness


def test_the_crucible_log_comparison_does_not_count_it():
    source = Path(cics_crucible_compare.__file__).read_text(encoding="utf-8")
    assert 'if e.get("event") not in ("DELAYED", "UCTRANST-LEFT")' in source
