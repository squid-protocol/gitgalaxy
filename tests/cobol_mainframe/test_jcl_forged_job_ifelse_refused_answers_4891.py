"""#4891: the IF / ELSE answer file's `refused` and `not_refused` constructs, each against the FORGED job.

`tests/equivalence/jcl/ifelse/scenarios.json` lists the IF forms its evaluator refuses by name (`refused`) and the forms it
reads although no scenario there asks for them (`not_refused`). `test_jcl_flow_ifelse_case` pins the evaluator and
`test_jcl_forged_job_ifelse` the forge against the 18 scenarios; this file closes the third side. Each listed construct is
a real scan, read back through `galaxy_ir`, then forged:

  * a refused construct makes the forged job refuse WHOLE, by a reason that names it (`jcl_flow.flow_refusal`, shared with
    the engine, so a refused job carries the same sentence in the plan's step TODOs);
  * a `not_refused` construct is planned without a refusal and its IF text reaches the step unchanged;
  * ONE listed construct is NOT refused by the forge: an IF naming a calling stepname whose procedure steps are expanded.
    The engine refuses it when it evaluates (`jcl_flow.evaluate_if`); `flow_refusal` is static and only sees a stepname
    used twice, so the forged job plans it and the generated `JclConditions` reads the calling stepname as a step with no
    return code, which is false: the guarded step is silently bypassed. `KNOWN_GAPS` pins that as the measurement (the test
    fails when the forge starts refusing it, so the list cannot go stale); the fix is a forge change, not made here.

The decision of the accepted forms and of the gap is held to the generated `JclConditions` Java (needs a JDK).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_jcl_forged_job_fixture as fixture  # noqa: E402
import test_jcl_forged_job_proc_refused_answers_4891 as refused_proc  # noqa: E402

ANSWERS = json.loads((HERE.parents[0] / "equivalence/jcl/ifelse/scenarios.json").read_text(encoding="utf-8"))


def _job(*if_lines: str, proc: bool = False) -> dict[str, list[str]]:
    files = {
        "jcl/J.jcl": [
            "//J        JOB 1",
            "//A        EXEC PGM=X",
            "//C        EXEC P" if proc else "//C        EXEC PGM=Y",
            *if_lines,
            "//Z        EXEC PGM=W",
        ]
    }
    if proc:
        files["proc/P.prc"] = ["//P        PROC", "//S        EXEC PGM=V"]
    return files


def _if(expression: str, step: str = "T") -> list[str]:
    return [f"//         IF ({expression}) THEN", f"//{step:<9}EXEC PGM=T", "//         ENDIF"]


# `refused` construct (its text in the answer file) -> (files, a piece of the forge's reason)
REFUSED = {
    "a bare RUN with no stepname": (_job(*_if("RUN")), "RUN"),
    "ABENDCC compared with an ordering operator (> < GE LE NG NL)": (
        _job(*_if("A.ABENDCC > S0C7")),
        "ABENDCC",
    ),
    "ABENDCC compared with a value that is not Sxxx (3 hex) or Uxxxx (4 digits)": (
        _job(*_if("A.ABENDCC = 0C7")),
        "ABENDCC",
    ),
    "AND and OR mixed in one IF without parentheses": (
        _job(*_if("A.RC = 0 & C.RC = 0 | A.RC = 4")),
        "AND and OR",
    ),
}
CALLING = "a calling stepname once its procedure steps are expanded, or stepname.procstepname while they are not"
KNOWN_GAPS = {CALLING: _job(*_if("C.RC = 0"), proc=True)}
# `not_refused` construct -> (files, the IF text the planned step carries)
ACCEPTED = {
    "stepname.procstepname.RC / .RUN / .ABEND on a step inside a procedure": (
        _job(*_if("C.S.RC = 0"), proc=True),
        "C.S.RC = 0",
    ),
    "a bare ABEND or stepname.RUN keyword with no relational operator": (_job(*_if("A.RUN")), "A.RUN"),
    "IF with the not sign written as a glyph": (_job(*_if("¬ A.RC = 0")), "¬ A.RC = 0"),
}


def _whys(planned) -> list[str]:
    return [st.job_refused or st.call_refused or st.symbol_refused or st.refused or "" for st in planned.steps]


def test_the_answer_file_lists_exactly_the_constructs_pinned_here():
    assert [c["construct"] for c in ANSWERS["refused"]] == [*list(REFUSED)[:3], CALLING, *list(REFUSED)[3:]]
    assert set(KNOWN_GAPS) == {CALLING}
    assert [c["construct"] for c in ANSWERS["not_refused"]] == list(ACCEPTED)


@pytest.mark.parametrize("construct", REFUSED)
def test_each_refused_if_construct_refuses_the_forged_job_by_name(tmp_path, construct):
    files, want = REFUSED[construct]
    forge, planned = refused_proc._run(tmp_path, files)
    whys = _whys(planned)
    assert planned.steps and all(want in why for why in whys), (construct, whys)
    for st in planned.steps:  # the TODO the generated job carries states the reason, so it is not silent
        assert (st.job_refused or st.refused) in forge._step_todo(st), construct


@pytest.mark.parametrize("construct", ACCEPTED)
def test_each_accepted_if_construct_is_planned_and_its_text_reaches_the_step(tmp_path, construct):
    files, text = ACCEPTED[construct]
    _forge, planned = refused_proc._run(tmp_path, files)
    assert planned.steps and not any(_whys(planned)), _whys(planned)
    assert any(text in " ".join(row[1] for row in st.if_chain) for st in planned.steps), construct


def test_a_calling_stepname_over_expanded_steps_is_not_refused_by_the_forge_yet(tmp_path):
    """The gap (see the module docstring): planned, no refusal, the IF text on the step as written."""
    _forge, planned = refused_proc._run(tmp_path, KNOWN_GAPS[CALLING])
    assert not any(_whys(planned)), "the forge now refuses it: move the construct to REFUSED"
    guarded = [st for st in planned.steps if any("C.RC = 0" in row[1] for row in st.if_chain)]
    assert [st.jcl for st in guarded] == ["T"]


# JclConditions.holds(expression, rcs, abends): each row is (IF text, step -> RC, step -> abend code, answer). The answers
# are IBM's: RUN is true for a step that started; a bare ABEND means = TRUE; NOT and the not-sign negate; NG is <=.
HOLDS = [
    ("A.RUN", {"A": 0}, {}, "true"),
    ("A.RUN", {}, {}, "false"),
    ("ABEND", {"A": 0}, {"B": "S0C7"}, "true"),
    ("ABEND", {"A": 0}, {}, "false"),
    ("\u00ac A.RC = 0", {"A": 0}, {}, "false"),
    ("\u00ac A.RC = 0", {"A": 4}, {}, "true"),
    ("A.RC \u00ac> 4", {"A": 4}, {}, "true"),
    ("A.RC \u00ac> 4", {"A": 8}, {}, "false"),
    ("C.S.RC = 0", {"C.S": 0}, {}, "true"),
    ("C.S.RC = 0", {"C.S": 4}, {}, "false"),
    # the gap: the calling stepname has no return code of its own, so the relation is false although C.S ended 0
    ("C.RC = 0", {"C.S": 0}, {}, "false"),
]
DRIVER = """package {pkg};

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.LinkedHashMap;
import java.util.Map;

