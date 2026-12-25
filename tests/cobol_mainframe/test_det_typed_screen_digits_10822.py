"""#10822: a screen field moved into a `PIC 9` item keeps it typed where a NUMERIC test guards the MOVE (BNK1CCS's date
of birth): directly, or through a flag the program sets false on every failing path."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("tree_sitter_language_pack")

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

ITEMS = """       01 WS-SCREEN.
          05 WS-DAYI               PIC X(2).
          05 WS-WIDE               PIC X(3).
       01 WS-SCREEN-VIEW REDEFINES WS-SCREEN PIC X(5).
       01 WS-DATA.
          05 WS-N                  PIC 99.
       01 WS-SIGNED-DATA.
          05 WS-S                  PIC S99.
       01 WS-FLAG                  PIC X VALUE 'Y'.
          88 VALID-DATA            VALUE 'Y'.
       01 WS-AT                    PIC 9 VALUE 1.
       01 WS-RESP                  PIC S9(8) COMP.
"""

USE = "           MOVE WS-DAYI TO WS-N\n           ADD 1 TO WS-N\n           DISPLAY WS-N\n"


def _program(main: str, rest: str = "") -> str:
    return (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. DIGITS.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"{ITEMS}"
        "       PROCEDURE DIVISION.\n"
        "       MAIN-PARA.\n"
        f"{main}"
        "           GOBACK.\n"
        f"{rest}"
    )


def _edit(setup: str = "", test: str = "WS-DAYI NOT NUMERIC", fail: str = "MOVE 'N' TO WS-FLAG") -> str:
    """EDIT-DATA as BNK1CCS has it: each failure clears the flag and leaves the section."""
    return (
        "       EDIT-DATA.\n"
        f"{setup}"
        f"           IF {test}\n"
        f"               {fail}\n"
        "               GO TO ED999\n"
        "           END-IF.\n"
        "       ED999.\n"
        "           EXIT.\n"
    )


def _guarded(between: str = "", when: str = "VALID-DATA", **edit: str) -> str:
    main = (
        "           ACCEPT WS-SCREEN FROM DATE\n"
        "           PERFORM EDIT-DATA THRU ED999\n"
        f"{between}"
        f"           IF {when}\n"
        f"{USE}"
        "           END-IF.\n"
    )
    return _program(main, _edit(**edit))


def _translate(d: Path, src: str, **options: object) -> P.Result:
    d.mkdir()
    f = d / "DIGITS.cbl"
    f.write_text(src, encoding="utf-8")
    kwargs: dict = {"typed": True, "groups": True, "style": "structured", **options}
    return P.translate(f, [], STUB, "com.example", project=d, **kwargs)


def _typed(tmp_path: Path, src: str, name: str = "WS-N") -> bool:
    return name in _translate(tmp_path / "t", src).stats.get("lift_reasons", {})


DIRECT = _program(f"           ACCEPT WS-SCREEN FROM DATE\n           IF WS-DAYI NUMERIC\n{USE}           END-IF.\n")
NEGATED = _program(
    "           ACCEPT WS-SCREEN FROM DATE\n           IF WS-DAYI NOT NUMERIC\n               DISPLAY 'BAD'\n"
    f"           ELSE\n{USE}           END-IF.\n"
)
# BNK1CCS's end: PERFORMed sections follow the RETURN. A RETURN that succeeds never comes back, so the NORMAL side of
# the RESP test must not fall into them: CREATE-DATA is entered only through `IF VALID-DATA`.
RETURNED = _program(
    "           ACCEPT WS-SCREEN FROM DATE\n           PERFORM EDIT-DATA THRU ED999\n"
    "           IF VALID-DATA\n               PERFORM CREATE-DATA\n           END-IF.\n"
    "           EXEC CICS RETURN RESP(WS-RESP) END-EXEC.\n"
    "           IF WS-RESP NOT = DFHRESP(NORMAL)\n               GOBACK\n           END-IF.\n",
    _edit() + f"       CREATE-DATA.\n{USE}",
).replace("           GOBACK.\n       EDIT-DATA.", "       EDIT-DATA.")  # no other end between the two


@pytest.mark.parametrize(
    "src",
    [
        _guarded(),
        DIRECT,
        NEGATED,
        _guarded(between="           DISPLAY WS-FLAG\n"),
        _guarded(setup="           IF WS-AT = 1\n               MOVE 'N' TO WS-FLAG\n               GO TO ED999\n"
                 "           END-IF.\n"),
    ],
    ids=["flag", "direct", "else", "flag-read", "two-failures"],
)  # fmt: skip
def test_a_guarded_move_keeps_the_number_typed(tmp_path: Path, src: str) -> None:
    assert _typed(tmp_path, src)


@pytest.mark.parametrize(
    "src",
    [
        _program(f"           ACCEPT WS-SCREEN FROM DATE\n{USE}"),
        _guarded(fail="CONTINUE"),
        _guarded(between="           IF WS-AT = 1\n               MOVE 'Y' TO WS-FLAG\n           END-IF.\n"),
        _guarded(between="           SET VALID-DATA TO TRUE\n"),
        _guarded(between="           MOVE 'Y' TO WS-FLAG(1:1)\n"),
        _guarded(between="           ACCEPT WS-DAYI FROM DATE\n"),
        _guarded(between="           ACCEPT WS-SCREEN-VIEW FROM DATE\n"),
        _guarded(between="           MOVE SPACES TO WS-SCREEN\n"),
        _guarded(when="NOT VALID-DATA"),
        _guarded(test="WS-DAYI NOT NUMERIC AND WS-AT = 1"),
        _guarded(between="           EXEC CICS HANDLE CONDITION ERROR(EDIT-DATA) END-EXEC\n"),
        _guarded(between="           EXEC CICS RECEIVE MAP('A') MAPSET('B') END-EXEC\n"),
    ],
    ids=[
        "no-guard",
        "flag-not-cleared",
        "flag-set-back",
        "set-true",
        "flag-part-written",
        "sender-rewritten",
        "sender-redefined",
        "sender-group",
        "not-flag",
        "compound",
        "handle-condition",
        "receive-own-map",
    ],
)
def test_an_unproven_move_keeps_the_number_bytes(tmp_path: Path, src: str) -> None:
    assert not _typed(tmp_path, src)


def test_a_signed_receiver_stays_bytes(tmp_path: Path) -> None:
    src = DIRECT.replace("WS-N", "WS-S")
    assert not _typed(tmp_path, src, "WS-S")


def test_a_sender_longer_than_the_receiver_stays_bytes(tmp_path: Path) -> None:
    main = f"           ACCEPT WS-SCREEN FROM DATE\n           IF WS-WIDE NUMERIC\n{USE}           END-IF.\n"
    assert not _typed(tmp_path, _program(main.replace("MOVE WS-DAYI", "MOVE WS-WIDE")))


def test_a_return_that_succeeds_does_not_fall_through(tmp_path: Path) -> None:
    (tmp_path / "return").mkdir()
    (tmp_path / "link").mkdir()
    assert _typed(tmp_path / "return", RETURNED)
    # A LINK does come back: the same shape then reaches CREATE-DATA unguarded.
    link = RETURNED.replace("CICS RETURN RESP", "CICS LINK PROGRAM('P') RESP")
    assert not _typed(tmp_path / "link", link)


def test_an_abend_handler_that_ends_the_task_is_followed(tmp_path: Path) -> None:
    arm = "           EXEC CICS HANDLE ABEND LABEL(OOPS) END-EXEC\n"
    handler = "       OOPS.\n           EXEC CICS ABEND ABCODE('AAAA') END-EXEC.\n"
    src = _guarded(between=arm)
    ends = src.replace("       EDIT-DATA.\n", handler + "       EDIT-DATA.\n")
    returns = src.replace("       EDIT-DATA.\n", "       OOPS.\n           CONTINUE.\n       EDIT-DATA.\n")
    (tmp_path / "ends").mkdir()
    (tmp_path / "returns").mkdir()
    assert _typed(tmp_path / "ends", ends)
    assert not _typed(tmp_path / "returns", returns)


def test_without_groups_nothing_changes(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", DIRECT, groups=False)
    assert "WS-N" not in res.stats.get("lift_reasons", {})


@pytest.mark.parametrize("given", ["07", "x7"])
def test_typed_output_equals_the_byte_port(tmp_path: Path, given: str) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    src = _guarded().replace("ACCEPT WS-SCREEN FROM DATE\n", f"MOVE '{given}' TO WS-DAYI\n")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    want = "08\n" if given == "07" else ""
    assert _java_run("DIGITS", src, tmp_path / "p0") == want
    assert _java_run("DIGITS", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want
