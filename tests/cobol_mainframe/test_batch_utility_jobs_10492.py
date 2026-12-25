"""#10492: a JCL job of data utilities only is GENERATED when every step runs a utility the forge models.

`BatchForge` used to list a utility-only job (kind `utility`) and generate nothing, so S1 counted every such job as a
hole even though each step had a model: IDCAMS (a REPRO copy, the `Idcams` deck model, GDG defines), IEBGENER /
ICEGENER, DFSORT (lowered and det-ported) and IEFBR14. Such a job is now generated (`Job.forged`), still listed as
kind `utility`. A step whose deck the model refuses stays a named TODO in the generated job, never a silent skip. A job
with any step the forge does not model (ADRDSSU), a build job and a job in an estate with no application job are not
generated: a generated job brings the batch runtime, which changes how the estate's programs are ported.

The generated job's guard is replayed with slice 1's driver (`test_jcl_forged_job_carddemo.py`): each scenario's run /
bypass answer is written from IBM's JCL Reference (an EXEC COND test that is true bypasses the step; an abend flushes
the steps after it, none of these saying EVEN or ONLY).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import MODELLED_UTILITIES, BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

conditions_class = slice1.conditions_class  # the javac'd JclConditions + driver, one per module
FILE = "jcl/UTIL.jcl"
FB80 = {"lrecl": 80, "recfm": "FB"}
POSTIT = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
REPRO = " REPRO INFILE(IN1) OUTFILE(OUT1)\n"
COPY_DDS = [{"dd": "IN1", "dsn": "APP.IN"}, {"dd": "OUT1", "dsn": "APP.OUT"}]


APPJOB = {"file": "jcl/APP.jcl", "job": "APPJOB", "cond": None,
          "steps": [{"step": "RUN", "ordinal": 1, "line": 2, "program": "POSTIT", "proc": None, "cond": None,
                     "if_cond": None}]}  # fmt: skip


def _forge(steps: list[tuple], application: bool = True, skeletons: dict | None = None) -> BatchForge:
    """`steps`: (name, program, cond, dds, sysin) per step, in JCL order. The estate has a COBOL program (POSTIT) that
    this job does not run; APPJOB runs it, unless `application` says otherwise."""
    rows, dds, decks = [], [], []
    for n, (name, program, cond, step_dds, sysin) in enumerate(steps, 1):
        rows.append({"step": name, "ordinal": n, "line": n * 2, "program": program, "proc": None, "cond": cond,
                     "if_cond": None})  # fmt: skip
        dds += [{"file": FILE, "ordinal": n, "proc_step": None, **d} for d in step_dds]
        if sysin is not None:
            decks.append({"file": FILE, "ordinal": n, "proc_step": None, "dd": "SYSIN", "body": sysin})
    sections = {
        "job_steps": {
            "facts": [{"file": FILE, "job": "UTILJOB", "cond": None, "steps": rows}, *([APPJOB] if application else [])]
        },
        "job_dds": {"facts": dds},
        "job_sysin": {"facts": decks},
    }
    return BatchForge(
        POSTIT if skeletons is None else skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None)
    )


def _config(forge: BatchForge) -> str:
    return forge.sources()[("base_pkg", "batch")]["UtiljobJobConfig"]


def _utility(forge: BatchForge):
    (job,) = (j for j in forge.applications if j.job == "UTILJOB")
    return job


def _forged_steps(forge: BatchForge) -> list[dict]:
    """Slice 1's read-back of the generated config (each step's name and COND texts, in chain order), over the batch
    package only: a ported SORT adds a service package next to it."""
    cfg = _config(forge)
    out = []
    for ln in cfg.splitlines():
        m = slice1._CALL.search(ln)
        if m:
            name, _jcl, jc, c, i = (None if g == "null" else json.loads(g) for g in m.groups())
            out.append({"name": name, "job_cond": jc, "cond": c, "if_cond": i})
    chain = [ln.strip() for ln in cfg.splitlines() if ln.strip().startswith((".start(", ".next("))]
    assert len(chain) == len(out)
    return out


def _listing(forge: BatchForge) -> dict:
    return {j["job"]: j for j in json.loads(forge.resources()["batch/jcl-jobs.json"])}["UTILJOB"]


def _replay(classes: Path, forge: BatchForge, scenarios: dict[str, tuple[dict, dict]]) -> None:
    forged = _forged_steps(forge)
    lines = [slice1._line(key, forged, given) for key, (given, _) in scenarios.items()]
    got = {row[0]: dict(c.split("=") for c in row[1:]) for row in slice1._drive(classes, lines)}
    assert got == {key: want for key, (_, want) in scenarios.items()}


def _rc(n: int) -> dict:
    return {"rc": n}


# -- a REPRO-only job -----------------------------------------------------------------------------------------------

REPRO_JOB = [
    ("COPY1", "IDCAMS", None, COPY_DDS, REPRO),
    ("COPY2", "IDCAMS", "(0,NE)", COPY_DDS, REPRO),
]


def test_a_repro_only_job_is_generated_and_listed_as_utility():
    forge = _forge(REPRO_JOB)
    job = _utility(forge)
    assert job.kind == "utility" and job.forged and job.reason == "data utilities only (IDCAMS)"
    assert not [t for st in job.steps if (t := forge._step_todo(st))]  # both steps are record copies: no hole
    assert _listing(forge)["generated"] == job.cls == "UtiljobJobConfig"
    assert _listing(forge)["kind"] == "utility"
    assert _config(forge).count(".tasklet(steps.copy(") == 2
    assert "1 utility;" in forge.audit_line() and "0 utility steps to port" in forge.audit_line()


@slice1.needs_javac
def test_the_repro_only_jobs_guard_agrees_with_the_ibm_answers(conditions_class):
    # COND=(0,NE): the test is true, so COPY2 is bypassed, when 0 is not equal to a return code before it
    _replay(conditions_class, _forge(REPRO_JOB), {
        "rc0": ({"COPY1": _rc(0), "COPY2": _rc(0)}, {"COPY1": "run", "COPY2": "run"}),
        "rc12": ({"COPY1": _rc(12)}, {"COPY1": "run", "COPY2": "bypass"}),
        "abend": ({"COPY1": {"abend": "S0C7"}}, {"COPY1": "run", "COPY2": "bypass"}),
    })  # fmt: skip


# -- a SORT + IDCAMS job ---------------------------------------------------------------------------------------------

SORT_JOB = [
    ("SRT", "SORT", None, [{"dd": "SORTIN", "dsn": "APP.IN", **FB80}, {"dd": "SORTOUT", "dsn": "APP.SORTED"}],
     " SORT FIELDS=(1,4,CH,A)\n"),
    ("LOAD", "IDCAMS", "(0,NE,SRT)", [{"dd": "IN1", "dsn": "APP.SORTED"}, {"dd": "OUT1", "dsn": "APP.KSDS"}], REPRO),
    ("CLEAN", "IEFBR14", "(4,LT)", [{"dd": "DD1", "dsn": "APP.SORTED", "disp_normal": "DELETE"}], None),
]  # fmt: skip


def test_a_sort_and_idcams_job_is_generated_with_its_sort_ported():
    pytest.importorskip("tree_sitter_language_pack")
    forge = _forge(SORT_JOB)
    job = _utility(forge)
    assert job.kind == "utility" and [st.program for st in job.steps] == ["SORT", "IDCAMS", "IEFBR14"]
    srt = job.steps[0]
    assert srt.lowered and srt.sort_service and srt.not_ported == ""  # #4268's det port, now in a utility job
    assert not [t for st in job.steps if (t := forge._step_todo(st))]
    cfg = _config(forge)
    assert 'steps.program("SRT"' in cfg and '.tasklet(steps.copy("LOAD"' in cfg and 'steps.iefbr14("CLEAN"' in cfg
    assert ("base_pkg", "service") in forge.sources()


@slice1.needs_javac
def test_the_sort_and_idcams_jobs_guard_agrees_with_the_ibm_answers(conditions_class):
    # LOAD COND=(0,NE,SRT): bypassed when SRT's return code is not 0. CLEAN COND=(4,LT): bypassed when 4 is less than
    # any return code before it. A step bypassed sets no return code. An abend flushes the steps after it.
    _replay(conditions_class, _forge(SORT_JOB), {
        "clean": ({"SRT": _rc(0), "LOAD": _rc(0), "CLEAN": _rc(0)}, {"SRT": "run", "LOAD": "run", "CLEAN": "run"}),
        "sort4": ({"SRT": _rc(4), "CLEAN": _rc(0)}, {"SRT": "run", "LOAD": "bypass", "CLEAN": "run"}),
        "sort16": ({"SRT": _rc(16)}, {"SRT": "run", "LOAD": "bypass", "CLEAN": "bypass"}),
        "load8": ({"SRT": _rc(0), "LOAD": _rc(8)}, {"SRT": "run", "LOAD": "run", "CLEAN": "bypass"}),
        "abend": ({"SRT": {"abend": "S0C4"}}, {"SRT": "run", "LOAD": "bypass", "CLEAN": "bypass"}),
    })  # fmt: skip


# -- the rest of the class -------------------------------------------------------------------------------------------

GENER_DDS = [{"dd": "SYSUT1", "dsn": "APP.IN"}, {"dd": "SYSUT2", "dsn": "APP.OUT"}]
ONE_STEP = {
    "IEBGENER": ("IEBGENER", GENER_DDS, None),
    "ICEGENER": ("ICEGENER", GENER_DDS, None),
    "IEFBR14": ("IEFBR14", [{"dd": "DD1", "dsn": "APP.NEW", "disp_status": "NEW"}], None),
    "DFSORT": ("DFSORT", [{"dd": "SORTIN", "dsn": "A", **FB80}, {"dd": "SORTOUT", "dsn": "B"}], " SORT FIELDS=COPY\n"),
    "ICETOOL": ("ICETOOL", [], None),
    "SYNCSORT": ("SYNCSORT", [], " SORT FIELDS=COPY\n"),
    "GDG": ("IDCAMS", [], " DEFINE GENERATIONDATAGROUP (NAME(APP.HIST) LIMIT(5) SCRATCH)\n"),
    "IDCAMS-no-sysin": ("IDCAMS", [], None),
    "IDCAMS-listcat": ("IDCAMS", [], " LISTCAT ENTRIES(APP.IN)\n"),
}


@pytest.mark.parametrize("case", list(ONE_STEP))
def test_every_modelled_utility_makes_a_generated_job_and_a_refused_deck_is_a_named_todo(case):
    program, dds, sysin = ONE_STEP[case]
    forge = _forge([("S1", program, None, dds, sysin)])
    job = _utility(forge)
    assert job.kind == "utility" and _listing(forge)["generated"] == job.cls
    (step,) = job.steps
    todo = forge._step_todo(step)
    (line,) = (ln for ln in _config(forge).splitlines() if '("S1", "S1"' in ln)
    if todo:  # never skipped: the generated step is a utility step that names why it does not run
        assert "steps.utility(" in line and todo.removeprefix("TODO: ") in line.encode().decode("unicode_escape")
    if case in ("IEBGENER", "ICEGENER", "IEFBR14", "GDG"):
        assert todo is None, todo  # the forge runs these
    if case in ("IDCAMS-no-sysin", "IDCAMS-listcat", "ICETOOL", "SYNCSORT"):
        assert todo and todo.startswith("TODO: S1 runs "), todo


def test_the_gate_names_the_modelled_utilities():
    assert {"IDCAMS", "IEBGENER", "ICEGENER", "SORT", "DFSORT", "ICEMAN", "SYNCSORT", "ICETOOL",
            "SDSF", "IEFBR14"} == MODELLED_UTILITIES  # fmt: skip


def test_a_utility_job_with_an_unmodelled_step_is_listed_not_generated():
    forge = _forge([("COPY1", "IDCAMS", None, COPY_DDS, REPRO), ("DUMP", "ADRDSSU", None, [], None)])
    job = forge.jobs[0]
    assert job.kind == "utility" and not job.forged and [j.job for j in forge.applications] == ["APPJOB"]
    assert _listing(forge)["generated"] is None
    assert "UtiljobJobConfig" not in forge.sources()[("base_pkg", "batch")]


def test_a_build_job_stays_out():
    forge = _forge([("COPY", "IEBCOPY", None, [], None), ("COPY1", "IDCAMS", None, COPY_DDS, REPRO)])
    job = forge.jobs[0]
    assert job.kind == "build" and not job.forged and [j.job for j in forge.applications] == ["APPJOB"]


def test_an_estate_with_no_application_job_but_a_program_generates_the_utility_job():
    """#11321: a CICS-only estate with a VSAM-define job (GenApp) gets the job; det's has_batch is then True, so its
    ports take the batch adapters (every GenApp port re-proved)."""
    forge = _forge(REPRO_JOB, application=False)
    (job,) = forge.jobs
    assert job.kind == "utility" and job.forged and not [j for j in forge.jobs if j.kind == "application"]
    assert "CobolFiles" in forge.sources()[("base_pkg", "batch")]


def test_an_estate_with_no_application_job_and_no_program_generates_no_utility_job():
    """#10492 / #4268: with no skeleton the runtime would name a CobolRecords nothing emits, so the hole is named."""
    (job,) = _forge(REPRO_JOB, application=False, skeletons={}).jobs
    assert job.kind == "utility" and not job.forged
    assert "no application job and no program" in job.reason


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-q"]))


def test_two_jobs_of_one_name_in_files_of_one_stem_get_distinct_spring_names():
    """#11321: cics-crucible holds ten `DEFVSAM.jcl` files (job DEFVSAM) in different case directories. Job name and
    file stem alike, so each was named `DEFVSAM#DEFVSAM` and Spring Batch refused the second (DuplicateJobException):
    every program in the estate failed to build."""
    step = {"step": "S1", "ordinal": 1, "line": 2, "program": "IEFBR14", "proc": None, "cond": None, "if_cond": None}
    jobs = [{"file": f"case{n}/jcl/DEFVSAM.jcl", "job": "DEFVSAM", "cond": None, "steps": [step]} for n in (1, 2, 3)]
    sections = {"job_steps": {"facts": [*jobs, APPJOB]}, "job_dds": {"facts": []}, "job_sysin": {"facts": []}}
    forge = BatchForge(POSTIT, {"sections": sections}, "com.gitgalaxy", load_target(None))
    springs = [j.spring for j in forge.applications if j.job == "DEFVSAM"]
    assert len(springs) == 3 and len(set(springs)) == 3, springs
    classes = {j.cls for j in forge.applications if j.job == "DEFVSAM"}
    assert len(classes) == 3, classes
