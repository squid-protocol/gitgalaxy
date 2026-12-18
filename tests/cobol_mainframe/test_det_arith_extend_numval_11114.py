"""#11114: a sole FUNCTION NUMVAL / NUMVAL-C COMPUTE under ARITH(EXTEND) (ASSUMED, register C6), and a COMP-5 / COMP-1
item whose byte range a REDEFINES view does not actually overlap (register C7).

Input classes: the COMPUTE whose whole expression is one NUMVAL call into fixed-point receivers translates; every
other floating-point expression under ARITH(EXTEND) stays refused. A float or COMP-5 item that shares a record with an
OCCURS table only through a coarse extent is no longer refused; a real byte overlap still is.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

DATA = """       01 X8 PIC X(8).
       01 X40 PIC X(40).
       01 N PIC 9(3)V99.
       01 SN PIC S9(5)V9(3).
       01 LEN PIC 9(2) VALUE 4.
       01 C2 COMP-2.
"""


def _program(stmt: str, extend: bool = True, data: str = DATA) -> str:
    card = "       PROCESS ARITH(EXTEND)\n" if extend else ""
    return (card + "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. NUMX.\n       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n" + data + "       PROCEDURE DIVISION.\n"
            f"           {stmt}\n           GOBACK.\n")  # fmt: skip


def _translate(src: str):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t11114"))
    (tmp / "NUMX.cbl").write_text(src, encoding="ascii")
    (tmp / "project").mkdir()
    # zos_comp5=False: the oracle's byte order, where a COMP-5 byte use is refused (the default holds it big-endian)
    return P.translate(
        tmp / "NUMX.cbl", [], "public class NumxService {\n}\n", "p", None, tmp / "project", zos_comp5=False
    )


@pytest.mark.parametrize(
    "stmt",
    [
        "COMPUTE N = FUNCTION NUMVAL(X8)",
        "COMPUTE N = FUNCTION NUMVAL-C(X8)",
        "COMPUTE SN = FUNCTION NUMVAL-C(X40(1:LEN))",
        "COMPUTE N = FUNCTION NUMVAL(X8)\n           ON SIZE ERROR MOVE 0 TO N\n           NOT ON SIZE ERROR MOVE 1 TO N END-COMPUTE",
        "COMPUTE N ROUNDED = FUNCTION NUMVAL(X8)",
    ],
)
def test_a_sole_numval_compute_under_extend_translates_onto_the_extended_model(stmt):
    r = _translate(_program(stmt))
    assert r.stats["holes"] == [], r.stats["holes"]
    assert "Hfp.numvalExtended(" in r.java and "Hfp.numval(" not in r.java


def test_the_same_statement_without_extend_keeps_the_long_model():
    r = _translate(_program("COMPUTE N = FUNCTION NUMVAL(X8)", extend=False))
    assert r.stats["holes"] == [] and "Hfp.numvalExtended(" not in r.java


@pytest.mark.parametrize(
    "stmt",
    [
        "COMPUTE C2 = FUNCTION NUMVAL(X8)",
        "COMPUTE N = FUNCTION NUMVAL(X8) * 2",
        "COMPUTE N = FUNCTION NUMVAL(X8) + FUNCTION NUMVAL(X8)",
        "COMPUTE N = FUNCTION NUMVAL(X8) ** 2",
        "ADD FUNCTION NUMVAL(X8) TO N",
    ],
)
def test_every_other_floating_point_expression_under_extend_stays_refused(stmt):
    holes = _translate(_program(stmt)).stats["holes"]
    assert holes and any("ARITH(EXTEND)" in h for h in holes), holes


PROBE = """
import p.cobolrt.*;
public class Probe {
    public static void main(String[] a) {
        String[][] cases = {{"1.5", ""}, {"123.45", ""}, {"$1,024.50", "C"}, {"-0.1", ""},
            {"1234567890123456789012345678901", ""}, {"12345678901234567890123456789012", ""}};
        for (String[] k : cases) {
            try {
                System.out.println(Hfp.numvalExtended(k[0], k[1].equals("C")).stripTrailingZeros().toPlainString());
            } catch (UnsupportedOperationException e) {
                System.out.println("REFUSED " + e.getMessage());
            }
        }
    }
}
"""


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_numval_extended_keeps_31_digits_and_refuses_32_by_name(tmp_path):
    rt = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
    out = tmp_path / "src/p/cobolrt"
    out.mkdir(parents=True)
    for f in rt.glob("*.java"):
        (out / f.name).write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8")
    (tmp_path / "src/Probe.java").write_text(PROBE)
    jdk = _jdk()
    files = [str(f) for f in (tmp_path / "src").rglob("*.java")]
    subprocess.run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "c"), *files], check=True)  # noqa: S603
    got = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path / "c"), "Probe"], capture_output=True,  # noqa: S603
                         text=True, encoding="utf-8", check=True).stdout.splitlines()  # fmt: skip
    assert got[0] == "1.5" and got[2] == "1024.5"
    assert got[1].startswith("123.4499999999999999999999999"), got[1]  # truncated to 28 hex digits (ASSUMED)
    assert got[3].startswith("-0.0999999999999999999"), got[3]  # truncated to 28 hex digits, not exact
    assert got[4].startswith("1234567890123456789012345") and not got[4].startswith("REFUSED"), got[4]
    assert got[5].startswith("REFUSED") and "32 digits" in got[5] and "31" in got[5], got[5]


# ---- COMP-5 / COMP-1 under a REDEFINES whose bytes do not meet (register C7) ----------------------------------------

OVERLAY = """       01 HASH-ENTRIES.
          05 E-NAME-1 PIC X(40) VALUE SPACES.
          05 E-ID-1 PIC 9(4) COMP-5 VALUE 0.
          05 E-TAIL-1 PIC X(5) VALUE SPACES.
          05 E-NAME-2 PIC X(40) VALUE SPACES.
          05 E-ID-2 PIC 9(4) COMP-5 VALUE 0.
          05 E-TAIL-2 PIC X(5) VALUE SPACES.
       01 HASH-TABLE REDEFINES HASH-ENTRIES.
          05 ENTRY-ROW OCCURS 2 TIMES.
             10 ENTRY-NAME PIC X(40).
             10 ENTRY-ID PIC 9(4) COMP-5.
             10 ENTRY-TAIL PIC X(5).
       01 OTHER PIC X(40).
       01 IX PIC 9 VALUE 1.
