"""#11322: a DSNTIAD job that builds and fills tables runs its SQL (`dsntiad.runnable`, cobolrt/job/Dsntiad.java), the
z/OS-only statements and clauses left out and named; any other deck keeps the stub of register Q12. The generated job
against Db2 is the job cases' (genapp-job-genadb2, hcaz-job-hczmdb2, hcaz-job-hczmdb2-db1s)."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))
import equivalence_dsntiad as build  # noqa: E402
import equivalence_job  # noqa: E402
import s2_job_proofs  # noqa: E402

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dsntiad  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

FILE = "jcl/TIAD.jcl"
STORAGE = "CREATE STOGROUP G1 VOLUMES ('*') VCAT V;\nCREATE DATABASE D1 STOGROUP G1;\n"
TABLE = "SET CURRENT SQLID='ME' ;\nCREATE TABLE D1.t (\n  k INTEGER NOT NULL, c CHAR(20), PRIMARY KEY(k))\n  CCSID EBCDIC\n  IN D1.TS1;\n"  # fmt: skip
INDEX = "CREATE UNIQUE INDEX D1.i ON D1.t (k) CLUSTER\n  COPY YES ;\n"
GRANT = "GRANT DBADM ON DATABASE D1   TO PUBLIC;\nGRANT ALL PRIVILEGES ON TABLE D1.t TO PUBLIC;\n"
INSERT = "Insert Into D1.t (k, c) Values (1, 'a;  IN D1.TS1');\n"


def _forge(*decks: str, then: str = "") -> dict[str, str]:
    steps, rows, bodies = [{"step": "S1", "ordinal": 1, "line": 1, "program": "POSTIT"}], [], []
    for n, deck in enumerate(decks, 2):
        systsin = f" DSN SYSTEM(DB2A)\n RUN PROGRAM(DSNTIAD) PLAN(P) -\n   LIB('R.LOAD')\n{then}"
        steps.append({"step": f"S{n}", "ordinal": n, "line": n, "program": "IKJEFT01",
                      "runner_programs": [{"program": "DSNTIAD", "via": "RUN PROGRAM"}]})  # fmt: skip
        where = {"file": FILE, "ordinal": n, "proc_step": None}
        rows += [{**where, "dd": d, "kind": "INSTREAM"} for d in ("SYSTSIN", "SYSIN")]
        bodies += [{**where, "dd": "SYSTSIN", "body": systsin}, {**where, "dd": "SYSIN", "body": deck}]
    sections = {"job_steps": {"facts": [{"file": FILE, "job": "TIADJOB", "steps": steps}]},
                "job_dds": {"facts": rows}, "job_sysin": {"facts": bodies}}  # fmt: skip
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    forge = BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))
    return {name: text for group in forge.sources().values() for name, text in group.items()}


def test_what_is_run_and_what_is_left_out():
    got = dsntiad.runnable(STORAGE + TABLE + INDEX + GRANT + INSERT)
    assert [re.sub(r"\s+", " ", a.sql) for a in got] == [
        "", "", "SET CURRENT SQLID='ME'", "CREATE TABLE D1.t ( k INTEGER NOT NULL, c CHAR(20), PRIMARY KEY(k))",
        "CREATE UNIQUE INDEX D1.i ON D1.t (k) CLUSTER", "", "GRANT ALL PRIVILEGES ON TABLE D1.t TO PUBLIC",
        "Insert Into D1.t (k, c) Values (1, 'a; IN D1.TS1')"]  # fmt: skip
    assert [x for a in got for x in a.left_out] == [
        "CREATE STOGROUP G1", "CREATE DATABASE D1", "IN D1.TS1", "CCSID EBCDIC", "COPY YES",
        "GRANT DBADM ON DATABASE D1"]  # fmt: skip
    assert "a;  IN D1.TS1" in got[-1].sql  # a literal is never touched


@pytest.mark.parametrize(
    ("deck", "why"),
    [
        ("CREATE TABLE <DB2DBID>.t (k INTEGER);", "placeholder"),
        ("DROP TABLE D1.t;", "DROP TABLE"),
        ("COMMIT;", "COMMIT"),
        ("GRANT SELECT ON TABLE D1.t TO JOE;", "GRANT SELECT"),
        ("CREATE VIEW D1.v AS SELECT * FROM D1.t;", "CREATE VIEW"),
        ("SET CURRENT SQLID='ME';", "nothing to run"),
        ("SELECT 1 FROM D1.t;", "runs no query"),
    ],
)
def test_a_deck_outside_the_model_is_refused(deck, why):
    with pytest.raises(Refused, match=why):
        dsntiad.runnable(deck)


def test_a_long_blank_run_is_linear():
    dsntiad.runnable("CREATE TABLE D1.t (k INTEGER)" + ("\n" + " " * 70) * 3000 + "\nCCSID EBCDIC;")


def test_the_generated_step_runs_the_deck():
    out = _forge(STORAGE, TABLE + INDEX)
    job = out["TiadjobJobConfig"]
    assert job.count("steps.dsntiad(") == 2 and "not run" not in job
    assert "public Tasklet dsntiad(" in out["JclSteps"] and "Dsntiad" in out


@pytest.mark.parametrize(
    ("decks", "then"),
    [
        ((TABLE, "DROP TABLE D1.t;\n"), ""),
        ((TABLE, INSERT.replace("D1.t", "<DB2DBID>.t")), ""),
        ((TABLE,), " FREE PLAN(P)\n"),
    ],
)
def test_a_job_never_runs_half_of_its_decks(decks, then):
    out = _forge(*decks, then=then)
    job = out["TiadjobJobConfig"]
    assert "steps.dsntiad(" not in job and job.count("DSNTIAD SQL not run (ASSUMED, Q12)") == len(decks)
    assert "Dsntiad" not in out and "DataSource" not in out["JclSteps"]


def test_the_installer_fills_every_placeholder():
    rexx = "/* REXX */\nDB2DBID   = 'GENASA1'\nSQLID     = 'userid'\nPDSX = Substr(A,1)\n"
    assert build.installed("SET '<SQLID>' <DB2DBID>.T", rexx) == "SET 'userid' GENASA1.T"
    with pytest.raises(build.Unsupported, match="no DB2RUN"):
        build.installed("<DB2RUN>", rexx)


@pytest.mark.parametrize("case", ["genapp-job-genadb2", "hcaz-job-hczmdb2", "hcaz-job-hczmdb2-db1s"])
def test_the_committed_jobs_pass_the_job_rules_and_count_as_assumed(case):
    job = json.loads((ROOT / f"tests/equivalence/jobs/{case}.json").read_text())
    equivalence_job.check_job(
        job, equivalence_job.load_steps(job, lambda name: pytest.fail(f"no case.json for {name}"))
    )
    key = (job["corpus"], job["job"])
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "Q12" and key in s2_job_proofs.ASSUMED_CREDIT
    bad = {**job["steps"][0], "dsntiad": {"jcl": "elsewhere.jcl"}}
    with pytest.raises(build.Unsupported, match="@corpus"):
        build.check(job, bad)


DRIVER = """import java.lang.reflect.*; import java.sql.*; import java.util.*;
import com.gitgalaxy.cobolrt.job.Dsntiad;
public class Drive { static Object fake(Class<?> c, InvocationHandler h) {
  return Proxy.newProxyInstance(Drive.class.getClassLoader(), new Class<?>[] {c}, h); }
  public static void main(String[] a) throws Exception {
    Object[] now = new Object[1];
    Statement st = (Statement) fake(Statement.class, (p, m, x) -> {
      if (m.getName().equals("execute")) { String s = (String) x[0]; now[0] = null;
        System.out.println("SQL " + String.join(" ", s.split("\\\\s+")));
        if (s.contains("BAD")) throw new SQLException("bad table", "42704", -204);
        if (s.contains("INDEX")) now[0] = new SQLWarning("same", "01550", 605);
        if (s.contains("ODD")) now[0] = new SQLWarning("odd", "01000", 1);
        return false; }
      return m.getName().equals("getWarnings") ? now[0] : null; });
    Connection db = (Connection) fake(Connection.class, (p, m, x) -> {
      if (m.getName().equals("setSchema")) System.out.println("SCHEMA " + x[0]);
      return m.getName().equals("getSchema") ? "APP" : m.getName().equals("createStatement") ? st : null; });
    try { Dsntiad.Result r = Dsntiad.run(a[0], db);
      for (String l : r.log) System.out.println("LOG " + l);
      System.out.println("RC " + r.rc);
    } catch (Dsntiad.Refused e) { System.out.println("REFUSED " + e.getMessage()); } } }
