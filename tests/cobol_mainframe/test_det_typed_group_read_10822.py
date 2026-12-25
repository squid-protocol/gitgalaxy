"""#10822: a group of numbers that STRING, UNSTRING or INSPECT only reads, or an INSPECT that can never replace a
digit, leaves its numbers typed.

IBM, INSPECT: REPLACING / CONVERTING change only the characters that match; TALLYING changes only the tally."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("tree_sitter_language_pack")

from test_det_typed_le_call_operands_10822 import _program, _translate

ITEMS = [
    "01 G-REC.",
    "   05 G-TAG      PIC X(4)  VALUE 'A B,'.",
    "   05 G-NUM      PIC 9(6)  VALUE 4211.",
    "   05 G-TWO      PIC 9(2)  VALUE 7.",
    "01 WS-NEEDLE    PIC X     VALUE 'A'.",
    "01 S-OUT        PIC X(40) VALUE ALL '.'.",
    "01 U-ONE        PIC X(12).",
    "01 U-TWO        PIC X(12).",
    "01 T-COUNT      PIC 9(3)  VALUE 0.",
]
NUMBERS = {"G-NUM", "G-TWO"}

KEEPS = {
    "string-sender": "STRING G-REC DELIMITED BY SIZE INTO S-OUT",
    "string-delimiter": "STRING WS-NEEDLE DELIMITED BY G-REC INTO S-OUT",
    "string-overflow": "STRING G-REC DELIMITED BY SPACE INTO S-OUT\nON OVERFLOW DISPLAY 'OV' END-STRING",
    "unstring-source": "UNSTRING G-REC DELIMITED BY ',' INTO U-ONE U-TWO",
    "tallying": "INSPECT G-REC TALLYING T-COUNT FOR ALL '1'",
    "tallying-characters": "INSPECT G-REC TALLYING T-COUNT FOR CHARACTERS",
    "replace-low-values": "INSPECT G-REC REPLACING ALL X'00' BY X'40'",
    "replace-spaces": "INSPECT G-REC REPLACING ALL SPACES BY '9'",
    "replace-first": "INSPECT G-REC REPLACING FIRST 'B' BY 'C'",
    "replace-leading": "INSPECT G-REC REPLACING LEADING 'A' BY 'Z'",
    "replace-bounded": "INSPECT G-REC REPLACING ALL ',' BY ';' AFTER INITIAL 'A'",
    "replace-part": "INSPECT G-REC(1:4) REPLACING ALL 'B' BY 'D'",
    "converting": "INSPECT G-REC CONVERTING 'ABC' TO 'xyz'",
    "converting-to-digits": "INSPECT G-REC CONVERTING 'AB' TO '12'",
}

DEMOTES = {
    "digit-pattern": "INSPECT G-REC REPLACING ALL '1' BY '2'",
    "mixed-pattern": "INSPECT G-REC REPLACING ALL ',0' BY 'XY'",
    "zeros": "INSPECT G-REC REPLACING LEADING ZEROS BY SPACES",
    "hex-digit": "INSPECT G-REC REPLACING ALL X'30' BY X'40'",
    "characters": "INSPECT G-REC REPLACING CHARACTERS BY SPACE",
    "identifier-pattern": "INSPECT G-REC REPLACING ALL WS-NEEDLE BY 'Z'",
    "converting-digits": "INSPECT G-REC CONVERTING '01' TO 'ab'",
    "one-clause-of-two": "INSPECT G-REC REPLACING ALL 'A' BY 'B' ALL '4' BY '5'",
    "string-into": "STRING WS-NEEDLE DELIMITED BY SIZE INTO G-REC",
    "string-reads-and-writes": "STRING G-REC DELIMITED BY SIZE INTO G-REC",
    "unstring-into": "UNSTRING S-OUT INTO G-REC",
}


def _src(body: list) -> str:
    return _program(
        "".join(f"       {i}\n" for i in ITEMS),
        "".join(f"           {line}\n" for s in body for line in s.split("\n")).rstrip("\n") + ".\n",
    )


def _body(statement: str) -> list:
    return [statement, "DISPLAY G-NUM ' ' G-TWO", "ADD 1 TO G-NUM G-TWO"]


@pytest.mark.parametrize("name", sorted(KEEPS))
def test_the_numbers_stay_typed(tmp_path: Path, name: str) -> None:
    reasons = _translate(tmp_path / "t", _src(_body(KEEPS[name]))).stats["lift_reasons"]
    assert set(reasons) >= NUMBERS, reasons


@pytest.mark.parametrize("name", sorted(DEMOTES))
def test_a_write_that_may_change_a_digit_keeps_bytes(tmp_path: Path, name: str) -> None:
    reasons = _translate(tmp_path / "t", _src(_body(DEMOTES[name]))).stats["lift_reasons"]
    assert not set(reasons) >= NUMBERS, reasons


def test_the_typed_port_writes_what_the_byte_port_writes(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    body = []
    for statement in KEEPS.values():
        body += [statement, "DISPLAY '[' G-REC '][' S-OUT ']'"]
        body += ["DISPLAY '[' U-ONE U-TWO '][' T-COUNT ']'"]
        body += ["ADD 1 TO G-NUM G-TWO", "DISPLAY G-NUM ' ' G-TWO"]
    src = _src(body)
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    want = _java_run("LECALL", src, tmp_path / "p0")
    assert _java_run("LECALL", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want
