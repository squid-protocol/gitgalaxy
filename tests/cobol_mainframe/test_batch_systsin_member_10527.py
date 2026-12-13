"""#10527: a library SYSTSIN member is read from the supplied `control_members` (CardDemo CREADB2's DB2FREE / DB2TEP41).

IBM: IKJEFT01 reads its TSO commands from the SYSTSIN data set, in-stream or a library member (z/OS MVS JCL Reference,
DD statement; Db2 Commands, "DSN (TSO)"). With the member text supplied the forge reads it as it reads an in-stream
SYSTSIN; with none supplied the step keeps its "not in the repository" refusal by name.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

SKELETONS = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
JOBS = {
    "RUNJOB": "//RUNJOB JOB 1\n//S1 EXEC PGM=IKJEFT01\n//SYSTSIN DD DISP=SHR,DSN=APP.CTL(RUNPOST)\n",
    "FREEJOB": "//FREEJOB JOB 1\n//S1 EXEC PGM=IKJEFT01\n//SYSTSIN DD DISP=SHR,DSN=APP.CTL(DB2FREE)\n",
    "GONE": "//GONE JOB 1\n//S1 EXEC PGM=IKJEFT01\n//SYSTSIN DD DISP=SHR,DSN=APP.CTL(NOWHERE)\n",
    "UTIL": "//UTIL JOB 1\n//S1 EXEC PGM=IKJEFT01\n//SYSTSIN DD DISP=SHR,DSN=APP.CTL(TEP)\n",
}
MEMBERS = {
    "RUNPOST": "  DSN SYSTEM(DB2P)\n  RUN PROGRAM(POSTIT) PLAN(P) PARMS('A')\n  END\n",
    "DB2FREE": "  DSN SYSTEM(DB2P)\n  FREE PLAN(P)\n  END\n",
    "APP.CTL(TEP)": "  DSN SYSTEM(DB2P)\n  RUN PROGRAM(DSNTEP2) PLAN(DSNTEP12)\n  END\n",
}


def _steps(root: Path, members: dict[str, str]) -> dict[str, object]:
    repo = root / "jobs"
    repo.mkdir(parents=True)
    for name, jcl in JOBS.items():
        (repo / f"{name}.jcl").write_text(jcl, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, root / "scan"))  # no source_root: the IR cannot read a member itself
    sections = {
        "job_steps": {"facts": ir.job_steps()},
        "job_dds": {"facts": ir.job_dds()},
        "job_sysin": {"facts": ir.job_sysin()},
    }
    forge = BatchForge(
        SKELETONS, {"sections": sections, "control_members": members}, "com.gitgalaxy", load_target(None)
    )
    return {j.job: j.steps[0] for j in forge.jobs}


def test_a_supplied_member_is_read(tmp_path):
    st = _steps(tmp_path, MEMBERS)
    run = st["RUNJOB"]
    assert (run.program, run.via, run.parm, run.unresolved) == ("POSTIT", "RUN PROGRAM", "A", None)
    assert st["FREEJOB"].commands_only and "TSO commands only" in st["FREEJOB"].unresolved
    assert st["UTIL"].program == "DSNTEP2" and st["UTIL"].unresolved is None  # LIB(MEMBER) key, an IBM utility


def test_an_unsupplied_member_stays_refused_by_name(tmp_path):
    st = _steps(tmp_path / "none", {})
    assert st["RUNJOB"].unresolved == "SYSTSIN member RUNPOST is not in the repository"
    assert st["GONE"].unresolved == "SYSTSIN member NOWHERE is not in the repository"
