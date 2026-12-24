"""#10822: a LINKed callee leaves the caller's unsigned DISPLAY number typed where every MOVE it makes into it is
proven to write digits: a constant part of the item, and a sender that holds digits on every path to the MOVE."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import link_readonly

pytest.importorskip("tree_sitter_language_pack")

RECORDS = (
    "       01 WS-NUM                 PIC 9(4).\n"
    "       01 WS-BIN                 PIC 9(4) BINARY.\n"
    "       01 WS-TEXT                PIC X(4) VALUE SPACES.\n"
    "       01 WS-SHORT               PIC X(2).\n"
    "       01 WS-SEEDED              PIC 9(4) VALUE 1234.\n"
    "       01 WS-VIEW-OF             PIC X(4).\n"
    "       01 WS-VIEW REDEFINES WS-VIEW-OF PIC 9(4).\n"
    "       01 WS-DATE                PIC X(10).\n"
    "       01 WS-ABS                 PIC S9(15) COMP-3.\n"
    "       01 WS-AT                  PIC 9.\n"
    "       01 WS-RESP                PIC S9(8) COMP.\n"
)
AREA = "          05 COMM-NUM              PIC 9(4).\n          05 COMM-TEXT             PIC X(4).\n"
NUM = (0, 4)
FORMAT = (
    "           EXEC CICS FORMATTIME ABSTIME(WS-ABS) DDMMYYYY(WS-DATE)\n                DATESEP\n           END-EXEC.\n"
)


def _numbers(tmp_path: Path, body: str, paragraphs: str = "") -> list[tuple[int, int]]:
    source = (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. CALLEE.\n       DATA DIVISION.\n"
        f"       WORKING-STORAGE SECTION.\n{RECORDS}"
        f"       LINKAGE SECTION.\n       01 DFHCOMMAREA.\n{AREA}"
        "       PROCEDURE DIVISION USING DFHCOMMAREA.\n       MAIN-PARA.\n"
        f"{body}"
        "           EXEC CICS RETURN END-EXEC.\n"
        f"{paragraphs}"
    )
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    return link_readonly.commarea_numbers("CALLEE", tmp_path / "CALLER.cbl", [])


def _move(sender: str, receiver: str = "COMM-NUM") -> str:
    return f"           MOVE {sender} TO {receiver}\n"  # no period: it may stand inside an IF


@pytest.mark.parametrize(
    "body",
    [
        _move("'12'", "COMM-NUM(3:2)"),
        _move("ZERO", "COMM-NUM(1:2)"),
        _move("WS-SEEDED"),
        _move("WS-BIN"),
        _move("12", "WS-NUM") + _move("WS-NUM"),
        _move("'1234'", "WS-TEXT") + _move("WS-TEXT(1:2)", "COMM-NUM(1:2)"),
        _move("'1234'", "WS-VIEW-OF") + _move("WS-VIEW"),
        "           COMPUTE WS-NUM = 1 + 2\n" + _move("WS-NUM"),
        FORMAT + _move("WS-DATE(1:2)", "COMM-NUM(1:2)") + _move("WS-DATE(7:4)"),
        "           IF WS-AT = 1\n" + _move("1", "WS-NUM") + "           ELSE\n" + _move("2", "WS-NUM")
        + "           END-IF.\n" + _move("WS-NUM"),
        _move("1", "WS-NUM") + "           ADD 1 TO WS-AT\n" + _move("WS-NUM"),
        "           ADD 1 TO 2 GIVING WS-NUM\n" + _move("WS-NUM"),
        "           SUBTRACT 1 FROM WS-NUM\n" + _move("WS-NUM"),
    ],
)  # fmt: skip
def test_a_digit_write_keeps_the_number(tmp_path: Path, body: str) -> None:
    assert NUM in _numbers(tmp_path, body)


def test_a_performed_section_sets_the_sender(tmp_path: Path) -> None:
    body = "           PERFORM SET-IT\n" + _move("WS-NUM")
    assert NUM in _numbers(tmp_path, body, "       SET-IT.\n" + _move("7", "WS-NUM") + "           .\n")


@pytest.mark.parametrize(
    "body",
    [
        _move("WS-TEXT"),
        _move("WS-NUM"),
        # SIZE ERROR leaves a target that held no digits as it was
        "           ADD 1 TO 2 GIVING WS-NUM ON SIZE ERROR CONTINUE END-ADD\n" + _move("WS-NUM"),
        "           IF WS-AT = 1\n" + _move("1", "WS-NUM") + "           END-IF.\n" + _move("WS-NUM"),
        _move("1", "WS-NUM") + _move("'AB'", "WS-NUM(1:2)") + _move("WS-NUM"),
        _move("1", "WS-NUM") + "           CALL 'OTHER' USING WS-NUM\n" + _move("WS-NUM"),
        _move("1", "WS-NUM") + "           EXEC SQL SELECT A INTO :WS-NUM FROM T END-EXEC\n" + _move("WS-NUM"),
        _move("1", "WS-NUM") + "           EXEC CICS ASKTIME ABSTIME(WS-NUM) END-EXEC\n" + _move("WS-NUM"),
        _move("1", "WS-NUM")
        + "           PERFORM UNTIL WS-AT = 1\n"
        + _move("WS-NUM")
        + _move("WS-TEXT", "WS-NUM")
        + "           END-PERFORM\n",
        _move("WS-NUM") + _move("1", "WS-NUM"),
        "           EXEC CICS HANDLE CONDITION ERROR(MAIN-PARA)\n           END-EXEC\n" + _move("1", "WS-NUM") + _move("WS-NUM"),
        "           IF WS-AT = 1\n              GO TO MAIN-PARA\n           END-IF\n" + _move("1", "WS-NUM") + _move("WS-NUM"),
        _move("WS-SEEDED", "COMM-NUM(WS-AT:2)"),
        _move("WS-SEEDED", "COMM-NUM(4:2)"),
        _move("1", "WS-SHORT") + _move("WS-SHORT", "COMM-NUM(1:4)"),
        FORMAT + _move("WS-DATE(1:4)"),
        "           EXEC CICS FORMATTIME ABSTIME(WS-ABS) DDMMYYYY(WS-DATE)\n                RESP(WS-RESP)\n"
        "           END-EXEC.\n" + _move("WS-DATE(1:4)"),
        "           SET ADDRESS OF WS-TEXT TO NULL\n" + _move("1", "WS-NUM") + _move("WS-NUM"),
    ],
)  # fmt: skip
def test_an_unproven_write_keeps_the_bytes(tmp_path: Path, body: str) -> None:
    assert NUM not in _numbers(tmp_path, body)


def test_an_unreached_move_proves_nothing(tmp_path: Path) -> None:
    assert NUM not in _numbers(
        tmp_path,
        "           CONTINUE.\n",
        "       NEVER-RUN.\n" + _move("1", "WS-NUM") + _move("WS-NUM") + "           .\n",
    )
