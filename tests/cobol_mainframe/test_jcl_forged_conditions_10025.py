"""#10025: the forged batch job's conditions agree with the engine (`jcl_flow`).

Two halves of one class. IF / COND text the engine refuses refuses the forged job too, by the same reason. Text it
accepts is decided the same by the forge's `JclConditions` Java and by `evaluate_if`, for every operator spelling
(the IF/THEN/ELSE/ENDIF construct, z/OS MVS JCL Reference SA23-1385; `==`, `<>` are the engine's extras).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_jcl_forged_job_fixture as fixture  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.jcl_flow import JclFlow, JclFlowRefused, StepResult, _Run, evaluate_if  # noqa: E402

NOT = chr(0xAC)

# id -> (IF expression or None, COND of S2 or None, part of the reason)
REFUSED = {
    "abendcc-ordering": ("S1.ABENDCC > S0C4", None, "ABENDCC is compared with = / NE only"),
    "abendcc-ng": (f"ABENDCC {NOT}> S0C4", None, "ABENDCC is compared with = / NE only"),
    "abendcc-number": ("ABENDCC = 4", None, "ABENDCC is Sxxx"),
    "abendcc-not-a-code": ("ABENDCC = X0C4", None, "ABENDCC is Sxxx"),
    "bare-run": ("RUN", None, "RUN needs a stepname"),
    "run-no-step": ("RUN = TRUE", None, "RUN needs a stepname"),
    "mixed-and-or": ("RC = 0 & RC = 4 | ABEND", None, "AND and OR mixed"),
    "flag-ordering": ("ABEND > TRUE", None, "tested against TRUE or FALSE"),
    "flag-value": ("S1.RUN = YES", None, "tested against TRUE or FALSE"),
    "rc-not-a-number": ("S1.RC = HIGH", None, "RC is compared with a number"),
    "rc-above-4095": ("S1.RC < 4096", None, "from 0 through 4095"),
    "rc-past-a-java-int": ("RC = 99999999999", None, "from 0 through 4095"),
    "cond-code-above-4095": (None, "(4096,LT)", "COND test not understood"),
    "unknown-keyword": ("S1.XYZ = 0", None, "IF relation not understood"),
    "unknown-operator": ("RC XX 0", None, "IF operator not understood"),
    "bang-equals": ("RC != 0", None, "IF expression not understood"),
    "caret": ("RC ^= 0", None, "IF expression not understood"),
    "unclosed": ("(RC = 0", None, "IF expression"),
    "cond-operator": (None, "(0,XX)", "COND test not understood"),
    "cond-nine-tests": (
        None,
        "(" + "(1,EQ)," * 5 + "\n//             " + "(1,EQ)," * 3 + "(1,EQ))",
        "more than 8 COND tests",
    ),
}


@pytest.mark.parametrize(("expr", "cond", "reason"), REFUSED.values(), ids=list(REFUSED))
def test_text_the_engine_refuses_refuses_the_forged_job(tmp_path, expr, cond, reason):
    second = "//S2       EXEC PGM=PROGB" + (f",COND={cond}" if cond else "")
    lines = ["//J        JOB (A),'T'", "//S1       EXEC PGM=PROGA"]
    lines += [f"//C1       IF ({expr}) THEN", second, "//         ENDIF"] if expr else [second]
    text = "\n".join(lines) + "\n"
    (tmp_path / "R.jcl").write_bytes(text.encode("utf-8"))
    with pytest.raises(JclFlowRefused) as refused:
        JclFlow(job_flow.jcl_job_flow(text)).run("J", {})  # refused before any step: no outcome is owed
    assert reason in str(refused.value)
    steps = fixture._forged(["R.jcl"], tmp_path)["J"]
    assert len(steps) == 2
    for step in steps:
        assert "job whose step flow is refused" in step["tasklet"] and reason in step["tasklet"], step["tasklet"]


# S1 ended with RC 4, S2 abended S0C7, S3 did not execute.
STATE = (("S1", 4, None), ("S2", None, "S0C7"), ("S3", None, None))
ORDERING = ["=", "==", "EQ", "NE", f"{NOT}=", "<>", "GT", ">", "GE", ">=", "LT", "<", "LE", "<=", "NG", "NL"]
ORDERING += [f"{NOT}>", f"{NOT}<"]
EQUALITY = ["=", "==", "EQ", "NE", f"{NOT}=", "<>"]


def _accepted() -> list[str]:
    out = [f"{lhs} {op} {n}" for lhs in ("RC", "S1.RC", "S2.RC", "S3.RC") for op in ORDERING for n in (0, 4, 8)]
    flags = ["ABEND", "S1.ABEND", "S2.ABEND", "S3.ABEND", "S1.RUN", "S2.RUN", "S3.RUN"]
    out += [f"{lhs} {op} {v}" for lhs in flags for op in EQUALITY for v in ("TRUE", "FALSE")]
    out += flags + [f"NOT {f}" for f in flags] + [f"{NOT}({f} = FALSE)" for f in flags]
    codes = ("ABENDCC", "S1.ABENDCC", "S2.ABENDCC", "S3.ABENDCC")
    out += [f"{lhs} {op} {c}" for lhs in codes for op in EQUALITY for c in ("S0C7", "U0001")]
    out += ["RC < 4095", "S1.RC NG 4095"]  # the largest return code is still read
    out += ["RC = 4 & ABEND", "RC = 4 AND S3.RUN", "RC = 0 | S2.ABEND", "RC = 0 OR S1.ABEND"]
    out += ["(RC = 0 | RC = 4) & S2.RUN", f"ABEND NE TRUE | S1.RC {NOT}< 4"]
    return out


DRIVER = """package {pkg};

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.LinkedHashMap;
import java.util.Map;

public final class Holds {
    public static void main(String[] a) throws Exception {
        Map<String, Integer> rcs = new LinkedHashMap<>(Map.of("S1", 4));
        Map<String, String> abends = new LinkedHashMap<>(Map.of("S2", "S0C7"));
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        String line;
        while ((line = in.readLine()) != null) {
            System.out.println(JclConditions.holds(line, rcs, abends));
        }
    }
}
"""


@fixture.needs_javac
def test_the_forged_conditions_hold_as_the_engine_does_for_every_operator(tmp_path):
    state = _Run()
    for name, rc, abend in STATE:
        state.names.add(name)
        state.out[name] = StepResult(name, "run" if rc is not None or abend else "bypass", rc=rc, abend=abend)
    exprs = _accepted()
    engine = {e: evaluate_if(e, state) for e in exprs}

    slice1 = fixture.slice1
    (tmp_path / "JclConditions.java").write_text(
        slice1.forge_mod._RUNTIME["JclConditions"].replace("{pkg}", slice1.PKG), "utf-8"
    )
    (tmp_path / "Holds.java").write_text(DRIVER.replace("{pkg}", slice1.PKG), "utf-8")
    classes = tmp_path / "classes"
    classes.mkdir()
    sources = [str(p) for p in tmp_path.glob("*.java")]
    built = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(classes), *sources], capture_output=True, text=True, encoding="utf-8"
    )
    assert built.returncode == 0, built.stderr
    ran = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{slice1.PKG}.Holds"],
        input="\n".join(exprs) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ran.returncode == 0, ran.stderr
    forged = {e: v == "true" for e, v in zip(exprs, ran.stdout.split(), strict=True)}
    assert {e: forged[e] for e in exprs if forged[e] != engine[e]} == {}
