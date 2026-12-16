"""#10822: DISPLAY of a typed number writes the PICTURE's zoned digits from its value (Cobol.displayNumber), so the item
stays a typed field instead of a lift violation (its bytes were read through Cobol.displayText)."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""


def _program(data: str, procedure: str) -> str:
    head = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DSP.\n       DATA DIVISION.\n"
    return f"{head}       WORKING-STORAGE SECTION.\n{data}       PROCEDURE DIVISION.\n       MAIN-PARA.\n{procedure}           GOBACK.\n"


# one DISPLAYed item per usage / sign / scale shape; the values after the arithmetic include a negative and a
# truncated one
TYPED = _program(
    """       01 WS-U                    PIC 9(4) VALUE 7.
       01 WS-S                    PIC S9(4) VALUE -12.
       01 WS-SC                   PIC S9(4)V99 VALUE 3.5.
       01 WS-BIN                  PIC S9(4) COMP VALUE -5.
       01 WS-UBIN                 PIC 9(4) COMP VALUE 65.
       01 WS-PK                   PIC S9(5)V9 COMP-3 VALUE -123.4.
       01 WS-UPK                  PIC 9(3) COMP-3 VALUE 42.
       01 WS-BIG                  PIC S9(9) COMP VALUE 123456789.
""",
    """           ADD 1 TO WS-U
           SUBTRACT 40 FROM WS-S
           MULTIPLY 3 BY WS-SC
           ADD 2 TO WS-BIN
           ADD 5 TO WS-UBIN
           ADD 1 TO WS-PK
           ADD 1 TO WS-UPK
           ADD 1 TO WS-BIG
           DISPLAY WS-U "|" WS-S "|" WS-SC "|" WS-BIN
           DISPLAY WS-UBIN "|" WS-PK "|" WS-UPK "|" WS-BIG
           MOVE 123456 TO WS-U
           MOVE -9 TO WS-BIN
           DISPLAY WS-U "|" WS-BIN
""",
)

# stays bytes: the sign is in its own byte or leads, which displayNumber does not model
SEPARATE = _program(
    """       01 WS-SEP                  PIC S9(4)
                                 SIGN IS LEADING SEPARATE.
       01 WS-TRL                  PIC S9(4)
                                 SIGN IS TRAILING SEPARATE.
""",
    '           MOVE -12 TO WS-SEP\n           MOVE 12 TO WS-TRL\n           DISPLAY WS-SEP "|" WS-TRL\n',
)


def _translate(tmp_path: Path, name: str, src: str, **kw) -> P.Result:
    f = tmp_path / f"{name}.cbl"
    f.write_text(src, encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=tmp_path, **kw)


def test_displayed_typed_numbers_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, "DSP", TYPED, typed=True, groups=True, style="structured")
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-U", "WS-S", "WS-SC", "WS-BIN", "WS-UBIN", "WS-PK", "WS-UPK", "WS-BIG"} <= reasons
    assert "Cobol.displayNumber(" in res.java
    assert "Cobol.displayNumber(wsSc, 6, 2, true, CS)" in res.java
    assert "Cobol.displayNumber(BigDecimal.valueOf(wsBin), 4, 0, true, CS)" in res.java


@pytest.mark.parametrize("name", ["WS-SEP", "WS-TRL"])
def test_a_separate_sign_item_keeps_its_bytes(tmp_path: Path, name: str) -> None:
    res = _translate(tmp_path, "DSP", SEPARATE, typed=True, groups=True, style="structured")
    assert name not in set(res.stats.get("lift_reasons", {}))
    assert "Cobol.displayNumber(" not in res.java


def test_the_typed_display_prints_what_the_byte_port_prints(tmp_path: Path) -> None:
    from tests.cobol_mainframe.test_det_programs import _java, _java_run

    if _java() is None:  # javac on PATH is not enough: the helper compiles with JDK_17 / JAVA_HOME (#10948)
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    for n, src in enumerate((TYPED, SEPARATE)):
        for sub in ("p0", "typed"):
            (tmp_path / f"{sub}{n}").mkdir()
        p0 = _java_run("DSP", src, tmp_path / f"p0{n}")
        typed = _java_run("DSP", src, tmp_path / f"typed{n}", typed=True, groups=True, style="structured")
        assert typed == p0
