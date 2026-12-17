"""#10822: a typed item written by INSPECT (the target, a TALLYING counter) or by a library CALL (a text or binary
argument) stays typed: packed into its bytes as the operand, read back right after the statement."""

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

INSPECT = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. INSP.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-TXT                 PIC X(12) VALUE "A-B-C--D-E".
       01 WS-TAL                 PIC S9(4) COMP VALUE 10.
       01 WS-NUM                 PIC 9(3) VALUE 7.
       01 WS-LOW                 PIC X(6) VALUE "abcdef".
       01 WS-CNT                 PIC 9(2) VALUE 0.
       01 WS-ONLY                PIC X(5) VALUE "XYXYX".
       PROCEDURE DIVISION.
       MAIN-PARA.
           INSPECT WS-TXT TALLYING WS-TAL FOR ALL "-"
               WS-NUM FOR LEADING "A"
           DISPLAY WS-TAL " " WS-NUM
           INSPECT WS-TXT REPLACING ALL "-" BY "+" AFTER INITIAL "B"
           DISPLAY WS-TXT
           INSPECT WS-LOW CONVERTING "abc" TO "XYZ"
           INSPECT WS-LOW TALLYING WS-CNT FOR CHARACTERS
               BEFORE INITIAL "d"
           DISPLAY WS-LOW " " WS-CNT
           INSPECT WS-TXT(1:4) REPLACING FIRST "A" BY "Q"
           DISPLAY WS-TXT
           INSPECT WS-ONLY TALLYING WS-NUM FOR ALL "X"
           DISPLAY WS-ONLY " " WS-NUM
           ADD 1 TO WS-TAL
           DISPLAY WS-TAL
           GOBACK.
"""

CALLS = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. LIBCALL.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-WIN                 PIC S9(9) COMP VALUE 5.
       01 WS-FC                  PIC X(12) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ADD 1 TO WS-WIN
           CALL "CEEQCEN" USING WS-WIN WS-FC
           DISPLAY WS-WIN
           ADD 1 TO WS-WIN
           DISPLAY WS-WIN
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


def test_inspect_target_and_counters_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "INSP", INSPECT)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-TXT", "WS-TAL", "WS-LOW", "WS-ONLY"} <= reasons
    # read back right after the INSPECT, and only for one that writes its target
    assert re.search(r"Cobol\.inspect\(pack_wsTxt\(\).*\n\s+unpack_wsTxt\(\);", res.java)
    assert not re.search(r"Cobol\.inspect\(pack_wsOnly\(\).*\n\s+unpack_wsOnly\(\);", res.java)


def test_typed_inspect_output_equals_the_byte_port(tmp_path: Path) -> None:
    assert _run(tmp_path, "INSP", INSPECT) == (
        "001E 008\n"  # signed DISPLAY: overpunch
        "A-B+C++D+E  \n"
        "XYZdef 03\n"
        "Q-B+C++D+E  \n"
        "XYXYX 011\n"
        "001F\n"
    )


def test_a_library_call_argument_stays_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", "LIBCALL", CALLS)
    assert {"WS-WIN", "WS-FC"} <= set(res.stats["lift_reasons"])
    assert re.search(r"Ceeqcen\.call\(pack_wsWin\(\), pack_wsFc\(\), CS\);\n\s+unpack_wsWin\(\);", res.java)
    assert _run(tmp_path, "LIBCALL", CALLS) == "00000008{\n00000008A\n"  # 80, then 81: signed DISPLAY
