"""#8413 slice 1: IBM-written answers for IF / THEN / ELSE / ENDIF step flow.

`tests/equivalence/jcl/ifelse/` holds FLOW.jcl (four jobs: nested IFs, ABEND / ABENDCC, an IF around a PROC step, IF
with a grouped AND / OR) and scenarios.json. The answers were written from IBM's z/OS MVS JCL Reference (SA23-1385)
BEFORE `gitgalaxy.core.jcl_flow` ran on them; each scenario's `basis` names the rule, and anything the manual does
not state is an ASSUMED entry. The last test reproduces every `expect` with the evaluator.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from gitgalaxy.core import job_flow
from gitgalaxy.core.jcl_flow import JclFlow, JclFlowRefused
from gitgalaxy.core.jcl_proc import JclProcRefused, expand_flow_rows, resolve_job

ROOT = Path(__file__).resolve().parents[2]
CASE = ROOT / "tests" / "equivalence" / "jcl" / "ifelse"
DOC = json.loads((CASE / "scenarios.json").read_text(encoding="utf-8"))
FLOW = job_flow.jcl_job_flow((CASE / "FLOW.jcl").read_text(encoding="latin-1"))


def _steps_by_job() -> dict[str, list[dict]]:
    jobs: dict[str, list[dict]] = {}
    for row in FLOW:
        if row["kind"] == "JOB":
            jobs[row["name"]] = []
            current = row["name"]
        elif row["kind"] == "STEP":
            jobs[current].append(row)
    return jobs


def test_every_line_of_the_jcl_fits_columns_1_to_72():
    for n, ln in enumerate((CASE / "FLOW.jcl").read_text(encoding="latin-1").splitlines(), 1):
        assert len(ln) <= 72, (n, ln)


def test_the_reader_sees_the_four_jobs_and_their_steps_in_order():
    names = {j: [s["step_name"] for s in steps] for j, steps in _steps_by_job().items()}
    assert names == {
        "NESTJOB": ["N1", "N2", "N3", "N4", "N5", "N6", "N7", "N8"],
        "ABNJOB": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"],
        "PRCJOB": ["B1", "B2", "B3", "B4"],
        "CMBJOB": ["C1", "C2", "C3", "C4", "C6", "C5", "C7"],
    }


def test_the_reader_attaches_each_nested_if_and_else_clause_to_its_step():
    ifs = {s["step_name"]: s["if_cond"] for steps in _steps_by_job().values() for s in steps}
    assert ifs["N3"] == "(N1.RC <= 4)"
    assert ifs["N4"] == "(N1.RC <= 4) AND (N3.RC = 0)"
    assert ifs["N5"] == "(N1.RC <= 4) AND NOT (N3.RC = 0)"
    assert ifs["N6"] == "NOT (N1.RC <= 4)"
    assert ifs["A4"] == "NOT (ABEND = TRUE)"
    assert ifs["C3"] == "((C1.RC = 0 & C2.RC = 0) | C1.RC = 4)"


def test_the_if_around_a_proc_call_and_the_cond_steps_are_read_as_written():
    steps = {s["step_name"]: s for steps in _steps_by_job().values() for s in steps}
    assert steps["B2"]["proc"] == "MYPROC" and steps["B2"]["if_cond"] == "(B1.RC = 0)"
    assert [steps[n]["cond"] for n in ("A8", "A9", "B4", "C5", "C7")] == ["EVEN", "ONLY", "EVEN", "(8,LE)", "ONLY"]


def test_each_scenario_answers_every_step_of_its_job_and_gives_input_only_to_steps_that_start():
    jobs = _steps_by_job()
    ids = [s["id"] for s in DOC["scenarios"]]
    assert len(ids) == len(set(ids))
    for sc in DOC["scenarios"]:
        assert list(sc["expect"]) == [s["step_name"] for s in jobs[sc["job"]]], sc["id"]
        assert set(sc["expect"].values()) <= {"run", "bypass"}, sc["id"]
        assert set(sc["given"]) == {n for n, a in sc["expect"].items() if a == "run"}, sc["id"]
        for given in sc["given"].values():
            assert (list(given) == ["rc"] and 0 <= given["rc"] <= 4095) or (
                list(given) == ["abend"] and re.fullmatch(r"S[0-9A-F]{3}|U\d{4}", given["abend"])
            ), (sc["id"], given)
        assert sc["basis"], sc["id"]


def test_the_scenarios_reach_both_branches_of_every_if_clause_and_the_cond_steps():
    for job, steps in (
        ("NESTJOB", "N3 N4 N5 N6 N7 N8"),
        ("ABNJOB", "A3 A4 A5 A6 A7 A9"),
        ("PRCJOB", "B2 B3"),
        ("CMBJOB", "C3 C4 C5 C6 C7"),
    ):
        for step in steps.split():
            seen = {s["expect"][step] for s in DOC["scenarios"] if s["job"] == job}
            assert seen == {"run", "bypass"}, step
    assert {s["expect"]["A8"] for s in DOC["scenarios"] if s["job"] == "ABNJOB"} == {"run"}  # EVEN always runs here


def test_what_the_manual_does_not_state_is_assumed_or_refused_by_name():
    assert [a["id"] for a in DOC["assumed"]] == ["A3", "A5", "A6"]
    assert {r["by"] for r in DOC["refused"]} == {"jcl_flow.evaluate_if"}
    refused = " ".join(r["construct"] for r in DOC["refused"])
    for name in ("bare RUN", "ABENDCC compared", "Uxxxx", "calling stepname", "AND and OR mixed"):
        assert name in refused, name
    unanswered = " ".join(r["construct"] for r in DOC["not_refused"])
    for name in ("procstepname", "bare ABEND", "not sign written"):
        assert name in unanswered, name


def _actions(jcl: str, given: dict, expand: bool = False) -> dict[str, str]:
    rows = job_flow.jcl_job_flow(jcl)
    return JclFlow(expand_flow_rows(rows, "J") if expand else rows).run("J", given).actions


def _if_job(expr: str) -> str:
    return f"//J JOB (A)\n//A EXEC PGM=X\n// IF {expr} THEN\n//B EXEC PGM=Y\n// ENDIF\n"


def test_every_construct_listed_as_refused_is_refused():
    for expr in (
        "(RUN)",
        "(A.ABENDCC > S0C4)",
        "(A.ABENDCC NL S0C4)",
        "(A.ABENDCC = 5)",
        "(A.ABENDCC NE U16)",
        "(A.RC = 0 & A.RC = 1 | A.RC = 2)",
    ):
        with pytest.raises(JclFlowRefused):
            _actions(_if_job(expr), {"A": {"rc": 0}, "B": {"rc": 0}})


def test_what_is_listed_as_not_refused_is_accepted_today():
    """Pins `not_refused`: a change that starts refusing one of these moves its entry with it."""
    ran = {"A": "run", "B": "run"}
    for expr, a in (("A.RUN", {"rc": 0}), ("ABEND", {"abend": "S0C4"}), ("\u00ac(A.RC = 4)", {"rc": 0})):
        assert _actions(_if_job(expr), {"A": a, "B": {"rc": 0}}) == ran, expr
    for expr in ("\u00acABEND", "(A.RC \u00ac= 4)"):
        assert _actions(_if_job(expr), {"A": {"rc": 0}, "B": {"rc": 0}}) == ran, expr
    proc = "//J JOB (A)\n//P PROC\n//S EXEC PGM=X\n// PEND\n//C EXEC P\n"
    for expr, runs in (("(C.S.RC = 0)", True), ("(C.S.RC = 4)", False)):
        jcl = proc + f"// IF {expr} THEN\n//B EXEC PGM=Y\n// ENDIF\n"
        given = {"C.S": {"rc": 0}, **({"B": {"rc": 0}} if runs else {})}
        assert _actions(jcl, given, expand=True)["B"] == ("run" if runs else "bypass"), expr


def test_the_not_sign_with_an_ordering_operator_is_ng_or_nl():
    """IBM's IF operator table: NG is also written \u00ac>, NL also \u00ac<."""
    for expr, runs in (
        ("(A.RC \u00ac> 4)", True),
        ("(A.RC \u00ac> 3)", False),
        ("(A.RC \u00ac< 4)", True),
        ("(A.RC \u00ac< 5)", False),
    ):
        given = {"A": {"rc": 4}, **({"B": {"rc": 0}} if runs else {})}
        assert _actions(_if_job(expr), given)["B"] == ("run" if runs else "bypass"), expr


