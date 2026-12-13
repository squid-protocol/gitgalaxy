"""IBM's DSNTIAUL unload step with PARMS('SQL') (#10497): the model (det/dsntiaul.py) and its Java twin
(cobolrt/job/Dsntiaul.java) on the same scenarios. The rows are authored; no Db2 is involved. Java reads them through a
JDBC stub, and both sides must write the same bytes or refuse with the same text.
"""

from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from javac_server import javac as javac_run  # noqa: E402
from javac_server import jdk_bin  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import dsntiaul as M  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import tso  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

JOB_RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt/job"

SYSTSIN = "DSN SYSTEM(DB2P)\nRUN PROGRAM(DSNTIAUL) -\n    PLAN(DSNTIAUL) -\n    PARMS('SQL')\nEND\n"
SELECT = "SELECT CAST(A || B AS CHAR(6))\n  FROM S.T ORDER BY A;\n"
DDS = {"SYSPUNCH": True, "SYSREC00": False}
CHAR6 = [M.Column("CHAR", 6, False)]
ROWS = [["01ab  "], ["02    "]]
LATIN1 = "".join(chr(i) for i in range(256))

# name -> (parms, sysin, dds, one (columns, rows) per SELECT)
Scenario = tuple[str, str, dict[str, bool], list[tuple[list[M.Column], list[list[str | None]]]]]


def one(sysin: str = SELECT, cols: list[M.Column] = CHAR6, rows: list = ROWS, dds: dict = DDS) -> Scenario:
    return ("SQL", sysin, dds, [(cols, rows)])


SCENARIOS: dict[str, Scenario] = {
    "concat-cast": one(),
    "empty-result": one(rows=[]),
    "two-columns": one(cols=[M.Column("CHAR", 2, False), M.Column("CHAR", 4, False)], rows=[["01", "ab  "]]),
    "every-cp037-byte": one(cols=[M.Column("CHAR", 256, False)], rows=[[LATIN1]]),
    "two-statements": (
        "SQL",
        "SELECT A FROM T; SELECT B\nFROM U;\n",
        {"SYSPUNCH": True, "SYSREC00": False, "SYSREC01": False},
        [(CHAR6, ROWS), ([M.Column("CHAR", 1, False)], [["x"]])],
    ),
    "quoted-semicolon": one("SELECT ';--/*' || \"a;b\" FROM T;"),
    "past-column-72": one("SELECT A FROM T;".ljust(72) + "00000010 ;DROP\n"),
    "crlf": one("SELECT A\r\nFROM T;\r\n"),
    "dummy-sysrec": one(dds={"SYSPUNCH": True, "SYSREC00": True}),
}
REFUSED: dict[str, Scenario] = {
    "table-name-mode": ("", SELECT, DDS, [(CHAR6, ROWS)]),
    "tolwarn": ("SQL,TOLWARN(YES)", SELECT, DDS, [(CHAR6, ROWS)]),
    "not-select": one("DELETE FROM T;"),
    "select-then-update": one("SELECT A FROM T; UPDATE T SET A = 'x';"),
    "line-comment": one("-- c\nSELECT A FROM T;"),
    "block-comment": one("SELECT /* c */ A FROM T;"),
    "split-literal": one("SELECT 'ab\ncd' FROM T;"),
    "no-semicolon": one("SELECT A FROM T"),
    "no-statement": one("   \n"),
    "too-many": one("SELECT A FROM T;\n" * 101),
    "missing-sysrec": one(dds={"SYSPUNCH": True}),
    "extra-sysrec": one(dds={**DDS, "SYSREC01": False}),
    "real-syspunch": one(dds={**DDS, "SYSPUNCH": False}),
    "no-syspunch": one(dds={"SYSREC00": False}),
    "varchar": one(cols=[M.Column("VARCHAR", 6, False)]),
    "integer": one(cols=[M.Column("INTEGER", 10, False)]),
    "nullable": one(cols=[M.Column("CHAR", 6, True)]),
    "null-value": one(rows=[[None]]),
    "not-cp037": one(rows=[["abcde€"]]),
    "short-value": one(rows=[["ab"]]),
    "over-32760": one(cols=[M.Column("CHAR", 254, False)] * 129, rows=[]),
}
ALL = {**SCENARIOS, **{f"refused-{k}": v for k, v in REFUSED.items()}}


