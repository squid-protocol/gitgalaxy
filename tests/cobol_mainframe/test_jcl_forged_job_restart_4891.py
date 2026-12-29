"""#4891 / #12139: the forged batch job starts at JOB RESTART='s step, and refuses by name what it cannot.

`jcl_restart.restart_cut` is the one rule for where a resubmitted job starts; the restart answers
(`tests/equivalence/jcl/restart/`, written from IBM's text) say which steps do not run. The generated job drops those.
A checkpoint restart is taken only for a sort step (register X92); RD= on any other step is still refused.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

DOC = json.loads(
    (Path(__file__).resolve().parents[1] / "equivalence" / "jcl" / "restart" / "scenarios.json").read_text("utf-8")
)
PLAIN = [
    "//PLAIN    JOB (ACCT),'NO RESTART',CLASS=A",
    "//P1       EXEC PGM=PGMA",
    "//P2       EXEC PGM=PGMB,COND=(0,NE)",
    "//*",
    "//RDJOB    JOB (ACCT),'RD STEP',CLASS=A",
    "//R1       EXEC PGM=PGMA",
    "//R2       EXEC PGM=PGMB,RD=NR",
    "//*",
    "//RDPROC   JOB (ACCT),'RD IN PROC',CLASS=A",
    "//PR       PROC",
    "//Q1       EXEC PGM=PGMA,RD=R",
    "//         PEND",
    "//CALL1    EXEC PR",
    "//*",
    "//RSTLATE  JOB (ACCT),'RESTART CALL',CLASS=A,RESTART=CALL1.Q1",
    "//PR       PROC",
    "//Q1       EXEC PGM=PGMA",
    "//         PEND",
    "//CALL1    EXEC PR",
    "//*",
    "//CKSORT   JOB (ACCT),'CKPT SORT',CLASS=A,RESTART=(K2,C0000001)",
    "//SYSCHK   DD DSN=PROD.CKPT,DISP=(OLD,KEEP)",
    "//K1       EXEC PGM=SORT",
    "//K2       EXEC PGM=SORT,RD=R",
    "//SYSCKEOV DD DSN=PROD.CKEOV,DISP=(MOD,KEEP)",
    "//*",
    "//TEMPJOB  JOB (ACCT),'SKIPPED TEMP',CLASS=A,RESTART=M2",
    "//M1       EXEC PGM=PGMA",
    "//OUT      DD DSN=&&WORK,DISP=(NEW,PASS)",
    "//M2       EXEC PGM=PGMB",
    "//IN       DD DSN=&&WORK,DISP=(OLD,DELETE)",
]


@pytest.fixture(scope="module")
def forged(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("restartscan")
    (tmp / "repo" / "jcl").mkdir(parents=True)
    text = "\n".join([*DOC["flow_jcl"], "//*", *PLAIN]) + "\n"
    (tmp / "repo" / "jcl" / "RST.jcl").write_text(text, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp / "repo", tmp / "scan"))
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    built = slice1.forge_mod.BatchForge({}, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    return {j.job: j for j in built.jobs}


def _why(job) -> set[str]:
    return {st.job_refused or "" for st in job.steps}


def test_a_restarted_job_runs_no_step_the_ibm_answers_say_is_skipped(forged):
    held = 0
    for scenario in DOC["scenarios"]:
        job = forged[scenario["job"]]
        if any(_why(job)):
            continue
        assert [st.jcl for st in job.steps] == [n for n, v in scenario["expect"].items() if v != "skipped"], job.job
        assert job.restart_note.startswith("JOB RESTART=") and job.steps[0].cond is None, job.job
        held += 1
    assert held >= 10


def test_a_form_the_rule_refuses_is_refused_by_name(forged):
    for case in DOC["refused"]:
        assert case["match"] in next(iter(_why(forged[case["job"]]))), case["id"]
    assert _why(forged["RSTLATE"]) == {""}  # RESTART=CALL1.Q1: a procedure step is placed
    assert "&&WORK" in next(iter(_why(forged["TEMPJOB"])))


def test_a_checkpoint_restart_is_taken_for_a_sort_step_only(forged):
    assert _why(forged["CKSORT"]) == {""}
    assert [st.jcl for st in forged["CKSORT"].steps] == ["K2"] and "X92" in forged["CKSORT"].restart_note
    assert "state of PGMC" in next(iter(_why(forged["RSTJOB4"])))


def test_an_rd_on_a_step_or_a_procedure_step_is_refused_by_name(forged):
    assert "EXEC R2 codes RD=NR" in next(iter(_why(forged["RDJOB"])))
    assert "RD=R" in next(iter(_why(forged["RDPROC"])))


def test_a_job_without_either_is_not_refused_for_them(forged):
    assert not any("RESTART=" in w or "RD=" in w for w in _why(forged["PLAIN"]))
    assert not forged["PLAIN"].restart_note
