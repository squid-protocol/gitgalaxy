"""#10822: a data-area operand of an MQI CALL or a CBLTDLI CALL stays typed: packed into its bytes for the call, and read
back after it when the call may write it (the DL/I function and SSAs are only read; the PCB is IMS's). The proofs of the
CardDemo MQ and DL/I cases show the typed port still equals the oracle."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

MQ = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. MQTYPED.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HCONN               PIC S9(9) BINARY VALUE 0.
       01 WS-COMPCODE            PIC S9(9) BINARY VALUE 0.
       01 WS-REASON              PIC S9(9) BINARY VALUE 0.
       01 WS-QMGR                PIC X(48) VALUE "CSQ1".
       01 WS-CODES.
          05 WS-OPTIONS          PIC S9(9) BINARY VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           CALL "MQCONN" USING WS-QMGR WS-HCONN WS-COMPCODE WS-REASON
           DISPLAY WS-QMGR WS-HCONN WS-COMPCODE WS-REASON
           GOBACK.
"""

DLI = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. DLITYPED.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 FUNC-GN                PIC X(4) VALUE "GN  ".
       01 WS-SSA                 PIC X(9) VALUE "DEPT     ".
       01 WS-AREA                PIC X(20).
       LINKAGE SECTION.
       01 DBPCB.
          05 DBNAME              PIC X(8).
          05 FILLER              PIC X(2).
          05 STATUS-CODE         PIC X(2).
       PROCEDURE DIVISION.
       MAIN-PARA.
           ENTRY "DLITCBL" USING DBPCB.
           CALL "CBLTDLI" USING FUNC-GN DBPCB WS-AREA WS-SSA
           DISPLAY WS-AREA WS-SSA FUNC-GN
           GOBACK.
"""


def _translate(tmp_path: Path, name: str, src: str) -> P.Translation:
    f = tmp_path / f"{name}.cbl"
    f.write_text(src)
    return P.translate(f, [], STUB, "com.example", project=tmp_path, typed=True, groups=True, style="structured")


def test_mq_operands_stay_typed_and_are_read_back_after_the_call(tmp_path):
    res = _translate(tmp_path, "MQTYPED", MQ)
    assert {"WS-HCONN", "WS-COMPCODE", "WS-REASON", "WS-QMGR"} <= set(res.stats["lift_reasons"])
    java = res.java
    call = java.index("BatchMq.mqconn(pack_wsQmgr(), pack_wsHconn(), pack_wsCompcode(), pack_wsReason());")
    for name in ("wsQmgr", "wsHconn", "wsCompcode", "wsReason"):
        assert java.index(f"unpack_{name}();", call) > call


def test_a_dli_call_reads_back_only_the_io_area(tmp_path):
    res = _translate(tmp_path, "DLITYPED", DLI)
    assert {"FUNC-GN", "WS-SSA", "WS-AREA"} <= set(res.stats["lift_reasons"])
    java = res.java
    call = java.index("DetDli.call(pack_funcGn(), ")
    line = java[call : java.index("\n", call)]
    assert "pack_wsArea(), pack_wsSsa());" in line
    assert java.index("unpack_wsArea();", call) > call
    assert "unpack_funcGn();" not in java[call:] and "unpack_wsSsa();" not in java[call:]
