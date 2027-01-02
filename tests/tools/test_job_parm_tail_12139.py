"""A job PARM shorter than BDLDRPT reads (#12139, owner 2026-12-31, register X99): the tail is ASSUMED spaces."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence
import equivalence_job as eq_job
import s2_job_proofs

REPO = Path(__file__).resolve().parents[2]
CASE = {"corpus": "estate-crucible", "program": "BDLDRPT", "parm": ""}
STEP = {"case": "est-bdld-bdldrpt", "parm": "DAILY", "assume": {"parm_tail_spaces": 8}}


def test_the_driver_pads_the_parameter_area_and_keeps_the_length():
    driver = equivalence.cobol_driver("BDLDRPT", "DAILY", 8)
    assert "PIC X(8)" in driver and "VALUE 5." in driver
    assert "PIC X(5)" in equivalence.cobol_driver("BDLDRPT", "DAILY")  # every other case is unchanged


def test_the_ruled_step_is_accepted_and_reported_assumed():
    eq_job._check_parm_assume(STEP, CASE)
    note = eq_job.assumed_note(STEP["case"], CASE, STEP)["assumed"]
    assert len(note) == 1 and "X99" in note[0] and "never proven" in note[0]


@pytest.mark.parametrize(
    ("step", "case", "why"),
    [
        (STEP, {**CASE, "program": "OTHER"}, "ruled only"),
        ({**STEP, "assume": {"parm_tail_spaces": 9}}, CASE, "ruled only"),
        ({**STEP, "assume": {"parm_tail_spaces": 8, "outrec_over_lrecl": 1}}, CASE, "ruled only"),
        ({**STEP, "parm": "WEEKLY01"}, CASE, "shorter than 8"),
        ({**STEP, "parm": ""}, CASE, "shorter than 8"),
    ],
)
def test_anything_else_is_refused(step: dict, case: dict, why: str):
    with pytest.raises(eq_job.Unsupported, match=why):
        eq_job._check_parm_assume(step, case)


@pytest.mark.parametrize(("job", "parm"), [("BDLDADD", "DAILY"), ("BDLDPRCJ", "MONTHLY"), ("BDLDRST", "MONTHLY")])
def test_the_job_case_is_credited_as_assumed_never_proven(job: str, parm: str):
    path = REPO / "tests" / "equivalence" / "jobs" / f"estate-job-{job.lower()}.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    assert case["steps"][-1]["parm"] == parm and case["steps"][-1]["assume"] == {"parm_tail_spaces": 8}
    key = ("estate-crucible", job)
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "X99" and key in s2_job_proofs.ASSUMED_CREDIT
    record = json.loads((REPO / "tests" / "fixtures" / "s2_job_proofs.json").read_text(encoding="utf-8"))
    estate = record["estates"]["estate-crucible"]
    assert job not in estate["proven_jobs"] and job in estate["assumed_jobs"]


@pytest.mark.parametrize(
    ("job", "step", "config", "start"),
    [
        ("BDLDADD", "ADDQ.RPT020", "BdldaddJobConfig", "PROD.BDLD.TRANS"),
        ("BDLDPRCJ", "MONTH.RPT020", "BdldprcjJobConfig", "PROD.BDLD.TRANS"),
        # JOB RESTART=LOAD020: the generated job starts there, so its start is the skipped sort's data set
        ("BDLDRST", "LOAD020", "BdldrstJobConfig", "PROD.BDLD.SORTED"),
    ],
)
def test_the_job_case_launches_the_generated_job(job: str, step: str, config: str, start: str):
    path = REPO / "tests" / "equivalence" / "jobs" / f"estate-job-{job.lower()}.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    (forged,) = [s["forged_job"] for s in case["steps"] if "forged_job" in s]
    assert (forged["job"], forged["step"], forged["config"]) == (job, step, config)
    assert list(forged["whole_job"]["starts"]) == [start] and forged["whole_job"]["writes"]


def test_the_owner_credited_the_six_batch_badlands_jobs():
    """Owner 2027-01-01 (#12139): BDLDUT2 earns it once CPY020 runs equal (X93), with the other five."""
    got = {job for estate, job in s2_job_proofs.ASSUMED_CREDIT if estate == "estate-crucible"}
    assert got == {"BDLDADD", "BDLDCHK", "BDLDPRCJ", "BDLDRST", "BDLDUT2", "BDLDUT3"}
