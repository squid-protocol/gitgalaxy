"""
#4268: a JCL step's in-stream control deck (SYSIN / SYMNAMES / SORTCNTL / DFSPARM) is an INSTREAM job-flow row,
carried through the master DB and the delta restore to `GalaxyIR.job_sysin`. The class is every `DD *` / `DD DATA`
form: terminated by `/*`, by the next `//` statement, or by a `DLM=`; a PROCSTEP override; and a deck in a PROC.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.job_flow import jcl_job_flow
from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from scan_server import scan_to_db  # noqa: E402 -- the engine imported once a process

JCL = """\
//SORTJOB  JOB 'X',CLASS=A
//S1       EXEC PGM=SORT
//SORTIN   DD DSN=A.B,DISP=SHR
//SYMNAMES DD *
KEY,1,5,CH
/*
//SYSIN    DD *
  SORT FIELDS=(KEY,A)
  INCLUDE COND=(1,3,CH,EQ,C'A//B')
  OPTION COPY
/*
//S2       EXEC PGM=ICEMAN
//SYSIN    DD DATA,DLM=ZZ
  SORT FIELDS=COPY
/*
ZZ
//S3       EXEC PROC=SORTP
//SORT1.SORTCNTL DD *
  OPTION EQUALS
//S4       EXEC PGM=IEFBR14
//SYSIN    DD DSN=A.CARDS,DISP=SHR
"""


def _rows(text=JCL):
    return [r for r in jcl_job_flow(text) if r["kind"] == "INSTREAM"]


def test_every_in_stream_form_is_one_row_with_its_body_as_written():
    got = [(r["step_name"], r["dd_name"], r["line"], r["instream"]) for r in _rows()]
    assert got == [
        ("S1", "SYMNAMES", 4, "KEY,1,5,CH"),
        ("S1", "SYSIN", 7, "  SORT FIELDS=(KEY,A)\n  INCLUDE COND=(1,3,CH,EQ,C'A//B')\n  OPTION COPY"),
        ("S2", "SYSIN", 13, "  SORT FIELDS=COPY\n/*"),
        ("SORT1", "SORTCNTL", 18, "  OPTION EQUALS"),
    ]


def test_a_dsn_sysin_and_the_existing_rows_are_unchanged():
    rows = jcl_job_flow(JCL)
    assert [r["dsn"] for r in rows if r["kind"] == "DD"] == ["A.B", "A.CARDS"]
    assert [r["step_name"] for r in rows if r["kind"] == "STEP"] == ["S1", "S2", "S3", "S4"]
    assert all("instream" not in r for r in rows if r["kind"] != "INSTREAM")


UTILITY_JCL = """\
//UTILJOB  JOB 1
//SH       EXEC PGM=BPXBATCH
//STDPARM  DD *
SH /u/app/run.sh -v
/*
//STDIN    DD *
input line
/*
//STDENV   DD DATA
HOME=/u/app
/*
//BIND     EXEC PGM=IKJEFT01
//SYSTSIN  DD *
 DSN SYSTEM(DB2P)
 BIND PACKAGE(COLL) -
   MEMBER(PGM1)
 END
/*
//RESTORE  EXEC PROC=DSSP
//DUMP.SYSIN DD *
 DUMP DATASET(INCLUDE(PROD.**)) -
   OUTDDNAME(TAPE)
//UTIL     EXEC PGM=DSNUTILB,PARM='DB2P,UT1'
//SYSIN    DD *
-- runstats
 RUNSTATS TABLESPACE DB1.TS1
//COPY     EXEC PGM=IEBGENER
//SYSUT1   DD *
DATA LINE
//SORTIN   DD *
MORE DATA
"""


def test_bpxbatch_ikjeft01_adrdssu_and_dsnutilb_decks_and_in_stream_data_are_rows():
    got = [(r["step_name"], r["dd_name"], r["instream"]) for r in _rows(UTILITY_JCL)]
    assert got == [
        ("SH", "STDPARM", "SH /u/app/run.sh -v"),
        ("SH", "STDIN", "input line"),
        ("SH", "STDENV", "HOME=/u/app"),
        ("BIND", "SYSTSIN", " DSN SYSTEM(DB2P)\n BIND PACKAGE(COLL) -\n   MEMBER(PGM1)\n END"),
        ("DUMP", "SYSIN", " DUMP DATASET(INCLUDE(PROD.**)) -\n   OUTDDNAME(TAPE)"),
        ("UTIL", "SYSIN", "-- runstats\n RUNSTATS TABLESPACE DB1.TS1"),
        ("COPY", "SYSUT1", "DATA LINE\n"),  # #10492: IEBGENER's in-stream input, one line per card
        ("COPY", "SORTIN", "MORE DATA\n"),  # #10086: a utility's data DD
    ]


def test_a_systsin_deck_keeps_its_runs_channel():
    rows = jcl_job_flow("//J JOB\n//S EXEC PGM=IKJEFT01\n//SYSTSIN DD *\n  RUN PROGRAM(P)\n/*\n")
    assert [r["instream"] for r in rows if r["kind"] == "INSTREAM"] == ["  RUN PROGRAM(P)"]


@pytest.mark.parametrize("program", ["SORT", "ICETOOL", "IDCAMS", "IEBCOPY", "IEFBR14", "IKJEFT01", "DSNUTILB"])
def test_a_utility_steps_in_stream_data_dds_are_card_image_rows(program):
    """#10086: JCL Reference, DD *: the step reads the data as a data set, whatever program it runs."""
    jcl = f"//J JOB\n//S EXEC PGM={program}\n//SYSUT1 DD *\n  DATA\n/*\n//SORTIN DD DATA,DLM=ZZ\n//D\nZZ\n//EMPTY DD *\n/*\n"
    got = [(r["dd_name"], r["instream"]) for r in _rows(jcl)]
    assert got == [("SYSUT1", "  DATA\n"), ("SORTIN", "//D\n"), ("EMPTY", "")]


def test_a_utility_data_dd_inside_a_procedure_is_a_row_of_that_procedure():
    jcl = "//J JOB\n//P PROC\n//R EXEC PGM=SORT\n//SORTIN DD *\nB\n/*\n//  PEND\n//S EXEC P\n"
    (row,) = [r for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    assert (row["dd_name"], row["in_proc"], row["instream"]) == ("SORTIN", "P", "B\n")


@pytest.mark.parametrize(
    ("program", "dd", "statement"),
    [
        ("SORT", "SORTIN", "//SORTIN DD *,SYMBOLS=JCLONLY\n&B\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,LRECL=100\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,DCB=LRECL=100\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD DATA,LRECL=100\n//B\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,DLM=ZZ,\n//             SYMBOLS=JCLONLY\n//&&B\nZZ\n"),
        ("IEBGENER", "SYSUT1", "//SYSUT1 DD *,LRECL=100\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,LRECL=40\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,RECFM=VB\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,DCB=(LRECL=80,RECFM=V)\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,DCB=(BLKSIZE=80,DSORG=PS)\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,DCB=*.IN\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,DCB=(A.B,LRECL=80)\nB\n/*\n"),
        ("SORT", "SORTIN", "//SORTIN DD *,BLKSIZE=80,CCSID=500\nB\n/*\n"),
        ("MYPGM", "INFILE", "//INFILE DD *,SYMBOLS=EXECSYS\n&HLQ..B\n/*\n"),
        ("MYPGM", "INFILE", "//INFILE DD DSN=A.B,DISP=SHR\n// DD *,LRECL=100\nB\n/*\n"),
    ],
)
def test_a_data_dd_with_an_operand_that_may_change_its_cards_is_a_row_with_no_body(program, dd, statement):
    (row,) = [r for r in jcl_job_flow(f"//J JOB\n//S EXEC PGM={program}\n{statement}") if r["kind"] == "INSTREAM"]
    assert (row["dd_name"], row.get("instream")) == (dd, None)


@pytest.mark.parametrize(
    "operands",
    [
        "BLKSIZE=80",
        "BUFNO=5",
        "LRECL=80",
        "RECFM=F",
        "RECFM=FB",
        "DCB=BLKSIZE=800",
        "DCB=(LRECL=80,RECFM=FB,BLKSIZE=800,BUFNO=2)",
        "SYMBOLS=JCLONLY",
        "SYMBOLS=(JCLONLY,SYSLOG)",
        "LRECL=80,\n//             RECFM=F",
    ],
)
@pytest.mark.parametrize("kind", ["*", "DATA"])
def test_an_operand_that_cannot_change_a_card_keeps_the_content(kind, operands):
    jcl = f"//J JOB\n//S EXEC PGM=SORT\n//SORTIN DD {kind},{operands}\nB  C\nD\n/*\n"
    (row,) = [r for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    assert row["instream"] == "B  C\nD\n"


def test_such_an_operand_keeps_a_delimited_member_and_a_call_override():
    jcl = "//J JOB\n//S EXEC PGM=X\n//IN DD DSN=A.B,DISP=SHR\n// DD *,DLM=',)',BLKSIZE=80\n//B\n,)\n"
    (row,) = [r for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    assert (row["dd_name"], row["instream"]) == ("IN", "//B\n")
    jcl = "//J JOB\n//S EXEC P\n//R.INFILE DD *,DCB=BLKSIZE=80\nB\n/*\n"
    (row,) = [r for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    assert row["instream"] == "B\n"


def test_a_data_dd_with_such_an_operand_inside_a_procedure_is_a_row_too():
    jcl = "//J JOB\n//P PROC\n//R EXEC PGM=SORT\n//SORTIN DD *,LRECL=100\nB\n/*\n//  PEND\n//S EXEC P\n"
    (row,) = [r for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    assert (row["dd_name"], row["in_proc"], row.get("instream")) == ("SORTIN", "P", None)


def test_the_data_flow_lists_a_dd_whose_data_is_not_carried():
    from gitgalaxy.core.jcl_dataflow import resolve_dataflow
    from gitgalaxy.core.jcl_flow import FlowResult, StepResult

    jcl = "//J JOB 1\n//S1 EXEC PGM=SORT\n//SORTIN DD *,LRECL=100\nB\n/*\n"
    answers, _ = resolve_dataflow(jcl_job_flow(jcl), "J", FlowResult(steps={"S1": StepResult("S1", "run")}))
    assert answers == {"S1.SORTIN": {"instream": True}}


def test_a_call_override_with_such_an_operand_stays_a_dd_star_row():
    jcl = "//J JOB\n//S EXEC P\n//R.INFILE DD *,LRECL=100\nB\n/*\n"
    assert [r["kind"] for r in jcl_job_flow(jcl) if r["dd_name"] == "INFILE"] == ["DD_STAR"]


def test_a_bare_deck_is_kept_empty():
    ((row),) = _rows("//J JOB\n//S EXEC PGM=X\n//SYSIN DD *\n")
    assert row["instream"] == ""


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    base = tmp_path_factory.mktemp("instream")
    repo = base / "jobs"
    repo.mkdir()
    (repo / "SORTJOB.jcl").write_text(JCL, encoding="utf-8")
    (repo / "PROCJOB.jcl").write_text(
        "//PROCJOB  JOB 1\n//SORTP    PROC\n//P1       EXEC PGM=SORT\n//SYSIN    DD *\n  SORT FIELDS=COPY\n/*\n"
        "//         PEND\n//R1       EXEC PROC=SORTP\n",
        encoding="utf-8",
    )
    return scan_to_db(repo, base / "scan")


def test_a_real_scan_reaches_job_sysin(scanned):
    got = [(r["job"], r["step"], r["program"], r["proc_step"], r["dd"], r["line"], r["lines"])
           for r in load_galaxy_ir(scanned).job_sysin()]  # fmt: skip
    assert got == [
        ("PROCJOB", "R1", None, "P1", "SYSIN", 4, 1),  # #4890: the procedure's deck, under the calling step
        ("SORTJOB", "S1", "SORT", None, "SYMNAMES", 4, 1),
        ("SORTJOB", "S1", "SORT", None, "SYSIN", 7, 3),
        ("SORTJOB", "S2", "ICEMAN", None, "SYSIN", 13, 2),
        ("SORTJOB", "S3", None, "SORT1", "SORTCNTL", 18, 1),
    ]
    body = next(r["body"] for r in load_galaxy_ir(scanned).job_sysin() if r["dd"] == "SYSIN" and r["line"] == 7)
    assert body == "  SORT FIELDS=(KEY,A)\n  INCLUDE COND=(1,3,CH,EQ,C'A//B')\n  OPTION COPY"


def test_an_unchanged_file_keeps_its_decks_through_a_delta_scan(scanned, tmp_path):
    session = {"target": "jobs", "git_audit": {"commit_hash": "x", "latest_commit_date": "2026-10-29T00:00:00Z"}}
    cache = StateRehydrator(str(scanned)).load_state("jobs")["ram_cache"]
    flow = cache["SORTJOB.jcl"]["job_flow"]
    assert [r["instream"] for r in flow if r["kind"] == "INSTREAM"][0] == "KEY,1,5,CH"
    db = tmp_path / "delta.db"
    RecordKeeper().record_mission([dict(n, path=p) for p, n in cache.items()], [], {}, session, str(db))
    assert [r["body"] for r in load_galaxy_ir(db).job_sysin()] == [
        r["body"] for r in load_galaxy_ir(scanned).job_sysin()
    ]


ICETOOL_JCL = """\
//TOOLJOB  JOB 'X',CLASS=A
//S1       EXEC PGM=ICETOOL
//TOOLMSG  DD SYSOUT=*
//IN1      DD DSN=A.B,DISP=SHR
//TOOLIN   DD *
  COPY FROM(IN1) TO(OUT1) USING(CTL1)
/*
//CTL1CNTL DD *
  OMIT COND=(1,2,CH,EQ,C'XX')
/*
//SORTIN   DD *
data row that is not a control card
/*
//SYSUT1   DD *
more data
/*
//CNTLLIB  DD *
too long a prefix for USING
/*
//S2       EXEC PROC=PRC
//S2.TOOLIN DD *
  COUNT FROM(IN1)
/*
"""


def _instream_dds(jcl):
    return [(r["step_name"], r["dd_name"]) for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]


def test_icetool_toolin_and_using_cntl_decks_are_instream_rows():
    got = _instream_dds(ICETOOL_JCL)
    assert ("S1", "TOOLIN") in got and ("S1", "CTL1CNTL") in got
    assert any(dd == "TOOLIN" and st == "S2" for st, dd in got)  # PROCSTEP override form


@pytest.mark.parametrize("dd", ["SORTIN", "SYSUT1", "CNTLLIB"])
def test_data_and_non_using_in_stream_dds_are_data_rows(dd):
    from gitgalaxy.core.job_flow import is_control_dd

    assert dd in {d for _, d in _instream_dds(ICETOOL_JCL)} and not is_control_dd(dd)


def test_is_control_dd_covers_the_class():
    from gitgalaxy.core.job_flow import is_control_dd

    for ok in ("SYSIN", "toolin", "S2.TOOLIN", "A1CNTL", "Z9$#CNTL", "SORTCNTL", "ctl1cntl"):
        assert is_control_dd(ok), ok
    for bad in ("CNTL", "ABCDECNTL", "SYSUT1", "CNTLLIB", "", None):
        assert not is_control_dd(bad), bad


# A DD statement whose operands run on to a `//` line keeps its deck; the row's `line` is the statement's LAST line,
# so the body starts on `line + 1` for every form (#7065).
CONTINUED_JCL = """\
//J       JOB 'X'
//S1      EXEC PGM=ICEMAN
//SYSIN   DD *,
//  DLM=ZZ
  SORT FIELDS=COPY
//NOT-A-STATEMENT
ZZ
//S2      EXEC PGM=IKJEFT01
//SYSTSIN DD DATA,
//* a comment between the lines
//  DLM=@@,
//  DCB=LRECL=80
  DSN SYSTEM(DB2A)
/*
@@
//S3      EXEC PGM=ICETOOL
//TOOLIN  DD *,DCB=(LRECL=80,
//   RECFM=FB)
  COPY FROM(IN) TO(OUT)
//SORTIN  DD *,
//  DLM=ZZ
data
ZZ
//S4      EXEC PGM=X
"""


def test_a_dd_whose_operands_continue_keeps_its_deck_and_delimiter():
    got = [(r["step_name"], r["dd_name"], r["line"], r["instream"]) for r in _rows(CONTINUED_JCL)]
    assert got == [
        ("S1", "SYSIN", 4, "  SORT FIELDS=COPY\n//NOT-A-STATEMENT"),
        ("S2", "SYSTSIN", 12, "  DSN SYSTEM(DB2A)\n/*"),
        ("S3", "TOOLIN", 18, "  COPY FROM(IN) TO(OUT)"),
        ("S3", "SORTIN", 21, "data\n"),  # #10086: a data DD, card images
    ]
    lines = CONTINUED_JCL.split("\n")
    for step, dd, line, body in got:
        assert lines[line].rstrip() == body.split("\n")[0]  # the body starts on the line after the row's `line`


def test_a_continued_data_dd_is_a_row():
    (row,) = [r for r in _rows(CONTINUED_JCL) if r["dd_name"] == "SORTIN"]
    assert row["instream"] == "data\n"


def test_a_single_line_dd_keeps_its_own_line():
    assert [r["line"] for r in _rows()] == [4, 7, 13, 18]


def test_an_unnamed_in_stream_member_takes_the_name_of_the_dd_above_it():
    """#10086: `//SYSIN DD *` then `//  DD *` is a concatenation: both decks are SYSIN's; so for a data DD."""
    jcl = "//J JOB 1\n//S1 EXEC PGM=SORT\n//SYSIN DD *\nA\n//  DD *\nB\n//SORTIN DD *\nC\n//  DD *\nD\n/*\n"
    rows = [r for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    want = [("SYSIN", "A"), ("SYSIN", "B"), ("SORTIN", "C\n"), ("SORTIN", "D\n")]
    assert [(r["dd_name"], r["instream"]) for r in rows] == want


def test_a_concatenation_of_in_stream_members_alone_is_marked_uncarried():
    """#10086: no dataset names any member, so the mark is on all of them (it was only set beside a dataset DD)."""
    jcl = "//J JOB 1\n//S1 EXEC PGM=P\n//SYSIN DD *\nA\n/*\n//  DD *\nB\n/*\n//ONE DD *\nC\n/*\n"
    marks = [(r["dd_name"], r["line"]) for r in jcl_job_flow(jcl) if r["kind"] == "UNCARRIED"]
    assert marks == [("SYSIN", 3), ("SYSIN", 6)]  # a lone `DD *` is no concatenation


def test_the_data_flow_refuses_a_concatenation_of_in_stream_members_alone():
    from gitgalaxy.core.jcl_dataflow import JclDataflowRefused, resolve_dataflow
    from gitgalaxy.core.jcl_flow import FlowResult, StepResult

    jcl = "//J JOB 1\n//S1 EXEC PGM=P\n//SYSIN DD *\nA\n/*\n//  DD *\nB\n/*\n"
    flow = FlowResult(steps={"S1": StepResult("S1", "run")})
    with pytest.raises(JclDataflowRefused, match="names no dataset"):
        resolve_dataflow(jcl_job_flow(jcl), "J", flow)


def test_a_user_programs_in_stream_data_dd_is_a_row_of_card_images():
    """#10086: `//INFILE DD *` of a step running an estate program is carried; so is a qualified (call override) one of an EXEC PROC step (the forge decides by program)."""
    jcl = "//J JOB 1\n//S1 EXEC PGM=MYPROG\n//INFILE DD *\nREC1  \n  REC2\n/*\n//S2 EXEC PROC=P\n//S.IN DD *\nX\n/*\n"
    rows = [(r["step_name"], r["dd_name"], r["instream"]) for r in jcl_job_flow(jcl) if r["kind"] == "INSTREAM"]
    assert rows == [("S1", "INFILE", "REC1\n  REC2\n"), ("S", "IN", "X\n")]


@pytest.mark.parametrize("runner", ["IKJEFT01", "IKJEFT1A", "IKJEFT1B", "DFSRRC00", "DFSRRC0"])
def test_a_runner_steps_data_dd_is_a_row_of_card_images(runner):
    """#10086: the program a runner runs reads the step's DDs, so they are kept although the runner is a utility."""
    rows = jcl_job_flow(f"//J JOB 1\n//S1 EXEC PGM={runner}\n//INFILE DD *\nA\n/*\n")
    assert [(r["dd_name"], r["instream"]) for r in rows if r["kind"] == "INSTREAM"] == [("INFILE", "A\n")]
