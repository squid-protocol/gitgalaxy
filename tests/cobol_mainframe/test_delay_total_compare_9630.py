"""#9630 [c:ec274370] (X4, X18): the proof compares a root task's total DELAY time at task end.

A task takes no time (X4), so a DELAY's amount was invisible to a leaf task: only a parent's FETCH TIMEOUT sees it. The stub now
records one `DELAYED millis=N` event at the root task's end (a child's total goes to its own end.txt) and the Java harness
records the same from `CicsTask.waitedMillis()`; both appear only when the task waited at all, so cases without a DELAY keep
their event lists."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "tools"))
import equivalence_cics_compare as cc  # noqa: E402


def _cobol(*lines):
    return cc.cobol_events({"events": list(lines), "screens": [], "text": []})


def test_the_stub_event_becomes_a_delayed_event_with_its_millis():
    assert _cobol("DELAYED millis=1000") == [{"event": "DELAYED", "millis": 1000}]


def test_a_delay_amount_that_differs_is_a_difference():
    out = cc.compare_events([{"event": "DELAYED", "millis": 1000}], [{"event": "DELAYED", "millis": 0}])
    assert out["diffs"] and out["diffs"][0]["fields"][0]["field"] == "millis"


def test_equal_totals_are_equal_and_a_side_without_the_event_is_unpaired():
    same = cc.compare_events([{"event": "DELAYED", "millis": 2000}], [{"event": "DELAYED", "millis": 2000}])
    assert not same["diffs"]
    one_sided = cc.compare_events([{"event": "DELAYED", "millis": 2000}], [])
    assert one_sided["diffs"]


def test_delayed_is_an_end_state_not_a_command_and_an_abended_task_drops_it():
    assert "DELAYED" in cc._STATE_EVENTS
    events = [{"event": "ABEND", "abcode": "ABCD"}, {"event": "DELAYED", "millis": 1000}]
    assert [e["event"] for e in cc.linked_result({}, events)] == ["ABEND"]
    ok = [{"event": "RETURN"}, {"event": "DELAYED", "millis": 1000}]
    assert [e["event"] for e in cc.linked_result({}, ok)] == ["RETURN", "DELAYED"]


def test_the_stub_and_the_java_harness_both_record_the_root_total():
    stub = (ROOT / "tests/equivalence/cics/ggcics_taskcontrol.c").read_text(encoding="utf-8")
    assert 'snprintf(line, sizeof line, "DELAYED millis=%lld", waited);' in stub
    harness = (ROOT / "tests/tools/equivalence_cics.py").read_text(encoding="utf-8")
    assert 'waitedEvent.put("event", "DELAYED");' in harness
    forge = (ROOT / "gitgalaxy/tools/cobol_to_java/cobol_to_java_transaction_forge.py").read_text(encoding="utf-8")
    assert "return root().waited;" in forge
