"""#10921: the must-not-change contract of a det port (entry points, records, external effects with their lines)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

from gitgalaxy.tools.cobol_to_java.det import contract as K

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

CICS = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
      * EXEC CICS ABEND ABCODE('NOPE') END-EXEC.
       PROCEDURE DIVISION.
           EXEC CICS LINK PROGRAM('SUBPGM')
                COMMAREA(WS-AREA) LENGTH(100)
           END-EXEC.
           EXEC CICS READ FILE('ACCTFIL') INTO(WS-REC)
                RIDFLD(WS-KEY) UPDATE RESP(WS-RESP)
           END-EXEC.
           EXEC CICS WRITEQ TS QUEUE('QQ') FROM(WS-MSG) END-EXEC.
           EXEC CICS ABEND ABCODE('ABCD') END-EXEC.
"""

SQL = """\
       PROCEDURE DIVISION.
           EXEC SQL SELECT NAME INTO :WS-NAME
                FROM CUSTOMER WHERE ID = :WS-ID END-EXEC.
           EXEC SQL INSERT INTO T VALUES (:WS-ID, :WS-ID) END-EXEC.
"""

BATCH = """\
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ACCT-FILE ASSIGN TO ACCTFILE
               ORGANIZATION IS INDEXED
               ACCESS MODE IS SEQUENTIAL.
           SELECT OUT-FILE ASSIGN TO OUTFILE.
       PROCEDURE DIVISION.
           DISPLAY 'START OF EXECUTION'.
           DISPLAY 'ACCOUNT: ' ACCT-ID.
"""

JAVA = """\
public class Demo {
    public Demo() {
    }
    public void runTask() {
    }
    public Resp handleLink(Req request) {
    }
    public static void main(String[] a) {
    }
}
"""


def _by_kind(effects, kind):
    return [e for e in effects if e["kind"] == kind]


def test_cics_commands_keep_verb_options_and_line() -> None:
    eff = K.source_effects(CICS)
    assert [e["verb"] for e in eff] == ["LINK", "READ", "WRITEQ TS", "ABEND"]  # the commented ABEND is no effect
    link, read, wq, abend = eff
    assert link["line"] == 5 and link["options"]["PROGRAM"] == "'SUBPGM'" and link["options"]["LENGTH"] == "100"
    assert link["compared"] == ["PROGRAM", "LENGTH", "COMMAREA"]
    assert read["options"]["UPDATE"] is None and "RESP" in read["compared"]
    assert wq["options"]["QUEUE"] == "'QQ'"
    assert abend["line"] == 12 and abend["options"] == {"ABCODE": "'ABCD'"}


def test_sql_statement_kind_and_host_variables() -> None:
    sel, ins = K.source_effects(SQL)
    assert (sel["kind"], sel["statement"], sel["line"]) == ("sql", "SELECT", 2)
    assert sel["host_variables"] == ["WS-NAME", "WS-ID"]
    assert ins["statement"] == "INSERT" and ins["host_variables"] == ["WS-ID"]


def test_batch_files_and_sysout() -> None:
    eff = K.source_effects(BATCH)
    files = _by_kind(eff, "file")
    assert [(f["select"], f["assign"], f["organization"]) for f in files] == [
        ("ACCT-FILE", "ACCTFILE", "INDEXED"),
        ("OUT-FILE", "OUTFILE", "SEQUENTIAL"),
    ]
    assert [s["operand"] for s in _by_kind(eff, "sysout")] == ["'START OF EXECUTION'", "'ACCOUNT: ' ACCT-ID"]


def test_a_name_containing_display_is_no_sysout() -> None:
    src = "           PERFORM 1100-DISPLAY-ACCT-RECORD\n           PERFORM 9910-DISPLAY-IO-STATUS\n"
    assert K.source_effects(src) == []


def test_a_program_with_no_effects_has_empty_lists() -> None:
    assert K.source_effects("       PROCEDURE DIVISION.\n           GOBACK.\n") == []
    c = K.build_contract("Demo", "class Demo {}", "", "x.cbl")
    assert c["entry_points"] == [] and c["effects"] == [] and c["records"] == []
    assert "- none" in K.render_markdown(c)


def test_contract_entry_points_json_and_markdown_are_deterministic() -> None:
    layout = SimpleNamespace(type_name="Dfhcommarea", cobol_name="DFHCOMMAREA", section="LINKAGE", length=10,
                             fields=(SimpleNamespace(name="id", kind="text", offset=0, length=10),))  # fmt: skip
    c = K.build_contract("Demo", JAVA, CICS, "demo.cbl", (layout,))
    assert c["entry_points"] == ["void runTask()", "Resp handleLink(Req request)"]
    assert c["records"][0]["fields"] == [{"name": "id", "kind": "text", "offset": 0, "length": 10}]
    assert K.to_json(c) == K.to_json(K.build_contract("Demo", JAVA, CICS, "demo.cbl", (layout,)))
    assert json.loads(K.to_json(c))["schema_version"] == K.SCHEMA_VERSION
    md = K.render_markdown(c)
    assert "`Resp handleLink(Req request)`" in md
    assert "line 5: CICS `LINK` " in md and "PROGRAM('SUBPGM')" in md


def test_write_contract_writes_both_files(tmp_path: Path) -> None:
    import det_port

    src = tmp_path / "DEMO.cbl"
    src.write_text(CICS, encoding="utf-8")
    res = SimpleNamespace(service="Demo", java=JAVA, record_layouts=())
    det_port.write_contract(tmp_path / "port", res, src)
    assert json.loads((tmp_path / "port/contract/Demo.json").read_text(encoding="utf-8"))["source"] == "DEMO.cbl"
    assert (
        (tmp_path / "port/contract" / ("Demo." + "m" + "d"))
        .read_text(encoding="utf-8")
        .startswith("# Must-not-change contract")
    )
