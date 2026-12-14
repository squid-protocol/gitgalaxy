"""#10724: a literal CICS LINK / XCTL draws a unit-level `fcall_data` row, not only the file edge.

The whole class: LINK and XCTL, from COBOL, PL/I and HLASM hosts, to targets in all three; and every site
that must NOT get a row. One scan of one small repo, then an incremental rescan of it.
"""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.invocation_resolver import unit_call_sites

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def _cobol(name: str, *paragraphs: str, data: str = "") -> str:
    head = f"       IDENTIFICATION DIVISION.\n       PROGRAM-ID. {name}.\n"
    head += f"       DATA DIVISION.\n       WORKING-STORAGE SECTION.\n{data}"
    return head + "       PROCEDURE DIVISION.\n" + "".join(paragraphs)


def _para(name: str, *statements: str) -> str:
    return f"       {name}.\n" + "".join(f"           {s}\n" for s in statements)


FILES = {
    "cobhost.cbl": _cobol(
        "COBHOST",
        _para("LINKS", "EXEC CICS LINK PROGRAM('COBSUB') END-EXEC."),
        _para("XCTLS", 'EXEC CICS XCTL PROGRAM("COBSUB") END-EXEC.'),
        _para("TOPLI", "EXEC CICS LINK PROGRAM('PLISUB') END-EXEC."),
        _para("TOASM", "EXEC CICS XCTL PROGRAM('ASMSUB') END-EXEC."),
        _para("BOTH", "EXEC CICS XCTL PROGRAM('COBSUB') END-EXEC.", "EXEC CICS LINK PROGRAM('COBSUB') END-EXEC."),
        _para("CALLTOO", "CALL 'COBSUB'.", "EXEC CICS LINK PROGRAM('COBSUB') END-EXEC."),
        _para("BYNAME", "EXEC CICS LINK PROGRAM(WS-P) END-EXEC."),
        _para("LOADS", "EXEC CICS LOAD PROGRAM('COBSUB') END-EXEC."),
        _para("ABSENT", "EXEC CICS LINK PROGRAM('NOWHERE') END-EXEC."),
        _para("SELFIE", "EXEC CICS LINK PROGRAM('COBHOST') END-EXEC."),
        _para("QUOTED", "DISPLAY \"EXEC CICS LINK PROGRAM('COBSUB') END-EXEC\"."),
        data="       01  WS-P PIC X(8) VALUE 'COBSUB'.\n",
    ),
    "COBSUB.cbl": _cobol("COBSUB", _para("SUB-PARA", "GOBACK.")),
    "plihost.pli": (
        " PLIHOST: PROCEDURE OPTIONS(MAIN);\n"
        "   EXEC CICS LINK PROGRAM('COBSUB');\n"
        "   EXEC CICS XCTL PROGRAM('PLISUB');\n"
        " END PLIHOST;\n"
    ),
    "PLISUB.pli": " PLISUB: PROCEDURE OPTIONS(MAIN);\n   RETURN;\n END PLISUB;\n",
    "asmhost.asm": (
        "ASMHOST  CSECT\n"
        "         EXEC  CICS LINK PROGRAM('COBSUB')\n"
        "         EXEC  CICS XCTL PROGRAM('ASMSUB')\n"
        "         BR    14\n"
        "         END   ASMHOST\n"
    ),
    "ASMSUB.asm": "ASMSUB   CSECT\n         BR    14\n         END   ASMSUB\n",
}

EXPECTED = {
    ("cobhost.cbl", "LINKS", "COBSUB.cbl", "COBSUB", "call"),
    ("cobhost.cbl", "XCTLS", "COBSUB.cbl", "COBSUB", "transfer"),
    ("cobhost.cbl", "TOPLI", "PLISUB.pli", "PLISUB", "call"),
    ("cobhost.cbl", "TOASM", "ASMSUB.asm", "ASMSUB", "transfer"),
    ("cobhost.cbl", "BOTH", "COBSUB.cbl", "COBSUB", "call"),  # one row; `call` over `transfer`
    ("cobhost.cbl", "CALLTOO", "COBSUB.cbl", "COBSUB", "call"),  # CALL's own row, not a second one
    ("cobhost.cbl", "LOADS", "COBSUB.cbl", "COBSUB", "call"),  # #10722: LOAD draws a call row too
    ("plihost.pli", "PLIHOST", "COBSUB.cbl", "COBSUB", "call"),
    ("plihost.pli", "PLIHOST", "PLISUB.pli", "PLISUB", "transfer"),
    ("asmhost.asm", "ASMHOST", "COBSUB.cbl", "COBSUB", "call"),
    ("asmhost.asm", "ASMHOST", "ASMSUB.asm", "ASMSUB", "transfer"),
}

