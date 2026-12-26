"""#10822: a signed receiver of a signed sender's bytes (which may hold negative zero) stays typed where nothing
observes the sign of its zero, and prints what the byte port and GnuCOBOL print. Any observing use refuses."""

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

SOURCE = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. ZEROSIGN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
      * signed senders held as bytes, filled with a negative zero
       01 WS-IN.
          05 WS-SZ              PIC S9(5)V99.
          05 WS-SP              PIC S9(5)V99 COMP-3.
          05 WS-SW              PIC S9(7)V99.
       01 WS-INX REDEFINES WS-IN PIC X(20).
      * receivers nothing shows
       01 WS-A                  PIC S9(5)V99.
       01 WS-B                  PIC S9(5)V99 COMP-3.
       01 WS-C                  PIC S9(5)V99.
       01 WS-TOTALS.
          05 WS-SUM             PIC S9(7)V99 COMP-3.
       01 WS-SHOW               PIC -(7)9.99.
       01 WS-N                  PIC 9(3).
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE LOW-VALUES TO WS-INX
           MOVE ZERO TO WS-SZ WS-SP WS-SW
           MULTIPLY -1 BY WS-SZ
           MULTIPLY -1 BY WS-SP
           MULTIPLY -1 BY WS-SW
           PERFORM WORK
           MOVE -12.5 TO WS-SZ
           MOVE -100000 TO WS-SW
           MOVE 7.25 TO WS-SP
           PERFORM WORK
           GOBACK.
       WORK.
           INITIALIZE WS-TOTALS
           MOVE WS-SZ TO WS-A
           MOVE WS-SP TO WS-B
           MOVE WS-SW TO WS-C
           ADD WS-A WS-B TO WS-SUM
           SUBTRACT WS-C FROM WS-SUM
           IF WS-A < 0
               ADD 1 TO WS-N
           END-IF
           IF WS-B = ZERO
               ADD 10 TO WS-N
           END-IF
           IF WS-C IS NEGATIVE
               ADD 100 TO WS-N
           END-IF
           COMPUTE WS-SHOW = WS-A + WS-B + WS-C
           DISPLAY WS-SHOW
           MOVE WS-SUM TO WS-SHOW
           DISPLAY WS-SHOW
           DISPLAY WS-N.
"""

UNSEEN = {"WS-A", "WS-B", "WS-C"}


def _translate(d: Path, src: str) -> set[str]:
    d.mkdir()
    f = d / "ZEROSIGN.cbl"
    f.write_text(src, encoding="utf-8")
    res = P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")
    return set(res.stats["lift_reasons"])


def test_unobserved_receivers_stay_typed(tmp_path: Path) -> None:
    typed = _translate(tmp_path / "t", SOURCE)
    assert typed >= UNSEEN, sorted(UNSEEN - typed)


# one statement that can tell -0 from +0, added to WORK: the receiver it reaches goes back to bytes
OBSERVERS = {
    "display": "DISPLAY WS-A",
    "moved out": "MOVE WS-A TO WS-SHOW",
    "class test": "IF WS-A IS NUMERIC ADD 1 TO WS-N END-IF",
    "character relation": 'IF WS-A = "0" ADD 1 TO WS-N END-IF',
    "part of it": "DISPLAY WS-A(1:2)",
    "inside an IF": "IF WS-N > 0 DISPLAY WS-A END-IF",
    "evaluate": "EVALUATE WS-A WHEN 0 ADD 1 TO WS-N END-EVALUATE",
}


@pytest.mark.parametrize("name", OBSERVERS)
def test_an_observing_statement_refuses(tmp_path: Path, name: str) -> None:
    src = SOURCE.replace("           DISPLAY WS-N.", f"           {OBSERVERS[name]}\n           DISPLAY WS-N.")
    typed = _translate(tmp_path / "t", src)
    assert "WS-A" not in typed
    assert "WS-C" in typed


def test_a_group_over_the_item_refuses(tmp_path: Path) -> None:
    src = SOURCE.replace("           DISPLAY WS-N.", "           DISPLAY WS-TOTALS\n           DISPLAY WS-N.")
    src = src.replace("MOVE WS-SW TO WS-C\n", "MOVE WS-SW TO WS-C\n           MOVE WS-SW TO WS-SUM\n")
    assert "WS-SUM" not in _translate(tmp_path / "t", src)


def test_a_redefining_view_refuses(tmp_path: Path) -> None:
    src = SOURCE.replace("       01 WS-TOTALS.", "       01 WS-V REDEFINES WS-C PIC X(7).\n       01 WS-TOTALS.")
    assert "WS-C" not in _translate(tmp_path / "t", src)


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"), reason="needs GnuCOBOL")
def test_typed_output_equals_gnucobol(tmp_path: Path) -> None:
    from test_det_programs import _cobol, _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "c").mkdir()
    (tmp_path / "typed").mkdir()
    want = _cobol(SOURCE, tmp_path / "c")
    assert _java_run("ZEROSIGN", SOURCE, tmp_path / "typed", typed=True, groups=True, style="structured") == want


def test_typed_output_equals_the_byte_port(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    byte_out = _java_run("ZEROSIGN", SOURCE, tmp_path / "p0")
    assert _java_run("ZEROSIGN", SOURCE, tmp_path / "typed", typed=True, groups=True, style="structured") == byte_out
