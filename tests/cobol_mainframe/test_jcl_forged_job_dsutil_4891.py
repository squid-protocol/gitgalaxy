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

The events between the first and the last are checked by running each job cut after its first k steps (a prefix job):
what is on disk after step k must match the end state the answer reaches at that step.

What this does not show: `cataloged` against `kept` (the forge keeps no catalog for a flat data set, so both are "on
disk"), or the RC 12 itself (the forge refuses the step instead).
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


@needs_spring
@pytest.mark.slow(reason="compiles and runs the forged jobs under Spring Batch once")
def test_a_sysut1_less_iebgener_with_a_named_sysut2_is_refused_whatever_its_disp(tmp_path):
    """GENNOIN's SYSUT2 is SYSOUT. With a named SYSUT2 coded (NEW,CATLG,DELETE / NEW,CATLG,KEEP) IBM ends RC 12 (A2,
    ASSUMED), which is not an abend: the normal DISP would leave an empty cataloged data set. The forge cannot say that
    and refuses by name, leaving nothing on disk, for the abnormal DISP as for none."""
    jcl = []
    for name, disp in (("GENNOD", "(NEW,CATLG,DELETE)"), ("GENNOK", "(NEW,CATLG,KEEP)"), ("GENNOP", "(NEW,CATLG)")):
        jcl += [
            f"//{name:<8} JOB (ACCT),'NO SYSUT1',CLASS=A,MSGCLASS=A",
            "//S1       EXEC PGM=IEBGENER",
            "//SYSPRINT DD SYSOUT=A",
            "//SYSIN    DD DUMMY",
            f"//SYSUT2   DD DSN=PRB.UTIL.NS{name[-1]},DISP={disp},UNIT=SYSDA,SPACE=(TRK,1),",
            "//            DCB=(RECFM=FB,LRECL=80)",
        ]
    (tmp_path / "estate" / "jcl").mkdir(parents=True)
    (tmp_path / "estate" / "cbl").mkdir()
    (tmp_path / "estate" / "jcl" / "NS.jcl").write_text("\n".join(jcl) + "\n", encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp_path / "estate", tmp_path / "scan"))
    names = ["GENNOD", "GENNOK", "GENNOP"]
    forge = efs.forge_estate(ir, tmp_path / "estate", "cbl", {"NS": "NS.jcl"}, utility_jobs=names)
    run = efs.run_forged(forge, {}, tmp_path / "datasets", tmp_path / "build")
    assert run is not None
    for name in names:
        job = run["strict"][name]
        status, why = job["steps"]["S1"]
        assert job["status"] == "FAILED" and status == "FAILED" and "SYSUT1 is not a dataset" in why, (name, job)
        assert run["datasets_by_job"]["strict"][name] == {}, name


# Per case: the step count of each prefix job and whether the tracked data set is then on disk, read off the answer's
# JCL (the step that creates it, the steps that only read it, the step that deletes it).
PREFIX_PRESENT = {
    "BR14CAT": {1: True, 2: False},
    "GENCPY": {1: True, 2: True, 3: False},
    "GENEMP": {1: True, 2: False},
}


def _job_blocks():
    """The answer JCL split into jobs: {job: (job card, [step blocks])}."""
    blocks, cur = {}, None
    for line in DOC["flow_jcl"]:
        m = re.match(r"//(\w+)\s+JOB\b", line)
        if m:
            cur = blocks[m.group(1)] = (line, [])
        elif cur is not None and re.match(r"//\w+\s+EXEC\b", line):
            cur[1].append([line])
        elif cur is not None and cur[1] and not line.startswith("//*"):
            cur[1][-1].append(line)
    return blocks


def _prefix_name(job, k):
    return f"{job[:5]}P{k}"


def test_the_prefix_states_are_the_ones_the_answers_events_reach_in_order():
    """The hand-read table agrees with `events`: its distinct consecutive states are the events' presence, in order."""
    for case in EVENT_CASES:
        table = PREFIX_PRESENT.get(case["job"])
        if table is None:
            continue
        want = []  # cataloged and kept are both "on disk": collapse repeats of presence
        for e in case["events"]:
            if not want or want[-1] != (e[1] != "deleted"):
                want.append(e[1] != "deleted")
        got = []
        for k in sorted(table):
            if not got or got[-1] != table[k]:
                got.append(table[k])
        assert got == want, case["id"]


@pytest.fixture(scope="module")
def prefix_run(tmp_path_factory):
    work = tmp_path_factory.mktemp("dsutil_prefix")
    (work / "estate" / "jcl").mkdir(parents=True)
    (work / "estate" / "cbl").mkdir()
    blocks = _job_blocks()
    lines, names = [], []
    for job, table in PREFIX_PRESENT.items():
        card, steps = blocks[job]
        for k in table:
            name = _prefix_name(job, k)
            names.append(name)
            lines.append(re.sub(r"^//\w+", "//" + name.ljust(8), card, count=1))
            for step in steps[:k]:
                lines.extend(step)
    (work / "estate" / "jcl" / "PFX.jcl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(work / "estate", work / "scan"))
    forge = efs.forge_estate(ir, work / "estate", "cbl", {"PFX": "PFX.jcl"}, utility_jobs=names)
    run = efs.run_forged(forge, {}, work / "datasets", work / "build")
    assert run is not None
    return run


@needs_spring
@pytest.mark.slow(reason="compiles and runs seven prefix jobs under Spring Batch once")
def test_the_datasets_present_after_each_step_match_the_events(prefix_run):
    cases = {c["job"]: c for c in EVENT_CASES}
    wrong = []
    for job, table in PREFIX_PRESENT.items():
        (dsn,) = cases[job]["track"]
        for k, present in table.items():
            name = _prefix_name(job, k)
            assert prefix_run["strict"][name]["status"] == "COMPLETED", (name, prefix_run["strict"][name])
            left = prefix_run["datasets_by_job"]["strict"][name]
            if (dsn in left) != present:
                wrong.append((name, dsn, present, sorted(left)))
    assert not wrong, "\n".join(map(str, wrong))
