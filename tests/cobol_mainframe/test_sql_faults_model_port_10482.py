"""#10482 -- a model-written (non-det) port takes the equivalence harness's planned SQL faults.

The det runtime's cobolrt.sql.DetSql was the only Java-side SQL fault hook, so every stated `sql_plan` scenario of a
model port failed as "faults fired differ or none fired". The Db2 forge now generates `repository.db2.Db2Faults` into
the project, the port ticket of a Db2 program names it (call `at(PROGRAM, line)` before every EXEC SQL), and the CICS
harness hands the plan to it and counts a service that calls it as having the seam. A port with no Db2 code from the
det runtime fires a planned fault here, with the same log lines the COBOL side's stub (ggsql.c) writes.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent.parent))

import equivalence_cics as ec  # noqa: E402
from javac_server import javac as javac_run  # noqa: E402

from gitgalaxy.tools.cobol_to_java.cobol_to_java_db2_forge import db2_faults_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_port_tickets import (  # noqa: E402
    PORTING_RULES,
    build_ticket,
    db2_fault_rules,
)


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin" / "javac").is_file() else None


# A model port's shape: plain Java over its own data access, no cobolrt anywhere on the classpath. Each "statement"
# asks the hook first and runs only when no fault is planned, as the ticket's rule says.
PORT = """package com.x.service;

import com.x.repository.db2.Db2Faults;
import java.nio.file.Path;
import java.util.List;

public class Main {
    static int rows;

    static String stmt(String program, int line) {
        Db2Faults.Fault f = Db2Faults.at(program, line);
        if (f == null) {
            rows++;
            return "ran rows " + rows;
        }
        return "fault " + f.sqlcode() + " " + f.sqlstate() + " [" + f.token() + "] " + f.sqlerrd3() + " rows " + rows;
    }

