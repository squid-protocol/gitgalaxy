"""EXEC CICS SOAPFAULT CREATE (register X84, ASSUMED, oracle-unbacked, #6492): translated onto CicsTask.soapfaultCreate;
unsupported options (NATLANG, ROLE, FAULTCODE, ...) stay refused by name."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import program as P  # noqa: E402

STUB = (
    "package t.service;\n"
    "import t.cics.CicsTask;\n"
    "public class SfService {\n"
    "    public void runTask(CicsTask task) {}\n"
    "}\n"
)

PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. SFPROG.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-MSG   PIC X(30) VALUE 'Bad request'.
       01  WS-LEN   PIC S9(8) COMP VALUE 11.
       01  WS-DET   PIC X(20) VALUE 'field=amt'.
       01  WS-DLEN  PIC S9(8) COMP VALUE 9.
       01  WS-RESP  PIC S9(8) COMP.
       PROCEDURE DIVISION.
{body}
           GOBACK.
"""


def _translate(tmp_path, *body: str):
    src = tmp_path / "SFPROG.cbl"
    src.write_text(PROG.format(body="\n".join(f"           {b}" for b in body)), encoding="utf-8")
    project = tmp_path / "project"
    vsam = project / "src/main/java/t/entity/vsam"
    vsam.mkdir(parents=True, exist_ok=True)
    (vsam / "CobolRecords.java").write_text("package t.entity.vsam; public class CobolRecords {}\n", encoding="utf-8")
    return P.translate(src, [], STUB, "t", {}, project)


def test_soapfault_create_client_with_faultstring_and_detail(tmp_path):
    r = _translate(
        tmp_path,
        "EXEC CICS SOAPFAULT CREATE CLIENT",
        "    FAULTSTRING(WS-MSG) FAULTSTRLEN(WS-LEN)",
        "    DETAIL(WS-DET) DETAILLENGTH(WS-DLEN)",
        "    RESP(WS-RESP) END-EXEC",
    )
    assert r.stats["holes"] == []
    assert 'task.soapfaultCreate("CLIENT"' in r.java


def test_soapfault_create_server_without_detail(tmp_path):
    r = _translate(
        tmp_path,
        "EXEC CICS SOAPFAULT CREATE SERVER",
        "    FAULTSTRING(WS-MSG) FAULTSTRLEN(WS-LEN)",
        "    END-EXEC",
    )
    assert r.stats["holes"] == []
    assert 'task.soapfaultCreate("SERVER"' in r.java


@pytest.mark.parametrize(
    "body, why",
    [
        (["EXEC CICS SOAPFAULT CREATE CLIENT FAULTSTRING(WS-MSG)", "    NATLANG('en') END-EXEC"], "NATLANG"),
        (["EXEC CICS SOAPFAULT CREATE CLIENT FAULTSTRING(WS-MSG)", "    DETAIL(WS-DET) END-EXEC"], "DETAILLENGTH"),
        (["EXEC CICS SOAPFAULT CREATE FAULTSTRING(WS-MSG) END-EXEC"], "CLIENT"),
    ],
)
def test_soapfault_create_refuses_unmodelled_or_invalid_options(tmp_path, body, why):
    r = _translate(tmp_path, *body)
    assert len(r.stats["holes"]) == 1 and why in str(r.stats["holes"][0])
