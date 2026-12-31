"""Keyword depth (#12170): does a family's rule find the common forms its contract names, in each language?

The cases in `keyword_depth/cases.json` were written blind by another model (gemini-4-neon-high, 2026-12-26) from the contract
sentence and the owner rulings only. Set `first` was seen while the rules were written; set `holdout` was opened after they were
frozen, and scored 124/143 (`cleanup`), 122/134 (`sync_locks`), 97/115 (`high_risk_execution`) and 98/110
(`reflection_metaprogramming`) on that first look. Each case runs through the real pipeline.

`expected` is 1 for a site and 0 for a lookalike; `ruling` says why a case's author was overruled. A case marked `xfail` is a known
miss or false hit listed on #12170: the xfail is strict, so the fix that makes it pass must also delete the mark.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools.family_planted_runner import run_snippet  # noqa: E402

CASES = json.loads((Path(__file__).parent / "keyword_depth" / "cases.json").read_text(encoding="utf-8"))

# Statements are not legal at the top of a file in every language, so each case sits in a function.
# The wrapper itself must be no site of any family: an `async` or `suspend` here would count as `concurrency`.
WRAP = {
    "python": ("def f():\n", "\n", "    "),
    "javascript": ("function f() {\n", "\n}\n", "  "),
    "java": ("class A {\n  void f() throws Exception {\n", "\n  }\n}\n", "    "),
    "go": ("package p\n\nfunc f() {\n", "\n}\n", "\t"),
    "rust": ("fn f() {\n", "\n}\n", "    "),
    "csharp": ("class A {\n  void F() {\n", "\n  }\n}\n", "    "),
    "cpp": ("void f() {\n", "\n}\n", "  "),
    "ruby": ("def f\n", "\nend\n", "  "),
    "php": ("<?php\nfunction f() {\n", "\n}\n", "  "),
    "kotlin": ("fun f() {\n", "\n}\n", "  "),
    "swift": ("func f() throws {\n", "\n}\n", "  "),
    "c": ("void f(void) {\n", "\n}\n", "  "),
    "groovy": ("def f() {\n", "\n}\n", "  "),
    "scala": ("object A {\n  def f(): Unit = {\n", "\n  }\n}\n", "    "),
    # #12184 wave 2: column layout matters. COBOL code starts in area B, JCL at column 1.
    "cobol": (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. A.\n       PROCEDURE DIVISION.\n       P000-MAIN.\n",
        "\n",
        "           ",
    ),
    "jcl": ("//JOB1     JOB (A),'X'\n", "\n", ""),
    "pli": (" P: PROC OPTIONS(MAIN);\n", "\n END P;\n", "   "),
    # #12192: HLASM labels start at column 1, so the snippet brings its own indentation.
    "hlasm": ("A        CSECT\n", "\n         END\n", ""),
    "rexx": ("/* REXX */\n", "\n", ""),
    "db2_sql": ("", "\n", ""),
    "clist": ("PROC 0\n", "\n", ""),
    "easytrieve": ("JOB INPUT NULL\n", "\n", "  "),
}


def _param(case: dict) -> object:
    marks = (
        [pytest.mark.xfail(strict=True, reason="#12170: open line on the depth checklist")] if case.get("xfail") else []
    )
    return pytest.param(case, id=case["id"], marks=marks)


@pytest.mark.parametrize("case", [_param(c) for c in CASES])
def test_depth(case: dict) -> None:
    head, tail, indent = WRAP[case["lang"]]
    body = "\n".join(indent + line for line in case["code"].strip("\n").split("\n"))
    found = run_snippet(case["lang"], case["family"], head + body + tail)
    # A plant may hold a region and the release inside it, so one or more hits is a find.
    assert (found > 0) == bool(case["expected"]), f"{found} hits, expected {case['expected']}: {case['code']}"


@pytest.mark.parametrize("lang", sorted(WRAP))
def test_the_wrapper_is_no_site(lang: str) -> None:
    head, tail, _ = WRAP[lang]
    families = {case["family"] for case in CASES} | {"concurrency", "listeners", "test_skip"}
    assert {family: run_snippet(lang, family, head + tail) for family in families} == dict.fromkeys(families, 0)


# #12184: mainframe io forms read by construct. No blind set wrote them, so they are pinned here.
_IO_FORMS = [
    ("cobol", 1, "SORT S-F ON ASCENDING KEY K USING IN-F GIVING OUT-F."),
    ("cobol", 1, "MERGE M-F ON ASCENDING KEY K USING A-F B-F GIVING C-F."),
    ("cobol", 0, "SORT WS-TAB ON ASCENDING KEY K.\n           CALL 'X' USING A."),
    # A table SORT with no period does not take the next statement's GIVING / USING.
    ("cobol", 0, "SORT WS-TAB ON ASCENDING KEY K\n           ADD A TO B GIVING C."),
    ("cobol", 0, "SORT WS-TAB ON ASCENDING KEY K\n           DIVIDE A BY B GIVING C."),
    ("cobol", 0, "SORT WS-TAB ON ASCENDING KEY K\n           INVOKE OBJ 'M' USING A."),
    ("cobol", 1, "SORT WS-TAB ON ASCENDING KEY K\n           SORT S-F ON ASCENDING KEY K USING I-F GIVING O-F."),
    ("cobol", 1, "SORT S-F ON ASCENDING KEY CALL-DATE ADD-NO USING I-F GIVING O-F."),
    ("cobol", 1, "RELEASE SORT-REC FROM WS-REC."),
    ("cobol", 0, "EXEC CICS RELEASE PROGRAM('X') END-EXEC."),
    ("cobol", 1, "RETURN SORT-F INTO WS-REC AT END SET E TO TRUE END-RETURN."),
    ("cobol", 1, "RETURN SORT-F END SET E TO TRUE END-RETURN."),
    ("cobol", 0, "EXEC CICS RETURN TRANSID('A') END-EXEC."),
    ("cobol", 1, "CALL 'MQOPEN' USING H D."),
    ("cobol", 1, "CALL 'BPX1WRT' USING X."),
    ("cobol", 1, "EXEC CICS JOURNAL JFILEID(1) FROM(A) END-EXEC."),
    ("pli", 1, "DISPLAY(MSG) REPLY(ANS);"),
    ("pli", 0, "DISPLAY('HI');"),
    ("pli", 1, "CALL PLISRTA(A,B,C,D);"),
    ("pli", 1, "CALL MQOPEN(H);"),
    ("jcl", 1, "//A DD SPACE=(1,1),\n//  VOL=SER=X,\n//  UNIT=X,\n//  DSN=A.B"),
    ("jcl", 0, "//A DD DSN=&&T,\n//  UNIT=X\n//B DD DUMMY"),
    ("hlasm", 1, "         BLDL  PDSDCB,MEMLIST"),
    ("hlasm", 1, "         STOW  PDSDCB,DIRENT,A"),
    ("hlasm", 1, "         PUTX  MASTDCB"),
    ("hlasm", 0, "FIND     DS    CL8"),
    ("rexx", 1, "call lineout outpath, outrec"),
    ("rexx", 1, "ADDRESS TSO \"PRINTDS DATASET('A.B')\""),
    ("rexx", 1, "ADDRESS ISPEXEC \"LMDLIST LISTID(&ID)\""),
    ("rexx", 0, "call import_totals x"),
    ("clist", 1, "LISTCAT ENTRIES('A.B') ALL"),
    ("clist", 1, "REPRO INFILE(IN1) OUTFILE(OUT1)"),
    ("clist", 1, "ISPEXEC DSINFO DATASET(&DSN)"),
    ("clist", 0, "SET &EXPORT = REPRO"),
    ("db2_sql", 1, "CALL UTL_FILE.FOPEN(v_dir, 'a.txt', 'r', h);"),
    ("db2_sql", 1, "BACKUP DATABASE PAYDB TO /backups;"),
    ("db2_sql", 1, "VALUES QSYS2.HTTP_GET('http://x');"),
    ("db2_sql", 0, "CALL UTL_FILE.FCLOSE(h);"),
    ("db2_sql", 0, "CALL DBMS_OUTPUT.PUT_LINE('x');"),
    ("easytrieve", 1, "JOB NAME LOADIT INPUT CUSTFILE"),
    ("easytrieve", 1, "SORT INFILE TO OUTFILE USING (K1 D)"),
    ("easytrieve", 1, "POINT CUSTFILE GE WS-KEY"),
    ("easytrieve", 1, "WS-A = 'O''BRIEN'\n  PUT OUTFILE"),
    ("easytrieve", 0, "WS-MSG = 'GET PUT READ WRITE'"),
    ("easytrieve", 0, "WS-POINT = WS-SORT + 1"),
]


@pytest.mark.parametrize(("lang", "expected", "code"), _IO_FORMS)
def test_mainframe_io_forms_12184(lang, expected, code):
    head, tail, indent = WRAP[lang]
    assert run_snippet(lang, "io", head + indent + code + tail) == expected