def test_abendcc_in_either_of_ibms_forms_is_read():
    for abend in ("S0C4", "U0016"):
        given = {"A": {"abend": abend}, "B": {"rc": 0}}
        assert _actions(_if_job(f"(ABENDCC = {abend})"), given)["B"] == "run", abend


_PROC = "//J JOB (A)\n//P PROC\n//S EXEC PGM=X\n// PEND\n//C EXEC P\n"


@pytest.mark.parametrize(
    "tail,expand",
    [
        ("// IF (C.RC = 0) THEN\n//B EXEC PGM=Y\n// ENDIF\n", True),
        ("// IF (C.RUN = TRUE) THEN\n//B EXEC PGM=Y\n// ENDIF\n", True),
        ("//B EXEC PGM=Y,COND=(0,EQ,C)\n", True),
        ("//B EXEC PGM=Y,COND=(0,EQ,C)\n", False),
        ("// IF (C.S.RC = 0) THEN\n//B EXEC PGM=Y\n// ENDIF\n", False),
        ("//B EXEC PGM=Y,COND=(0,EQ,C.S)\n", False),
    ],
)
def test_a_stepname_the_rows_cannot_answer_for_a_procedure_call_is_refused(tail, expand):
    first = "C.S" if expand else "C"
    rows = job_flow.jcl_job_flow(_PROC + tail)
    keep = [r for r in rows if not (r["kind"] == "STEP" and r["in_proc"])]
    rows = expand_flow_rows(rows, "J") if expand else keep
    with pytest.raises(JclFlowRefused):
        JclFlow(rows).run("J", {first: {"rc": 0}, "B": {"rc": 0}})


