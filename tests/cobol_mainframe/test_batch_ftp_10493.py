"""#10493: a `PGM=FTP` step. A transfer to or from a remote server is not modelled: a step whose SYSIN deck was not read,
or whose deck receives, is refused by name as an FTP transfer step (a send-only SYSIN deck is ASSUMED, #11320), with an
S1 hole kind of its own, and nothing the step codes (host, user id, password, subcommands) is copied into the TODO or
the generated Java."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.cobol_to_java_worklist import classify
from gitgalaxy.tools.cobol_to_java.java_target import load_target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import s1_wired  # noqa: E402

FILE = "jcl/XFER.jcl"
SECRETS = ("host.invalid", "zzuser", "zzsecret", "ZZ.DATA")
DECK = " host.invalid\n zzuser\n zzsecret\n PUT 'ZZ.DATA' out.txt\n QUIT\n"
PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           STOP RUN.
"""


def _forge(programs: tuple = ("POSTIT", "FTP"), dd: str = "SYSIN", parm: str = "") -> BatchForge:
    steps = [{"step": f"S{n}", "ordinal": n, "line": n, "program": p} for n, p in enumerate(programs, 1)]
    at = programs.index("FTP") + 1
    if parm:
        steps[at - 1]["parm"] = parm
    where = {"file": FILE, "ordinal": at, "proc_step": None, "dd": dd}
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "XFERJOB", "steps": steps}]},
        "job_dds": {"facts": [{**where, "kind": "INSTREAM"}] if dd else []},
        "job_sysin": {"facts": [{**where, "body": DECK}] if dd else []},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _ftp(forge: BatchForge):
    return next(st for st in forge.jobs[0].steps if st.program == "FTP")


@pytest.mark.parametrize(
    ("dd", "parm"),
    [("INPUT", ""), ("", "host.invalid (EXIT TIMEOUT 20"), ("", "")],
    ids=["input", "parm-only", "bare"],
)
def test_every_shape_is_refused_by_name_and_fails_the_step(dd, parm):
    forge = _forge(dd=dd, parm=parm)
    todo = forge._step_todo(_ftp(forge))
    assert todo.startswith("TODO: S2 runs FTP, which transfers files") and todo.endswith("an FTP transfer step")
    assert _ftp(forge).hole_kind == "ftp"
    assert classify(todo).id == "batch-ftp"
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if 'steps.utility("S2"' in ln)
    assert "an FTP transfer step" in line
    assert not any(secret in todo or secret in line for secret in SECRETS)


@pytest.mark.parametrize(
    ("programs", "kind", "forged"),
    [
        (("FTP",), "utility", False),
        (("IDCAMS", "FTP"), "utility", False),
        (("SDSF", "FTP"), "utility", False),
        (("IGYCRCTL", "FTP"), "build", False),
        (("POSTIT", "FTP"), "application", True),
    ],
)
def test_the_job_kind(programs, kind, forged):
    job = _forge(programs=programs).jobs[0]
    assert (job.kind, job.forged) == (kind, forged)


def test_an_ftp_step_is_its_own_s1_hole_kind(tmp_path):
    """#10493, scanned from JCL: a plain step and a PROC's step both count under "ftp", a compile job stays a build."""
    deck = "//SYSIN DD *\n" + DECK + "/*\n"
    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/SEND.jcl": f"//SENDJOB  JOB (A),'X'\n//XFER     EXEC PGM=FTP\n{deck}",
        "jcl/PROC.jcl": "//PROCJOB  JOB (A),'X'\n//P        PROC\n//XFER     EXEC PGM=FTP\n"
        "//         PEND\n//CALL     EXEC P\n",
        "jcl/APP.jcl": "//APPJOB   JOB (A),'X'\n//GO       EXEC PGM=HELLO\n",  # a utility job is forged beside an application job
        "jcl/CMP.jcl": f"//CMPJOB   JOB (A),'X'\n//COB      EXEC PGM=IGYCRCTL\n//XFER     EXEC PGM=FTP\n{deck}",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    result = s1_wired.measure_ir(
        "synthetic", tmp_path, load_galaxy_ir(scan_to_db(tmp_path, tmp_path.parent / "ftp_scan"))
    )
    assert {j.job: (j.kind, j.no_hole, j.hole_kind) for j in result.jobs if j.job != "APPJOB"} == {
        "SENDJOB": ("utility", True, ""),
        "PROCJOB": ("utility", False, "ftp"),
        "CMPJOB": ("build", False, ""),
    }
    assert result.counts()["holes_by_kind"] == {"build": 1, "ftp": 1}