"""


@pytest.fixture(scope="module")
def java(tmp_path_factory):
    if not shutil.which("javac"):
        pytest.skip("no JDK")
    tmp = tmp_path_factory.mktemp("tiad")
    source = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt/job/Dsntiad.java"
    (tmp / "Dsntiad.java").write_text(
        source.read_text(encoding="utf-8").replace("__PACKAGE__", "com.gitgalaxy"), encoding="utf-8"
    )
    (tmp / "Drive.java").write_text(DRIVER, encoding="utf-8")
    subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(tmp), str(tmp / "Dsntiad.java"), str(tmp / "Drive.java")], check=True
    )
    return lambda deck: subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp), "Drive", deck],
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout.splitlines()


def test_the_java_runs_the_same_sql_as_the_model(java):
    deck = STORAGE + TABLE + INDEX + GRANT + INSERT
    out = java(deck)
    ours = [" ".join(a.sql.split()) for a in dsntiad.runnable(deck) if a.sql and not a.sql.startswith("SET")]
    assert [ln[4:] for ln in out if ln.startswith("SQL ")] == ours
    log = "\n".join(ln for ln in out if ln.startswith("LOG "))
    assert all(x in log for a in dsntiad.runnable(deck) for x in a.left_out)
    assert "key's own index" in log and out[-1] == "RC 0"
    assert [ln for ln in out if ln.startswith("SCHEMA")] == ["SCHEMA ME", "SCHEMA APP"]


def test_the_java_return_codes(java):
    ok = "INSERT INTO D1.t VALUES (1);\n"
    assert java("INSERT INTO D1.ODD VALUES (1);\n" + ok)[-1] == "RC 4"
    failed = java("INSERT INTO D1.BAD VALUES (1);\n" + ok)
    assert failed[-1] == "RC 8" and "SQL INSERT INTO D1.t VALUES (1)" in failed  # the step goes on (ASSUMED)
    assert java("DROP TABLE D1.t;\n")[-1].startswith("REFUSED")
