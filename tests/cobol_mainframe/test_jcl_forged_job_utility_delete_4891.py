"""#4891 [c:ca3be8e8]: IEBGENER applies the DELETE its DD's DISP codes, as IEFBR14 does.

z/OS MVS JCL Reference, DD DISP: the second subparameter is the disposition applied at the step's normal end, so an
IEBGENER SYSUT2 coded `DISP=(NEW,DELETE)` is created, written and deleted again, and a SYSUT1 coded
`DISP=(OLD,DELETE)` is deleted after the copy. `dsutil_scenarios.json` codes the DELETE only on IEFBR14 steps, so its
end states never showed this. Each job is forged and RUN under Spring Batch; what it leaves in the datasets directory
is compared with the IBM rule. Not shown: a member name (refused by name in Java; IBM deletes the whole partitioned
data set), an abnormal-end DISP (see test_jcl_forged_job_abend_disp_4891.py).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_forged_spring as efs  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db  # noqa: E402

GEN = """//{job} JOB (A),'X',CLASS=A,MSGCLASS=A
//S1       EXEC PGM=IEBGENER
//SYSPRINT DD SYSOUT=A
//SYSIN    DD DUMMY
//SYSUT1   DD *
REC
/*
//SYSUT2   DD DSN={dsn},DISP={disp},UNIT=SYSDA,SPACE=(TRK,1)
"""
JCL = (
    GEN.format(job="GDEL    ", dsn="PRB.X.OUT1", disp="(NEW,DELETE)")
    + GEN.format(job="GKEEP   ", dsn="PRB.X.OUT2", disp="(NEW,KEEP)")
    + GEN.format(job="GCAT    ", dsn="PRB.X.OUT3", disp="(NEW,CATLG)")
    + """//GIN      JOB (A),'X',CLASS=A,MSGCLASS=A
//S1       EXEC PGM=IEFBR14
//DD1      DD DSN=PRB.X.IN4,DISP=(NEW,CATLG),UNIT=SYSDA,SPACE=(TRK,1)
//S2       EXEC PGM=IEBGENER
//SYSPRINT DD SYSOUT=A
//SYSIN    DD DUMMY
//SYSUT1   DD DSN=PRB.X.IN4,DISP=(OLD,DELETE)
//SYSUT2   DD SYSOUT=A
"""
)
EXPECT = {"GDEL": set(), "GKEEP": {"PRB.X.OUT2"}, "GCAT": {"PRB.X.OUT3"}, "GIN": set()}

needs_spring = pytest.mark.skipif(efs.classpath() is None, reason="no Spring Batch jars in the local Maven repository")


@needs_spring
@pytest.mark.slow(reason="compiles and runs the forged jobs under Spring Batch once (about 12 s locally)")
def test_iebgener_applies_the_delete_its_dds_code(tmp_path):
    (tmp_path / "estate" / "jcl").mkdir(parents=True)
    (tmp_path / "estate" / "cbl").mkdir()
    (tmp_path / "estate" / "jcl" / "P.jcl").write_text(JCL, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp_path / "estate", tmp_path / "scan"))
    forge = efs.forge_estate(ir, tmp_path / "estate", "cbl", {"P": "P.jcl"}, utility_jobs=list(EXPECT))
    assert all(j.forged for j in forge.jobs)
    run = efs.run_forged(forge, {}, tmp_path / "datasets", tmp_path / "build")
    assert run is not None
    left = {job: set(run["datasets_by_job"]["strict"][job]) for job in EXPECT}
    assert left == EXPECT