_ROWS = """
SELECT sf.file_path, sfn.func_name, df.file_path, COALESCE(dfn.func_name, dc.class_name), c.kind
FROM fcall_data c
JOIN file_data sf ON sf.id = c.src_file_id
JOIN file_data df ON df.id = c.dst_file_id
LEFT JOIN function_data sfn ON sfn.id = c.src_func_id
LEFT JOIN function_data dfn ON dfn.id = c.dst_func_id
LEFT JOIN class_data dc ON dc.id = c.dst_class_id
"""

_SCAN = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from call_graph_resolution import _scan
from gitgalaxy.galaxyscope import main
first = _scan(Path(sys.argv[2]))
out = Path(sys.argv[3])
sys.argv = ["galaxyscope", sys.argv[2], "--output", str(out / "d.json"), "--db-only", "--incremental", str(first)]
main()
(second,) = out.glob("*_master.db")
print(first)
print(second)
"""


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    """(full scan DB, incremental rescan DB). The scan settings go to a child process only."""
    repo, delta = tmp_path_factory.mktemp("repo"), tmp_path_factory.mktemp("delta")
    for rel, text in FILES.items():
        (repo / rel).write_text(text, encoding="utf-8", newline="\n")
    env = dict(os.environ)
    env.update(
        PYTHONPATH=str(TOOLS.parents[1]),
        GITGALAXY_DISABLE_GIT_HISTORY="1",
        GALAXYSCOPE_MAX_WORKERS="1",
    )
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    proc = subprocess.run(
        [sys.executable, "-c", _SCAN, str(TOOLS), str(repo), str(delta)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    first, second = proc.stdout.strip().splitlines()[-2:]
    return Path(first), Path(second)


def _rows(db: Path) -> list[tuple]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(_ROWS).fetchall()
    finally:
        conn.close()


@pytest.mark.parametrize("which", [0, 1], ids=["full", "incremental"])
def test_every_literal_transfer_has_one_unit_row_and_nothing_else_does(scans, which):
    rows = _rows(scans[which])
    assert sorted(rows) == sorted(EXPECTED)


def test_a_unit_target_gains_fan_in(scans):
    conn = sqlite3.connect(scans[0])
    try:
        fan_in = dict(conn.execute("SELECT func_name, func_fan_in FROM function_data"))
    finally:
        conn.close()
    assert fan_in["PLISUB"] == 2
    assert fan_in["ASMSUB"] == 2


def _program(path: str, name: str) -> dict:
    return {"path": path, "lang_id": "cobol", "classes": [{"name": name}], "functions": []}


@pytest.mark.parametrize(
    ("declarers", "step", "resolution"),
    [
        (["a/SUB.cbl"], "unique", "unique"),
        (["a/SUB.cbl", "b/OLD.cbl"], "proximate", "unique"),  # the member named for it
        (["a/ONE.cbl", "b/TWO.cbl"], "nearest", "ambiguous"),  # a guess stays a guess
    ],
)
def test_a_shared_program_id_is_graded(declarers, step, resolution):
    host = _program("a/host.cbl", "HOST")
    host["functions"] = [{"name": "MAIN", "start_line": 5, "end_line": 9}]
    site = {"verb": "LINK", "form": "literal", "target": "SUB", "line": 6}
    site |= {"src_path": "a/host.cbl", "resolved_path": declarers[0]}
    (row,) = unit_call_sites([host, *(_program(p, "SUB") for p in declarers)], [site], [])
    assert (row["step"], row["resolution"], row["candidates"]) == (step, resolution, len(declarers))
