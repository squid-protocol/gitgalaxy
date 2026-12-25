"""S3 batch 2 (#11323): the generation wiring and GDG LIMITs a job case leaves to its JCL (`equivalence_job.read_gdg_wiring`)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import equivalence_job as ej  # noqa: E402

BASE = "AWS.M.T.BKUP"
JCL = """//J1      JOB 'X'
//STEP05  EXEC PGM=IEBGENER
//SYSUT1  DD DISP=SHR,DSN=AWS.M.T.BKUP(0)
//SYSUT2  DD DISP=(NEW,CATLG,DELETE),
//            DSN=AWS.M.T.BKUP(+1),LRECL=80
//STEP06  EXEC PGM=IEBGENER
//SYSUT1  DD DISP=SHR,DSN=AWS.M.T.PLAIN
//SYSUT2  DD DISP=(NEW,CATLG),DSN=AWS.M.T.BKUP(+2)
//STEP07  EXEC PGM=IEBGENER
//SYSUT1  DD DISP=SHR,DSN=AWS.M.T.PLAIN
"""
DEFINE = """//D1 JOB 'X'
//S1 EXEC PGM=IDCAMS
//SYSIN DD *
  DEFINE GENERATIONDATAGROUP (NAME(AWS.M.T.BKUP) -
         LIMIT(7) -
         SCRATCH)
  IF LASTCC=12 THEN SET MAXCC=0
  DEFINE GENERATIONDATAGROUP (NAME(AWS.M.T.OTHER) LIMIT(3))
/*
"""


@pytest.fixture
def corpus(tmp_path):
    (tmp_path / "a.jcl").write_text(JCL, encoding="utf-8")
    (tmp_path / "d.jcl").write_text(DEFINE, encoding="utf-8")
    return tmp_path


def _job(step="STEP05", limit="@corpus/d.jcl", **extra):
    s = {"case": "c", "gdg_jcl": {"deck": "@corpus/a.jcl", "step": step}, **extra}
    return {"gdgs": {BASE: {"limit": limit, "reclen": 80}}, "steps": [s]}


def test_a_step_gets_its_generations_and_the_base_its_limit_from_the_jcl(corpus):
    got = ej.read_gdg_wiring(_job(), corpus)
    assert got["steps"] == [
        {"case": "c", "gdg_in": {"SYSUT1": {"base": BASE, "gen": "0"}}, "gdg_out": {"SYSUT2": BASE}}
    ]
    assert got["gdgs"][BASE] == {"limit": 7, "reclen": 80}


def test_the_hand_stated_form_is_kept_when_it_agrees_and_refused_when_it_does_not(corpus):
    same = _job(gdg_out={"SYSUT2": BASE})
    assert ej.read_gdg_wiring(same, corpus)["steps"][0]["gdg_out"] == {"SYSUT2": BASE}
    with pytest.raises(ej.Unsupported, match="disagrees with the JCL step"):
        ej.read_gdg_wiring(_job(gdg_out={"SYSUT2": "AWS.M.T.OTHER"}), corpus)
    with pytest.raises(ej.Unsupported, match="disagrees with the JCL step"):
        ej.read_gdg_wiring(_job(gdg_in={"SYSUT1": {"base": BASE, "gen": "-1"}}), corpus)


@pytest.mark.parametrize(
    ("step", "why"),
    [
        ("STEP06", "only .*[+]1.* is modelled"),
        ("STEP07", "names no generation data set"),
        ("NOSUCH", "NOSUCH"),
    ],
)
def test_a_jcl_form_the_model_does_not_read_is_refused_by_name(corpus, step, why):
    with pytest.raises(ej.Unsupported, match=why):
        ej.read_gdg_wiring(_job(step=step), corpus)


def test_a_limit_the_deck_does_not_state_once_is_refused(corpus):
    with pytest.raises(ej.Unsupported):
        ej.read_gdg_wiring(_job(limit="@corpus/a.jcl"), corpus)


def test_a_case_without_gdg_jcl_or_corpus_limits_passes_through_unchanged(corpus):
    job = {"gdgs": {BASE: {"limit": 5, "reclen": 80}}, "steps": [{"case": "c", "gdg_out": {"X": BASE}}]}
    assert ej.read_gdg_wiring(job, None) == job


def test_the_jcl_is_needed_when_a_case_asks_for_it():
    with pytest.raises(ej.Unsupported, match="corpus"):
        ej.read_gdg_wiring(_job(), None)


BK, DALY, CAT = "AWS.M2.CARDDEMO.TRANSACT.BKUP", "AWS.M2.CARDDEMO.TRANSACT.DALY", "AWS.M2.CARDDEMO.TCATBALF.BKUP"
# the wiring each committed case stated by hand before it read the JCL: (step index, gdg_in, gdg_out)
COMMITTED = {
    "prtcatbl": [(1, None, {"FILEOUT": CAT}), (2, {"SORTIN": {"base": CAT, "gen": "+1"}}, None)],
    "reprtest": [(1, None, {"FILEOUT": BK})],
    "sorttest": [(0, {"SORTIN": {"base": BK, "gen": "0"}}, {"SORTOUT": DALY})],
}


@pytest.mark.parametrize("name", sorted(COMMITTED))
def test_the_committed_gdg_cases_read_back_the_wiring_they_used_to_state(name):
    clone = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / "aws-mainframe-modernization-carddemo"
    if not clone.is_dir():
        pytest.skip("no CardDemo clone")
    path = TOOLS.parent / "equivalence" / "jobs" / f"carddemo-job-{name}.json"
    job = json.loads(path.read_text(encoding="utf-8"))
    assert all("gdg_in" not in s and "gdg_out" not in s for s in job["steps"]), "the case states nothing by hand"
    got = ej.read_gdg_wiring(ej.read_dd_wiring(job, clone), clone)
    for i, gin, gout in COMMITTED[name]:
        assert got["steps"][i].get("gdg_in") == gin
        assert got["steps"][i].get("gdg_out") == gout
    assert {s["limit"] for s in got["gdgs"].values()} == {5}  # DEFGDGB.jcl LIMIT(5)
