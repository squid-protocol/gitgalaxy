"""#10822: a typed item DIVIDE ... REMAINDER or ACCEPT FROM the system date / time writes stays typed. A zero divisor
leaves the remainder unchanged, and each store truncates as the byte item does: the output equals the byte port's."""

from __future__ import annotations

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

REMAINDER = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. REMT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-N                   PIC S9(7) VALUE 100007.
       01 WS-D                   PIC S9(3) VALUE 13.
       01 WS-Z                   PIC 9 VALUE 0.
       01 WS-Q                   PIC S9(7) COMP-3 VALUE 0.
       01 WS-Q1                  PIC S9(5)V9 COMP-3 VALUE 0.
       01 WS-BIN                 PIC S9(8) COMP VALUE 0.
       01 WS-UBIN                PIC 9(4) BINARY VALUE 0.
       01 WS-NATIVE              PIC S9(4) COMP-5 VALUE 0.
       01 WS-PACKED              PIC S9(3)V99 COMP-3 VALUE 0.
       01 WS-DISP                PIC 9(2) VALUE 0.
       01 WS-SHORT               PIC 9 VALUE 0.
       01 WS-TAB.
          05 WS-CELL             PIC 9(3) OCCURS 2 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DIVIDE WS-N BY WS-D GIVING WS-Q REMAINDER WS-BIN
           DIVIDE WS-D INTO WS-N GIVING WS-Q REMAINDER WS-UBIN
           DIVIDE WS-N BY 1000 GIVING WS-Q REMAINDER WS-NATIVE
           DIVIDE WS-N BY WS-D GIVING WS-Q1 REMAINDER WS-PACKED
           DIVIDE WS-N BY 997 GIVING WS-Q REMAINDER WS-DISP
           DIVIDE WS-N BY 100 GIVING WS-Q REMAINDER WS-SHORT
           DIVIDE WS-N BY 997 GIVING WS-Q REMAINDER WS-CELL (2)
           DISPLAY WS-BIN " " WS-UBIN " " WS-NATIVE " " WS-PACKED
           DISPLAY WS-DISP " " WS-SHORT " " WS-CELL (2)
           DIVIDE WS-N BY WS-Z GIVING WS-Q REMAINDER WS-BIN
           DIVIDE WS-N BY WS-Z GIVING WS-Q REMAINDER WS-PACKED
           DISPLAY WS-BIN " " WS-PACKED
           MOVE -100007 TO WS-N
           DIVIDE WS-N BY WS-D GIVING WS-Q REMAINDER WS-BIN
           DIVIDE WS-N BY WS-D GIVING WS-Q REMAINDER WS-UBIN
           DIVIDE WS-N BY WS-D GIVING WS-Q REMAINDER WS-PACKED
           DISPLAY WS-BIN " " WS-UBIN " " WS-PACKED
           GOBACK.
"""

# (the clock varies between runs: each receiver is compared with the same digits ACCEPTed into bytes)
ACCEPT = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. ACCT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-DATE                PIC 9(6) VALUE 0.
       01 WS-LONG                PIC 9(8) COMP VALUE 0.
       01 WS-DAY                 PIC 9(5) COMP-3 VALUE 0.
       01 WS-JULIAN              PIC S9(7) COMP-3 VALUE 0.
       01 WS-TIME                PIC X(10) VALUE ALL "*".
       01 WS-CUT                 PIC 9(4) VALUE 0.
       01 WS-SCALED              PIC S9(7)V99 COMP-3 VALUE 0.
       01 WS-TEXT                PIC X(4) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-DATE FROM DATE
           ACCEPT WS-LONG FROM DATE YYYYMMDD
           ACCEPT WS-DAY FROM DAY
           ACCEPT WS-JULIAN FROM DAY YYYYDDD
           ACCEPT WS-TIME FROM TIME
           ACCEPT WS-CUT FROM DATE
           ACCEPT WS-SCALED FROM DATE
           ACCEPT WS-TEXT FROM DATE YYYYMMDD
           DISPLAY WS-DATE " " WS-LONG " " WS-DAY " " WS-JULIAN
           DISPLAY WS-TIME (9:2) "|" WS-CUT " " WS-SCALED " " WS-TEXT
           GOBACK.
"""


def _translate(d: Path, name: str, src: str) -> P.Result:
    d.mkdir()
    f = d / f"{name}.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")


def _run(tmp_path: Path, name: str, src: str) -> tuple[list[str], list[str]]:
    """The output lines translated by rule (P0) and under the typed profile."""
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    p0 = _java_run(name, src, tmp_path / "p0")
    typed = _java_run(name, src, tmp_path / "typed", typed=True, groups=True, style="structured")
    return p0.splitlines(), typed.splitlines()


def test_a_remainder_receiver_stays_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "REMT", REMAINDER)
    assert {"WS-BIN", "WS-UBIN", "WS-NATIVE", "WS-PACKED", "WS-DISP", "WS-SHORT"} <= set(res.stats["lift_reasons"])
    assert "lift violation" not in res.java
    for item in ("wsBin", "wsPacked"):
        assert f"{item} = Cobol." in res.java, item
    assert "if (!Cobol.isNan(" in res.java


def test_an_accept_receiver_stays_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "ACCT", ACCEPT)
    items = {"WS-DATE", "WS-LONG", "WS-DAY", "WS-JULIAN", "WS-CUT", "WS-SCALED", "WS-TEXT"}
    assert items <= set(res.stats["lift_reasons"])
    assert "lift violation" not in res.java
    assert "wsText = Cobol.moveText(Accept.from(" in res.java
    assert "wsDate = Cobol.zoned(Cobol.num(Accept.from(" in res.java


def test_remainder_output_equals_the_byte_port(tmp_path: Path) -> None:
    p0, typed = _run(tmp_path, "REMT", REMAINDER)
    assert typed == p0
    assert len(typed) == 4


def test_accept_output_equals_the_byte_port(tmp_path: Path) -> None:
    p0, typed = _run(tmp_path, "ACCT", ACCEPT)
    # the date fields agree between the two runs (not the hundredths of the time)
    assert typed[0] == p0[0]
    assert typed[1].split("|")[1] == p0[1].split("|")[1]
