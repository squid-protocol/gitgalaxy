"""#6967 (register C20): a program whose paragraph can PERFORM itself gets the dispatcher's depth guard (the stop
GnuCOBOL's `-fstack-check` makes at 255 nested PERFORMs); a program without a PERFORM cycle gets no change."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from gitgalaxy.tools.cobol_to_java.det import source as SRC  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import stmt as S  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.program import jump_plan, performs_cyclically  # noqa: E402

HEAD = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. T.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
        "01 A PIC X.", "PROCEDURE DIVISION."]  # fmt: skip


def _proc(body: list[str]):
    return S.parse(SRC.logical_lines(["       " + t for t in HEAD + body], "t.cbl"))


@pytest.mark.parametrize(
    "body, cyclic",
    [
        (["MAIN.", "    PERFORM TERM.", "    GOBACK.", "TERM.", "    PERFORM TERM."], True),  # itself
        (
            ["MAIN.", "    PERFORM A1.", "    GOBACK.", "A1.", "    PERFORM B1.", "B1.", "    PERFORM A1."],
            True,
        ),  # via B1
        (
            [
                "MAIN.",
                "    PERFORM A1.",
                "    GOBACK.",
                "A1.",
                "    PERFORM B1 THRU C1.",
                "B1.",
                "    MOVE 'B' TO A.",
                "C1.",
                "    PERFORM A1.",
            ],
            True,
        ),  # a THRU range reaches C1, which PERFORMs A1
        (
            [
                "MAIN.",
                "    PERFORM A1.",
                "    PERFORM B1.",
                "    GOBACK.",
                "A1.",
                "    PERFORM B1.",
                "B1.",
                "    MOVE 'B' TO A.",
            ],
            False,
        ),  # a diamond is no cycle
        (["MAIN.", "    MOVE 'A' TO A.", "    GOBACK."], False),
    ],
)
def test_performs_cyclically(body: list[str], cyclic: bool) -> None:
    assert performs_cyclically(_proc(body)) is cyclic


def test_stack_check_is_opt_in() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import equivalence_common as common  # noqa: E402

    src = "\n".join("       " + t for t in HEAD) + "\n"
    assert "-fstack-check" not in common.compile_options({}, src)[1]
    assert "-fstack-check" in common.compile_options({"perform_stack_check": True}, src)[1]


# ---- #10904: the structured style takes a PERFORM cycle, with the dispatcher's depth guard -------------------------
def _cbl(body: list[str]) -> str:
    return "\n".join("       " + t for t in HEAD[:4] + ["01 N PIC 9(4) VALUE 0.", "PROCEDURE DIVISION."] + body) + "\n"


def _plan(body: list[str]):
    return jump_plan(S.parse(SRC.logical_lines(_cbl(body).splitlines(), "t.cbl")), [])


SELF = ["MAIN.", "    PERFORM TERM.", "    GOBACK.", "TERM.", "    ADD 1 TO N", "    IF N < 3", "        PERFORM TERM",
        "    END-IF."]  # fmt: skip
MUTUAL = ["MAIN.", "    PERFORM A1.", "    GOBACK.", "A1.", "    PERFORM B1.", "B1.", "    ADD 1 TO N",
          "    IF N < 3", "        PERFORM A1", "    END-IF."]  # fmt: skip
THRU = ["MAIN.", "    PERFORM A1.", "    GOBACK.", "A1.", "    PERFORM B1 THRU C1.", "B1.", "    ADD 1 TO N.", "C1.",
        "    IF N < 3", "        PERFORM A1", "    END-IF."]  # fmt: skip
SECTION = ["MAIN SECTION.", "M1.", "    PERFORM S1.", "    GOBACK.", "S1 SECTION.", "S1-A.", "    ADD 1 TO N",
           "    IF N < 3", "        PERFORM S1", "    END-IF."]  # fmt: skip
# COPAUA0C's shape: a THRU range inside which no PERFORM of the other range happens
OVERLAP = ["MAIN.", "    PERFORM T1 THRU T1-EXIT.", "    PERFORM T1.", "    GOBACK.", "T1.", "    ADD 1 TO N.",
           "T1-EXIT.", "    EXIT."]  # fmt: skip


@pytest.mark.parametrize("body", [SELF, MUTUAL, THRU, SECTION], ids=["self", "mutual", "thru", "section"])
def test_a_recursive_perform_is_structured_and_guarded(body: list[str]) -> None:
    plan = _plan(body)
    assert plan is not None
    assert plan.guarded


def test_no_cycle_no_guard() -> None:
    plan = _plan(OVERLAP)
    assert plan is not None
    assert not plan.guarded


def _also(*lines: str) -> list[str]:
    return [SELF[0], *lines, *SELF[1:]]


# A2's last paragraph B2 is passed inside the nested PERFORM of B1 THRU C1: that ends the outer PERFORM
REENTRY = ["MAIN.", "    PERFORM A1 THRU B1.", "    GOBACK.", "A1.", "    PERFORM B1 THRU C1.", "B1.", "    ADD 1 TO N.",
           "C1.", "    ADD 2 TO N."]  # fmt: skip
KEPT = {
    "a GO TO": [*SELF, "OTHER-P.", "    GO TO DONE-P.", "DONE-P.", "    GOBACK."],
    "an ALTER": _also("    ALTER OTHER-P TO PROCEED TO DONE-P."),
    "a HANDLE": _also("    EXEC CICS HANDLE ABEND LABEL(TERM) END-EXEC."),
    "a POP HANDLE": _also("    EXEC CICS POP HANDLE END-EXEC."),
    "an outer range end passed inside, no cycle": REENTRY,
    "an outer range end passed inside, cyclic": [*REENTRY, "    IF N < 9", "        PERFORM A1 THRU B1", "    END-IF."],
}


@pytest.mark.parametrize("why", sorted(KEPT))
def test_the_dispatcher_stays(why: str) -> None:
    assert _plan(KEPT[why]) is None


ENDLESS = ["MAIN.", "    PERFORM TERM.", "    GOBACK.", "TERM.", "    ADD 1 TO N", "    DISPLAY N",
           "    PERFORM TERM."]  # fmt: skip


@pytest.mark.slow(reason="javac: the first compile of the runtime alone is 12-17 s on runners")
@pytest.mark.parametrize(
    "body, shown",
    [(SELF, []), (ENDLESS, [f"{n:04d}" for n in range(1, 254)])],
    ids=["ends", "without-end"],
)
def test_both_styles_stop_at_the_same_perform(tmp_path: Path, body: list[str], shown: list[str]) -> None:
    """javac runs: 254 PERFORM frames with the program's own entry, so the 254th nested one stops the run."""
    pytest.importorskip("tree_sitter_language_pack")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_det_programs as progs

    if progs._java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    out = {}
    for style in ("dispatch", "structured"):
        work = tmp_path / style
        work.mkdir()
        try:
            out[style] = progs._java_run("rec", _cbl(body), work, style=style)
        except subprocess.CalledProcessError as e:  # the depth stop ends the JVM
            assert "PerformDepthExceeded" in e.stderr
            out[style] = e.stdout
        java = next(work.rglob("RecService.java")).read_text(encoding="utf-8")
        assert ("enterPerform();" in java) == (style == "structured")
        assert "performLimit = 255;" in java
    assert out["structured"] == out["dispatch"]
    assert out["structured"].split() == shown
