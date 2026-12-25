"""S3 batch 3 (#11323): the COND a job case leaves to its JCL (`equivalence_job.read_cond_wiring`)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import equivalence_job as ej  # noqa: E402

JCL = """//J1      JOB 'X'
//STEP010 EXEC PGM=SORT
//STEP020 EXEC PGM=IDCAMS,COND=(0,NE)
//STEP030 EXEC PGM=IEFBR14,
//            COND=(0,NE)
//STEP040 EXEC PGM=PROG,COND=(0,NE)
"""


def _clone() -> Path | None:
    clone = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / "aws-mainframe-modernization-carddemo"
    return clone if clone.is_dir() else None


def _job(step="STEP010", deck="@corpus/a.jcl"):
    stops = {"step": "s", "reason": "ICE043A", "cond_jcl": {"deck": deck, "step": step}}
    return {"ibm_stops": stops, "steps": [{"case": "s"}, {"case": "t"}]}


@pytest.fixture
def corpus(tmp_path):
    (tmp_path / "a.jcl").write_text(JCL, encoding="utf-8")
    return tmp_path


def test_every_step_after_the_stop_must_carry_cond_zero_ne(corpus):
    assert ej.jcl_cond_after(JCL, "STEP010") == ["STEP020", "STEP030", "STEP040"]
    got = ej.read_cond_wiring(_job(), corpus)
    assert got["ibm_stops"] == {"step": "s", "reason": "ICE043A"}  # read, so no longer a stated key
    assert got["ibm_bypasses"] == ["STEP020", "STEP030", "STEP040"]


@pytest.mark.parametrize(
    ("jcl", "why"),
    [
        ("//A EXEC PGM=X\n//B EXEC PGM=Y,COND=(4,LT)\n", r"COND is \(4,LT\)"),
        ("//A EXEC PGM=X\n//B EXEC PGM=Y\n", "COND is absent"),
        ("//A EXEC PGM=X\n//B EXEC PGM=Y,COND=(0,NE,A)\n", r"COND is \(0,NE,A\)"),
        ("//A EXEC PGM=X\n// IF RC = 0 THEN\n//B EXEC PGM=Y\n// ENDIF\n", "IF statement"),
        ("//A EXEC PGM=X\n", "no later step"),
    ],
)
def test_a_cond_or_if_form_the_model_does_not_read_is_refused_by_name(corpus, jcl, why):
    (corpus / "a.jcl").write_text(jcl, encoding="utf-8")
    with pytest.raises(ej.Unsupported, match=why):
        ej.read_cond_wiring(_job("A"), corpus)


def test_a_missing_step_deck_or_corpus_is_refused(corpus):
    with pytest.raises(ej.Unsupported, match="no step NOPE"):
        ej.read_cond_wiring(_job("NOPE"), corpus)
    with pytest.raises(ej.Unsupported, match="no corpus JCL"):
        ej.read_cond_wiring(_job(deck="@corpus/none.jcl"), corpus)
    with pytest.raises(ej.Unsupported, match="cond_jcl is"):
        ej.read_cond_wiring(_job(), None)


def test_a_case_without_cond_jcl_passes_through_unchanged(corpus):
    job = {"ibm_stops": {"step": "s", "reason": "ICE043A"}, "steps": []}
    assert ej.read_cond_wiring(job, corpus) is job
    assert ej.read_cond_wiring({"steps": []}, None) == {"steps": []}


def test_the_creastmt_case_reads_its_cond_from_the_corpus_jcl():
    clone = _clone()
    if clone is None:
        pytest.skip("no CardDemo clone")
    path = TOOLS.parent / "equivalence" / "jobs" / "carddemo-job-creastmt.json"
    job = json.loads(path.read_text(encoding="utf-8"))
    ref = job["ibm_stops"]["cond_jcl"]
    text = (clone / ref["deck"][len(ej.CORPUS_PREFIX) :]).read_text(encoding="latin-1")
    assert ej.jcl_cond_after(text, ref["step"]) == ["STEP020", "STEP030", "STEP040"]
    assert "cond_jcl" not in ej.read_cond_wiring(job, clone)["ibm_stops"]


@pytest.mark.parametrize(
    ("deck", "step", "why"),
    [
        ("app/jcl/TRANBKP.jcl", "STEP05", r"COND is \(4,LT\)"),  # CardDemo's one other COND form
        ("samples/proc/BLDCIDB2.prc", "X", "PROC statement"),  # the only JCL-level IF / PROC in the clone
    ],
)
def test_the_corpus_jcl_forms_the_reader_does_not_take_are_named(deck, step, why):
    clone = _clone()
    if clone is None:
        pytest.skip("no CardDemo clone")
    with pytest.raises(ej.Unsupported, match=why):
        ej.jcl_cond_after((clone / deck).read_text(encoding="latin-1"), step)
