"""#10822: a typed item stays typed as the sender of a reference modification by a variable and of a constant one
into a byte item, and as the signed receiver of an unsigned number (the sign left is positive), and prints what the
byte port prints."""

from __future__ import annotations

import os
import shutil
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
       PROGRAM-ID. TYPSEND.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
      * senders the port holds as bytes (both views of them are named)
       01 WS-UX                  PIC X(6).
       01 WS-U REDEFINES WS-UX   PIC 9(6).
       01 WS-PX                  PIC X(4).
       01 WS-P REDEFINES WS-PX   PIC 9(7) COMP-3.
       01 WS-BX                  PIC X(4).
       01 WS-B REDEFINES WS-BX   PIC 9(9) COMP.
      * where a signed value is shown: its bytes, the sign (and a
      * negative zero) with them
       01 WS-RX                  PIC X(9).
       01 WS-R REDEFINES WS-RX   PIC S9(7)V99.
       01 WS-GRP.
          05 WS-GA               PIC X(3).
      * typed senders
       01 WS-TEXT                PIC X(10) VALUE "Ab12Cd34Ef".
       01 WS-NUM                 PIC 9(6) VALUE 201000.
       01 WS-SNUM                PIC S9(6) VALUE -123000.
       01 WS-I                   PIC 9(2) VALUE 3.
       01 WS-N                   PIC 9(2) VALUE 4.
       01 WS-NONE                PIC 9(2) VALUE 0.
      * signed receivers of an unsigned number
       01 WS-Z3                  PIC S9(3).
       01 WS-Z32                 PIC S9(3)V99.
       01 WS-P3                  PIC S9(3) COMP-3.
       01 WS-P9                  PIC S9(9) COMP-3.
       01 WS-L3                  PIC S9(3) SIGN LEADING.
      * receivers that still take bytes
       01 WS-NEG                 PIC S9(3).
       01 WS-GZ                  PIC S9(3).
      * receivers of a part
       01 WS-T3                  PIC X(3).
       01 WS-T12                 PIC X(12).
       01 WS-Y4                  PIC 9(4).
       01 WS-BOX                 PIC X(6).
       01 WS-BOXR REDEFINES WS-BOX PIC X(6).
       01 WS-NBX                 PIC X(4).
       01 WS-NB REDEFINES WS-NBX PIC 9(4).
       01 WS-EBX                 PIC X(6).
       01 WS-EB REDEFINES WS-EBX PIC ZZ,ZZ9.
       01 WS-TAB.
          05 WS-CELL             PIC X(3) OCCURS 3 TIMES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE 123000 TO WS-U
           PERFORM SHOW-U
           MOVE 1000 TO WS-U
           PERFORM SHOW-U
           MOVE 0 TO WS-U
           PERFORM SHOW-U
           MOVE 7654321 TO WS-P
           MOVE WS-P TO WS-Z3
           MOVE WS-P TO WS-P9
           MOVE WS-Z3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-P9 TO WS-R
           DISPLAY WS-RX
           MOVE 123456000 TO WS-B
           MOVE WS-B TO WS-Z3
           MOVE WS-B TO WS-P3
           MOVE WS-Z3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-P3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-NUM TO WS-Z3
           MOVE WS-NUM TO WS-P3
           MOVE WS-Z3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-P3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-SNUM TO WS-NEG
           MOVE WS-NEG TO WS-R
           DISPLAY WS-RX
           MOVE "000" TO WS-GA
           MOVE WS-GRP TO WS-GZ
           MOVE WS-GZ TO WS-R
           DISPLAY WS-RX
           MOVE WS-TEXT(WS-I:WS-N) TO WS-T3
           DISPLAY WS-T3 "|"
           MOVE WS-TEXT(WS-I:) TO WS-T12
           DISPLAY WS-T12 "|"
           MOVE WS-TEXT(1:WS-N) TO WS-T12
           DISPLAY WS-T12 "|"
      * a length of zero reads as empty, as the byte port reads it
           MOVE WS-TEXT(WS-I:WS-NONE) TO WS-T3
           DISPLAY WS-T3 "|"
           MOVE WS-TEXT(WS-I:WS-NONE) TO WS-BOX
           DISPLAY WS-BOX "|"
           MOVE WS-TEXT(WS-I:2) TO WS-CELL(2)
           DISPLAY WS-CELL(2) "|"
           MOVE WS-NUM(WS-I:WS-N) TO WS-Y4
           DISPLAY WS-Y4
           MOVE WS-NUM(WS-I:WS-N) TO WS-T3
           DISPLAY WS-T3 "|"
           MOVE WS-TEXT(2:4) TO WS-BOX
           DISPLAY WS-BOX "|" WS-BOXR "|"
           MOVE WS-TEXT(WS-N:WS-I) TO WS-BOX
           DISPLAY WS-BOX "|"
           MOVE WS-NUM(1:4) TO WS-NB
           DISPLAY WS-NB " " WS-NBX
           MOVE WS-NUM(WS-I:WS-N) TO WS-NB
           DISPLAY WS-NB " " WS-NBX
           MOVE WS-NUM(1:WS-N) TO WS-EB
           DISPLAY WS-EB "|" WS-EBX "|"
           MOVE WS-SNUM(1:3) TO WS-BOX
           DISPLAY WS-BOX "|"
           GOBACK.
       SHOW-U.
           MOVE WS-U TO WS-Z3
           MOVE WS-U TO WS-Z32
           MOVE WS-U TO WS-P3
           MOVE WS-U TO WS-P9
           MOVE WS-U TO WS-L3
           MOVE WS-Z3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-Z32 TO WS-R
           DISPLAY WS-RX
           MOVE WS-P3 TO WS-R
           DISPLAY WS-RX
           MOVE WS-P9 TO WS-R
           DISPLAY WS-RX
           MOVE WS-L3 TO WS-R
           DISPLAY WS-RX.
