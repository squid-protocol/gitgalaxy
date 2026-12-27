"""#10822: a LINK leaves the caller's numbers typed where the callee never writes them in its DFHCOMMAREA (all of them
when it only reads it), when the program name is certain and the callee's source beside the caller proves it.
Anything else keeps them bytes."""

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
WRITER = _callee("           MOVE 1 TO COMM-KEY.\n")
OTHER_WRITER = _callee("           MOVE 1 TO COMM-CODE.\n           MOVE 'A' TO COMM-TEXT.\n")


# WS-KEY is the S9(15) COMP-3 the unpack after a written LINK cannot take back as a number.
@pytest.mark.parametrize("link", ["'CALLEE'", "WS-PGM"])
def test_the_callers_numbers_stay_typed(tmp_path: Path, link: str) -> None:
    assert "WS-KEY" in _translate(tmp_path, link, READER)


def test_a_writing_callee_keeps_them_bytes(tmp_path: Path) -> None:
    assert "WS-KEY" not in _translate(tmp_path, "'CALLEE'", WRITER)


def test_a_number_the_callee_never_writes_stays_typed(tmp_path: Path) -> None:
    assert "WS-KEY" in _translate(tmp_path, "'CALLEE'", OTHER_WRITER)


@pytest.mark.parametrize(
    "callee",
    [
        _callee("           MOVE SPACES TO DFHCOMMAREA.\n"),
        _callee("           EXEC CICS ASKTIME ABSTIME(COMM-KEY) END-EXEC.\n"),
        _callee("           CALL 'OTHER' USING COMM-CODE.\n"),
    ],
    ids=["group", "cics", "call"],
)
def test_a_write_that_reaches_it_keeps_it_bytes(tmp_path: Path, callee: str) -> None:
    assert "WS-KEY" not in _translate(tmp_path, "'CALLEE'", callee)


# offsets in AREA: COMM-KEY 0-8 (S9(15) COMP-3), COMM-CODE 8-12, COMM-TEXT 12-22, COMM-FLAG 22-23
KEY, CODE, TEXT, FLAG = (0, 8), (8, 12), (12, 22), (22, 23)
TABLE = "          05 COMM-ROW OCCURS 3.\n             10 COMM-CELL          PIC X(2).\n"


def _writes(tmp_path: Path, body: str, records: str = "") -> list[tuple[int, int]] | None:
    (tmp_path / "CALLEE.cbl").write_text(_callee(body, records), encoding="utf-8")
    return link_readonly.commarea_writes("CALLEE", tmp_path / "CALLER.cbl", [])


@pytest.mark.parametrize(
    ("body", "ranges"),
    [
        ("           MOVE COMM-KEY TO WS-NUM.\n", []),
        ("           MOVE COMM-KEY IN DFHCOMMAREA TO WS-NUM.\n", []),
        ("           MOVE WS-NUM TO COMM-CODE IN DFHCOMMAREA.\n", [CODE]),
        ("           MOVE ZERO TO COMM-CODE COMM-TEXT.\n", [CODE, TEXT]),
        ("           MOVE 'AB' TO COMM-TEXT(2:2).\n", [TEXT]),
        ("           ADD 1 TO COMM-CODE.\n", [CODE]),
        ("           COMPUTE COMM-CODE = COMM-KEY + 1.\n", [CODE]),
        ("           INITIALIZE COMM-TEXT.\n", [TEXT]),
        ("           STRING 'A' DELIMITED BY SIZE INTO COMM-TEXT.\n", [TEXT]),
        ("           SET COMM-ON TO TRUE.\n", [FLAG]),
        ("           PERFORM UNTIL COMM-CODE > 0\n              CONTINUE\n           END-PERFORM.\n", []),
        ("           EXEC SQL INSERT INTO T VALUES (:COMM-KEY) END-EXEC.\n", []),
        ("           EXEC SQL UPDATE T SET A = :COMM-CODE WHERE K = :COMM-KEY END-EXEC.\n", []),
        ("           EXEC SQL SELECT A INTO :COMM-CODE FROM T WHERE K = :COMM-KEY END-EXEC.\n", [CODE]),
        ("           EXEC SQL FETCH C INTO :COMM-TEXT, :COMM-CODE END-EXEC.\n", [CODE, TEXT]),
        ("           EXEC CICS ASKTIME ABSTIME(COMM-CODE) END-EXEC.\n", [(8, link_readonly.END)]),
    ],
)
def test_the_bytes_a_callee_may_write(tmp_path: Path, body: str, ranges: list[tuple[int, int]]) -> None:
    assert _writes(tmp_path, body) == ranges


