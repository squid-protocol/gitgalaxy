"""inline (#10911, part of #10900): a paragraph PERFORMed once sits at its call site in the structured style.

A default of the structured style; GITGALAXY_DET_PROTO=-inline keeps the methods. The refused shapes keep theirs."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import inline as INLINE
from gitgalaxy.tools.cobol_to_java.det import program as P
from gitgalaxy.tools.cobol_to_java.det import refine as REFINE

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import construct_map

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

WS = """       01 WS-X                 PIC 9(4) VALUE 0.
"""


def _java(
    tmp_path: Path,
    proc: str,
    switch: str | None,
    monkeypatch: pytest.MonkeyPatch,
    ws: str = WS,
    style: str = "structured",
) -> str:
    if switch is None:
        monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    else:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", switch)
    head = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. DEMO.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION."]  # fmt: skip
    src = "\n".join([*head, *ws.strip("\n").splitlines(), "       PROCEDURE DIVISION.", *proc.strip("\n").splitlines()])
    f = tmp_path / "DEMO.cbl"
    f.write_text(src + "\n", encoding="utf-8")
    res = P.translate(f, [], STUB, "com.example", project=tmp_path, style=style, typed=True)
    return res.java if hasattr(res, "java") else res.text


ONCE = """       MAIN-PARA.
           PERFORM A-PARA
           ADD 2 TO WS-X
           GOBACK.
       A-PARA.
           ADD 1 TO WS-X.
"""

TWICE = """       MAIN-PARA.
           PERFORM A-PARA
           PERFORM A-PARA
           GOBACK.
       A-PARA.
           ADD 1 TO WS-X.
"""

THRU = """       MAIN-PARA.
           PERFORM A-PARA THRU B-PARA
           GOBACK.
       A-PARA.
           ADD 1 TO WS-X.
       B-PARA.
           ADD 2 TO WS-X.
"""

EXITING = """       MAIN-PARA.
           PERFORM A-PARA
           ADD 2 TO WS-X
           GOBACK.
       A-PARA.
           IF WS-X = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO WS-X.
"""

FALLS_THROUGH = """       MAIN-PARA.
           ADD 2 TO WS-X.
       A-PARA.
           ADD 1 TO WS-X.
       C-PARA.
           PERFORM A-PARA
           GOBACK.
"""


def test_once_performed_paragraph_is_inlined(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, ONCE, "inline", monkeypatch)
    assert "private void aPara()" not in java
    assert re.search(r"// A-PARA\n\s+// ADD 1 TO WS-X", java)
    assert "aPara();" not in java


def test_on_by_default_in_the_structured_style(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, ONCE, None, monkeypatch)
    assert "private void aPara()" not in java
    assert java == _java(tmp_path, ONCE, "inline", monkeypatch)
    assert "private void aPara()" in _java(tmp_path, ONCE, "-inline", monkeypatch)


def test_the_dispatch_style_is_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _java(tmp_path, ONCE, None, monkeypatch, style="dispatch")
    for switch in ("inline", "-inline"):
        assert java == _java(tmp_path, ONCE, switch, monkeypatch, style="dispatch")


@pytest.mark.parametrize("ws", [WS, WS + "       01 WS-Y                 PIC 9(4) VALUE 0.\n"], ids=["plain", "two"])
def test_the_markers_name_the_inlined_paragraphs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ws: str) -> None:
    chain = ONCE.replace("ADD 1 TO WS-X.", "PERFORM B-PARA.\n       B-PARA.\n           ADD 1 TO WS-X.")
    java = _java(tmp_path, chain, None, monkeypatch, ws)
    assert [n for n in INLINE.inlined_names(java) if n.endswith("-PARA")] == ["A-PARA", "B-PARA"]


def test_the_marker_forms() -> None:
    java = "    // A-PARA\n    {  // 1000-B\n    // PERFORM C-PARA\n    x = 1; // D-PARA\n"
    assert INLINE.inlined_names(java) == ["A-PARA", "1000-B"]


def test_the_fidelity_guard_scores_a_caller_with_what_was_inlined_into_it(tmp_path: Path) -> None:
    cbl = tmp_path / "DEMO.cbl"
    lines = ["PROCEDURE DIVISION.", "MAIN-PARA.", "    PERFORM A-PARA.", "A-PARA.", "    IF WS-A > 0",
             "        IF WS-B > 0", "            MOVE 1 TO WS-X", "        END-IF", "    END-IF."]  # fmt: skip
    cbl.write_text("".join(f"       {ln}\n" for ln in lines), encoding="utf-8")
    inner = "        if (wsA > 0) {\n            if (wsB > 0) {\n                wsX = 1;\n            }\n        }\n"
    head = "    /** MAIN-PARA. */\n    private void mainPara() {\n"
    body = f"{head}        // A-PARA\n{inner}    }}\n"
    guard = REFINE.structural_fidelity_guard(cbl, min_fidelity=0.3)  # the two scores are 0.39 and 0.14
    assert guard("mainPara", body, body) == (True, "")
    ok, why = guard("mainPara", body.replace("        // A-PARA\n", ""), body)  # the caller's paragraph alone
    assert not ok and "vs COBOL `MAIN-PARA`" in why


def test_an_inlined_paragraph_is_not_provenance_drift() -> None:
    javadoc = {"MAIN-PARA": "mainPara", "C-PARA": "cPara"}
    assert construct_map.provenance_drift({**javadoc, "A-PARA": "mainPara"}, javadoc) == []
    assert construct_map.provenance_drift({**javadoc, "A-PARA": "gonePara"}, javadoc) == ["A-PARA"]
    assert construct_map.provenance_drift({"MAIN-PARA": "cPara", "C-PARA": "cPara"}, javadoc) == ["MAIN-PARA"]


@pytest.mark.parametrize(("name", "proc"), [("twice", TWICE), ("thru", THRU), ("exit paragraph", EXITING),
                                            ("falls through runAll", FALLS_THROUGH)])  # fmt: skip
def test_refused_shapes_keep_their_method(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, proc: str
) -> None:
    java = _java(tmp_path, proc, "inline", monkeypatch)
    assert "private void aPara()" in java, name


TEST_AFTER = """       MAIN-PARA.
           PERFORM A-PARA
           ADD 2 TO WS-X
           GOBACK.
       A-PARA.
           PERFORM WITH TEST AFTER VARYING WS-X FROM 1 BY 1
               UNTIL WS-X > 3
               DISPLAY "STEP"
           END-PERFORM.
