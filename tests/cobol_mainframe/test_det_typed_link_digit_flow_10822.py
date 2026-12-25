"""#10822: a LINKed callee leaves the caller's unsigned DISPLAY number typed where every MOVE or STRING it makes into it
is proven to write digits: a constant part of the item, and a sender that holds digits on every path to the MOVE."""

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
    "       01 WS-RIGHT               PIC X(4) JUSTIFIED VALUE SPACES.\n"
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


def _range(first: str, mid: str = "", thru: str = "CHECK-EXIT") -> tuple[str, str]:
    """(the main paragraph, the performed paragraphs): PERFORM a range, then MOVE the number it left to the COMMAREA."""
    body = f"           PERFORM CHECK-IT THRU {thru}\n" + _move("WS-NUM")
    paragraphs = f"       CHECK-IT.\n{first}           CONTINUE.\n       CHECK-MID.\n{mid}           CONTINUE.\n"
    return body, paragraphs + "       CHECK-EXIT.\n           EXIT.\n"


SET = _move("1", "WS-NUM")
LEAVE = "           IF WS-AT = 1\n              GO TO CHECK-EXIT\n           END-IF\n"


@pytest.mark.parametrize(
    "program",
    [
        _range(SET + LEAVE, _move("2", "WS-NUM")),
        _range(SET + "           GO TO CHECK-EXIT.\n", _move("WS-TEXT", "WS-NUM")),  # the skipped write never runs
        _range(SET + "           IF WS-AT = 1\n              GO TO CHECK-MID\n           END-IF\n"),
        _range(SET + "           EVALUATE WS-AT\n           WHEN 1 GO TO CHECK-EXIT\n           END-EVALUATE\n"),
        _range(SET + "           PERFORM UNTIL WS-AT = 1\n" + LEAVE + "           END-PERFORM\n"),
        _range(SET + "           ADD 1 TO WS-AT ON SIZE ERROR GO TO CHECK-EXIT\n           END-ADD\n"),
        (
            "           PERFORM CHECK-IT\n" + _move("WS-NUM"),
            "       CHECK-IT SECTION.\n       CHECK-010.\n" + SET + LEAVE + "           CONTINUE.\n"
            "       CHECK-EXIT.\n           EXIT.\n",
        ),
        (  # the program's own fall-through, past a GOBACK
            SET + "           GO TO LAST-PARA.\n",
            "       LAST-PARA.\n" + _move("WS-NUM") + "           .\n",
        ),
    ],
)
def test_a_forward_go_to_carries_the_digits(tmp_path: Path, program: tuple[str, str]) -> None:
    assert NUM in _numbers(tmp_path, *program)


@pytest.mark.parametrize(
    "program",
    [
        _range(LEAVE + SET, SET),  # one path reaches the target without the digits
        _range("           GO TO CHECK-EXIT.\n", SET),  # the only write is skipped
        _range(SET, LEAVE.replace("CHECK-EXIT", "CHECK-IT")),  # backward
        _range(SET + LEAVE.replace("CHECK-EXIT", "CHECK-IT")),  # the same paragraph
        _range(SET + LEAVE, thru="CHECK-MID"),  # out of the performed range
        _range(SET + "           PERFORM CHECK-MID\n", LEAVE),  # out of the inner range, into the outer
        _range(SET + "           GO TO CHECK-MID CHECK-EXIT DEPENDING ON WS-AT\n"),
        _range(SET + "           ALTER CHECK-MID TO PROCEED TO CHECK-EXIT\n"),
    ],
)
def test_any_other_go_to_keeps_the_bytes(tmp_path: Path, program: tuple[str, str]) -> None:
    assert NUM not in _numbers(tmp_path, *program)


def _string(senders: str, into: str = "COMM-NUM", tail: str = "") -> str:
    return f"           STRING {senders}\n               INTO {into}{tail}\n"


DATE_PARTS = "WS-DATE(1:2) WS-DATE(4:2)\n               DELIMITED BY SIZE"
SIZE = " DELIMITED BY SIZE"


