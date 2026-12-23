"""#10822: a typed number stays typed when FORMATTIME writes digits into it: named itself with no separator, or
through a group (or a plain view of one) whose typed members lie on the digits of every text written to it. A
separator, a signed, scaled or packed receiver, or any other storage the command writes there keeps it bytes."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class FmtService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)
DATE_FORMS = (
    "YYYYMMDD",
    "MMDDYYYY",
    "DDMMYYYY",
    "YYMMDD",
    "MMDDYY",
    "DDMMYY",
    "YYDDD",
    "YYYYDDD",
    "YYDDMM",
    "YYYYDDMM",
)


def _translate(tmp_path: Path, items: str, body: str) -> P.Result:
    src = tmp_path / "FMT.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. FMT.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-ABS                 PIC S9(15) COMP-3 VALUE 0.\n"
        "       01 WS-SEP                 PIC X VALUE '-'.\n"
        "       01 WS-OUT                 PIC X(30) VALUE SPACES.\n"
        f"{items}"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           EXEC CICS ASKTIME ABSTIME(WS-ABS) END-EXEC\n"
        f"{body}"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    return P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")


def _format(options: str) -> str:
    return f"           EXEC CICS FORMATTIME ABSTIME(WS-ABS)\n               {options} END-EXEC\n"


def _typed(res: P.Result) -> set[str]:
    return set(res.stats["lift_reasons"])


@pytest.mark.parametrize("form", [*DATE_FORMS, "TIME"])
def test_a_number_named_itself_takes_each_form(tmp_path: Path, form: str) -> None:
    res = _translate(
        tmp_path,
        "       01 WS-NUM                 PIC 9(8) VALUE 0.\n",
        _format(f"{form}(WS-NUM)") + "           DISPLAY WS-NUM\n",
    )
    assert "WS-NUM" in _typed(res)
    assert re.search(r"pack_wsNum\(\);[\s\S]*?pack_wsNum\(\), CS\);\n\s+unpack_wsNum\(\);", res.java)


# PROCTRAN-AREA's shape (CBSA): a number inside a group the program also uses.
def test_a_member_of_a_group_stays_typed(tmp_path: Path) -> None:
    items = (
        "       01 WS-REC.\n          05 WS-RDATE            PIC X(10).\n          05 WS-RTIME            PIC 9(6).\n"
    )
    body = _format("DDMMYYYY(WS-RDATE) TIME(WS-RTIME) DATESEP") + "           DISPLAY WS-REC\n"
    res = _translate(tmp_path, items, body)
    assert {"WS-RDATE", "WS-RTIME"} <= _typed(res)


@pytest.mark.parametrize(
    "options, item",
    [
        ("YYYYMMDD(WS-NUM) DATESEP", "PIC 9(8) VALUE 0"),
        ("TIME(WS-NUM) TIMESEP", "PIC 9(8) VALUE 0"),
        ("YYYYMMDD(WS-NUM) DATESEP(WS-SEP)", "PIC 9(8) VALUE 0"),
        ("TIME(WS-NUM)", "PIC S9(6) VALUE 0"),
        ("TIME(WS-NUM)", "PIC 9(4)V99 VALUE 0"),
        ("TIME(WS-NUM)", "PIC 9(6) COMP-3 VALUE 0"),
    ],
)
def test_other_numbers_stay_bytes(tmp_path: Path, options: str, item: str) -> None:
    items = f"       01 WS-NUM                 {item}.\n"
    res = _translate(tmp_path, items, _format(options) + "           DISPLAY WS-NUM\n")
    assert "WS-NUM" not in _typed(res)


# WS-TIME-NOW's shape (CBSA): the number written, its hours / minutes / seconds read through the REDEFINES.
NOW = (
    "       01 WS-NOW                 PIC 9(6) VALUE 0.\n"
    "       01 WS-NOW-GRP REDEFINES WS-NOW.\n"
    "          05 WS-HH               PIC 99.\n          05 WS-MM               PIC 99.\n"
    "          05 WS-SS               PIC 99.\n"
)
PARTS = "           STRING WS-HH WS-MM WS-SS DELIMITED BY SIZE INTO WS-OUT\n           DISPLAY WS-OUT\n"


@pytest.mark.parametrize("resp", ["", " RESP(WS-RESP)", " RESP(WS-RESP) RESP2(WS-RESP2)"])
def test_the_parts_of_a_redefined_number_stay_typed(tmp_path: Path, resp: str) -> None:
    items = NOW + (
        "       01 WS-RESP                PIC S9(8) COMP VALUE 0.\n"
        "       01 WS-RESP2               PIC S9(8) COMP VALUE 0.\n"
    )
    res = _translate(tmp_path, items, _format(f"TIME(WS-NOW){resp}") + PARTS)
    assert {"WS-HH", "WS-MM", "WS-SS"} <= _typed(res)
    assert re.search(r"pack_wsNowGrp\(\);[\s\S]*?unpack_wsNowGrp\(\);", res.java)


@pytest.mark.parametrize(
    "options",
    [
        "TIME(WS-NOW) TIMESEP",  # the separators land on the parts
        "TIME(WS-NOW) TIMESEP(WS-SEP)",
        "YYDDD(WS-NOW)",  # five digits: the sixth byte is the number's own zero fill, but not through the group
        "TIME(WS-NOW(1:4))",
        "TIME(WS-NOW) MILLISECONDS(WS-SS)",  # the command also writes a member as a number
    ],
)
def test_parts_not_proved_digits_stay_bytes(tmp_path: Path, options: str) -> None:
    target = options.replace("(WS-NOW", "(WS-NOW-GRP") if options.startswith("YYDDD") else options
    res = _translate(tmp_path, NOW, _format(target) + PARTS)
    assert "WS-SS" not in _typed(res)


def test_only_the_parts_on_the_digits_stay_typed(tmp_path: Path) -> None:
    """Six digits into a group of eight: the text's two spaces reach the last part."""
    items = (
        "       01 WS-STAMP.\n          05 WS-HH               PIC 99.\n"
        "          05 WS-MM               PIC 99.\n          05 WS-SS               PIC 99.\n"
        "          05 WS-NN               PIC 99.\n"
    )
    body = _format("TIME(WS-STAMP)") + "           DISPLAY WS-HH WS-MM WS-SS WS-NN\n"
    typed = _typed(_translate(tmp_path, items, body))
    assert {"WS-HH", "WS-MM", "WS-SS"} <= typed
    assert "WS-NN" not in typed


def test_every_write_of_the_group_must_leave_digits(tmp_path: Path) -> None:
    body = _format("TIME(WS-NOW)") + _format("TIME(WS-NOW) TIMESEP") + PARTS
    assert "WS-HH" not in _typed(_translate(tmp_path, NOW, body))
