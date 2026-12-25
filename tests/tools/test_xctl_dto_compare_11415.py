"""#11415: the typed COMMAREA object an XCTL passes is compared field by field (`dto` on the XCTL event), beside its
bytes, also where the case's COMMAREA is composite (`segments`), so a dropped or misread setter is a difference."""

import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as ec

PART = {"cdemoToTranid": "CDEMO-TO-TRANID", "cdemoPgmContext": "CDEMO-PGM-CONTEXT", "cdemoName": "CDEMO-NAME"}
OWN = {"caFromTranid": "CA-FROM-TRANID"}
COMPOSITE = {"carddemoCommarea": ("Carddemo", PART), "thisProgcommarea": ("This", OWN)}
FIELDS = [
    {"name": "CDEMO-TO-TRANID", "offset": 0, "bytes": 4, "pic": "X(4)", "usage": "DISPLAY"},
    {"name": "CDEMO-PGM-CONTEXT", "offset": 4, "bytes": 1, "pic": "9", "usage": "DISPLAY"},
    {"name": "CDEMO-NAME", "offset": 5, "bytes": 6, "pic": "X(6)", "usage": "DISPLAY"},
]
AREA = b"CM001QUINCY"
GOOD = {"cdemoToTranid": "CM00", "cdemoPgmContext": 1, "cdemoName": "QUINCY"}


def _event(tmp_path, event, shape):
    (tmp_path / "s.json").write_text(json.dumps([event]), encoding="utf-8")
    case = {"scenarios": [{"name": "s"}]}
    return ec._java_events(case, tmp_path, shape, FIELDS)["s"][0]


def _xctl(tmp_path, commarea, shape=COMPOSITE):
    event = {"event": "XCTL", "program": "P", "commarea": commarea, "area": base64.b64encode(AREA).decode()}
    return _event(tmp_path, event, shape)


def _diffs(java):
    cobol = [{"event": "XCTL", "program": "P", "commarea": ec.decode_record(AREA, FIELDS, "cp1252", exact=True)}]
    return [f["field"] for d in ec.compare_events(cobol, [java])["diffs"] for f in d["fields"]]


def test_a_matching_object_is_equal(tmp_path):
    java = _xctl(tmp_path, GOOD)
    assert set(java["dto"]) == set(PART.values())
    assert _diffs(java) == []


def test_a_flat_cases_object_is_the_commarea_compared(tmp_path):
    java = _xctl(tmp_path, {**GOOD, "cdemoName": "QUINCYZ"}, PART)
    assert "dto" not in java
    assert _diffs(java) == ["commarea.CDEMO-NAME"]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"cdemoToTranid": None}, "CDEMO-TO-TRANID"),  # setter deleted
        ({"cdemoPgmContext": None}, "CDEMO-PGM-CONTEXT"),
        ({"cdemoName": None}, "CDEMO-NAME"),
        ({"cdemoName": "QUINCYZ"}, "CDEMO-NAME"),  # read one byte too long
        ({"cdemoToTranid": "XXXX"}, "CDEMO-TO-TRANID"),
    ],
)
def test_a_wrong_object_differs_though_the_bytes_agree(tmp_path, change, field):
    assert _diffs(_xctl(tmp_path, {**GOOD, **change})) == [f"commarea.dto.{field}"]


def test_another_programs_dto_is_compared_as_bytes_only(tmp_path):
    java = _xctl(tmp_path, {"otherField": "x"})
    assert "dto" not in java
    assert _diffs(java) == []


def test_an_xctl_without_the_bytes_is_compared_on_the_object(tmp_path):
    java = _event(tmp_path, {"event": "XCTL", "program": "P", "commarea": GOOD}, PART)
    assert "dto" not in java and java["commarea_dto"]
    assert _diffs(java) == []


def test_a_return_with_bytes_gets_no_object(tmp_path):
    event = {"event": "RETURN", "commarea": GOOD, "area": base64.b64encode(AREA).decode()}
    assert "dto" not in _event(tmp_path, event, PART)
