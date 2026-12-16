"""jumps (promoted to the structured default, #10901): the structured style through GO TO-exit, forward skips and HANDLE exits."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import det_dispatch_reasons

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


def _cobol(ws: str, proc: str) -> str:
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    return (
        "\n".join([*head, *ws.strip("\n").splitlines(), "       PROCEDURE DIVISION.", *proc.strip("\n").splitlines()])
        + "\n"
    )


def _parsed(tmp_path: Path, src: str) -> tuple[S.Procedure, list]:
    f = tmp_path / "DEMO.cbl"
    f.write_text(src, encoding="utf-8")
    lines = P.program_lines(f, [])
    i = next(k for k, ln in enumerate(lines) if re.search(r"(?i)PROCEDURE\s+DIVISION", ln.text))
    return S.parse(lines), L.parse(lines[:i])


WS = """       01 WS-X                 PIC 9(4) VALUE 0.
       01 WS-FLAG              PIC X VALUE 'N'.
"""

EXIT_GOTO = """       MAIN-PARA.
           PERFORM A-SEC
           GOBACK.
       A-SEC SECTION.
       A010.
           IF WS-X = 0
               GO TO A999
           END-IF
           ADD 1 TO WS-X.
       A999.
           EXIT.
"""

SKIP_GOTO = """       MAIN-PARA.
           PERFORM B010 THRU B-EXIT
           GOBACK.
       B010.
           IF WS-X = 0
               GO TO B-EXIT
           END-IF.
       B020.
           ADD 1 TO WS-X.
       B-EXIT.
           EXIT.
"""


def test_exit_goto_is_a_return(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, _cobol(WS, EXIT_GOTO))
    names = [p.name for p in proc.paragraphs]
    assert P.exit_gotos(proc, P.perform_ranges(proc)) == {(names.index("A010"), names.index("A999"))}
    assert P.structurable(proc, records) is True
    f = tmp_path / "DEMO.cbl"
    res = P.translate(f, [], STUB, "com.example", project=tmp_path, style="structured", typed=True)
    assert "protected int run(int i)" not in res.java
    assert re.search(r"// GO TO A999\n\s*if \(true\) return;", res.java)


def test_exit_goto_needs_every_perform_to_reach_the_exit(tmp_path: Path) -> None:
    """PERFORM A010 alone: its GO TO A999 leaves the range and falls on past A999 -- no return."""
    proc, records = _parsed(tmp_path, _cobol(WS, EXIT_GOTO.replace("PERFORM A-SEC", "PERFORM A010")))
    assert P.exit_gotos(proc, P.perform_ranges(proc)) == set()
    assert P.structurable(proc, records) is False


def test_a_goto_that_fits_no_shape_keeps_the_dispatcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)  # the default needs no switch
    proc, records = _parsed(tmp_path, _cobol(WS, EXIT_GOTO.replace("PERFORM A-SEC", "PERFORM A010")))
    assert P.structurable(proc, records) is False


def test_the_default_needs_no_proto_switch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    proc, records = _parsed(tmp_path, _cobol(WS, EXIT_GOTO))
    assert P.structurable(proc, records) is True


def test_skip_goto_breaks_a_labelled_block(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, _cobol(WS, SKIP_GOTO))
    ranges = P.perform_ranges(proc)
    names = [p.name for p in proc.paragraphs]
    skips = P.skip_gotos(proc, ranges, P.exit_gotos(proc, ranges))
    assert skips == {(names.index("B010"), names.index("B-EXIT"))}
    assert P.structurable(proc, records) is True
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, "com.example", project=tmp_path, style="structured", typed=True)
    assert "protected int run(int i)" not in res.java
    assert "toBExit: {" in res.java
    assert re.search(
        r"b010\(\);\n\s*if \(goTo == \d+\) \{ goTo = -1; break toBExit; \}\n\s*b020\(\);\n\s*\}\n\s*bExit\(\);",
        res.java,
    )


def test_crossing_skips_are_refused() -> None:
    assert P.skips_nest({(1, 3), (2, 4)}, [(0, 5)]) is False
    assert P.skips_nest({(1, 4), (2, 3)}, [(0, 5)]) is True
    assert P.skips_nest({(1, 4)}, [(0, 3)]) is False  # the target past the sequence's end


HANDLE = """       MAIN-PARA.
           EXEC CICS HANDLE ABEND LABEL(AB-HANDLING) END-EXEC
           PERFORM WORK-PARA
           EXEC CICS RETURN END-EXEC.
       WORK-PARA.
           ADD 1 TO WS-X.
       AB-HANDLING.
           IF WS-X = 1
               MOVE 'Y' TO WS-FLAG
               EXEC CICS RETURN END-EXEC
           END-IF
           IF WS-FLAG = 'N'
               EXEC CICS ABEND ABCODE('XXXX') END-EXEC
           END-IF.
       AB-EXIT.
           EXIT.
