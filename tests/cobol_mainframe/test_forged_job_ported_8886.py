"""#8886: the proven det ports linked into the forge's generated Spring Batch jobs.

The job case `tests/equivalence/jobs/carddemo-job-posttran-intcalc-forged.json` runs CardDemo's POSTTRAN then INTCALC
program steps through `JclJobLauncher` (the generated `<Job>JobConfig`'s own DD wiring and PARM, the proven det port as
the step's service) and compares RETURN-CODE and every output with the same GnuCOBOL run. These tests pin the wiring
without Docker; the proof is `equivalence.py run carddemo-job-posttran-intcalc-forged` (gated e2e test below)."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))

import equivalence as eq  # noqa: E402
import equivalence_java as ejava  # noqa: E402
import equivalence_job as ej  # noqa: E402

NAME = "carddemo-job-posttran-intcalc-forged"


def _case(**forged):
    fj = {"job": "POSTTRAN", "step": "STEP15", "config": "PosttranJobConfig", "dds": "DDS_STEP15"} | forged
    return {"name": "x", "program": "CBTRN02C", "datasets": {}, "forged_job": fj}


def _real():
    case = eq.load_case("carddemo-posttran")
    return case | {"forged_job": eq.load_case(NAME)["steps"][0]["forged_job"]}


def test_the_job_passes_check_job_over_the_real_step_cases():
    job = eq.load_case(NAME)
    ej.check_job(job, {n: eq.load_case(n) for n in ej.step_names(job)})
    assert ej.step_names(job) == ["carddemo-posttran", "carddemo-intcalc"]


def test_each_step_names_the_forges_generated_job_config():
    job = eq.load_case(NAME)
    got = [(s["forged_job"]["job"], s["forged_job"]["config"], s["forged_job"]["dds"]) for s in job["steps"]]
    assert got == [("POSTTRAN", "PosttranJobConfig", "DDS_STEP15"), ("INTCALC", "IntcalcJobConfig", "DDS_STEP15")]


def test_a_forged_case_enters_through_the_job_launcher():
    case = _real()
    entry, members = ejava.forged_job_parts(case)
    assert 'forgedJob("POSTTRAN", "STEP15", "PosttranJobConfig", "DDS_STEP15")' in entry
    assert "jobLauncher.launch(job)" in members
    text = ejava.equivalence_test(case)
    assert "forgedJob(" in text and "spring.batch.job.enabled=false" in text and "JclJobLauncher jobLauncher" in text


def test_a_step_the_job_never_ran_names_what_it_did_run():
    """CREASTMT STEP040 through the forged job (#8886): DELDEF01 runs, STEP010 FAILS (the forge has no LRECL for the TRANSACT
    KSDS: its RECORDSIZE is in TRANFILE.jcl, another job, and reading it as RECFM=F would be a guess) and COND=(0,NE)
    bypasses the rest. The harness says so instead of only "ran no step"."""
    _, members = ejava.forged_job_parts(_real())
    assert '"job " + job + " ran no step " + step + "; it ran "' in members
    assert "getExitStatus().getExitCode()" in members and "getFailureExceptions()" in members


def test_a_plain_case_is_unchanged():
    plain = {k: v for k, v in _real().items() if k != "forged_job"}
    text = ejava.equivalence_test(plain)
    assert "forgedJob(" not in text and "JclJobLauncher" not in text and "spring.batch.job.enabled" not in text


@pytest.mark.parametrize("bad", [{"job": "A B"}, {"step": "1X"}, {"config": "a.b"}, {"dds": ""}])
def test_a_forged_name_that_is_not_an_identifier_is_refused(bad):
    with pytest.raises(SystemExit):
        ejava.forged_job_parts(_case(**bad))


def test_a_forged_job_with_an_entry_method_is_refused():
    with pytest.raises(SystemExit):
        ejava.forged_job_parts(_case() | {"entries": [{"method": "run"}]})


def test_a_forged_job_may_run_a_db2_step():
    """#11323: the step's unit of work opens inside the job, so the launch is the plain one."""
    assert ejava.forged_job_parts(_case() | {"db2": {"x": 1}}) == ejava.forged_job_parts(_case())


