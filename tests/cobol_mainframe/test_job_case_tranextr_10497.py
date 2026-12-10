"""#10497: the `dsntiaul` job step (CardDemo TRANEXTR): a whole JCL job with a DSNTIAUL unload under IKJEFT01.

No Db2 and no corpus here: a JCL of the same shape, with names of our own, and a stub in place of the SELECT."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_dsntiaul as unload  # noqa: E402
import equivalence_job  # noqa: E402
import s2_job_proofs  # noqa: E402

JOB = ROOT / "tests/equivalence/jobs/carddemo-job-tranextr.json"

JCL = """//MYJOB JOB 'UNLOAD',NOTIFY=&SYSUID
//   SET HLQ=AB.CD
//STEP10 EXEC PGM=IEBGENER
//SYSPRINT DD SYSOUT=*
//SYSIN    DD DUMMY
//SYSUT1   DD DISP=SHR,DSN=&HLQ..ONE
//SYSUT2   DD DSN=&HLQ..ONE.BKUP(+1),DISP=(NEW,CATLG),
//            DCB=(LRECL=4,RECFM=FB)
//STEP20 EXEC PGM=IEFBR14,COND=(0,NE)
//DD01     DD DSN=&HLQ..ONE,DISP=(MOD,DELETE,DELETE)
//STEP30 EXEC PGM=IKJEFT01,COND=(4,LT)
//STEPLIB  DD DISP=SHR,DSN=X.LOAD
//         DD DISP=SHR,DSN=X.MORE
//SYSTSPRT DD SYSOUT=*
//SYSPUNCH DD DUMMY
//SYSREC00 DD DISP=(NEW,CATLG,DELETE),DSN=&HLQ..ONE
//SYSIN    DD *
 SELECT C FROM T ORDER BY C;
