"""#10497: the batch forge runs the one DSNTIAUL shape the model covers (IKJEFT01, PARMS('SQL'), in-stream SELECTs,
SYSPUNCH DUMMY, one SYSRECnn per SELECT) through `cobolrt/job/Dsntiaul.java`; every other shape stays a Db2 SQL utility
step, refused by name. The record bytes are ASSUMED (register F7)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.java_target import load_target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_forged_spring as spring

FILE = "jcl/UNLD.jcl"
SQL = " SELECT ZZCOL FROM ZZ.TABLE;\n"
TWO = " SELECT ZZCOL FROM ZZ.TABLE;\n SELECT ZZB FROM ZZ.OTHER\n   ORDER BY 1;\n"
PUNCH = {"dd": "SYSPUNCH", "kind": "DUMMY"}
REC0 = {"dd": "SYSREC00", "kind": "DATASET", "dsn": "ZZ.UNLOAD.PS", "status": "NEW"}
REC1 = {"dd": "SYSREC01", "kind": "DATASET", "dsn": "ZZ.UNLOAD2.PS", "status": "NEW"}


def _forge(*, deck: str | None = SQL, dds: tuple = (PUNCH, REC0), parms: str | None = "SQL", program: str = "DSNTIAUL",
           estate: tuple = ("POSTIT",), cond: str | None = None, before: str = "POSTIT",
           sysin: dict | None = None) -> BatchForge:  # fmt: skip
    tail = f" PARMS('{parms}')" if parms is not None else ""
    systsin = f" DSN SYSTEM(DB2A)\n RUN PROGRAM({program}) PLAN({program}){tail}\n END\n"
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "IKJEFT01", "cond": cond,
            "runner_programs": [{"program": program, "via": "RUN PROGRAM"}]}  # fmt: skip
    where = {"file": FILE, "ordinal": 2, "proc_step": None}
    rows = [{**where, "dd": "SYSTSIN", "kind": "INSTREAM"}, *({**where, **d} for d in dds)]
    decks = [{**where, "dd": "SYSTSIN", "body": systsin}]
    if deck is not None:
        rows.append({**where, "dd": "SYSIN", "kind": "INSTREAM", "dsn": None})
        decks.append({**where, "dd": "SYSIN", "body": deck})
    elif sysin is not None:
        rows.append({**where, "dd": "SYSIN", **sysin})
    sections = {
        "job_steps": {
            "facts": [
                {
                    "file": FILE,
                    "job": "UNLDJOB",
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


@pytest.mark.parametrize(
    ("deck", "dds"),
    [
        (SQL, (PUNCH, REC0)),
        (TWO, (PUNCH, REC0, REC1)),
        (SQL, (PUNCH, {"dd": "SYSREC00", "kind": "DUMMY"})),
        (SQL, (PUNCH, REC0, {"dd": "SYSPRINT", "kind": "SYSOUT"})),
    ],
)
def test_a_modelled_unload_is_run(deck, dds):
    forge = _forge(deck=deck, dds=dds)
    line = _line(forge)
    assert 'steps.dsntiaul("S2", "S2"' in line and '"SQL", " SELECT ZZCOL' in line and "\n" not in line
    assert "0 utility steps to port" in forge.audit_line()
    sources = forge.sources()
    assert list(sources[("base_pkg", "cobolrt/job")]) == ["Dsntiaul"]
    steps = _batch(forge, "JclSteps")
    assert "public Tasklet dsntiaul(" in steps and "private DataSource database" in steps and "//{" not in steps
    assert "idcams" not in steps and "ISO-8859-1" in steps


def test_cond_is_kept():
    assert '"(4,LT)", null, DDS_S2' in _line(_forge(cond="(4,LT)"))


def test_a_utility_only_job_beside_an_estate_job_is_generated():
    forge = _forge(before="IEFBR14")
    (job,) = forge.jobs
    assert (job.kind, job.modelled) == ("utility", True)  # the estate has a program to port: generated (#11321)
    assert job.steps[1].dsntiaul == SQL


@pytest.mark.parametrize(
    "shape",
    [
        {"parms": None},
        {"parms": "TABLE"},
        {"deck": None},
        {"deck": None, "sysin": {"kind": "DATASET", "dsn": "ZZ.CNTL"}},
        {"deck": " DELETE FROM ZZ.TABLE;\n"},
        {"deck": " SELECT ZZCOL FROM ZZ.TABLE; -- all\n"},
        {"deck": " SELECT ZZCOL FROM ZZ.TABLE\n"},
        {"deck": TWO},  # two SELECTs, one SYSREC
        {"dds": (PUNCH, REC0, REC1)},  # a SYSREC with no SELECT
        {"dds": (PUNCH,)},
        {"dds": (REC0,)},
        {"dds": ({"dd": "SYSPUNCH", "kind": "DATASET", "dsn": "ZZ.PUNCH"}, REC0)},
        {"dds": (PUNCH, {"dd": "SYSREC00", "kind": "SYSOUT"})},
        {"dds": (PUNCH, {**REC0, "status": "MOD"})},
        {"program": "DSNTEP2"},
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
    assert "Dsntiaul" not in steps and "DataSource" not in steps and "//{" not in steps


def test_an_estate_program_of_the_same_name_is_run():
    assert 'steps.program("S2"' in _line(_forge(estate=("POSTIT", "DSNTIAUL")))


# Runs the generated tasklet over a stub JDBC connection whose one result is a CHAR(4) NOT NULL column.
DRIVER = """package com.gitgalaxy.batch;

