"""#11323: a generated job that copies a JCL library member to the internal reader submits the job generated from it. The
submitted job runs through the generated launcher when the submitting job has ended; a member that is not that job, and
every shape of submit the runtime does not do, is refused by name. Before this the cards went to the spool and no job ran."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_forged_spring as spring  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db  # noqa: E402

COPY = """//COPYIT EXEC PGM=IDCAMS
//IN       DD DISP=SHR,DSN={src}
//OUT      DD DISP=SHR,DSN={dst}
//SYSIN    DD *
  REPRO INFILE(IN) OUTFILE(OUT)
/*
"""
FIRST = "//FIRST JOB 'A'\n" + COPY.format(src="APP.A", dst="APP.B")
SUBMIT = """//SEND   EXEC PGM=IEBGENER
//SYSPRINT DD SYSOUT=*
//SYSIN    DD DUMMY
//SYSUT1   DD DSN=APP.JCL(SECOND),DISP=SHR
//SYSUT2   DD SYSOUT=(A,INTRDR)
"""
SECOND = "//SECOND JOB 'B'\n" + COPY.format(src="APP.B", dst="APP.C")
RECORD = b"0001AAAAAA"


def _forge(tmp_path, first, second=SECOND):
    corpus = tmp_path / "corpus"
    (corpus / "jcl").mkdir(parents=True)
    (corpus / "cbl").mkdir()
    (corpus / "cbl/POSTIT.cbl").write_text("", encoding="utf-8")  # the batch runtime needs an estate with a program
    jobs = {"FIRST": "FIRST.jcl", **({"SECOND": "SECOND.jcl"} if second else {})}
    for name, text in {"FIRST": first, "SECOND": second}.items():
        if text:
            (corpus / f"jcl/{name}.jcl").write_text(text, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(corpus, tmp_path / "scan"))
    return spring.forge_estate(ir, corpus, "cbl", jobs, utility_jobs=list(jobs))


def _source(forge, name):
    return next(group[name] for group in forge.sources().values() if name in group)


def _run(tmp_path, member, submitted=("SECOND",)):
    """(the two jobs' strict results, their data sets directory) with `member` as APP.JCL(SECOND) at run time."""
    (tmp_path / "cards").write_text(member, encoding="utf-8")
    seeds = {
        "APP.A": {"job": "FIRST", "lrecl": 10, "recfm": "FB", "bytes": str(tmp_path / "a")},
        "APP.B": {"job": "FIRST", "lrecl": 10, "recfm": "FB", "empty": True},
        "APP.C": {"job": "SECOND", "lrecl": 10, "recfm": "FB", "empty": True},
        "APP.JCL(SECOND)": {"job": "FIRST", "lrecl": 80, "recfm": "FB", "cards": str(tmp_path / "cards")},
    }
    (tmp_path / "a").write_bytes(RECORD)
    forge = _forge(tmp_path, FIRST + SUBMIT)
    run = spring.run_forged(forge, {}, tmp_path / "data", tmp_path / "build", seeds, submitted=submitted)
    if run is None:
        pytest.skip("no Spring Batch jars or JDK")
    return run["strict"], tmp_path / "data/strict/FirstJobConfig"


def test_the_submitted_job_runs_after_and_reads_what_the_submitter_left(tmp_path):
    jobs, data = _run(tmp_path, SECOND)
    assert {n: j["status"] for n, j in jobs.items()} == {"FIRST": "COMPLETED", "SECOND": "COMPLETED"}
    assert (data / "APP.C").read_bytes() == RECORD


def test_a_submitted_job_that_does_not_start_fails_the_submitter(tmp_path):
    jobs, data = _run(tmp_path, SECOND, submitted=())  # the launcher holds no SECOND
    assert jobs["FIRST"]["steps"]["SEND"][0] == "RC=0" and jobs["FIRST"]["status"] == "FAILED"
    assert (data / "APP.C").read_bytes() == b""


@pytest.mark.parametrize(
    ("member", "why"),
    [
        (SECOND.replace("//SECOND JOB", "//OTHER JOB"), "does not start with the JOB card of SECOND"),
        (SECOND + "//THIRD JOB 'C'\n", "more than one job"),
        (SECOND.replace("JOB 'B'", "JOB 'B',TYPRUN=HOLD"), "TYPRUN or RESTART"),
        (SECOND + "/*DEL\n", "the JES control statement /*DEL"),
    ],
)
def test_a_member_that_is_not_that_job_is_refused_and_nothing_is_submitted(tmp_path, member, why):
    jobs, data = _run(tmp_path, member)
    assert set(jobs) == {"FIRST"} and jobs["FIRST"]["status"] == "FAILED"
    assert why in jobs["FIRST"]["steps"]["SEND"][1]
    assert (data / "APP.C").read_bytes() == b""


@pytest.mark.parametrize(
    ("first", "second", "why"),
    [
        (FIRST + SUBMIT, None, "no generated job matches it"),
        ("//FIRST JOB 'A'\n" + SUBMIT + COPY.format(src="APP.A", dst="APP.B"), SECOND, "before the job's last step"),
        (FIRST + SUBMIT.replace("APP.JCL(SECOND)", "APP.CARDS"), SECOND, "not one member of a library"),
    ],
)
def test_a_submit_the_runtime_does_not_do_is_refused_by_name(tmp_path, first, second, why):
    config = _source(_forge(tmp_path, first, second), "FirstJobConfig")
    assert "steps.submit(" not in config and 'steps.utility("SEND"' in config and why in config


def test_a_program_that_writes_the_internal_reader_is_not_given_a_spool_file(tmp_path):
    forge = _forge(tmp_path, "//FIRST JOB 'A'\n//RUN EXEC PGM=POSTIT\n//JOBS DD SYSOUT=(A,INTRDR)\n", None)
    assert 'Dd.unbindable("JOBS", "a DD routed to the internal reader' in _source(forge, "FirstJobConfig")


def test_an_estate_with_no_submit_carries_no_submit_code(tmp_path):
    steps = _source(_forge(tmp_path, FIRST, None), "JclSteps")
    assert "submit" not in steps and "SUBMIT" not in steps