    public static void main(String[] args) throws Exception {
        if (args.length > 1) {
            Db2Faults.withFaults(List.of(
                    "UPDACC 278 2 -803 23505",
                    "UPDACC 191 * 100 02000",
                    "UPDACC 300 1 -913 57033 00C9008E 13172878",
                    "UPDACC 301 1 -904 57011 - 7",
                    "UPDACC 302 1 -911 40001 " + "T".repeat(80)), Path.of(args[1]));
        }
        System.out.println(stmt("UPDACC", 278));
        System.out.println(stmt("UPDACC", 278));
        System.out.println(stmt("updacc", 278));
        System.out.println(stmt("UPDACC", 191));
        System.out.println(stmt("UPDACC", 191));
        System.out.println(stmt("OTHER", 191));
        System.out.println(stmt("UPDACC", 300));
        System.out.println(stmt("UPDACC", 301));
        String t = stmt("UPDACC", 302);
        System.out.println(t.length() + " " + t.substring(0, Math.min(16, t.length())));
        if (args.length > 1) {  // a second plan starts the counts afresh
            Db2Faults.withFaults(List.of("UPDACC 278 1 -803 23505"), null);
            System.out.println(stmt("UPDACC", 278));
        }
    }
}
"""


def _compile(tmp_path: Path) -> Path:
    jdk = _jdk()
    hook = tmp_path / "src" / "com" / "x" / "repository" / "db2" / "Db2Faults.java"
    hook.parent.mkdir(parents=True)
    hook.write_text(db2_faults_source("com.x"), encoding="utf-8")
    main = tmp_path / "src" / "com" / "x" / "service" / "Main.java"
    main.parent.mkdir(parents=True)
    main.write_text(PORT, encoding="utf-8")
    classes = tmp_path / "classes"
    javac = javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(classes), str(hook), str(main)],  # noqa: S603
                      capture_output=True, text=True, encoding="utf-8", check=False)  # fmt: skip
    assert javac.returncode == 0, javac.stderr[:3000]
    assert not list(classes.rglob("cobolrt")), "the hook must not need the det runtime"
    return classes


def _java(classes: Path, *args: str, props: tuple[str, ...] = ()) -> list[str]:
    jdk = _jdk()
    cmd = [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *props, "-cp", str(classes),
           "com.x.service.Main", *args]  # fmt: skip
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines()  # noqa: S603


@pytest.mark.skipif(_jdk() is None, reason="no JDK (JDK_17 / JAVA_HOME)")
def test_a_non_det_port_fires_the_planned_sql_faults_as_the_cobol_side_does(tmp_path):
    classes = _compile(tmp_path)
    log = tmp_path / "s1.faults"
    out = _java(classes, "plan", str(log))
    assert out[:9] == [
        "ran rows 1",  # 278, 1st: NTH 2 not yet
        "fault -803 23505 [] 0 rows 1",  # 278, 2nd: the planned one; nothing else changed
        "ran rows 2",  # 278, 3rd (the program name is the case's, upper case)
        "fault 100 02000 [] 0 rows 2",  # 191, NTH *: every execution
        "fault 100 02000 [] 0 rows 2",
        "ran rows 3",  # another program's statement at the same line
        "fault -913 57033 [00C9008E] 13172878 rows 3",  # #5561: token and SQLERRD(3)
        "fault -904 57011 [] 7 rows 3",  # `-`: no token
        f"{len('fault -911 40001 [') + 70 + len('] 0 rows 3')} fault -911 40001",  # the token cut to 70
    ]
    assert out[9] == "fault -803 23505 [] 0 rows 3"  # a second plan counts afresh: 278's 1st execution
    # the log is ggsql.c's (and DetSql's) line for each fault that fired, nothing for the unlogged second plan
    assert log.read_text(encoding="ascii").splitlines() == [
        "SQL UPDACC 278 2 -803",
        "SQL UPDACC 191 1 100",
        "SQL UPDACC 191 2 100",
        "SQL UPDACC 300 1 -913",
        "SQL UPDACC 301 1 -904",
        "SQL UPDACC 302 1 -911",
    ]


@pytest.mark.skipif(_jdk() is None, reason="no JDK (JDK_17 / JAVA_HOME)")
def test_a_batch_step_hands_the_plan_over_by_system_property(tmp_path):
    """The batch harness (equivalence_java) passes -Dgitgalaxy.sqlfaults.plan / .log, as it does for DetSql."""
    classes = _compile(tmp_path)
    plan, log = tmp_path / "sqlfaults.plan", tmp_path / "FAULTS"
    plan.write_bytes(b"UPDACC 191 1 -811 21000\n")
    props = (f"-Dgitgalaxy.sqlfaults.plan={plan}", f"-Dgitgalaxy.sqlfaults.log={log}")
    out = _java(classes, props=props)
    assert out[3:5] == ["fault -811 21000 [] 0 rows 3", "ran rows 4"]
    assert log.read_text(encoding="ascii").splitlines() == ["SQL UPDACC 191 1 -811"]
    assert _java(classes)[3] == "ran rows 4"  # no plan: every statement runs


def _service(src: Path, cls: str, body: str) -> None:
    d = src / "com" / "x" / "service"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{cls}.java").write_text(f"class {cls} {{ void p() {{ {body} }} }}\n", encoding="utf-8")


def test_a_model_port_that_calls_the_hook_has_the_seam(tmp_path):
    src = tmp_path / "src"
    _service(src, "UpdaccService", 'Db2Faults.Fault f = Db2Faults.at("UPDACC", 278); repo.update(p);')
    _service(src, "InqaccService", "repo.findById(1);")  # its own Db2 access, no hook: still no seam
    case = {"program": "UPDACC", "programs": [{"program": "INQACC"}]}
    seams = ec.sql_seam_programs(case, src)
    assert seams == {"UPDACC"}
    assert ec.sql_unjudged(["UPDACC 278 1 -803 23505"], seams) == ""  # injected and judged
    refused = ec.sql_unjudged(["INQACC 270 1 100 02000"], seams)
    assert "no SQL fault hook in INQACC" in refused and "Db2Faults.at" in refused


def test_the_harness_hands_the_plan_to_either_hook():
    """The CICS harness's sqlFaultPlan reaches the det runtime's hook and the forge's, whichever the port has."""
    src = ec.__file__
    text = Path(src).read_text(encoding="utf-8")
    start = text.index("static boolean sqlFaultPlan(")
    body = text[start : text.index("@Test", start)]
    assert '"{pkg}.cobolrt.sql.DetSql"' in body and '"{pkg}.repository.db2.Db2Faults"' in body
    assert "return hooked || plan.isEmpty();" in body


def _ticket(tmp_path: Path, imports: str):
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "UPDACC.cbl").write_text("       PROCEDURE DIVISION.\n           GOBACK.\n", encoding="utf-8")
    service = tmp_path / "src/main/java/com/acme/service/UpdaccService.java"
    service.parent.mkdir(parents=True, exist_ok=True)
    service.write_text(f"package com.acme.service;\n\n{imports}\npublic class UpdaccService {{\n}}\n", encoding="utf-8")
    skeleton = {"program": {"file": "UPDACC.cbl", "language": "cobol", "program_ids": ["UPDACC"]}, "sections": {}}
    return build_ticket("UPDACC", skeleton, tmp_path, "com.acme", tmp_path / "src", None, [], {}, None)


def test_a_db2_programs_ticket_names_the_hook_and_its_rule(tmp_path):
    before = list(PORTING_RULES)
    db2 = _ticket(tmp_path, "import com.acme.repository.db2.AccountRepository;\n"
                            "import com.acme.repository.db2.Db2Faults;\n")  # fmt: skip
    (rule,) = [r for r in db2["rules"] if "#10482" in r]
    assert 'Db2Faults.at("UPDACC", line)' in rule and "com.acme.repository.db2.Db2Faults" in rule
    assert "copybook's line" in rule and "does not run" in rule
    plain = _ticket(tmp_path, "import com.acme.entity.vsam.AcctRecord;\n")
    assert not [r for r in plain["rules"] if "#10482" in r]  # no Db2: no rule
    assert list(PORTING_RULES) == before  # conditional: the trial's porting-rules hash does not move
    assert db2_fault_rules(["com.acme.repository.db2.Db2Faults2"], "p")[0].count('Db2Faults2.at("P"') == 1