E2E = os.environ.get("EQUIVALENCE_E2E") == "1" and shutil.which("docker") and shutil.which("mvn")


@pytest.mark.skipif(not E2E, reason="needs EQUIVALENCE_E2E=1, docker, Maven and the CardDemo corpus")
@pytest.mark.slow(reason="GnuCOBOL chain in docker plus two Spring Boot runs over the forged estate")
def test_both_program_steps_are_equal_to_the_chain_through_the_forged_job():
    import subprocess

    out = subprocess.run(
        [sys.executable, str(ROOT / "tests/tools/equivalence.py"), "run", NAME],
        capture_output=True, text=True, encoding="utf-8", timeout=1500,
    )  # fmt: skip
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    assert "proven over 2 of 2 steps" in out.stdout


def test_the_nightly_enters_both_program_steps_through_the_forged_jobs():
    """#8886 slice 22: carddemo-nightly's POSTTRAN and INTCALC run their Java as the generated job configs, as the two-step case."""
    job = eq.load_case("carddemo-nightly")
    ej.check_job(job, ej.load_steps(job, eq.load_case))
    want = {s["case"]: s["forged_job"] for s in eq.load_case(NAME)["steps"]}
    got = {s["case"]: s["forged_job"] for s in job["steps"] if "forged_job" in s}
    assert got == want


def test_the_generation_the_ported_job_wrote_is_set_against_the_chains():
    """The Java bytes the forged job wrote for a `gdg_out` base are digested next to the COBOL step's: equal only on
    the same size and digest; a step not run through a forged job reports nothing."""
    ok = b"x" * 700
    created = {"AWS.M2.CARDDEMO.SYSTRAN": ej._digest(ok)}
    step = {"gdg_out": {"TRANSACT": "AWS.M2.CARDDEMO.SYSTRAN"}, "forged_job": {}}
    assert ej.java_generations(step, created, {"TRANSACT": ok})["AWS.M2.CARDDEMO.SYSTRAN"]["equal"] is True
    assert ej.java_generations(step, created, {"TRANSACT": ok[:-350]})["AWS.M2.CARDDEMO.SYSTRAN"]["equal"] is False
    assert ej.java_generations(step, created, {}) == {}
    assert ej.java_generations({"gdg_out": step["gdg_out"]}, created, {"TRANSACT": ok}) == {}


def test_a_dataset_row_names_the_ported_generation_beside_the_stubbed_spring_rows():
    sys.path.insert(0, str(ROOT / "tests/tools"))
    import equivalence_forged_spring as efs

    d = ej._digest(b"y" * 350)
    report = {"steps": [{"case": "c", "gdg_created": {"B": d}, "java_gdg": {"B": {**d, "equal": True}}}]}
    run = {"datasets_by_job": {m: {"J": {}} for m in ("strict", "skip")}}
    (row,) = efs.compare_datasets({"steps": [{"case": "c", "job": "J"}]}, report, run)
    assert row["ported"] == {"status": "equal", "got": d}
    assert row["modes"]["strict"]["status"] == "differs"  # the stub wrote nothing: never rounded to the port's answer
    res = {"rows": [], "datasets": [row]}
    assert any("ported (linked port): equal" in ln for ln in efs.render(res, "n"))


# -- a job case states a record format (`forged_job.dcb`): CREASTMT STEP010 through CreastmtJobConfig -----------------

CREASTMT = "carddemo-job-creastmt-forged"
KSDS = "AWS.M2.CARDDEMO.TRANSACT.VSAM.KSDS"


def test_the_creastmt_forged_case_states_transacts_record_format_and_cites_it():
    job = eq.load_case(CREASTMT)
    ej.check_job(job, ej.load_steps(job, eq.load_case))
    (at,) = [i for i, s in enumerate(job["steps"]) if s["case"] == "carddemo-sort-creastmt"]
    assert job["ibm_stops"]["step"] == "carddemo-sort-creastmt"
    dcb = job["steps"][at]["forged_job"]["dcb"][KSDS]
    assert (dcb["lrecl"], dcb["recfm"]) == (350, "FB")
    assert "RECORDSIZE(350 350)" in dcb["source"] and "TRANFILE.jcl" in dcb["source"]


