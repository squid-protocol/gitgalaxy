"""#10822: a typed item read as text -- MOVE to an alphanumeric item or a group, STRING -- stays typed.

IBM, MOVE: an integer numeric item moved to an alphanumeric receiver sends its digit characters, not its sign."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("tree_sitter_language_pack")

from test_det_typed_le_call_operands_10822 import _program, _translate

ITEMS = [
    "01 N-UNS       PIC 9(6)          VALUE 4211.",
    "01 N-SGN       PIC S9(4)         VALUE -37.",
    "01 N-BIN       PIC S9(8) BINARY  VALUE -5120.",
    "01 N-PCK       PIC 9(5)  COMP-3  VALUE 309.",
    "01 N-GRP       PIC 9(4)          VALUE 815.",
    "01 X-ITEM      PIC X(3)          VALUE 'AB'.",
    "01 OUT-1       PIC X(8).",
    "01 OUT-2       PIC X(3).",
    "01 OUT-3       PIC X(10).",
    "01 OUT-4       PIC X(8).",
    "01 S-OUT       PIC X(30).",
    "01 G-OUT.",
    "   05 G-A      PIC X(2).",
    "   05 G-B      PIC X(4).",
    "01 K-NUM       PIC X(6).",
    "01 N-DATE      PIC 9(8)          VALUE 20260131.",
    "01 D-OUT       PIC X(10)         VALUE ALL '.'.",
    "01 N-REF       PIC 9(6)          VALUE 111111.",
]
BODY = [
    "MOVE N-UNS TO OUT-1",
    "MOVE N-SGN TO OUT-2",
    "MOVE N-BIN TO OUT-3",
    "MOVE N-PCK TO OUT-4",
    "MOVE N-GRP TO G-OUT",
    "MOVE N-UNS TO K-NUM",
    "STRING N-UNS X-ITEM DELIMITED BY SPACE INTO S-OUT",
    "MOVE N-DATE(1:4) TO D-OUT(1:4)",
    "MOVE N-DATE(7:) TO D-OUT(6:2)",
    "MOVE N-DATE(5:2) TO N-REF(3:2)",
    "DISPLAY D-OUT N-REF",
    "DISPLAY '[' OUT-1 '][' OUT-2 '][' OUT-3 '][' OUT-4 ']'",
    "DISPLAY '[' G-OUT '][' K-NUM '][' S-OUT ']'",
    "ADD 1 TO N-UNS N-SGN N-BIN N-PCK N-GRP",
    "DISPLAY N-UNS N-SGN N-BIN N-PCK N-GRP.",
]


NUMBERS = {"N-UNS", "N-SGN", "N-BIN", "N-PCK", "N-GRP", "N-DATE"}


def _src(items: list, body: list) -> str:
    return _program(
        "".join(f"       {i}\n" for i in items),
        "".join(f"           {line.rstrip('.')}\n" for line in body).rstrip("\n") + ".\n",
    )


def test_a_number_read_as_text_stays_typed(tmp_path: Path) -> None:
    reasons = _translate(tmp_path / "t", _src(ITEMS, BODY)).stats["lift_reasons"]
    assert NUMBERS <= set(reasons), reasons


def test_the_typed_port_writes_what_the_byte_port_writes(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    src = _src(ITEMS, BODY)
    want = _java_run("LECALL", src, tmp_path / "p0")
    assert "[004211  ][003]" in want
    assert _java_run("LECALL", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want


def test_a_reader_of_other_bytes_keeps_them(tmp_path: Path) -> None:
    items = [
        "01 A-SGN       PIC S9(4) SIGN LEADING VALUE -1.",
        "01 A-BIN       PIC 9(4) BINARY  VALUE 7.",
        "01 A-SEP       PIC S9(4) SIGN LEADING SEPARATE VALUE -1.",
        "01 S-OUT       PIC X(30).",
        "01 G-OUT.",
        "   05 G-A      PIC X(6).",
    ]
    body = [
        "STRING A-SGN DELIMITED BY SIZE INTO S-OUT",
        "MOVE A-BIN TO G-OUT",
        "MOVE A-SEP TO S-OUT",
    ]
    reasons = _translate(tmp_path / "t", _src(items, body)).stats["lift_reasons"]
    assert not {"A-SGN", "A-BIN", "A-SEP"} & set(reasons), reasons


def test_an_item_past_a_commarea_a_link_may_overrun_keeps_its_bytes(tmp_path: Path) -> None:
    """LINK with a LENGTH longer than the area: the linked program writes the storage that follows it."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. TRN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-BLOCK.
          05 WS-CA       PIC X(10).
          05 WS-AFTER    PIC X     VALUE 'N'.
       01 WS-ALONE       PIC X     VALUE 'N'.
       01 S-OUT          PIC X(30).
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS LINK PROGRAM('CASUB') COMMAREA(WS-CA)
               LENGTH(20) END-EXEC
           STRING WS-AFTER WS-ALONE DELIMITED BY SIZE INTO S-OUT
           EXEC CICS RETURN END-EXEC.
"""
    stub = (
        "package com.example.service;\nimport com.example.cics.CicsTask;\n"
        "public class TrnService {\n    public void runTask(CicsTask task) {}\n}\n"
    )
    (tmp_path / "proj/src/main/java/com/example").mkdir(parents=True)
    (tmp_path / "TRN.cbl").write_text(src, encoding="utf-8")
    res = P.translate(tmp_path / "TRN.cbl", [], stub, "com.example", {}, tmp_path / "proj", typed=True, groups=True,
                      zos_comp5=False, style="structured")  # fmt: skip
    assert not res.stats["holes"], res.stats["holes"]
    reasons = res.stats["lift_reasons"]
    assert "WS-ALONE" in reasons and "WS-AFTER" not in reasons, sorted(reasons)