import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.Statement;
import java.util.List;
import javax.sql.DataSource;
import org.springframework.batch.core.JobExecution;
import org.springframework.batch.core.JobInstance;
import org.springframework.batch.core.JobParameters;
import org.springframework.batch.core.StepExecution;
import org.springframework.batch.core.scope.context.ChunkContext;
import org.springframework.batch.core.scope.context.StepContext;

public final class Drive {
    static <T> T stub(Class<T> type, java.lang.reflect.InvocationHandler h) {
        return type.cast(Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, h));
    }

    public static void main(String[] a) throws Exception {
        int[] row = {0};
        ResultSetMetaData meta = stub(ResultSetMetaData.class, (p, m, v) -> switch (m.getName()) {
            case "getColumnTypeName" -> "CHAR";
            case "isNullable" -> ResultSetMetaData.columnNoNulls;
            default -> m.getName().equals("getColumnCount") ? 1 : 4;
        });
        ResultSet rows = stub(ResultSet.class, (p, m, v) -> switch (m.getName()) {
            case "next" -> row[0]++ < 2;
            case "getString" -> row[0] == 1 ? "01ab" : "02[]";
            case "getMetaData" -> meta;
            default -> null;
        });
        Statement st = stub(Statement.class, (p, m, v) -> m.getName().equals("executeQuery") ? rows : null);
        Connection db = stub(Connection.class, (p, m, v) -> m.getName().equals("createStatement") ? st : null);
        JclSteps steps = new JclSteps(new DatasetResolver(a[0]), false);
        var field = JclSteps.class.getDeclaredField("database");
        field.setAccessible(true);
        field.set(steps, stub(DataSource.class, (p, m, v) -> db));
        List<Dd> dds = List.of(new Dd("SYSPUNCH", null, null, null, null, "DUMMY", null, null, null, null),
                new Dd("SYSREC00", "ZZ.UNLOAD.PS", "NEW", "CATLG", null));
        JobExecution job = new JobExecution(new JobInstance(1L, "UNLDJOB"), 1L, new JobParameters());
        StepExecution step = new StepExecution("S2", job);
        steps.dsntiaul("S2", "S2", null, null, null, dds, "SQL", " SELECT ZZCOL FROM ZZ.TABLE;\\n")
                .execute(step.createStepContribution(), new ChunkContext(new StepContext(step)));
    }
}
"""


@pytest.mark.parametrize(("charset", "encoding"), [(None, "latin-1"), ("IBM037", "cp037")])
def test_the_generated_step_writes_its_records_in_the_data_charset(tmp_path, charset, encoding):
    jars = spring.classpath()
    if jars is None or not shutil.which("javac") or not shutil.which("java"):
        pytest.skip("no JDK or no Spring jars")
    src, classes, datasets = tmp_path / "src", tmp_path / "classes", tmp_path / "datasets"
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
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",
         *([f"-Dgitgalaxy.data.charset={charset}"] if charset else []),
         "-cp", f"{classes}:{cp}", "com.gitgalaxy.batch.Drive", str(datasets)],
        capture_output=True, text=True, encoding="utf-8",
    )  # fmt: skip
    assert run.returncode == 0, run.stderr[-4000:]
    (written,) = (p for p in datasets.rglob("*") if p.is_file())
    assert written.read_bytes() == "01ab02[]".encode(encoding)