@pytest.mark.parametrize(
    "body",
    [
        FORMAT + _string(DATE_PARTS),
        FORMAT + _string("WS-DATE(7:4)" + SIZE),
        _string("'12' '34'" + SIZE),
        _string("WS-SEEDED" + SIZE),
        _string("'123456'" + SIZE),  # cut at the receiver
        _move("'1234'") + _string("'12'" + SIZE),  # the bytes past the senders are as they were
        _move("'1234'", "WS-TEXT") + _string("'12'" + SIZE, "WS-TEXT") + _move("WS-TEXT"),
        _move("'12'", "COMM-NUM(3:2)") + _string("'12'" + SIZE),
    ],
)  # fmt: skip
def test_a_string_of_digits_keeps_the_number(tmp_path: Path, body: str) -> None:
    assert NUM in _numbers(tmp_path, body)


@pytest.mark.parametrize(
    "body",
    [
        _string("'AB'" + SIZE),
        _string("SPACES" + SIZE),
        _string("'12' WS-TEXT" + SIZE),
        _string("WS-BIN" + SIZE),
        _string("WS-ABS" + SIZE),
        _string("WS-NUM" + SIZE),  # holds no digits yet
        _string("WS-DATE" + SIZE),
        "           IF WS-AT = 1\n" + _move("1", "WS-NUM") + "           END-IF\n" + _string("WS-NUM" + SIZE),
        _move("1", "WS-NUM")
        + "           PERFORM UNTIL WS-AT = 1\n"
        + _string("WS-NUM" + SIZE)
        + _move("WS-TEXT", "WS-NUM")
        + "           END-PERFORM\n",
        _string("'1234' DELIMITED BY SPACE"),
        _string("'1234' DELIMITED BY '3'"),
        _string("'1234'" + SIZE, tail=" WITH POINTER WS-AT"),
        _string("'1234'" + SIZE, tail="\n               ON OVERFLOW CONTINUE\n           END-STRING"),
        _string("'12'" + SIZE, "COMM-NUM(3:2)"),
        _string("'1234'" + SIZE, "WS-RIGHT") + _move("WS-RIGHT"),
        _move("'1234'", "COMM-TEXT") + _string("COMM-TEXT" + SIZE),  # a LINKAGE sender
    ],
)  # fmt: skip
def test_any_other_string_keeps_the_bytes(tmp_path: Path, body: str) -> None:
    assert NUM not in _numbers(tmp_path, body)


def test_one_unproven_string_loses_the_number(tmp_path: Path) -> None:
    assert NUM not in _numbers(tmp_path, _string("'1234'" + SIZE) + _string("WS-TEXT" + SIZE))


def _write(verb: str, options: str) -> str:
    return f"           EXEC CICS {verb} FILE('CUST')\n                {options}\n           END-EXEC\n"


@pytest.mark.parametrize(
    "between",
    [
        _write("WRITE", "FROM(WS-NUM) RIDFLD(WS-NUM) RESP(WS-RESP)"),  # reads them, answers in RESP
        _write("REWRITE", "FROM(WS-NUM)"),
        "           CALL 'CEEDAYS' USING WS-DATE WS-TEXT WS-BIN WS-RESP\n",  # sets only its parameters
    ],
)  # fmt: skip
def test_a_statement_that_leaves_the_sender_keeps_its_digits(tmp_path: Path, between: str) -> None:
    assert NUM in _numbers(tmp_path, _move("1", "WS-NUM") + between + _move("WS-NUM"))


@pytest.mark.parametrize(
    "between",
    [
        _write("WRITE", "FROM(WS-TEXT) RIDFLD(WS-NUM) RBA"),  # the address comes back in RIDFLD
        _write("WRITE", "FROM(WS-TEXT) RIDFLD(WS-SHORT) RESP(WS-NUM)"),
        _write("READ", "INTO(WS-NUM) RIDFLD(WS-SHORT)"),
        "           EXEC CICS WRITEQ TS QUEUE('Q') FROM(WS-NUM) END-EXEC\n",  # not a file write: as before
        "           CALL 'CEEDAYS' USING WS-DATE WS-TEXT WS-NUM WS-RESP\n",
    ],
)  # fmt: skip
def test_a_statement_that_may_set_the_sender_loses_its_digits(tmp_path: Path, between: str) -> None:
    assert NUM not in _numbers(tmp_path, _move("1", "WS-NUM") + between + _move("WS-NUM"))


def test_a_binary_receiver_does_not_unprove_the_display_one(tmp_path: Path) -> None:
    assert NUM in _numbers(tmp_path, _move("WS-SEEDED", "COMM-NUM WS-BIN"))
    assert NUM not in _numbers(tmp_path, _move("WS-TEXT", "COMM-NUM WS-BIN"))
