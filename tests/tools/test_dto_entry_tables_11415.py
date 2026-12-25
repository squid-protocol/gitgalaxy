"""#11415: a `dto_entry` scenario hands the port only the typed request object, so its tables go in as lists.

`to_java` left every OCCURS table out (the area's bytes set it, #5233). With no bytes the port got none, and the
`in_<Commarea>` / `fill_<Commarea>` moves of a table could not be told apart from a mutated one. The lists are built
from the record read by every occurrence; other entries are unchanged."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_cics as ec  # noqa: E402

SHAPE = {
    "stage": "CA-STAGE",
    "keys": ec.TableField("CA-KEY"),
    "part": ("Part", {"counts": ec.TableField("CA-COUNT"), "note": "CA-NOTE"}),
}
TEXT = frozenset({"CA-STAGE", "CA-KEY", "CA-NOTE"})
VALUES = {"CA-STAGE": "2", "CA-NOTE": "hi"}


def _java(tables):
    return ec.to_java(VALUES, SHAPE, TEXT, tables)


def test_text_and_numeric_tables_in_every_part_in_occurrence_order():
    tables = {f"CA-KEY({i})": f"{i:08d}" for i in range(12, 0, -1)}
    tables |= {"CA-COUNT(1)": "7", "CA-COUNT(2)": "-1.50"}
    assert _java(tables) == {
        "stage": "2",
        "keys": [f"{i:08d}" for i in range(1, 13)],  # text stays text, occurrence 10 after 9
        "part": {"counts": [7, -1.5], "note": "hi"},
    }


@pytest.mark.parametrize("item", ["", "   ", "AB\x00\x00"], ids=["empty", "spaces", "low-values"])
def test_an_empty_or_unfilled_occurrence_keeps_its_place(item):
    assert _java({"CA-KEY(1)": "a", "CA-KEY(2)": item, "CA-KEY(3)": "c"})["keys"] == ["a", item, "c"]


def test_a_number_the_area_cannot_read_stays_as_read():
    assert _java({"CA-COUNT(1)": "??"})["part"]["counts"] == ["??"]


@pytest.mark.parametrize("tables", [None, {}, {"CA-KEY": "x"}], ids=["not-dto-entry", "no-table", "no-occurrence"])
def test_without_occurrences_the_list_is_left_to_the_bytes(tables):
    assert _java(tables) == {"stage": "2", "part": {"note": "hi"}}


def test_a_changed_table_element_of_the_callers_object_is_named():
    fields = [{"name": f"CA-KEY({i})", "base": "CA-KEY", "subscripts": [i]} for i in (1, 2, 3)]
    left = {"CA-KEY(1)": "a", "CA-KEY(2)": "b", "CA-KEY(3)": "c"}
    res = {"linked_commarea": left, "events": [], "screens": [], "text": []}

    def diff(items):
        event = {"event": "COMMAREA", "commarea": ec.first_occurrences({"CA-KEY": items}, fields), "commarea_dto": True}
        return ec.caller_object_diff({"program": "AAA"}, {"name": "s", "plain_entry": True}, res, [event])

    assert diff(["a", "b", "c"]) is None
    assert [f["field"] for f in diff(["a", "x", "c"])["fields"]] == ["commarea.CA-KEY(2)"]
