"""#10822: a typed `X` item that an EXEC CICS command writes through INTO (READ, READQ TS/TD, RETRIEVE, CONVERSE,
RECEIVE, GET CONTAINER, WEB RECEIVE / CONVERSE, DOCUMENT RETRIEVE) stays typed: packed into its bytes before the
command, whatever its outcome, and read back before the command's RESP store or HANDLE jump."""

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


# The other commands that write an INTO area, a plain alias, a reference-modified area and a typed number.
MORE = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-RET                 PIC X(10) VALUE SPACES.
       01 WS-CNV                 PIC X(10) VALUE SPACES.
       01 WS-RCV                 PIC X(10) VALUE SPACES.
       01 WS-CON                 PIC X(10) VALUE SPACES.
       01 WS-WRC                 PIC X(10) VALUE SPACES.
       01 WS-WCV                 PIC X(10) VALUE SPACES.
       01 WS-DOC                 PIC X(10) VALUE SPACES.
       01 WS-BASE                PIC X(10) VALUE SPACES.
       01 WS-ALT REDEFINES WS-BASE PIC X(10).
       01 WS-MOD                 PIC X(10) VALUE SPACES.
       01 WS-NUM                 PIC 9(4) VALUE 0.
       01 WS-FROM                PIC X(4) VALUE "HELO".
       01 WS-TOKEN               PIC X(16) VALUE SPACES.
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       01 WS-LEN                 PIC S9(4) COMP VALUE 10.
       01 WS-FLEN                PIC S9(8) COMP VALUE 10.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS RETRIEVE INTO(WS-RET) LENGTH(WS-LEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-RET
           EXEC CICS CONVERSE FROM(WS-FROM) INTO(WS-CNV)
               TOLENGTH(WS-LEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-CNV
           EXEC CICS RECEIVE INTO(WS-RCV) LENGTH(WS-LEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-RCV
           EXEC CICS GET CONTAINER("C1") CHANNEL("CH") INTO(WS-CON)
               FLENGTH(WS-FLEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-CON
           EXEC CICS WEB RECEIVE INTO(WS-WRC) LENGTH(WS-FLEN)
               MAXLENGTH(10) RESP(WS-RESP) END-EXEC
           DISPLAY WS-WRC
           EXEC CICS WEB CONVERSE SESSTOKEN(WS-TOKEN) GET
               INTO(WS-WCV) TOLENGTH(WS-FLEN) MAXLENGTH(10)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-WCV
           EXEC CICS DOCUMENT RETRIEVE DOCTOKEN(WS-TOKEN) INTO(WS-DOC)
               MAXLENGTH(10) LENGTH(WS-FLEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-DOC
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-ALT)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-BASE
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-MOD(2:4))
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-MOD
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-NUM)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-NUM
           EXEC CICS RETURN END-EXEC.
"""
ITEMS = ("wsRet", "wsCnv", "wsRcv", "wsCon", "wsWrc", "wsWcv", "wsDoc", "wsBase", "wsMod")


def _translate(tmp_path: Path, source: str = SRC) -> P.Result:
    src = tmp_path / "QRD.cbl"
    src.write_text(source, encoding="utf-8")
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


def _packed_first(java: str, item: str) -> bool:
    """`pack_item();` as its own statement, at the method's level (no `if` around it), before the runtime call."""
    return re.search(rf"\n( +)pack_{item}\(\);\n(?:\1\S[^\n]*\n)*?\1\S[^\n]*\btask\.", java) is not None


def test_the_area_is_packed_before_the_command_whatever_its_outcome(tmp_path: Path) -> None:
    """A command that moves no data (NOTFND, QIDERR ...) still reads the area back: its bytes must hold the typed value."""
    java = _translate(tmp_path).java
    for item in ("wsTs", "wsTd", "wsRec"):
        assert _packed_first(java, item), item


def test_every_into_command_keeps_its_area_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, MORE)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-RET", "WS-CNV", "WS-RCV", "WS-CON", "WS-WRC", "WS-WCV", "WS-DOC", "WS-BASE", "WS-MOD"} <= reasons
    assert "pack_wsNum()" not in res.java  # (a typed number that receives text stays bytes)
    for item in ITEMS:
        assert _packed_first(res.java, item), item
        assert re.search(rf"unpack_{item}\(\);\n\s+Cobol\.store\(eibresp,", res.java), item
    assert "packed_wsAlt()" in res.java  # (the plain alias's operand; its holder is what is packed and read back)
