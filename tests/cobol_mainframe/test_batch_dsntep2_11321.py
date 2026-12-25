"""#11321: the batch forge runs the DSNTEP2 shapes the model covers (IKJEFT01, `RUN PROGRAM(DSNTEP2)`, in-stream SELECT /
SET CURRENT SQLID statements, SYSPRINT to SYSOUT or DUMMY) through `cobolrt/job/Dsntep2.java`; every other shape stays a
Db2 SQL utility step, refused by name. The report layout and the RC after a failed statement are ASSUMED (register Q11)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.det import dsntep2, tso
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused
from gitgalaxy.tools.cobol_to_java.java_target import load_target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_forged_spring as spring

FILE = "jcl/TEP2.jcl"
SQL = " SET CURRENT SQLID = 'ZZUSER';\n SELECT * FROM ZZ.TABLE ;\n"
PRINT = {"dd": "SYSPRINT", "kind": "SYSOUT"}


def _forge(*, deck: str | None = SQL, dds: tuple = (PRINT,), parms: str | None = "/ALIGN(MID)", program: str = "DSNTEP2",
           estate: tuple = ("POSTIT",), before: str = "POSTIT") -> BatchForge:  # fmt: skip
    tail = f" PARMS('{parms}')" if parms is not None else ""
    systsin = f" DSN SYSTEM(DB2A)\n RUN PROGRAM({program}) PLAN(ZZPLAN) -\n   LIB('ZZ.RUN.LOAD'){tail}\n END\n"
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "IKJEFT01",
            "runner_programs": [{"program": program, "via": "RUN PROGRAM"}]}  # fmt: skip
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    rows = [{**where, "dd": "SYSTSIN", "kind": "INSTREAM"}, *({**where, **d} for d in dds)]
    decks = [{**where, "dd": "SYSTSIN", "body": systsin}]
    if deck is not None:
        rows.append({**where, "dd": "SYSIN", "kind": "INSTREAM", "dsn": None})
        decks.append({**where, "dd": "SYSIN", "body": deck})
    sections = {
        "job_steps": {
            "facts": [
                {
                    "file": FILE,
                    "job": "TEP2JOB",
                    "steps": [{"step": "S1", "ordinal": 1, "line": 1, "program": before}, step],
                }
            ]
        },
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": decks},
    }
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in estate}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _batch(forge: BatchForge, suffix: str) -> str:
    (text,) = (t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith(suffix))
    return text


def _line(forge: BatchForge) -> str:
    (line,) = (ln for ln in _batch(forge, "JobConfig").splitlines() if '("S2", "S2"' in ln and "steps." in ln)
    return line.strip()


@pytest.mark.parametrize("parms", [None, "", "/ALIGN(MID)", "/ALIGN(LHS)"])
def test_a_modelled_step_is_run(parms):
    forge = _forge(parms=parms)
    line = _line(forge)
    assert 'steps.dsntep2("S2", "S2"' in line and "SET CURRENT SQLID" in line and "\n" not in line
    assert "0 utility steps to port" in forge.audit_line()
    assert list(forge.sources()[("base_pkg", "cobolrt/job")]) == ["Dsntep2"]
    steps = _batch(forge, "JclSteps")
    assert "public Tasklet dsntep2(" in steps and "private DataSource database" in steps and "//{" not in steps
    assert "Dsntiaul" not in steps


def test_a_utility_only_job_beside_an_estate_job_is_generated():
    (job,) = _forge(before="IEFBR14").jobs
    assert (job.kind, job.modelled) == ("utility", True)
    assert job.steps[1].dsntep2 == SQL


@pytest.mark.parametrize(
    "shape",
    [
        {"parms": "SQLTERM(#)"},
        {"parms": "/ALIGN(MID) TOLWARN(YES)"},
        {"deck": None},
        {"deck": " DELETE FROM ZZ.TABLE;\n"},
        {"deck": " CREATE TABLE ZZ.T (A CHAR(1));\n"},
        {"deck": " SELECT * FROM ZZ.TABLE; -- all\n"},
        {"deck": "* a comment\n SELECT * FROM ZZ.TABLE;\n"},
        {"deck": " SELECT * FROM ZZ.TABLE\n"},
        {"dds": ()},
        {"dds": ({"dd": "SYSPRINT", "kind": "DATASET", "dsn": "ZZ.PRINT"},)},
        {"program": "DSNTEP4"},
        {"program": "DSNTIAD"},
    ],
    ids=str,
)
def test_every_other_shape_stays_a_db2_sql_hole(shape):
    forge = _forge(**shape)
    line = _line(forge)
    assert 'steps.utility("S2"' in line and "a Db2 SQL utility step" in line
    assert forge.jobs[0].steps[1].hole_kind == "db2-sql"
    assert ("base_pkg", "cobolrt/job") not in forge.sources()
    steps = _batch(forge, "JclSteps")
    assert "Dsntep2" not in steps and "DataSource" not in steps and "//{" not in steps


def test_an_estate_program_of_the_same_name_is_run():
    assert 'steps.program("S2"' in _line(_forge(estate=("POSTIT", "DSNTEP2")))


def test_the_python_model_counts_rows_and_returns_rc_8_for_a_failed_select():
    step = tso.Run("DSNTEP2", "DB2A", "ZZPLAN", None, "/ALIGN(LHS)")
    seen: list[str] = []

    def execute(sql: str) -> dsntep2.Rows:
        seen.append(sql)
        if "BAD" in sql:
            raise RuntimeError("no such table")
        return [["A ", "1"], ["B ", None], ["C ", "3"]]

    ok = dsntep2.run(step, SQL, execute, {"SYSPRINT": "SYSOUT"})
    assert (ok.rc, ok.log) == (0, ["SET CURRENT SQLID", "SELECT returned 3 row(s)"])
    assert seen == ["SET CURRENT SQLID = 'ZZUSER'", "SELECT * FROM ZZ.TABLE"]  # Db2 gets the SET too, first (#11322)
    assert ok.sysprint == ["| A  | 1 |", "| B  | ? |", "| C  | 3 |"]
    assert dsntep2.run(step, SQL, execute, {"SYSPRINT": "DUMMY"}).sysprint == []
    bad = dsntep2.run(step, " SELECT * FROM BAD;\n SELECT 1 FROM ZZ.T;\n", execute, {"SYSPRINT": "DUMMY"})
    assert bad.rc == 8 and len(bad.log) == 2 and bad.log[1] == "SELECT returned 3 row(s)"
    stop = dsntep2.run(step, " SELECT * FROM BAD;\n" * 11, execute, {"SYSPRINT": "SYSOUT"})
    assert stop.rc == 8 and len(stop.log) == dsntep2.MAXERRORS  # MAXERRORS: the run stops after the tenth error
    with pytest.raises(Refused, match="not DSNTEP2"):
        dsntep2.run(tso.Run("DSNTIAUL", None, None, None, None), SQL, execute, {"SYSPRINT": "SYSOUT"})


DRIVER = """package com.gitgalaxy.batch;

