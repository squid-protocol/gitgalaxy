"""#10822: a typed binary item a browse writes as RIDFLD (READNEXT / READPREV by RBA, keyed INTO and SET) stays typed:
the key or address is raw bytes, and every byte pattern is a binary number. A DISPLAY one stays bytes."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")


@pytest.fixture(autouse=True)
def _emitted_as_is(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the emitter writes, before `lean` (#10900) drops the items a small program never reads."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")


STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class QrdService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)

HEAD = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-REC                 PIC X(10) VALUE SPACES.
       01 WS-NEXT                PIC S9(9) COMP VALUE 0.
       01 WS-PREV                PIC S9(9) COMP VALUE 0.
       01 WS-START               PIC S9(9) COMP VALUE 0.
       01 WS-NUMKEY              PIC 9(4) VALUE 1.
       01 WS-PTR                 USAGE POINTER.
       01 WS-LEN                 PIC S9(4) COMP VALUE 10.
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS STARTBR FILE("FILE1") RIDFLD(WS-START){rba}
               RESP(WS-RESP) END-EXEC
"""
TAIL = """           DISPLAY WS-REC WS-NEXT WS-PREV WS-START WS-NUMKEY
           EXEC CICS RETURN END-EXEC.
"""
BROWSE = """           EXEC CICS {verb} FILE("FILE1") {area}
               RIDFLD({key}){rba} RESP(WS-RESP) END-EXEC
"""
FORMS = {
    "rba": ("INTO(WS-REC)", " RBA"),
    "into": ("INTO(WS-REC)", ""),
    "length": ("INTO(WS-REC) LENGTH(WS-LEN)", ""),
    "set": ("SET(WS-PTR)", ""),
}
KEYS = (("READNEXT", "WS-NEXT"), ("READPREV", "WS-PREV"))


def _translate(tmp_path: Path, area: str, rba: str, keys: tuple[tuple[str, str], ...] = KEYS) -> P.Result:
    body = "".join(BROWSE.format(verb=v, area=area, key=k, rba=rba) for v, k in keys)
    src = tmp_path / "QRD.cbl"
    src.write_text(HEAD.format(rba=rba) + body + TAIL, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    return P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")


@pytest.mark.parametrize("form", FORMS)
def test_a_binary_key_a_browse_writes_stays_typed(tmp_path: Path, form: str) -> None:
    res = _translate(tmp_path, *FORMS[form])
    assert "task.read" in res.java
    assert {"WS-NEXT", "WS-PREV", "WS-START"} <= set(res.stats["lift_reasons"])
    for item in ("wsNext", "wsPrev"):
        # packed before the runtime call, read back before the EIBRESP store
        assert re.search(rf"pack_{item}\(\)[\s\S]*?\btask\.[\s\S]*?unpack_{item}\(\);", res.java), item
        assert re.search(
            rf"unpack_{item}\(\);\n(?:\s+unpack_\w+\(\);\n)*\s+(?:Cobol\.store\(eibresp,|eibresp = )", res.java
        ), item
    assert "unpack_wsStart();" not in res.java  # (STARTBR only reads RIDFLD)


@pytest.mark.parametrize("form", FORMS)
def test_a_display_key_a_browse_writes_stays_bytes(tmp_path: Path, form: str) -> None:
    """The key or address bytes need not be digits."""
    res = _translate(tmp_path, *FORMS[form], keys=(("READNEXT", "WS-NUMKEY"),))
    assert "pack_wsNumkey()" not in res.java
