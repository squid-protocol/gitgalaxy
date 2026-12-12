"""#10902: a GO TO out of a nested PERFORM is a `Leave` exception caught at the outer PERFORM (det/leaves.py)."""

from __future__ import annotations

import re
from pathlib import Path

from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import leaves as LV
from gitgalaxy.tools.cobol_to_java.det import program as P
from gitgalaxy.tools.cobol_to_java.det import stmt as S

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""
WS = "       01 WS-X PIC 9(4) VALUE 0.\n"


def _src(proc: str) -> str:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    return "\n".join([*head, *WS.splitlines(), "       PROCEDURE DIVISION.", *proc.strip("\n").splitlines()]) + "\n"


def _parsed(tmp_path: Path, proc: str) -> tuple[S.Procedure, list]:
    f = tmp_path / "DEMO.cbl"
    f.write_text(_src(proc), encoding="utf-8")
    lines = P.program_lines(f, [])
    i = next(k for k, ln in enumerate(lines) if re.search(r"(?i)PROCEDURE\s+DIVISION", ln.text))
    return S.parse(lines), L.parse(lines[:i])


def _leaves(proc: S.Procedure, records: list) -> tuple[set, dict]:
    ranges = P.perform_ranges(proc)
    returns = P.exit_gotos(proc, ranges)
    paths = P.ending_paths(proc, ranges, P.constant_flags(proc, records))
    endings = P.ending_gotos(proc, paths, returns)
    skips = P.skip_gotos(proc, ranges, returns | endings)
    return LV.leave_gotos(
        proc, returns | endings | skips, P._terminal_goto_targets(proc), set(), lambda b: P._ends(b, set())
    )


def _java(tmp_path: Path) -> str:
    return P.translate(
        tmp_path / "DEMO.cbl", [], STUB, "com.example", project=tmp_path, style="structured", typed=True
    ).java


EXIT = """       MAIN-PARA.
           PERFORM 9200-WRITE THRU 9200-WRITE-EXIT
           GOBACK.
       9200-WRITE.
           ADD 1 TO WS-X
           PERFORM 9300-CHECK
           ADD 10 TO WS-X.
       9200-WRITE-EXIT.
           EXIT.
       9300-CHECK.
           IF WS-X > 0
               GO TO 9200-WRITE-EXIT
           END-IF
           ADD 100 TO WS-X.
"""

RESTART = """       MAIN-PARA.
           PERFORM U-SEC
           GOBACK.
       U-SEC SECTION.
       U010.
           ADD 1 TO WS-X
           PERFORM T-SEC.
       U999.
           EXIT.
       T-SEC SECTION.
       T010.
           IF WS-X < 3
               GO TO U-SEC
           END-IF.
       T999.
           EXIT.
"""


def test_exit_from_a_nested_perform_is_a_leave(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, EXIT)
    taken, catches = _leaves(proc, records)
    names = [p.name for p in proc.paragraphs]
    a, b, c = names.index("9200-WRITE"), names.index("9200-WRITE-EXIT"), names.index("9300-CHECK")
    assert taken == {(c, b)}
    assert catches == {(a, b): {b}}
    assert P.structurable(proc, records) is True
    java = _java(tmp_path)
    assert "throw new Leave(" in java
    assert "catch (Leave e)" in java
    assert "return GOTO |" not in java
    assert "while (true)" not in java.split("private void runAll()")[1].split("private ")[0]  # an exit does not loop


def test_restart_of_the_outer_perform_loops(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, RESTART)
    taken, catches = _leaves(proc, records)
    names = [p.name for p in proc.paragraphs]
    assert taken == {(names.index("T010"), names.index("U-SEC"))}
    ((rng, tos),) = catches.items()
    assert tos == {rng[0]} and rng[0] < rng[1]
    assert P.structurable(proc, records) is True
    java = _java(tmp_path)
    assert re.search(r"while \(true\) \{\s+try \{", java)
    assert "catch (Leave e)" in java


def test_a_second_way_into_the_inner_paragraph_keeps_the_dispatcher(tmp_path: Path) -> None:
    """9300-CHECK is also PERFORMed from MAIN-PARA, where the outer range is not active."""
    proc, records = _parsed(
        tmp_path, EXIT.replace("           GOBACK.", "           PERFORM 9300-CHECK\n           GOBACK.", 1)
    )
    assert _leaves(proc, records) == (set(), {})
    assert P.structurable(proc, records) is False


def test_another_range_ending_at_the_target_keeps_the_dispatcher(tmp_path: Path) -> None:
    src = EXIT.replace(
        "           PERFORM 9300-CHECK\n           ADD 10 TO WS-X.\n",
        "           PERFORM 9210-A THRU 9200-WRITE-EXIT.\n       9210-A.\n           PERFORM 9300-CHECK.\n",
    )
    proc, records = _parsed(tmp_path, src)
    assert _leaves(proc, records) == (set(), {})
    assert P.structurable(proc, records) is False


def test_exit_target_that_does_work_keeps_the_dispatcher(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, EXIT.replace("           EXIT.\n", "           ADD 5 TO WS-X.\n", 1))
    assert _leaves(proc, records) == (set(), {})


def test_restart_with_an_active_range_ending_inside_it_keeps_the_dispatcher(tmp_path: Path) -> None:
    src = RESTART.replace(
        "           PERFORM T-SEC.\n       U999.",
        "           PERFORM U020 THRU U999.\n       U020.\n           PERFORM T-SEC.\n       U999.",
    )
    proc, records = _parsed(tmp_path, src)
    assert _leaves(proc, records) == (set(), {})
    assert P.structurable(proc, records) is False


def test_a_go_to_a_section_that_ends_the_program_is_a_tail_call(tmp_path: Path) -> None:
    """XFRFUN's `GO TO ABEND-HANDLING`: the section name enters its first paragraph, which ends the program."""
    src = """       MAIN-PARA.
           IF WS-X > 5
               GO TO DONE-SEC
           END-IF
           ADD 1 TO WS-X
           GOBACK.
       DONE-SEC SECTION.
       DONE010.
           ADD 2 TO WS-X
           GOBACK.
"""
    proc, records = _parsed(tmp_path, src)
    assert "DONE-SEC" in P._terminal_goto_targets(proc)
    assert P.structurable(proc, records) is True
    java = _java(tmp_path)
    assert "done010();" in java
    assert "return GOTO |" not in java