def _estate(tmp_path):
    row = {"file": "app/jcl/CREASTMT.JCL", "job": "CREASTMT", "step": "STEP010", "ordinal": 2, "dd": "SORTIN",
           "dsn": KSDS}  # fmt: skip
    other = row | {"file": "app/jcl/TRANBKP.jcl", "job": "TRANBKP"}
    path = tmp_path / "06_skeleton" / "estate.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"sections": {"job_dds": {"facts": [row, other]}}}), encoding="utf-8")
    return path


def test_a_stated_record_format_becomes_a_dd_row_of_that_job_only(tmp_path):
    path = _estate(tmp_path)
    ejava.state_dcb(tmp_path, {"job": "CREASTMT", "dcb": {KSDS: {"lrecl": 350, "recfm": "FB", "source": "cited"}}})
    rows = json.loads(path.read_text(encoding="utf-8"))["sections"]["job_dds"]["facts"]
    assert len(rows) == 3
    added = rows[-1]
    assert (added["file"], added["job"], added["dsn"]) == ("app/jcl/CREASTMT.JCL", "CREASTMT", KSDS)
    assert (added["lrecl"], added["recfm"]) == (350, "FB")
    assert added["ordinal"] == -1  # no step has it: it is a fact of the dataset, never a DD a step opens


@pytest.mark.parametrize(
    ("dsn", "spec"),
    [
        (KSDS, {"lrecl": 350, "recfm": "FB"}),  # no citation
        (KSDS, {"lrecl": "350", "recfm": "FB", "source": "x"}),
        (KSDS, {"lrecl": 350, "source": "x"}),
        ("AWS.NO.SUCH", {"lrecl": 350, "recfm": "FB", "source": "x"}),  # no DD of the job names it
    ],
)
def test_a_record_format_without_a_citation_or_for_an_unnamed_dataset_is_refused(tmp_path, dsn, spec):
    _estate(tmp_path)
    with pytest.raises(SystemExit):
        ejava.state_dcb(tmp_path, {"job": "CREASTMT", "dcb": {dsn: spec}})


@pytest.mark.parametrize(
    ("java", "ok"),
    [
        ({"RETURN-CODE": b"16", "SORTOUT": b""}, True),  # #12139: catalogued by (NEW,CATLG), and empty
        ({"RETURN-CODE": b"16"}, False),  # the step ended normally: its SORTOUT stays
        ({"RETURN-CODE": b"0", "SORTOUT": b""}, False),
        ({"RETURN-CODE": b"16", "SORTOUT": b"x" * 328}, False),  # IBM sorts nothing
        ({"RETURN-CODE": b"16", "SORTOUT": b"", "ABEND": b"S0C7"}, False),
    ],
)
def test_the_ibm_stop_step_is_held_against_ibms_answer_not_the_stand_in(java, ok):
    run = ej.forged_stop_run(eq.load_case("carddemo-sort-creastmt"), java)
    assert run["ok"] is ok
    assert run["return_code"]["ibm"] == "16"


@pytest.mark.skipif(not E2E, reason="needs EQUIVALENCE_E2E=1, docker, Maven and the CardDemo corpus")
@pytest.mark.slow(reason="GnuCOBOL step in docker plus a Spring Boot run over the forged estate")
def test_the_forged_creastmt_job_ends_step010_as_ibm_does():
    import subprocess

    out = subprocess.run(
        [sys.executable, str(ROOT / "tests/tools/equivalence.py"), "run", CREASTMT],
        capture_output=True, text=True, encoding="utf-8", timeout=1500,
    )  # fmt: skip
    assert out.returncode == 0, out.stdout[-2000:] + out.stderr[-2000:]
    assert "forged job RC 16, outputs written [], absent []" in out.stdout
    assert "proven over 2 of 4 steps" in out.stdout
