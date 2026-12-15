"""#11021: the EXEC block scan and the MFS line split stay linear on hostile input and read valid input as before."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import contract as K  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import mfs  # noqa: E402


def test_exec_blocks_read_as_before():
    text = "EXEC CICS\n  SEND MAP('A')\nEND-EXEC.\nexec sql select 1 end-exec\nEXEC DLI GU END-EXEC"
    got = [(m.group(1).upper(), m.group(2).strip()) for m in K._EXEC.finditer(text)]
    assert got == [("CICS", "SEND MAP('A')"), ("SQL", "select 1"), ("DLI", "GU")]


def test_unclosed_exec_openers_do_not_swallow_a_later_block():
    text = "EXEC CICS X\n" * 3 + "EXEC SQL Y END-EXEC"
    assert [m.group(1) for m in K._EXEC.finditer(text)] == ["SQL"]


def test_many_unclosed_exec_openers_scan_in_linear_time():
    text = "EXEC CICS X\n" * 20000
    assert_cpu_below(lambda: list(K._EXEC.finditer(text)), 2.0)


def test_mfs_unfold_shapes():
    src = "LBL      MSG   A,B\n         FMT\nLONG1234 DFLD  'X'"
    assert mfs._unfold(src) == [("LBL", "MSG", "A,B"), ("", "FMT", ""), ("LONG1234", "DFLD", "'X'")]


def test_mfs_unfold_long_whitespace_is_linear():
    src = "A" + " " * 60000 + "1"
    assert_cpu_below(lambda: mfs._unfold(src), 2.0)
