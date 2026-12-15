"""ALTER, a GO TO loop head and a paragraph's GO TO to itself in the structured style (#10904, det/loops.py)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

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


def _write(tmp_path: Path, proc: str) -> Path:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    f = tmp_path / "DEMO.cbl"
    lines = [*head, *WS.strip("\n").splitlines(), "       PROCEDURE DIVISION.", *proc.strip("\n").splitlines()]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f


def _plan(tmp_path: Path, proc: str):
    lines = P.program_lines(_write(tmp_path, proc), [])
    i = next(k for k, ln in enumerate(lines) if re.search(r"(?i)PROCEDURE\s+DIVISION", ln.text))
    parsed = S.parse(lines)
    return parsed, P.jump_plan(parsed, L.parse(lines[:i]))


def _java(tmp_path: Path) -> str:
    return P.translate(
        tmp_path / "DEMO.cbl", [], STUB, "com.example", project=tmp_path, style="structured", typed=True
    ).java


# CBSTM03A's shape: a head that ALTERs and GOes TO its arms, arms that come back, one that loops on itself, and one that
# leaves the loop for the end of the program
LOOP = """       MAIN-PARA.
           MOVE 1 TO WS-N.
       START-PARA.
           EVALUATE WS-N
             WHEN 1
               ALTER OPEN-PARA TO PROCEED TO OPEN-A
               GO TO OPEN-PARA
             WHEN 2
               ALTER OPEN-PARA TO PROCEED TO OPEN-B
               GO TO OPEN-PARA
             WHEN 3
               GO TO READ-PARA
             WHEN OTHER
               GO TO FIN
           END-EVALUATE.
       MAINLINE.
           ADD 1000 TO WS-X.
       FIN.
           DISPLAY WS-X
           GOBACK.
       OPEN-PARA.
           GO TO OPEN-A.
       OPEN-A.
           ADD 1 TO WS-X
           MOVE 2 TO WS-N
           GO TO START-PARA.
       OPEN-B.
           ADD 10 TO WS-X
           MOVE 3 TO WS-N
           GO TO START-PARA.
       READ-PARA.
           ADD 100 TO WS-X
           IF WS-X < 300
               GO TO READ-PARA
           END-IF
           GO TO READ-EXIT.
       READ-EXIT.
           GO TO MAINLINE.
"""


def test_the_loop_is_taken(tmp_path: Path) -> None:
    proc, plan = _plan(tmp_path, LOOP)
    names = [p.name for p in proc.paragraphs]
    assert plan is not None
    assert names[plan.head] == "START-PARA"
    assert {names[j] for j in plan.arms} == {"OPEN-PARA", "OPEN-A", "OPEN-B"}
    assert {names[j] for j in plan.again} == {"START-PARA", "READ-PARA"}
    assert plan.alter_targets == {names.index("OPEN-PARA"): ["OPEN-A", "OPEN-B"]}
    java = _java(tmp_path)
    assert "protected int run(int i)" not in java
    assert re.search(r"openPara\(\); continue again;", java)
    assert re.search(r"switch \(alt\d+\) \{\s*case \d+:\n\s*if \(true\) \{ openA\(\); return; \}", java)
    assert 'default: throw new Hole("GO TO with no operand reached before any ALTER");' in java


ALTER_ONLY = """       MAIN-PARA.
           ALTER P1 TO PROCEED TO P3
           GO TO P1.
       P1.
           GO TO P2.
       P2.
           GOBACK.
       P3.
           GOBACK.
"""

SELF_IN_PERFORM = """       MAIN-PARA.
           PERFORM COUNT-UP
           GOBACK.
       COUNT-UP.
           PERFORM 2 TIMES
               ADD 1 TO WS-X
               IF WS-X = 1
                   GO TO COUNT-UP
               END-IF
           END-PERFORM.
"""


@pytest.mark.parametrize("proc", [ALTER_ONLY, SELF_IN_PERFORM])
def test_alter_alone_and_a_self_go_to(tmp_path: Path, proc: str) -> None:
    _, plan = _plan(tmp_path, proc)
    assert plan is not None
    assert plan.head is None
    assert "protected int run(int i)" not in _java(tmp_path)


def _loop_with(old: str, new: str) -> str:
    assert old in LOOP
    return LOOP.replace(old, new, 1)


def _from_the_start(target: str) -> str:
    return _loop_with("MOVE 1 TO WS-N.", f"MOVE 1 TO WS-N\n           IF WS-N = 9 GO TO {target} END-IF.")


FALLEN_INTO = """       MAIN-PARA.
           MOVE 1 TO WS-N.
       START-PARA.
           IF WS-N = 1
               MOVE 2 TO WS-N
               GO TO ARM-PARA
           END-IF.
       ARM-PARA.
           ADD 1 TO WS-X
           GO TO START-PARA.
"""

REFUSED = {
    "an arm is PERFORMed": _loop_with("ADD 1000 TO WS-X.", "PERFORM OPEN-B."),
    "back to the head before the arm's last paragraph": _loop_with(
        "ADD 100 TO WS-X\n", "ADD 100 TO WS-X\n           IF WS-X > 900 GO TO START-PARA END-IF\n"
    ),
    "an arm entered from outside the loop": _from_the_start("OPEN-B"),
    "a GO TO the head from outside the loop": _from_the_start("START-PARA"),
    "an arm fallen into from the head": FALLEN_INTO,
    "a GO TO DEPENDING into an arm": _loop_with("GO TO READ-PARA\n", "GO TO READ-PARA OPEN-B DEPENDING ON WS-N\n"),
    "an ALTER of more than a lone GO TO": _loop_with("GO TO OPEN-A.\n", "ADD 1 TO WS-X\n           GO TO OPEN-A.\n"),
    "an ALTER that does not parse": _loop_with("ALTER OPEN-PARA TO PROCEED TO OPEN-B", "ALTER OPEN-PARA"),
    "two arms that GO TO each other": _loop_with(
        "ADD 1 TO WS-X\n", "ADD 1 TO WS-X\n           IF WS-X > 5 GO TO OPEN-B END-IF\n"
    ).replace("ADD 10 TO WS-X\n", "ADD 10 TO WS-X\n           IF WS-X > 7 GO TO OPEN-A END-IF\n"),
}


@pytest.mark.parametrize("why", sorted(REFUSED))
def test_the_dispatcher_stays(tmp_path: Path, why: str) -> None:
    _, plan = _plan(tmp_path, REFUSED[why])
    assert plan is None
