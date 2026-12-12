"""#10906 (proto `ports`): the det port puts each EXEC CICS file control command and LINK behind a port interface, the
adapter holding the exact command Java. Switch off, the output does not change."""

from __future__ import annotations

import re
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
        monkeypatch.delenv("GITGALAXY_DET_PROTO", raising=False)
    else:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", proto)
    src = tmp_path / "PRT10906.cbl"
    src.write_text(COBOL, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/example").mkdir(parents=True, exist_ok=True)
    return P.translate(src, [], STUB, "com.example", {}, tmp_path / "proj", **KW).java


def test_switch_off_has_no_ports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for proto in (None, "", "variants"):
        java = _translate(tmp_path, monkeypatch, proto)
        assert "CicsPorts" not in java and "ports." not in java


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
    off = _translate(tmp_path, monkeypatch, None)
    on = _translate(tmp_path, monkeypatch, "ports")
    on_body = {ln.strip() for ln in on.splitlines()}
    # every statement line of the old method is still in the new class (moved into an adapter body, not dropped)
    missing = [
        ln for ln in off.splitlines() if ln.strip().startswith(("task.", "DetCics.")) and ln.strip() not in on_body
    ]
    assert not missing, missing[:3]


def test_a_command_that_leaves_the_method_stays_inline() -> None:
    p = ports_mod.Ports()
    cmd = ["        Cobol.move(a, b);", "        return GOTO;"]
    assert p.wrap("EXEC CICS READ FILE('F') INTO(X)", cmd, "        ") == cmd
    assert p.skipped == 1 and not p.methods
    # a typed-group pack token is resolved at the call site, so it cannot move either
    tok = ["        x(\x00PACK:g\x00);"]
    assert p.wrap("EXEC CICS WRITE FILE('F') FROM(X)", tok, "        ") == tok
    assert p.skipped == 2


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
    assert p.wrap("EXEC CICS SEND MAP('M')", line, "        ") == line
    assert p.wrap("EXEC SQL SELECT 1", line, "        ") == line
