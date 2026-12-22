"""#10497: a job case of IDCAMS steps only (CardDemo's file loads). The class: a program-less job of one or more IDCAMS
steps, its deck taken from every step of the JCL job (one run per step, the catalog carried), its sequential input read
byte for byte from the corpus, the wiring checked against the JCL, and the S2 / progress readers finding its corpus.
The corpus and the JCL here are our own fixtures; the committed cases are checked as data."""

from __future__ import annotations

import json
import os
import re
import sys
import types
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import equivalence_idcams_java as eij
import equivalence_intrdr as intrdr
import equivalence_job as ej_job
import mainframe_corpus
import progress_report
import s2_job_proofs

CASES = sorted((TOOLS.parent / "equivalence" / "jobs").glob("carddemo-job-*.json"))
LOADS = {
    "acctfile",
    "cardfile",
    "custfile",
    "discgrp",
    "tcatbalf",
    "trancatg",
    "tranfile",
    "trantype",
    "xreffile",
    "esdsrrds",
    "defgdgd",
    "intrdrj1",
    "intrdrj2",
}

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


def _leaves_wiring_to_jcl(job):
    return any(
        "cluster" not in d and ("keys" in d or "organization" in d)
        for step in job["steps"]
        for d in step.get("idcams", {}).get("dds", {}).values()
    )


def _run(tmp_path, monkeypatch, job, jcl=JCL, data=ROWS, java=None, members=()):
    corpus = tmp_path / "corpus"
    (corpus / "jcl").mkdir(parents=True)
    (corpus / "data").mkdir()
    (corpus / "jcl" / "LOAD.jcl").write_text(jcl, encoding="latin-1")
    (corpus / "data" / "APP.IN.PS").write_bytes(data)
    for member, text in dict(members).items():
        (corpus / "jcl" / f"{member}.jcl").write_text(text, encoding="latin-1")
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
        ("//S2      EXEC PGM=IDCAMS", "//S2      EXEC PGM=IDCAMS,COND=(4,GT)", "only an unconditional"),
        ("//S2      EXEC", "// IF (S1.RC = 0) THEN\n//S2      EXEC", "IF statement"),
        (
            "//SYSIN    DD *\n   DEFINE AIX",
            "//SYSIN    DD DSN=APP.CTL,DISP=SHR\n//X DD *\n   DEFINE AIX",
            "not in-stream",
        ),
        ("DSN=APP.IN.PS", "DSN=APP.OTHER.PS", "the case feeds it APP.IN.PS"),
        ("DSN=APP.K\n", "DSN=APP.J\n", "the case the cluster APP.K"),
        ("//INDD     DD", "//EXTRA    DD DSN=APP.E\n//INDD     DD", "the case declares"),
        ("//OUTDD    DD", "//         DD DSN=APP.MORE\n//OUTDD    DD", "concatenated DD"),
    ],
)
def test_a_jcl_the_harness_does_not_model_is_refused_by_name(old, new, why, tmp_path, monkeypatch):
    assert old in JCL
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), jcl=JCL.replace(old, new, 1))
    assert rc == 1 and not seen and why in report["steps"][0]["stopped"]


def _gener(sysut2):
    return (
        "//SUB     EXEC PGM=IEBGENER\n//SYSPRINT DD SYSOUT=*\n//SYSIN    DD DUMMY\n"
        f"//SYSUT1   DD DSN=APP.JCL(NEXT),DISP=SHR\n//SYSUT2   DD {sysut2}\n"
    )


@pytest.mark.parametrize(
    ("old", "new", "at"),
    [
        ("//S1      EXEC", _gener("SYSOUT=(A,INTRDR)") + "//S1      EXEC", "SUB DD SYSUT2"),
        ("//S4      EXEC", _gener("SYSOUT=(A,INTRDR),DCB=(LRECL=80,BLKSIZE=80)") + "//S4      EXEC", "SUB DD SYSUT2"),
        ("//S4      EXEC", _gener("SYSOUT=(,INTRDR)") + "//S4      EXEC", "SUB DD SYSUT2"),
        ("//OUTDD    DD DISP=SHR,\n//            DSN=APP.K", "//OUTDD    DD SYSOUT=(A,INTRDR)", "S3 DD OUTDD"),
        ("//SYSPRINT DD SYSOUT=*", "//SYSPRINT DD SYSOUT=(A,\n//            INTRDR)", "S1 DD SYSPRINT"),
        ("//S1      EXEC", "//P       EXEC PGM=IEFBR14\n//R DD SYSOUT=(A,INTRDR)\n//S1      EXEC", "P DD R"),
    ],
)
def test_a_dd_routed_to_the_internal_reader_is_refused_by_name(old, new, at, tmp_path, monkeypatch):
    assert old in JCL
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), jcl=JCL.replace(old, new, 1))
    assert rc == 1 and not seen
    assert f"JCL step {at}: SYSOUT to the internal reader (INTRDR)" in report["steps"][0]["stopped"]


@pytest.mark.parametrize("sysout", ["*", "A", "(A)", "(A,INTRDR2)", "(A,PGMX)"])
def test_a_spool_dd_that_is_not_the_internal_reader_still_runs(sysout, tmp_path, monkeypatch):
    jcl = JCL.replace("//SYSPRINT DD SYSOUT=*", f"//SYSPRINT DD SYSOUT={sysout}", 1)
    rc, report, _ = _run(tmp_path, monkeypatch, _job(), jcl=jcl)
    assert rc == 0, report["steps"][0]