"""


def test_handle_exit_whose_paths_end_the_task(tmp_path: Path) -> None:
    """WS-FLAG only becomes 'Y' just before a RETURN: wherever control goes on it is 'N', so the exit always ends."""
    proc, records = _parsed(tmp_path, _cobol(WS, HANDLE))
    assert P.constant_flags(proc, records) == {"WS-FLAG": "N"}
    names = [p.name for p in proc.paragraphs]
    assert P.handle_exits(proc, P.perform_ranges(proc), records) == {
        names.index("AB-HANDLING"): names.index("AB-HANDLING")
    }


def test_a_flag_set_before_goback_is_not_constant(tmp_path: Path) -> None:
    """A CALLed program's GOBACK keeps its WORKING-STORAGE: the 'Y' is still there at the next CALL."""
    proc, records = _parsed(
        tmp_path,
        _cobol(
            WS,
            HANDLE.replace(
                "MOVE 'Y' TO WS-FLAG\n               EXEC CICS RETURN END-EXEC",
                "MOVE 'Y' TO WS-FLAG\n               GOBACK",
            ),
        ),
    )
    assert P.constant_flags(proc, records) == {}


def test_handle_exit_reaching_a_perform_end_is_refused(tmp_path: Path) -> None:
    """The exit's path may fall off WORK-PARA, a PERFORM's last paragraph: control would go back to the PERFORMer."""
    src = _cobol(WS, HANDLE.replace("LABEL(AB-HANDLING)", "LABEL(WORK-PARA)"))
    proc, records = _parsed(tmp_path, src)
    assert P.handle_exits(proc, P.perform_ranges(proc), records) is None
    assert P.structurable(proc, records) is False


AID = """       MAIN-PARA.
           EXEC CICS HANDLE AID PF3(QUIT-PARA) PF4 CLEAR(QUIT-PARA) END-EXEC
           EXEC CICS PUSH HANDLE END-EXEC
           PERFORM WORK-PARA
           EXEC CICS POP HANDLE END-EXEC
           EXEC CICS RETURN END-EXEC.
       WORK-PARA.
           ADD 1 TO WS-X.
       QUIT-PARA.
           MOVE 'Y' TO WS-FLAG
           EXEC CICS RETURN END-EXEC.
"""


def test_handle_aid_and_push_pop_without_the_dispatcher(tmp_path: Path) -> None:
    """HANDLE AID labels are exits like HANDLE CONDITION's; PUSH / POP HANDLE carry no label; PF4 (no label) clears."""
    proc, records = _parsed(tmp_path, _cobol(WS, AID))
    names = [p.name for p in proc.paragraphs]
    q = names.index("QUIT-PARA")
    assert P.handle_exits(proc, P.perform_ranges(proc), records) == {q: q}
    assert P.structurable(proc, records) is True
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, "com.example", project=tmp_path, style="structured", typed=True)
    assert "protected int run(int i)" not in res.java
    assert "runFrom" in res.java


def test_push_pop_alone_is_structurable(tmp_path: Path) -> None:
    src = AID.replace("EXEC CICS HANDLE AID PF3(QUIT-PARA) PF4 CLEAR(QUIT-PARA) END-EXEC\n", "")
    proc, records = _parsed(tmp_path, _cobol(WS, src))
    assert P.handle_exits(proc, P.perform_ranges(proc), records) == {}
    assert P.structurable(proc, records) is True


def test_handle_aid_label_reaching_a_perform_end_is_refused(tmp_path: Path) -> None:
    src = AID.replace("PF3(QUIT-PARA)", "PF3(WORK-PARA)")
    proc, records = _parsed(tmp_path, _cobol(WS, src))
    assert P.handle_exits(proc, P.perform_ranges(proc), records) is None


def test_handle_aid_to_a_missing_paragraph_is_refused(tmp_path: Path) -> None:
    proc, records = _parsed(tmp_path, _cobol(WS, AID.replace("PF3(QUIT-PARA)", "PF3(NOWHERE)")))
    assert P.handle_exits(proc, P.perform_ranges(proc), records) is None


@pytest.mark.parametrize(
    ("label", "expected"),
    [("QUIT-PARA", {}), ("WORK-PARA", {"handle-exit-path": 1}), ("NOWHERE", {"handle-exit-path": 1})],
)
def test_dispatch_reasons_name_a_refused_handle_label(tmp_path: Path, label: str, expected: dict) -> None:
    """det_dispatch_reasons: a HANDLE handle_exits refuses is counted, never an empty reason list."""
    proc, records = _parsed(tmp_path, _cobol(WS, AID.replace("PF3(QUIT-PARA)", f"PF3({label})")))
    assert det_dispatch_reasons.reasons(proc, records) == expected


ABEND_PERFORM = """       MAIN-PARA.
           EXEC CICS HANDLE ABEND LABEL(ABEND-PARA) NOHANDLE END-EXEC
           PERFORM WORK-PARA
           EXEC CICS RETURN END-EXEC.
       WORK-PARA.
           ADD 1 TO WS-X.
       ABEND-PARA.
           PERFORM RETURN-PARA.
       ABEND-EXIT.
           EXIT.
       RETURN-PARA.
           EXEC CICS RETURN END-EXEC.
"""


