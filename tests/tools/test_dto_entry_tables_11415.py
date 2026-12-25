"""#11415: a `dto_entry` scenario hands the port only the typed request object, so its tables go in as lists.

`to_java` left every OCCURS table out (the area's bytes set it, #5233). With no bytes the port got none, and the
`in_<Commarea>` / `fill_<Commarea>` moves of a table could not be told apart from a mutated one. The lists are built
from the record read by every occurrence; other entries are unchanged."""

import json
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


FIELDS = [{"name": f"CA-KEY({i})", "base": "CA-KEY", "subscripts": [i]} for i in (1, 2, 3)]


@pytest.mark.parametrize("items", [["a", "b", "c"], ["a"], []], ids=["exact", "short", "empty"])
def test_a_list_no_longer_than_the_table_is_read(items):
    assert ec.first_occurrences({"CA-KEY": items}, FIELDS) == {f"CA-KEY({i})": v for i, v in enumerate(items, 1)}


def test_a_list_longer_than_the_table_is_refused():
    with pytest.raises(ec.UnreadableCommarea, match="CA-KEY has 4 entries, the layout has 3"):
        ec.first_occurrences({"CA-KEY": ["a", "b", "c", ""]}, FIELDS)


@pytest.mark.parametrize("event", ["COMMAREA", "RETURN", "XCTL"])
def test_an_over_long_list_is_never_equal(tmp_path, event):
    shape = {"keys": ec.TableField("CA-KEY")}
    given = {"event": event, "commarea": {"keys": ["a", "b", "c", "d"]}}
    (tmp_path / "s.json").write_text(json.dumps([given]), encoding="utf-8")
    got = ec._java_events({"scenarios": [{"name": "s"}]}, tmp_path, shape, FIELDS)["s"][0]
    assert got["commarea"] is None and "has 4 entries" in got["commarea_error"]
    cobol = {"event": event, "commarea": {f"CA-KEY({i})": v for i, v in enumerate("abc", 1)}}
    assert ec.cics_compare.compare_events([cobol], [got])["equal"] == 0


COMPOSITE = {"stage": "CA-STAGE", "part": ("Part", {"keys": ec.TableField("CA-KEY"), "n": ec.TableField("CA-NUM")})}
LAYOUT = [{"name": "CA-KEY", "pic": "X(8)"}, {"name": "CA-NUM", "pic": "9(4)"}]
EVERY = {"CA-KEY(1)": "a       ", "CA-KEY(2)": "        ", "CA-KEY(3)": "", "CA-NUM(1)": "1"}
JAVA = {"stage": "2", "part": {"keys": ["a", "", ""], "n": [1]}}


def _short(short, every=EVERY, **over):
    sc = {"name": "s", "dto_entry": True, "dto_short": short, **over}
    return ec.dto_short_overlay(sc, JAVA, COMPOSITE, LAYOUT, every)


@pytest.mark.parametrize("keep", [1, 2])
def test_dto_short_keeps_the_first_occurrences(keep):
    assert _short({"CA-KEY": keep})["part"] == {"keys": list(EVERY.values())[:keep], "n": [1]}
    assert JAVA["part"]["keys"] == ["a", "", ""]  # the input is not changed


def test_dto_short_of_none_is_an_empty_list_when_every_item_is_spaces():
    assert _short({"CA-KEY": 0}, {**EVERY, "CA-KEY(1)": "  "})["part"]["keys"] == []


def test_without_dto_short_nothing_changes():
    assert _short(None) is JAVA


@pytest.mark.parametrize(
    "short,over,why",
    [
        ({"CA-KEY": 1}, {"dto_entry": False}, 'on a "dto_entry" scenario'),
        ({}, {}, "non-empty object"),
        (["CA-KEY"], {}, "non-empty object"),
        ({"CA-STAGE": 1}, {}, "not a text table"),
        ({"CA-NOPE": 1}, {}, "not a text table"),
        ({"CA-NUM": 0}, {}, "not a text table"),
        ({"CA-KEY": 3}, {}, "keeps 0 to 2"),
        ({"CA-KEY": -1}, {}, "keeps 0 to 2"),
        ({"CA-KEY": True}, {}, "keeps 0 to 2"),
        ({"CA-KEY": "1"}, {}, "keeps 0 to 2"),
    ],
)
def test_dto_short_refusals(short, over, why):
    with pytest.raises(ec.Unsupported, match=why):
        _short(short, **over)


@pytest.mark.parametrize("item", ["b", "\x00" * 8], ids=["text", "low-values"])
def test_dto_short_refuses_a_left_out_item_that_is_not_spaces(item):
    with pytest.raises(ec.Unsupported, match="not spaces in the record"):
        _short({"CA-KEY": 1}, {**EVERY, "CA-KEY(3)": item})
