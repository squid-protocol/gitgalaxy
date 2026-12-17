"""#4891: the forged batch job refuses a step whose program CALLs a checkpoint routine, by name.

IBM z/OS DFSMS Macro Instructions for Data Sets, CHKPT: the macro writes a checkpoint a restart resumes from (PL/I's
PLICKPT is its call form). The generated Spring Batch job has no checkpoint / restart, so a job whose program
reaches one, directly or through a program it CALLs, is refused whole rather than run as if it did not.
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
    ("DIRECT", "PGMA"),
    ("VIAPGM", "PGMB"),
    ("PLICK", "PGMD"),
    ("PLAIN", "PGME"),
]
# program -> [(CALL target, file it resolves to or "")]
CALLS = {
    "PGMA": [("CHKPT", "")],
    "PGMB": [("PGMC", "cbl/PGMC.cbl")],
    "PGMC": [("chkpt", "")],
    "PGMD": [("PLICKPT", "")],
    "PGME": [("PGMF", "cbl/PGMF.cbl")],
    "PGMF": [("SUBX", "")],
}


@pytest.fixture(scope="module")
def forged(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("chkptprog")
    (tmp / "repo" / "jcl").mkdir(parents=True)
    text = []
    for job, prog in JCL:
        text += [f"//{job:<8} JOB (ACCT),'CHKPT CALL',CLASS=A", f"//S1       EXEC PGM={prog}", "//*"]
    (tmp / "repo" / "jcl" / "CK.jcl").write_text("\n".join(text) + "\n", encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp / "repo", tmp / "scan"))
    skeletons = {}
    for prog in sorted({p for _, p in JCL} | set(CALLS)):
        facts = [
            {"verb": "CALL", "form": "literal", "target": t, "resolves_to": r, "line": 10 + n}
            for n, (t, r) in enumerate(CALLS.get(prog, []))
        ]
        skeletons[prog] = {
            "program": {"program_ids": [prog], "file": f"cbl/{prog}.cbl"},
            "sections": {"calls": {"facts": facts}},
        }
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    built = slice1.forge_mod.BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    return {j.job: j for j in built.jobs}


def _why(job) -> set[str]:
    return {st.job_refused or "" for st in job.steps}


def test_a_program_calling_chkpt_is_refused_by_name(forged):
    (why,) = _why(forged["DIRECT"])
    assert "calls the checkpoint routine CHKPT (line 10)" in why and "refused by name" in why


def test_a_checkpoint_call_in_a_called_program_is_refused(forged):
    (why,) = _why(forged["VIAPGM"])
    assert "step S1 runs PGMB" in why and "CHKPT" in why


def test_plickpt_is_refused_by_name(forged):
    (why,) = _why(forged["PLICK"])
    assert "PLICKPT" in why


def test_a_program_with_no_checkpoint_call_is_not_refused_for_one(forged):
    assert not any("checkpoint" in w for w in _why(forged["PLAIN"]))
