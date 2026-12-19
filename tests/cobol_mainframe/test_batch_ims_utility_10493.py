"""#10493: a step that runs an IMS database utility (HD unload DFSURGU0 and its class), directly or as the program of a
DFSRRC00 region. None is modelled: every shape is refused by name as an IMS database utility step, with an S1 hole kind
of its own. An estate program of the same name is treated as any other program."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import IMS_UTILITIES, BatchForge
from gitgalaxy.tools.cobol_to_java.cobol_to_java_worklist import classify
from gitgalaxy.tools.cobol_to_java.java_target import load_target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import s1_wired

FILE = "jcl/UNLD.jcl"
CLASS = ("DFSURGU0", "DFSURGL0", "DFSURUL0", "DFSURRL0", "DFSURPR0", "DFSURGS0", "DFSURG10", "DFSURGP0", "DFSUDMP0",
         "DFSURDB0")  # fmt: skip
PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           STOP RUN.
"""


def _forge(utility: str, region: str | None = "ULU", *, before: str = "POSTIT", estate: tuple = ("POSTIT",)):
    """`region` None: PGM=<utility>; else DFSRRC00 with PARM '<region>,<utility>,ZZDBD'."""
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": utility}
    if region:
        step |= {"program": "DFSRRC00", "parm": f"{region},{utility},ZZDBD"}
        step["runner_programs"] = [{"program": utility, "via": "DFSRRC00", "region": region}]
    steps = [{"step": "S1", "ordinal": 1, "line": 1, "program": before}, step]
    sections = {"job_steps": {"facts": [{"file": FILE, "job": "UNLDJOB", "steps": steps}]}}
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in estate}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _line(forge: BatchForge) -> str:
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if '("S2", "S2"' in ln and "steps." in ln)
    return line


def test_the_class():
    assert set(IMS_UTILITIES) == set(CLASS)


@pytest.mark.parametrize("utility", CLASS)
@pytest.mark.parametrize("region", ["ULU", "UDR", "DLI", None], ids=["ulu", "udr", "dli", "direct-pgm"])
def test_every_shape_is_refused_by_name_and_fails_the_step(utility, region):
    if (utility, region) == ("DFSURGU0", "ULU"):
        pytest.skip("a DFSRRC00 ULU unload is ASSUMED since #11320 (register X87): test_batch_assumed_steps_11320.py")
    forge = _forge(utility, region)
    step = forge.jobs[0].steps[1]
    todo = forge._step_todo(step)
    assert todo.startswith(f"TODO: S2 runs {utility}, an IMS utility that ")
    assert todo.endswith("-- not run: an IMS database utility step")
    assert step.hole_kind == "ims-utility"
    assert classify(todo).id == "batch-ims-utility"
    line = _line(forge)
    assert "steps.utility(" in line and "an IMS database utility step" in line
    assert "ZZ" not in todo and "ZZ" not in line


@pytest.mark.parametrize("utility", CLASS)
def test_a_utility_only_job_is_listed_and_an_estate_job_is_generated(utility):
    # #11321: the estate has a program (POSTIT), so a utility-only job is generated when every step is modelled;
    # DFSURGU0's unload is the one modelled (ASSUMED, X87, #11320), the rest of the class stays listed only
    alone = _forge(utility, before="IEFBR14").jobs[0]
    assert (alone.kind, alone.forged) == ("utility", utility == "DFSURGU0")
    mixed = _forge(utility).jobs[0]
    assert (mixed.kind, mixed.forged) == ("application", True)


@pytest.mark.parametrize(("region", "todo"), [("ULU", "DFSRRC00 model refuses"), ("DLI", None)])
def test_an_estate_program_of_the_same_name_is_not_a_utility(region, todo):
    forge = _forge("DFSURGU0", region, estate=("POSTIT", "DFSURGU0"))
    step = forge.jobs[0].steps[1]
    assert step.hole_kind == ""
    got = forge._step_todo(step)
    assert got is None if todo is None else todo in got


@pytest.mark.parametrize(
    "field", ["job_refused", "call_refused", "symbol_refused"], ids=["job", "procedure-call", "symbol"]
)
def test_an_earlier_refusal_keeps_its_reason(field):
    forge = _forge("DFSURGU0")
    step = forge.jobs[0].steps[1]
    setattr(step, field, "ZZ-REASON")
    assert "ZZ-REASON" in forge._step_todo(step)
    assert step.hole_kind == "ims-utility"


def test_another_program_in_a_utility_region_keeps_the_region_refusal():
    forge = _forge("ZZOTHER", "ULU")
    step = forge.jobs[0].steps[1]
    assert "DFSRRC00 model refuses" in forge._step_todo(step) and step.hole_kind == ""


def test_scanned_from_jcl_each_job_is_an_ims_utility_hole(tmp_path):
    """The parenthesised PARM on a continuation line (assumed, #11320), and a direct PGM= step (still a hole)."""
    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/UNL.jcl": "//UNLJOB   JOB (A),'X'\n//DEL      EXEC PGM=IEFBR14\n//UNLOAD   EXEC PGM=DFSRRC00,REGION=4M,\n"
        "//         PARM=(ULU,DFSURGU0,ZZDBD)\n//DFSURGU1 DD DSN=ZZ.UNLOAD,DISP=(,CATLG)\n",
        "jcl/APP.jcl": "//APPJOB   JOB (A),'X'\n//GO       EXEC PGM=HELLO\n",  # a utility job is forged beside an application job
        "jcl/PFX.jcl": "//PFXJOB   JOB (A),'X'\n//PFX      EXEC PGM=DFSURG10\n",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    result = s1_wired.measure_ir(
        "synthetic", tmp_path, load_galaxy_ir(scan_to_db(tmp_path, tmp_path.parent / "ims_scan"))
    )
    got = {j.job: (j.no_hole, j.hole_kind) for j in result.jobs if j.job != "APPJOB"}
    # #11320: the DFSURGU0 ULU unload is ASSUMED (register X87), so UNLJOB has no hole; DFSURG10 stays a hole
    assert got == {"UNLJOB": (True, ""), "PFXJOB": (False, "ims-utility")}
    assert result.counts()["holes_by_kind"] == {"ims-utility": 1}