@pytest.mark.parametrize(
    "statement",
    [
        "EXEC CICS PUT CONTAINER('C') FROM(DFHCOMMAREA)\n               CHANNEL('H') END-EXEC",
        "EXEC CICS WRITE FILE('F') FROM(COMM-TEXT)\n               RIDFLD(WS-NUM) END-EXEC",
        "EXEC CICS WRITEQ TS QUEUE('Q') FROM(COMM-CODE) END-EXEC",
        "STRING COMM-TEXT COMM-CODE DELIMITED BY SIZE\n               INTO WS-COPY",
        "UNSTRING COMM-TEXT DELIMITED BY ','\n               INTO WS-COPY",
        "ADD COMM-CODE 1 GIVING WS-NUM",
        "SUBTRACT COMM-CODE FROM WS-NUM GIVING WS-NUM",
        "MULTIPLY COMM-CODE BY 2 GIVING WS-NUM",
        "DIVIDE COMM-CODE BY 2 GIVING WS-NUM",
        "ADD COMM-CODE TO WS-NUM",
        "SUBTRACT COMM-CODE FROM WS-NUM",
        "MULTIPLY COMM-CODE BY WS-NUM",
        "DIVIDE COMM-CODE INTO WS-NUM",
    ],
)
def test_a_sender_operand_is_a_read(tmp_path: Path, statement: str) -> None:
    assert _writes(tmp_path, f"           {statement}.\n") == []


@pytest.mark.parametrize(
    ("statement", "ranges"),
    [
        ("EXEC CICS WRITE FILE('F') FROM(COMM-TEXT)\n               RIDFLD(COMM-CODE) END-EXEC",
         [(8, link_readonly.END), (12, link_readonly.END)]),
        ("EXEC CICS RECEIVE INTO(COMM-TEXT) END-EXEC", [(12, link_readonly.END)]),
        ("EXEC CICS GET CONTAINER('C') INTO(COMM-CODE) END-EXEC", [(8, link_readonly.END)]),
        ("STRING WS-COPY DELIMITED BY SIZE\n               INTO COMM-TEXT WITH POINTER COMM-CODE", [CODE, TEXT]),
        ("UNSTRING WS-COPY INTO COMM-TEXT", [TEXT]),
        ("ADD 1 WS-NUM GIVING COMM-CODE", [CODE]),
        ("DIVIDE WS-NUM BY 2 GIVING WS-NUM REMAINDER COMM-CODE", [CODE]),
        ("SUBTRACT 1 FROM COMM-CODE", [CODE]),
        ("ADD WS-NUM TO COMM-CODE", [CODE]),
        ("MULTIPLY WS-NUM BY COMM-CODE", [CODE]),
        ("DIVIDE WS-NUM INTO COMM-CODE", [CODE]),
    ],
)  # fmt: skip
def test_a_receiver_operand_is_a_write(tmp_path: Path, statement: str, ranges: list[tuple[int, int]]) -> None:
    assert _writes(tmp_path, f"           {statement}.\n") == ranges


@pytest.mark.parametrize(
    "when",
    ["TRUE\n             WHEN COMM-TEXT(1:2) = 'AB'", "COMM-TEXT\n             WHEN 'A' THRU 'B'"],
)
def test_a_when_condition_is_a_read(tmp_path: Path, when: str) -> None:
    body = f"           EVALUATE {when}\n               DISPLAY 'A'\n           END-EVALUATE.\n"
    assert _writes(tmp_path, body) == []


