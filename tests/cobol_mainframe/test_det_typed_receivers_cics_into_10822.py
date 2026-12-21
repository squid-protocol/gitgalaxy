"""#10822: a typed `X` item that an EXEC CICS READ / READQ TS / READQ TD writes through INTO stays typed: packed into its
bytes as the command's operand, read back before the command's RESP store or HANDLE jump."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class QrdService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)

SRC = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-QNAME               PIC X(8) VALUE "MYQUEUE".
       01 WS-TS                  PIC X(12) VALUE SPACES.
       01 WS-TD                  PIC X(6) VALUE SPACES.
       01 WS-REC                 PIC X(10) VALUE SPACES.
       01 WS-KEY                 PIC X(4) VALUE "K001".
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       01 WS-LEN                 PIC S9(4) COMP VALUE 12.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS READQ TS QUEUE(WS-QNAME)
               INTO(WS-TS) LENGTH(WS-LEN) ITEM(1)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-TS
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-TD)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-TD
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-KEY) RESP(WS-RESP) END-EXEC
           DISPLAY WS-REC
           EXEC CICS RETURN END-EXEC.
"""


def _translate(tmp_path: Path) -> P.Result:
    src = tmp_path / "QRD.cbl"
    src.write_text(SRC, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    return P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")


def test_cics_into_items_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path)
    reasons = set(res.stats["lift_reasons"])  # (an item used through its bytes is dropped from it)
    assert {"WS-TS", "WS-TD", "WS-REC"} <= reasons


def test_the_unpack_runs_before_the_outcome(tmp_path: Path) -> None:
    java = _translate(tmp_path).java
    for item in ("wsTs", "wsTd", "wsRec"):
        # packed as the operand, unpacked once, and before the command's EIBRESP store
        assert f"pack_{item}()" in java
        assert re.search(rf"unpack_{item}\(\);\n\s+Cobol\.store\(eibresp,", java), item
