"""#12013: the path an assembler program is read from never changes what the HLASM lowering accepts. On Windows the
whole path reached the `Lowered from` comment, passed column 72 and refused the program."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import hlasm
from gitgalaxy.tools.cobol_to_java.det import source as SRC

# UNPK and MVC both emit a `*    <file>:<line>:` comment beside the `Lowered from` header
_BATCH = """\
PATHUTL  CSECT
         STM   R14,R12,12(R13)
         LR    R12,R15
         USING PATHUTL,R12
         L     R8,0(R1)
         USING PARMS,R8
         MVC   OUTB,INB
         LM    R14,R12,12(R13)
         SR    R15,R15
         BR    R14
         COPY  PARMS
R1       EQU   1
R8       EQU   8
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
"""
_PARMS = """\
PARMS    DSECT
INB      DS    CL8
OUTB     DS    CL8
"""
_CICS = """\
DFHEISTG DSECT
W_B      DS    CL8
W_C      DS    CL8
PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11
         MVC   W_C,W_B
         EXEC CICS RETURN
R10      EQU   10
R11      EQU   11
R12      EQU   12
         END   PROG
"""

_DEEP = ["Users", "runneradmin", "AppData", "Local", "Temp", "pytest-of-runneradmin", "pytest-0", "popen-gw2"]
_PATHS = {
    "posix": "/" + "/".join(_DEEP) + "/P.asm",
    "windows": "C:\\" + "\\".join(_DEEP) + "\\P.asm",
    "mixed": "C:\\" + "\\".join(_DEEP) + "/P.asm",
}
_LONG_NAME = "A" * 80 + ".asm"


def _lower(kind: str, file: str, tmp_path: Path) -> str:
    (tmp_path / "PARMS.mac").write_text(_PARMS, encoding="ascii")
    return hlasm.lower_text(_BATCH if kind == "batch" else _CICS, file, copy_dirs=[tmp_path])


@pytest.mark.parametrize("kind", ["batch", "cics"])
@pytest.mark.parametrize("path", list(_PATHS.values()), ids=list(_PATHS))
def test_directories_do_not_change_the_lowered_program(kind: str, path: str, tmp_path: Path):
    out = _lower(kind, path, tmp_path)
    assert out == _lower(kind, "P.asm", tmp_path)
    assert "Lowered from P.asm by det/hlasm.py" in out
    assert "runneradmin" not in out


@pytest.mark.parametrize("kind", ["batch", "cics"])
def test_a_long_source_name_is_cut_not_refused(kind: str, tmp_path: Path):
    out = _lower(kind, _LONG_NAME, tmp_path)
    assert all(len(line) <= 72 for line in out.splitlines())
    assert "      * Lowered from AAAA" in out


@pytest.mark.parametrize("kind", ["batch", "cics"])
@pytest.mark.parametrize("path", [*_PATHS.values(), _LONG_NAME], ids=[*_PATHS, "long-name"])
def test_the_translator_reads_the_lowered_program(kind: str, path: str, tmp_path: Path):
    (tmp_path / "PARMS.mac").write_text(_PARMS, encoding="ascii")
    raw = (_BATCH if kind == "batch" else _CICS).splitlines()
    out = SRC.assembler_lowered(raw, path, [tmp_path])
    assert any("PROGRAM-ID." in line for line in out)
