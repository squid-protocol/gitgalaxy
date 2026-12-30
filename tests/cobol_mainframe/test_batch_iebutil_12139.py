"""#12139 [c:4e86c28c]: a generated job runs IEBUPDTE, IEBPTPCH and IEBCOMPR (register X97, ASSUMED).

z/OS DFSMSdfp Utilities (SC23-6864): IEBUPDTE PARM=NEW builds members from `./ ADD` control statements, IEBPTPCH
PRINT TYPORG=PO prints named members and IEBCOMPR compares two data sets, with a nonzero return code when they differ.
The exact bytes and codes are assumptions: no IBM run confirms them.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import iebutil

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_forged_spring as efs  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db  # noqa: E402

ADD = "./ ADD NAME=NOTE,LIST=ALL\nFIRST LINE\nSECOND LINE\n./ ENDUP"
PRINT = " PRINT TYPORG=PO,MAXFLDS=1\n MEMBER NAME=NOTE\n RECORD FIELD=(80)"


def test_iebupdte_members_are_80_byte_cards():
    assert iebutil.updte_members(ADD) == [("NOTE", "FIRST LINE".ljust(80) + "SECOND LINE".ljust(80))]


@pytest.mark.parametrize(
    "deck",
    [
        "./ REPL NAME=A\nX\n./ ENDUP",
        "X\n./ ADD NAME=A\n./ ENDUP",
        "./ ADD NAME=A\nX",
        "./ ADD NAME=A\n./ ENDUP\nX",
        "./ ADD NAME=A\n./ ADD NAME=A\n./ ENDUP",
    ],
)
def test_iebupdte_refuses_what_it_does_not_read(deck):
    with pytest.raises(iebutil.Refused):
        iebutil.updte_members(deck)


def test_iebptpch_and_iebcompr_statements():
    assert iebutil.punch_print(PRINT) == (["NOTE"], 80)
    iebutil.compare_sequential(" COMPARE TYPORG=PS")
    for deck in (" PUNCH TYPORG=PS", " PRINT TYPORG=PS", PRINT + ",XE"):
        with pytest.raises(iebutil.Refused):
            iebutil.punch_print(deck)
    with pytest.raises(iebutil.Refused):
        iebutil.compare_sequential(" COMPARE TYPORG=PO")


def _job(name: str, steps: str) -> str:
    return f"//{name:<8} JOB (A),'X',CLASS=A,MSGCLASS=A\n{steps}"


def _lines(dd: str, *records: str) -> str:
    return f"//{dd} DD *\n" + "".join(f"{r}\n" for r in records) + "/*\n"


def _gener(step: str, dsn: str, record: str) -> str:
    return (
        f"//{step}      EXEC PGM=IEBGENER\n//SYSPRINT DD SYSOUT=A\n//SYSIN    DD DUMMY\n"
        + _lines("SYSUT1  ", record)
        + f"//SYSUT2   DD DSN={dsn},DISP=(NEW,CATLG),UNIT=SYSDA,\n"
        "//            SPACE=(TRK,1),DCB=(RECFM=FB,LRECL=80)\n"
    )


def _compare(step: str, one: str, two: str) -> str:
    return (
        f"//{step}      EXEC PGM=IEBCOMPR\n//SYSPRINT DD SYSOUT=A\n//SYSUT1   DD DSN={one},DISP=SHR\n"
        f"//SYSUT2   DD DSN={two},DISP=SHR\n" + _lines("SYSIN   ", "  COMPARE TYPORG=PS")
    )


JCL = _job(
    "UTIL",
    "//UPD      EXEC PGM=IEBUPDTE,PARM='NEW'\n//SYSPRINT DD SYSOUT=A\n"
    "//SYSUT2   DD DSN=PRB.X.NOTES,DISP=(NEW,CATLG),UNIT=SYSDA,\n"
    "//            SPACE=(TRK,(1,1,5)),DCB=(RECFM=FB,LRECL=80)\n"
    + _lines("SYSIN   ", *ADD.split("\n"))
    + "//PCH      EXEC PGM=IEBPTPCH\n//SYSPRINT DD SYSOUT=A\n//SYSUT1   DD DSN=PRB.X.NOTES,DISP=SHR\n"
    "//SYSUT2   DD SYSOUT=A\n"
    + _lines("SYSIN   ", *PRINT.split("\n"))
    + _gener("G1", "PRB.X.ONE", "SAME")
    + _gener("G2", "PRB.X.TWO", "SAME")
    + _gener("G3", "PRB.X.ODD", "DIFFERENT")
    + _compare("EQL", "PRB.X.ONE", "PRB.X.TWO")
    + _compare("NEQ", "PRB.X.ONE", "PRB.X.ODD"),
)

EXPECT_RC = {"UPD": "RC=0", "PCH": "RC=0", "EQL": "RC=0", "NEQ": "RC=8"}

needs_spring = pytest.mark.skipif(efs.classpath() is None, reason="no Spring Batch jars in the local Maven repository")


@needs_spring
@pytest.mark.slow(reason="compiles and runs the forged job under Spring Batch once (about 12 s locally)")
def test_a_forged_job_runs_the_three_utilities(tmp_path):
    (tmp_path / "estate" / "jcl").mkdir(parents=True)
    (tmp_path / "estate" / "cbl").mkdir()
    (tmp_path / "estate" / "jcl" / "P.jcl").write_bytes(JCL.encode("utf-8"))
    ir = load_galaxy_ir(scan_to_db(tmp_path / "estate", tmp_path / "scan"))
    forge = efs.forge_estate(ir, tmp_path / "estate", "cbl", {"P": "P.jcl"}, utility_jobs=["UTIL"])
    assert all(j.forged for j in forge.jobs)
    # the SYSOUT of the second step's SYSUT2, kept as the job ends
    spool = "-Dgg.spool=SYSOUT.SYSUT2.1"
    run = efs.run_forged(forge, {}, tmp_path / "datasets", tmp_path / "build", jvm=(spool,))
    assert run is not None
    files = {p.name: p.read_bytes() for p in (tmp_path / "datasets").rglob("*") if p.is_file()}
    assert files["PRB.X.NOTES(NOTE)"] == ("FIRST LINE".ljust(80) + "SECOND LINE".ljust(80)).encode("ascii")
    printed = run["datasets_by_job"]["strict"]["UTIL"]["SYSOUT.SYSUT2.1"]
    assert printed["size"] == 2 * 81
    steps = run["strict"]["UTIL"]["steps"]
    assert {name: steps[name][0] for name in ("UPD", "PCH", "EQL", "NEQ")} == EXPECT_RC
