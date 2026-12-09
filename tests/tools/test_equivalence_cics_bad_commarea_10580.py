"""#10580: a COMMAREA the port passed that the CICS harness cannot read fails the scenario with a named reason; it must not
raise (the proof then wrote no report) and must never compare equal."""

import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as ec

FIELDS = [{"name": "CA-NAME", "offset": 0, "bytes": 4, "pic": "X(4)", "usage": "DISPLAY"}]
SHAPE: dict = {}
NOT_BASE64 = "java commarea is not valid base64"
NOT_EITHER = "java commarea is neither a DTO nor bytes"
BAD = {
    "bad padding (61 data characters)": ("A" * 61, NOT_BASE64),
    "outside the alphabet": ("CUST 0001!", NOT_BASE64),
    "dropped by a lax decode": ("QUJD REVG", NOT_BASE64),
    "not ASCII": ("é" * 4, NOT_BASE64),
    "array": (["a"], NOT_EITHER),
    "number": (7, NOT_EITHER),
    "boolean": (True, NOT_EITHER),
}


def _events(tmp_path, events, case=None, ca_fields=FIELDS):
    (tmp_path / "s1.json").write_text(json.dumps(events), encoding="utf-8")
    case = {"scenarios": [{"name": "s1"}], **(case or {})}
    return ec._java_events(case, tmp_path, SHAPE, ca_fields)["s1"]


@pytest.mark.parametrize("verb", ["RETURN", "XCTL", "LINK", "COMMAREA"])
@pytest.mark.parametrize("form", list(BAD))
def test_an_unreadable_commarea_is_recorded_and_never_equal(tmp_path, verb, form):
    value, reason = BAD[form]
    java = _events(tmp_path, [{"event": verb, "commarea": value}])
    assert java[0]["commarea"] is None and java[0]["commarea_error"].startswith(reason)
    case = {"linked": True}  # so the closing COMMAREA event is the caller's result
    for cobol_area in ({"CA-NAME": "ABCD"}, {"CA-NAME": "    "}, {}, None):
        cobol = [{"event": verb, "commarea": cobol_area}]
        out = ec.compare_events(cobol, ec.cics_compare.linked_result(case, java))
        assert out["equal"] == 0
        assert out["diffs"][0]["fields"] == [
            {"field": "commarea", "cobol": cobol_area, "java": java[0]["commarea_error"]}
        ]


def test_an_unreadable_commarea_with_no_layout_is_the_ports_fault_not_an_unsupported_case(tmp_path):
    java = _events(tmp_path, [{"event": "RETURN", "commarea": "not base64!"}], ca_fields=[])
    assert java[0]["commarea_error"] == NOT_BASE64


def test_bytes_with_no_form_in_the_data_page_are_named():
    from gitgalaxy.tools.cobol_to_java.det.cics import REGION_PAGE

    area = base64.b64encode("é".encode(REGION_PAGE)).decode()
    with pytest.raises(ec.UnreadableCommarea, match="no form in the data page ascii"):
        ec.java_commarea(area, SHAPE, FIELDS, "ascii")


@pytest.mark.parametrize("value", [None, {}])
def test_no_commarea_and_an_empty_dto_are_not_errors(tmp_path, value):
    java = _events(tmp_path, [{"event": "RETURN", "commarea": value}])
    assert "commarea_error" not in java[0]


def test_well_formed_bytes_compare_as_before(tmp_path):
    from gitgalaxy.tools.cobol_to_java.det.cics import REGION_PAGE

    area = base64.b64encode("ABCD".encode(REGION_PAGE)).decode()
    java = _events(tmp_path, [{"event": "RETURN", "commarea": area}])
    assert "commarea_error" not in java[0]
    out = ec.compare_events([{"event": "RETURN", "commarea": {"CA-NAME": "ABCD"}}], java)
    assert out["diffs"] == [] and out["equal"] == 1


def test_the_scenario_fails_and_the_report_says_why(tmp_path):
    case = {"program": "P", "sysout": False, "scenarios": [{"name": "s1"}]}
    java = {"s1": _events(tmp_path, [{"event": "RETURN", "commarea": "not base64!"}], case)}
    cobol = {"s1": {"events": []}}
    real = ec.cics_compare.cobol_events
    ec.cics_compare.cobol_events = lambda res: [{"event": "RETURN", "commarea": {"CA-NAME": "ABCD"}}]
    try:
        ok, outputs = ec.evaluate_cics_outputs(case, tmp_path, tmp_path, tmp_path, [], cobol, java, quiet=True)
    finally:
        ec.cics_compare.cobol_events = real
    assert not ok and outputs["s1"]["diffs"][0]["fields"][0]["java"] == NOT_BASE64
