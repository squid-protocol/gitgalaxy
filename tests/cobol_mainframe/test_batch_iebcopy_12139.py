"""#12139 (register X93, ASSUMED): an IEBCOPY library copy no later step reads ends RC 0, copies no member and says so
in the log, and the job it is in is generated. Any other shape leaves the job a build job."""

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.java_target import load_target

FILE = "jcl/UTIL.jcl"
DECK = " COPY OUTDD=SYSUT2,INDD=SYSUT1\n SELECT MEMBER=(APPRPT,APPDB2)\n"
LIBS = {"SYSUT1": "APP.LOADLIB", "SYSUT2": "APP.LOADBAK"}


def _forge(deck: str = DECK, *, parm: str | None = None, later: str | None = None) -> BatchForge:
    steps = [{"step": "CPY", "ordinal": 1, "line": 1, "program": "IEBCOPY", "parm": parm}]
    where = {"file": FILE, "ordinal": 1, "proc_step": None}
    rows = [{**where, "dd": dd, "kind": "DATASET", "dsn": dsn} for dd, dsn in LIBS.items()]
    rows.append({**where, "dd": "SYSIN", "kind": "INSTREAM"})
    if later:
        steps.append({"step": "NEXT", "ordinal": 2, "line": 9, "program": "IEFBR14"})
        rows.append({"file": FILE, "ordinal": 2, "proc_step": None, "dd": "IN", "kind": "DATASET", "dsn": later})
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "UTILJOB", "steps": steps}]},
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": [{**where, "dd": "SYSIN", "body": deck}]},
    }
    run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}  # a utility job is generated beside an app job
    sections["job_steps"]["facts"].append({"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]})
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _job(forge: BatchForge):
    return next(j for j in forge.jobs if j.job == "UTILJOB")


def test_a_library_copy_is_generated_and_says_it_copied_nothing():
    forge = _forge()
    job = _job(forge)
    assert job.forged and job.kind == "utility"
    assert forge._step_todo(job.steps[0]) is None
    assert "APP.LOADBAK" in job.steps[0].assumed and "X93" in job.steps[0].assumed
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("UtiljobJobConfig"))
    assert "IEBCOPY library copy not run (ASSUMED, X93)" in cfg


@pytest.mark.parametrize(
    "deck, parm",
    [
        (" COPYMOD OUTDD=SYSUT2,INDD=SYSUT1\n", None),
        (" COPY OUTDD=SYSUT3,INDD=SYSUT1\n", None),
        (" SELECT MEMBER=(APPRPT)\n", None),
        (DECK, "SIZE=4096K"),
    ],
)
def test_another_shape_stays_a_build_job(deck, parm):
    job = _job(_forge(deck, parm=parm))
    assert not job.forged and job.kind == "build" and not job.steps[0].assumed


@pytest.mark.parametrize("later", ["APP.LOADBAK", "APP.LOADBAK(APPRPT)", "*.CPY.SYSUT2"])
def test_a_copy_a_later_step_reads_is_not_assumed(later):
    job = _job(_forge(later=later))
    assert not job.steps[0].assumed and "no member is copied" in job.steps[0].refused
    assert not job.forged


def test_a_later_step_reading_something_else_keeps_the_assumption():
    assert _job(_forge(later="APP.OTHER")).steps[0].assumed
