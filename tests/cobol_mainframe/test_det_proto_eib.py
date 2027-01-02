"""Proto `eib` (#12842): DFHEIBLK fields as plain Java fields (long / String / BigDecimal), and where the block
keeps its bytes (ADDRESS EIB, ADDRESS OF DFHEIBLK, CALL passing DFHEIBLK, REDEFINES DFHEIBLK, EIBRCODE)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import house_idioms as HOUSE
from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class EibService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)


def _translate(tmp_path: Path, body: str, ws: str = "", monkeypatch: pytest.MonkeyPatch | None = None,
               proto: str = "eib,-lean", copy_dfhaid: bool = True) -> str:  # fmt: skip
    if monkeypatch is not None:
        monkeypatch.setenv("GITGALAXY_DET_PROTO", proto)
    src = tmp_path / "EIB.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. EIB.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        + ("       COPY DFHAID.\n" if copy_dfhaid else "")
        + "       01 WS-OUT PIC X(16) VALUE SPACES.\n"
        "       01 WS-NUM PIC S9(8) COMP VALUE 0.\n"
        "       01 WS-PKD PIC S9(7) COMP-3 VALUE 0.\n"
        "       01 WS-PTR USAGE POINTER.\n"
        + ws
        + "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        + body
        + "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True, exist_ok=True)
    return P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", style="structured", typed=True, groups=True).java


def test_eib_fields_lift_to_plain_java_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = (
        "           IF EIBCALEN = 0\n"
        "               MOVE EIBTRNID TO WS-OUT\n"
        "               MOVE EIBTRMID TO WS-OUT\n"
        "               MOVE EIBAID TO WS-OUT\n"
        "               MOVE EIBDATE TO WS-PKD\n"
        "               MOVE EIBTIME TO WS-PKD\n"
        "               MOVE EIBTASKN TO WS-PKD\n"
        "           END-IF.\n"
        "           EXEC CICS ASSIGN APPLID(WS-OUT) END-EXEC.\n"
        "           IF EIBRESP = 0 AND EIBRESP2 = 0\n"
        "               DISPLAY WS-OUT\n"
        "           END-IF.\n"
        "           EXEC CICS POST INTERVAL(0) END-EXEC.\n"
        "           MOVE EIBREQID TO WS-OUT.\n"
        "           EXEC CICS READ FILE('CUST') INTO(WS-OUT) RIDFLD(WS-OUT)\n"
        "               RESP(WS-NUM) END-EXEC.\n"
        "           MOVE EIBDS TO WS-OUT.\n"
    )
    java = _translate(tmp_path, body, monkeypatch=monkeypatch, proto="eib,-lean")
    assert "private long eibresp;" in java
    assert "private long eibresp2;" in java
    assert "private long eibcalen;" in java
    assert "private String eibtrnid;" in java
    assert "private String eibtrmid;" in java
    assert "private String eibaid;" not in java
    assert "private String eibds;" in java
    assert "private String eibreqid;" in java
    assert "private BigDecimal eibdate;" in java
    assert "private BigDecimal eibtime;" in java
    assert "private BigDecimal eibtaskn;" in java
    assert "eibresp = 0;" in java
    assert "eibresp2 = 0;" in java
    assert "eibtrnid = Cobol.fit(task.transid(), 4);" in java
    assert "eibcalen = Cobol.binary(BigDecimal.valueOf(calen), 4, true, false, CS);" in java
    assert 'eibdate = new BigDecimal("0");' in java
    assert 'eibtime = new BigDecimal("0");' in java
    assert 'eibtaskn = new BigDecimal("0");' in java
    assert "eibds = Cobol.fit(" in java
    assert "eibreqid = Cobol.fit(" in java
    assert re.search(r"// IF EIBCALEN = 0\n\s+if \(eibcalen == 0L\)", java), java
    assert "Cobol.store(eibresp," not in java


def test_eibrcode_stays_bytes_while_other_eib_fields_lift(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = (
        "           EXEC CICS READ FILE('CUST') INTO(WS-OUT) RIDFLD(WS-OUT)\n"
        "               RESP(WS-NUM) END-EXEC.\n"
        "           IF EIBRESP = 0\n"
        "               MOVE EIBRCODE TO WS-OUT\n"
        "           END-IF.\n"
    )
    java = _translate(tmp_path, body, monkeypatch=monkeypatch, proto="eib,-lean")
    assert "private long eibresp;" in java
    assert "eibrcode.putRaw(task.rcode());" in java
    assert "Field.alphanumeric(s_DFHEIBLK" in java


@pytest.mark.parametrize(
    "body",
    [
        "           EXEC CICS ADDRESS EIB(WS-PTR) END-EXEC.\n           IF EIBRESP = 0 DISPLAY WS-OUT END-IF.\n",
        "           SET WS-PTR TO ADDRESS OF DFHEIBLK.\n           IF EIBRESP = 0 DISPLAY WS-OUT END-IF.\n",
        "           CALL 'SUBPROG' USING DFHEIBLK.\n           IF EIBRESP = 0 DISPLAY WS-OUT END-IF.\n",
    ],
)
def test_escaping_dfheiblk_keeps_bytes(tmp_path: Path, body: str, monkeypatch: pytest.MonkeyPatch) -> None:
    java = _translate(tmp_path, body, monkeypatch=monkeypatch, proto="eib,-lean")
    assert "private long eibresp;" not in java
    assert "Cobol.num(eibresp, CS)" in java
    assert "Field.binary(s_DFHEIBLK" in java


def test_lean_drops_unread_eibresp2_and_transfer_resp2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = (
        "           EXEC CICS ASSIGN APPLID(WS-OUT) END-EXEC.\n"
        "           IF EIBRESP = 0\n"
        "               DISPLAY WS-OUT\n"
        "           END-IF.\n"
    )
    java = _translate(tmp_path, body, monkeypatch=monkeypatch, proto="eib,lean", copy_dfhaid=False)
    assert "private long eibresp;" in java
    assert "private long eibresp2;" not in java
    assert "eibresp2 =" not in java
    assert "s_DFHEIBLK" not in java


def test_house_idioms_matches_plain_eib_link() -> None:
    sample = (
        "public class S {\n"
        "    private void p() {\n"
        "        // EXEC CICS LINK PROGRAM('A') COMMAREA(R1) END-EXEC\n"
        "        pack_r1();\n"
        "        try {\n"
        "            String lr1 = ports.linkA();\n"
        "            String ae1 = task.abendExit();\n"
        '            if (ae1 != null) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");\n'
        "            if (task.ended()) throw abended();\n"
        "            eibresp = DetCics.resp(lr1);\n"
        "            eibresp2 = task.transferResp2();\n"
        "            if (DetCics.resp(lr1) != 0) {\n"
        "                int to = condition(DetCics.condition(DetCics.resp(lr1)));\n"
        '                if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");\n'
        "            }\n"
        "        } finally {\n"
        "            unpack_r1();\n"
        "        }\n"
        "        // EXEC CICS LINK PROGRAM('B') COMMAREA(R2) END-EXEC\n"
        "        pack_r2();\n"
        "        try {\n"
        "            String lr2 = ports.linkB();\n"
        "            String ae2 = task.abendExit();\n"
        '            if (ae2 != null) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");\n'
        "            if (task.ended()) throw abended();\n"
        "            eibresp = DetCics.resp(lr2);\n"
        "            eibresp2 = task.transferResp2();\n"
        "            if (DetCics.resp(lr2) != 0) {\n"
        "                int to = condition(DetCics.condition(DetCics.resp(lr2)));\n"
        '                if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");\n'
        "            }\n"
        "        } finally {\n"
        "            unpack_r2();\n"
        "        }\n"
        "    }\n"
        "}\n"
    )
    out, count = HOUSE.checked_links(sample)
    assert count == 2
    assert "private void linkReturned(String reply)" in out
    assert "eibresp = DetCics.resp(reply);" in out
    assert "eibresp2 = task.transferResp2();" in out
    assert "linkReturned(ports.linkA());" in out
    assert "linkReturned(ports.linkB());" in out
