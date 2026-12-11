"""#4891 [c:ca3be8e8]: the forged job's flat datasets against the IEFBR14 / IEBGENER end states in `dsutil_scenarios.json`.

`tests/equivalence/jcl/fixture/dsutil_scenarios.json` holds IBM-written answers: per case the ordered end states
(`events`: cataloged | kept | deleted) the tracked datasets reach. Here the answers' own JCL is scanned, forged and every
generated job RUN under Spring Batch (`equivalence_forged_spring.run_forged`); what each job leaves in the datasets
directory is compared with the LAST event. Each case is one of:

  * agreeing: a dataset is on disk after the run unless the last event is `deleted`;
  * refused: the forge generates no job for it (an IEBCOPY step is a build program), so no end state is claimed;
  * failing: BR14NOF names an absent DISP=OLD data set; IBM fails the allocation and runs no step (answer A1, ASSUMED
    for the flush of the later step), so the forged step must fail by name and never end RC=0.

  * GENNOIN (no SYSUT1 DD, answer A2 assumes RC 12): the step is not run as a copy; it fails by name and leaves no data
    set, so it never ends RC=0 with an invented SYSUT2.

An abnormal-end DISP is checked on the forge's own Java in `test_jcl_forged_job_abend_disp_4891.py`.

What this does not show: `cataloged` against `kept` (the forge keeps no catalog for a flat data set, so both are "on
disk"), the events between the first and the last, or the RC 12 itself (the forge refuses the step instead).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_forged_spring as efs  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db  # noqa: E402

DOC = json.loads((TESTS / "equivalence" / "jcl" / "fixture" / "dsutil_scenarios.json").read_text("utf-8"))
EVENT_CASES = [c for c in DOC["cases"] if c.get("events")]
REFUSED_JOBS = {"CPYSEL", "CPYEXC", "CPYALL"}  # their S3 runs IEBCOPY, which the forge does not generate a job for

needs_spring = pytest.mark.skipif(efs.classpath() is None, reason="no Spring Batch jars in the local Maven repository")


def test_the_event_cases_are_the_ones_this_check_knows():
    assert {c["job"] for c in EVENT_CASES} == {"BR14CAT", "BR14DFT", "GENCPY", "GENEMP"} | REFUSED_JOBS
    for c in EVENT_CASES:  # the last event is what a final directory listing can show
        assert c["events"][-1][1] in {"cataloged", "kept", "deleted"}


def test_no_answer_codes_an_abnormal_disposition():
    """DISP=(status,normal,abnormal): a third subparameter. None is coded here, so `events` cannot test one."""
    disps = [m for line in DOC["flow_jcl"] for m in re.findall(r"DISP=\(([^)]*)\)", line)]
    assert disps and all(len(d.split(",")) <= 2 for d in disps)


@pytest.fixture(scope="module")
def forged_run(tmp_path_factory):
    work = tmp_path_factory.mktemp("dsutil")
    (work / "estate" / "jcl").mkdir(parents=True)
    (work / "estate" / "cbl").mkdir()
    (work / "estate" / "jcl" / "DSU.jcl").write_text("\n".join(DOC["flow_jcl"]) + "\n", encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(work / "estate", work / "scan"))
    names = [c["job"] for c in DOC["cases"]]
    forge = efs.forge_estate(ir, work / "estate", "cbl", {"DSU": "DSU.jcl"}, utility_jobs=names)
    run = efs.run_forged(forge, {}, work / "datasets", work / "build")
    assert run is not None
    return forge, run


@needs_spring
@pytest.mark.slow(reason="compiles and runs the forged jobs under Spring Batch once (about 12 s locally)")
def test_the_datasets_a_forged_job_leaves_match_the_last_end_state(forged_run):
    _forge, run = forged_run
    wrong = []
    for case in EVENT_CASES:
        if case["job"] in REFUSED_JOBS:
            continue
        left = run["datasets_by_job"]["strict"][case["job"]]
        for dsn, last in ((t, [e[1] for e in case["events"] if e[0] == t][-1]) for t in case["track"]):
            if (dsn in left) != (last != "deleted"):
                wrong.append((case["id"], dsn, last, sorted(left)))
    assert not wrong, "\n".join(map(str, wrong))


@needs_spring
def test_the_jobs_with_an_iebcopy_step_are_not_forged(forged_run):
    forge, run = forged_run
    by_job = {j.job: j for j in forge.jobs}
    for job in REFUSED_JOBS:
        assert not by_job[job].forged, job
        assert job not in run["strict"]


@needs_spring
def test_an_old_data_set_that_does_not_exist_fails_the_step_by_name(forged_run):
    """BR14NOF: DISP=OLD on a data set that is not there is a failed allocation in IBM, never an RC=0 step."""
    _forge, run = forged_run
    job = run["strict"]["BR14NOF"]
    assert job["status"] == "FAILED"
    status, why = job["steps"]["S1"]
    assert status == "FAILED" and "DATA SET NOT FOUND" in why and "PRB.UTIL.MISSING" in why
    assert "S2" not in job["steps"]  # the later step is not run either
    assert run["datasets_by_job"]["strict"]["BR14NOF"] == {}


@needs_spring
def test_iebgener_without_a_sysut1_dd_is_refused_never_rc0(forged_run):
    """GENNOIN: A2 (ASSUMED) says RC 12; the forge names the missing SYSUT1 and fails the step, writing nothing."""
    _forge, run = forged_run
    job = run["strict"]["GENNOIN"]
    assert job["status"] == "FAILED"
    status, why = job["steps"]["S1"]
    assert status == "FAILED" and "SYSUT1 is not a dataset" in why
    assert run["datasets_by_job"]["strict"]["GENNOIN"] == {}
