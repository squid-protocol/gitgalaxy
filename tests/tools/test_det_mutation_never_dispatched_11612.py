"""#11612: a CICS case's other program that it can never dispatch (an XCTL or START target) never runs, so its method
code is out of the case's mutation scope and judged by the case whose own program it is."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import det_mutation as dm  # noqa: E402

SERVICES = {"ROOT": "RootService", "NEXT": "NextService"}


def _texts(root: str, other: str = "") -> dict[str, str]:
    return {"RootService": root, "NextService": other}


def test_an_xctl_or_start_target_of_the_root_never_runs():
    texts = _texts('task.xctl("NEXT    ", area); task.start("AB01", 0);')
    assert dm.dispatched(texts, "ROOT", SERVICES, set()) == {"ROOT"}


def test_a_linked_program_a_direct_call_and_a_child_task_all_run():
    for root in ('task.link("NEXT    ", area);', "nextService.runProgram(task);\nNextService s;", 'go("NEXT");'):
        assert dm.dispatched(_texts(root), "ROOT", SERVICES, set()) == {"ROOT", "NEXT"}, root
    assert dm.dispatched(_texts(""), "ROOT", SERVICES, {"NEXT"}) == {"ROOT", "NEXT"}


def test_an_xctl_from_a_linked_program_is_followed():
    services = {**SERVICES, "LAST": "LastService"}
    texts = {**_texts('task.link("NEXT", a);', 'task.xctl("LAST", a);'), "LastService": ""}
    assert dm.dispatched(texts, "ROOT", services, set()) == {"ROOT", "NEXT", "LAST"}


def test_a_dynamic_dispatch_tells_nothing():
    assert dm.dispatched(_texts("task.link(wsProgram, area);"), "ROOT", SERVICES, set()) is None
    assert dm.dispatched(_texts('task.link("NEXT", a);', "task.xctl(ws, a);"), "ROOT", SERVICES, set()) is None
    assert dm.dispatched(_texts("task.xctl(ws, area);"), "ROOT", SERVICES, set()) == {"ROOT"}  # (never followed)


SERVICE = """public class NextService {
    private static final int SIZE = 4;

    public NextService() {
        this.ready = true;
    }

    public void runProgram(Task task) {
        if (x > 1) {
            y();
        }
    }
}
"""


def test_only_method_bodies_leave_the_scope(tmp_path, monkeypatch):
    f = tmp_path / "service" / "NextService.java"
    f.parent.mkdir()
    f.write_text(SERVICE, encoding="utf-8")
    monkeypatch.setattr(dm, "never_dispatched", lambda case, port: {"service/NextService.java": "other-case"})
    mutants = [SimpleNamespace(id=str(n), file="service/NextService.java", line=n) for n in (2, 5, 9, 10)]
    kept = dm.scope_filter("other", tmp_path, "a-case")(mutants)
    assert [m.line for m in kept] == [2, 5]  # the field initializer and the constructor still run
    assert len(dm.scope_filter("other", tmp_path)(mutants)) == 4  # no case: nothing to tell


def _entry(**extra):
    return {
        "every": "a b c d",
        "mutants": 4,
        "chosen": 4,
        "out_of_scope": 1,
        "counts": {"killed": 2, "survived": 1, "stillborn": 1},
        "killed": ["a", "b"],
        "survived": [{"id": "c"}],
        "stillborn": ["d"],
        **extra,
    }


MUTANTS = [SimpleNamespace(id=i) for i in "abcde"]


def test_rescope_drops_the_mutants_that_left_the_scope():
    out = dm.rescope_entry(_entry(siblings={"s": {"killed": ["b"]}}), MUTANTS, {"a"})
    assert out["every"] == "a"
    assert (out["mutants"], out["chosen"], out["out_of_scope"]) == (1, 1, 4)
    assert out["counts"] == {"killed": 1, "survived": 0, "stillborn": 0}
    assert (out["killed"], out["survived"], out["stillborn"]) == (["a"], [], [])
    assert out["siblings"]["s"]["killed"] == []


def test_rescope_refuses_a_scope_that_drops_the_cases_own_kill():
    assert "that code runs" in dm.rescope_entry(_entry(), MUTANTS, {"a", "c", "d"})
    assert "run the case" in dm.rescope_entry(_entry(every=""), MUTANTS, {"a"})
    assert dm.rescope_entry(_entry(), MUTANTS[2:3], set())["every"] == "a b d"  # gone from the port: left alone
