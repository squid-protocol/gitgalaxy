"""#10822: a CICS operand the command only reads keeps a typed number typed (`Cics.read_field`): its bytes are packed
for the command and nothing is read back. An operand CICS writes stays bytes, and so does the storage a file WRITE /
REWRITE reads past FROM."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class CallerService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)


def _translate(tmp_path: Path, command: str, picture: str = "9(4)", operand: str = "WS-A") -> tuple[set[str], str]:
    """(the lifted items, the Java) of a program that adds to WS-A and WS-N, then runs `command` over `operand`."""
    src = tmp_path / "CALLER.cbl"
    lines = "".join(f"           {line}\n" for line in command.format(operand).split("\n"))
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. CALLER.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-KEY.\n"
        f"          05 WS-A                  PIC {picture}.\n"
        f"          05 WS-N                  PIC {picture}.\n"
        "       01 WS-TAB.\n          05 WS-ROW                PIC 9(4) OCCURS 3.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           ADD 1 TO WS-A WS-N WS-ROW(1)\n"
        f"           EXEC CICS\n{lines}           END-EXEC\n"
        "           ADD 1 TO WS-A WS-N\n           DISPLAY WS-A WS-N\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    (tmp_path / "OTHER.cbl").write_text(  # a callee that only reads its COMMAREA
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. OTHER.\n       DATA DIVISION.\n"
        "       LINKAGE SECTION.\n       01 DFHCOMMAREA             PIC X(8).\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           DISPLAY DFHCOMMAREA.\n           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    res = P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")
    assert not res.stats.get("holes")
    return set(res.stats["lift_reasons"]), res.java


READS = {
    "statustext": "WEB SEND FROM(WS-TAB) FROMLENGTH(2) STATUSCODE(200)\nSTATUSTEXT({0}) STATUSLEN(4)",
    "web-from": "WEB SEND FROM({0}) FROMLENGTH(4)",
    "writeq-ts": "WRITEQ TS QUEUE('Q') FROM({0}) LENGTH(4)",
    "writeq-td": "WRITEQ TD QUEUE('CSSL') FROM({0}) LENGTH(4)",
    "start": "START TRANSID('AB12') FROM({0})\nLENGTH(4)",
    "send-text": "SEND TEXT FROM({0})",
    "container": "PUT CONTAINER('C') CHANNEL('H') FROM({0})",
    "link": "LINK PROGRAM('OTHER') COMMAREA({0})",
}


@pytest.mark.parametrize("picture", ["9(4)", "S9(4)", "S9(5) COMP-3", "S9(4) COMP"])
@pytest.mark.parametrize("command", [READS["statustext"], READS["writeq-ts"]], ids=["statustext", "writeq"])
def test_a_number_of_any_usage_stays_typed(tmp_path: Path, command: str, picture: str) -> None:
    lifted, java = _translate(tmp_path, command, picture)
    assert "WS-A" in lifted
    assert "pack_" in java


@pytest.mark.parametrize("command", READS.values(), ids=READS.keys())
def test_every_command_that_only_reads_its_operand(tmp_path: Path, command: str) -> None:
    assert "WS-A" in _translate(tmp_path, command)[0]


def test_an_operand_cics_writes_is_assigned_as_before(tmp_path: Path) -> None:
    assert (
        "= Cobol.zoned(BigDecimal.valueOf(task.asktime())" in _translate(tmp_path, "ASKTIME ABSTIME({0})", "9(15)")[1]
    )


def test_a_text_cics_writes_into_a_number_stays_bytes(tmp_path: Path) -> None:
    command = (
        "WEB CONVERSE SESSTOKEN(WS-ROW(2)) GET\nINTO(WS-TAB) TOLENGTH(WS-ROW(3))\nSTATUSTEXT({0}) STATUSLEN(WS-ROW(3))"
    )
    assert "WS-A" not in _translate(tmp_path, command, "9(15)")[0]


def test_a_subscripted_operand_stays_bytes(tmp_path: Path) -> None:
    assert "WS-ROW" not in _translate(tmp_path, "WRITEQ TS QUEUE('Q') FROM({0})", operand="WS-ROW(1)")[0]


@pytest.mark.parametrize("verb", ["WRITE", "REWRITE"])
@pytest.mark.parametrize(("length", "typed"), [("", True), ("LENGTH(4)", True), ("LENGTH(8)", False)])
def test_a_file_write_past_from_keeps_the_neighbour_in_the_bytes(
    tmp_path: Path, verb: str, length: str, typed: bool
) -> None:
    ridfld = " RIDFLD(WS-ROW(2))" if verb == "WRITE" else ""
    lifted, _ = _translate(tmp_path, f"{verb} FILE('F') FROM({{0}}){ridfld}\n{length}")
    assert "WS-A" in lifted
    assert ("WS-N" in lifted) is typed
