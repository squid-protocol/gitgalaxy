"""#10065: a JOB statement's TYPRUN= is carried from the scan to the forge, which refuses a job IBM would not run now.

SCAN runs no step and HOLD / JCLHOLD delay the whole job, so a generated job that always runs is wrong for them.
TYPRUN=RUN (the default) and no TYPRUN are forged as before.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_jcl_forged_job_carddemo as slice1
from scan_server import scan_to_db

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

JOBS = {
    "SCANJ": "(A),TYPRUN=SCAN",
    "HOLDJ": "(A),CLASS=A,\n//             TYPRUN=hold",
    "JHOLDJ": "(A),TYPRUN=JCLHOLD",
    "COPYJ": "(A),TYPRUN=COPY",
    "RUNJ": "(A),TYPRUN=RUN",
    "PLAINJ": "(A),CLASS=A",
    "QUOTEJ": "(A),'TYPRUN=SCAN'",
}
TEXT = "".join(f"//{n} JOB {card}\n//S1 EXEC PGM=IEFBR14\n" for n, card in JOBS.items())


@pytest.fixture(scope="module")
def forged(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("typrunscan")
    (tmp / "repo" / "jcl").mkdir(parents=True)
    (tmp / "repo" / "jcl" / "T.jcl").write_text(TEXT, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp / "repo", tmp / "scan"))
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    built = slice1.forge_mod.BatchForge({}, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    return {j.job: j for j in built.jobs}


@pytest.mark.parametrize(
    ("job", "value"), [("SCANJ", "SCAN"), ("HOLDJ", "HOLD"), ("JHOLDJ", "JCLHOLD"), ("COPYJ", "COPY")]
)
def test_a_typrun_other_than_run_is_refused_by_name(forged, job, value):
    assert forged[job].steps
    assert all(f"TYPRUN={value}" in (st.job_refused or "") for st in forged[job].steps)


@pytest.mark.parametrize("job", ["RUNJ", "PLAINJ", "QUOTEJ"])
def test_run_none_and_a_quoted_accounting_field_are_forged(forged, job):
    assert not any("TYPRUN" in (st.job_refused or "") for st in forged[job].steps)