@pytest.mark.parametrize(("qualifier", "written"), [("", True), (" OF DFHCOMMAREA", True), (" OF WS-SAME", False)])
def test_a_name_another_record_also_has(tmp_path: Path, qualifier: str, written: bool) -> None:
    same = "       01 WS-SAME.\n          05 COMM-TEXT            PIC X(2).\n"
    source = _callee(f"           MOVE SPACES TO COMM-TEXT{qualifier}.\n")
    source = source.replace("       LINKAGE SECTION.\n", same + "       LINKAGE SECTION.\n")
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    assert link_readonly.commarea_writes("CALLEE", tmp_path / "CALLER.cbl", []) == ([TEXT] if written else [])


def test_a_table_element_stands_for_the_whole_table(tmp_path: Path) -> None:
    assert _writes(tmp_path, "           MOVE 'AB' TO COMM-CELL(2).\n", TABLE) == [(23, 29)]


@pytest.mark.parametrize(
    "body",
    [
        "           CALL 'OTHER' USING COMM-CODE.\n",
        "           COPY NOSUCH.\n",
        "           EXEC CICS LINK PROGRAM('NOSUCH') COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n",
    ],
    ids=["call", "hole", "linked-without-source"],
)
def test_an_unjudged_write_proves_nothing(tmp_path: Path, body: str) -> None:
    got = _writes(tmp_path, body)
    assert got is None or got == [(0, link_readonly.END)]


@pytest.mark.parametrize(
    ("link", "inner", "ranges"),
    [
        ("'INNER'", "           DISPLAY COMM-TEXT.\n", []),
        ("'INNER'", "           MOVE 1 TO COMM-CODE.\n", [CODE]),
        ("WS-INNER", "           MOVE 1 TO COMM-CODE.\n", [CODE]),
        ("'INNER'", "           EXEC CICS LINK PROGRAM('CALLEE') COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n", []),
    ],
    ids=["reads", "writes", "named-by-value", "cycle"],
)
def test_a_link_passing_the_area_on(tmp_path: Path, link: str, inner: str, ranges: list[tuple[int, int]]) -> None:
    source = _callee(f"           EXEC CICS LINK PROGRAM({link}) COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n")
    source = source.replace("       LINKAGE", "       01 WS-INNER PIC X(8) VALUE 'INNER'.\n       LINKAGE")
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    (tmp_path / "INNER.cbl").write_text(_callee(inner, name="INNER"), encoding="utf-8")
    assert link_readonly.commarea_writes("CALLEE", tmp_path / "CALLER.cbl", []) == ranges


def test_a_passed_on_program_name_must_be_certain(tmp_path: Path) -> None:
    body = (
        "           MOVE 'OTHER' TO WS-INNER.\n"
        "           EXEC CICS LINK PROGRAM(WS-INNER) COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n"
    )
    source = _callee(body).replace("       LINKAGE", "       01 WS-INNER PIC X(8) VALUE 'INNER'.\n       LINKAGE")
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    (tmp_path / "INNER.cbl").write_text(_callee("           DISPLAY 'A'.\n", name="INNER"), encoding="utf-8")
    assert link_readonly.commarea_writes("CALLEE", tmp_path / "CALLER.cbl", []) == [(0, link_readonly.END)]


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


HEADER = (
    "       01 WS-HEADER.\n"
    "          03 WS-ID                PIC X(4).\n"
    "          03 WS-PTR               USAGE IS POINTER.\n"
)
TAKE = "           SET WS-PTR TO ADDRESS OF DFHCOMMAREA.\n"


def _addressed(body: str, records: str = HEADER) -> str:
    return _callee(body).replace("       01 WS-COPY ", records + "       01 WS-COPY ", 1)


@pytest.mark.parametrize(
    "body",
    [
        TAKE,
        "           INITIALIZE WS-HEADER.\n" + TAKE,
        "           INITIALIZE WS-PTR WS-NUM.\n" + TAKE + "           MOVE WS-ID TO WS-COPY.\n",
        TAKE + "           EXEC SQL SELECT ADDRESS INTO :WS-COPY FROM T END-EXEC.\n",
        "           EXEC SQL INSERT INTO T (ADDRESS) VALUES (:COMM-TEXT) END-EXEC.\n",
    ],
)
def test_an_address_nothing_reads_back(tmp_path: Path, body: str) -> None:
    assert _reads(tmp_path, _addressed(body))


