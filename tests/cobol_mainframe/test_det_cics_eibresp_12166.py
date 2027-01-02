"""#12166: a CICS command that completes NORMAL with no RESP still sets EIBRESP / EIBRESP2, on the det port and on the
COBOL oracle stub alike (an abend handler's ASSIGN kept the earlier PGMIDERR on the Java side)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import equivalence_cics as ec  # noqa: E402

pytest.importorskip("tree_sitter_language_pack")


@pytest.fixture(autouse=True)
def _emitted_as_is(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the emitter writes, before `lean` (#10900) drops the items a small program never reads."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")


STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class EibService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)

# every form of the class the translator accepts (ASKTIME with RESP / RESP2 is refused: option not modelled)
COMMANDS = [
    *[f"ASSIGN {o}(WS-OUT)" for o in ("APPLID", "SYSID", "ABCODE", "PROGRAM", "INVOKINGPROG", "CHANNEL")],
    *[f"ASSIGN {o}(WS-OUT)" for o in ("STARTCODE", "USERID")],
    "ASSIGN APPLID(WS-OUT) SYSID(WS-OUT)",
    "ASSIGN APPLID(WS-OUT) NOHANDLE",
    "ASKTIME",
    "ASKTIME ABSTIME(WS-ABS)",
    "ASKTIME NOHANDLE",
    "ASKTIME ABSTIME(WS-ABS) NOHANDLE",
    "FORMATTIME ABSTIME(WS-ABS) YYYYMMDD(WS-OUT)",
    "FORMATTIME ABSTIME(WS-ABS) TIME(WS-OUT) TIMESEP",
    "FORMATTIME ABSTIME(WS-ABS) YYYYMMDD(WS-OUT) NOHANDLE",
]
WITH_RESP = [
    "ASSIGN APPLID(WS-OUT) RESP(WS-RESP)",
    "ASSIGN APPLID(WS-OUT) RESP(WS-RESP) RESP2(WS-RESP2)",
]


def _java(tmp_path: Path, command: str) -> str:
    src = tmp_path / "EIB.cbl"
    src.write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. EIB.\n       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-ABS                 PIC S9(15) COMP-3 VALUE 0.\n"
        "       01 WS-OUT                 PIC X(30) VALUE SPACES.\n"
        "       01 WS-RESP                PIC S9(8) COMP.\n"
        "       01 WS-RESP2               PIC S9(8) COMP.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n"
        "           EXEC CICS\n" + "".join(f"               {w}\n" for w in command.split()) + "           END-EXEC\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    return P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", style="structured").java


def _stores(java: str, field: str) -> bool:
    return any(f"Cobol.store({field}," in ln and "valueOf(0)" in ln for ln in java.splitlines())


@pytest.mark.parametrize("command", COMMANDS + WITH_RESP)
def test_the_det_port_sets_the_eib_response_fields(tmp_path: Path, command: str) -> None:
    java = _java(tmp_path, command)
    assert _stores(java, "eibresp") and _stores(java, "eibresp2"), java
    assert "condition(DetCics.condition" not in java  # NORMAL only: no handler branch


@pytest.mark.parametrize("command", COMMANDS + WITH_RESP)
def test_the_oracle_stub_sets_the_eib_response_fields(command: str) -> None:
    lines = ec._translate_command(command)
    assert "MOVE GG-RESP TO EIBRESP" in lines and "MOVE GG-RESP2 TO EIBRESP2" in lines, lines
    zero = [ln.strip() for ln in lines]
    assert "MOVE 0 TO GG-RESP" in zero or any("GGCASGN" in ln or "GGCASCH" in ln for ln in zero), lines
    assert not any("GGCCOND" in ln for ln in lines)
    if "RESP(" in command:
        assert "MOVE GG-RESP TO WS-RESP" in lines
