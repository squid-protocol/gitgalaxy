"""#10497: CardDemo's sort / backup / report utility jobs (SORTTEST, REPRTEST, PRTCATBL)."""

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_job  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dfsort  # noqa: E402

CASE_DIR = ROOT / "tests/equivalence/carddemo-sort-sorttest"
JOBS = ROOT / "tests/equivalence/jobs"

# samples/jcl/SORTTEST.jcl STEP05R
SYMNAMES = "TRAN-CARD-NUM,263,16,ZD\nTRAN-PROC-DT,305,10,CH\nPARM-DATE,C'2022-06-02'\n"
SYSIN = " SORT FIELDS=(TRAN-CARD-NUM,A) \n INCLUDE COND=(TRAN-PROC-DT,EQ,PARM-DATE)\n"


def _job(name):
    """The case as the runner reads it (#11323): the GDG wiring and LIMITs come from the corpus JCL, so these need the clone."""
    job = json.loads((JOBS / f"{name}.json").read_text())
    clone = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / job["corpus"]
    if not clone.is_dir():
        pytest.skip(f"no {job['corpus']} clone")
    return equivalence_job.read_gdg_wiring(equivalence_job.read_dd_wiring(job, clone), clone)


def _cases(job):
    def load(name):
        return json.loads((ROOT / "tests/equivalence" / name / "case.json").read_text())

    return equivalence_job.load_steps(job, load)


def test_the_committed_program_is_the_dfsort_lowering():
    lowered = dfsort.cobol_program(dfsort.parse(SYSIN, SYMNAMES), 350, ["SORTIN"])
    assert (CASE_DIR / "DFSORTST.cbl").read_text() == lowered


def test_the_input_exercises_the_include_and_has_one_record_per_key():
    rows = (CASE_DIR / "sortin.txt").read_text().splitlines()
    keys = [r[262:278] for r in rows]
    assert {len(r) for r in rows} == {350}
    assert len(set(keys)) == len(keys), "no EQUALS: equal keys have no promised order"
    assert keys != sorted(keys)
    # the day is kept; the day before, the day after and the same day of another year are dropped
    assert {r[304:314] for r in rows} == {"2022-06-01", "2022-06-02", "2022-06-03", "2021-06-02"}
    assert (JOBS / "carddemo-sorttest-bkup-g1.txt").read_text() == (CASE_DIR / "sortin.txt").read_text()


@pytest.mark.parametrize("name", ["carddemo-job-sorttest", "carddemo-job-reprtest"])
def test_the_committed_job_cases_pass_the_job_rules(name):
    job = _job(name)
    equivalence_job.check_job(job, _cases(job))


def test_a_one_step_job_is_allowed_for_a_lowered_sort_or_its_own_job_step_only():
    job = _job("carddemo-job-sorttest")
    cases = _cases(job)
    cases["carddemo-sort-sorttest"] = {**cases["carddemo-sort-sorttest"], "program": "CBTRN02C", "job": "OTHERJOB"}
    with pytest.raises(equivalence_job.Unsupported, match="at least two steps"):
        equivalence_job.check_job(job, cases)


def test_the_reproc_deck_is_the_control_member_statement():
    assert (JOBS / "carddemo-reproct.idc").read_text().split() == ["REPRO", "INFILE(FILEIN)", "OUTFILE(FILEOUT)"]


def test_prtcatbl_edit_mask_is_modelled_since_10564():
    # app/jcl/PRTCATBL.jcl: #10564 models the ZD EDIT=(T.. pattern); the 41-byte vs LRECL=40 note stays the blocker
    symnames = "TRANCAT-ACCT-ID,1,11,ZD\nTRANCAT-TYPE-CD,12,2,CH\nTRANCAT-CD,14,4,ZD\nTRAN-CAT-BAL,18,11,ZD\n"
    sysin = (
        " SORT FIELDS=(TRANCAT-ACCT-ID,A,TRANCAT-TYPE-CD,A,TRANCAT-CD,A)\n"
        " OUTREC FIELDS=(TRANCAT-ACCT-ID,X,TRANCAT-TYPE-CD,X,TRANCAT-CD,X,\n"
        "   TRAN-CAT-BAL,EDIT=(TTTTTTTTT.TT),9X)\n"
    )
    outrec = dfsort.parse(sysin, symnames).outrec
    assert outrec[-2:] == (dfsort.Edit(18, 11, "TTTTTTTTT.TT"), dfsort.Fill(9, False))
    with pytest.raises(dfsort.Refused, match="only a pattern of T digit places"):
        dfsort.parse(sysin.replace("TTTTTTTTT.TT", "IIIIIIIII.TT"), symnames)


