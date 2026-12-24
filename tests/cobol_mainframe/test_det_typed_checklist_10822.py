"""#10822 checklist pins: operands a command only reads keep a typed item typed; a pointer handle stays bytes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")

STUB = "public class T { void f() { runTask(CicsTask t); } }"


def _translate(tmp_path: Path, ws: list[str], proc: list[str], linkage: list[str] | None = None) -> Any:
    lines = [
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. TYPED.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        *ws,
        *(["LINKAGE SECTION.", *linkage] if linkage else []),
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        *proc,
        "    GOBACK.",
    ]
    f = tmp_path / "TYPED.cbl"
    f.write_text("\n".join(" " * 7 + ln for ln in lines) + "\n", encoding="utf-8")
    return P.translate(f, [], STUB, "com.example", project=tmp_path, typed=True, groups=True, style="structured")


def test_operands_an_exec_dli_command_only_reads_stay_typed(tmp_path: Path) -> None:
    res = _translate(
        tmp_path,
        [
            "01  PSB-NAME PIC X(8) VALUE 'PSBX'.",
            "01  SEG-KEY PIC X(8).",
            "01  SEG-NUM PIC S9(9) COMP.",
            "01  IOA PIC X(20).",
        ],
        [
            "    MOVE 'PSBY' TO PSB-NAME.",
            "    EXEC DLI SCHD PSB((PSB-NAME)) END-EXEC.",
            "    EXEC DLI GU USING PCB(1) SEGMENT(ROOT) INTO(IOA)",
            "         WHERE(KEYF = SEG-KEY) END-EXEC.",
            "    EXEC DLI GN USING PCB(1) SEGMENT(ROOT) INTO(IOA)",
            "         WHERE(NUMF = SEG-NUM) END-EXEC.",
        ],
    )
    assert not res.stats["holes"]
    assert {"PSB-NAME", "SEG-KEY", "SEG-NUM"} <= set(res.stats["lift_reasons"])
    assert "schedule(pack_psbName(), " in res.java


def _repository(tmp_path: Path, statement: str, hosts: list[str]) -> None:
    """The generated Db2 repository's methods, as far as the translator reads them: one per statement line."""
    verb = statement.split()[2]
    methods = []
    for i, host in enumerate(hosts):
        # _translate's lines: four of header, SQLCA and OUT-NAME, the hosts, two of PROCEDURE DIVISION, then the statements
        line = 4 + 2 + len(hosts) + 2 + i * len(statement.split("\n")) + 1
        params = [f"p{i} = :{host}"] + (["out = :OUT-NAME"] if verb == "SELECT" else [])
        methods.append(
            f"/** EXEC SQL {verb} at TYPED.cbl:{line} (TYPED, x)\n * Parameters: {', '.join(params)}.\n */\n"
            f"public int m{i}(Map<String, Object> p) {{ return 0; }}"
        )
    f = tmp_path / "src/main/java/repository/db2/TRepository.java"
    f.parent.mkdir(parents=True)
    f.write_text("class TRepository {\n" + "\n".join(methods) + "\n}\n", encoding="utf-8")


@pytest.mark.parametrize(
    "statement",
    [
        "    EXEC SQL SELECT NAME INTO :OUT-NAME\n         FROM T WHERE ID = :{host} END-EXEC.",
        "    EXEC SQL INSERT INTO T (ID) VALUES (:{host}) END-EXEC.",
        "    EXEC SQL UPDATE T SET ID = :{host} END-EXEC.",
    ],
)
def test_a_sql_input_host_stays_typed(tmp_path: Path, statement: str) -> None:
    hosts = {"H-BIN": "PIC S9(9) COMP", "H-NUM": "PIC 9(6)", "H-TEXT": "PIC X(8)"}
    _repository(tmp_path, statement, list(hosts))
    res = _translate(
        tmp_path,
        ["    EXEC SQL INCLUDE SQLCA END-EXEC.", "01  OUT-NAME PIC X(8)."]
        + [f"01  {name} {pic}." for name, pic in hosts.items()],
        [line for host in hosts for line in statement.format(host=host).split("\n")],
    )
    assert not res.stats["holes"]
    assert set(hosts) <= set(res.stats["lift_reasons"])


@pytest.mark.parametrize("redefined", [True, False])
def test_a_number_a_pointer_redefines_is_a_handle_and_stays_bytes(tmp_path: Path, redefined: bool) -> None:
    # The CBSTM03A BUMP-TIOT shape: arithmetic on the number moves the address its POINTER view holds.
    pointer = ["01  ADDR-PTR REDEFINES ADDR-NUM POINTER."] if redefined else ["01  ADDR-PTR POINTER."]
    res = _translate(
        tmp_path,
        ["01  ADDR-NUM PIC S9(8) BINARY VALUE ZERO.", *pointer],
        [
            "    COMPUTE ADDR-NUM = ADDR-NUM + LENGTH OF BLOCK-A.",
            "    SET ADDRESS OF BLOCK-A TO ADDR-PTR.",
            "    DISPLAY BLOCK-A.",
        ],
        linkage=["01  BLOCK-A PIC X(8)."],
    )
    assert not res.stats["holes"]
    assert ("ADDR-NUM" in res.stats.get("lift_reasons", {})) is not redefined
    assert ("advancePointer(" in res.java) is redefined
