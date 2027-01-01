"""#10906 (proto `ports`): the det port puts each external command (EXEC CICS, EXEC SQL, DL/I, MQI, file verbs) behind a
port interface, the adapter holding the exact command Java. Switch off, the output does not change."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import ports as ports_mod
from gitgalaxy.tools.cobol_to_java.det import program as P


STUB = (
    "package com.example.service;\nimport com.example.cics.CicsTask;\n"
    "public class Prt10906Service {\n    public void runTask(CicsTask task) {}\n}\n"
)

COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PRT10906.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-KEY                PIC X(10) VALUE SPACES.
       01 WS-REC                PIC X(80) VALUE SPACES.
       01 WS-CA                 PIC X(20) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS READ FILE('CUSTFILE') INTO(WS-REC)
                RIDFLD(WS-KEY) UPDATE
           END-EXEC
           EXEC CICS REWRITE FILE('CUSTFILE') FROM(WS-REC)
           END-EXEC
           EXEC CICS WRITE FILE('CUSTFILE') FROM(WS-REC)
                RIDFLD(WS-KEY)
           END-EXEC
           EXEC CICS DELETE FILE('CUSTFILE')
           END-EXEC
           EXEC CICS STARTBR FILE('CUSTFILE') RIDFLD(WS-KEY)
           END-EXEC
           EXEC CICS READNEXT FILE('CUSTFILE') INTO(WS-REC)
                RIDFLD(WS-KEY)
           END-EXEC
           EXEC CICS READPREV FILE('CUSTFILE') INTO(WS-REC)
                RIDFLD(WS-KEY)
           END-EXEC
           EXEC CICS ENDBR FILE('CUSTFILE')
           END-EXEC
           EXEC CICS LINK PROGRAM('SUBPROG') COMMAREA(WS-CA)
                LENGTH(20)
           END-EXEC
           EXEC CICS LINK PROGRAM('SUBPROG')
           END-EXEC
           EXEC CICS RETURN
           END-EXEC.
"""

KW = {"typed": True, "groups": True, "style": "structured"}