def py_render(scenario: Scenario) -> list[str]:
    parms, sysin, dds, results = scenario
    answers = iter(results)
    try:
        out = M.run(tso.Run("DSNTIAUL", "DB2P", None, None, parms), sysin, lambda _sql: next(answers), dds)
    except Refused as e:
        return [f"REFUSED {e}"]
    lines = []
    for name, unload in out.items():
        lines.append(f"DD {name} {unload.lrecl}")
        lines += [r.hex() for r in unload.records]
    return lines


def b64(text: str | None) -> str:
    return "~" if text is None else "=" + base64.b64encode(text.encode("utf-8")).decode("ascii")


def spec_lines(name: str, scenario: Scenario) -> list[str]:
    parms, sysin, dds, results = scenario
    out = [f"S {name}", f"P {b64(parms)}", f"I {b64(sysin)}"]
    out += [f"D {dd} {str(dummy).lower()}" for dd, dummy in dds.items()]
    for cols, rows in results:
        out.append("Q " + " ".join(f"{c.type_name}:{c.length}:{int(c.nullable)}" for c in cols))
        out += ["R " + " ".join(b64(v) for v in row) for row in rows]
    return [*out, "E"]


# The JDBC side of the test: a Connection that answers the Nth query with the Nth authored result.
DRIVER = r"""
import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.Statement;
import java.util.*;
import p.cobolrt.job.Dsntiaul;

public class Driver {
    static <T> T stub(Class<T> type, java.lang.reflect.InvocationHandler h) {
        return type.cast(Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, h));
    }

    static String text(String field) {
        return field.equals("~") ? null : new String(Base64.getDecoder().decode(field.substring(1)), StandardCharsets.UTF_8);
    }

    static ResultSet result(String[] cols, List<String[]> rows) {
        ResultSetMetaData meta = stub(ResultSetMetaData.class, (o, m, a) -> {
            if (m.getName().equals("getColumnCount")) return cols.length;
            String[] c = cols[(Integer) a[0] - 1].split(":");
            if (m.getName().equals("getColumnTypeName")) return c[0];
            if (m.getName().equals("getPrecision")) return Integer.parseInt(c[1]);
            return c[2].equals("1") ? ResultSetMetaData.columnNullable : ResultSetMetaData.columnNoNulls;
        });
        int[] at = {-1};
        return stub(ResultSet.class, (o, m, a) -> {
            if (m.getName().equals("getMetaData")) return meta;
            if (m.getName().equals("next")) return ++at[0] < rows.size();
            if (m.getName().equals("getString")) return text(rows.get(at[0])[(Integer) a[0] - 1]);
            return null;
        });
    }

    public static void main(String[] args) throws Exception {
        String parms = null;
        String sysin = null;
        Map<String, Boolean> dds = new LinkedHashMap<>();
        List<String[]> queries = new ArrayList<>();
        List<List<String[]>> rows = new ArrayList<>();
        for (String line : Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8)) {
            String[] f = line.split(" ");
            String[] rest = Arrays.copyOfRange(f, 1, f.length);
            switch (f[0]) {
                case "S" -> { dds.clear(); queries.clear(); rows.clear(); }
                case "P" -> parms = text(f[1]);
                case "I" -> sysin = text(f[1]);
                case "D" -> dds.put(f[1], Boolean.parseBoolean(f[2]));
                case "Q" -> { queries.add(rest); rows.add(new ArrayList<>()); }
                case "R" -> rows.get(rows.size() - 1).add(rest);
                default -> {
                    System.out.println("--");
                    int[] n = {0};
                    Connection db = stub(Connection.class, (o, m, a) -> stub(Statement.class, (s, sm, sa) -> {
                        if (!sm.getName().equals("executeQuery")) return null;
                        int i = n[0]++;
                        return result(queries.get(i), rows.get(i));
                    }));
                    try {
                        Dsntiaul.run(parms, sysin, db, dds).forEach((name, unload) -> {
                            System.out.println("DD " + name + " " + unload.lrecl);
                            unload.records.forEach(r -> System.out.println(HexFormat.of().formatHex(r)));
                        });
                    } catch (Dsntiaul.Refused e) {
                        System.out.println("REFUSED " + e.getMessage());
                    }
                }
            }
        }
    }
}
"""