@pytest.mark.parametrize(
    "body",
    [
        TAKE + "           MOVE WS-HEADER TO WS-COPY.\n",
        TAKE + "           IF WS-PTR = NULL\n              DISPLAY 'N'\n           END-IF.\n",
        TAKE + "           DISPLAY WS-HEADER.\n",
        TAKE + "           SET ADDRESS OF DFHCOMMAREA TO WS-PTR.\n",
        TAKE + "           EXEC CICS WRITEQ TS QUEUE('Q') FROM(WS-HEADER) END-EXEC.\n",
        TAKE + "           CALL 'OTHER' USING WS-HEADER.\n",
        TAKE + "           INITIALIZE WS-ID REPLACING ALPHANUMERIC BY WS-HEADER.\n",
        "           SET WS-PTR TO ADDRESS OF COMM-TEXT.\n",
        "           SET WS-PTR TO ADDRESS OF DFHCOMMAREA WS-NUM.\n",
    ],
)
def test_an_address_that_may_be_used_refuses(tmp_path: Path, body: str) -> None:
    assert not _reads(tmp_path, _addressed(body))


@pytest.mark.parametrize(
    "records",
    [
        HEADER + "       01 WS-VIEW REDEFINES WS-HEADER PIC X(8).\n",
        HEADER + "          03 WS-BYTES REDEFINES WS-PTR  PIC X(4).\n",
        HEADER.replace("01 WS-HEADER.", "01 WS-HEADER EXTERNAL."),
        HEADER + "       01 WS-OTHER.\n          03 WS-PTR               PIC X.\n",
    ],
)
def test_an_address_kept_where_it_can_be_seen_refuses(tmp_path: Path, records: str) -> None:
    assert not _reads(tmp_path, _addressed(TAKE, records))


def test_a_write_beside_a_dropped_address_still_counts(tmp_path: Path) -> None:
    (tmp_path / "CALLEE.cbl").write_text(_addressed(TAKE + "           MOVE 'A' TO COMM-TEXT.\n"), encoding="utf-8")
    assert link_readonly.commarea_writes("CALLEE", tmp_path / "CALLER.cbl", []) == [(12, 22)]


# #10822: a write that can only leave a number of the item's own shape. COMM-NUM and COMM-ALT follow AREA (23-25, 25-29).
NUMBERS = "          05 COMM-NUM              PIC 9(2).\n          05 COMM-ALT              PIC 9(4).\n"
NUM, ALT = (23, 25), (25, 29)


def _numbers(
    tmp_path: Path, body: str, records: str = NUMBERS, storage: str = "", kind: str = "DISPLAY"
) -> list[tuple[int, int]]:
    source = _callee(body, records).replace("       01 WS-COPY ", storage + "       01 WS-COPY ", 1)
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    return link_readonly.commarea_numbers("CALLEE", tmp_path / "CALLER.cbl", [], kind)


CONSTANT = "       77 WS-CONST               PIC 9(4) VALUE 1234.\n"


@pytest.mark.parametrize(
    "sender", ["'00'", "7", "12345", "'7'", "ZERO", "ZEROS", "ZEROES", "WS-CONST"], ids=lambda s: s
)
def test_digits_moved_leave_a_number(tmp_path: Path, sender: str) -> None:
    assert _numbers(tmp_path, f"           MOVE {sender} TO COMM-NUM.\n", storage=CONSTANT) == [NUM]


@pytest.mark.parametrize(
    "body",
    [
        "           ADD 1 TO COMM-NUM.\n",
        "           ADD 1 TO WS-CONST GIVING COMM-NUM.\n",
        "           SUBTRACT 1 FROM COMM-NUM.\n",
        "           MULTIPLY WS-CONST BY 2 GIVING COMM-NUM ROUNDED.\n",
        "           DIVIDE WS-CONST BY 7 GIVING WS-CONST REMAINDER COMM-NUM.\n",
        "           COMPUTE COMM-NUM = 1 - 2.\n",
        "           ADD 1 TO COMM-NUM ON SIZE ERROR DISPLAY 'X' END-ADD.\n",
    ],
    ids=["add", "giving", "subtract", "multiply", "remainder", "compute", "size-error"],
)
def test_arithmetic_stores_a_number(tmp_path: Path, body: str) -> None:
    assert NUM in _numbers(tmp_path, body, storage=CONSTANT)


