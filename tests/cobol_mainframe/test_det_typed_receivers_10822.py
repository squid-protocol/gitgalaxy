"""#10822: a typed item written by STRING / UNSTRING (INTO, DELIMITER IN, COUNT IN, POINTER, TALLYING IN) stays typed:
packed into its bytes for the call, read back before ON / NOT ON OVERFLOW run."""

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
       PROGRAM-ID. UNSTR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-SRC                 PIC X(20) VALUE "AB,CDE;;F,GH".
       01 WS-DELIM               PIC X VALUE ";".
       01 WS-A                   PIC X(4) VALUE "aaaa".
       01 WS-B                   PIC X(4) VALUE "bbbb".
       01 WS-C                   PIC X(4) VALUE "cccc".
       01 WS-GRP.
          05 WS-D1               PIC X(2) VALUE "..".
          05 WS-C1               PIC S9(4) COMP VALUE 0.
          05 WS-PTR              PIC 9(3) VALUE 1.
          05 WS-TAL              PIC S9(4) COMP VALUE 0.
       01 WS-X                   PIC X VALUE "X".
       01 WS-DIGITS              PIC X(6) VALUE "123456".
       01 WS-PAIR                PIC X(10) VALUE "1 00000042".
       01 WS-SEVEN               PIC X VALUE "7".
       01 WS-C2                  PIC 9(3) VALUE 55.
       01 WS-TAIL                PIC X(6) VALUE "zzzzzz".
       01 WS-SEED                PIC X(8).
       01 WS-SEED-N REDEFINES WS-SEED PIC 9(8).
       PROCEDURE DIVISION.
       MAIN-PARA.
           UNSTRING WS-SRC DELIMITED BY "," OR ALL WS-DELIM
               INTO WS-A DELIMITER IN WS-D1 COUNT IN WS-C1
                    WS-B COUNT IN WS-C2
               WITH POINTER WS-PTR TALLYING IN WS-TAL
               ON OVERFLOW DISPLAY "OVER " WS-A "|" WS-B "|" WS-D1
                   MOVE "seen" TO WS-C
               NOT ON OVERFLOW DISPLAY "NO"
           END-UNSTRING
           DISPLAY WS-C1 " " WS-C2 " " WS-PTR " " WS-TAL " " WS-C
           UNSTRING WS-X DELIMITED BY ","
               INTO WS-A WS-B DELIMITER IN WS-D1 COUNT IN WS-C2
               ON OVERFLOW DISPLAY "OVER"
               NOT ON OVERFLOW DISPLAY "FIT " WS-A "|" WS-B "|" WS-D1
           END-UNSTRING
           DISPLAY WS-C2
           MOVE 99 TO WS-PTR
           UNSTRING WS-SRC DELIMITED BY "," INTO WS-A
               WITH POINTER WS-PTR
               ON OVERFLOW DISPLAY "BAD " WS-A " " WS-PTR
           END-UNSTRING
           UNSTRING WS-DIGITS INTO WS-A WS-TAIL(3:2)
           DISPLAY WS-A " " WS-TAIL
           UNSTRING WS-PAIR DELIMITED BY SPACE INTO WS-C WS-SEED
           ADD 1 TO WS-SEED-N
           DISPLAY WS-C "|" WS-SEED
           UNSTRING WS-SEVEN INTO WS-SEED-N
           DISPLAY WS-SEED
           GOBACK.
"""

STR = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. STR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-OUT                 PIC X(8) VALUE "12345678".
       01 WS-PTR                 PIC 9(2) VALUE 3.
       PROCEDURE DIVISION.
       MAIN-PARA.
           STRING "ab" DELIMITED BY SIZE INTO WS-OUT
               WITH POINTER WS-PTR
               ON OVERFLOW DISPLAY "OVER"
               NOT ON OVERFLOW DISPLAY "OK " WS-OUT " " WS-PTR
           END-STRING
           STRING "cdefgh" DELIMITED BY SIZE INTO WS-OUT
               WITH POINTER WS-PTR
               ON OVERFLOW DISPLAY "OVER " WS-OUT " " WS-PTR
           END-STRING
           STRING "Z" DELIMITED BY SIZE INTO WS-OUT(2:3)
           DISPLAY WS-OUT
           GOBACK.
"""

NUMERIC = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. NUMINTO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-N                   PIC 9(4) VALUE 5.
       01 WS-TXT                 PIC X(4) VALUE "0012".
       PROCEDURE DIVISION.
       MAIN-PARA.
           ADD 1 TO WS-N
           UNSTRING WS-TXT INTO WS-N
           DISPLAY WS-N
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


