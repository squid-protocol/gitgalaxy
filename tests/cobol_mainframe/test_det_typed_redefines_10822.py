"""#10822: the Java-like profile types the one named view of a REDEFINES, and drops the byte-backed Field of every
camelCase item nothing names (the dispatch style already dropped its f<n>_ ones)."""

from __future__ import annotations

import re
from pathlib import Path

from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. RDF10822.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HOLD.
          05 WS-DATE             PIC X(8) VALUE "20261210".
          05 WS-DATE-R REDEFINES WS-DATE.
             10 WS-YYYY          PIC X(4).
             10 WS-MMDD          PIC X(4).
          05 WS-COUNT            PIC S9(4) COMP VALUE 0.
       01 WS-BOTH.
          05 WS-CODE             PIC X(4) VALUE "AB12".
          05 WS-CODE-R REDEFINES WS-CODE.
             10 WS-CODE-A        PIC X(2).
             10 WS-CODE-N        PIC X(2).
       01 WS-ORIG                PIC X(6) VALUE "ABCDEF".
       01 WS-ORIG-R REDEFINES WS-ORIG.
          05 WS-ORIG-1           PIC X(3).
          05 WS-ORIG-2           PIC X(3).
       01 WS-UNUSED-REC.
          05 WS-NOBODY           PIC X(5) VALUE SPACES.
          05 WS-NOBODY-N         PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY WS-YYYY WS-MMDD
           ADD 1 TO WS-COUNT
           DISPLAY WS-CODE WS-CODE-A
           DISPLAY WS-ORIG-2
           GOBACK.
"""


def _write(tmp_path: Path) -> Path:
    src = tmp_path / "RDF10822.cbl"
    src.write_text(COBOL, encoding="utf-8")
    return src


def _translate(tmp_path: Path, **kw) -> P.Result:
    return P.translate(_write(tmp_path), [], STUB, "com.example", project=tmp_path, **kw)


def test_the_one_named_view_of_a_redefines_is_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, typed=True, groups=True, style="structured")
    reasons: dict[str, str] = res.stats["lift_reasons"]
    # WS-DATE is never named: its redefining view's items are typed
    assert "WS-YYYY" in reasons and "#10822" in reasons["WS-YYYY"]
    assert "WS-MMDD" in reasons
    # WS-ORIG (a 01 record) is never named: the redefining record's items are typed
    assert "WS-ORIG-2" in reasons and "#10822" in reasons["WS-ORIG-2"]
    # both views named: neither is typed
    assert "WS-CODE" not in reasons and "WS-CODE-A" not in reasons
    # an unnamed view is never typed itself
    assert "WS-DATE" not in reasons and "WS-ORIG" not in reasons


def test_without_a_used_set_every_redefines_view_blocks(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det.source import logical_lines

    lines = logical_lines(_write(tmp_path).read_text(encoding="utf-8").splitlines(), "RDF10822.cbl")
    records = L.parse(lines)
    for r in records:
        L.layout(r)
    rc = L.Item(1, "RETURN-CODE", "WORKING-STORAGE", pic="S9(4)", usage="BINARY")
    L.layout(rc)
    names = lambda kinds: {it.name for r in records for it in r.walk() if id(it) in kinds}  # noqa: E731
    old = names(P.liftable_with_reasons(records, set(), rc)[0])
    new = names(P.liftable_with_reasons(records, set(), rc, P.used_words(lines, records))[0])
    assert not old & {"WS-YYYY", "WS-MMDD", "WS-ORIG-1", "WS-ORIG-2"}
    assert {"WS-YYYY", "WS-MMDD", "WS-ORIG-1", "WS-ORIG-2"} <= new
    assert "WS-COUNT" in old and "WS-COUNT" in new


def test_unnamed_camelcase_fields_are_dropped(tmp_path: Path) -> None:
    res = _translate(tmp_path, typed=True, groups=True, style="structured")
    decls = re.findall(r"^    private final Field (\w+) = ", res.java, re.M)
    assert "wsNobody" not in decls and "wsNobodyN" not in decls  # nothing names them
    assert "wsCode" in decls and "wsCodeA" in decls  # named, byte-backed (both views used)
    for name in decls:  # every Field kept is used beyond its declaration
        assert len(re.findall(rf"\b{name}\b", res.java)) > 1, name