def test_every_receiver_of_a_giving(tmp_path: Path) -> None:
    assert _numbers(tmp_path, "           ADD 1 TO 2 GIVING COMM-NUM COMM-ALT.\n") == [NUM, ALT]


def test_every_target_of_several_writes(tmp_path: Path) -> None:
    body = "           MOVE '01' TO COMM-NUM COMM-ALT.\n           MOVE 2 TO COMM-NUM.\n"
    assert _numbers(tmp_path, body) == [NUM, ALT]


@pytest.mark.parametrize(
    "body",
    [
        "           MOVE SPACES TO COMM-NUM.\n",
        "           MOVE LOW-VALUES TO COMM-NUM.\n",
        "           MOVE 'AB' TO COMM-NUM.\n",
        "           MOVE -1 TO COMM-NUM.\n",
        "           MOVE 1.5 TO COMM-NUM.\n",
        "           MOVE COMM-ALT TO COMM-NUM.\n",
        "           INITIALIZE COMM-NUM.\n",
        "           EXEC SQL SELECT A INTO :COMM-NUM FROM T END-EXEC.\n",
        "           EXEC CICS ASKTIME ABSTIME(COMM-NUM) END-EXEC.\n",
        "           MOVE 1 TO COMM-NUM.\n           MOVE SPACES TO DFHCOMMAREA.\n",
        "           MOVE 1 TO COMM-NUM.\n           MOVE 'A' TO COMM-NUM.\n",
    ],
)
def test_any_other_write_is_not_a_number(tmp_path: Path, body: str) -> None:
    assert NUM not in _numbers(tmp_path, body)


@pytest.mark.parametrize(
    "picture",
    [
        "PIC S9(2)",
        "PIC 9V9",
        "PIC 9(2) COMP",
        "PIC 9(2) COMP-3",
        "PIC X(2)",
        "PIC Z9",
        "PIC 9(2) OCCURS 2",
        "PIC 9(2) BLANK WHEN ZERO",
    ],
)
def test_only_an_unsigned_integer_receiver(tmp_path: Path, picture: str) -> None:
    records = f"          05 COMM-NUM              {picture}.\n"
    body = "           MOVE 1 TO COMM-NUM(1).\n" if "OCCURS" in picture else "           MOVE 1 TO COMM-NUM.\n"
    assert _numbers(tmp_path, body, records) == []
    assert _numbers(tmp_path, body.replace("MOVE 1 TO", "ADD 1 TO"), records) == []


@pytest.mark.parametrize(
    "extra",
    [
        "           MOVE 'AB' TO WS-CONST.\n",
        "           CALL 'OTHER' USING WS-CONST.\n",
        "           EXEC CICS ASKTIME ABSTIME(WS-CONST) END-EXEC.\n",
        "           EXEC SQL SELECT A INTO :WS-CONST FROM T END-EXEC.\n",
    ],
    ids=["moved", "called", "cics", "sql"],
)
def test_a_constant_that_may_change_is_none(tmp_path: Path, extra: str) -> None:
    body = extra + "           MOVE WS-CONST TO COMM-NUM.\n"
    assert _numbers(tmp_path, body, storage=CONSTANT) == []


@pytest.mark.parametrize(
    "storage",
    [
        "       01 WS-CONST               PIC 9(4).\n",
        "       01 WS-CONST               PIC X(4) VALUE '1234'.\n",
        "       01 WS-CONST               PIC 9(4) VALUE SPACES.\n",
        "       01 WS-CONST               PIC 9(4) BLANK WHEN ZERO VALUE 0.\n",
    ],
    ids=["no-value", "text", "spaces", "blank-when-zero"],
)
def test_an_item_that_is_no_constant(tmp_path: Path, storage: str) -> None:
    assert _numbers(tmp_path, "           MOVE WS-CONST TO COMM-NUM.\n", storage=storage) == []