def _sdsf(name="CLOSE", commands=("/F CICSA,'CEMT SET FIL(F1 ) CLO'",), exec_="PGM=SDSF", dds=None):
    dds = (
        ["//ISFOUT   DD SYSOUT=*", "//CMDOUT   DD SYSOUT=*", "//ISFIN    DD *", *commands, "/*"] if dds is None else dds
    )
    return "\n".join([f"//{name:<8}EXEC {exec_}", *dds]) + "\n"


def _with_sdsf(step):
    return JCL.replace("//S1      EXEC", step + "//S1      EXEC", 1)


def test_sdsf_file_state_steps_run_on_neither_side_and_are_reported(tmp_path, monkeypatch):
    verbs = "OP OPE OPEN CL CLO CLOS CLOSE CLOSED ENA ENAB ENABL ENABLE ENABLED DIS DISA DISAB DISABL DISABLE DISABLED"
    commands = [f"/F CICSA,'CEMT SET FIL(F1 ) {v}'" for v in verbs.split()]
    commands += [" /MODIFY CICSA,'CEMT SET FILE(F2) OPEN'", "", "/f cicsa,'cemt set fi(f3) clo'"]
    first, middle, last = _sdsf("FIRST", commands), _sdsf("MIDDLE"), _sdsf("LAST", dds=[
        "//STEPLIB  DD DISP=SHR,DSN=SYS1.ISF", "//ISFIN    DD DATA", "/F CICSA,'CEMT SET FIL(F1) OPE'", "/*"])  # fmt: skip
    jcl = _with_sdsf(first).replace("//S3      EXEC", middle + "//S3      EXEC", 1) + last
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), jcl=jcl)
    step = report["steps"][0]
    assert rc == 0 and report["proven"] is True, step
    assert step["jcl_steps"] == [0, 0, 0, 0] and len(seen[0][3]) == 3
    assert len(step["sdsf_not_issued"]) == len([c for c in commands if c]) + 2
    assert ej_job.jcl_idcams_steps(jcl) == ej_job.jcl_idcams_steps(JCL)


_ISFIN = ["//ISFIN    DD *", "/F CICSA,'CEMT SET FIL(F1) CLO'", "/*"]


@pytest.mark.parametrize(
    ("step", "why"),
    [
        (_sdsf(commands=["/F CICSA,'CEMT SET PROG(P1) NEWCOPY'"]), "not a CEMT SET FILE"),
        (_sdsf(commands=["/F CICSA,'CEMT SET FIL(F1) CLO'", "DA OJOB"]), "SDSF command `DA OJOB`"),
        (_sdsf(commands=["/F CICSA,'CEMT SET FIL(*) CLO'"]), "not a CEMT SET FILE"),
        (_sdsf(exec_="PGM=SDSF,PARM='++24,80'"), "with no other operand"),
        (_sdsf(exec_="PGM=SDSF,COND=(0,NE)"), "with no other operand"),
        (_sdsf(dds=["//OUT      DD DSN=APP.OUT,DISP=SHR", *_ISFIN]), "SDSF DD OUT"),
        (_sdsf(dds=["//ISFOUT   DD DUMMY", *_ISFIN]), "SDSF DD ISFOUT"),
        (_sdsf(dds=["//ISFIN    DD DSN=APP.CMDS,DISP=SHR"]), "SDSF DD ISFIN"),
        (_sdsf(dds=["//ISFOUT   DD SYSOUT=*"]), "one in-stream ISFIN"),
        (_sdsf(dds=[*_ISFIN, *_ISFIN]), "one in-stream ISFIN"),
        (_sdsf(commands=[]), "one in-stream ISFIN"),
    ],
)
def test_an_sdsf_step_the_harness_does_not_model_is_refused_by_name(step, why):
    with pytest.raises(ej_job.Unsupported, match=re.escape(why)):
        ej_job.jcl_idcams_steps(_with_sdsf(step))


def test_a_job_of_sdsf_steps_alone_is_refused():
    with pytest.raises(ej_job.Unsupported, match="needs an IDCAMS step"):
        ej_job.jcl_idcams_steps(_sdsf())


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
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ""))
    for name in sorted(LOADS):
        job = json.loads(loads[name].read_text(encoding="utf-8"))
        clone = corpora / job["corpus"]
        # #11323: a case may leave the JCL's DD-to-dataset wiring to the runner; read it when the clone is here
        wired = ej_job.read_gdg_wiring(ej_job.read_dd_wiring(job, clone), clone) if clone.is_dir() else job
        if clone.is_dir() or not _leaves_wiring_to_jcl(job):
            _check({**wired, "name": loads[name].stem})
        corpus = job["corpus"]
        assert any(c["job"] == name.upper() for c in s2_job_proofs.discover_job_cases() if c["corpus"] == corpus), name
        assert name.upper() in progress_report.job_cases()[corpus], name


def test_a_sequential_dd_two_jcl_steps_only_read_is_accepted(tmp_path, monkeypatch):
    jcl = JCL.replace("//S4      EXEC PGM=IDCAMS\n", "//S4      EXEC PGM=IDCAMS\n//INDD DD DSN=APP.IN.PS\n")
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), jcl=jcl)
    assert rc == 0 and report["proven"] is True, report["steps"][0]
    assert sorted(seen[0][3][-1][1]) == ["INDD"]


def test_a_sequential_dd_one_step_writes_and_another_uses_is_refused(tmp_path, monkeypatch):
    # S4 copies the ESDS, which holds the input twice over, back onto INDD: S3 would not be handed what S4 wrote
    twice = "   REPRO INFILE(INDD) OUTDATASET(APP.E)\n"
    jcl = JCL.replace(
        "   DEFINE AIX (NAME(APP.AIX) RELATE(APP.K) KEYS(4 4) RECORDSIZE(40 40))\n",
        "   DEFINE CLUSTER (NAME(APP.E) NONINDEXED RECORDSIZE(8 8))\n"
        + twice
        + twice
        + "   REPRO INDATASET(APP.E) OUTFILE(INDD)\n",
    ).replace("//S4      EXEC PGM=IDCAMS\n", "//S4      EXEC PGM=IDCAMS\n//INDD DD DSN=APP.IN.PS\n")
    rc, report, seen = _run(tmp_path, monkeypatch, _job(), jcl=jcl)
    assert rc == 1 and not seen and "two JCL steps" in report["steps"][0]["stopped"], report["steps"][0]


