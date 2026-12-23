"""#10822: a CALL of an LE date service only reads its input arguments, and CEELOCT's output_Gregorian is 17 digits, so
typed numbers in a group passed to either stay typed; a group the service writes otherwise keeps byte storage."""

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


def _program(items: str, body: str) -> str:
    return (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. LECALL.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"{items}"
        "       PROCEDURE DIVISION.\n"
        "       MAIN-PARA.\n"
        f"{body}"
        "           GOBACK.\n"
    )


# A date passed to CEEDAYS and the group CEELOCT fills, both holding numbers.
ITEMS = """       01 WS-DATE-IN.
          05 WS-DATE-LEN            PIC S9(4) BINARY VALUE 8.
          05 WS-IN-YEAR             PIC 9(4).
          05 WS-IN-MONTH            PIC 9(2).
          05 WS-IN-DAY              PIC 9(2).
       01 WS-PICTURE.
          05 WS-PICTURE-LEN         PIC S9(4) BINARY VALUE 8.
          05 WS-PICTURE-TEXT        PIC X(8) VALUE "YYYYMMDD".
       01 WS-LILIAN                 PIC S9(9) BINARY.
       01 WS-SECONDS                COMP-2.
       01 WS-TODAY.
          05 WS-YEAR                PIC 9(4).
          05 WS-MONTH               PIC 9(2).
          05 WS-DAY                 PIC 9(2).
          05 WS-HOUR                PIC 9(2).
          05 WS-MINUTE              PIC 9(2).
          05 WS-SECOND              PIC 9(2).
          05 WS-MILLI               PIC 999.
       01 WS-FC.
          05 WS-SEVERITY            PIC S9(4) BINARY.
          05 WS-MSG-NO              PIC S9(4) BINARY.
          05 WS-FC-REST             PIC X(8).
"""

BODY = """           MOVE 2024 TO WS-IN-YEAR
           MOVE 3 TO WS-IN-MONTH
           MOVE 1 TO WS-IN-DAY
           CALL "CEEDAYS" USING WS-DATE-IN, WS-PICTURE, WS-LILIAN, WS-FC
           ADD 1 TO WS-IN-DAY
           DISPLAY WS-LILIAN " " WS-IN-YEAR " " WS-IN-DAY
           CALL "CEELOCT" USING WS-LILIAN, WS-SECONDS, WS-TODAY, WS-FC
           IF WS-YEAR > 2000 AND WS-MONTH < 13 AND WS-DAY < 32
               AND WS-HOUR < 24 AND WS-MINUTE < 60
               AND WS-SECOND < 61 AND WS-MILLI < 1000
               DISPLAY "NOW OK"
           END-IF
"""

NUMBERS = {
    "WS-IN-YEAR",
    "WS-IN-MONTH",
    "WS-IN-DAY",
    "WS-YEAR",
    "WS-MONTH",
    "WS-DAY",
    "WS-HOUR",
    "WS-MINUTE",
    "WS-SECOND",
    "WS-MILLI",
}


def _translate(d: Path, src: str) -> P.Result:
    d.mkdir()
    f = d / "LECALL.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=d, typed=True, groups=True, style="structured")


def test_date_service_operands_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path / "t", _program(ITEMS, BODY))
    assert set(res.stats["lift_reasons"]) >= NUMBERS


def test_typed_output_equals_the_byte_port(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    src = _program(ITEMS, BODY)
    want = _java_run("LECALL", src, tmp_path / "p0")
    assert "2024 02\nNOW OK\n" in want
    assert _java_run("LECALL", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want


@pytest.mark.parametrize(
    ("item", "call"),
    [
        # the output of CEEDATE is text the picture shapes, not provably digits
        ("05 WS-N PIC 9(4).", 'CALL "CEEDATE" USING WS-LILIAN, WS-PICTURE, WS-G, WS-FC'),
        # past CEELOCT's 17 characters
        ("05 FILLER PIC X(17). 05 WS-N PIC 9(2).", 'CALL "CEELOCT" USING WS-LILIAN, WS-SECONDS, WS-G, WS-FC'),
        # a signed number
        ("05 WS-N PIC S9(4).", 'CALL "CEELOCT" USING WS-LILIAN, WS-SECONDS, WS-G, WS-FC'),
    ],
)
def test_other_service_writes_keep_the_number_bytes(tmp_path: Path, item: str, call: str) -> None:
    fields = "".join(f"          {part.strip()}.\n" for part in item.rstrip(".").split(". "))
    items = ITEMS + f"       01 WS-G.\n{fields}"
    body = f"           {call}\n           ADD 1 TO WS-N\n           DISPLAY WS-N\n"
    assert "WS-N" not in _translate(tmp_path / "t", _program(items, body)).stats.get("lift_reasons", {})