def _translate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proto: str | None) -> str:
    if proto is None:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")  # (#10900: the emitter's shape)
    else:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", proto)
    src = tmp_path / "PRT10906.cbl"
    src.write_text(COBOL, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/example").mkdir(parents=True, exist_ok=True)
    return P.translate(src, [], STUB, "com.example", {}, tmp_path / "proj", **KW).java


def test_switch_off_has_no_ports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for proto in ("-ports", "ports,-ports", "variants,-ports"):  # (#10913: unset is on in the structured style)
        java = _translate(tmp_path, monkeypatch, proto)
        assert "CicsPorts" not in java and "ports." not in java


def test_a_numbered_repeat_never_takes_the_name_of_a_target_spelled_so() -> None:
    """#10913: containers ALPHA2, ALPHA, ALPHA gave two methods named getContainerAlpha2 (cruc-ca-channel-browse)."""
    ports = ports_mod.Ports()
    for target, line in (("ALPHA2", "  a();"), ("ALPHA", "  b();"), ("ALPHA", "  c();")):
        ports.dli("GET CONTAINER", target, [line], "  ")
    assert [n for n, _, _ in ports.methods] == ["getContainerAlpha2", "getContainerAlpha", "getContainerAlpha3"]


def test_every_file_control_verb_and_link_is_a_port(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _translate(tmp_path, monkeypatch, "ports")
    names = re.findall(r"^        (?:\w+ )?(\w+)\(\);$", java.split("interface CicsPorts {")[1].split("}")[0], re.M)
    assert names == [
        "readCustfile",
        "rewriteCustfile",
        "writeCustfile",
        "deleteCustfile",
        "startbrCustfile",
        "readnextCustfile",
        "readprevCustfile",
        "endbrCustfile",
        "linkSubprog",
        "linkSubprog2",
    ]
    for n in names:
        assert re.search(rf"\bports\.{n}\(\);", java), n  # one call site each
        assert re.search(rf"public \w+ {n}\(\) \{{", java), n  # and the adapter method
    assert "private final CicsPorts ports = new CicsAdapter();" in java


def test_a_link_stays_a_real_link_and_returns_its_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _translate(tmp_path, monkeypatch, "ports")
    adapter = java.split("class CicsAdapter")[1]
    assert (
        "task.link(" in adapter
        and "task.link(" not in java.split("class CicsAdapter")[0].split("interface CicsPorts")[0]
    )
    assert re.search(r"String (lr\d*) = ports\.linkSubprog\(\);", java)  # the result the call site reads after it


def test_the_adapter_holds_the_command_java_the_switch_off_output_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    off = _translate(tmp_path, monkeypatch, "-ports")
    on = _translate(tmp_path, monkeypatch, "ports")
    on_body = {ln.strip() for ln in on.splitlines()}
    # every statement line of the old method is still in the new class (moved into an adapter body, not dropped)
    missing = [
        ln for ln in off.splitlines() if ln.strip().startswith(("task.", "DetCics.")) and ln.strip() not in on_body
    ]
    assert not missing, missing[:3]


def test_a_command_that_leaves_the_method_stays_inline() -> None:
    p = ports_mod.Ports()
    cmd = ["        if (x) {", "            return GOTO;", "        }"]
    assert p.wrap("EXEC CICS READ FILE('F') INTO(X)", cmd, "        ") == cmd
    assert p.skipped == 1 and not p.methods
    # what precedes the statement that leaves moves; the whole statement, nested lines and all, stays
    moved = ["        Cobol.move(a, b);", *cmd]
    assert p.wrap("EXEC CICS UNLOCK FILE('F')", moved, "        ") == ["        ports.unlockF();", *cmd]
    # a typed-group pack token is named in the body, and the call is marked so the call site still packs around it
    tok = ["        x(\x00PACK:g\x00);"]
    [call] = p.wrap("EXEC CICS WRITE FILE('F') FROM(X)", tok, "        ")
    name = ports_mod.CALL_MARK.search(call)[1]
    assert p.packs[name] == ("\x00PACK:g\x00", ["            x(g);"])
    assert p.skipped == 1


def test_the_abend_exit_tail_stays_at_the_call_site() -> None:
    p = ports_mod.Ports()
    cmd = [
        "        Cobol.move(a, b);",
        "        String exit1 = task.abendExit();",
        "        if (exit1 != null) return GOTO;",
    ]
    out = p.wrap("EXEC CICS DELETE FILE('F')", cmd, "        ")
    assert out == ["        ports.deleteF();", cmd[1], cmd[2]]
    assert p.methods == [("deleteF", "void", ["            Cobol.move(a, b);"])]


def test_names_repeat_with_a_suffix_and_other_verbs_are_untouched() -> None:
    p = ports_mod.Ports()
    line = ["        a();"]
    assert p.wrap("EXEC CICS READ FILE('F')", line, "        ") == ["        ports.readF();"]
    assert p.wrap("EXEC CICS READ FILE('F')", line, "        ") == ["        ports.readF2();"]
    assert p.wrap("EXEC CICS READ FILE(WS-FILE)", line, "        ") == ["        ports.read();"]
    assert p.wrap("EXEC CICS SEND MAP('M')", line, "        ") == ["        ports.sendMapM();"]
    for flow in ("HANDLE ABEND LABEL(X)", "IGNORE CONDITION ERROR", "RETURN", "XCTL PROGRAM('P')", "ABEND"):
        assert p.wrap(f"EXEC CICS {flow} END-EXEC", line, "        ") == line, flow  # control flow: the rules' own
    assert not p.skipped
    assert p.wrap("EXEC SQL SELECT 1", line, "        ") == line  # EXEC SQL goes through `sql`


# -- slice 2: EXEC SQL and native file I/O --------------------------------------------------------------

SQL = [  # (statement, the generated repository method's parameters, the port it becomes)
    ("SELECT V INTO :WS-V FROM SCH.ITEMS WHERE K = :WS-K", "k = :WS-K", "selectItems"),
    ("INSERT INTO ITEMS (K, V) VALUES (:WS-K, :WS-V)", "k = :WS-K, v = :WS-V", "insertItems"),
    ("UPDATE ITEMS SET V = :WS-V WHERE K = :WS-K", "v = :WS-V, k = :WS-K", "updateItems"),
    ("DELETE FROM ITEMS WHERE K = :WS-K", "k = :WS-K", "deleteItems"),
    ("OPEN C1", "", "openC1"),
    ("FETCH C1 INTO :WS-V", "", "fetchC1"),
    ("CLOSE C1", "", "closeC1"),
    ("COMMIT", "", "commit"),
    ("ROLLBACK", "", "rollback"),
]


def _program(name: str, data: str, proc: str, files: str = "") -> str:
    env = f"       ENVIRONMENT DIVISION.\n       INPUT-OUTPUT SECTION.\n       FILE-CONTROL.\n{files}" if files else ""
    return (
        "       IDENTIFICATION DIVISION.\n"
        f"       PROGRAM-ID. {name}.\n{env}       DATA DIVISION.\n{data}"
        f"       PROCEDURE DIVISION.\n       MAIN-PARA.\n{proc}           GOBACK.\n"
    )


def _sql_translate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proto: str | None, whenever: str = "") -> str:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", ",".join(filter(None, [proto, "-lean"])))  # (#10900: the emitter's shape)
    data = (
        "       WORKING-STORAGE SECTION.\n       01 WS-K                  PIC X(10).\n"
        "       01 WS-V                  PIC X(10).\n           EXEC SQL INCLUDE SQLCA END-EXEC.\n"
        "           EXEC SQL DECLARE C1 CURSOR FOR SELECT V FROM ITEMS END-EXEC.\n"
    )
    proc = whenever + "".join(
        f"           EXEC SQL\n               {stmt}\n           END-EXEC\n" for stmt, _, _ in SQL
    )
    text = _program("SQL10906", data, proc)
    source = [ln.strip() for ln in text.splitlines()]
    lines = {stmt: source.index(stmt) for stmt, _, _ in SQL}
    src = tmp_path / "SQL10906.cbl"
    src.write_text(text, encoding="utf-8")
    repo = tmp_path / "proj/src/main/java/com/example/repository/db2"
    repo.mkdir(parents=True, exist_ok=True)
    cursor = f"OPEN at line {lines['OPEN C1']}, FETCH at line {lines['FETCH C1 INTO :WS-V']}, CLOSE at line "
    cursor += str(lines["CLOSE C1"])
    methods = [
        f"/** EXEC SQL DECLARE CURSOR at SQL10906.cbl:1 (SQL10906, select).\n * {cursor} */\npublic int cur() {{}}"
    ]
    for i, (stmt, params, _) in enumerate(SQL[:4]):
        methods.append(
            f"/** EXEC SQL {stmt.split()[0]} at SQL10906.cbl:{lines[stmt]} (SQL10906, access).\n"
            f" *  Parameters: {params}. */\npublic int m{i}(Map<String, ?> params) {{}}"
        )
    (repo / "ItemsRepository.java").write_text("\n".join(methods), encoding="utf-8")
    stub = STUB.replace("Prt10906", "Sql10906")
    result = P.translate(src, [], stub, "com.example", {}, tmp_path / "proj", **KW)
    assert not result.stats["holes"], result.stats["holes"]
    return result.java


def _interface(java: str, name: str) -> list[str]:
    return re.findall(
        r"^        [\w.]+(?:<[^()]*>)? (\w+)\(\);$", java.split(f"interface {name} {{")[1].split("\n    }")[0], re.M
    )


def _rules(java: str, family: str) -> str:
    """The rules code: what follows the adapter's field (the adapters are emitted before the PROCEDURE DIVISION)."""
    return java.split(f"= new {family}Adapter();")[1]


def _adapter_statements(java: str) -> set[str]:
    return {ln.strip() for ln in java.splitlines()}


def test_every_sql_statement_is_a_port(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    off = _sql_translate(tmp_path, monkeypatch, "-ports")
    on = _sql_translate(tmp_path, monkeypatch, "ports")
    assert "SqlPorts" not in off and "sqlPorts" not in off
    names = [n for _, _, n in SQL]
    assert _interface(on, "SqlPorts") == names
    for n in names:
        assert len(re.findall(rf"\bsqlPorts\.{n}\(\);", on)) == 1, n
    moved = [ln for ln in off.splitlines() if "DetSql." in ln and not ln.startswith("import")]
    assert moved and not [ln for ln in moved if ln.strip() not in _adapter_statements(on)]
    rules = _rules(on, "Sql")
    assert not re.search(r"DetSql\.(update|selectOne|fetch|open|close|commit|rollback)\(", rules)
    for n in names:  # SQLCA is a typed group: packed before the call and unpacked after it, at the call site
        assert re.search(rf"pack_sqlca\(\);\s+sqlPorts\.{n}\(\);\s+unpack_sqlca\(\);", rules), n
    assert "\x00" not in on


def test_a_whenever_test_stays_at_the_call_site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _sql_translate(
        tmp_path, monkeypatch, "ports", "           EXEC SQL WHENEVER SQLERROR GO TO MAIN-PARA END-EXEC\n"
    )
    rules = _rules(java, "Sql")
    assert re.search(r"sqlPorts\.commit\(\);\s+if \(java\.nio\.ByteBuffer", rules)
    assert "getInt() < 0" not in java.split("class SqlAdapter")[1].split("= new SqlAdapter();")[0]


def _file_translate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proto: str | None) -> str:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", ",".join(filter(None, [proto, "-lean"])))  # (#10900: the emitter's shape)
    files = (
        "           SELECT OUTF ASSIGN TO OUTF ORGANIZATION IS SEQUENTIAL\n               FILE STATUS IS WS-ST.\n"
        "           SELECT KSDS ASSIGN TO KSDS ORGANIZATION IS INDEXED\n               ACCESS MODE IS RANDOM\n"
        "               RECORD KEY IS K-KEY FILE STATUS IS WS-ST.\n"
    )
    data = (
        "       FILE SECTION.\n       FD  OUTF.\n       01  O-REC                PIC X(80).\n"
        "       FD  KSDS.\n       01  K-REC.\n           05 K-KEY             PIC X(10).\n"
        "           05 K-DATA            PIC X(70).\n"
        "       WORKING-STORAGE SECTION.\n       01 WS-ST                 PIC XX.\n"
        "       01 WS-LINE               PIC X(80).\n"
    )
    proc = (
        "           OPEN OUTPUT OUTF I-O KSDS\n"
        "           WRITE O-REC FROM WS-LINE\n"
        "           READ KSDS INTO WS-LINE\n"
        "           READ KSDS INVALID KEY DISPLAY 'NO'\n               NOT INVALID KEY DISPLAY 'YES'\n           END-READ\n"
        "           REWRITE K-REC INVALID KEY DISPLAY 'BAD'\n           END-REWRITE\n"
        "           WRITE K-REC\n"
        "           CLOSE OUTF KSDS\n"
    )
    src = tmp_path / "FIL10906.cbl"
    src.write_text(_program("FIL10906", data, proc, files), encoding="utf-8")
    batch = tmp_path / "proj/src/main/java/com/example/batch"
    batch.mkdir(parents=True, exist_ok=True)
    (batch / "CobolFiles.java").write_text("package com.example.batch;\n", encoding="utf-8")  # a batch estate
    stub = STUB.replace("Prt10906", "Fil10906").replace(
        "    public void runTask",
        "    /** DSN as BATCH SELECT KSDS at FIL10906.cbl:3 */\n    KsdsRepository ksds;\n"
        "    Object find() { return KsdsRepository.class; }\n    Object b() { return KsdsRepository.of(); }\n"
        "    public void runTask",
    )
    result = P.translate(src, [], stub, "com.example", {}, tmp_path / "proj", **KW)
    assert not result.stats["holes"], result.stats["holes"]
    return result.java


def test_every_file_verb_is_a_port_and_a_phrase_reads_its_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    off = _file_translate(tmp_path, monkeypatch, "-ports")
    on = _file_translate(tmp_path, monkeypatch, "ports")
    assert "FilePorts" not in off and "filePorts" not in off
    assert _interface(on, "FilePorts") == [
        "openOutf",
        "openKsds",
        "writeOutf",
        "readKsds",
        "readKsds2",
        "rewriteKsds",
        "writeKsds",
        "closeOutf",
        "closeKsds",
    ]
    rules = _rules(on, "File")
    for n in ("readKsds2", "rewriteKsds"):  # a phrase tests the status the port returns
        st = re.search(rf"String (st\d+) = filePorts\.{n}\(\);", rules)
        assert st and f'{st.group(1)}.equals("23")' in rules, n
    assert re.search(r"^\s*filePorts\.readKsds\(\);", rules, re.M)  # no phrase: nothing to return
    moved = [ln for ln in off.splitlines() if ln.strip().startswith("String st")]
    assert moved and not [ln for ln in moved if ln.strip() not in _adapter_statements(on)]


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("EXEC SQL FETCH NEXT ROWSET FROM C1 FOR 5 ROWS INTO :A END-EXEC", "fetchC1"),
        ("EXEC SQL FETCH PRIOR C1 INTO :A END-EXEC", "fetchC1"),
        ("EXEC SQL FETCH BEFORE C1 END-EXEC", "fetchC1"),
        ("EXEC SQL SELECT ' FROM X' INTO :A FROM T END-EXEC", "selectT"),
        ("EXEC SQL DELETE ITEMS WHERE CURRENT OF C1 END-EXEC", "deleteItems"),
        ("EXEC SQL SET :A = CURRENT DATE END-EXEC", "set"),
        ("EXEC SQL EXECUTE IMMEDIATE 'INSERT INTO T VALUES (1)' END-EXEC", "execute"),
    ],
)
def test_a_sql_port_is_named_for_its_cursor_or_table(text: str, name: str) -> None:
    p = ports_mod.Ports()
    assert p.sql(text, ["a();"], 1, "") == [f"sqlPorts.{name}();"]


