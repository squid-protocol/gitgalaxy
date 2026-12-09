"""#10497: CardDemo's program-read jobs (READACCT, READCARD, READCUST, READXREF); CBEXPORT / CBIMPORT stay blocked."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_job  # noqa: E402

JOBS = ROOT / "tests/equivalence/jobs"
READS = ["readcard", "readcust", "readxref"]


def _cases(job):
    def load(name):
        return json.loads((ROOT / "tests/equivalence" / name / "case.json").read_text())

    return equivalence_job.load_steps(job, load)


@pytest.mark.parametrize("name", READS)
def test_each_read_job_passes_the_job_rules(name):
    job = json.loads((JOBS / f"carddemo-job-{name}.json").read_text())
    assert job["job"] == name.upper()
    equivalence_job.check_job(job, _cases(job))


def test_a_one_step_program_job_of_another_jcl_job_is_refused():
    job = json.loads((JOBS / "carddemo-job-readxref.json").read_text())
    cases = _cases(job)
    cases["carddemo-readxref"] = {**cases["carddemo-readxref"], "job": "SOMETHING"}
    with pytest.raises(equivalence_job.Unsupported, match="at least two steps"):
        equivalence_job.check_job(job, cases)


def test_a_one_step_job_with_no_job_name_is_refused():
    job = json.loads((JOBS / "carddemo-job-readxref.json").read_text())
    job.pop("job")
    with pytest.raises(equivalence_job.Unsupported, match="at least two steps"):
        equivalence_job.check_job(job, _cases(job))


def test_readacct_job_passes_the_job_rules():
    job = json.loads((JOBS / "carddemo-job-readacct.json").read_text())
    assert job["job"] == "READACCT"
    equivalence_job.check_job(job, _cases(job))


def test_readacct_step_has_no_committed_port_so_the_det_translation_is_used():
    # carddemo-readacct is proven by the det sweep (no committed port): the job step takes the det translator's port
    assert not equivalence_job.has_committed_port("carddemo-readacct", {})
    assert equivalence_job.has_committed_port("carddemo-readcard", {})
    assert equivalence_job.has_committed_port("anything", {"port_from": "carddemo-readcard"})


def test_a_step_with_a_committed_port_is_not_translated(tmp_path):
    assert equivalence_job.det_port_dir("carddemo-readcard", {}, tmp_path, tmp_path) is None


def test_cbexport_and_cbimport_have_no_job_case_and_keep_their_blocker():
    assert not (JOBS / "carddemo-job-cbexport.json").exists()
    assert not (JOBS / "carddemo-job-cbimport.json").exists()
    entries = json.loads((ROOT / "tests/cobol_mainframe/port_blockers.json").read_text())
    p038 = [e for e in entries["blockers"] if e.get("id") == "P038"]
    assert p038 and {"cbexport", "cbimport"} <= set(p038[0]["programs"])


def test_only_a_det_port_case_gets_the_det_translation(tmp_path):
    assert equivalence_job.is_det_port_case("carddemo-readacct")
    assert not equivalence_job.is_det_port_case("carddemo-readcard")
    assert not equivalence_job.is_det_port_case("no-such-case")
    assert equivalence_job.det_port_dir("no-such-case", {}, tmp_path, tmp_path) is None
