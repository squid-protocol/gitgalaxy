"""The mainframe `class_start` / `func_start` readings (#11125): cobol, jcl, hlasm, bms, read by the repo's own readers."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))

import family_oracle_declarations as fod  # noqa: E402
import family_oracle_mainframe_decl as mf  # noqa: E402

COBOL = (
    "       IDENTIFICATION DIVISION.\n       PROGRAM-ID.\n           DEMO.\n       PROCEDURE DIVISION.\n"
    "       MAIN-SECT SECTION.\n       START-PARA.\n           DISPLAY 'X'.\n      *OLD-PARA.\n           STOP RUN.\n"
)
JCL = (
    "//J1 JOB (A),'X'\n//*C EXEC PGM=NO\n//S1 EXEC PGM=IEFBR14,\n//   PARM='A'\n//   EXEC PGM=IEFBR14\n"
    "//D DD *\n//S9 EXEC PGM=X\n/*\n"
)
HLASM = "MYMAC   MACRO\n&N      MYMAC\n         MEND\nPROG     CSECT\n         CSECT\nBASE     DSECT\n         DSECT\n         END\n"
BMS = (
    "MAPS     DFHMSD TYPE=&SYSPARM,MODE=INOUT\nM1       DFHMDI SIZE=(24,80)\nF        DFHMDF POS=(1,1)\n"
    "         DFHMSD TYPE=FINAL\n         END\n"
)
CSD = (
    " DEFINE PROGRAM(A) GROUP(X)\n* DEFINE PROGRAM(B)\n/* DEFINE TRANSACTION(Z) */\n DEFINE   TRANSACTION(T1) GROUP(X)\n"
    " DEFINE FILE(Q) GROUP(X)\n"
)
REXX = "/* x: */\n::CLASS Foo\n::METHOD bar\nsay 'a: b'\nstart: call sub\nsub:\n return\n-- lab: no\nx = a::b\n"
PLI = (
    "A: PROC OPTIONS(MAIN);\n /* B: PROC; */ DCL S CHAR(5) INIT('C: PROC;');\n B: C: PROCEDURE;\n"
    " DEFINE STRUCTURE 1 T, 2 X FIXED;\n DEFINE ALIAS Q FIXED;\n DEFINE ORDINAL O (a,b);\n DCL E ENTRY;\n END;\n"
)
ABAP = "* CLASS c DEFINITION.\nCLASS lcl DEFINITION DEFERRED.\nCLASS lcl DEFINITION FINAL.\n  PUBLIC SECTION.\n    METHODS run.\n    CLASS-METHODS s.\nENDCLASS.\nCLASS lcl IMPLEMENTATION.\n  METHOD run. WRITE 'CLASS x DEFINITION.'. ENDMETHOD. \" METHOD q.\nENDCLASS.\nINTERFACE lif PUBLIC.\nENDINTERFACE.\nINTERFACE lx LOAD.\nINTERFACES lif.\nFORM f1 USING a.\nENDFORM.\nFUNCTION zf.\nENDFUNCTION.\nPERFORM f1.\nMODULE m1 OUTPUT.\nENDMODULE.\n"
# (language, source, class_start, func_start)
CASES = [
    ("cobol", COBOL, 1, 2),  # name on the next line; section and paragraph count, the commented-out one does not
    ("jcl", JCL, 1, 3),  # a continued, an unnamed and an in-stream-adjacent EXEC count; a `//*` comment does not
    ("hlasm", HLASM, 1, 2),  # a macro prototype and a labelled CSECT; labelless CSECT / DSECT are excluded
    ("bms", BMS, 1, 1),
    ("csd", CSD, 1, 1),  # a `*` line and a block comment are blanked; a FILE is neither
    ("rexx", REXX, 1, 3),  # a method and two labels; a label in a string or a `--` comment and `a::b` are not
    (
        "abap",
        ABAP,
        2,
        4,
    ),  # a definition and an interface; DEFERRED / LOAD, IMPLEMENTATION, METHODS, comments, literals, PERFORM are not
    (
        "pli",
        PLI,
        2,
        2,
    ),  # a labelled PROC and a doubly-labelled PROCEDURE; a commented or quoted PROC, an ALIAS and ENTRY are not  # the mapset opener and the map; the TYPE=FINAL closer is not a mapset
]


@pytest.mark.parametrize(("lang", "source", "classes", "funcs"), CASES, ids=[c[0] for c in CASES])
def test_the_mainframe_readers_count_units_and_leave_out_the_look_alikes(lang, source, classes, funcs):
    assert fod.count_declarations(source, lang) == classes
    assert fod.count_declarations(source, lang, family=fod.FUNC_FAMILY) == funcs


def test_a_program_the_cobol_reader_refuses_is_unmatched_not_zero():
    assert mf.count("not cobol at all ((", "cobol", "func_start") is None
    with pytest.raises(ValueError, match="refused"):
        fod.count_declarations("not cobol at all ((", "cobol", family=fod.FUNC_FAMILY)


def test_every_mainframe_language_is_registered_for_both_families():
    assert {c[0] for c in CASES} == set(mf.LANGUAGES) == set(mf.EXTS)
    for family in ("class_start", "func_start"):
        assert set(mf.LANGUAGES) <= set(fod.languages(family))
    assert fod.exts("jcl") == mf.EXTS["jcl"]
