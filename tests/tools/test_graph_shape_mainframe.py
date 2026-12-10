"""The JCL shape extractor (#10722): each documented form gets its key, comments and literals get none."""

# ruff: noqa: S101

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_shape_mainframe as mf
import graph_shape_miner as miner


def _keys(shapes) -> list[str]:
    return [s.key for s in shapes]


JOB = "//RUNJOB   JOB (ACCT),'TEST',CLASS=A\n"


@pytest.mark.parametrize(
    ("jcl", "keys"),
    [
        ("//S1       EXEC PGM=MAINPGM\n", ["call:exec-pgm"]),
        ("//S1       EXEC PGM=MAINPGM,PARM='A,B',\n//             COND=(4,LT)\n", ["call:exec-pgm"]),
        ("//S1       EXEC PGM=&PGM\n", ["call:exec-pgm+symbolic"]),
        ("//S1       EXEC PGM=*.S0.SYSLMOD\n", ["call:exec-pgm+backref"]),
        ("//S1       EXEC MYPROC\n", ["call:exec-proc"]),
        ("//S1       EXEC PROC=MYPROC,P1=A\n", ["call:exec-proc"]),
        (
            "//MYPROC   PROC\n//S1       EXEC PGM=MAINPGM\n//         PEND\n//S2       EXEC PGM=OTHER\n",
            ["call:exec-pgm+in-proc", "call:exec-pgm"],
        ),
        ("//         INCLUDE MEMBER=COMMON\n", ["import:include"]),
        ("//         JCLLIB ORDER=(MY.PROCLIB,YOUR.PROCLIB)\n", ["import:jcllib"]),
        (
            (
                "//S1       EXEC PGM=IKJEFT01\n//SYSTSPRT DD SYSOUT=*\n//SYSTSIN  DD *\n  DSN SYSTEM(DB2P)\n"
                "  RUN PROGRAM(BATCHPGM) PLAN(P1)\n  END\n/*\n"
            ),
            ["call:exec-pgm", "call:tso-run"],
        ),
    ],
)
def test_each_jcl_form_gets_its_key(jcl, keys):
    assert _keys(mf.jcl_shapes((JOB + jcl).encode())) == keys


@pytest.mark.parametrize(
    "jcl",
    [
        "//*        EXEC PGM=MAINPGM\n",  # a comment statement
        "//S1       DD DSN=A.B,DISP=SHR\n",
        "//SYSIN    DD *\n  EXEC PGM=X is in-stream data\n/*\n",
        "//SYSTSIN  DD *\n  RUN PROGRAM(X)\n/*\n",  # RUN PROGRAM in a step that is no TSO batch step
    ],
)
def test_jcl_text_that_is_no_step_gets_no_key(jcl):
    assert _keys(mf.jcl_shapes((JOB + jcl).encode())) == []


def test_a_parm_string_that_spells_a_step_is_one_step():
    assert _keys(mf.jcl_shapes((JOB + "//S1  EXEC PGM=IEFBR14,PARM='EXEC PGM=X'\n").encode())) == ["call:exec-pgm"]


def test_the_miner_registers_jcl_as_grammarless():
    assert {"jcl"} == miner.GRAMMARLESS
    suffixes, extract = miner.EXTRACTORS["jcl"]
    assert ".jcl" in suffixes
    assert [s.key for s in extract((JOB + "//S1       EXEC PGM=MAINPGM\n").encode())] == ["call:exec-pgm"]
