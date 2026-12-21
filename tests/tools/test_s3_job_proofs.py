"""#11323: S3 credits a job only when its generated Spring Batch job ran every one of its steps equal."""

import pytest
import s3_job_proofs as s3


def _case(**got):
    case = {"steps": [{"case": "post", "forged_job": {"job": "POSTTRAN", "step": "STEP15"}}, {"case": "plain"}]}
    report = {"steps": [{"case": "post", "ok": True, **got}, {"case": "plain", "ok": True}]}
    return s3.program_steps(case, report)


def test_only_a_forged_step_that_ran_equal_counts():
    assert _case() == {("POSTTRAN", "STEP15")}


@pytest.mark.parametrize("got", [{"ok": False}, {"assumed": ["x"]}, {"model_only": True}, {"cobol_only": True}])
def test_an_unequal_or_assumed_forged_step_counts_nothing(got):
    assert _case(**got) == set()


def _mode(status="equal"):
    return {"modes": {"strict": {"status": status}}}


def _utility(kind="utility (forged)", row="equal", data="equal", step=None, compared="copy"):
    result = {
        "jobs": {"BKP": {"kind": kind}},
        "rows": [{"case": "copy", "job": "BKP", "jcl_steps": ["S1.PRC001", "S2"], **_mode(row)}],
        "datasets": [{"case": compared, "job": "BKP", **_mode(data)}],
    }
    report = {"steps": [{"case": "copy", "ok": True, "gdg_created": {"A.B": {}}, **(step or {})}]}
    return s3.utility_jobs(result, report)


def test_a_utility_job_equal_in_every_row_and_dataset_counts_its_steps():
    assert _utility() == {"BKP": {"S1.PRC001", "S2"}}


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "application"},  # its program steps are stubs
        {"row": "differs"},
        {"data": "differs"},
        {"step": {"assumed": ["x"]}},
        {"compared": "other"},  # the step wrote a generation no dataset row compares
    ],
)
def test_a_utility_job_with_anything_unproven_counts_nothing(change):
    assert _utility(**change) == {}


def test_a_job_needs_every_forged_step_and_s2():
    forge = {"A": ["S1", "S2"], "B": ["S1"], "NOT_S2": ["S1"]}
    proven, missing = s3.credit(forge, {("A", "S1"), ("B", "S1"), ("NOT_S2", "S1")}, {"A", "B", "C"})
    assert proven == ["B"]
    assert missing == {
        "A": "not run equal through the generated job: S2",
        "C": "no forged run of the job",
    }


def test_no_record_is_not_measured_not_zero(tmp_path):
    assert s3.load(tmp_path / "absent.json") is None