public final class Drive {
    public static void main(String[] a) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        String line;
        while ((line = in.readLine()) != null) {
            String[] f = line.split("\\t", -1);
            Map<String, Integer> rcs = new LinkedHashMap<>();
            Map<String, String> abends = new LinkedHashMap<>();
            for (String p : f[1].split(",")) {
                if (!p.isEmpty()) rcs.put(p.split("=")[0], Integer.parseInt(p.split("=")[1]));
            }
            for (String p : f[2].split(",")) {
                if (!p.isEmpty()) abends.put(p.split("=")[0], p.split("=")[1]);
            }
            String out;
            try {
                out = String.valueOf(JclConditions.holds(f[0], rcs, abends));
            } catch (IllegalArgumentException e) {
                out = "refused";
            }
            System.out.println(out);
        }
    }
}
"""


@fixture.needs_javac
def test_the_generated_conditions_decide_the_accepted_forms_and_the_gap(tmp_path):
    pkg = tmp_path / "src" / "com" / "gitgalaxy" / "batch"
    pkg.mkdir(parents=True)
    (pkg / "JclConditions.java").write_text(
        fixture.slice1.forge_mod._RUNTIME["JclConditions"].replace("{pkg}", fixture.slice1.PKG), "utf-8"
    )
    (pkg / "Drive.java").write_text(DRIVER.replace("{pkg}", fixture.slice1.PKG), "utf-8")
    classes = tmp_path / "classes"
    classes.mkdir()
    built = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(classes), *map(str, pkg.glob("*.java"))],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert built.returncode == 0, built.stderr
    rows = [
        "\t".join([e, ",".join(f"{k}={v}" for k, v in rc.items()), ",".join(f"{k}={v}" for k, v in ab.items())])
        for e, rc, ab, _ in HOLDS
    ]
    ran = subprocess.run(
        [
            "java",
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-cp",
            str(classes),
            f"{fixture.slice1.PKG}.Drive",
        ],
        input="\n".join(rows) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.split() == [want for *_, want in HOLDS]
