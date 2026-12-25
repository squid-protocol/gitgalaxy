"""#10208 step 0: every censused JCL job is build, operating or unclassified, by a rule with named reasons."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import job_class as jc
import s1_wired

PROG = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. HELLO.\n       PROCEDURE DIVISION.\n           STOP RUN.\n"


def _job(name: str, body: str) -> str:
    return f"//{name:<8} JOB (A),'X'\n{body}"


def _tso(step: str, systsin: str, sysin: str | None = None) -> str:
    out = f"//{step:<8} EXEC PGM=IKJEFT01\n//SYSTSIN  DD *\n{systsin}\n/*\n"
    return out + (f"//SYSIN    DD *\n{sysin}\n/*\n" if sysin is not None else "")


JOBS = {
    "RUNHELLO": "//S1 EXEC PGM=HELLO\n",
    "OPENF": "//O EXEC PGM=SDSF\n//ISFIN DD *\n /F CICSA,'CEMT SET FIL(X ) OPE'\n /F CICSA,'CEMT SET FIL(Y ) CLO'\n/*\n",
    "SDSFOTH": "//O EXEC PGM=SDSF\n//ISFIN DD *\n /F CICSA,'CEMT SET FIL(X ) OPE'\n /F CICSA,'CEMT PERFORM SHUT'\n/*\n",
    "WAIT": "//W EXEC PGM=COBSWAIT\n",
    "PDF": _tso("P", "%TXT2PDF BROWSE Y IN DD:INDD +\n OUT 'A.B.PDF'"),
    "COMPILE": "//C EXEC PGM=IGYCRCTL\n//G EXEC PGM=IEBGENER\n//L EXEC PGM=IEWL\n",
    "LOADVSAM": "//D EXEC PGM=IDCAMS\n//SYSIN DD *\n  DEFINE CLUSTER (NAME(A.B))\n/*\n"
    "//R EXEC PGM=IDCAMS\n//SYSIN DD *\n  REPRO INFILE(I) OUTFILE(O)\n/*\n",
    "DEFONLY": "//D EXEC PGM=IDCAMS\n//SYSIN DD *\n  DELETE A.B\n  DEFINE CLUSTER (NAME(A.B))\n/*\n",
    "DDL": _tso("T", "DSN SYSTEM(X)\nRUN PROGRAM(DSNTEP2) PLAN(P)", "CREATE TABLE T (C INT);\nGRANT SELECT ON T TO U;"),
    "DML": _tso("T", "DSN SYSTEM(X)\nRUN PROGRAM(DSNTEP2) PLAN(P)", "INSERT INTO T VALUES (1);"),
    "DB2RUN": _tso("T", "DSN SYSTEM(X)\nRUN PROGRAM(HELLO) PLAN(P)"),
    "BIND": _tso("T", "DSN SYSTEM(X)\nBIND PACKAGE(P) MEMBER(HELLO)\nEND", ""),
    "RACF": _tso("T", "PERMIT A CLASS(FACILITY) ID(U) ACCESS(READ)"),
    "REXX": _tso("T", "EXEC 'A.B(REXX1)'"),
    "OPER": _tso("T", "CONSOLE NAME(C) SYSCMD(-\n S CICS)"),
    "REXXREPL": _tso("T", "EXEC 'A.B(REXXREPL)'") + "//G EXEC PGM=IEBGENER\n",
    "GITCOPY": _tso("T", " OPUTX 'A.LIB' '/u/clone/lib' LC SUFFIX(x) ASIS"),
    "STARTUP": "//S1 EXEC PGM=DFHSIP,PARM='START=INITIAL'\n",
    "SIMTRAF": "//S1 EXEC PGM=ITPENTER\n",
    "CHMODSH": "//S1 EXEC PGM=BPXBATCH,PARM='SH chmod -R g+rwx /var/x'\n",
    "BPXOTHER": "//S1 EXEC PGM=BPXBATCH,PARM='SH ./run.sh'\n",
    "MYSTERY": "//S1 EXEC PGM=VENDORX\n",
    "DISPLAY": "//S1 EXEC PGM=SDSF\n",
    "MIXED": "//A EXEC PGM=IEFBR14\n//B EXEC PGM=HELLO\n",
    "CALLMEM": "//S1 EXEC BUILDX\n",
    "CALLNONE": "//S1 EXEC NOSUCH\n",
    # #11320: a deck coded as LIB(MEMBER) is read from the estate's control member
    "CTLDDL": "//T EXEC PGM=IKJEFT01\n//SYSTSIN DD DSN=A.CNTL(RUNTIAD),DISP=SHR\n//SYSIN DD DSN=A.CNTL(MAKETAB),DISP=SHR\n",
    "CTLDML": "//T EXEC PGM=IKJEFT01\n//SYSTSIN DD DSN=A.CNTL(RUNTIAD),DISP=SHR\n//SYSIN DD DSN=A.CNTL(LOADTAB),DISP=SHR\n",
    "CTLNONE": "//T EXEC PGM=IKJEFT01\n//SYSTSIN DD DSN=A.CNTL(ABSENT),DISP=SHR\n",
}
EXPECT = {
    "RUNHELLO": ("operating", False),
    "COMPILE": ("build", False),  # the IEBGENER copies build output
    "LOADVSAM": ("operating", False),  # allocation + REPRO loads data
    "DEFONLY": ("build", False),
    "DDL": ("build", False),
    "DML": ("operating", False),
    "DB2RUN": ("operating", False),
    "BIND": ("build", False),  # an empty SYSIN beside a BIND does not make the job unreadable
    "RACF": ("build", False),
    "REXX": ("unclassified", False),
    "OPENF": ("build", False),  # SDSF CEMT SET FIL open / close: region control (#11320)
    "SDSFOTH": ("unclassified", False),  # any other console line stays a neutral display
    "WAIT": ("build", False),  # a wait step only paces the stream (#11320)
    "PDF": ("operating", False),  # %TXT2PDF converts a data set to PDF: a data step, not a business step
    "OPER": ("build", False),  # a console START: environment lifecycle, no business data
    "REXXREPL": (
        "build",
        False,
    ),  # the estate's REXXREPL.exec customizes install templates; the IEBGENER copies its output
    "GITCOPY": ("build", False),  # OPUTX copies a Git clone into PDS libraries
    "STARTUP": ("build", False),
    "SIMTRAF": ("build", False),  # test traffic
    "CHMODSH": ("build", False),
    "BPXOTHER": ("unclassified", False),  # a shell command other than a permission change is not read
    "MYSTERY": ("unclassified", False),
    "DISPLAY": ("unclassified", False),
    "MIXED": ("operating", True),
    "CALLMEM": ("build", False),  # BUILDX.prc's PROC is labelled OTHER: found by member name; &ASM from its default
    "CALLNONE": ("unclassified", False),
    "CTLDDL": ("build", False),  # RUNTIAD runs DSNTIAD over MAKETAB's CREATE TABLE
    "CTLDML": ("operating", False),  # the same runner over LOADTAB's INSERT
    "CTLNONE": ("unclassified", False),  # a member the estate does not ship stays unread
}
# a cataloged proc whose PROC label is not its member name, with a symbolic program defaulted on the PROC statement
CATPROC = "//OTHER PROC ASM=ASMA90\n//A EXEC PGM=&ASM\n//L EXEC PGM=IEWL\n"


@pytest.fixture(scope="module")
def estate(tmp_path_factory):
    root = tmp_path_factory.mktemp("estate") / "est"
    (root / "cbl").mkdir(parents=True)
    (root / "jcl").mkdir()
    (root / "proc").mkdir()
    (root / "cbl" / "HELLO.cbl").write_text(PROG, encoding="utf-8")
    (root / "rexx").mkdir()
    (root / "rexx" / "REXXREPL.exec").write_text("/* REXX */\n", encoding="utf-8")
    (root / "ctl").mkdir()
    for member, deck in {
        "RUNTIAD": "/* licence */\n  DSN SYSTEM(X)\n  RUN PROGRAM(DSNTIAD) -\n  PARMS('RC0')\n",
        "MAKETAB": "/* a RUN PROGRAM(HELLO) comment must not count */\nCREATE TABLE T (C INT);\n",
        "LOADTAB": "INSERT INTO T VALUES (1);\n",
    }.items():
        (root / "ctl" / f"{member}.ctl").write_text(deck, encoding="utf-8")
    for name, body in JOBS.items():
        (root / "jcl" / f"{name}.jcl").write_text(_job(name, body), encoding="utf-8")
    (root / "proc" / "BUILDX.prc").write_text(CATPROC, encoding="utf-8")
    (root / "jcl" / "README.jcl").write_text("not jcl at all\n", encoding="utf-8")
    (root / "jcl" / "STEPONLY.jcl").write_text("//S1 EXEC PGM=IGYCRCTL\n", encoding="utf-8")
    (root / "cbl" / "SUBMIT.txt").write_text(_job("HIDDEN", "//S1 EXEC PGM=HELLO\n"), encoding="utf-8")
    return root, jc.measure_estate(root, "synthetic")


def test_each_rule_branch(estate):
    _, res = estate
    got = {j.job: (j.cls, j.mixed) for j in res.jobs}
    assert got == EXPECT


def test_every_job_has_a_reason_and_named_steps(estate):
    _, res = estate
    for j in res.jobs:
        assert j.reason and j.steps and all(s.reason for s in j.steps), j
    by = {j.job: j for j in res.jobs}
    assert [s.program for s in by["CALLMEM"].steps] == ["ASMA90", "IEWL"]
    assert by["CALLNONE"].reason == "proc NOSUCH is not in the estate"


def test_the_new_build_reasons_are_named(estate):
    _, res = estate
    by = {j.job: j for j in res.jobs}
    assert "start / stop" in by["OPER"].reason and "environment lifecycle" in by["OPER"].reason
    assert by["REXXREPL"].reason.startswith("REXXREPL: install template customization")
    assert "OGETX / OPUTX" in by["GITCOPY"].reason
    assert "starts a CICS region" in by["STARTUP"].reason
    assert "test traffic" in by["SIMTRAF"].reason
    assert "permissions" in by["CHMODSH"].reason


def test_a_rexx_that_is_not_in_the_estate_stays_unclassified(tmp_path):
    root = tmp_path / "est"
    (root / "jcl").mkdir(parents=True)
    (root / "jcl" / "R.jcl").write_text(_job("R", _tso("T", "EXEC 'A.B(REXXREPL)'")), encoding="utf-8")
    res = jc.measure_estate(root, "synthetic")
    assert [j.cls for j in res.jobs] == ["unclassified"]


def test_counts_cover_the_census_and_unclassified_is_its_own_number(estate):
    root, res = estate
    c = res.counts()
    assert c["jobs"] == len(s1_wired.census_jobs(root)) == len(JOBS)
    assert c["operating"] + c["build"] + c["unclassified"] == c["jobs"]
    assert c["unclassified"] == sum(1 for v in EXPECT.values() if v[0] == "unclassified")
    assert c["mixed"] == 1


def test_jcl_outside_the_census_is_counted_not_dropped(estate):
    _, res = estate
    assert res.jcl_elsewhere == ["cbl/SUBMIT.txt"]  # a JOB card under a non-JCL extension
    assert res.jcl_ext_without_jcl == ["jcl/README.jcl"]  # a JCL extension with no `//` statement
    assert res.jcl_fragments == ["jcl/STEPONLY.jcl"]  # statements but no JOB / PROC card: not a job


def test_a_census_mismatch_refuses(estate, monkeypatch):
    root, _ = estate
    monkeypatch.setattr(s1_wired, "census_jobs", lambda _root: [("jcl/X.jcl", "X")])
    with pytest.raises(s1_wired.CensusMismatch):
        jc.measure_estate(root, "synthetic")


def test_fixture_payload_and_load_roundtrip(estate, tmp_path):
    _, res = estate
    payload = jc.fixture_payload([res])
    row = payload["estates"]["synthetic"]
    assert payload["format"] == jc.FORMAT and row["counts"] == res.counts()
    assert row["operating_jobs"] == sorted(k for k, v in EXPECT.items() if v[0] == "operating")
    assert {u["job"] for u in row["unclassified"]} == {k for k, v in EXPECT.items() if v[0] == "unclassified"}
    out = tmp_path / "job_class.json"
    out.write_text(json.dumps(payload), encoding="utf-8")
    assert jc.load(out) == payload["estates"]
    assert jc.load(tmp_path / "missing.json") == {}


def test_the_recorded_fixture_adds_up():
    recorded = jc.load()
    assert set(recorded) == set(s1_wired.RECORDED) == {*jc.ESTATES, s1_wired.LEVEL_ESTATE}
    for estate, row in recorded.items():
        c = row["counts"]
        assert c["operating"] + c["build"] + c["unclassified"] == c["jobs"], estate
        assert len(row["operating_jobs"]) == c["operating"] and len(row["unclassified"]) == c["unclassified"]


def test_the_settled_carddemo_unclassified_jobs_are_named(estate):
    _, res = estate
    by = {j.job: j for j in res.jobs}
    assert "CEMT SET FIL" in by["OPENF"].reason and "wait step" in by["WAIT"].reason
    assert by["PDF"].reason.startswith("loads or moves data: TXT2PDF REXX")
    assert "TXT2PDF" in by["PDF"].steps[0].runs


def test_every_jcl_extension_file_without_jcl_in_the_record_is_settled_with_a_reason():
    """#11321: a `.jcl` file with no `//` statement is named and explained, never left as a bare count."""
    for estate, rec in jc.load().items():
        listed = rec["jcl_ext_without_jcl"]
        assert set(rec["jcl_ext_settled"]) == set(listed), estate
        assert all(len(r) > 40 for r in rec["jcl_ext_settled"].values()), (estate, listed)
    assert set(jc.JCL_EXT_NOT_JCL) <= set(jc.load())


def test_settled_files_table_has_no_entry_the_record_does_not_list():
    rec = jc.load()
    for estate, files in jc.JCL_EXT_NOT_JCL.items():
        assert set(files) <= set(rec[estate]["jcl_ext_without_jcl"]), estate
