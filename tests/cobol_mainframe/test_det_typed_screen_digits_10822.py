"""#10822: a screen field moved into a `PIC 9` item keeps it typed where a NUMERIC test guards the MOVE (BNK1CCS's date
of birth): directly, or through a flag the program sets false on every failing path. Also where the MOVE has a non-numeric receiver
too, the test sits inside NOT / AND / OR, or it is a WHEN of `EVALUATE TRUE`."""

from __future__ import annotations

import os
import shutil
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
       01 WS-SHORT-DATA.
          05 WS-ONE                PIC 9.
       01 WS-COPY                  PIC X(4).
       01 WS-BOX.
          05 WS-BOX-PART           PIC X(2).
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


ACCEPT = "           ACCEPT WS-SCREEN FROM DATE\n"


def _then(cond: str, use: str = USE) -> str:
    return _program(f"{ACCEPT}           IF {cond}\n{use}           END-IF.\n")


def _else(cond: str) -> str:
    return _program(
        f"{ACCEPT}           IF {cond}\n               DISPLAY 'BAD'\n           ELSE\n{USE}           END-IF.\n"
    )


def _sent(receivers: str) -> str:
    return _then("WS-DAYI NUMERIC", USE.replace("TO WS-N\n", f"TO {receivers}\n", 1))


def _evaluate(whens: str, subject: str = "TRUE", after: str = USE, rest: str = "") -> str:
    return _program(f"{ACCEPT}           EVALUATE {subject}\n{whens}           END-EVALUATE.\n{after}", rest)


def _when(cond: str, body: str = "GOBACK") -> str:
    return f"               WHEN {cond}\n                   {body}\n"


INSIDE = "               WHEN {}\n" + USE
BAD = _when("WS-DAYI NOT NUMERIC")
FLAGGED = _program(
    f"{ACCEPT}           PERFORM EDIT-DATA THRU ED999\n           EVALUATE TRUE\n"
    f"{INSIDE.format('VALID-DATA')}           END-EVALUATE.\n",
    _edit(),
)
LEAVES = _evaluate(_when("WS-DAYI NOT NUMERIC", "PERFORM SEND-BACK"), rest="       SEND-BACK.\n"
                   "           EXEC CICS RETURN END-EXEC.\n")  # fmt: skip


@pytest.mark.parametrize(
    "src",
    [
        _sent("WS-COPY WS-N"),
        _sent("WS-N WS-COPY"),
        _sent("WS-BOX WS-N"),
        _else("WS-DAYI NOT NUMERIC OR WS-AT = 1"),
        _else("WS-AT = 1 OR WS-DAYI IS NOT NUMERIC"),
        _then("WS-DAYI NUMERIC AND WS-AT = 1"),
        _then("NOT (WS-DAYI NOT NUMERIC OR WS-AT = 1)"),
        _else("NOT (WS-DAYI NUMERIC AND WS-AT = 1)"),
        _then("WS-DAYI NUMERIC AND WS-AT = 1 OR WS-DAYI NUMERIC"),
        _evaluate(BAD),
        _evaluate(BAD + _when("WS-AT = 1", "CONTINUE")),
        _evaluate(INSIDE.format("WS-DAYI NUMERIC"), after=""),
        _evaluate(BAD + INSIDE.format("WS-AT = 1"), after=""),
        _evaluate(BAD + INSIDE.format("OTHER"), after=""),
        _evaluate(_when("WS-AT = 1") + BAD),
        LEAVES,
        FLAGGED,
    ],
    ids=[
        "alphanumeric-co-receiver",
        "alphanumeric-second",
        "group-co-receiver",
        "else-of-or",
        "else-of-or-right",
        "then-of-and",
        "not-or",
        "else-of-not-and",
        "every-way",
        "when-fall-through",
        "when-then-other-when",
        "own-when",
        "later-when",
        "when-other",
        "second-when",
        "when-body-ends-the-task",
        "when-flag",
    ],
)
def test_a_guard_form_keeps_the_number_typed(tmp_path: Path, src: str) -> None:
    assert _typed(tmp_path, src)


