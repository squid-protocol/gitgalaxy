"""#10822: a typed item read by UNSTRING (the sending item, a DELIMITED BY item) or stepped by PERFORM VARYING stays
typed: the sender is packed as the call's operand (never unpacked: it is only read), the variable is initialised,
stepped and tested typed. The output equals the byte port's."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

UNSTR = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. UNSND.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-SRC                 PIC X(12) VALUE "AB,CD,EF".
       01 WS-DEL                 PIC X VALUE ",".
       01 WS-A                   PIC X(4) VALUE SPACES.
       01 WS-B                   PIC X(4) VALUE SPACES.
       01 WS-SELF                PIC X(8) VALUE "X/Y/Z".
       PROCEDURE DIVISION.
       MAIN-PARA.
           UNSTRING WS-SRC DELIMITED BY WS-DEL INTO WS-A WS-B
           DISPLAY WS-A "|" WS-B
           MOVE "Q;R" TO WS-SRC
           MOVE ";" TO WS-DEL
           UNSTRING WS-SRC DELIMITED BY WS-DEL INTO WS-A WS-B
           DISPLAY WS-A "|" WS-B
           UNSTRING WS-SELF DELIMITED BY "/" INTO WS-A WS-SELF
           DISPLAY WS-A "|" WS-SELF
           GOBACK.
"""

VARY = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. VARYT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-I                   PIC S9(4) COMP VALUE 0.
       01 WS-J                   PIC 9(3) VALUE 0.
       01 WS-K                   PIC S9(5)V9 COMP-3 VALUE 0.
       01 WS-SUM                 PIC 9(5) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM VARYING WS-I FROM 1 BY 2 UNTIL WS-I > 9
               ADD WS-I TO WS-SUM
           END-PERFORM
           DISPLAY WS-I " " WS-SUM
           PERFORM VARYING WS-J FROM 5 BY -1 UNTIL WS-J < 2
               ADD WS-J TO WS-SUM
           END-PERFORM
           DISPLAY WS-J " " WS-SUM
           PERFORM WITH TEST AFTER VARYING WS-K FROM 0.5 BY 1.5
               UNTIL WS-K > 4
               ADD 1 TO WS-SUM
           END-PERFORM
           DISPLAY WS-K " " WS-SUM
           PERFORM VARYING WS-I FROM 0 BY 1 UNTIL WS-I > 3
               ADD 10 TO WS-SUM
           END-PERFORM
           DISPLAY WS-I " " WS-SUM
           GOBACK.
"""


def _translate(d: Path, name: str, src: str) -> P.Result:
    d.mkdir()
    f = d / f"{name}.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")


def _run(tmp_path: Path, name: str, src: str) -> str:
    """The output translated by rule (P0) and under the typed profile: both must agree."""
    from tests.cobol_mainframe.test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    p0 = _java_run(name, src, tmp_path / "p0")
    assert _java_run(name, src, tmp_path / "typed", typed=True, groups=True, style="structured") == p0
    return p0


def test_unstring_sender_and_delimiter_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "UNSND", UNSTR)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-SRC", "WS-DEL", "WS-A", "WS-B"} <= reasons
    assert "lift violation" not in res.java
    # the sender is packed as the operand and never read back (it is only read)
    assert re.search(r"Cobol\.unstring\(pack_wsSrc\(\)", res.java)
    assert "unpack_wsSrc();" not in res.java.split("Cobol.unstring(pack_wsSrc()")[1].split("\n")[1]


def test_unstring_sender_that_is_also_the_target_stays_bytes(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "UNSND", UNSTR)
    # WS-SELF is sender and INTO target of one statement: the sender is not a packed copy of the target
    assert "Cobol.unstring(pack_wsSelf()" not in res.java


def test_unstring_output_equals_the_byte_port(tmp_path: Path) -> None:
    out = _run(tmp_path, "UNSND", UNSTR)  # (the overlapping third line is what both ports agree on)
    assert out.splitlines()[:2] == ["AB  |CD  ", "Q   |R   "]


def test_perform_varying_variable_stays_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "VARYT", VARY)
    assert {"WS-I", "WS-J", "WS-K"} <= set(res.stats["lift_reasons"])
    assert "lift violation" not in res.java


def test_perform_varying_output_equals_the_byte_port(tmp_path: Path) -> None:
    out = _run(tmp_path, "VARYT", VARY)
    assert out.splitlines()[0] == "001A 00025"