"""

INSIDE_A_LOOP = """       MAIN-PARA.
           PERFORM UNTIL WS-X > 9
               PERFORM A-PARA
               ADD 1 TO WS-X
           END-PERFORM
           GOBACK.
       A-PARA.
           PERFORM WITH TEST AFTER VARYING WS-Y FROM 1 BY 1
               UNTIL WS-Y > 3
               DISPLAY "STEP"
           END-PERFORM.
"""

SEARCH = """       MAIN-PARA.
           PERFORM A-PARA
           ADD 2 TO WS-X
           GOBACK.
       A-PARA.
           SET WS-I TO 1
           SEARCH WS-E
               WHEN WS-E(WS-I) = 7
                   ADD 1 TO WS-X
           END-SEARCH.
"""

TABLE = """       01 WS-Y                 PIC 9(4) VALUE 0.
       01 WS-T.
          05 WS-E              PIC 9 OCCURS 5 TIMES INDEXED BY WS-I.
"""


@pytest.mark.parametrize(
    ("proc", "jump"),
    [(TEST_AFTER, r"\bbreak;"), (INSIDE_A_LOOP, r"\bbreak;"), (SEARCH, r"\bbreak search\d+;")],
    ids=["test after", "call site inside a loop", "search"],
)
def test_a_jump_inside_the_body_moves_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proc: str, jump: str
) -> None:
    java = _java(tmp_path, proc, "inline", monkeypatch, WS + TABLE)
    assert "private void aPara()" not in java and "aPara();" not in java
    assert re.search(jump, java[java.index("// A-PARA") :])


@pytest.mark.parametrize(
    "body",
    [
        ["while (true) {", "    if (done) break;", "}"],
        ["for (;;) {", "    if (skip) continue;", "    break;", "}"],
        ["switch (x) {", "    default: break;", "}"],
        ["search1: while (true) {", "    break search1;", "}"],
        ["search2: while (true) {", "    continue search2;", "}"],
        ['display("return; break out: {");', "add(1); // return, continue outer;"],
        ['put(\'"\'); /* return */ put("\\" break x");'],
    ],
)
def test_a_body_that_stays_in_the_method(body: list[str]) -> None:
    assert not INLINE._leaves(body)


@pytest.mark.parametrize(
    "body",
    [
        ["return;"],
        ['if (x.equals("//")) return;'],
        ["break again;"],
        ["search1: while (true) {", "    continue outer;", "}"],
        ["toBPara: {", "    break toBPara;", "}"],
        ['String s = """', "    text", '    """;'],
    ],
)
def test_a_body_that_leaves_the_method(body: list[str]) -> None:
    assert INLINE._leaves(body)


@pytest.mark.parametrize(("ret", "moves"), [("// return", True), ("return;", False)])
def test_a_comment_does_not_keep_run_all_from_ending(ret: str, moves: bool) -> None:
    first = [f"        {ret}", "        aPara();", "        if (true) throw new Goback();"]
    _, where = INLINE.apply(
        [first, ["        add(1);"]], ["MAIN-PARA", "A-PARA"], ["mainPara", "aPara"], set(), {1}, [[], []]
    )
    assert where == ({1: 0} if moves else {})


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")
def test_a_moved_jump_still_binds_inside_the_body(tmp_path: Path) -> None:
    """javac and the JVM on what `apply` emits: the moved `break` / `continue` leave the body's loop, not the caller's."""
    caller = [
        "        for (int i = 0; i < 3; i++) {",
        "            aPara();",
        "        }",
        "        if (true) throw new Goback();",
    ]
    moved = [
        "        for (int k = 0; k < 9; k++) {",
        "            if (k == 1) continue;",
        "            if (k == 3) break;",
        "            n += 1;",
        "        }",
        "        search1: while (true) {",
        "            break search1;",
        "        }",
    ]
    bodies = [["        mark();"], caller, moved]
    out, where = INLINE.apply(bodies, ["X", "MAIN-PARA", "A-PARA"], ["x", "mainPara", "aPara"], set(), {2}, [[]] * 3)
    assert where == {2: 1}
    src = tmp_path / "Demo.java"
    src.write_text(
        "public class Demo {\n    static int n;\n    static class Goback extends RuntimeException {}\n"
        "    public static void main(String[] args) {\n        try {\n" + "\n".join(out[1]) +
        "\n        } catch (Goback e) {\n            System.out.print(n);\n        }\n    }\n}\n",
        encoding="utf-8",
    )  # fmt: skip
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(tmp_path), str(src)], check=True, capture_output=True)
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path), "Demo"],
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    assert run.stdout == "6"