@pytest.mark.parametrize(
    "src",
    [
        _sent("WS-N WS-S"),
        _sent("WS-N WS-ONE"),
        _sent("WS-SCREEN-VIEW WS-N"),
        _then("WS-DAYI NOT NUMERIC OR WS-AT = 1"),
        _else("WS-DAYI NUMERIC AND WS-AT = 1"),
        _then("WS-DAYI NUMERIC OR WS-AT = 1"),
        _else("WS-DAYI NOT NUMERIC AND WS-AT = 1"),
        _evaluate(BAD, after="           MOVE SPACES TO WS-DAYI\n" + USE),
        _evaluate(_when("WS-DAYI NOT NUMERIC", "CONTINUE")),
        _evaluate(_when("WS-DAYI NOT NUMERIC AND WS-AT = 1")),
        _evaluate(INSIDE.format("WS-AT = 1") + BAD, after=""),
        _evaluate(_when("WS-DAYI NUMERIC"), after=USE),
        _evaluate("               WHEN WS-DAYI NUMERIC\n               WHEN WS-AT = 1\n" + USE, after=""),
        _evaluate(BAD, subject="FALSE"),
        _evaluate(_when("WS-DAYI NOT NUMERIC ALSO TRUE"), subject="TRUE ALSO TRUE"),
        LEAVES.replace("CICS RETURN", "CICS LINK PROGRAM('P')"),
        FLAGGED.replace("MOVE 'N' TO WS-FLAG", "CONTINUE"),
    ],
    ids=[
        "signed-co-receiver",
        "short-co-receiver",
        "overlapping-receiver",
        "then-of-or",
        "else-of-and",
        "then-of-numeric-or",
        "else-of-not-numeric-and",
        "sender-rewritten",
        "when-body-goes-on",
        "when-and",
        "earlier-when",
        "no-other",
        "stacked-whens",
        "evaluate-false",
        "also",
        "when-body-comes-back",
        "when-flag-not-cleared",
    ],
)
def test_a_guard_form_that_shows_nothing_keeps_bytes(tmp_path: Path, src: str) -> None:
    assert not _typed(tmp_path, src, "WS-S" if "WS-S\n" in src.split("PROCEDURE")[1] else "WS-N")


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"), reason="needs GnuCOBOL")
@pytest.mark.parametrize("given", ["07", "x7"])
def test_guard_forms_equal_gnucobol(tmp_path: Path, given: str) -> None:
    from test_det_programs import _cobol, _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    use = USE.replace("TO WS-N\n", "TO WS-COPY WS-N\n", 1) + "           DISPLAY WS-COPY\n"
    src = _program(
        f"           MOVE '{given}' TO WS-DAYI\n"
        f"           EVALUATE TRUE\n{_when('WS-DAYI NOT NUMERIC OR WS-AT = 0', 'DISPLAY WS-DAYI')}"
        f"{_when('WS-AT = 1', 'CONTINUE')}           END-EVALUATE.\n"
        f"           IF WS-DAYI IS NOT NUMERIC OR WS-AT = 0\n               DISPLAY 'BAD'\n"
        f"           ELSE\n{use}           END-IF.\n"
    )
    (tmp_path / "c").mkdir()
    (tmp_path / "typed").mkdir()
    want = _cobol(src, tmp_path / "c")
    assert _java_run("DIGITS", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want


# ---- digits the system writes: FUNCTION CURRENT-DATE and FORMATTIME ------------------------------------------------

STAMP = "           MOVE FUNCTION CURRENT-DATE TO WS-STAMP\n"
STAMPS = """       01 WS-STAMP.
          05 WS-STAMP-DAY          PIC X(8).
          05 FILLER                PIC X(13).
       01 WS-DATE                  PIC 9(8) VALUE 0.
       01 WS-CLOCK                 PIC X(6).
       01 WS-TIME                  PIC 9(6) VALUE 0.
"""


def _dated(body: str, item: str = "WS-DATE") -> str:
    main = f"{body}           ADD 1 TO {item}\n           DISPLAY {item}\n"
    return _program(main).replace(ITEMS, ITEMS + STAMPS)


@pytest.mark.parametrize(
    ("src", "item"),
    [
        (_dated(STAMP + "           MOVE WS-STAMP (1:8) TO WS-DATE\n"), "WS-DATE"),
        (_dated(STAMP + "           MOVE WS-STAMP (9:6) TO WS-TIME\n", "WS-TIME"), "WS-TIME"),
        (_dated(STAMP + "           MOVE WS-STAMP-DAY TO WS-DATE\n"), "WS-DATE"),
        (
            _dated(
                "           MOVE FUNCTION CURRENT-DATE (9:6) TO WS-CLOCK\n           MOVE WS-CLOCK TO WS-TIME\n",
                "WS-TIME",
            ),
            "WS-TIME",
        ),
        (
            _dated(
                "           EXEC CICS FORMATTIME ABSTIME(WS-RESP) TIME(WS-CLOCK) END-EXEC\n"
                "           MOVE WS-CLOCK TO WS-TIME\n",
                "WS-TIME",
            ),
            "WS-TIME",
        ),
    ],
    ids=["group-part", "group-part-time", "member", "function-part", "formattime"],
)
def test_system_digits_keep_the_number_typed(tmp_path: Path, src: str, item: str) -> None:
    assert _typed(tmp_path, src, item)


@pytest.mark.parametrize(
    "src",
    [
        _dated("           MOVE WS-STAMP (1:8) TO WS-DATE\n"),
        _dated(STAMP + "           MOVE WS-STAMP (14:8) TO WS-DATE\n"),  # byte 17 is the sign of the GMT offset
        _dated("           MOVE FUNCTION CURRENT-DATE (10:8) TO WS-STAMP\n           MOVE WS-STAMP (1:8) TO WS-DATE\n"),
        _dated(STAMP + "           ACCEPT WS-STAMP FROM DATE\n           MOVE WS-STAMP (1:8) TO WS-DATE\n"),
        _dated(  # a whole group is copied as bytes, not stored as a number
            STAMP + "           MOVE WS-STAMP (1:2) TO WS-BOX-PART\n           MOVE WS-BOX TO WS-DATE\n"
        ),
    ],
    ids=["never-written", "over-the-sign", "part-over-the-sign", "rewritten", "whole-group"],
)
def test_text_that_may_not_be_digits_keeps_bytes(tmp_path: Path, src: str) -> None:
    assert not _typed(tmp_path, src, "WS-DATE")
