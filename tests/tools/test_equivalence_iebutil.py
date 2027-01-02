"""#12139 (register X97): the job harness's `"ieb"` step -- IEBUPDTE, IEBPTPCH and IEBCOMPR of one JCL job, the model
against the generated Spring job. The JCL here is made up; BDLDUT3 has the same three shapes."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence as api  # noqa: E402
import equivalence_dsntiaul as generated  # noqa: E402
import equivalence_iebutil as ieb  # noqa: E402
import equivalence_job as harness  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402

JCL = """//MADEUP   JOB CLASS=A
//UPD      EXEC PGM=IEBUPDTE,PARM='NEW'
//SYSPRINT DD SYSOUT=*
//SYSUT2   DD DSN=MADE.UP.NOTES,DISP=(NEW,CATLG,DELETE),UNIT=SYSDA,
//             SPACE=(TRK,(1,1,1)),DCB=(RECFM=FB,LRECL=80)
//SYSIN    DD *
./ ADD NAME=NOTE1,LIST=ALL
LINE ONE
LINE TWO
./ ENDUP
/*
//OTHER    EXEC PGM=IEFBR14
//PCH      EXEC PGM=IEBPTPCH
//SYSPRINT DD SYSOUT=*
//SYSUT1   DD DSN=MADE.UP.NOTES,DISP=SHR
//SYSUT2   DD SYSOUT=A
//SYSIN    DD *
 PRINT TYPORG=PO,MAXFLDS=1
 MEMBER NAME=NOTE1
 RECORD FIELD=(8)
/*
//SEED     EXEC PGM=IEBGENER
//SYSUT1   DD DSN=MADE.UP.RIGHT,DISP=SHR
//SYSUT2   DD DSN=MADE.UP.LEFT,DISP=(NEW,CATLG),DCB=(RECFM=FB,LRECL=20)
//CMP      EXEC PGM=IEBCOMPR
//SYSPRINT DD SYSOUT=*
//SYSUT1   DD DSN=MADE.UP.LEFT,DISP=SHR
//SYSUT2   DD DSN=MADE.UP.RIGHT,DISP=SHR
//SYSIN    DD *
 COMPARE TYPORG=PS
/*
//
"""
STEPS = ["UPD", "PCH", "CMP"]
NOTE = "MADE.UP.NOTES(NOTE1)"
LEFT, RIGHT = "MADE.UP.LEFT", "MADE.UP.RIGHT"


def _job(steps: list[str] = STEPS) -> tuple[dict, dict]:
    step = {
        "case": "made-up-ieb",
        "ieb": {"jcl": "@corpus/jcl/MADEUP.jcl", "steps": steps, "datasets": {LEFT: 20, RIGHT: 20}},
        "inputs": {LEFT: "@corpus/left.bin", RIGHT: "@corpus/right.bin"},
    }
    return {"kind": "job", "job": "MADEUP", "corpus": "made-up", "steps": [step]}, step


def _sources(right: bytes) -> dict:
    return {LEFT: (20, b"A" * 40), RIGHT: (20, right)}


def test_the_slice_keeps_the_named_steps_statements_and_nothing_else():
    text, steps = ieb.slice_jcl(JCL, STEPS)
    assert "IEFBR14" not in text and "IEBGENER" not in text
    assert text.startswith("//IEBSLICE JOB CLASS=A\n//UPD      EXEC PGM=IEBUPDTE,PARM='NEW'\n")
    assert "//             SPACE=(TRK,(1,1,1)),DCB=(RECFM=FB,LRECL=80)\n" in text
    assert [s["program"] for s in steps] == ["IEBUPDTE", "IEBPTPCH", "IEBCOMPR"]
    assert steps[1]["dds"] == {"SYSPRINT": None, "SYSUT1": "MADE.UP.NOTES", "SYSUT2": None, "SYSIN": None}
    assert steps[0]["sysin"].split("\n")[0] == "./ ADD NAME=NOTE1,LIST=ALL"


@pytest.mark.parametrize("name", ["SEED", "NOSUCH"])
def test_a_step_that_is_not_a_modelled_utility_is_refused(name):
    with pytest.raises(Unsupported):
        ieb.slice_jcl(JCL, [name])


@pytest.mark.parametrize(("right", "rc"), [(b"A" * 40, 0), (b"A" * 39 + b"B", 8), (b"A" * 20, 8)])
def test_the_model_writes_members_prints_and_compares(right, rc):
    left, codes = ieb.model(ieb.slice_jcl(JCL, STEPS)[1], _sources(right))
    assert codes == [0, 0, rc]
    assert left[NOTE] == b"LINE ONE".ljust(80) + b"LINE TWO".ljust(80)
    assert left[ieb.SPOOL] == b"LINE ONE\nLINE TWO\n"
    assert left["MADE.UP.NOTES"] == b""


def test_printing_a_member_no_step_added_is_refused():
    with pytest.raises(Unsupported, match="not in the library"):
        ieb.model(ieb.slice_jcl(JCL, ["PCH"])[1], _sources(b""))


COPY_JCL = """//MADEUP   JOB CLASS=A
//CPY      EXEC PGM=IEBCOPY
//SYSPRINT DD SYSOUT=*
//SYSUT1   DD DSN=MADE.UP.LOADLIB,DISP=SHR
//SYSUT2   DD DSN=MADE.UP.LOADBAK,DISP=OLD
//SYSIN    DD *
 COPY OUTDD=SYSUT2,INDD=SYSUT1
 SELECT MEMBER=(ONE,TWO)
/*
//
"""


def _members(*names: str, library: str = "MADE.UP.LOADLIB") -> dict:
    return {f"{library}({m})": (8, m.ljust(8).encode()) for m in names}


def test_the_model_copies_the_selected_members_only():
    left, codes = ieb.model(ieb.slice_jcl(COPY_JCL, ["CPY"])[1], _members("ONE", "TWO", "THREE"))
    assert codes == [0]
    assert left["MADE.UP.LOADBAK(ONE)"] == b"ONE     " and left["MADE.UP.LOADBAK(TWO)"] == b"TWO     "
    assert "MADE.UP.LOADBAK(THREE)" not in left


@pytest.mark.parametrize(
    "sources, why",
    [
        (_members("ONE"), "lacks a member"),
        (_members("ONE", "TWO") | _members("TWO", library="MADE.UP.LOADBAK"), "already holds"),
    ],
)
def test_a_copy_ibm_states_no_return_code_for_here_is_refused(sources, why):
    with pytest.raises(Unsupported, match=why):
        ieb.model(ieb.slice_jcl(COPY_JCL, ["CPY"])[1], sources)


def test_the_job_case_is_accepted_as_one_step_and_each_data_set_is_given_once():
    job, step = _job()
    cases = harness.load_steps(job, api.load_case)
    assert cases["made-up-ieb"]["datasets"][LEFT]["reclen"] == 20
    harness.check_job(job, cases)
    del step["inputs"][RIGHT]
    with pytest.raises(Unsupported, match="once"):
        harness.check_job(job, cases)


def test_a_spec_without_a_job_corpus_is_refused():
    job, step = _job()
    del job["corpus"]
    with pytest.raises(Unsupported, match="needs a job corpus"):
        ieb.check(job, step)


@pytest.mark.skipif(not generated.can_run_java(db2_jar=False), reason="needs a JDK and the Spring jars")
@pytest.mark.slow(reason="compiles and runs the generated Spring job")
def test_the_generated_job_matches_the_model_with_an_unequal_compare(tmp_path):
    (tmp_path / "corpus" / "jcl").mkdir(parents=True)
    (tmp_path / "corpus" / "jcl" / "MADEUP.jcl").write_bytes(JCL.encode())
    (tmp_path / "corpus" / "left.bin").write_bytes(b"A" * 40)
    (tmp_path / "corpus" / "right.bin").write_bytes(b"A" * 39 + b"B")
    job, step = _job()
    report: dict = {"steps": []}
    ok = ieb.run(api, job, step, {}, {}, report, tmp_path / "corpus", tmp_path / "work", False)
    (entry,) = report["steps"]
    assert ok, entry
    assert entry["return_code"] == {"assumed": [0, 0, 8], "java": ["RC=0", "RC=0", "RC=8"]}
    assert entry["outputs"][NOTE] == {"equal": 2, "records": 2}
    assert entry["outputs"][ieb.SPOOL] == {"equal": 2, "records": 2}
    assert entry["assumed"] == [ieb.ASSUMED]


def test_a_compared_data_set_may_be_fed_from_an_earlier_step(tmp_path):
    (tmp_path / "corpus" / "jcl").mkdir(parents=True)
    (tmp_path / "corpus" / "jcl" / "MADEUP.jcl").write_bytes(JCL.encode())
    (tmp_path / "corpus" / "left.bin").write_bytes(b"A" * 40)
    job, step = _job()
    step["inputs"] = {LEFT: "@corpus/left.bin"}
    step["feeds"] = {RIGHT: {"step": "sort", "dd": "SORTOUT"}}
    ieb.check(job, step)
    outputs = {"sort": {"SORTOUT": b"A" * 39 + b"B"}}
    report: dict = {"steps": []}
    assert ieb.run(api, job, step, {}, outputs, report, tmp_path / "corpus", tmp_path / "work", True)
    assert report["steps"][0]["return_code"] == {"assumed": [0, 0, 8]}
    assert outputs["made-up-ieb"][ieb.SPOOL] == b"LINE ONE\nLINE TWO\n"