def test_handle_label_that_performs_a_paragraph_ending_the_task(tmp_path: Path) -> None:
    """A label whose path is an unconditional PERFORM of a paragraph that RETURNs ends the task there."""
    proc, records = _parsed(tmp_path, _cobol(WS, ABEND_PERFORM))
    a = [p.name for p in proc.paragraphs].index("ABEND-PARA")
    assert P.handle_exits(proc, P.perform_ranges(proc), records) == {a: a}
    assert P.structurable(proc, records) is True


def test_handle_label_performing_a_paragraph_that_does_not_end_falls_through(tmp_path: Path) -> None:
    """The PERFORM is no end: the path runs on to the next paragraph that does (RETURN-PARA), not to ABEND-PARA."""
    src = ABEND_PERFORM.replace("PERFORM RETURN-PARA.", "PERFORM WORK-PARA.")
    proc, records = _parsed(tmp_path, _cobol(WS, src))
    names = [p.name for p in proc.paragraphs]
    got = P.handle_exits(proc, P.perform_ranges(proc), records)
    assert got == {names.index("ABEND-PARA"): names.index("RETURN-PARA")}


def test_handle_label_performing_an_ending_paragraph_in_a_loop_falls_through(tmp_path: Path) -> None:
    """`PERFORM RETURN-PARA 2 TIMES` is not taken as the end by the PERFORM rule (only a plain PERFORM is)."""
    src = ABEND_PERFORM.replace("PERFORM RETURN-PARA.", "PERFORM RETURN-PARA 2 TIMES.")
    proc, records = _parsed(tmp_path, _cobol(WS, src))
    names = [p.name for p in proc.paragraphs]
    got = P.handle_exits(proc, P.perform_ranges(proc), records)
    assert got == {names.index("ABEND-PARA"): names.index("RETURN-PARA")}


ENDING = """       MAIN-PARA.
           PERFORM WORK-PARA
           IF WS-X = 0
               GO TO NO-DATA
           END-IF
           GO TO ENDIT.
       ENDIT.
           EXEC CICS RETURN END-EXEC.
       WORK-PARA.
           ADD 1 TO WS-X.
       NO-DATA.
           MOVE 'Y' TO WS-FLAG
           GO TO ERROR-OUT.
       ERROR-OUT.
           ADD 2 TO WS-X
           GO TO ENDIT.
"""


def test_goto_into_a_path_that_ends_the_task(tmp_path: Path) -> None:
    """GENAPP LGTESTC1's shape: GO TO NO-DATA -> GO TO ERROR-OUT -> back to ENDIT, which RETURNs: each GO TO calls
    its target and returns, as control never comes back."""
    proc, records = _parsed(tmp_path, _cobol(WS, ENDING))
    names = [p.name for p in proc.paragraphs]
    ranges = P.perform_ranges(proc)
    paths = P.ending_paths(proc, ranges, {})
    for n in ("ENDIT", "ERROR-OUT"):
        assert paths[names.index(n)] == names.index(n)
    # NO-DATA's GO TO the next paragraph is a fall-through: the path goes on into ERROR-OUT (#10904)
    assert paths[names.index("NO-DATA")] == names.index("ERROR-OUT")
    assert names.index("WORK-PARA") not in paths  # a PERFORM's last paragraph: falling off it goes back
    assert P.structurable(proc, records) is True
    res = P.translate(tmp_path / "DEMO.cbl", [], STUB, "com.example", project=tmp_path, style="structured", typed=True)
    assert "protected int run(int i)" not in res.java
    assert re.search(r"// GO TO NO-DATA\n\s*if \(true\) \{\s*noData\(\);\s*errorOut\(\);\s*return;\s*\}", res.java)
    assert re.search(r"// GO TO ENDIT\n\s*if \(true\) \{ endit\(\); return; \}", res.java)


def test_ending_path_through_a_perform_end_is_refused(tmp_path: Path) -> None:
    """ERROR-OUT's GO TO back to WORK-PARA falls off WORK-PARA, the end of a PERFORM: no ending path (nor a skip),
    so the dispatcher stays."""
    src = _cobol(
        WS, ENDING.replace("ADD 2 TO WS-X\n           GO TO ENDIT", "ADD 2 TO WS-X\n           GO TO WORK-PARA")
    )
    assert "GO TO WORK-PARA" in src
    proc, records = _parsed(tmp_path, src)
    assert P.structurable(proc, records) is False


def test_return_with_resp_does_not_end_the_task(tmp_path: Path) -> None:
    """A RETURN coded with RESP goes on when it fails: it is no end."""
    src = _cobol(WS, ENDING.replace("EXEC CICS RETURN END-EXEC", "EXEC CICS RETURN RESP(WS-X) END-EXEC"))
    proc, _records = _parsed(tmp_path, src)
    assert P.ending_paths(proc, P.perform_ranges(proc), {}) == {}
