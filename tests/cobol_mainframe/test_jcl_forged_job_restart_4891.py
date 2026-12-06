"""#4891: the forged batch job refuses RESTART= and RD= by name (it always runs from its first step).

The restart answers (`tests/equivalence/jcl/restart/`) are held to `jcl_restart`, which resolves a resubmitted
RESTART= job. The generated Spring Batch job has no restart: a JOB statement's RESTART= and an EXEC's RD= are carried
from the scan, through the DB and `galaxy_ir`, to the forge, which refuses the job by name rather than run it whole.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

DOC = json.loads(
    (Path(__file__).resolve().parents[1] / "equivalence" / "jcl" / "restart" / "scenarios.json").read_text("utf-8")
)
PLAIN = [
    "//PLAIN    JOB (ACCT),'NO RESTART',CLASS=A",
    "//P1       EXEC PGM=PGMA",
    "//P2       EXEC PGM=PGMB,COND=(0,NE)",
    "//*",
    "//RDJOB    JOB (ACCT),'RD STEP',CLASS=A",
    "//R1       EXEC PGM=PGMA",
    "//R2       EXEC PGM=PGMB,RD=NR",
    "//*",
    "//RDPROC   JOB (ACCT),'RD IN PROC',CLASS=A",
    "//PR       PROC",
    "//Q1       EXEC PGM=PGMA,RD=R",
    "//         PEND",
    "//CALL1    EXEC PR",
    "//*",
    "//RSTLATE  JOB (ACCT),'RESTART CALL',CLASS=A,RESTART=CALL1.Q1",
    "//PR       PROC",
    "//Q1       EXEC PGM=PGMA",
    "//         PEND",
    "//CALL1    EXEC PR",
]
# every job of the answers that codes RESTART= (a later job reusing a name would be a defect of the answers)
RESTART_JOBS = [m.group(1) for line in [*DOC["flow_jcl"], *PLAIN] if (m := re.match(r"//(\w+)\s+JOB .*RESTART=", line))]


@pytest.fixture(scope="module")
def forged(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("restartscan")
    (tmp / "repo" / "jcl").mkdir(parents=True)
    text = "\n".join([*DOC["flow_jcl"], "//*", *PLAIN]) + "\n"
    (tmp / "repo" / "jcl" / "RST.jcl").write_text(text, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp / "repo", tmp / "scan"))
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    built = slice1.forge_mod.BatchForge({}, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    return {j.job: j for j in built.jobs}


def _why(job) -> set[str]:
    return {st.job_refused or "" for st in job.steps}


def test_every_job_with_a_restart_parameter_is_refused_by_name(forged):
    assert len(RESTART_JOBS) >= 20
    for name in RESTART_JOBS:
        refusals = _why(forged[name])
        assert len(refusals) == 1 and "RESTART=" in next(iter(refusals)), (name, refusals)


def test_the_refusal_names_the_restart_step(forged):
    assert "RESTART=S3" in next(iter(_why(forged["RSTJOB1"])))
    assert "RESTART=CALL1.Q1" in next(iter(_why(forged["RSTLATE"])))


def test_an_rd_on_a_step_or_a_procedure_step_is_refused_by_name(forged):
    assert "EXEC R2 codes RD=NR" in next(iter(_why(forged["RDJOB"])))
    assert "RD=R" in next(iter(_why(forged["RDPROC"])))


def test_a_job_without_either_is_not_refused_for_them(forged):
    assert not any("RESTART=" in w or "RD=" in w for w in _why(forged["PLAIN"]))