def _keyless_jcl(second="NUMBERED"):
    """As ESDSRRDS: a step defines a cluster, the next loads it (its DD is allocated, so it must exist by then)."""
    define = "//D{0}      EXEC PGM=IDCAMS\n//SYSIN DD *\n   DEFINE CLUSTER (NAME(APP.{1}) {2} RECORDSIZE(8 8))\n/*\n"
    load = "//{0}      EXEC PGM=IDCAMS\n//IN DD DSN=APP.IN.PS\n//OUT DD DSN=APP.{1}\n//SYSIN DD *\n"
    load += "   REPRO INFILE(IN) OUTFILE(OUT)\n/*\n"
    return "//LOAD    JOB 'X'\n" + "".join(
        define.format(step, name, how) + load.format(step, name)
        for step, name, how in (("S1", "E", "NONINDEXED"), ("S2", "R", second))
    )


def _keyless_job(**changes):
    dds = {
        "IN": {"reclen": 8},
        "S1.OUT": {"cluster": "APP.E", "reclen": 8, "organization": "ESDS"},
        "S2.OUT": {"cluster": "APP.R", "reclen": 8, "organization": "RRDS"},
    }
    dds["S2.OUT"].update(changes)
    return _job(idcams={"deck": "@corpus/jcl/LOAD.jcl", "dds": dds}, inputs={"IN": "@corpus/data/APP.IN.PS"})


def test_keyless_clusters_under_one_dd_name_in_two_steps(tmp_path, monkeypatch):
    rc, report, seen = _run(tmp_path, monkeypatch, _keyless_job(), jcl=_keyless_jcl())
    step = report["steps"][0]
    assert rc == 0 and report["proven"] is True, step
    assert step["records"] == {"IN": 2, "S1.OUT": 2, "S2.OUT": 2}
    assert [sorted(d) for _, d in seen[0][3]] == [["IN", "OUT"], [], ["IN", "OUT"]]  # each step sees OUT


@pytest.mark.parametrize(
    ("changes", "second", "why"),
    [
        ({}, "NONINDEXED", "ends as a ESDS"),
        ({"organization": "ESDS"}, "NUMBERED", "ends as a RRDS"),
        ({"reclen": 4}, "NUMBERED", "APP.R"),
        ({"cluster": "APP.X"}, "NUMBERED", "the case the cluster APP.X"),
    ],
)
def test_a_keyless_cluster_that_is_not_as_declared_stops_the_case(changes, second, why, tmp_path, monkeypatch):
    rc, report, _ = _run(tmp_path, monkeypatch, _keyless_job(**changes), jcl=_keyless_jcl(second))
    assert rc == 1 and report["proven"] is False and why in report["steps"][0]["stopped"], report["steps"][0]


@pytest.mark.parametrize("changes", [{"organization": "LDS"}, {"keys": [_KEY]}])
def test_the_organization_rules(changes):
    _check(_keyless_job())
    with pytest.raises(ej_job.Unsupported, match="organization is ESDS or RRDS"):
        _check(_keyless_job(**changes))


# ----- DEFGDGD: IDCAMS defines a generation data group, IEBGENER writes its first generation, step by step -----------

GDG_JCL = """//LOAD    JOB 'X'
//S1      EXEC PGM=IDCAMS
//SYSIN    DD *
   DEFINE GENERATIONDATAGROUP (NAME(APP.A.BKUP) LIMIT(5) SCRATCH)
/*
//S2      EXEC PGM=IEBGENER,COND=(0,NE)
//SYSPRINT DD SYSOUT=*
//SYSIN    DD DUMMY
//SYSUT1   DD DISP=SHR,DSN=APP.IN.PS
//SYSUT2   DD DSN=APP.A.BKUP(+1),DISP=(NEW,CATLG),
//            DCB=(LRECL=8,RECFM=FB,BLKSIZE=80),SPACE=(TRK,(1,1),RLSE)
//S3      EXEC PGM=IDCAMS,COND=(0,NE)
//SYSIN    DD *
   DEFINE GDG (NAME(APP.B.BKUP) LIMIT(5))
/*
//
"""


def _gdg_job(sources=None, generations=None):
    spec = {
        "deck": "@corpus/jcl/LOAD.jcl",
        "dds": {},
        "sources": {"APP.IN.PS": {"file": "@corpus/data/APP.IN.PS", "reclen": 8}} if sources is None else sources,
        "generations": {"APP.A.BKUP": {"reclen": 8}} if generations is None else generations,
    }
    return _job(idcams=spec, inputs={})


def test_iebgener_writes_the_first_generation_of_a_base_idcams_defined(tmp_path, monkeypatch):
    _check(_gdg_job())
    rc, report, seen = _run(tmp_path, monkeypatch, _gdg_job(), jcl=GDG_JCL)
    step = report["steps"][0]
    assert rc == 0 and report["proven"] is True, step
    assert step["jcl_steps"] == [0, 0] and step["records"] == {"APP.A.BKUP(+1)": 2}
    assert list(step["gdg_created"]) == ["APP.A.BKUP"] and "S2: APP.A.BKUP" in " ".join(step["utility_steps"])
    assert "APP.B.BKUP" in seen[0][3][0][0]


