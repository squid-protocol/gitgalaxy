"""GO TO ... DEPENDING ON in the structured style (#10904): a switch whose every case returns, ends the task or tail-calls."""

from __future__ import annotations

import re
from pathlib import Path

from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import program as P
from gitgalaxy.tools.cobol_to_java.det import stmt as S

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

WS = """       01 WS-X                 PIC 9(4) VALUE 0.
       01 WS-N                 PIC 9 VALUE 1.
"""


def _cobol(proc: str) -> str:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    return (
        "\n".join([*head, *WS.strip("\n").splitlines(), "       PROCEDURE DIVISION.", *proc.strip("\n").splitlines()])
        + "\n"
    )


def _parsed(tmp_path: Path, proc: str):
    f = tmp_path / "DEMO.cbl"
    f.write_text(_cobol(proc), encoding="utf-8")
    lines = P.program_lines(f, [])
    i = next(k for k, ln in enumerate(lines) if re.search(r"(?i)PROCEDURE\s+DIVISION", ln.text))
    return S.parse(lines), L.parse(lines[:i])


def _java(tmp_path: Path) -> str:
    return P.translate(
        tmp_path / "DEMO.cbl", [], STUB, "com.example", project=tmp_path, style="structured", typed=True
    ).java


ALL_RETURN = """       MAIN-PARA.
           PERFORM A-SEC
           GOBACK.
       A-SEC SECTION.
       A010.
           GO TO A100 A200 A999 DEPENDING ON WS-N
           ADD 1 TO WS-X.
       A100.
           EXIT.
       A200.
           EXIT.
       A999.
           EXIT.
"""

ALL_ENDING = """       MAIN-PARA.
           GO TO FIN1 FIN2 DEPENDING ON WS-N
           ADD 1 TO WS-X.
       MID.
           ADD 2 TO WS-X.
       FIN1.
           ADD 3 TO WS-X
           GOBACK.
       FIN2.
           ADD 4 TO WS-X
           STOP RUN.
"""

MIXED_NOT_ENDING = """       MAIN-PARA.
           GO TO FIN1 BACK DEPENDING ON WS-N
           GOBACK.
       FIN1.
           GOBACK.
       BACK.
           ADD 1 TO WS-X.
       BACK2.
           ADD 1 TO WS-X.
"""


def test_every_target_returns(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, ALL_RETURN)
    names = [p.name for p in proc.paragraphs]
    got = P.exit_gotos(proc, P.perform_ranges(proc))
    assert (names.index("A010"), names.index("A999")) in got
    assert P.structurable(proc, records) is True
    java = _java(tmp_path)
    assert "protected int run(int i)" not in java
    assert re.search(r"switch \(.*\) \{\s*case 1:\n\s*if \(true\) return;\s*case 2:\n\s*if \(true\) return;", java)
    assert "default: break;" in java


def test_every_target_ends_the_task(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, ALL_ENDING)
    assert P.structurable(proc, records) is True
    java = _java(tmp_path)
    assert "protected int run(int i)" not in java
    assert re.search(r"case 1:\n\s*if \(true\) \{ fin1\(\); return; \}", java)
    assert re.search(r"case 2:\n\s*if \(true\) \{ fin2\(\); return; \}", java)


def test_a_target_that_comes_back_keeps_the_dispatcher(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, MIXED_NOT_ENDING)
    assert P.structurable(proc, records) is False


def test_an_out_of_range_index_falls_through(tmp_path: Path) -> None:
    _parsed(tmp_path, ALL_ENDING)
    java = _java(tmp_path)
    assert re.search(r"default: break;\s*\}\s*// ADD 1 TO WS-X", java)


def test_alter_and_recursion_still_dispatch(tmp_path: Path) -> None:
    alter = """       MAIN-PARA.
           ALTER P1 TO PROCEED TO P2
           GO TO P1.
       P1.
           GO TO P3.
       P2.
           GOBACK.
       P3.
           GOBACK.
"""
    proc, records = _parsed(tmp_path, alter)
    assert P.structurable(proc, records) is False
    rec = """       MAIN-PARA.
           PERFORM R1
           GOBACK.
       R1.
           PERFORM R1.
"""
    proc, records = _parsed(tmp_path, rec)
    assert P.structurable(proc, records) is False
