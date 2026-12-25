"""#10822: the typed-items report counts each item once, under one cause."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import det_typed_report as R


def item(name, children=(), section="WORKING-STORAGE", **kw):
    fields = dict(
        name=name, section=section, pic="X", parent=None, redefines=None, occurs=1, depending=None,
        justified=False, category="ALPHANUMERIC", usage="DISPLAY", scale=0, signed=False, size=1,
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