def test_a_failing_idcams_step_leaves_no_generation(tmp_path, monkeypatch):
    twice = GDG_JCL.replace("APP.B.BKUP", "APP.A.BKUP")
    rc, report, _ = _run(tmp_path, monkeypatch, _gdg_job(), jcl=twice)
    assert rc == 1 and "condition code 12" in report["steps"][0]["stopped"]
    assert "gdg_created" not in report["steps"][0]


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("IEBGENER,COND=(0,NE)", "IEBGENER,COND=EVEN", "only an unconditional"),
        ("IEBGENER,COND=(0,NE)", "IEBGENER,PARM=X", "EXEC PARM"),
        ("APP.A.BKUP(+1)", "APP.A.BKUP(+2)", "must be a new generation"),
        ("APP.A.BKUP(+1)", "APP.B.BKUP(+1)", "no generation data group"),
        ("(NEW,CATLG)", "(NEW,KEEP)", "needs DISP="),
        ("LRECL=8", "LRECL=4", "record length (8)"),
        ("DSN=APP.IN.PS", "DSN=APP.OTHER.PS", "not one of the case's sources"),
        ("DISP=SHR,DSN=APP.IN.PS", "DISP=(OLD,DELETE),DSN=APP.IN.PS", "is deleted by the step"),
        (
            "//S3      EXEC",
            "//S2B     EXEC PGM=IEBGENER\n//SYSPRINT DD SYSOUT=*\n//SYSIN    DD DUMMY\n"
            "//SYSUT1   DD DISP=SHR,DSN=APP.IN.PS\n"
            "//SYSUT2   DD DSN=APP.A.BKUP(+1),DISP=(NEW,CATLG),DCB=(LRECL=8)\n//S3      EXEC",
            "APP.A.BKUP",
        ),
    ],
)
def test_a_generation_step_the_harness_does_not_model_is_refused(old, new, why, tmp_path, monkeypatch):
    assert old in GDG_JCL
    rc, report, _ = _run(tmp_path, monkeypatch, _gdg_job(), jcl=GDG_JCL.replace(old, new, 1))
    assert rc == 1 and report["proven"] is False and why in report["steps"][0]["stopped"], report["steps"][0]


@pytest.mark.parametrize(
    ("job", "data", "why"),
    [
        (_gdg_job(generations={"APP.B.BKUP": {"reclen": 8}}), ROWS, "the case declares"),
        (_gdg_job(generations={"APP.A.BKUP": {"reclen": 4}}), ROWS, "the declared 4 bytes"),
        (_gdg_job(), ROWS[:-1], "not whole records"),
    ],
)
def test_a_generation_case_that_does_not_match_its_jcl_stops(job, data, why, tmp_path, monkeypatch):
    rc, report, _ = _run(tmp_path, monkeypatch, job, jcl=GDG_JCL, data=data)
    assert rc == 1 and report["proven"] is False and why in report["steps"][0]["stopped"], report["steps"][0]


@pytest.mark.parametrize(
    ("job", "why"),
    [
        (_gdg_job(sources={"APP.IN.PS": {"file": "x", "reclen": 8}}), "each source needs"),
        (_gdg_job(sources={"APP.IN.PS": {"file": "@corpus/data/APP.IN.PS"}}), "needs a record length"),
        (_gdg_job(generations={}), "dds"),
    ],
)
def test_the_generation_declarations(job, why):
    with pytest.raises(ej_job.Unsupported, match=why):
        _check(job)


# ---- made-up input (owner ruling 2026-12-08, #10497): an unshipped dataset, only where the ruling covers it ----

COPY_JCL = """//COPY    JOB 'X'
//S1      EXEC PGM=IDCAMS
//IN       DD DSN=APP.GONE.PS,DISP=SHR
//OUT      DD DSN=APP.COPY.PS,DISP=SHR
//SYSIN    DD *
  REPRO IFILE(IN) OFILE(OUT)
/*
"""
RULED = ("c", "LOAD", "APP.GONE.PS")


def _made_job(**step):
    base = {
        "case": "load",
        "idcams": {"deck": "@corpus/jcl/LOAD.jcl", "dds": {"IN": {"reclen": 8}, "OUT": {"reclen": 8, "compare": True}}},
        "made_up": {"IN": {"dsn": "APP.GONE.PS", "file": "made.txt", "why": "not shipped"}},
    }
    return {"name": "j", "kind": "job", "job": "LOAD", "corpus": "c", "steps": [{**base, **step}]}


def _made_file(tmp_path, monkeypatch, content=b"ZZZZ0002\nAAAA0001\nZZZZ0002\n"):
    (tmp_path / "jobs").mkdir()
    (tmp_path / "jobs" / "made.txt").write_bytes(content)
    monkeypatch.setattr(ej_job, "JOBS", tmp_path / "jobs")
    monkeypatch.setattr(ej_job, "MADE_UP_INPUTS", frozenset({RULED}))


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_made_up_records_are_copied_in_order_and_disclosed(newline, tmp_path, monkeypatch):
    rows = ["ZZZZ0002", "AAAA0001", "ZZZZ0002"]
    _made_file(tmp_path, monkeypatch, "".join(r + newline for r in rows).encode("ascii"))
    rc, report, seen = _run(tmp_path, monkeypatch, _made_job(), jcl=COPY_JCL)
    step = report["steps"][0]
    assert rc == 0 and report["proven"] is True, step
    want = [r.encode("cp037") for r in rows]
    assert seen[0][2]["IN"].records == want  # what the Java side is handed, byte for byte
    assert step["records"] == {"IN": 3, "OUT": 3} and "made up" in step["fed"]["IN"]
    info = {"case": "j", "corpus": "c", "declared_jobs": ["LOAD"], "steps": 1}
    info.update(step_cases=["load"], step_jobs=["LOAD"])
    row = s2_job_proofs.result_row(info, report, True, "PROVEN", 1)
    assert row["made_up_inputs"] == step["made_up_input"]
    (made,) = row["made_up_inputs"]
    assert made["dsn"] == "APP.GONE.PS" and made["reclen"] == 8 and made["records"] == 3
    assert "data and the record length are made up" in made["statement"]


