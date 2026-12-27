"""#10822: the typed-items report counts each item once, under one cause."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import det_typed_report as R


def item(name, children=(), section="WORKING-STORAGE", **kw):
    fields = dict(
        name=name, section=section, pic="X", parent=None, redefines=None, occurs=1, depending=None,
        justified=False, category="ALPHANUMERIC", usage="DISPLAY", scale=0, signed=False, size=1, offset=0,
        conditions=[],
    )  # fmt: skip
    it = SimpleNamespace(**{**fields, **kw}, children=list(children))
    for c in it.children:
        c.parent = it
    it.walk = lambda: [it, *(x for c in it.children for x in c.walk())]
    return it


def test_statement_cause_names_the_exec_command():
    assert R.statement_cause("MOVE", "MOVE A TO B") == "MOVE"
    assert R.statement_cause("EXEC", "EXEC CICS READ FILE('X') INTO(Y)") == "CICS READ"
    assert R.statement_cause("EXEC", "EXEC CICS GET CONTAINER(C)") == "CICS GET CONTAINER"
    assert R.statement_cause("EXEC", "EXEC SQL SELECT 1 END-EXEC") == "SQL"


def test_classify_splits_typed_demoted_and_never_candidates():
    typed, hit = item("A"), item("B")
    table = item("T", occurs=3)
    linkage = item("L", section="LINKAGE")
    out = R.classify([typed, hit, table, linkage], {id(typed): "X"}, {"B": {"MOVE"}})
    assert out == {"typed": 1, "demoted": {"B": ["MOVE"]}, "static": {"in a table (OCCURS)": 1}}


def test_classify_tells_a_screen_map_from_another_overlay():
    screen = item("MAPI", [item("FILLER", size=12), item("F")])
    view = item("MAPO", [item("FILLER", size=12), item("G")], redefines="MAPI")
    other = item("REC", [item("H"), item("I", redefines="H")])
    static = R.classify([screen, view, other], {}, {})["static"]
    assert static == {"screen map field (BMS symbolic map)": 2, "record with REDEFINES": 2}


def test_only_cause_counts_the_items_one_statement_alone_holds():
    programs = {"c:p.cbl:": {"typed": 1, "demoted": {"A": ["MOVE"], "B": ["IF", "MOVE"]}, "static": {}}}
    by_cause = R.summarise(programs)["demoted_by_cause"]
    assert by_cause == {"MOVE": {"items": 2, "only_cause": 1}, "IF": {"items": 1, "only_cause": 0}}


def _number(name, **kw):
    return item(name, category="NUMERIC", **kw)


def _group(name, *children, **kw):
    return item(name, children, pic="", size=sum(c.size for c in children), **kw)


def _cause(*views, at=0, dead=(), aliases=()):
    """The cause of `views[0]`'s first leaf, the views being one inner family of a record."""
    for v in views[1:]:
        v.redefines = views[0].name
    record = item("REC", views, pic="")
    target = next(x for x in views[at].walk() if not x.children)
    return R.redefines_cause(target, R.redefines_views([record]), {id(x) for x in dead}, {id(x): 0 for x in aliases})


def test_redefines_cause_unnamed_view_and_synced_alias():
    a, b = item("A"), item("B")
    assert _cause(a, b, dead=[a]) == "REDEFINES: in a view no statement names"
    assert _cause(a, b, aliases=[a]) == "REDEFINES: synced alias of a typed item"


@pytest.mark.parametrize(
    "views, at, cause",
    [
        (lambda: (item("A"), _number("B", signed=True)), 0, "a signed zoned view over its bytes"),
        (lambda: (_group("A", item("A1")), _group("B", item("B1"))), 0, "two named group views (union)"),
        (lambda: (item("A"), _group("B", item("B1"))), 0, "plain item under a named group view"),
        (lambda: (_group("A", item("A1")), item("B")), 0, "group view over a plain item"),
        (lambda: (item("A", size=4), item("B", size=2)), 0, "plain views of different sizes"),
        (lambda: (_number("A"), _number("B")), 1, "same-size plain pair with no text item to hold it"),
    ],
)
def test_redefines_cause_names_the_overlay(views, at, cause):
    assert _cause(*views(), at=at) == f"REDEFINES: {cause}"


def test_redefines_cause_without_a_named_view_over_the_bytes():
    other = item("B")
    assert _cause(item("A"), other, dead=[other]) == "REDEFINES: no other named view over its bytes"
    assert _cause(_number("A"), other, dead=[other]).startswith("REDEFINES: number with no usable initial VALUE")


def test_redefines_cause_of_a_redefining_record_skipped_whole():
    base = item("A")
    redefiner = _group("B", item("B1"), item("B2", offset=1), redefines="A")
    families = R.redefines_views([base, redefiner])
    cause = R.redefines_cause(redefiner.children[1], families, set(), {})
    assert cause == "REDEFINES: redefining 01 skipped whole (no named view over its bytes)"


def test_classify_splits_redefines_items_and_counts_the_named_ones():
    record = item("REC", [item("H"), item("I", redefines="H", conditions=[item("I-ON")])], pic="")
    out = R.classify([record], {}, {}, set(), {}, {"I-ON"})
    cause = "REDEFINES: plain views of different sizes"
    same = "REDEFINES: same-size plain pair with no text item to hold it"
    assert out["static"] == {same: 2} and cause not in out["static"]
    assert out["redefines_named"] == {same: 1} and out["redefines"] == {same: ["H", "I"]}
    summary = R.summarise({"c:p.cbl:": out})
    assert summary["redefines_named"] == {same: 1}
    text = R.markdown({"commit": "x", "programs_counted": 1, "summary": summary})
    assert "| same-size plain pair with no text item to hold it | 2 | 1 |" in text


def test_classify_counts_a_declared_unused_item_as_typed_and_shows_it_apart():
    record = item("REC", [item("H"), item("I", redefines="H")], pic="")
    out = R.classify([record], {}, {}, unused=["H"])
    assert out["typed"] == 1 and out["typed_unused"] == 1 and sum(out["static"].values()) == 1
    summary = R.summarise({"c:p.cbl:": out})
    assert summary["typed_unused"] == 1 and summary["totals"]["typed"] == 1
    text = R.markdown({"commit": "x", "programs_counted": 1, "summary": summary})
    assert "Of the typed, 1 are declared only" in text


def _summary(typed, demoted, static, screen, unused=0):
    return {
        "totals": {"typed": typed, "demoted": demoted, "static": static},
        "demoted_by_cause": {},
        "static_by_cause": {R.SCREEN_MAP_CAUSE: screen},
        "redefines_named": {},
        "typed_unused": unused,
        "by_corpus": {},
    }


def test_goal_measure_leaves_screen_maps_out_of_the_denominator():
    # 2026-12-27 main: 13,228 typed, 701 demoted, 12,678 static of which 11,329 screen maps, 1,197 declared only.
    counted, share, named_share = R.goal_measure(_summary(13228, 701, 12678, 11329, 1197))
    assert counted == 15278
    assert round(share, 1) == 86.6
    assert round(named_share, 1) == 85.4


def test_markdown_headlines_the_goal_measure_and_warns_about_skipped_cases():
    report = {"commit": "x", "programs_counted": 1, "summary": _summary(85, 5, 110, 100), "cases_skipped": ["a", "b"]}
    text = R.markdown(report)
    assert "Goal measure (#10822): 85 of 100 items typed = 85.0%" in text
    assert "WARNING: 2 cases were skipped" in text
    assert "WARNING" not in R.markdown({**report, "cases_skipped": []})