def test_a_lambda_return_moves_but_a_real_return_does_not() -> None:
    p = ports_mod.Ports()
    positioned = ["DetSql.updateCurrent(rid -> { m.put(k, rid); return repo.del(m); }, CS);"]
    assert p.sql("EXEC SQL DELETE FROM T END-EXEC", positioned, 1, "") == ["sqlPorts.deleteT();"]
    leaves = ["a();", "return GOTO;"]
    assert p.file("OPEN", "F", leaves, "") == leaves
    assert p.sql("EXEC SQL COMMIT END-EXEC", [], 0, "") == []
    assert p.skipped == 1


# -- slice 3: the other EXEC CICS commands, DL/I and MQ -------------------------------------------------

COMMANDS = [  # (command, the port it becomes)
    ("SEND TEXT FROM(WS-REC) LENGTH(80) ERASE", "sendText"),
    ("WRITEQ TS QUEUE('TSQ1') FROM(WS-REC)", "writeqTsTsq1"),
    ("READQ TS QUEUE('TSQ1') INTO(WS-REC) ITEM(WS-N)", "readqTsTsq1"),
    ("DELETEQ TS QUEUE('TSQ1')", "deleteqTsTsq1"),
    ("WRITEQ TD QUEUE('CSSL') FROM(WS-REC)", "writeqTdCssl"),
    ("ASKTIME ABSTIME(WS-T)", "asktime"),
    ("FORMATTIME ABSTIME(WS-T) YYYYMMDD(WS-KEY)", "formattime"),
    ("ASSIGN APPLID(WS-APPL)", "assign"),
    ("SYNCPOINT", "syncpoint"),
    ("SYNCPOINT ROLLBACK", "syncpointRollback"),
    ("START TRANSID('TR01') FROM(WS-REC)", "startTr01"),
    ("PUT CONTAINER('BOX') CHANNEL('CH') FROM(WS-REC)", "putContainerBox"),
]