@pytest.mark.parametrize(
    "order,sets",
    [
        ("('AWS.M2.PROC')", ""),
        ("'AWS.M2.PROC'", ""),
        ("(&HLQ..PROC,'OTHER.LIB')", "//  SET HLQ=AWS.M2\n"),
        ("&LIB", "//  SET LIB='AWS.M2.PROC'\n"),
    ],
)
def test_jcllib_order_reads_apostrophes_and_earlier_set_symbols(order, sets):
    jcl = f"//J JOB (A)\n{sets}//L JCLLIB ORDER={order}\n//C EXEC P\n"
    libraries = {"AWS.M2.PROC": {"P": "//P PROC\n//S EXEC PGM=X\n// PEND\n"}}
    assert list(resolve_job(jcl, libraries, "J")) == ["C.S"]
    rows = expand_flow_rows(job_flow.jcl_job_flow(jcl), "J", jcl, libraries)
    assert [r["step_name"] for r in rows if r["kind"] == "STEP"] == ["C.S"]


@pytest.mark.parametrize(
    "sets,after",
    [("", ""), ("", "//  SET HLQ=AWS.M2\n"), ("//  SET X=AWS\n//  SET HLQ=&X..M2\n", "")],
)
def test_a_jcllib_symbol_with_no_earlier_plain_value_is_refused_by_name(sets, after):
    jcl = f"//J JOB (A)\n{sets}//L JCLLIB ORDER=&HLQ..PROC\n{after}//C EXEC P\n"
    with pytest.raises(JclProcRefused):
        resolve_job(jcl, {}, "J")


def test_the_flow_evaluator_reproduces_every_scenario():
    flow = JclFlow(FLOW)
    for sc in DOC["scenarios"]:
        assert flow.run(sc["job"], sc["given"]).actions == sc["expect"], sc["id"]
