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
    public static void main(String[] a) throws Exception {  // any argument: no step has abended
        Map<String, Integer> rcs = new LinkedHashMap<>(Map.of("S1", 4));
        Map<String, String> abends = new LinkedHashMap<>(Map.of("S2", "S0C7"));
        if (a.length > 0) {
            abends.clear();
        }
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        String line;
        while ((line = in.readLine()) != null) {
            try {
                System.out.println(JclConditions.holds(line, rcs, abends));
            } catch (IllegalArgumentException refused) {
                System.out.println("refused");
            }
        }
    }
}
"""


def _engine_state(abended: bool = True) -> _Run:
    state = _Run()
    for name, rc, abend in STATE:
        abend = abend if abended else None
        state.names.add(name)
        state.out[name] = StepResult(name, "run" if rc is not None or abend else "bypass", rc=rc, abend=abend)
    return state


def _forged_holds(tmp_path: Path, exprs: list[str], *args: str) -> dict[str, str]:
    """What the forged `JclConditions.holds` prints for each expression: true, false or refused."""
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
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{slice1.PKG}.Holds", *args],
        input="\n".join(exprs) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ran.returncode == 0, ran.stderr
    return dict(zip(exprs, ran.stdout.split(), strict=True))


@fixture.needs_javac
def test_the_forged_conditions_hold_as_the_engine_does_for_every_operator(tmp_path):
    state = _engine_state()
    exprs = _accepted()
    engine = {e: str(evaluate_if(e, state)).lower() for e in exprs}
    forged = _forged_holds(tmp_path, exprs)
    assert {e: forged[e] for e in exprs if forged[e] != engine[e]} == {}


def _refused_abendcc() -> list[str]:
    """Every ABENDCC relation the engine refuses by its text: operator (ordering, unknown, none) or value."""
    out = []
    for lhs in ("ABENDCC", "S1.ABENDCC", "S2.ABENDCC", "S3.ABENDCC"):
        out += [f"{lhs} {op} S0C7" for op in ORDERING if op not in EQUALITY]
        values = ("4", "X0C7", "S0C", "S0C77", "SXYZ", "U001", "U00001", "UABCD", "TRUE")
        out += [f"{lhs} {op} {v}" for op in EQUALITY for v in values]
        out += [lhs, f"{lhs} =", f"{lhs} XX S0C7"]
    return out


@fixture.needs_javac
@pytest.mark.parametrize("abended", [True, False], ids=["after-an-abend", "no-abend"])
def test_the_forged_conditions_refuse_the_abendcc_relations_the_engine_refuses(tmp_path, abended):
    exprs = _refused_abendcc()
    for expr in exprs:
        with pytest.raises(JclFlowRefused):
            evaluate_if(expr, _engine_state(abended))
    forged = _forged_holds(tmp_path, exprs, *([] if abended else ["no-abend"]))
    assert {e: v for e, v in forged.items() if v != "refused"} == {}


# Text refused on a direct call, by class: id -> expressions. Forged jobs never pass it (`flow_refusal`).
REFUSED_DIRECT = {
    "flag-operator": [
        f"{lhs} {op} TRUE"
        for lhs in ("ABEND", "S1.ABEND", "S3.ABEND", "S1.RUN")
        for op in [*(o for o in ORDERING if o not in EQUALITY), "XX", "TRUE"]
    ],
    "flag-value": [
        f"{lhs} {op} {v}"
        for lhs in ("ABEND", "S2.ABEND", "S3.ABEND", "S2.RUN")
        for op in EQUALITY
        for v in ("YES", "0", "TRUEX", "S0C7")
    ]
    + [f"{lhs} {op}" for lhs in ("ABEND", "S2.RUN") for op in EQUALITY],
    "bare-run": ["RUN", "NOT RUN", f"{NOT}RUN", "RUN = TRUE", "RUN NE FALSE", "(RUN)", "RUN & ABEND"],
    "unknown-character": [
        *(f"RC {op} 0" for op in ("!=", "^=", "~=", "!", "^")),
        *(f"ABEND {op} TRUE" for op in ("!=", "^=")),
        *("!ABEND", "^ABEND", "RC = 4 && ABEND ?", "RC = 4, ABEND", "S1-RC = 4", "RC = -1", "[RC = 4]"),
    ],
    "mixed-and-or": [f"RC = 4 {a} ABEND {o} S1.RUN" for a, o in (("&", "|"), ("AND", "OR"), ("|", "AND"), ("OR", "&"))]
    + ["(RC = 0 & ABEND | S1.RUN)", "NOT (RC = 4) | ABEND & ABEND"],
    "unclosed": ["(RC = 0", "((RC = 0)", "(ABEND", "NOT (S1.RUN", "(RC = 0 ABEND"],
    "trailing": ["RC = 0)", "(RC = 0))", "RC = 0 RC = 4", "ABEND = TRUE FALSE", "S1.RUN (ABEND)", "RC = 4 NOT ABEND"],
    "truncated": ["RC", "S1.RC", "RC =", "S1.RC GT", "RC = 4 &", "ABEND |", "NOT", NOT, "()", "("],
    "rc-value": [f"{lhs} = {v}" for lhs in ("RC", "S3.RC") for v in ("4096", "99999999999", "HIGH", "TRUE", "4.0")],
    "unknown-keyword": ["S1.XYZ = 0", "S1.XYZ", "XRC = 0", "S1.XRUN", "XABEND = TRUE", "S1.XABENDCC = S0C7", "TRUE"],
    "not-an-operator": [f"RC {op} 0" for op in ("XX", "=>", "=<", "NOT", NOT, "&")],
}


@fixture.needs_javac
@pytest.mark.parametrize("abended", [True, False], ids=["after-an-abend", "no-abend"])
def test_the_forged_conditions_refuse_every_text_the_engine_refuses(tmp_path, abended):
    exprs = [e for group in REFUSED_DIRECT.values() for e in group]
    exprs = list(dict.fromkeys(exprs))
    for expr in exprs:
        with pytest.raises(JclFlowRefused):
            evaluate_if(expr, _engine_state(abended))
    forged = _forged_holds(tmp_path, exprs, *([] if abended else ["no-abend"]))
    assert {e: v for e, v in forged.items() if v != "refused"} == {}


@fixture.needs_javac
def test_the_forged_conditions_read_the_accepted_spellings_as_the_engine_does(tmp_path):
    """The neighbours of the refused text: lower-case keywords, no blanks, nesting, `NOT` forms and leading zeros."""
    exprs = ["rc = 4 and S1.run", "S2.abendcc = s0c7", "abend = false", "RC=4&ABEND", f"{NOT}ABEND", f"{NOT}S1.RUN"]
    exprs += ["((RC = 0 | RC = 4) & (ABEND | S3.RUN))", "NOT NOT ABEND", "RC = 0004", "(S1.RUN) | (S3.RUN)"]
    state = _engine_state()
    forged = _forged_holds(tmp_path, exprs)
    assert forged == {e: str(evaluate_if(e, state)).lower() for e in exprs}
