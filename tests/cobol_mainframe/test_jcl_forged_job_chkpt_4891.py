"""#4891: the forged batch job refuses a DD's CHKPT= and a SYSCKEOV checkpoint data set by name.

IBM z/OS MVS JCL Reference, DD CHKPT: a checkpoint is written at end of volume, so a restart can resume there. The
generated Spring Batch job has no checkpoint / restart, so a job that codes one is refused whole rather than run
as if it did not.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

JCL = [
    "//CKJOB    JOB (ACCT),'CHKPT DD',CLASS=A",
    "//S1       EXEC PGM=PGMA",
    "//OUT      DD DSN=PROD.OUT,DISP=(NEW,CATLG),UNIT=TAPE,CHKPT=EOV",
    "//*",
    "//CKEOV    JOB (ACCT),'SYSCKEOV',CLASS=A",
    "//S1       EXEC PGM=PGMA",
    "//SYSCKEOV DD DSN=PROD.CKPT,DISP=(NEW,CATLG),UNIT=SYSDA",
    "//*",
    "//PLAIN    JOB (ACCT),'NO CHECKPOINT',CLASS=A",
    "//S1       EXEC PGM=PGMA",
    "//OUT      DD DSN=PROD.OUT,DISP=(NEW,CATLG),UNIT=SYSDA",
]


@pytest.fixture(scope="module")
def forged(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("chkptscan")
    (tmp / "repo" / "jcl").mkdir(parents=True)
    (tmp / "repo" / "jcl" / "CK.jcl").write_text("\n".join(JCL) + "\n", encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp / "repo", tmp / "scan"))
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    built = slice1.forge_mod.BatchForge({}, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    return {j.job: j for j in built.jobs}


def _why(job) -> set[str]:
    return {st.job_refused or "" for st in job.steps}


def test_a_dd_chkpt_is_refused_by_name(forged):
    (why,) = _why(forged["CKJOB"])
    assert "DD OUT codes CHKPT=EOV" in why and "refused by name" in why


def test_a_sysckeov_dd_is_refused_by_name(forged):
    (why,) = _why(forged["CKEOV"])
    assert "SYSCKEOV" in why and "refused by name" in why


def test_a_job_without_a_checkpoint_is_not_refused_for_one(forged):
    assert not any("checkpoint" in w for w in _why(forged["PLAIN"]))
