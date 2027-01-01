"""Proto `initcalls` (#12841): an INITIALIZE's run of item writes becomes one call, and the runs that must stay in place."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import init_calls as IC
from gitgalaxy.tools.cobol_to_java.det import program as P

ANCHOR = "    /** The PROCEDURE DIVISION: its paragraphs in order (each falls into the next). */"


def _port(*body: str) -> str:
    fields = "".join(f"    private final Field {n} = Field.group(s_A, 0, 1);\n" for n in ("aId", "aNum", "aSeq"))
    return (
        f"public class X {{\n{fields}    private String aText;  // A-TEXT PIC X\n\n{ANCHOR}\n"
        "    private void runAll() {\n    }\n\n    private void mainPara() {\n"
        + "".join(f"        {b}\n" for b in body)
        + "    }\n}\n"
    )


RUN = ['aId.putRaw(" ".getBytes(CS));', "aNum.putRaw(new byte[2]);", 'aText = " ";']


def test_the_run_moves_whole_and_in_order() -> None:
    java, n = IC.apply(_port("// INITIALIZE AREA-1", *RUN, "// GOBACK", "x();"))
    assert n == 1
    assert "        // INITIALIZE AREA-1\n        initializeArea1();\n        // GOBACK\n" in java
    method = java[java.index("private void initializeArea1()") :].split("    }\n", 1)[0]
    assert [x.strip() for x in method.splitlines()[1:]] == RUN


def test_equal_runs_share_a_method_and_different_ones_do_not() -> None:
    head = "// INITIALIZE AREA-1"
    java, n = IC.apply(_port(head, *RUN, head, *RUN, head, *RUN, "aSeq.putRaw(new byte[1]);", "// END"))
    assert n == 3
    assert re.findall(r"^        (initialize\w+)\(\);", java, re.M) == [
        "initializeArea1",
        "initializeArea1",
        "initializeArea12",
    ]
    assert java.count("private void initializeArea1") == 2


def test_a_taken_name_is_not_used_again() -> None:
    port = _port("// INITIALIZE AREA-1", *RUN).replace(ANCHOR, f"    private void initializeArea1() {{ }}\n\n{ANCHOR}")
    java, _ = IC.apply(port)
    assert "        initializeArea12();" in java


@pytest.mark.parametrize(
    "extra",
    [
        "r4.putRaw(new byte[2]);",  # a local
        "Field.group(s_B, base + 4, 2).putRaw(new byte[2]);",  # a parameter, and a storage the class does not declare
        "if (!Cobol.sameBytes(aId, aNum)) throw new Hole();",
        "int k = aId.size();",
        "run(() -> aId.putRaw(new byte[2]));",
    ],
)
def test_a_run_with_anything_else_stays_in_place(extra: str) -> None:
    port = _port("// INITIALIZE AREA-1", *RUN, extra)
    assert IC.apply(port) == (port, 0)


def test_a_short_run_stays_in_place() -> None:
    port = _port("// INITIALIZE AREA-1", *RUN[:2])
    assert IC.apply(port) == (port, 0)


def test_a_jump_after_the_run_stays_in_the_paragraph() -> None:
    java, n = IC.apply(_port("// INITIALIZE AREA-1", *RUN, "return;"))
    assert n == 1
    assert "        initializeArea1();\n        return;\n" in java


@pytest.mark.parametrize(
    "cobol, name",
    [
        ("WS-REC(WS-I)", "initializeWsRec"),
        ("WS-A OF WS-B REPLACING NUMERIC DATA BY 5", "initializeWsA"),
        ("WS-A, WS-B.", "initializeWsAAndWsB"),
        ("WS-A WS-B WS-C", "initializeWsAAndOthers"),
    ],
)
def test_names(cobol: str, name: str) -> None:
    assert IC._method_name(IC._targets(cobol)) == name


SOURCE = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. INI.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 AREA-1.
          05 A-ID PIC X(6).
          05 FILLER PIC X(3) VALUE 'KEP'.
          05 A-NUM PIC 9(4).
          05 A-BIN PIC S9(4) COMP.
          05 A-PAK PIC S9(5) COMP-3.
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE 'AB' TO A-ID.
           INITIALIZE AREA-1.
           DISPLAY AREA-1.
           GOBACK.
"""


def _translate(tmp_path: Path, style: str) -> str:
    (tmp_path / "INI.cbl").write_text(SOURCE, encoding="utf-8")
    (tmp_path / "project").mkdir()
    return P.translate(tmp_path / "INI.cbl", [], "public class IniService {\n}\n", "com.x", None,
                       tmp_path / "project", style=style, typed=True, groups=True).java  # fmt: skip


def test_switch_on_the_translator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for d in ("off", "on", "dispatch"):
        (tmp_path / d).mkdir()
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-initcalls")
    off = _translate(tmp_path / "off", "structured")
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "initcalls")
    on = _translate(tmp_path / "on", "structured")
    assert "initializeArea1" not in off
    assert "        // INITIALIZE AREA-1\n        initializeArea1();\n" in on
    run = off[off.index("// INITIALIZE AREA-1") :].split("\n", 1)[1].split("        // DISPLAY", 1)[0]
    assert f"    private void initializeArea1() {{\n{run}    }}\n" in on
    assert "initializeArea1" not in _translate(tmp_path / "dispatch", "dispatch")