import com.gitgalaxy.cobolrt.job.Dsntep2;
import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Map;

public final class Drive {
    static <T> T stub(Class<T> type, java.lang.reflect.InvocationHandler h) {
        return type.cast(Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, h));
    }

    public static void main(String[] a) throws Exception {
        int[] row = {0};
        ResultSetMetaData two = stub(ResultSetMetaData.class, (p, m, v) -> 2);
        ResultSet rows = stub(ResultSet.class, (p, m, v) -> switch (m.getName()) {
            case "next" -> row[0]++ < 2;
            case "getMetaData" -> two;
            case "getString" -> (int) v[0] == 1 ? "A " : null;
            default -> null;
        });
        Statement st = stub(Statement.class, (p, m, v) -> {
            if (m.getName().equals("executeQuery") && ((String) v[0]).contains("BAD")) {
                throw new SQLException("no such table");
            }
            return m.getName().equals("executeQuery") ? rows : null;
        });
        java.util.List<String> schemas = new java.util.ArrayList<>();
        Connection db = stub(Connection.class, (p, m, v) -> switch (m.getName()) {
            case "createStatement" -> st;
            case "getSchema" -> "OWN";
            case "setSchema" -> schemas.add((String) v[0]) ? null : null;
            default -> null;
        });
        java.util.List<String> printed = new java.util.ArrayList<>();
        Map<String, String> dds = Map.of("SYSPRINT", "SYSOUT");
        Dsntep2.Result ok = Dsntep2.run("/ALIGN(MID)", " SET CURRENT SQLID = 'ZZUSER';\\n SELECT * FROM ZZ.T ;\\n", db, dds, printed::add);
        System.out.println(ok.rc + " " + ok.log);
        System.out.println(schemas + " " + printed);
        Dsntep2.Result bad = Dsntep2.run(null, " SELECT * FROM BAD;\\n SELECT 1 FROM ZZ.T;\\n", db, dds, printed::add);
        System.out.println(bad.rc + " " + bad.log.size());
        try {
            Dsntep2.run("SQLTERM(#)", " SELECT 1 FROM ZZ.T;\\n", db, dds, printed::add);
        } catch (Dsntep2.Refused e) {
            System.out.println("refused " + e.getMessage());
        }
    }
}
"""


def test_the_generated_twin_agrees_with_the_python_model(tmp_path):
    jars = spring.classpath()
    if jars is None or not shutil.which("javac") or not shutil.which("java"):
        pytest.skip("no JDK or no Spring jars")
    src, classes = tmp_path / "src", tmp_path / "classes"
    for (_, where), group in _forge().sources().items():
        for name, text in group.items():
            if name != "BatchJobController":  # needs spring-web
                (src / where).mkdir(parents=True, exist_ok=True)
                (src / where / f"{name}.java").write_text(text, "utf-8")
    (src / "service").mkdir()
    cls = spring._service_class("POSTIT")
    (src / "service" / f"{cls}.java").write_text(spring.STUB.replace("{cls}", cls), "utf-8")
    (src / "batch" / "Drive.java").write_text(DRIVER, "utf-8")
    cp = ":".join(map(str, jars))
    build = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-cp", cp, "-d", str(classes), *map(str, src.rglob("*.java"))],
        capture_output=True, text=True, encoding="utf-8",
    )  # fmt: skip
    assert build.returncode == 0, build.stderr[-4000:]
    run = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", f"{classes}:{cp}", "com.gitgalaxy.batch.Drive"],
        capture_output=True, text=True, encoding="utf-8",
    )  # fmt: skip
    assert run.returncode == 0, run.stderr[-4000:]
    assert run.stdout.splitlines() == [
        "0 [SET CURRENT SQLID, SELECT returned 2 row(s)]",
        "[ZZUSER, OWN] [| A  | ? |, | A  | ? |]",  # the schema is set for the run and put back (#11322)
        "8 2",
        "refused DSNTEP2 with a parameter but ALIGN(MID) / ALIGN(LHS)",
    ]


def test_a_parameter_of_blanks_is_refused_without_backtracking():
    """The ALIGN check strips blanks, then matches: a long run of tabs ends in a refusal, not a stall (redos-recheck)."""
    with pytest.raises(dsntep2.Refused):
        dsntep2.check("\t" * 60000 + ")", " SELECT 1 FROM T;", {"SYSPRINT": "SYSOUT"})
    assert dsntep2.check("/ALIGN ( MID ) ", " SELECT 1 FROM T;", {"SYSPRINT": "SYSOUT"})
