"""#11114 (register X47, ASSUMED): ADD / SUBTRACT with several receivers, one of them a numeric view of a POINTER.

Input class: `ADD n TO view other` (the view in any receiver position, one or several operands) advances the pointer
once and adds to the other receivers as usual. Anything order-dependent or not modelled stays refused by name: ROUNDED
on the view, an operand that is also a receiver, GIVING, SIZE ERROR.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

DATA = """       01 BUF PIC X(64).
       01 PTR POINTER.
       01 VIEW REDEFINES PTR PIC 9(9) COMP.
       01 OTHER PIC 9(5).
       01 OTHER2 PIC 9(5).
       01 STEP PIC 9(4).
       01 BYTES REDEFINES OTHER2 PIC X(5).
"""


def _program(stmt: str) -> str:
    return ("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PTRX.\n       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n" + DATA + "       PROCEDURE DIVISION.\n"
            "           SET PTR TO ADDRESS OF BUF\n"
            f"           {stmt}\n           GOBACK.\n")  # fmt: skip


def _translate(stmt: str):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t11114p"))
    (tmp / "PTRX.cbl").write_text(_program(stmt), encoding="ascii")
    (tmp / "project").mkdir()
    return P.translate(tmp / "PTRX.cbl", [], "public class PtrxService {\n}\n", "p", None, tmp / "project")


def _holes(r) -> list[str]:
    return [h for h in r.stats["holes"] if "ADDRESS OF" not in h]


@pytest.mark.parametrize(
    "stmt, sign",
    [
        ("ADD STEP TO VIEW OTHER", ""),
        ("ADD STEP TO OTHER VIEW", ""),
        ("ADD 4 STEP TO OTHER VIEW", ""),
        ("SUBTRACT STEP FROM VIEW OTHER", "-"),
    ],
)
def test_a_view_among_several_receivers_advances_the_pointer_once(stmt, sign):
    r = _translate(stmt)
    assert _holes(r) == [], r.stats["holes"]
    assert r.java.count("advancePointer(") == 1, r.java
    assert f"advancePointer(f2_PTR, {sign}(" in r.java, r.java


@pytest.mark.parametrize(
    "stmt, why",
    [
        ("ADD STEP TO VIEW ROUNDED OTHER", "ROUNDED"),
        ("ADD VIEW TO VIEW OTHER", None),
        ("ADD STEP TO VIEW OTHER ON SIZE ERROR MOVE 0 TO OTHER END-ADD", None),
        ("ADD STEP TO OTHER GIVING VIEW", None),
    ],
)
def test_what_is_not_modelled_stays_refused(stmt, why):
    holes = _holes(_translate(stmt))
    assert holes, stmt
    if why:
        assert any(why in h for h in holes), holes
