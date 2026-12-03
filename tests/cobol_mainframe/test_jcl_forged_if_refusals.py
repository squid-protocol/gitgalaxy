"""#4891: what the GENERATED job's IF parser (`JclConditions`) reads, and what it refuses by name.

Expected answers follow IBM's z/OS MVS JCL Reference, IF/THEN/ELSE/ENDIF construct (relational-expression keywords and
operators). Each expression is decided by the forge's own Java, compiled with javac, and by `jcl_flow.evaluate_if`
against the same state, so the generated job and the engine cannot read one expression two ways.

State: step A ended RC=4, step B abended S0C7, step C did not execute.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.core.jcl_flow import JclFlowRefused, StepResult, _Run, evaluate_if
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge_mod

NOT = chr(0xAC)  # the not sign

ANSWERS = {
    f"A.RC {NOT}> 4": True,  # not greater than
    f"A.RC {NOT}> 3": False,
    f"A.RC {NOT}< 4": True,  # not less than
    f"A.RC {NOT}< 5": False,
    f"A.RC{NOT}>4": True,
    f"A.RC {NOT}= 0": True,
    "A.RC NG 4": True,
    "A.RC NL 5": False,
    "B.ABENDCC = S0C7": True,
    "B.ABENDCC EQ S0C7": True,
    "B.ABENDCC NE S0C7": False,
    f"ABENDCC {NOT}= U0001": True,
    "ABEND EQ TRUE": True,
    "ABEND NE TRUE": False,
    "B.ABEND = TRUE": True,
    "A.RUN NE FALSE": True,
    # IBM relational expressions: a step that did not execute makes the relation false
    "C.RC = 0": False,
    "C.RC < 8": False,
    "C.ABEND = FALSE": False,
    f"C.ABEND {NOT}= TRUE": False,
    "C.ABENDCC NE S0C7": False,
    "C.RUN = FALSE": True,
    f"{NOT}C.RUN": True,
    "(A.RC = 4 & B.ABEND) | C.RUN": True,
}

# expression -> what the refusal names
REFUSED = {
    "ABENDCC = 4": "Sxxx",
    "B.ABENDCC = 0C7": "Sxxx",
    "ABENDCC = S0C": "Sxxx",
    "ABENDCC = U100": "Sxxx",
    "ABENDCC = SXYZ": "Sxxx",
    "C.ABENDCC = 12": "Sxxx",
    "ABENDCC > S000": "ABENDCC is compared with",
    f"ABENDCC {NOT}> S000": "ABENDCC is compared with",
    "A.RC = S0C7": "RC is compared with a number",
    "C.RC = TRUE": "RC is compared with a number",
    "RUN": "RUN needs a stepname",
    "ABEND = 1": "TRUE or FALSE",
    "A.RUN = YES": "TRUE or FALSE",
    "ABEND > TRUE": "ABEND",
    "A.RC = 4 & B.ABEND | C.RUN": "mixed",
    "A.RCODE = 0": None,
    "A.RC ?? 0": None,
    "A.RC ^= 0": None,  # not in IBM's operator table
    "A.RC": None,
    "(A.RC = 4": None,
    "A.RC = 4)": None,
    "A.RC = 4 B.RC = 0": None,
}

DRIVER = """package p;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Scanner;

public class Drive {
    public static void main(String[] args) {
        Map<String, Integer> rcs = new LinkedHashMap<>(Map.of("A", 4));
        Map<String, String> abends = new LinkedHashMap<>(Map.of("B", "S0C7"));
        Scanner in = new Scanner(System.in, "UTF-8");
        while (in.hasNextLine()) {
            try {
                System.out.println(JclConditions.holds(in.nextLine(), rcs, abends));
            } catch (IllegalArgumentException refused) {
                System.out.println(refused.getMessage());
            }
        }
    }
}
"""


@pytest.fixture(scope="module")
def forged(tmp_path_factory) -> dict[str, str]:
    """expression -> what the generated `JclConditions.holds` printed for it."""
    if shutil.which("javac") is None or shutil.which("java") is None:
        pytest.skip("no JDK")
    d: Path = tmp_path_factory.mktemp("jclif")
    (d / "JclConditions.java").write_text(forge_mod._RUNTIME["JclConditions"].replace("{pkg}", "p"), "utf-8")
    (d / "Drive.java").write_text(DRIVER, "utf-8")
    compiled = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(d), str(d / "JclConditions.java"), str(d / "Drive.java")],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert compiled.returncode == 0, compiled.stderr
    exprs = [*ANSWERS, *REFUSED]
    ran = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(d), "p.Drive"],
        input="\n".join(exprs) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ran.returncode == 0, ran.stderr
    return dict(zip(exprs, ran.stdout.splitlines(), strict=True))


def _engine_state() -> _Run:
    run = _Run()
    run.names = {"A", "B", "C"}
    run.out = {"A": StepResult("A", "run", rc=4), "B": StepResult("B", "run", abend="S0C7")}
    return run


def test_the_generated_parser_reads_ibms_forms(forged):
    assert {e: forged[e] for e in ANSWERS} == {e: str(v).lower() for e, v in ANSWERS.items()}


def test_the_generated_parser_refuses_by_name_what_it_cannot_read(forged):
    for expr, why in REFUSED.items():
        assert forged[expr].startswith("JCL IF refused: "), (expr, forged[expr])
        assert why is None or why in forged[expr], (expr, forged[expr])


def test_the_engine_reads_and_refuses_the_same_expressions():
    assert {e: evaluate_if(e, _engine_state()) for e in ANSWERS} == ANSWERS
    for expr in REFUSED:
        with pytest.raises(JclFlowRefused):
            evaluate_if(expr, _engine_state())
