"""LENGTH OF a group holding an OCCURS DEPENDING ON table is read at run time, from the ODO object (#9631).

IBM Enterprise COBOL 6.4 Language Reference, LENGTH OF special register: for a group with a variable-length table the
value is the length of the occurrences the ODO object holds when it is read, not the table's maximum. HCM1BI01 links
HCIMDB01 with LENGTH(LENGTH OF DFHCOMMAREA) over a 20-byte header and a 10-byte table of up to 725: the callee's
EIBCALEN is 20 (ODO count 0), and its error dump moves DFHCOMMAREA(1:EIBCALEN). The port passed the static 7270, so
the dump read 30 bytes of zeros where COBOL has spaces. A fixed group keeps its declared size.

A translation only, no Docker."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

DATA = [
    "01 CA.",
    "   05 CA-HEAD PIC X(20).",
    "   05 CA-COUNT PIC 9(3) COMP.",
    "   05 CA-ROW PIC X(10) OCCURS 1 TO 25 DEPENDING ON CA-COUNT.",
    "01 FIXED.",
    "   05 F-A PIC X(7).",
    "01 N PIC 9(6).",
]


def _translate(tmp_path: Path, stmt: str) -> str:
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. LENODO.", "       DATA DIVISION.",
           "       WORKING-STORAGE SECTION.", *(f"       {x}" for x in DATA), "       PROCEDURE DIVISION.",
           f"           {stmt}", "           GOBACK."]  # fmt: skip
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "lenodo.cbl").write_text("\n".join(src) + "\n")
    project = tmp_path / "project"
    project.mkdir()
    r = P.translate(tmp_path / "lenodo.cbl", [], "public class LenodoService {\n}\n", "p", None, project)
    assert not r.stats["holes"], r.stats["holes"]
    return r.java


def test_group_with_odo_table_reads_the_count(tmp_path):
    java = _translate(tmp_path, "MOVE LENGTH OF CA TO N")
    # 20 + 2 + 25 * 10 = 272 at most; the count's occurrences are what it holds
    assert (
        "BigDecimal.valueOf(272).subtract(BigDecimal.valueOf(10).multiply(BigDecimal.valueOf(25).subtract(" in java
    ), java


def test_fixed_group_keeps_its_declared_size(tmp_path):
    java = _translate(tmp_path, "MOVE LENGTH OF FIXED TO N")
    assert "BigDecimal.valueOf(7)" in java, java
