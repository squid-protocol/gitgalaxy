"""#4891 [c:ca3be8e8]: an IEBGENER copy whose DISP=OLD / SHR SYSUT1 or SYSUT2 is not there fails allocation by name.

z/OS MVS JCL Reference, DD DISP: OLD and SHR name a data set that already exists. One that cannot be located fails the
step's allocation (IEF212I DATA SET NOT FOUND) and the step is not run, so the forged copy must never end RC=0 or leave a
SYSUT2 behind. Same mechanism as the IEFBR14 case BR14NOF in `dsutil_scenarios.json` (answer A1: that the later step
is flushed too is ASSUMED, not cited, so the later step is only asserted not to have run).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_forged_spring as efs  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db  # noqa: E402

JCL = [
    "//GENNOF1  JOB (ACCT),'GENER NO SYSUT1',CLASS=A,MSGCLASS=A",
    "//S1       EXEC PGM=IEBGENER",
    "//SYSPRINT DD SYSOUT=A",
    "//SYSIN    DD DUMMY",
    "//SYSUT1   DD DSN=PRB.COPY.MISSING,DISP=SHR",
    "//SYSUT2   DD DSN=PRB.COPY.OUT1,DISP=(NEW,CATLG),UNIT=SYSDA,SPACE=(TRK,1)",
    "//S2       EXEC PGM=IEFBR14",
    "//*",
    "//GENNOF2  JOB (ACCT),'GENER NO SYSUT2',CLASS=A,MSGCLASS=A",
    "//S1       EXEC PGM=IEBGENER",
    "//SYSPRINT DD SYSOUT=A",
    "//SYSIN    DD DUMMY",
    "//SYSUT1   DD DUMMY",
    "//SYSUT2   DD DSN=PRB.COPY.MISSING2,DISP=OLD",
    "//S2       EXEC PGM=IEFBR14",
]

needs_spring = pytest.mark.skipif(efs.classpath() is None, reason="no Spring Batch jars in the local Maven repository")


@pytest.fixture(scope="module")
def forged_run(tmp_path_factory):
    work = tmp_path_factory.mktemp("copyalloc")
    (work / "estate" / "jcl").mkdir(parents=True)
    (work / "estate" / "cbl").mkdir()
    (work / "estate" / "jcl" / "CPA.jcl").write_text("\n".join(JCL) + "\n", encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(work / "estate", work / "scan"))
    forge = efs.forge_estate(ir, work / "estate", "cbl", {"CPA": "CPA.jcl"}, utility_jobs=["GENNOF1", "GENNOF2"])
    run = efs.run_forged(forge, {}, work / "datasets", work / "build")
    assert run is not None
    return run


@needs_spring
@pytest.mark.slow(reason="compiles and runs the forged jobs under Spring Batch once (about 12 s locally)")
@pytest.mark.parametrize("job,dsn", [("GENNOF1", "PRB.COPY.MISSING"), ("GENNOF2", "PRB.COPY.MISSING2")])
def test_a_copy_with_an_absent_old_or_shr_data_set_fails_by_name(forged_run, job, dsn):
    result = forged_run["strict"][job]
    assert result["status"] == "FAILED"
    status, why = result["steps"]["S1"]
    assert status == "FAILED" and "DATA SET NOT FOUND" in why and dsn in why
    assert "S2" not in result["steps"]  # the step after a failed allocation is not run
    assert forged_run["datasets_by_job"]["strict"][job] == {}  # no SYSUT2 is left behind
