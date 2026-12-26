"""#10822: a group write that provably leaves digits where a typed number sits (MOVE FUNCTION CURRENT-DATE, MOVE ZERO,
ACCEPT FROM the date or time, a MOVE of a literal of digits) keeps that number typed; any other group write still keeps it byte storage."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("tree_sitter_language_pack")

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""


def _program(items: str, body: str) -> str:
    return (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. DIGITS.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"{items}"
        "       PROCEDURE DIVISION.\n"
        "       MAIN-PARA.\n"
        f"{body}"
        "           GOBACK.\n"
    )


# The CardDemo date copybook's shape: the group CURRENT-DATE fills, with a numeric view over the date.
ITEMS = """       01 WS-NOW.
          05 WS-DATE.
             10 WS-YEAR            PIC 9(4).
             10 WS-MONTH           PIC 9(2).
             10 WS-DAY             PIC 9(2).
          05 WS-DATE-N REDEFINES WS-DATE PIC 9(8).
          05 WS-TIME.
             10 WS-HOUR            PIC 9(2).
             10 WS-MINUTE          PIC 9(2).
             10 WS-SECOND          PIC 9(2)V99.
          05 WS-ZONE-SIGN          PIC X.
          05 WS-ZONE-HHMM          PIC 9(4).
       01 WS-PART.
          05 WS-PART-MD            PIC 9(4).
       01 WS-CLOCK.
          05 WS-CLOCK-HH           PIC 9(2).
          05 WS-CLOCK-REST         PIC 9(6).
       01 WS-ZEROED.
          05 WS-Z1                 PIC 9(3) VALUE 7.
          05 WS-Z2                 PIC 9(3)V99 VALUE 1.5.
"""

BODY = """           MOVE FUNCTION CURRENT-DATE TO WS-NOW
           IF WS-YEAR > 2000 AND WS-MONTH > 0 AND WS-MONTH < 13
               DISPLAY "DATE OK"
           END-IF
           IF WS-HOUR < 24 AND WS-MINUTE < 60 AND WS-SECOND < 61
               AND WS-ZONE-HHMM < 2500
               DISPLAY "TIME OK"
           END-IF
           MOVE FUNCTION CURRENT-DATE (5:4) TO WS-PART
           IF WS-PART-MD > 100 AND WS-PART-MD < 1232
               DISPLAY "PART OK"
           END-IF
           ACCEPT WS-CLOCK FROM TIME
           IF WS-CLOCK-HH < 24 AND WS-CLOCK-REST < 600000
               DISPLAY "CLOCK OK"
           END-IF
           ADD 1 TO WS-Z1 WS-Z2
           DISPLAY WS-Z1 " " WS-Z2
           MOVE ZERO TO WS-ZEROED
           ADD 2 TO WS-Z1
           DISPLAY WS-Z1 " " WS-Z2
"""

NUMBERS = {
    "WS-YEAR",
    "WS-MONTH",
    "WS-DAY",
    "WS-HOUR",
    "WS-MINUTE",
    "WS-SECOND",
    "WS-ZONE-HHMM",
    "WS-PART-MD",
    "WS-CLOCK-HH",
    "WS-CLOCK-REST",
    "WS-Z1",
    "WS-Z2",
}


def _translate(d: Path, src: str) -> P.Result:
    d.mkdir()
    f = d / "DIGITS.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")


def test_numbers_written_with_digits_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", _program(ITEMS, BODY))
    assert set(res.stats["lift_reasons"]) >= NUMBERS
    assert "unpack_" in res.java


SHOWN = """       01 WS-G.
          05 WS-TAG               PIC X(2) VALUE "n=".
          05 WS-S                 PIC S9(3) VALUE -12.
          05 WS-C                 PIC 9(3) VALUE 4.
"""

SHOW = """           ADD 1 TO WS-S WS-C
           DISPLAY WS-G
           ADD 1 TO WS-C
           DISPLAY WS-G
"""


def test_a_display_of_the_group_only_reads_it(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    res = _translate(tmp_path / "t", _program(SHOWN, SHOW))
    assert {"WS-S", "WS-C"} <= set(res.stats["lift_reasons"])
    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    src = _program(SHOWN, SHOW)
    want = _java_run("DIGITS", src, tmp_path / "p0")
    assert _java_run("DIGITS", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want


def test_typed_output_equals_the_byte_port(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    src = _program(ITEMS, BODY)
    want = "DATE OK\nTIME OK\nPART OK\nCLOCK OK\n008 00250\n002 00000\n"
    assert _java_run("DIGITS", src, tmp_path / "p0") == want
    assert _java_run("DIGITS", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want


# A literal moved to a group is copied as written (leading zeros and all), left-justified, then spaces.
LITERAL_ITEMS = """       01 WS-AT.
          05 WS-AT-HH              PIC 9(2) VALUE 0.
          05 WS-AT-MM              PIC 9(2) VALUE 0.
          05 WS-AT-SS              PIC 9(2) VALUE 0.
       01 WS-TEXTUAL.
          05 WS-T1                 PIC 9(4) VALUE 0.
          05 WS-T-REST             PIC X(3).
       01 WS-REPEAT.
          05 WS-R1                 PIC 9(3)V99 VALUE 0.