@pytest.fixture(scope="module")
def java_output(tmp_path_factory) -> dict[str, list[str]]:
    bin_dir = jdk_bin()
    if bin_dir is None:
        pytest.skip("no JDK (JDK_17 / JAVA_HOME)")
    work = tmp_path_factory.mktemp("dsntiaul")
    twin = work / "Dsntiaul.java"
    twin.write_text((JOB_RT / "Dsntiaul.java").read_text(encoding="utf-8").replace("__PACKAGE__", "p"), "utf-8")
    driver = work / "Driver.java"
    driver.write_text(DRIVER, encoding="utf-8")
    javac = [str(bin_dir / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes")]
    javac_run([*javac, str(twin), str(driver)], check=True)
    spec = work / "spec.txt"
    spec.write_text("\n".join(x for n, s in ALL.items() for x in spec_lines(n, s)) + "\n", encoding="utf-8")
    got = subprocess.run(
        [
            str(bin_dir / "java"),
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-cp",
            str(work / "classes"),
            "Driver",
            str(spec),
        ],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    chunks = got.split("--\n")[1:]  # one chunk per scenario, in order
    return {n: c.splitlines() for n, c in zip(ALL, chunks, strict=True)}


@pytest.mark.parametrize("name", list(ALL))
def test_the_java_step_agrees_with_the_model(name, java_output):
    assert java_output[name] == py_render(ALL[name])


def test_the_scenarios_do_what_they_are_named_for():
    """The comparison above would pass if both sides refused everything: pin the model's outcomes."""
    assert py_render(SCENARIOS["concat-cast"]) == [
        "DD SYSREC00 6",
        "01ab  ".encode("cp037").hex(),
        "02    ".encode("cp037").hex(),
    ]
    assert py_render(SCENARIOS["empty-result"]) == ["DD SYSREC00 6"]
    assert py_render(SCENARIOS["dummy-sysrec"]) == []
    assert [x for x in py_render(SCENARIOS["two-statements"]) if x.startswith("DD")] == [
        "DD SYSREC00 6",
        "DD SYSREC01 1",
    ]
    assert M.statements(SCENARIOS["quoted-semicolon"][1]) == ["SELECT ';--/*' || \"a;b\" FROM T"]
    assert all(py_render(s)[0].startswith("DD ") for n, s in SCENARIOS.items() if n != "dummy-sysrec")
    refusals = {n: py_render(s) for n, s in REFUSED.items()}
    assert all(r[0].startswith("REFUSED ") for r in refusals.values())


def test_the_step_reads_its_program_and_parms_from_systsin():
    step = tso.parse(SYSTSIN)
    assert (step.program, step.parms) == ("DSNTIAUL", "SQL")
    assert M.run(step, SELECT, lambda _sql: (CHAR6, []), DDS) == {"SYSREC00": M.Unload(6, [])}
    with pytest.raises(Refused, match="not DSNTIAUL"):
        M.run(tso.parse(SYSTSIN.replace("PROGRAM(DSNTIAUL)", "PROGRAM(DSNTEP2)")), SELECT, lambda _sql: None, DDS)
