"""#9630: the request object a Java caller passed to handleTransaction(transid, request) is judged after the task.

A det port writes DFHCOMMAREA back into the DTO its caller holds. The harness serialised that object, then
linked_result dropped it for a program nothing LINKs to, so a shifted write-back (PCIMMB mutant 7b57a2fe80) passed.
`caller_object_diff` compares it, for every `plain_entry` scenario, with the area the GnuCOBOL run left."""

import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_cics as ec  # noqa: E402

CASE = {"program": "AAA"}
PLAIN = {"name": "s1", "plain_entry": True}
LEFT = {"CA-STAGE": "2", "CA-TEXT": "MENU-A1", "CA-COUNT": 7}
XCTL = {"event": "XCTL", "program": "BBB"}


def _res(area=LEFT, events=()):
    return {"linked_commarea": area, "events": list(events), "screens": [], "text": []}


def _java(area=LEFT, **more):
    return [{"event": "COMMAREA", "commarea": area, "commarea_dto": True, **more}]


def _diff(java, res=None, sc=PLAIN, case=CASE):
    return ec.caller_object_diff(case, sc, res or _res(), java)


def test_the_same_fields_agree():
    assert _diff(_java()) is None


@pytest.mark.parametrize(
    "field, value",
    [("CA-STAGE", "1"), ("CA-TEXT", "ENU-A1 "), ("CA-TEXT", None), ("CA-COUNT", 8)],
    ids=["not-written-back", "shifted", "absent", "numeric"],
)
def test_a_field_the_port_did_not_leave_as_cobol_did_is_named(field, value):
    d = _diff(_java({**LEFT, field: value}))
    assert [f["field"] for f in d["fields"]] == [f"commarea.{field}"]


def test_a_filler_no_dto_property_holds_is_not_judged():
    assert _diff(_java(), _res({**LEFT, "FILLER@8": "xx"})) is None


def test_an_area_left_with_no_java_object_is_a_difference_never_a_pass():
    assert _diff([]) == {"event": 1, "cobol": "COMMAREA", "java": None}


def test_an_unreadable_java_object_is_a_difference():
    d = _diff(_java(None, commarea_error="unreadable"))
    assert [f["field"] for f in d["fields"]] == ["commarea"]


def test_only_the_object_as_the_task_left_it_counts():
    assert _diff([*_java({**LEFT, "CA-STAGE": "1"}), XCTL, *_java()]) is None


def test_a_scenario_not_entered_with_a_request_object_is_not_judged():
    assert _diff([], sc={"name": "s1"}) is None


def test_a_task_that_left_no_area_has_nothing_to_compare():
    assert _diff(_java({}), _res(None)) is None


@pytest.mark.parametrize(
    "res_events, java_events",
    [(["ABEND ABCODE(X)"], []), ([], [{"event": "ABEND", "abcode": "X"}])],
    ids=["cobol-abends", "java-abends"],
)
def test_an_abended_task_shows_its_caller_no_object(res_events, java_events):
    assert _diff(java_events, _res(events=res_events)) is None


def test_a_linked_program_is_refused_before_it_reaches_the_comparison():
    with pytest.raises(ec.Unsupported, match="plain_entry"):
        _diff(_java(), case={**CASE, "linked": True})


def _judge(java_area, sc=PLAIN):
    case = {**CASE, "scenarios": [sc]}
    cobol = {sc["name"]: {**_res(), "rc": 0}}
    facade = {"events": {sc["name"]: _java(java_area)}, "entries": {}, "refused": {}, "out": Path(".")}
    return ec.judge_facade(case, Path("."), {}, cobol, facade, {}, Path("."), quiet=True)


def test_judge_facade_fails_the_scenario_whose_request_object_differs():
    o = _judge({**LEFT, "CA-STAGE": "1"})["outputs"]["s1"]
    assert not o["pass"] and o["caller_object"]["fields"][0]["field"] == "commarea.CA-STAGE"


def test_judge_facade_passes_the_same_object_and_adds_no_key():
    o = _judge(LEFT)["outputs"]["s1"]
    assert o["pass"] and "caller_object" not in o


def test_a_scenario_judged_up_to_a_point_has_no_end_state_to_compare():
    o = _judge({**LEFT, "CA-STAGE": "1"}, {**PLAIN, "prefix_link": "BBB"})["outputs"]["s1"]
    assert "caller_object" not in o


@pytest.mark.parametrize(
    "name, own",
    [
        ("carddemo-acctview", ("CA-FROM-PROGRAM", "CA-FROM-TRANID")),
        ("carddemo-cardlist", ("WS-CA-LAST-CARD-NUM", "WS-CA-FIRST-CARD-NUM", "WS-CA-SCREEN-NUM", "WS-ALL-ROWS")),
    ],
)
def test_the_carddemo_cases_enter_by_request_with_their_own_commarea_part_set(name, own):
    """#11415: without such a scenario no run compares the DTO a Java caller keeps (mutants 2cab341754, ba54ef4fe3)."""
    scenarios = json.loads((TESTS / "equivalence" / name / "case.json").read_text(encoding="utf-8"))["scenarios"]
    plain = [sc["commarea"] for sc in scenarios if sc.get("plain_entry")]
    assert any(all(str(area.get(f, "")).strip() for f in own) for area in plain)
