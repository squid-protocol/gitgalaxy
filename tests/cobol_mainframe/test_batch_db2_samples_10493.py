"""#10493: a step that runs one of Db2's supplied programs (DSNTIAUL, DSNTEP2, DSNTEP4, DSNTIAD). Only one DSNTIAUL
shape is modelled (#10497, `test_batch_dsntiaul_10497.py`): every other is refused by name as a Db2 SQL utility step, with an S1 hole kind of its own, and no SQL of the step is copied into
the TODO or the generated Java. An estate program of the same name is run."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import DB2_SAMPLES, BatchForge
from gitgalaxy.tools.cobol_to_java.cobol_to_java_worklist import classify
from gitgalaxy.tools.cobol_to_java.java_target import load_target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import s1_wired

FILE = "jcl/UNLD.jcl"
SQL = " SELECT ZZCOL FROM ZZ.TABLE;\n"
SAMPLES = ("DSNTIAUL", "DSNTEP2", "DSNTEP4", "DSNTIAD")
PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           STOP RUN.
"""


def _tso(program: str, parms: str = "") -> str:
    tail = f" PARMS('{parms}')" if parms else ""
    return f" DSN SYSTEM(DB2A)\n RUN PROGRAM({program}) PLAN({program}){tail}\n END\n"


def _forge(sample: str, *, runner: bool = True, sysin: str = "INSTREAM", parms: str = "", before: str = "POSTIT",
           estate: tuple = ("POSTIT",)) -> BatchForge:  # fmt: skip
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "IKJEFT01" if runner else sample}
    if runner:
        step["runner_programs"] = [{"program": sample, "via": "RUN PROGRAM"}]
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    dds, decks = [], []
    if sysin:
        dds.append({**where, "dd": "SYSIN", "kind": sysin, "dsn": None if sysin == "INSTREAM" else "ZZ.CNTL"})
    if sysin == "INSTREAM":
        decks.append({**where, "dd": "SYSIN", "body": SQL})
    if runner:
        dds.append({**where, "dd": "SYSTSIN", "kind": "INSTREAM"})
        decks.append({**where, "dd": "SYSTSIN", "body": _tso(sample, parms)})
    steps = [{"step": "S1", "ordinal": 1, "line": 1, "program": before}, step]
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "UNLDJOB", "steps": steps}]},
        "job_dds": {"facts": dds},
        "job_sysin": {"facts": decks},
    }
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in estate}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _line(forge: BatchForge) -> str:
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if '("S2", "S2"' in ln and "steps." in ln)
    return line


def test_the_class():
    assert set(DB2_SAMPLES) == set(SAMPLES)


@pytest.mark.parametrize("sample", SAMPLES)
@pytest.mark.parametrize(
    ("runner", "sysin", "parms"),
    [(True, "INSTREAM", "SQL"), (True, "INSTREAM", ""), (True, "DATASET", ""), (True, "", ""), (False, "INSTREAM", "")],
    ids=["parms", "no-parms", "sysin-dataset", "no-sysin", "direct-pgm"],
)
def test_every_shape_is_refused_by_name_and_fails_the_step(sample, runner, sysin, parms):
    forge = _forge(sample, runner=runner, sysin=sysin, parms=parms)
    step = forge.jobs[0].steps[1]
    todo = forge._step_todo(step)
    assert todo.startswith(f"TODO: S2 runs {sample}, a Db2 program that ") and todo.endswith("a Db2 SQL utility step")
    assert step.hole_kind == "db2-sql"
    assert classify(todo).id == "batch-db2-sql"
    line = _line(forge)
    assert "steps.utility(" in line and "a Db2 SQL utility step" in line
    assert "ZZ" not in todo and "ZZ" not in line


@pytest.mark.parametrize("sample", SAMPLES)
def test_a_utility_only_job_is_listed_and_an_estate_job_is_generated(sample):
    alone = _forge(sample, before="IEFBR14").jobs[0]
    assert (alone.kind, alone.forged) == ("utility", False)
    mixed = _forge(sample).jobs[0]
    assert (mixed.kind, mixed.forged) == ("application", True)


@pytest.mark.parametrize("sample", SAMPLES)
def test_an_estate_program_of_the_same_name_is_run(sample):
    forge = _forge(sample, estate=("POSTIT", sample))
    step = forge.jobs[0].steps[1]
    assert forge._step_todo(step) is None and step.hole_kind == ""
    assert "steps.program(" in _line(forge)


def test_a_refused_systsin_keeps_its_own_reason():
    forge = _forge("DSNTIAUL")
    step = forge.jobs[0].steps[1]
    step.refused = "uses more than one RUN PROGRAM, which the IKJEFT01 model refuses"
    assert "more than one RUN PROGRAM" in forge._step_todo(step)
    assert step.hole_kind == "db2-sql"


def test_scanned_from_jcl_each_job_is_a_db2_sql_hole(tmp_path):
    """A plain runner step and a PROC's step both count under "db2-sql"."""

    def run(sample: str) -> str:
        return f"//SYSIN    DD *\n{SQL}/*\n//SYSTSIN  DD *\n{_tso(sample)}/*\n"

    for rel, text in {
        "cbl/HELLO.cbl": PROG,
        "jcl/UNL.jcl": f"//UNLJOB   JOB (A),'X'\n//UNL      EXEC PGM=IKJEFT01\n{run('DSNTIAUL')}",
        "jcl/PROC.jcl": "//PROCJOB  JOB (A),'X'\n//P        PROC\n//SQL      EXEC PGM=IKJEFT01\n"
        "//SYSTSIN  DD DSN=ZZ.CNTL(RUNIT),DISP=SHR\n//         PEND\n//CALL     EXEC P\n",
        "jcl/DDL.jcl": f"//DDLJOB   JOB (A),'X'\n//DDL      EXEC PGM=IKJEFT1B\n{run('DSNTIAD')}",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    result = s1_wired.measure_ir(
        "synthetic", tmp_path, load_galaxy_ir(scan_to_db(tmp_path, tmp_path.parent / "db2_scan"))
    )
    got = {j.job: (j.no_hole, j.hole_kind) for j in result.jobs}
    assert got["UNLJOB"] == (False, "db2-sql") and got["DDLJOB"] == (False, "db2-sql")
    assert got["PROCJOB"] == (False, "")  # its SYSTSIN member is not in the repository: no program is known
    assert result.counts()["holes_by_kind"]["db2-sql"] == 2
