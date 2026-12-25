"""#10822: the receiver of a MOVE stays typed -- any elementary sender or LENGTH OF into a binary item, a constant
reference modification of a typed item, an alphanumeric FUNCTION -- and prints what the byte port prints."""

from __future__ import annotations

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

MOVES = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. TYPMOVE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
      * senders the port holds as bytes (both views of them are named)
       01 WS-ZX                  PIC X(6).
       01 WS-Z REDEFINES WS-ZX   PIC 9(6).
       01 WS-SX                  PIC X(5).
       01 WS-S REDEFINES WS-SX   PIC S9(3)V99.
       01 WS-PX                  PIC X(3).
       01 WS-P REDEFINES WS-PX   PIC S9(5) COMP-3.
       01 WS-BX                  PIC X(4).
       01 WS-B REDEFINES WS-BX   PIC S9(9) COMP.
      * typed senders
       01 WS-NUM                 PIC S9(6)V9 VALUE -70123.4.
       01 WS-UNUM                PIC 9(6) VALUE 201904.
       01 WS-SNUM                PIC S9(4) VALUE -1234.
       01 WS-TEXT                PIC X(8) VALUE "Ab12Cd34".
      * receivers
       01 WS-H                   PIC S9(4) COMP.
       01 WS-UH                  PIC 9(4) COMP.
       01 WS-F                   PIC S9(9) COMP.
       01 WS-H5                  PIC S9(4) COMP-5.
       01 WS-LEN                 PIC S9(4) COMP.
       01 WS-YR                  PIC 9(4).
       01 WS-MM                  PIC S9(3)V99 COMP-3.
       01 WS-C                   PIC X.
       01 WS-T3                  PIC X(3).
       01 WS-T6                  PIC X(6).
       01 WS-UP                  PIC X(10).
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE "123456" TO WS-ZX
           PERFORM SHOW-Z
           MOVE "  7 A9" TO WS-ZX
           PERFORM SHOW-Z
           MOVE SPACES TO WS-ZX
           PERFORM SHOW-Z
           MOVE -123.45 TO WS-S
           MOVE WS-S TO WS-H
           MOVE WS-S TO WS-UH
           DISPLAY WS-H " " WS-UH " " WS-SX
           MOVE -99999 TO WS-P
           MOVE WS-P TO WS-H
           MOVE WS-P TO WS-F
           DISPLAY WS-H " " WS-F
           MOVE -1234567 TO WS-B
           MOVE WS-B TO WS-H
           MOVE WS-B TO WS-UH
           MOVE WS-B TO WS-H5
           DISPLAY WS-H " " WS-UH " " WS-H5
           MOVE WS-NUM TO WS-H
           MOVE WS-NUM TO WS-UH
           MOVE WS-NUM TO WS-F
           DISPLAY WS-H " " WS-UH " " WS-F
           MOVE LENGTH OF WS-TEXT TO WS-LEN
           DISPLAY WS-LEN
           MOVE WS-UNUM(1:4) TO WS-YR
           MOVE WS-UNUM(5:2) TO WS-MM
           MOVE WS-UNUM(3:) TO WS-H
           DISPLAY WS-YR " " WS-MM " " WS-H
           MOVE WS-TEXT(2:1) TO WS-C
           MOVE WS-TEXT(3:4) TO WS-T3
           MOVE WS-TEXT(7:2) TO WS-T6
           DISPLAY WS-C "|" WS-T3 "|" WS-T6 "|"
           MOVE WS-SNUM(2:2) TO WS-T3
           DISPLAY WS-T3 "|"
           MOVE WS-SNUM(3:2) TO WS-T3
           DISPLAY WS-T3 "|"
           MOVE FUNCTION UPPER-CASE(WS-TEXT) TO WS-UP
           DISPLAY WS-UP "|"
           MOVE FUNCTION LOWER-CASE(WS-UP) TO WS-T3
           DISPLAY WS-T3 "|"
           GOBACK.
       SHOW-Z.
           MOVE WS-Z TO WS-H
           MOVE WS-Z TO WS-UH
           MOVE WS-Z TO WS-F
           MOVE WS-Z TO WS-H5
           DISPLAY WS-H " " WS-UH " " WS-F " " WS-H5 " " WS-ZX.
"""

RECEIVERS = {
    "WS-H", "WS-UH", "WS-F", "WS-H5", "WS-LEN", "WS-YR", "WS-MM", "WS-C", "WS-T6", "WS-UP",
}  # fmt: skip


def _translate(d: Path, src: str) -> P.Result:
    d.mkdir()
    f = d / "TYPMOVE.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")


def test_move_receivers_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", MOVES)
    typed = set(res.stats["lift_reasons"])
    assert RECEIVERS <= typed, sorted(RECEIVERS - typed)
    assert "Cobol.moveBinary(" in res.java
    # a part that reaches the sign byte is not the item's digits: that move reads the bytes
    assert "WS-SNUM" not in typed


def test_typed_move_output_equals_the_byte_port(tmp_path: Path) -> None:
    from tests.cobol_mainframe.test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    byte_out = _java_run("TYPMOVE", MOVES, tmp_path / "p0")
    assert _java_run("TYPMOVE", MOVES, tmp_path / "typed", typed=True, groups=True, style="structured") == byte_out