def test_a_case_with_no_made_up_input_has_no_such_key_in_its_row(tmp_path, monkeypatch):
    _, report, _ = _run(tmp_path, monkeypatch, _job())
    info = {"case": "j", "corpus": "c", "declared_jobs": ["LOAD"], "steps": 1}
    assert "made_up_inputs" not in s2_job_proofs.result_row(info, report, True, "PROVEN", 1)


_MADE = {"dsn": "APP.GONE.PS", "file": "made.txt", "why": "not shipped"}
_SEQ = {"reclen": 8, "compare": True}


def _dds(**dd_in):
    return {"deck": "@corpus/jcl/LOAD.jcl", "dds": {"IN": {"reclen": 8, **dd_in}, "OUT": _SEQ}}


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"made_up": {"IN": {**_MADE, "dsn": "APP.OTHER.PS"}}}, "not covered by an owner ruling"),
        ({"made_up": {"IN": {**_MADE, "why": " "}}}, "why it is made up"),
        ({"made_up": {"IN": {"dsn": "APP.GONE.PS", "file": "made.txt"}}}, "why it is made up"),
        ({"made_up": {"IN": {**_MADE, "file": "absent.txt"}}}, "no file absent.txt beside"),
        ({"made_up": {"IN": {**_MADE, "file": "@corpus/made.txt"}}}, "beside the job case"),
        ({"made_up": {"IN": {**_MADE, "file": "../jobs/made.txt"}}}, "beside the job case"),
        ({"made_up": {"NOPE": _MADE}}, "must be a sequential DD"),
        ({"made_up": {}}, "made_up is for the DDs"),
        ({"idcams": _dds(cluster="APP.GONE.PS", keys=[_KEY])}, "must be a sequential DD"),
        ({"idcams": _dds(path="APP.PATH")}, "must be a sequential DD"),
        ({"inputs": {"IN": "@corpus/data/APP.GONE.PS"}}, "nothing else feeds"),
        ({"gdg_in": {"IN": {"base": "APP.G", "gen": 0}}}, "nothing else feeds"),
        ({"feeds": {"IN": {"step": "x", "dd": "y"}}}, "nothing else feeds"),
    ],
)
def test_a_made_up_input_outside_its_shape_is_refused(changes, why, tmp_path, monkeypatch):
    _made_file(tmp_path, monkeypatch)
    job = _made_job(**changes)
    with pytest.raises(ej_job.Unsupported, match=why):
        ej_job._check_made_up(job, job["steps"][0])


@pytest.mark.parametrize(("key", "value"), [("corpus", "other"), ("job", "INTRDRJ1")])
def test_made_up_input_is_refused_for_another_corpus_or_job(key, value, tmp_path, monkeypatch):
    _made_file(tmp_path, monkeypatch)
    with pytest.raises(ej_job.Unsupported, match="not covered by an owner ruling"):
        _check({**_made_job(), key: value})


def test_made_up_input_needs_a_corpus_jcl_deck(tmp_path, monkeypatch):
    _made_file(tmp_path, monkeypatch)
    (tmp_path / "jobs" / "own.idc").write_text("  REPRO IFILE(IN) OFILE(OUT)\n", encoding="utf-8")
    job = _made_job(idcams={**_dds(), "deck": "own.idc"})
    with pytest.raises(ej_job.Unsupported, match="made_up is for the DDs"):
        _check(job)


@pytest.mark.parametrize(
    "content", [b"", b"SHORT\n", b"TOO-LONG-1\n", b"AAAA0001\n\nAAAA0002\n", b"AAAA\t001\n", b"AAAA000\xc9\n"]
)
def test_a_made_up_line_that_is_not_one_whole_record_stops_the_case(content, tmp_path, monkeypatch):
    _made_file(tmp_path, monkeypatch, content)
    rc, report, seen = _run(tmp_path, monkeypatch, _made_job(), jcl=COPY_JCL)
    assert rc == 1 and not seen and "8 printable ASCII characters" in report["steps"][0]["stopped"]


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("DSN=APP.GONE.PS", "DSN=APP.REAL.PS", "the made-up input is for APP.GONE.PS"),
        ("//S1      EXEC", "//P EXEC PGM=IEFBR14\n//D DD DSN=APP.GONE.PS,DISP=(NEW,CATLG),LRECL=8\n//S1      EXEC",
         "left by a utility step"),
    ],
)  # fmt: skip
def test_made_up_input_never_replaces_a_dataset_the_jcl_provides(old, new, why, tmp_path, monkeypatch):
    _made_file(tmp_path, monkeypatch)
    rc, report, seen = _run(tmp_path, monkeypatch, _made_job(), jcl=COPY_JCL.replace(old, new, 1))
    assert rc == 1 and not seen and why in report["steps"][0]["stopped"]