"""

LITERAL_BODY = """           MOVE 083005 TO WS-AT
           ADD 1 TO WS-AT-HH WS-AT-MM WS-AT-SS
           DISPLAY WS-AT-HH " " WS-AT-MM " " WS-AT-SS
           MOVE "0042" TO WS-TEXTUAL
           ADD 1 TO WS-T1
           DISPLAY WS-T1 "[" WS-T-REST "]"
           MOVE ALL "7" TO WS-REPEAT
           ADD 0 TO WS-R1
           DISPLAY WS-R1
"""

LITERAL_NUMBERS = {"WS-AT-HH", "WS-AT-MM", "WS-AT-SS", "WS-T1", "WS-R1"}
LITERAL_WANT = "09 31 06\n0043[   ]\n77777\n"


def test_a_literal_of_digits_moved_to_a_group_keeps_its_numbers_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", _program(LITERAL_ITEMS, LITERAL_BODY))
    assert set(res.stats["lift_reasons"]) >= LITERAL_NUMBERS


def test_typed_literal_group_moves_equal_the_byte_port(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    src = _program(LITERAL_ITEMS, LITERAL_BODY)
    assert _java_run("DIGITS", src, tmp_path / "p0") == LITERAL_WANT
    assert _java_run("DIGITS", src, tmp_path / "typed", typed=True, groups=True, style="structured") == LITERAL_WANT


@pytest.mark.skipif(
    os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"),
    reason="needs EQUIVALENCE_E2E=1 and Docker (GnuCOBOL)",
)
def test_gnucobol_writes_the_literal_as_the_typed_port_reads_it(tmp_path: Path) -> None:
    from test_det_programs import _cobol

    assert _cobol(_program(LITERAL_ITEMS, LITERAL_BODY), tmp_path) == LITERAL_WANT


@pytest.mark.parametrize(
    ("item", "write"),
    [
        ("05 FILLER PIC X(8). 05 WS-N PIC S9(4).", "MOVE FUNCTION CURRENT-DATE TO WS-G"),  # signed
        ("05 FILLER PIC X(15). 05 WS-N PIC 9(2).", "MOVE FUNCTION CURRENT-DATE TO WS-G"),  # the zone's sign
        ("05 FILLER PIC X(20). 05 WS-N PIC 9(2).", "MOVE FUNCTION CURRENT-DATE TO WS-G"),  # past the 21 characters
        ("05 WS-N PIC 9(4) COMP-3.", "MOVE FUNCTION CURRENT-DATE TO WS-G"),  # not a DISPLAY number
        ("05 FILLER PIC X(2). 05 WS-N PIC 9(4).", "MOVE FUNCTION CURRENT-DATE (1:4) TO WS-G"),  # space fill
        ("05 WS-N PIC 9(4).", "MOVE FUNCTION CURRENT-DATE (WS-I:4) TO WS-G"),  # a start known only at run time
        ("05 WS-N PIC 9(4).", "MOVE SPACES TO WS-G"),
        ("05 FILLER PIC X(2). 05 WS-N PIC 9(4).", "MOVE 1234 TO WS-G"),  # a short literal: space fill
        ("05 WS-N PIC 9(4).", "MOVE -1234 TO WS-G"),  # a signed literal
        ("05 FILLER PIC X. 05 WS-N PIC 9(4).", "MOVE -1234 TO WS-G"),  # nor shifted right by its sign
        ("05 WS-N PIC 9(4).", 'MOVE "12A4" TO WS-G'),
        ("05 WS-N PIC 9(4).", 'MOVE ALL "1A" TO WS-G'),
        ("05 WS-N PIC 9(4).", 'MOVE X"31323334" TO WS-G'),  # a hex literal's bytes are not read
        ("05 WS-N PIC 9(4).", "MOVE WS-TEXT TO WS-G"),  # text: nothing says it holds digits
        ("05 FILLER PIC X(6). 05 WS-N PIC 9(2).", "ACCEPT WS-G FROM DATE"),  # YYMMDD is six digits
        ("05 WS-N PIC 9(4).", "MOVE FUNCTION CURRENT-DATE TO WS-G (1:4)"),  # a reference-modified receiver
    ],
)
def test_other_group_writes_keep_the_number_bytes(tmp_path: Path, item: str, write: str) -> None:
    fields = "".join(f"          {part.strip()}.\n" for part in item.rstrip(".").split(". "))
    items = (
        f"       01 WS-G.\n{fields}"
        "       01 WS-I                  PIC 9 VALUE 1.\n"
        '       01 WS-TEXT               PIC X(8) VALUE "abcdefgh".\n'
    )
    body = f"           {write}\n           ADD 1 TO WS-N\n           DISPLAY WS-N\n"
    assert "WS-N" not in _translate(tmp_path / "t", _program(items, body)).stats.get("lift_reasons", {})
