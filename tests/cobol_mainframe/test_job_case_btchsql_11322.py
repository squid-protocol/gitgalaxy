"""#11322: the `dsntep2` job step (CBSA BTCHSQL): a one-step JCL job running DSNTEP2 under IKJEFT01. No Db2 and no corpus."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_dsntep2 as tep2  # noqa: E402
import equivalence_job  # noqa: E402
import s2_job_proofs  # noqa: E402

JOB = json.loads((ROOT / "tests/equivalence/jobs/cbsa-job-btchsql.json").read_text())
JCL = """//MYJOB JOB 'SQL'
//JOBLIB  DD  DISP=SHR,DSN=X.LOAD
//S1      EXEC PGM=IKJEFT01,DYNAMNBR=20
//SYSTSPRT DD  SYSOUT=*
//SYSPRINT DD  SYSOUT=*
//SYSTSIN  DD  *
  DSN SYSTEM(DB2X)
  RUN PROGRAM(DSNTEP2) PLAN(P) PARMS('/ALIGN(MID)')
  END
//SYSIN    DD  *
SELECT * FROM T ;
/*
"""
DESCRIBED = """ 453  CHARACTER              4  A                              1
 385  DATE                  10  B                              1
 485  DECIMAL            12, 2  C                              1

 Number of columns: 3
"""


def test_the_step_is_read_from_the_jcl():
    run, sysin, kinds = tep2.call(JCL, "MYJOB")
    assert (run.program, run.parms, sysin.strip()) == ("DSNTEP2", "/ALIGN(MID)", "SELECT * FROM T ;")
    assert kinds["SYSPRINT"] == "SYSOUT"


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("//SYSPRINT DD  SYSOUT=*", "//SYSPRINT DD  SYSOUT=*\n//OTHER    DD  DUMMY", "DD OTHER"),
        ("//SYSIN    DD  *\nSELECT * FROM T ;\n/*\n", "", "in-stream"),
        ("//S1 ", "//S0      EXEC PGM=IEFBR14\n//S1 ", "2 steps"),
        ("DYNAMNBR=20", "COND=(8,LT)", "COND"),
    ],
)
def test_anything_else_is_refused(old, new, why):
    assert old in JCL
    with pytest.raises(tep2.Unsupported, match=why):
        tep2.call(JCL.replace(old, new, 1), "MYJOB")


def test_values_are_written_as_jdbc_writes_them():
    char, date, decimal = tep2.column_types(DESCRIBED)
    assert (char, date, decimal) == (452, 384, 484)
    assert [tep2.value(v, decimal) for v in ("[.00]", "[-.01]", "[12.50]", "NULL")] == ["0.00", "-0.01", "12.50", None]
    assert tep2.value("[.x ]", char) == ".x "


def test_a_type_whose_text_was_never_compared_is_refused():
    with pytest.raises(tep2.Unsupported, match="type 392"):
        tep2.column_types(DESCRIBED.replace("385  DATE     ", "393  TIMESTAMP"))
    with pytest.raises(tep2.Unsupported, match="could not be read"):
        tep2.column_types(DESCRIBED.replace("columns: 3", "columns: 4"))


def test_the_return_code_and_every_row_of_both_runs_must_match():
    want = tep2.dsntep2.Result(rc=0, sysprint=["| a |", "| b |"])
    assert tep2.compare(want, "RC=0", ["| b |", "| a |", "| a |", "| b |"])[0]
    assert not tep2.compare(want, "RC=8", ["| a |", "| b |"] * 2)[0]
    assert not tep2.compare(want, "RC=0", ["| a |", "| c |"] * 2)[0]
    assert not tep2.compare(want, "RC=0", ["| a |", "| b |", "| a |"])[0]
    assert not tep2.compare(want, "RC=0", [])[0]


def test_the_committed_job_passes_the_job_rules():
    cases = equivalence_job.load_steps(JOB, lambda name: pytest.fail(f"no case.json is read for {name}"))
    assert cases["btchsql"]["program"] == "DSNTEP2"
    equivalence_job.check_job(JOB, cases)


@pytest.mark.parametrize(
    "change",
    [{"job": ""}, {"steps": [{**JOB["steps"][0], "inputs": {}}]}, {"steps": [{"case": "x", "dsntep2": {"jcl": "a"}}]}],
)
def test_another_shape_of_case_is_refused(change):
    job = {**JOB, **change}
    with pytest.raises(tep2.Unsupported):
        tep2.check(job, job["steps"][0])


def test_the_job_is_recorded_as_assumed_not_as_without_an_oracle():
    key = ("cics-banking-sample-application-cbsa", "BTCHSQL")
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "Q11"
    assert (key[0], "DSNTEP2") not in s2_job_proofs.NO_ORACLE_STEP