def test_the_committed_intrdr_cases_say_what_is_made_up_and_no_other_case_invents_input():
    made = {}
    for path in sorted(ej_job.JOBS.glob("*.json")):
        for step in json.loads(path.read_text(encoding="utf-8")).get("steps", []):
            if "made_up" in step:
                made[path.stem] = step
    assert list(made) == ["carddemo-job-intrdrj1", "carddemo-job-intrdrj2"]
    for name, step in made.items():
        job = json.loads((ej_job.JOBS / f"{name}.json").read_text(encoding="utf-8"))
        assert "data and the record length (80) are made up" in job["notes"]
        reclen = step["idcams"]["dds"]["IN"]["reclen"]
        data = ej_job._made_up_records("IN", step["made_up"]["IN"]["file"], reclen)
        records = [data[i : i + reclen] for i in range(0, len(data), reclen)]
        assert records
        if name.endswith("intrdrj2"):
            assert records != sorted(records) and len(set(records)) < len(records)  # order and duplicates are tested


# ---- the internal reader (#10497): a last IEBGENER step submits the job the next case step runs ----

SUBMIT_JCL = COPY_JCL + _gener("SYSOUT=(A,INTRDR),DCB=(LRECL=80,BLKSIZE=80)")
NEXT_JCL = """//NEXT    JOB 'X'
//S1      EXEC PGM=IDCAMS
//IN       DD DSN=APP.COPY.PS,DISP=SHR
//OUT      DD DSN=APP.LAST.PS,DISP=SHR
//SYSIN    DD *
  REPRO IFILE(IN) OFILE(OUT)
/*
//*
"""
_SUBMITS = {"APP.JCL(NEXT)": "@corpus/jcl/NEXT.jcl"}
_FEED = {"IN": {"step": "load", "dd": "OUT"}}


def _submit_job(first=None, **second):
    nxt = {"case": "next", "job": "NEXT", "idcams": {**_dds(), "deck": "@corpus/jcl/NEXT.jcl"}, "feeds": _FEED}
    job = _made_job(**{"submits": _SUBMITS, **(first or {})})
    job["steps"].append({**nxt, **second})
    return job


def _submit(tmp_path, monkeypatch, job=None, jcl=SUBMIT_JCL, member=NEXT_JCL):
    _made_file(tmp_path, monkeypatch)
    return _run(tmp_path, monkeypatch, job or _submit_job(), jcl=jcl, members={"NEXT": member})


def test_the_submitted_job_runs_next_on_what_the_submitting_job_left(tmp_path, monkeypatch):
    rc, report, seen = _submit(tmp_path, monkeypatch)
    first, second = report["steps"]
    assert rc == 0 and report["proven"] is True, report["steps"]
    sent = first["submitted"]
    assert (sent["step"], sent["dd"], sent["member"], sent["job"]) == ("SUB", "SYSUT2", "APP.JCL(NEXT)", "NEXT")
    assert sent["cards"] == 8 and "no Java side" in sent["java"] and "submitted" not in second
    assert seen[1][2]["IN"].records == seen[0][2]["IN"].records and second["records"] == {"IN": 3, "OUT": 3}


def test_a_failing_submitting_step_submits_nothing(tmp_path, monkeypatch):
    jcl = SUBMIT_JCL.replace("  REPRO IFILE(IN) OFILE(OUT)", "  DELETE NO.SUCH CLUSTER")
    rc, report, _ = _submit(tmp_path, monkeypatch, jcl=jcl)
    assert rc == 1 and "submitted" not in report["steps"][0]


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("SYSOUT=(A,INTRDR),DCB=(LRECL=80,BLKSIZE=80)", "SYSOUT=*", "exactly one internal-reader DD"),
        ("//SYSPRINT DD SYSOUT=*\n", "//SYSPRINT DD SYSOUT=(A,INTRDR)\n", "exactly one internal-reader DD"),
        ("DCB=(LRECL=80,BLKSIZE=80)", "DCB=(LRECL=80,BLKSIZE=80)\n//AFTER EXEC PGM=IEFBR14", "job's last step"),
        ("PGM=IEBGENER", "PGM=ICEGENER", "only EXEC PGM=IEBGENER"),
        ("PGM=IEBGENER", "PGM=IEBGENER,COND=(0,NE)", "only EXEC PGM=IEBGENER"),
        ("//SYSIN    DD DUMMY", "//SYSIN    DD DSN=APP.CTL,DISP=SHR", "SYSIN DUMMY"),
        ("//SYSIN    DD DUMMY", "//SYSIN    DD DUMMY\n//EXTRA    DD DUMMY", "SYSPRINT, SYSIN, SYSUT1 and SYSUT2"),
        ("//SYSIN    DD DUMMY", "//SYSIN    DD DUMMY\n//         DD DUMMY", "concatenated DD"),
        ("APP.JCL(NEXT)", "APP.JCL(OTHER)", "the case submits APP.JCL\\(NEXT\\)"),
        ("(NEXT),DISP=SHR", "(NEXT),DISP=MOD", "the case submits"),
        ("(A,INTRDR)", "(,INTRDR)", "only SYSOUT="),
        ("(A,INTRDR),", "(A,INTRDR),SYMBOLS=*,", "only SYSOUT="),
        ("LRECL=80,", "LRECL=133,", "only SYSOUT="),
        ("BLKSIZE=80", "RECFM=FBA", "only SYSOUT="),
    ],
)
def test_a_submitting_step_outside_the_shape_is_refused(old, new, why):
    assert old in SUBMIT_JCL
    with pytest.raises(intrdr.Unsupported, match=why):
        intrdr.split_submit(SUBMIT_JCL.replace(old, new), "APP.JCL(NEXT)")


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("//*\n", "/*EOF\n", "`/\\*EOF` is not modelled"),
        ("//*\n", "/*PURGE\n", "`/\\*PURGE` is not modelled"),
        ("//*\n", "/*SCAN\n", "`/\\*SCAN` is not modelled"),
        ("//*\n", "//\n//*\n", "null statement"),
        ("//NEXT    JOB", "//ELSE    JOB", "named NEXT"),
        ("//NEXT    JOB 'X'\n", "", "named NEXT"),
        ("//*\n", "//TWO     JOB 'X'\n", "the one JOB statement"),
        ("JOB 'X'", "JOB 'X',TYPRUN=HOLD", "JOB TYPRUN"),
        ("JOB 'X'", "JOB 'X',COND=(0,NE)", "JOB COND"),
        ("//*\n", "//*" + "X" * 80 + "\n", "at most 80"),
        ("//*\n", "//* \xe9\n", "printable ASCII"),
        ("//*\n", "//AGAIN EXEC PGM=IEBGENER\n//SYSUT2 DD SYSOUT=(A,INTRDR)\n", "itself submits"),
    ],
)
def test_a_submitted_member_jes_would_treat_otherwise_is_refused(old, new, why):
    assert old in NEXT_JCL and intrdr.submitted_job(NEXT_JCL.replace("\n", "\r\n"), "NEXT")
    with pytest.raises(intrdr.Unsupported, match=why):
        intrdr.submitted_job(NEXT_JCL.replace(old, new, 1), "NEXT")