def test_prtcatbl_outrec_builds_41_bytes_against_sortout_lrecl_40():
    # app/jcl/PRTCATBL.jcl's SORTOUT DD says LRECL=40, and the OUTREC as written builds 11+1+2+1+4+1+12+9 = 41.
    # ICE043A reason 9 (F4) is the OUTREC *shorter* than LRECL case; no IBM result is cited for a longer one, so the
    # job case runs on an ASSUMED outcome (owner 2026-12-09) and is never proven.
    symnames = "TRANCAT-ACCT-ID,1,11,ZD\nTRANCAT-TYPE-CD,12,2,CH\nTRANCAT-CD,14,4,ZD\nTRAN-CAT-BAL,18,11,ZD\n"
    sysin = (
        " SORT FIELDS=(TRANCAT-ACCT-ID,A,TRANCAT-TYPE-CD,A,TRANCAT-CD,A)\n"
        " OUTREC FIELDS=(TRANCAT-ACCT-ID,X,TRANCAT-TYPE-CD,X,TRANCAT-CD,X,\n"
        "   TRAN-CAT-BAL,EDIT=(TTTTTTTTT.TT),9X)\n"
    )
    outrec = dfsort.parse(sysin, symnames).outrec
    sortout_lrecl = 40
    assert sum(dfsort._out_len(item) for item in outrec) == 41 > sortout_lrecl


def test_prtcatbl_job_case_declares_the_assumption_and_passes_the_checker():
    job = _job("carddemo-job-prtcatbl")
    cases = _cases(job)
    equivalence_job.check_job(job, cases)
    sort_step = job["steps"][-1]
    assert sort_step["assume"] == {"outrec_over_lrecl": 40}
    assert cases["carddemo-sort-prtcatbl"]["datasets"]["SORTOUT"]["reclen"] == 41


@pytest.mark.parametrize("assume", [{}, {"outrec_over_lrecl": 41}, {"outrec_over_lrecl": 0}, {"other": 1}])
def test_a_sort_assume_must_name_the_lrecl_the_outrec_exceeds(assume):
    job = _job("carddemo-job-prtcatbl")
    cases = _cases(job)
    job["steps"][-1]["assume"] = assume
    with pytest.raises(equivalence_job.Unsupported):
        equivalence_job.check_job(job, cases)


def test_a_sort_assume_on_a_sort_whose_output_is_not_longer_is_refused():
    job = _job("carddemo-job-prtcatbl")
    cases = _cases(job)
    cases["carddemo-sort-prtcatbl"]["datasets"]["SORTOUT"]["reclen"] = 40
    with pytest.raises(equivalence_job.Unsupported):
        equivalence_job.check_job(job, cases)


# app/jcl/PRTCATBL.jcl's DELDEF shape, ahead of a PROC step the utility runner stops at (#10497)
DELDEF = (
    "//PRTCATBL JOB 'X'\n"
    "//DELDEF   EXEC PGM=IEFBR14\n"
    "//THEFILE  DD DISP=(MOD,DELETE),UNIT=SYSDA,SPACE=(TRK,(1,1),RLSE),\n"
    "//         DSN=A.TCATBALF.REPT\n"
    "//STEP05R  EXEC PROC=REPROC\n"
)


def test_a_leading_mod_delete_of_an_absent_dataset_runs_and_is_logged():
    assert equivalence_job.job_utility_steps(DELDEF, "PRTCATBL") == ["DELDEF: A.TCATBALF.REPT deleted"]


@pytest.mark.parametrize(
    ("jcl", "job", "refused"),
    [
        (DELDEF.replace("(MOD,DELETE)", "(MOD,CATLG)"), "PRTCATBL", "left behind"),
        (DELDEF, "OTHERJOB", "the case's job is"),
        ("//PRTCATBL JOB 'X'\n//S1 EXEC PGM=SORT\n", "PRTCATBL", "no leading IEFBR14"),
        (DELDEF.replace("UNIT=SYSDA", "RETPD=1"), "PRTCATBL", "RETPD is not modelled"),
        (DELDEF.replace("(MOD,DELETE)", "(OLD,DELETE)"), "PRTCATBL", "which no earlier step left"),
    ],
)
def test_utility_steps_the_case_could_not_carry_are_refused(jcl, job, refused):
    with pytest.raises(equivalence_job.Unsupported, match=refused):
        equivalence_job.job_utility_steps(jcl, job)


def test_the_prtcatbl_job_case_runs_its_deldef_step():
    assert _job("carddemo-job-prtcatbl")["utility_steps"] == "@corpus/app/jcl/PRTCATBL.jcl"


@pytest.mark.parametrize(("key", "value"), [("corpus", None), ("utility_steps", "carddemo-reproct.idc")])
def test_utility_steps_need_a_corpus_and_a_corpus_path(key, value):
    job = _job("carddemo-job-prtcatbl")
    cases = _cases(job)
    job[key] = value
    with pytest.raises(equivalence_job.Unsupported):
        equivalence_job.check_job(job, cases)
