"""#5863: a LINKed port that took the link-area bytes is compared on the DTO it gave back as well (`dto` on its COMMAREA
event), so a dropped or misplaced fill_ write-back is a difference, not hidden behind the bytes."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as ec


def _fields(diffs):
    return [b["field"] for d in diffs for b in d.get("fields", [])]


def _compare(java_commarea, dto):
    cobol = [{"event": "COMMAREA", "commarea": {"COMPANY-NAME": "CICS Bank"}}]
    java = [{"event": "COMMAREA", "commarea": java_commarea, "dto": dto}]
    return ec.compare_events(cobol, java)


def test_a_dto_that_matches_the_bytes_is_equal():
    out = _compare({"COMPANY-NAME": "CICS Bank"}, {"COMPANY-NAME": "CICS Bank      "})
    assert out["diffs"] == [] and out["equal"] == 1


def test_a_dto_that_differs_from_the_cobol_commarea_is_a_difference_though_the_bytes_agree():
    out = _compare({"COMPANY-NAME": "CICS Bank"}, {"COMPANY-NAME": "XXXX Bank"})
    assert _fields(out["diffs"]) == ["commarea.dto.COMPANY-NAME"]


def test_a_dto_without_the_field_is_not_compared_for_it():
    out = _compare({"COMPANY-NAME": "CICS Bank"}, {"OTHER": "x"})
    assert out["diffs"] == []


def test_no_dto_is_the_old_comparison():
    out = _compare({"COMPANY-NAME": "CICS Bank"}, None)
    assert out["diffs"] == []


# #11415: a null in the port's object is compared, whether it is a field, a whole part or a whole table
SHAPE = {
    "name": "CA-NAME",
    "keys": ec.TableField("CA-KEY"),
    "part": ("Part", {"code": "CA-CODE", "inner": ("Inner", {"note": "CA-NOTE"})}),
    "group": "CA-GRP",
}
FIELDS = [{"name": f"CA-KEY({i})", "base": "CA-KEY", "subscripts": [i]} for i in (1, 2, 3)] + [
    {"name": f"CA-GRP({i})", "base": "CA-GRP", "subscripts": [i]} for i in (1, 2)
]


def _null_diffs(cobol, obj):
    cobol = [{"event": "COMMAREA", "commarea": cobol}]
    java = [{"event": "COMMAREA", "commarea": {}, "dto": ec.java_commarea(obj, SHAPE, FIELDS, "ascii")}]
    out = ec.compare_events(cobol, java)
    return [f for f in _fields(out["diffs"]) if f.startswith("commarea.dto.")]


def test_a_null_field_against_text_is_a_difference_and_against_blanks_is_not():
    assert _null_diffs({"CA-NAME": "x"}, {"name": None}) == ["commarea.dto.CA-NAME"]
    assert _null_diffs({"CA-NAME": "   "}, {"name": None}) == []


def test_a_null_part_is_every_one_of_its_fields_null_nested_parts_too():
    cobol = {"CA-CODE": "A", "CA-NOTE": "hi"}
    assert _null_diffs(cobol, {"part": None}) == ["commarea.dto.CA-CODE", "commarea.dto.CA-NOTE"]
    assert _null_diffs(cobol, {"part": {"code": "A", "inner": None}}) == ["commarea.dto.CA-NOTE"]
    assert _null_diffs({"CA-CODE": " ", "CA-NOTE": ""}, {"part": None}) == []


def test_a_part_the_object_does_not_carry_is_still_not_compared():
    assert _null_diffs({"CA-CODE": "A"}, {"name": "x"}) == []


def test_a_null_table_is_every_occurrence_null():
    cobol = {"CA-KEY(1)": "", "CA-KEY(2)": "b", "CA-KEY(3)": "c"}
    assert _null_diffs(cobol, {"keys": None}) == ["commarea.dto.CA-KEY(2)", "commarea.dto.CA-KEY(3)"]


def test_a_null_field_of_an_occurs_group_is_the_first_occurrence_only():
    assert _null_diffs({"CA-GRP(1)": "a", "CA-GRP(2)": "b"}, {"group": None}) == ["commarea.dto.CA-GRP(1)"]