def _commands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proto: str | None, resp: str) -> str:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", ",".join(filter(None, [proto, "-lean"])))  # (#10900: the emitter's shape)
    data = (
        "       WORKING-STORAGE SECTION.\n       01 WS-KEY                PIC X(10).\n"
        "       01 WS-REC                PIC X(80).\n       01 WS-APPL               PIC X(8).\n"
        "       01 WS-N                  PIC S9(4) COMP.\n       01 WS-T                  PIC S9(15) COMP-3.\n"
        "       01 WS-RESP               PIC S9(8) COMP.\n"
    )
    proc = "".join(  # (ASKTIME takes no RESP in this translator)
        f"           EXEC CICS {c}\n               {'' if c.startswith('ASKTIME') else resp}\n           END-EXEC\n"
        for c, _ in COMMANDS
    )
    if not resp:  # a HANDLE label makes each command's condition a jump out of the paragraph
        proc = "           EXEC CICS HANDLE CONDITION ERROR(MAIN-PARA) END-EXEC\n" + proc
    src = tmp_path / "CMD10906.cbl"
    src.write_text(_program("CMD10906", data, proc), encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/example").mkdir(parents=True, exist_ok=True)
    stub = STUB.replace("Prt10906", "Cmd10906")
    result = P.translate(src, [], stub, "com.example", {}, tmp_path / "proj", **KW)
    assert not result.stats["holes"], result.stats["holes"]
    return result.java


@pytest.mark.parametrize("resp", ["", "RESP(WS-RESP)", "NOHANDLE"])
def test_every_other_cics_command_is_a_port(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, resp: str) -> None:
    off = _commands(tmp_path, monkeypatch, "-ports", resp)
    on = _commands(tmp_path, monkeypatch, "ports", resp)
    assert "CicsPorts" not in off and "ports." not in off
    rules = _rules(on, "Cics")
    called = re.findall(r"\bports\.(\w+)\(\);", rules)
    assert [re.sub(r"\d$", "", n) for n in called] == [re.sub(r"\d$", "", n) for _, n in COMMANDS], called
    assert not re.search(r"\btask\.(?!abendExit|ended|rcode)\w+\(", rules.split("void mainPara")[-1])
    # every task / DetCics statement of the switch-off output is still in the class
    moved = [ln for ln in off.splitlines() if ln.strip().startswith(("task.", "DetCics."))]
    assert moved and not [ln for ln in moved if ln.strip() not in _adapter_statements(on)]
    if not resp:  # the condition's jump (a throw, or a return) is the rules' control flow: it stays with them
        assert "int to = condition(" in rules
        assert "int to = condition(" not in on.split("class CicsAdapter")[1].split("= new CicsAdapter();")[0]


def test_dli_calls_and_exec_dli_are_ports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_det_dli as dli

    batch = dli._program(["    CALL 'CBLTDLI' USING FN PCB1 IOA", "    CALL 'CBLTDLI' USING FN PCB2 IOA SSA"])
    cics = dli._cics_program(
        [
            "    EXEC DLI SCHD PSB((PSB-NAME)) END-EXEC",
            "    EXEC DLI GU USING PCB(1) SEGMENT(S1) INTO(IOA) END-EXEC",
            "    EXEC DLI TERM END-EXEC",
        ]
    )
    for translate, src, names, call in (
        (dli._translate, batch, ["cbltdliPcb1", "cbltdliPcb2"], "DetDli.call("),
        (dli._translate_cics, cics, ["dliSchd", "dliGuS1", "dliTerm"], "DetDli."),
    ):
        monkeypatch.setenv("GITGALAXY_DET_PROTO", "-ports")
        off = translate(tmp_path, src)
        monkeypatch.setenv("GITGALAXY_DET_PROTO", "ports,-lean")
        on = translate(tmp_path, src)
        assert not on.stats["holes"], on.stats["holes"]
        assert "DliPorts" not in off.java
        assert _interface(on.java, "DliPorts") == names
        rules = _rules(on.java, "Dli")
        assert re.findall(r"\bdliPorts\.(\w+)\(\);", rules) == names
        assert call not in rules.replace("DetDli.enter", "").replace("DetDli.leave", "")


def test_mq_calls_are_ports() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_det_mq as tmq

    from gitgalaxy.tools.cobol_to_java.det import mq

    g, _ = tmq._gen(True)
    g.ports = ports_mod.Ports()
    calls = {
        "MQOPEN": ("HC", "OD", "OPT", "HO", "CC", "RC"),
        "MQCLOSE": ("HC", "HO", "OPT", "CC", "RC"),
    }
    for prog, args in calls.items():
        assert mq.call(g, prog, tmq._args(*args), "  ") == [f"  mqPorts.{prog.lower()}();"]
    members = "\n".join(g.ports.members())
    assert "interface MqPorts {" in members and "DetMq.mqopen(task, " in members
    for prog in sorted(mq.CALLS):  # every modelled MQI call takes the same path
        assert g.ports.mq(prog, [f"  DetMq.{prog.lower()}(task);"], "  ")[0].startswith("  mqPorts.")


def test_a_field_an_adapter_assigns_is_not_made_a_parameter() -> None:
    from gitgalaxy.tools.cobol_to_java.det import idiomatic

    java = "\n".join([
        "public class X {",
        "    private long wsResp;",
        "    private long wsLen;",
        "    private final class CicsAdapter implements CicsPorts {",
        "        public void getCounter() {",
        "            wsResp = 1L;",
        "        }",
        "    }",
        "    private void obtain() {",
        "        ports.getCounter();",
        "        if (wsResp == 0L && wsLen == 0L) {",
        "        }",
        "    }",
        "    private void run() {",
        "        obtain();",
        "    }",
        "}",
    ])  # fmt: skip
    out, changes = idiomatic.parameterize_leaf_methods(java)
    assert [c["params"] for c in changes] == [["wsLen"]] and "private void obtain(long wsLen) {" in out
