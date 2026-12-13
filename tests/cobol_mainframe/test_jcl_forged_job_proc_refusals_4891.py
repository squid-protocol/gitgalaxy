"""#4891 [c:35c98953]: the forms `tests/equivalence/jcl/proc/scenarios.json` lists as refused or invalid that
the forged batch job ran without a word. Each is refused by name, next to the valid form that still runs."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

import test_jcl_forged_job_proc as proc  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

P2 = ["//P2 PROC", "//A EXEC PGM=PGMA", "//D1 DD DSN=P.D1,DISP=SHR", "//B EXEC PGM=PGMB"]
IN_STREAM = ["//IP PROC", "//I EXEC PGM=PGMI", "// PEND"]
CALL = "//C EXEC P2"

# job name -> its statements
JOBS = {
    "STARDSN": [CALL, "//A.D1 DD *", " x", "/*"],
    "DATADSN": [CALL, "//A.D1 DD DATA", " x", "/*"],
    "STARNEW": [CALL, "//A.D2 DD *", " x", "/*"],
    "NOSTEPI": [CALL, "//NOPE.SYSIN DD *", " x", "/*"],
    "NOSTEPS": [CALL, "//NOPE.D1 DD *", " x", "/*"],
    "NOSTEPD": [CALL, "//NOPE.D1 DD DUMMY"],
    "OWNSTEP": [CALL, "//A.SYSIN DD *", " x", "/*"],
    "LATEPROC": ["//C EXEC IP", *IN_STREAM],
    "EARLY": [*IN_STREAM, "//C EXEC IP"],
    "BACKPROC": [CALL, "//W EXEC PGM=PGMW", "//I DD DSN=*.C.NOPE.D1,DISP=SHR"],
    "BACKSTEP": ["//V EXEC PGM=PGMV", "//O DD DSN=A.B,DISP=SHR", "//W EXEC PGM=PGMW", "//I DD DSN=*.V.O,DISP=SHR"],
    "BACKTEMP": [
        "//V EXEC PGM=PGMV",
        "//O DD UNIT=SYSDA,SPACE=(TRK,1),DISP=(NEW,PASS)",
        "//W EXEC PGM=PGMW",
        "//I DD DSN=*.V.O,DISP=(OLD,DELETE)",
    ],
    "BACKTEMPOLD": [
        "//V EXEC PGM=PGMV",
        "//O DD UNIT=SYSDA,SPACE=(TRK,1)",
        "//W EXEC PGM=PGMW",
        "//I DD DSN=*.V.O,DISP=OLD",
    ],
    "BACKDUP": [
        "//V EXEC PGM=PGMV",
        "//O DD UNIT=SYSDA,SPACE=(TRK,1)",
        "//V EXEC PGM=PGMV",
        "//O DD DSN=A.B,DISP=SHR",
        "//W EXEC PGM=PGMW",
        "//I DD DSN=*.V.O,DISP=SHR",
    ],
    "BACKLATER": [
        "//W EXEC PGM=PGMW",
        "//I DD DSN=*.V.O,DISP=SHR",
        "//V EXEC PGM=PGMV",
        "//O DD UNIT=SYSDA,SPACE=(TRK,1)",
    ],
}


@pytest.fixture(scope="module")
def planned(tmp_path_factory):
    base = tmp_path_factory.mktemp("proc_refusals")
    repo = base / "repo"
    proc._write(repo / "proc" / "P2.prc", P2)
    for name, lines in JOBS.items():
        proc._write(repo / "jcl" / f"{name}.jcl", [f"//{name} JOB 1", *lines])
    ir = load_galaxy_ir(scan_to_db(repo, base / "scan"))
    dds, sysin = ir.job_dds(), ir.job_sysin()
    return {f["job"]: proc._plan(f, dds, sysin) for f in ir.job_steps()}


def _verdicts(planned, job):
    forge, plan = planned[job]
    out = {}
    for st in plan.steps:
        why = st.job_refused or st.call_refused or st.symbol_refused or st.refused
        if why:
            assert why in (forge._step_todo(st) or ""), (job, st.jcl)
        out[st.jcl] = why
    return out


def _both(why):
    return {"C.A": why, "C.B": why}


@pytest.mark.parametrize("job", ["STARDSN", "DATADSN"])
def test_in_stream_data_over_a_dd_that_names_a_dataset_refuses_the_call(planned, job):
    assert _verdicts(planned, job) == _both(
        "overrides DD A.D1, which names a dataset, with a statement that names none"
    )


@pytest.mark.parametrize(("job", "dd"), [("NOSTEPI", "SYSIN"), ("NOSTEPS", "D1"), ("NOSTEPD", "D1")])
def test_a_dd_for_a_step_the_procedure_does_not_hold_refuses_the_call(planned, job, dd):
    assert _verdicts(planned, job) == _both(f"codes DD {dd} for step NOPE, which procedure P2 has no step named")


@pytest.mark.parametrize("job", ["STARNEW", "OWNSTEP"])
def test_in_stream_data_that_adds_a_dd_still_runs(planned, job):
    assert _verdicts(planned, job) == _both(None)


def test_an_in_stream_procedure_coded_after_its_call_is_refused(planned):
    assert _verdicts(planned, "LATEPROC") == {
        "C.I": "calls procedure IP before the in-stream PROC statement that defines it"
    }
    assert _verdicts(planned, "EARLY") == {"C.I": None}


@pytest.mark.parametrize(("job", "ref"), [("BACKPROC", "*.C.NOPE.D1"), ("BACKSTEP", "*.V.O")])
def test_a_backward_reference_is_refused_not_bound_as_a_dataset_name(planned, job, ref):
    verdicts = _verdicts(planned, job)
    why = verdicts.pop("W")
    assert why == f"names the dataset of DD I by the backward reference {ref}, which is not resolved"
    assert set(verdicts.values()) == {None}


@pytest.mark.parametrize("job", ["BACKTEMP", "BACKTEMPOLD"])
def test_a_backward_reference_to_a_system_named_temporary_is_bound_to_it(planned, job):
    """#10086: the referencing DD is the earlier step's temporary (same `&&SYSn.step.dd`), held to its lifetime."""
    forge, plan = planned[job]
    assert set(_verdicts(planned, job).values()) == {None}
    first, second = plan.steps
    made = forge._dds(first)
    assert 'new Dd("O", "&&SYS0.V.O", "NEW"' in made
    assert '"&&SYS0.V.O", "OLD"' in forge._dds(second)
    assert "steps.dropping" in forge._tasklet(plan, second)


@pytest.mark.parametrize("job", ["BACKDUP", "BACKLATER"])
def test_a_backward_reference_that_is_not_one_earlier_temporary_stays_refused(planned, job):
    why = _verdicts(planned, job).pop("W")
    assert why and "backward reference *.V.O" in why