@pytest.mark.parametrize(
    ("job", "why"),
    [
        (_submit_job({"submits": {}}), "submits is one"),
        (_submit_job({"submits": {"APP.PS": "@corpus/jcl/NEXT.jcl"}}), "not a library member"),
        (_submit_job({"submits": {"APP.JCL(NEXT)": "@corpus/jcl/OTHER.jcl"}}), "not a library member"),
        (_submit_job({"submits": {"APP.JCL(NEXT)": "NEXT.jcl"}}), "not a library member"),
        (_submit_job(job="ELSE"), "the next step must be job NEXT"),
        (_submit_job(idcams={**_dds(), "deck": "@corpus/jcl/LOAD.jcl"}), "the next step must be job NEXT"),
        ({**_submit_job(), "steps": _submit_job()["steps"][:1]}, "the next step must be job NEXT"),
        (
            {**_submit_job(), "steps": [*_submit_job()["steps"], {**_submit_job()["steps"][1], "case": "back", "job": "LOAD"}]},
            "end the job it came from",
        ),
    ],
)  # fmt: skip
def test_the_step_after_a_submit_is_the_submitted_job(job, why):
    with pytest.raises(intrdr.Unsupported, match=why):
        intrdr.check_submits(job["steps"], ej_job.gdg.job_names(job), 0, ej_job.CORPUS_PREFIX)


@pytest.mark.parametrize(
    ("changes", "old", "new"),
    [
        ({"feeds": {}}, "", ""),  # the same dataset, not fed
        ({}, "DSN=APP.COPY.PS", "DSN=APP.ELSE.PS"),  # fed, but the JCL names another dataset
    ],
)
def test_across_a_submit_only_the_same_dataset_carries_records(changes, old, new, tmp_path, monkeypatch):
    member = NEXT_JCL.replace(old, new) if old else NEXT_JCL
    rc, report, seen = _submit(tmp_path, monkeypatch, _submit_job(**changes), member=member)
    assert rc == 1 and len(seen) == 1 and "the feed must say exactly that" in report["steps"][1]["stopped"]


def test_a_submit_the_case_does_not_declare_is_still_refused(tmp_path, monkeypatch):
    rc, report, seen = _submit(tmp_path, monkeypatch, _made_job())
    assert rc == 1 and not seen and "internal reader (INTRDR) submits a job" in report["steps"][0]["stopped"]


def test_the_committed_intrdrj1_case_submits_the_job_its_next_step_runs():
    job = json.loads((ej_job.JOBS / "carddemo-job-intrdrj1.json").read_text(encoding="utf-8"))
    _check(job)
    assert job["steps"][0]["submits"] == {"AWS.M2.CARDDEMO.JCL(INTRDRJ2)": "@corpus/app/jcl/INTRDRJ2.JCL"}
    assert ej_job.gdg.job_names(job) == ["INTRDRJ1", "INTRDRJ2"]


def _corpus(tmp_path, jcl=JCL, extra=()):
    corpus = tmp_path / "corpus"
    (corpus / "jcl").mkdir(parents=True)
    (corpus / "data").mkdir()
    (corpus / "jcl" / "LOAD.jcl").write_text(jcl, encoding="latin-1")
    (corpus / "data" / "APP.IN.PS").write_bytes(ROWS)
    for rel in extra:
        (corpus / rel).parent.mkdir(parents=True, exist_ok=True)
        (corpus / rel).write_bytes(ROWS)
    return corpus


def _bare():
    """The case of `_job()` with the JCL's wiring left out: no cluster name, no input file."""
    job = _job()
    step = job["steps"][0]
    del step["inputs"], step["idcams"]["dds"]["OUTDD"]["cluster"]
    return job


def test_the_dd_to_dataset_wiring_is_read_from_the_jcl_when_the_case_leaves_it_out(tmp_path):
    read = ej_job.read_dd_wiring(_bare(), _corpus(tmp_path))
    assert read == _job()
    _check(read)


def test_a_case_that_leaves_the_wiring_out_still_passes_the_run(tmp_path, monkeypatch):
    rc, report, _ = _run(tmp_path, monkeypatch, _bare())
    assert rc == 0 and report["proven"] is True and report["steps"][0]["records"] == {"INDD": 2, "OUTDD": 2}


def test_a_dd_the_case_wires_itself_is_kept_and_still_checked_against_the_jcl(tmp_path, monkeypatch):
    job = _bare()
    job["steps"][0]["idcams"]["dds"]["OUTDD"]["cluster"] = "APP.J"
    assert (
        ej_job.read_dd_wiring(job, _corpus(tmp_path / "r"))["steps"][0]["idcams"]["dds"]["OUTDD"]["cluster"] == "APP.J"
    )
    rc, report, seen = _run(tmp_path, monkeypatch, job)
    assert rc == 1 and not seen and "the case the cluster APP.J" in report["steps"][0]["stopped"]


