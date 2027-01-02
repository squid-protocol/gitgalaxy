"""#11415: `"link_entry": true` enters a case that is not `linked` by handleLink(request, byte[] area).

Only a case-wide `linked` case ever called that overload, so what it hands back (`lastLinkBytes()`) was never run
for a program the proofs drive as a transaction (COCRDLIC, COACTVWC)."""

import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_cics as ec  # noqa: E402

SC = {"name": "s", "commarea": {"CA-X": "1"}, "link_entry": True}


def test_a_scenario_asks_for_the_link_entry():
    assert ec.link_entry({}, SC)
    assert not ec.link_entry({}, {"name": "s", "commarea": {"CA-X": "1"}})


def test_a_link_with_no_area_is_the_same_entry():
    assert ec.link_entry({}, {**SC, "dto_entry": True})


def test_with_plain_entry_it_asks_for_the_overload_with_no_bytes_11193():
    for sc in ({**SC, "plain_entry": True}, {**SC, "plain_entry": True, "dto_entry": True}):
        assert ec.link_entry({}, sc) and ec.plain_entry({}, sc)


@pytest.mark.parametrize(
    "case, change",
    [
        ({}, {"link_entry": False}),
        ({}, {"link_entry": "yes"}),
        ({"linked": True}, {}),
        ({}, {"commarea": {}}),
        ({}, {"commarea": None}),
        ({}, {"link_bytes": True}),
        ({}, {"commarea_hex": "00"}),
    ],
    ids=["false", "not-bool", "linked-case", "empty", "none", "link-bytes", "hex"],
)
def test_it_is_refused_where_it_means_nothing(case, change):
    with pytest.raises(ec.Unsupported):
        ec.link_entry(case, {**SC, **change})


@pytest.mark.parametrize(
    "event, refused",
    [
        ({"event": "XCTL", "program": "P", "commarea": "x"}, False),
        ({"event": "RETURN"}, False),
        ({"event": "RETURN", "transid": "CCLI"}, True),
        ({"event": "RETURN", "commarea": {"CA-X": "1"}}, True),
        ({"event": "RETURN", "area": "F1"}, True),
    ],
    ids=["xctl", "plain-return", "transid", "commarea", "area"],
)
def test_a_run_ibm_would_reject_at_a_linked_level_proves_nothing(event, refused):
    assert bool(ec.link_entry_refusal(SC, [event])) is refused
    assert ec.link_entry_refusal({"name": "s"}, [event]) is None


@pytest.mark.parametrize("case", ["carddemo-cardlist", "carddemo-acctview"])
def test_the_case_has_a_link_entry_scenario(case):
    spec = json.loads((TESTS / "equivalence" / case / "case.json").read_text(encoding="utf-8"))
    # one LINK with the area's bytes, one with a null area: each separates a different lastLinkBytes() mutant
    areas = {bool(sc.get("dto_entry")) for sc in spec["scenarios"] if ec.link_entry(spec, sc)}
    assert areas == {False, True}


@pytest.mark.parametrize("case", ["carddemo-adminmenu", "carddemo-menu", "carddemo-tranview"])
def test_the_case_enters_handle_link_by_reference_11193(case):
    spec = json.loads((TESTS / "equivalence" / case / "case.json").read_text(encoding="utf-8"))
    assert any(ec.link_entry(spec, sc) and ec.plain_entry(spec, sc) for sc in spec["scenarios"])
