"""#10497: a job case of IDCAMS steps only (CardDemo's file loads). The class: a program-less job of one or more IDCAMS
steps, its deck taken from every step of the JCL job (one run per step, the catalog carried), its sequential input read
byte for byte from the corpus, the wiring checked against the JCL, and the S2 / progress readers finding its corpus.
The corpus and the JCL here are our own fixtures; the committed cases are checked as data."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import equivalence_idcams_java as eij
import equivalence_job as ej_job
import mainframe_corpus
import progress_report
import s2_job_proofs

CASES = sorted((TOOLS.parent / "equivalence" / "jobs").glob("carddemo-job-*.json"))
LOADS = {"acctfile", "discgrp", "tcatbalf", "trancatg", "trantype", "xreffile"}

JCL = """//LOAD    JOB 'X'
//S1      EXEC PGM=IDCAMS
//SYSPRINT DD SYSOUT=*
//SYSIN    DD *
   DELETE APP.K CLUSTER
   SET MAXCC = 0
/*
//S2      EXEC PGM=IDCAMS
//SYSIN    DD *
   DEFINE CLUSTER (NAME(APP.K) INDEXED KEYS(4 0) RECORDSIZE(8 8))
/*
//S3      EXEC PGM=IDCAMS
//INDD     DD DISP=SHR,DSN=APP.IN.PS
//OUTDD    DD DISP=SHR,
//            DSN=APP.K
//SYSIN    DD *
   REPRO INFILE(INDD) OUTFILE(OUTDD)
/*
//S4      EXEC PGM=IDCAMS
//SYSIN    DD *
   DEFINE AIX (NAME(APP.AIX) RELATE(APP.K) KEYS(4 4) RECORDSIZE(40 40))
/*
"""
ROWS = b"0001aaaa0002bbbb"


def _job(**step):
    base = {
        "case": "load",
        "idcams": {
            "deck": "@corpus/jcl/LOAD.jcl",
            "dds": {"INDD": {"reclen": 8}, "OUTDD": {"cluster": "APP.K", "reclen": 8, "keys": [_KEY]}},
        },
        "inputs": {"INDD": "@corpus/data/APP.IN.PS"},
    }
    return {"name": "j", "kind": "job", "job": "LOAD", "corpus": "c", "steps": [{**base, **step}]}


_KEY = {"offset": 0, "length": 4}


def _check(job):
    ej_job.check_job(job, ej_job.load_steps(job, lambda _: pytest.fail("no step case to load")))


def _run(tmp_path, monkeypatch, job, jcl=JCL, data=ROWS, java=None):
    corpus = tmp_path / "corpus"
    (corpus / "jcl").mkdir(parents=True)
    (corpus / "data").mkdir()
    (corpus / "jcl" / "LOAD.jcl").write_text(jcl, encoding="latin-1")
    (corpus / "data" / "APP.IN.PS").write_bytes(data)
    seen = []
    monkeypatch.setattr(mainframe_corpus, "select", lambda names: [{"name": names[0]}])
    monkeypatch.setattr(mainframe_corpus, "require_clone", lambda _: corpus)
    monkeypatch.setattr(
        ej_job, "_compare_java", lambda *a: seen.append(a) or java or {"equal": True, "lines": 1, "differs": []}
    )
    api = types.SimpleNamespace(
        build_image=lambda: None, load_case=lambda _: pytest.fail("a program-less job loads no step case")
    )
    rc = ej_job.run_case(api, job, tmp_path / "w")
    report = json.loads((tmp_path / "w" / "report.json").read_text(encoding="utf-8"))
    return rc, report, seen


def test_every_jcl_step_runs_on_the_catalog_the_step_before_left(tmp_path, monkeypatch):
    rc, report, seen = _run(tmp_path, monkeypatch, _job())
    step = report["steps"][0]
    assert rc == 0 and report["proven"] is True, step
    assert step["jcl_steps"] == [0, 0, 0, 0] and step["records"] == {"INDD": 2, "OUTDD": 2}
    first_deck, _, first_dds, later = seen[0]
    assert "DELETE" in first_deck and first_dds == {} and [sorted(d) for _, d in later] == [[], ["INDD", "OUTDD"], []]


def test_a_failing_jcl_step_stops_the_case(tmp_path, monkeypatch):
    bad = JCL.replace("   SET MAXCC = 0\n", "").replace("DELETE APP.K CLUSTER", "DELETE NO.SUCH CLUSTER")
    rc, report, _ = _run(tmp_path, monkeypatch, _job(), jcl=bad)
    assert rc == 1 and report["proven"] is False and "condition code" in report["steps"][0]["stopped"]


def test_a_java_difference_stops_the_case(tmp_path, monkeypatch):
    differs = {"equal": False, "lines": 1, "differs": [("RC 0 0 0", "RC 8 8 8")]}
    rc, report, _ = _run(tmp_path, monkeypatch, _job(), java=differs)
    assert rc == 1 and "differs from the model" in report["steps"][0]["stopped"]


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("//S2      EXEC PGM=IDCAMS", "//S2      EXEC PGM=IEBGENER", "only an unconditional EXEC PGM=IDCAMS"),
        ("//S2      EXEC PGM=IDCAMS", "//S2      EXEC PGM=IDCAMS,COND=(0,NE)", "only an unconditional"),
        ("//S2      EXEC", "// IF (S1.RC = 0) THEN\n//S2      EXEC", "IF statement"),
        (
            "//SYSIN    DD *\n   DEFINE AIX",
            "//SYSIN    DD DSN=APP.CTL,DISP=SHR\n//X DD *\n   DEFINE AIX",
            "not in-stream",
        ),
        ("DSN=APP.IN.PS", "DSN=APP.OTHER.PS", "the case feeds it APP.IN.PS"),
        ("DSN=APP.K\n", "DSN=APP.J\n", "the case the cluster APP.K"),
        ("//INDD     DD", "//EXTRA    DD DSN=APP.E\n//INDD     DD", "the case declares"),
        ("//S4      EXEC PGM=IDCAMS\n", "//S4      EXEC PGM=IDCAMS\n//INDD DD DSN=APP.IN.PS\n", "two JCL steps"),
        ("//OUTDD    DD", "//         DD DSN=APP.MORE\n//OUTDD    DD", "concatenated DD"),
    ],
)
def test_a_jcl_the_harness_does_not_model_is_refused_by_name(old, new, why, tmp_path, monkeypatch):
    assert old in JCL
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), jcl=JCL.replace(old, new, 1))
    assert rc == 1 and not seen and why in report["steps"][0]["stopped"]


def test_a_partial_record_in_the_corpus_input_is_refused(tmp_path, monkeypatch):
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), data=ROWS + b"x")
    assert rc == 1 and not seen and report["proven"] is False


def test_the_job_shape_rules():
    _check(_job())
    with pytest.raises(ej_job.Unsupported, match="corpus"):
        _check({k: v for k, v in _job().items() if k != "corpus"})
    for inputs, why in (({"OUTDD": "@corpus/data/APP.K"}, "inputs"), ({"INDD": "local.txt"}, "inputs")):
        with pytest.raises(ej_job.Unsupported, match=why):
            _check(_job(inputs=inputs))


def test_the_java_spec_of_a_later_step_drops_the_earlier_steps_dds():
    seq = eij.M.Sequential(4, [b"abcd"])
    spec = eij._spec({}, {"IN": seq}, Path("d1"), [(Path("d2"), {}), (Path("d3"), {"IN": seq})])
    assert spec.splitlines() == ["RESET", "SEQ IN 4 " + spec.splitlines()[1].split(" ", 3)[3], "STEP d1",
                                 "DUMMY IN", "STEP d2", spec.splitlines()[1], "STEP d3"]  # fmt: skip


@pytest.mark.skipif(eij.jdk_bin() is None, reason="needs a JDK 17")
def test_the_java_runtime_agrees_with_the_model_across_steps():
    steps = ej_job.jcl_idcams_steps(JCL)
    rows = eij.M.Sequential(8, [ROWS[:8], ROWS[8:]])
    later = [(deck, {"INDD": rows, "OUTDD": eij.M.Vsam("APP.K")} if dsns else {}) for deck, dsns in steps[1:]]
    got = eij.compare(steps[0][0], {}, {}, later)
    assert got is not None and got["equal"], got


def test_the_committed_file_loads_are_job_cases_both_readers_find():
    loads = {p.stem.removeprefix("carddemo-job-"): p for p in CASES}
    assert LOADS <= set(loads)
    for name in sorted(LOADS):
        job = json.loads(loads[name].read_text(encoding="utf-8"))
        _check({**job, "name": loads[name].stem})
        corpus = job["corpus"]
        assert any(c["job"] == name.upper() for c in s2_job_proofs.discover_job_cases() if c["corpus"] == corpus), name
        assert name.upper() in progress_report.job_cases()[corpus], name