def test_two_corpus_files_of_one_data_set_name_are_refused_by_name(tmp_path):
    corpus = _corpus(tmp_path, extra=["other/APP.IN.PS"])
    with pytest.raises(ej_job.Unsupported, match="ships 2 files of that name"):
        ej_job.read_dd_wiring(_bare(), corpus)


def test_a_cluster_dd_the_jcl_does_not_allocate_is_refused_by_name(tmp_path):
    job = _bare()
    job["steps"][0]["idcams"]["dds"]["GONE"] = {"reclen": 8, "keys": [_KEY]}
    with pytest.raises(ej_job.Unsupported, match="DD GONE names no data set in the JCL"):
        ej_job.read_dd_wiring(job, _corpus(tmp_path))


def test_a_jcl_form_the_reader_does_not_model_is_refused_by_name_when_reading_the_wiring(tmp_path):
    jcl = JCL.replace("//S2      EXEC", "// IF (S1.RC = 0) THEN\n//S2      EXEC", 1)
    with pytest.raises(ej_job.Unsupported, match="IF statement"):
        ej_job.read_dd_wiring(_bare(), _corpus(tmp_path, jcl=jcl))


def test_a_data_set_a_leading_utility_step_leaves_is_not_bound_to_the_shipped_file(tmp_path):
    """DUSRSECJ: IEBGENER writes the sequential data set that REPRO reads, and the corpus also ships a file of that
    name. The job's own step is the source, so the reader binds no `inputs` (a bound file would be a second input)."""
    gen = (
        "//GEN     EXEC PGM=IEBGENER\n//SYSUT1   DD *\n0001aaaa\n/*\n"
        "//SYSUT2   DD DSN=APP.IN.PS,DISP=(NEW,CATLG,DELETE),\n"
        "//            DCB=(LRECL=80,RECFM=FB,DSORG=PS,BLKSIZE=0)\n"
        "//SYSPRINT DD SYSOUT=*\n//SYSIN    DD DUMMY\n"
    )
    jcl = JCL.replace("//S1      EXEC", gen + "//S1      EXEC", 1)
    step = ej_job.read_dd_wiring(_bare(), _corpus(tmp_path, jcl=jcl))["steps"][0]
    assert "inputs" not in step
    assert step["idcams"]["dds"]["OUTDD"]["cluster"] == "APP.K"


# ----- #11322: GenApp's GENAVSAM (install tokens, text-mode inputs, COND forms that bypass nothing on code 0) --------


@pytest.mark.parametrize(
    ("operands", "earlier", "runs"),
    [
        ("PGM=IDCAMS", [], True),
        ("PGM=IDCAMS,COND=(0,NE)", [], True),
        ("PGM=IDCAMS,COND=(4,LT)", ["A"], True),
        ("PGM=IDCAMS,COND=(4,LT,A)", ["A"], True),
        ("PGM=IDCAMS,COND=(4,LT,B)", ["A"], False),
        ("PGM=IDCAMS,COND=(4,GT,A)", ["A"], False),
        ("PGM=IDCAMS,COND=EVEN", [], False),
    ],
)
def test_only_conditions_that_bypass_nothing_on_code_zero_are_taken(operands, earlier, runs):
    assert ej_job._cond_ok(operands, earlier) is runs


def test_tokens_are_replaced_and_an_absent_one_is_refused(tmp_path):
    jcl = tmp_path / "deck.jcl"
    jcl.write_text(" DELETE <HLQ>.A\n", encoding="utf-8")
    spec = {"deck": "@corpus/deck.jcl", "tokens": {"<HLQ>": "USERID"}}
    assert ej_job.deck_text(spec, jcl) == " DELETE USERID.A\n"
    with pytest.raises(ej_job.Unsupported, match="no token <NOPE>"):
        ej_job.deck_text({**spec, "tokens": {"<NOPE>": "X"}}, jcl)


def test_a_text_input_is_one_cp037_record_per_line_never_padded_or_cut(tmp_path):
    src = tmp_path / "data.txt"
    src.write_bytes(b"AB\r\nCD\r\n")
    assert ej_job._line_records("IN", src, 2) == "ABCD".encode("cp037")
    for bad in (b"AB\nC\n", b"ABC\n", b"A\t\n", b""):
        src.write_bytes(bad)
        with pytest.raises(ej_job.Unsupported, match="printable ASCII"):
            ej_job._line_records("IN", src, 2)


def test_the_genavsam_case_reads_the_estate_jcl_and_data():
    job = json.loads((TOOLS.parent / "equivalence" / "jobs" / "genapp-job-genavsam.json").read_text(encoding="utf-8"))
    clone = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / job["corpus"]
    if not clone.is_dir():
        pytest.skip(f"no {job['corpus']} clone")
    step = job["steps"][0]
    spec = step["idcams"]
    text = ej_job.deck_text(spec, clone / spec["deck"].removeprefix("@corpus/"))
    assert "<" not in "".join(deck for deck, _ in ej_job.jcl_idcams_steps(text))
    for dd, rel in step["inputs"].items():
        assert ej_job._line_records(dd, clone / rel.removeprefix("@corpus/"), spec["dds"][dd]["reclen"])
    wired = ej_job.read_dd_wiring(job, clone)
    _check(wired)
    assert wired["steps"][0]["idcams"]["dds"]["CUSTDATA.DDOUT"]["cluster"].startswith("USERID.")