@pytest.mark.parametrize(
    "storage",
    [
        CONSTANT + "       01 WS-VIEW REDEFINES WS-CONST PIC X(4).\n",
        "       01 WS-GROUP.\n          05 WS-CONST            PIC 9(4) VALUE 1.\n",
    ],
    ids=["redefined", "grouped"],
)
def test_digit_flow_proves_an_unwritten_item(tmp_path: Path, storage: str) -> None:
    assert _numbers(tmp_path, "           MOVE WS-CONST TO COMM-NUM.\n", storage=storage) == [NUM]


def test_digit_flow_proves_a_counted_item(tmp_path: Path) -> None:
    body = "           ADD 1 TO WS-CONST.\n           MOVE WS-CONST TO COMM-NUM.\n"
    assert _numbers(tmp_path, body, storage=CONSTANT) == [NUM]


@pytest.mark.parametrize(("inner", "numbers"), [("MOVE 1", [NUM]), ("MOVE SPACES", [])])
def test_a_passed_on_write_keeps_its_kind(tmp_path: Path, inner: str, numbers: list[tuple[int, int]]) -> None:
    body = "           EXEC CICS LINK PROGRAM('INNER') COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n"
    (tmp_path / "INNER.cbl").write_text(
        _callee(f"           {inner} TO COMM-NUM.\n", NUMBERS, name="INNER"), encoding="utf-8"
    )
    assert _numbers(tmp_path, body) == numbers


