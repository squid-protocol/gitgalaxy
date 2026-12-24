"""#10822: a LINK whose callee only reads its DFHCOMMAREA leaves the caller's numbers in that COMMAREA typed, when the
program name is certain and the callee's source beside the caller proves it. Anything else keeps them bytes."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import link_readonly
from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class CallerService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)
AREA = (
    "          05 COMM-KEY              PIC S9(15) COMP-3.\n"
    "          05 COMM-CODE             PIC S9(8) COMP.\n"
    "          05 COMM-TEXT             PIC X(10).\n"
    "          05 COMM-FLAG             PIC X.\n"
    "             88 COMM-ON            VALUE 'Y'.\n"
)


def _callee(body: str, records: str = "", using: str = "DFHCOMMAREA", name: str = "CALLEE") -> str:
    return (
        f"       IDENTIFICATION DIVISION.\n       PROGRAM-ID. {name}.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-COPY                PIC X(40).\n"
        "       01 WS-NUM                 PIC S9(9) COMP.\n"
        "       LINKAGE SECTION.\n"
        f"       01 DFHCOMMAREA.\n{AREA}{records}"
        f"       PROCEDURE DIVISION USING {using}.\n       MAIN-PARA.\n"
        f"{body}"
        "           EXEC CICS RETURN END-EXEC.\n"
    )


def _reads(tmp_path: Path, source: str) -> bool:
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    return link_readonly.reads_commarea_only("CALLEE", tmp_path / "CALLER.cbl", [])


@pytest.mark.parametrize(
    "body",
    [
        "           MOVE DFHCOMMAREA TO WS-COPY.\n",
        "           MOVE COMM-CODE TO WS-NUM.\n",
        "           DISPLAY COMM-TEXT ' ' COMM-KEY.\n",
        "           IF COMM-ON\n              DISPLAY 'ON'\n           END-IF.\n",
        "           IF COMM-CODE > 0\n              MOVE 1 TO WS-NUM\n           END-IF.\n",
        "           DISPLAY 'DONE'.\n",
    ],
)
def test_a_callee_that_only_reads(tmp_path: Path, body: str) -> None:
    assert _reads(tmp_path, _callee(body))


@pytest.mark.parametrize(
    "body",
    [
        "           MOVE WS-COPY TO DFHCOMMAREA.\n",
        "           MOVE 'X' TO COMM-TEXT(1:1).\n",
        "           MOVE COMM-TEXT TO WS-COPY COMM-TEXT.\n",
        "           SET COMM-ON TO TRUE.\n",
        "           COMPUTE COMM-CODE = WS-NUM + 1.\n",
        "           ADD 1 TO COMM-CODE.\n",
        "           INITIALIZE DFHCOMMAREA.\n",
        "           STRING 'A' DELIMITED BY SIZE INTO COMM-TEXT.\n",
        "           EXEC CICS LINK PROGRAM('OTHER') COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n",
        "           EXEC CICS XCTL PROGRAM('OTHER') COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n",
        "           CALL 'OTHER' USING DFHCOMMAREA.\n",
        "           EXEC CICS ADDRESS COMMAREA(WS-NUM) END-EXEC.\n",
    ],
)
def test_a_callee_that_may_write(tmp_path: Path, body: str) -> None:
    assert not _reads(tmp_path, _callee(body))


def test_a_write_through_a_redefines_view_counts(tmp_path: Path) -> None:
    view = "       01 COMM-VIEW REDEFINES DFHCOMMAREA.\n          05 VIEW-TEXT             PIC X(23).\n"
    assert _reads(tmp_path, _callee("           DISPLAY VIEW-TEXT.\n", view))
    assert not _reads(tmp_path, _callee("           MOVE SPACES TO VIEW-TEXT.\n", view))


def test_a_callee_that_cannot_be_read_proves_nothing(tmp_path: Path) -> None:
    caller = tmp_path / "CALLER.cbl"
    assert not link_readonly.reads_commarea_only("CALLEE", caller, [])  # no source
    assert not _reads(tmp_path, _callee("           DISPLAY 'A'.\n", name="ELSE"))  # another PROGRAM-ID
    assert not _reads(tmp_path, _callee("           COPY NOSUCH.\n"))
    assert not _reads(tmp_path, _callee("           DISPLAY 'A'.\n", using="DFHCOMMAREA WS-OTHER"))
    (tmp_path / "CALLEE.cob").write_text(_callee("           DISPLAY 'A'.\n"), encoding="utf-8")
    assert not _reads(tmp_path, _callee("           DISPLAY 'A'.\n"))  # two sources


def _translate(tmp_path: Path, link: str, callee: str, extra: str = "") -> set[str]:
    src = tmp_path / "CALLER.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. CALLER.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-PGM                 PIC X(8) VALUE 'CALLEE'.\n"
        f"       01 WS-AREA.\n{AREA.replace('COMM-', 'WS-')}"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        f"{extra}"
        "           MOVE 5 TO WS-CODE\n"
        f"           EXEC CICS LINK PROGRAM({link}) COMMAREA(WS-AREA)\n           END-EXEC\n"
        "           ADD 1 TO WS-CODE\n           DISPLAY WS-CODE WS-KEY\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    (tmp_path / "CALLEE.cbl").write_text(callee, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    res = P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")
    assert not res.stats.get("holes")
    return set(res.stats["lift_reasons"])


READER = _callee("           MOVE DFHCOMMAREA TO WS-COPY.\n")
WRITER = _callee("           MOVE 1 TO COMM-CODE.\n")


# WS-KEY is the S9(15) COMP-3 the unpack after a written LINK cannot take back as a number.
@pytest.mark.parametrize("link", ["'CALLEE'", "WS-PGM"])
def test_the_callers_numbers_stay_typed(tmp_path: Path, link: str) -> None:
    assert "WS-KEY" in _translate(tmp_path, link, READER)


def test_a_writing_callee_keeps_them_bytes(tmp_path: Path) -> None:
    assert "WS-KEY" not in _translate(tmp_path, "'CALLEE'", WRITER)


@pytest.mark.parametrize(
    "extra",
    [
        "           MOVE 'OTHER' TO WS-PGM\n",
        "           UNSTRING WS-TEXT DELIMITED BY ' ' INTO WS-PGM\n",
        "           INSPECT WS-PGM REPLACING ALL 'C' BY 'D'\n",
    ],
    ids=["moved", "unstrung", "inspected"],
)
def test_the_program_name_must_be_certain(tmp_path: Path, extra: str) -> None:
    assert "WS-KEY" not in _translate(tmp_path, "WS-PGM", READER, extra)