"""

# (receiver a signed item of unsigned bytes) and every typed sender of a part
TYPED = {
    "WS-Z3", "WS-Z32", "WS-P3", "WS-P9", "WS-TEXT", "WS-NUM", "WS-T3", "WS-T12", "WS-Y4",
}  # fmt: skip


def _translate(d: Path, src: str) -> P.Result:
    d.mkdir()
    f = d / "TYPSEND.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")


def test_senders_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", MOVES)
    typed = set(res.stats["lift_reasons"])
    assert typed >= TYPED, sorted(TYPED - typed)
    assert "Cobol.partText(" in res.java
    # a signed sender that truncates, and a group (copied byte for byte), may leave negative zero
    assert not typed & {"WS-NEG", "WS-GZ"}, sorted(typed & {"WS-NEG", "WS-GZ"})


def test_a_variable_part_of_a_signed_number_reads_its_bytes(tmp_path: Path) -> None:
    src = MOVES.replace("MOVE WS-SNUM(1:3) TO WS-BOX", "MOVE WS-SNUM(WS-I:2) TO WS-BOX")
    res = _translate(tmp_path / "t", src)
    assert "WS-SNUM" not in res.stats["lift_reasons"]


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"), reason="needs GnuCOBOL")
def test_typed_sender_output_equals_gnucobol(tmp_path: Path) -> None:
    from tests.cobol_mainframe.test_det_programs import _cobol, _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "c").mkdir()
    (tmp_path / "typed").mkdir()
    want = _cobol(MOVES, tmp_path / "c")
    assert _java_run("TYPSEND", MOVES, tmp_path / "typed", typed=True, groups=True, style="structured") == want


def test_typed_sender_output_equals_the_byte_port(tmp_path: Path) -> None:
    from tests.cobol_mainframe.test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    byte_out = _java_run("TYPSEND", MOVES, tmp_path / "p0")
    assert _java_run("TYPSEND", MOVES, tmp_path / "typed", typed=True, groups=True, style="structured") == byte_out
