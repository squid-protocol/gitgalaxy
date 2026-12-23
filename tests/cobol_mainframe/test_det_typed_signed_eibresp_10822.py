"""#10822: a signed number stays typed through MOVE EIBRESP, and as a STRING sender.

IBM CICS: RESP / RESP2 values are not negative, so the MOVE cannot leave negative zero. IBM, STRING: a numeric
sender is an integer, sent as its stored characters (a separate sign is one of them)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("tree_sitter_language_pack")

from test_det_typed_le_call_operands_10822 import _program, _translate

STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class LecallService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)

SIGNS = {
    "N-OVER": "",
    "N-LEAD": " SIGN LEADING SEPARATE",
    "N-TRAIL": " SIGN TRAILING SEPARATE",
}
ITEMS = [f"01 {name} PIC S9(8){clause}." for name, clause in SIGNS.items()]
ITEMS += ["01 S-OUT PIC X(40) VALUE ALL '.'."]
STRING = [
    "STRING N-OVER DELIMITED BY SIZE",
    "  ',' N-LEAD DELIMITED BY SIZE",
    "  ',' N-TRAIL DELIMITED BY SIZE INTO S-OUT",
]


def _source(items: list, body: list) -> str:
    return _program("".join(f"       {i}\n" for i in items), "".join(f"           {b}\n" for b in body))


def _cics(tmp_path: Path, items: list, body: list) -> dict:
    f = tmp_path / "LECALL.cbl"
    f.write_text(_source(items, body), encoding="utf-8")
    res = P.translate(f, [], STUB, "com.x", project=tmp_path, typed=True, groups=True, style="structured")
    return res.stats["lift_reasons"]


@pytest.mark.parametrize("field", ["EIBRESP", "EIBRESP2", "EIBCALEN"])
def test_a_move_of_an_eib_number_stays_typed(tmp_path: Path, field: str) -> None:
    moves = [f"MOVE {field} TO {name}" for name in SIGNS]
    reasons = _cics(tmp_path, ITEMS, [*moves, *STRING, "DISPLAY S-OUT."])
    assert set(reasons) >= set(SIGNS), reasons


def test_an_eib_number_the_program_writes_keeps_bytes(tmp_path: Path) -> None:
    body = ["SUBTRACT 100000000 FROM EIBRESP", "MOVE EIBRESP TO N-OVER", "DISPLAY N-OVER."]
    assert "N-OVER" not in _cics(tmp_path, ITEMS, body)


def test_a_signed_binary_item_that_may_truncate_keeps_bytes(tmp_path: Path) -> None:
    items = [*ITEMS, "01 WS-RESP PIC S9(8) COMP."]
    body = ["MOVE -100000000 TO WS-RESP", "MOVE WS-RESP TO N-OVER", "DISPLAY N-OVER."]
    assert "N-OVER" not in _translate(tmp_path / "t", _source(items, body)).stats["lift_reasons"]


def test_the_typed_port_strings_what_the_byte_port_strings(tmp_path: Path) -> None:
    from test_det_programs import _java, _java_run

    if _java() is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    body = []
    for value in ("27", "-27", "0", "-10", "99999999", "-99999999"):
        body += [f"MOVE {value} TO {name}" for name in SIGNS]
        body += ["MOVE ALL '.' TO S-OUT", *STRING, "DISPLAY '[' S-OUT ']'"]
    body[-1] += "."
    src = _source(ITEMS, body)
    assert set(_translate(tmp_path / "t", src).stats["lift_reasons"]) >= set(SIGNS)
    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    want = _java_run("LECALL", src, tmp_path / "p0")
    assert _java_run("LECALL", src, tmp_path / "typed", typed=True, groups=True, style="structured") == want