/*
//SYSTSIN  DD *
 DSN SYSTEM(DB2X)
 RUN PROGRAM(DSNTIAUL) -
     PLAN(DSNTIAUL) -
     PARMS('SQL')
/*
"""
OLD = b"\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8"
NEW = "aaaabbbb".encode("cp037")


def _query(_stmt):
    return [unload.dsntiaul.Column("CHAR", 4, False)], [["aaaa"], ["bbbb"]]


def _run(jcl=JCL, sources=None):
    return unload.run_deck(unload.deck(jcl, "MYJOB"), sources or {"AB.CD.ONE": (4, OLD)}, _query)


def test_every_step_runs_in_order_and_the_unload_replaces_the_backed_up_file():
    data, ran, calls = _run()
    assert data == {"AB.CD.ONE.BKUP.G0001V00": (4, OLD), "AB.CD.ONE": (4, NEW)}
    assert [line.split(":")[0] for line in ran] == ["STEP10", "STEP10", "STEP20", "STEP30"]
    assert [(c["step"], c["parms"], c["dds"]) for c in calls] == [
        ("STEP30", "SQL", {"SYSREC00": False, "SYSPUNCH": True})
    ]
    assert calls[0]["written"]["SYSREC00"].records == [NEW[:4], NEW[4:]]


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("COND=(4,LT)", "COND=(8,LT)", "COND"),
        ("COND=(4,LT)", "PARM=X", "PARM"),
        ("PGM=IEFBR14", "PGM=SORT", "only IEBGENER"),
        ("PGM=IKJEFT01", "PGM=IEFBR14", "no IKJEFT01"),
        ("&HLQ..ONE.BKUP", "&NOPE..ONE.BKUP", "no // SET"),
        ("DSN=&HLQ..ONE\n", "DSN=&&WORK\n", "temporary"),
        ("//MYJOB JOB", "//OTHER JOB", "JOB is"),
        ("//   SET HLQ=AB.CD", "//   SET HLQ=AB.CD\n//     IF RC = 0 THEN", "IF statement"),
        ("//SYSPRINT DD SYSOUT=*", "//SYSPRINT DD SYSOUT=*\n//         DD DUMMY", "concatenated"),
        ("//SYSPUNCH DD DUMMY", "//SYSPUNCH DD DUMMY\n//OTHER    DD DUMMY", "DD OTHER"),
        ("//SYSTSPRT DD SYSOUT=*", "//SYSTSPRT DD DUMMY", "must be SYSOUT"),
        ("//SYSTSIN  DD *", "//SYSTSIN  DD DUMMY\n//SYSIN2   DD *", "DD SYSIN2"),
        ("DISP=(NEW,CATLG,DELETE),DSN=&HLQ..ONE", "DISP=SHR,DSN=&HLQ..ONE", "."),
        ("DSN=&HLQ..ONE\n//SYSIN", "DSN=&HLQ..ONE,DCB=LRECL=5\n//SYSIN", "LRECL=5"),
        ("PARMS('SQL')", "PARMS('OTHER')", "."),
        ("//STEPLIB  DD", "//EXTRA    DD DISP=SHR,DSN=X.E\n//STEPLIB  DD", "EXTRA"),
    ],
)
def test_anything_the_step_does_not_model_is_refused(old, new, why):
    assert old in JCL
    with pytest.raises((unload.Unsupported, unload.Refused), match=why):
        _run(JCL.replace(old, new, 1))


def test_a_source_the_jcl_never_names_is_refused():
    with pytest.raises(unload.Unsupported, match="AB.CD.TWO"):
        _run(sources={"AB.CD.ONE": (4, OLD), "AB.CD.TWO": (4, OLD)})


def test_the_committed_job_passes_the_job_rules():
    job = json.loads(JOB.read_text())
    cases = equivalence_job.load_steps(job, lambda name: pytest.fail(f"no case.json is read for {name}"))
    assert job["job"] == "TRANEXTR"
    assert cases["tranextr"]["program"] == "DSNTIAUL"
    equivalence_job.check_job(job, cases)


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda j: j.pop("job"), "at least|needs 'job'"),
        (lambda j: j.pop("corpus"), "corpus"),
        (lambda j: j["steps"].append({**j["steps"][0], "case": "b"}), "only step"),
        (lambda j: j["steps"][0].update(feeds={}), "only step"),
        (lambda j: j["steps"][0]["dsntiaul"].pop("sources"), "exactly"),
        (lambda j: j["steps"][0]["dsntiaul"]["db2"].pop("seed"), "exactly"),
        (lambda j: j["steps"][0]["dsntiaul"].update(jcl="a.jcl"), "@corpus"),
        (lambda j: j["steps"][0]["dsntiaul"]["sources"].update(A={"file": "a", "reclen": 1}), "@corpus"),
    ],
)
def test_a_job_case_of_another_shape_is_refused(change, why):
    job = json.loads(JOB.read_text())
    change(job)
    with pytest.raises(unload.Unsupported, match=why):
        equivalence_job.check_job(job, equivalence_job.load_steps(job, lambda _name: {}))


def test_describe_output_gives_the_columns_and_an_odd_type_code_is_nullable():
    described = """
 Column Information

 Number of columns: 2

 SQL type              Type length  Column name                     Name length
 --------------------  -----------  ------------------------------  -----------
 452   CHARACTER                60  1                                         1
 449   VARCHAR                   8  B                                         1
"""
    assert unload.columns(described) == [
        unload.dsntiaul.Column("CHAR", 60, False),
        unload.dsntiaul.Column("VARCHAR", 8, True),
    ]
    with pytest.raises(unload.Unsupported, match="DESCRIBE"):
        unload.columns(described.replace("columns: 2", "columns: 3"))


@pytest.mark.parametrize("exported", ["SQL3105N  The Export utility has finished", "SQL0204N  undefined name"])
def test_the_select_is_read_from_a_delimited_export(monkeypatch, exported):
    described = " Number of columns: 1\n 452   CHARACTER   4  C   1\n"
    monkeypatch.setattr(unload.db2, "_clp", lambda script, check=True: (0, described if "DESC" in script else exported))
    done = type("Done", (), {"stdout": b'"a,b "\n"cccc"\n'})
    monkeypatch.setattr(unload.subprocess, "run", lambda *_a, **_k: done)
    if "SQL3105N" not in exported:
        with pytest.raises(unload.Unsupported, match="SQL0204N"):
            unload.db2_query("SELECT C FROM T")
        return
    assert unload.db2_query("SELECT C FROM T")[1] == [["a,b "], ["cccc"]]


@pytest.fixture
def estate(tmp_path, monkeypatch):
    """A corpus of our own, and the case that names it, with no Db2 behind it."""
    for name, held in {"job.jcl": JCL.encode(), "one.ps": OLD, "seed.sql": b"-- none\n"}.items():
        (tmp_path / name).write_bytes(held)
    for fn in ("hold_lock", "create", "reset"):
        monkeypatch.setattr(unload.db2, fn, lambda *_a: None)
    monkeypatch.setattr(unload, "db2_query", _query)
    step = {
        "case": "u",
        "dsntiaul": {
            "jcl": "@corpus/job.jcl",
            "db2": {"ddl": [], "seed": ["seed.sql"], "tables": []},
            "sources": {"AB.CD.ONE": {"file": "@corpus/one.ps", "reclen": 4}},
        },
    }

    def run(cobol_only=False):
        report, outputs = {"steps": []}, {}
        ok = unload.run({"job": "MYJOB"}, step, outputs, report, tmp_path, tmp_path / "work", cobol_only)
        return ok, report["steps"][0], outputs

    return run, step


def _java(records, lrecl=4):
    return lambda _work, _case: lambda _call: {"SYSREC00": (lrecl, records)}


@pytest.mark.parametrize(
    ("records", "lrecl", "ok", "equal"),
    [(NEW, 4, True, 2), (NEW[:-1] + b"\x00", 4, False, 1), (NEW[:4], 4, False, 1), (NEW, 8, False, 0)],
)
def test_the_java_step_must_write_the_same_records(estate, monkeypatch, records, lrecl, ok, equal):
    run, _ = estate
    monkeypatch.setattr(unload, "java_runner", _java(records, lrecl))
    got, entry, outputs = run()
    assert (got, entry["ok"]) == (ok, ok)
    assert entry["outputs"]["STEP30.SYSREC00"]["equal"] == equal
    assert outputs["u"] == {"AB.CD.ONE": NEW, "AB.CD.ONE.BKUP.G0001V00": OLD}
    assert "model_only" not in entry
    assert entry["assumed"] == [unload.ASSUMED]  # equal or not, the bytes rest on register F7


def test_without_the_java_side_the_step_is_never_proven(estate, monkeypatch):
    run, _ = estate
    monkeypatch.setattr(unload, "java_runner", lambda _work, _case: None)
    assert run()[1]["model_only"] is True
    assert run(cobol_only=True)[1]["cobol_only"] is True


def test_an_equal_run_on_the_assumed_bytes_credits_no_job(estate, monkeypatch):
    """#10496: both sides equal, and S2 still records ASSUMED, not a proven job."""
    run, _ = estate
    monkeypatch.setattr(unload, "java_runner", _java(NEW))
    ok, entry, _ = run()
    assert ok and entry["ok"]
    info = {"case": "c", "corpus": "est", "declared_jobs": ["MYJOB"], "steps": 1,
            "step_cases": ["u"], "step_jobs": ["MYJOB"]}  # fmt: skip
    row = s2_job_proofs.result_row(info, {"steps": [entry], "proven": False}, False, "NOT_PROVEN", 0)
    assert (row["verdict"], row["passed"], row["assumed_jobs"]) == ("ASSUMED", False, ["MYJOB"])
    assert (row["proven_jobs"], row["failed_jobs"]) == ([], [])
    assert s2_job_proofs.proven_jobs_by_estate([row]) == {}


def test_a_refusal_stops_the_job_with_its_reason(estate):
    run, step = estate
    step["dsntiaul"]["sources"]["AB.CD.ONE"]["reclen"] = 3
    ok, entry, _ = run()
    assert (ok, entry["ok"]) == (False, False)
    assert "whole records of 3" in entry["stopped"]


def test_no_jdk_or_no_db2_jar_gives_no_java_side(tmp_path, monkeypatch):
    monkeypatch.setattr(unload, "JAR", tmp_path / "absent.jar")
    assert unload.java_runner(tmp_path, {"db2": {}}) is None


@pytest.mark.skipif(unload.jdk_bin() is None, reason="needs a JDK")
def test_the_driver_compiles_and_a_failing_java_step_is_a_refusal(tmp_path, monkeypatch):
    (jar := tmp_path / "empty.jar").write_bytes(b"")  # no Db2 driver on the classpath: the connection must fail
    monkeypatch.setattr(unload, "JAR", jar)
    java = unload.java_runner(tmp_path, {"name": "u", "db2": {}})
    call = {"step": "S", "parms": "SQL", "sysin": "SELECT 1;", "dds": {"SYSREC00": False}}
    with pytest.raises(unload.Refused, match="No suitable driver"):
        java(call)
