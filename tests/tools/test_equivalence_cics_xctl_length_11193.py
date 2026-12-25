"""#11193: the harness compares the byte length of the COMMAREA an XCTL passes (the target's EIBCALEN), which the
COMMAREA's decoded fields cannot show: a port passing 161 bytes of a 160-byte record read the same as COBOL."""

import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as cics
import equivalence_cics_compare as compare


def _cobol(length: int, commarea: dict | None) -> list[dict]:
    res = {
        "events": [f"XCTL program=COMEN01C len={length} area={int(commarea is not None)} resp=0 resp2=0"],
        "xctl": {"program": "COMEN01C", "commarea": commarea},
        "screens": [],
        "text": [],
    }
    return compare.cobol_events(res)


def _java(length: int | None, size: int | None) -> list[dict]:
    e = {"event": "XCTL", "program": "COMEN01C", "length": length, "commarea": None}
    if size is not None:
        e["area"] = base64.b64encode(b" " * size).decode("ascii")
    cics.java_xctl_length(e)
    e.pop("area", None)
    return [e]


def _length_diffs(cobol: list[dict], java: list[dict]) -> list[dict]:
    result = compare.compare_events(cobol, java)
    return [b for d in result["diffs"] for b in d.get("fields", []) if b["field"] == "length"]


@pytest.mark.parametrize(
    "coded,size",
    [(None, 160), (160, 160), (160, 200)],  # no LENGTH; LENGTH coded; LENGTH coded over a longer buffer
)
def test_the_same_length_is_equal(coded, size):
    assert _length_diffs(_cobol(160, {}), _java(coded, size)) == []


@pytest.mark.parametrize("coded,size", [(None, 161), (None, 159), (161, 161), (159, 160)])
def test_another_length_differs(coded, size):
    java = _java(coded, size)
    assert _length_diffs(_cobol(160, {}), java) == [{"field": "length", "cobol": 160, "java": java[0]["length"]}]


def test_no_commarea_is_length_zero():
    assert _length_diffs(_cobol(0, None), _java(0, None)) == []
    assert _length_diffs(_cobol(0, None), _java(None, 160)) == [{"field": "length", "cobol": 0, "java": 160}]


def test_a_port_that_gives_neither_length_nor_bytes_is_not_compared():
    assert _length_diffs(_cobol(160, {}), _java(None, None)) == []


def test_the_java_run_s_events_carry_the_length(tmp_path):
    event = {"event": "XCTL", "program": "X", "length": None, "commarea": None, "area": "AAAA"}
    child = {"event": "CHILD", "events": [dict(event)]}
    (tmp_path / "s.json").write_text(json.dumps([event, child]), encoding="utf-8")
    events = cics._java_events({"scenarios": [{"name": "s"}]}, tmp_path, {})["s"]
    assert events[0]["length"] == 3
    assert events[1]["events"][0]["length"] == 3