def test_every_unstring_receiver_stays_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "UNSTR", UNSTR)
    assert {"WS-A", "WS-B", "WS-C", "WS-D1", "WS-C1", "WS-C2", "WS-PTR", "WS-TAL", "WS-TAIL", "WS-SEED"} <= set(
        res.stats["lift_reasons"]
    )
    # read back before the phrase runs
    assert re.search(r"= Cobol\.unstring\(.*\n(\s+unpack_\w+\(\);\n)+\s+if \(overflow", res.java)


def test_typed_unstring_output_equals_the_byte_port(tmp_path: Path) -> None:
    assert _run(tmp_path, "UNSTR", UNSTR) == (
        "OVER AB  |CDE |, \n"
        "000B 003 009 000B seen\n"  # signed DISPLAY: overpunch
        "FIT X   |CDE |, \n"
        "003\n"
        "BAD X    099\n"
        "1234 zz56zz\n"
        "1   |00000043\n"
        "00000007\n"
    )


def test_a_typed_string_into_receiver_and_pointer(tmp_path: Path) -> None:
    assert {"WS-OUT", "WS-PTR"} <= set(_translate(tmp_path / "t", "STR", STR).stats["lift_reasons"])
    assert _run(tmp_path, "STR", STR) == "OK 12ab5678 05\nOVER 12abcdef 09\n1Zabcdef\n"


def test_a_typed_number_receiving_text_stays_bytes(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "NUMINTO", NUMERIC)
    assert "WS-N" not in res.stats.get("lift_reasons", {})
    assert _run(tmp_path, "NUMINTO", NUMERIC) == "0012\n"


# BANKDATA's shape: a PIC X record filled by STRING INTO and read through an OCCURS view that redefines it.
TABLE = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. TABV.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-DAYS                PIC X(12) VALUE SPACE.
       01 WS-DAY-GROUP REDEFINES WS-DAYS.
          05 WS-DAY PIC X(3) OCCURS 4 TIMES INDEXED BY WS-IX.
             88 IS-TUE           VALUE "TUE".
       01 WS-I                   PIC 9(2) VALUE 2.
       01 WS-ONE                 PIC X(3).
       PROCEDURE DIVISION.
       MAIN-PARA.
           STRING "MONTUEWEDTHU" DELIMITED BY SIZE INTO WS-DAYS
           MOVE WS-DAY(WS-I) TO WS-ONE
           DISPLAY WS-ONE " " WS-DAY(4) " " WS-DAY(1)(2:2)
           IF IS-TUE(WS-I) DISPLAY "TUESDAY" END-IF
           MOVE "XYZ" TO WS-DAY(3)
           DISPLAY WS-DAYS
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-DAY(WS-I) = "XYZ"
               MOVE "..." TO WS-DAY(WS-I)
           END-PERFORM
           DISPLAY WS-DAYS
           SET WS-IX TO 1
           SEARCH WS-DAY
               AT END DISPLAY "NONE"
               WHEN WS-DAY(WS-IX) = "THU" DISPLAY "FOUND"
           END-SEARCH
           MOVE "abcdefghijkl" TO WS-DAYS
           DISPLAY WS-DAY(2) "|" WS-DAY-GROUP
           MOVE SPACES TO WS-DAY-GROUP
           DISPLAY "[" WS-DAYS "]"
           INITIALIZE WS-DAY-GROUP
           MOVE "Z" TO WS-DAY(4)(3:1)
           DISPLAY "[" WS-DAYS "]"
           GOBACK.
"""


def test_an_occurs_view_over_a_typed_string(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "TABV", TABLE)
    assert "WS-DAYS" in res.stats["lift_reasons"]
    assert _run(tmp_path, "TABV", TABLE) == (
        "TUE THU ON\nTUESDAY\nMONTUEXYZTHU\n......XYZTHU\nFOUND\ndef|abcdefghijkl\n[            ]\n[           Z]\n"
    )


@pytest.mark.parametrize(
    "view",
    [
        "05 WS-DAY PIC 9(3) OCCURS 4 TIMES.",  # a table of numbers: its bytes need not be one
        "05 WS-DAY PIC X(3) OCCURS 3 TIMES.",  # shorter than the record it redefines
    ],
)
def test_other_table_views_stay_bytes(tmp_path: Path, view: str) -> None:
    src = TABLE.split("       01 WS-DAY-GROUP")[0] + (
        "       01 WS-DAY-GROUP REDEFINES WS-DAYS.\n"
        f"          {view}\n"
        "       PROCEDURE DIVISION.\n"
        "       MAIN-PARA.\n"
        '           MOVE "123456789012" TO WS-DAYS\n'
        "           DISPLAY WS-DAY(2)\n"
        "           GOBACK.\n"
    )
    assert "WS-DAYS" not in _translate(tmp_path / "t", "TABV", src).stats.get("lift_reasons", {})
    assert _run(tmp_path, "TABV", src) == "456\n"