@pytest.mark.parametrize(
    ("write", "picture", "typed"),
    [
        ("MOVE '01' TO COMM-CODE", "PIC 9(4)", True),
        ("MOVE 'AB' TO COMM-CODE", "PIC 9(4)", False),
        ("MOVE '01' TO COMM-CODE", "PIC 9(6)", False),  # the caller's item is longer than what is written
        ("MOVE ZERO TO COMM-CODE", "PIC 9(4) BLANK WHEN ZERO", False),  # its zero is spaces, not the digits written
    ],
    ids=["number", "text", "other-shape", "blank-when-zero"],
)
def test_the_caller_keeps_a_written_number_typed(tmp_path: Path, write: str, picture: str, typed: bool) -> None:
    src = tmp_path / "CALLER.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. CALLER.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"       01 WS-AREA.\n          05 WS-CODE             {picture}.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           MOVE 5 TO WS-CODE\n"
        "           EXEC CICS LINK PROGRAM('CALLEE') COMMAREA(WS-AREA)\n           END-EXEC\n"
        "           ADD 1 TO WS-CODE\n           DISPLAY WS-CODE\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    callee = _callee(f"           {write}.\n").replace(AREA, "          05 COMM-CODE             PIC 9(4).\n")
    (tmp_path / "CALLEE.cbl").write_text(callee, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    res = P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")
    assert not res.stats.get("holes")
    assert ("WS-CODE" in res.stats.get("lift_reasons", {})) is typed


# #10822: a signed counter every statement leaves a number in (health-apis HCIMDB01 counts into a packed COMMAREA item).
COUNTER = "       01 WS-LENGTHS.\n          03 WS-COUNTER            PIC S9(4) VALUE +0.\n"
PACKED = "          05 COMM-NUM              PIC 9(2) COMP-3.\n"  # 2 bytes at 23
SEND = "           MOVE WS-COUNTER TO COMM-NUM.\n"


@pytest.mark.parametrize(("records", "kind"), [(NUMBERS, "DISPLAY"), (PACKED, "PACKED2")], ids=["display", "packed"])
@pytest.mark.parametrize(
    "body",
    [
        "",
        "           ADD 1 TO WS-COUNTER.\n",
        "           MOVE -1 TO WS-COUNTER.\n",
        "           COMPUTE WS-COUNTER = WS-COUNTER - 7.\n",
        "           MOVE ZERO TO WS-COUNTER.\n",
        "           INITIALIZE WS-LENGTHS.\n",
    ],
    ids=["value", "add", "negative", "compute", "zero", "initialize-group"],
)
def test_a_counter_that_always_holds_a_number(tmp_path: Path, records: str, kind: str, body: str) -> None:
    assert NUM in _numbers(tmp_path, body + SEND, records, COUNTER, kind)


@pytest.mark.parametrize(
    "body",
    [
        "           MOVE WS-COPY TO WS-COUNTER.\n",
        "           MOVE SPACES TO WS-LENGTHS.\n",
        "           MOVE DFHCOMMAREA TO WS-LENGTHS.\n",
        "           CALL 'OTHER' USING WS-COUNTER.\n",
        "           CALL 'OTHER' USING WS-LENGTHS.\n",
        "           EXEC SQL SELECT A INTO :WS-COUNTER FROM T END-EXEC.\n",
        "           EXEC CICS ASKTIME ABSTIME(WS-COUNTER) END-EXEC.\n",
        "           ACCEPT WS-COUNTER.\n",
    ],
    ids=["text", "group-spaces", "group-move", "called", "group-called", "sql", "cics", "accept"],
)
def test_a_counter_that_may_hold_anything(tmp_path: Path, body: str) -> None:
    assert _numbers(tmp_path, body + SEND, PACKED, COUNTER, "PACKED2") == []


@pytest.mark.parametrize(
    "storage",
    [
        COUNTER.replace(" VALUE +0", ""),
        COUNTER + "       01 WS-VIEW REDEFINES WS-LENGTHS PIC X(4).\n",
        COUNTER + "          03 WS-VIEW REDEFINES WS-COUNTER PIC X(4).\n",
    ],
    ids=["no-value", "group-redefined", "redefined"],
)
def test_an_unproven_counter(tmp_path: Path, storage: str) -> None:
    assert _numbers(tmp_path, SEND, PACKED, storage, "PACKED2") == []


@pytest.mark.parametrize("kind", ["DISPLAY", "PACKED3"])
def test_a_packed_number_is_of_its_own_kind(tmp_path: Path, kind: str) -> None:
    assert _numbers(tmp_path, "           MOVE 1 TO COMM-NUM.\n", PACKED, kind=kind) == []


@pytest.mark.parametrize(
    ("caller", "callee", "typed"),
    [
        ("PIC 9(2) COMP-3", "PIC 9(2) COMP-3", True),
        ("PIC 9(2) COMP-3", "PIC 9(2)", False),  # the same two bytes, but digits are no packed number
        ("PIC 9(2)", "PIC 9(2) COMP-3", False),
        ("PIC 9(2) COMP-3", "PIC 9(3) COMP-3", False),
        ("PIC S9(3) COMP-3", "PIC 9(2) COMP-3", False),
    ],
    ids=["same", "display-written", "packed-written", "more-digits", "signed-caller"],
)
def test_the_caller_keeps_a_written_packed_number_typed(tmp_path: Path, caller: str, callee: str, typed: bool) -> None:
    src = tmp_path / "CALLER.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. CALLER.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"       01 WS-AREA.\n          05 WS-CODE             {caller}.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           MOVE 5 TO WS-CODE\n"
        "           EXEC CICS LINK PROGRAM('CALLEE') COMMAREA(WS-AREA)\n           END-EXEC\n"
        "           ADD 1 TO WS-CODE\n           DISPLAY WS-CODE\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    source = _callee("           MOVE 1 TO COMM-CODE.\n").replace(
        AREA, f"          05 COMM-CODE             {callee}.\n"
    )
    (tmp_path / "CALLEE.cbl").write_text(source, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    res = P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")
    assert not res.stats.get("holes")
    assert ("WS-CODE" in res.stats.get("lift_reasons", {})) is typed


# #10822: OCCURS DEPENDING ON. AREA ends at 23: COMM-CNT 23-25, the table from 25; only what is ahead of it is fixed.
ODO = (
    "          05 COMM-CNT              PIC 9(2).\n"
    "          05 COMM-ROW OCCURS 0 TO 5 DEPENDING ON COMM-CNT.\n"
    "             10 COMM-CELL          PIC X(2).\n"
    "          05 COMM-AFTER            PIC 9(2).\n"
)
PAST = (25, link_readonly.END)


@pytest.mark.parametrize(
    ("body", "ranges"),
    [
        ("MOVE 'A' TO COMM-TEXT", [TEXT]),
        ("MOVE 1 TO COMM-CNT", [(23, 25)]),
        ("MOVE 'AB' TO COMM-CELL(2)", [PAST]),
        ("MOVE 1 TO COMM-AFTER", [PAST]),
        ("MOVE SPACES TO DFHCOMMAREA", [(0, link_readonly.END)]),
    ],
    ids=["ahead", "count", "in-table", "after-table", "whole"],
)
def test_writes_beside_a_variable_table(tmp_path: Path, body: str, ranges: list[tuple[int, int]]) -> None:
    assert _writes(tmp_path, f"           {body}.\n", ODO) == ranges


def test_a_table_without_a_name_still_moves_what_follows(tmp_path: Path) -> None:
    records = ODO.replace("COMM-ROW OCCURS", "FILLER OCCURS")
    assert _writes(tmp_path, "           MOVE 1 TO COMM-AFTER.\n", records) == [PAST]


def test_only_a_number_ahead_of_the_table_is_a_number(tmp_path: Path) -> None:
    body = "           MOVE 1 TO COMM-CNT.\n           MOVE 1 TO COMM-AFTER.\n"
    assert _numbers(tmp_path, body, ODO) == [(23, 25)]


def test_a_passed_on_write_past_the_table_stays_open_ended(tmp_path: Path) -> None:
    body = "           EXEC CICS LINK PROGRAM('INNER') COMMAREA(DFHCOMMAREA)\n           END-EXEC.\n"
    inner = _callee("           MOVE 'AB' TO COMM-CELL(1).\n           MOVE 1 TO COMM-CNT.\n", ODO, name="INNER")
    (tmp_path / "INNER.cbl").write_text(inner, encoding="utf-8")
    assert _writes(tmp_path, body, ODO) == [(23, 25), PAST]


@pytest.mark.parametrize(
    ("write", "ahead", "after"),
    [("MOVE '01' TO COMM-CELL(1)", True, False), ("MOVE SPACES TO DFHCOMMAREA", False, False)],
    ids=["table-written", "all-written"],
)
def test_the_caller_keeps_numbers_ahead_of_its_variable_table(
    tmp_path: Path, write: str, ahead: bool, after: bool
) -> None:
    area = (
        "       01 WS-AREA.\n"
        "          05 WS-CODE             PIC 9(4).\n"
        "          05 WS-CNT              PIC 9.\n"
        "          05 WS-ROW OCCURS 0 TO 5 DEPENDING ON WS-CNT.\n"
        "             10 WS-CELL          PIC X(2).\n"
        "          05 WS-TAIL             PIC 9(4).\n"
    )
    src = tmp_path / "CALLER.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. CALLER.\n       DATA DIVISION.\n"
        f"       WORKING-STORAGE SECTION.\n{area}"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           MOVE 1 TO WS-CNT\n           MOVE 5 TO WS-CODE WS-TAIL\n"
        "           EXEC CICS LINK PROGRAM('CALLEE') COMMAREA(WS-AREA)\n           END-EXEC\n"
        "           ADD 1 TO WS-CODE WS-TAIL\n           DISPLAY WS-CODE WS-TAIL\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    theirs = (
        "          05 COMM-CODE             PIC 9(4).\n"
        "          05 COMM-CNT              PIC 9.\n"
        "          05 COMM-ROW OCCURS 0 TO 5 DEPENDING ON COMM-CNT.\n"
        "             10 COMM-CELL          PIC X(2).\n"
        "          05 COMM-TAIL             PIC 9(4).\n"
    )
    (tmp_path / "CALLEE.cbl").write_text(_callee(f"           {write}.\n").replace(AREA, theirs), encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    res = P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")
    assert not res.stats.get("holes")
    lifted = res.stats.get("lift_reasons", {})
    assert ("WS-CODE" in lifted) is ahead
    assert ("WS-TAIL" in lifted) is after