"""


def test_a_comp5_item_beyond_the_redefining_name_is_not_an_overlay():
    r = _translate(_program("IF ENTRY-NAME(IX) = 'AB' MOVE 2 TO IX END-IF", data=OVERLAY))
    assert r.stats["holes"] == [], r.stats["holes"]


def test_a_byte_view_over_the_comp5_bytes_stays_refused():
    data = OVERLAY.replace(
        "       01 OTHER",
        "       01 BYTE-VIEW REDEFINES HASH-ENTRIES.\n          05 B-ROW OCCURS 2 TIMES.\n"
        "             10 FILLER PIC X(40).\n             10 ENTRY-MID PIC X(2).\n"
        "             10 FILLER PIC X(5).\n       01 OTHER",
    )
    r = _translate(_program("IF ENTRY-MID(IX) = 'AB' MOVE 2 TO IX END-IF", data=data))
    assert any("COMP-5" in h for h in r.stats["holes"]), r.stats["holes"]


def test_the_comp1_sibling_with_a_disjoint_view_translates_and_an_overlapping_one_is_refused():
    data = ("       01 REC.\n          05 R-NAME PIC X(8).\n          05 R-F COMP-1.\n"
            "       01 VIEW REDEFINES REC.\n          05 V-ROW OCCURS 2 TIMES.\n             10 V-NAME PIC X(8).\n"
            "             10 V-REST PIC X(4).\n       01 OTHER PIC X(8).\n       01 IX PIC 9 VALUE 1.\n")  # fmt: skip
    ok = _translate(_program("MOVE V-NAME(IX) TO OTHER", data=data))
    assert ok.stats["holes"] == [], ok.stats["holes"]
    bad = _translate(_program("MOVE V-REST(IX) TO OTHER", data=data))
    assert any("COMP-1" in h or "floating" in h for h in bad.stats["holes"]), bad.stats["holes"]
