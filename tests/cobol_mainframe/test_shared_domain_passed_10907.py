"""A program's own group that any I/O verb passes as one area is a record, adapter operation or not (#10907)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java import shared_domain as SD

STORAGE = [
    "01 ORDER-AREA.",
    "   03 ORD-ID   PIC X(8).",
    "   03 ORD-QTY  PIC 9(4).",
    "01 DB-PCB.",
    "   03 PCB-DBD  PIC X(8).",
    "01 ORDER-SSA.",
    "   03 SSA-SEG  PIC X(8).",
    "01 ORD-LINE.",
    "   05 FILLER   PIC X(20) VALUE ALL '-'.",
    "01 ORD-FLAG    PIC X.",
    "01 FUNC-GU     PIC X(4) VALUE 'GU'.",
]


def _seed(tmp_path: Path, *procedure: str) -> dict:
    lines = [
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. P0.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *STORAGE,
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        *(f"    {x}" for x in procedure),
        "    GOBACK.",
    ]
    (tmp_path / "P0.cbl").write_text("".join(f"       {x}\n" for x in lines), encoding="utf-8")
    plan, _ = SD.seed(tmp_path)
    assert not plan["unreadable"]
    assert not plan["adapters_unread"]
    return plan


def _records(plan: dict) -> list[str]:
    return [r["cobol"] for r in plan["records"]]


@pytest.mark.parametrize(
    "procedure",
    [
        pytest.param(["EXEC CICS GET CONTAINER('C')", " INTO(ORDER-AREA) END-EXEC"], id="get-container"),
        pytest.param(["EXEC CICS PUT CONTAINER('C')", " FROM(ORDER-AREA) END-EXEC"], id="put-container"),
        pytest.param(["EXEC CICS SEND TEXT", " FROM(ORDER-AREA) END-EXEC"], id="send-text"),
        pytest.param(["EXEC CICS RECEIVE", " INTO(ORDER-AREA) END-EXEC"], id="receive"),
        pytest.param(["EXEC CICS START TRANSID('T001')", " FROM(ORDER-AREA) END-EXEC"], id="start"),
        pytest.param(["EXEC CICS RETRIEVE", " INTO(ORDER-AREA) END-EXEC"], id="retrieve"),
        pytest.param(["EXEC CICS RETURN TRANSID('T001')", " COMMAREA(ORDER-AREA) END-EXEC"], id="return"),
        pytest.param(["EXEC DLI GU USING PCB(1)", " SEGMENT(ORDERSEG) INTO(ORDER-AREA) END-EXEC"], id="dli-into"),
        pytest.param(["EXEC DLI ISRT USING PCB(1)", " SEGMENT(ORDERSEG) FROM (ORDER-AREA) END-EXEC"], id="dli-from"),
        pytest.param(["CALL 'CBLTDLI' USING FUNC-GU DB-PCB", "     ORDER-AREA ORDER-SSA"], id="cbltdli"),
        pytest.param(["CALL 'AIBTDLI' USING FUNC-GU DB-PCB", "     ORDER-AREA"], id="aibtdli"),
    ],
)
def test_a_passed_group_is_a_record(tmp_path, procedure):
    plan = _seed(tmp_path, *procedure)
    assert _records(plan) == ["ORDER-AREA"]  # never the PCB or the SSA beside it
    assert plan["adapters"] == []  # a record, not a new adapter operation


@pytest.mark.parametrize(
    "procedure",
    [
        pytest.param(["EXEC CICS SEND MAP('M1') MAPSET('S1')", " FROM(ORDER-AREA) END-EXEC"], id="send-map"),
        pytest.param(["EXEC CICS RECEIVE MAP('M1') MAPSET('S1')", " INTO(ORDER-AREA) END-EXEC"], id="receive-map"),
        pytest.param(["EXEC CICS SEND TEXT", " FROM(ORD-FLAG) END-EXEC"], id="elementary"),
        pytest.param(["EXEC CICS SEND TEXT", " FROM(ORD-LINE) END-EXEC"], id="literal-line"),
        pytest.param(["CALL 'AUDIT' USING FUNC-GU DB-PCB", "     ORDER-AREA"], id="another-program"),
        pytest.param(["CALL 'CBLTDLI' USING FUNC-GU DB-PCB"], id="no-io-area"),
    ],
)
def test_what_is_no_passed_group(tmp_path, procedure):
    assert _records(_seed(tmp_path, *procedure)) == []
