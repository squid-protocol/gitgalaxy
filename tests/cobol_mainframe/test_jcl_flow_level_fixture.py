"""#4891: the level fixture for JCL step flow (EXEC COND, IF / THEN / ELSE / ENDIF).

`tests/equivalence/jcl/fixture/FLOW.jcl` holds three jobs; `scenarios.json` gives, per scenario, each step's return code or
abend and the run / bypass answer. The answers were written from IBM's z/OS MVS JCL Reference (SA23-1385) BEFORE any
evaluator existed (policy 5: level estates first); each scenario's `basis` cites the rule. This file checks the fixture's
shape and that the engine's job-flow reader sees the structure the scenarios assume. `gitgalaxy/core/jcl_flow.py` is the execution model: the last test reproduces every `expect` here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from gitgalaxy.core import job_flow

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "equivalence" / "jcl" / "fixture"
DOC = json.loads((FIXTURE / "scenarios.json").read_text(encoding="utf-8"))
FLOW = job_flow.jcl_job_flow((FIXTURE / "FLOW.jcl").read_text(encoding="utf-8"))


def _steps_by_job() -> dict[str, list[dict]]:
    jobs: dict[str, list[dict]] = {}
    current = None
    for row in FLOW:
        if row["kind"] == "JOB":
            current = row["name"]
            jobs[current] = []
        elif row["kind"] == "STEP":
            jobs[current].append(row)
    return jobs


def test_every_line_of_the_jcl_fits_columns_1_to_72():
    for n, ln in enumerate((FIXTURE / "FLOW.jcl").read_text(encoding="utf-8").splitlines(), 1):
        assert len(ln) <= 72, (n, ln)


def test_the_reader_sees_the_three_jobs_and_their_steps_in_order():
    jobs = _steps_by_job()
    assert {j: [s["step_name"] for s in steps] for j, steps in jobs.items()} == {
        "CONDJOB": ["S1", "S2", "S3", "S4", "S5", "S6"],
        "EVNJOB": ["T1", "T2", "T3"],
        "IFJOB": ["I1", "I2", "I3", "I4", "I5", "I6"],
    }


def test_the_reader_keeps_each_exec_cond_as_written():
    conds = {s["step_name"]: s["cond"] for steps in _steps_by_job().values() for s in steps}
    assert conds["S1"] is None
    assert conds["S2"] == "(4,LT,S1)"
    assert conds["S3"] == "((8,LE,S1),(0,NE,S2))"
    assert conds["S4"] == "(4,GT)"
    assert conds["S5"] == "EVEN"
    assert conds["S6"] == "ONLY"
    assert conds["T2"] == "((4,LT,T1),EVEN)"
    assert conds["T3"] == "((4,LT,T1),ONLY)"


def test_the_reader_attaches_each_if_clause_to_its_step():
    ifs = {s["step_name"]: s["if_cond"] for s in _steps_by_job()["IFJOB"]}
    assert ifs["I1"] is None
    assert ifs["I2"] == "(I1.RC = 0)"
    assert ifs["I3"] == "NOT (I1.RC = 0)"
    assert ifs["I4"] == "(RC > 4 | I2.RC = 4)"
    assert ifs["I5"] == "(ABEND = TRUE)"
    assert ifs["I6"] == "(I3.RUN = FALSE)"


def test_the_reader_binds_the_dds_the_dataset_note_relies_on():
    dds = [(r["step_name"], r["dd_name"], r["dsn"], r["disp"]) for r in FLOW if r["kind"] == "DD"]
    assert dds == [
        ("S1", "OUT", "APP.LEVEL.WORK", "NEW"),
        ("S2", "IN", "APP.LEVEL.WORK", "SHR"),
    ]


def test_each_scenario_answers_every_step_of_its_job_and_gives_input_only_to_steps_that_start():
    jobs = _steps_by_job()
    ids = [s["id"] for s in DOC["scenarios"]]
    assert len(ids) == len(set(ids))
    for sc in DOC["scenarios"]:
        names = [s["step_name"] for s in jobs[sc["job"]]]
        assert list(sc["expect"]) == names, sc["id"]
        assert set(sc["expect"].values()) <= {"run", "bypass"}, sc["id"]
        assert set(sc["given"]) == {n for n, a in sc["expect"].items() if a == "run"}, sc["id"]
        for given in sc["given"].values():
            assert (list(given) == ["rc"] and 0 <= given["rc"] <= 4095) or (
                list(given) == ["abend"] and re.fullmatch(r"S[0-9A-F]{3}|U\d{4}", given["abend"])
            ), (sc["id"], given)
        assert sc["basis"], sc["id"]


def test_the_scenarios_reach_every_branch_the_fixture_exists_to_pin():
    by_id = {s["id"]: s["expect"] for s in DOC["scenarios"]}
    assert {a for s in DOC["scenarios"] if s["job"] == "CONDJOB" for a in [s["expect"]["S2"]]} == {"run", "bypass"}
    assert {s["expect"]["S6"] for s in DOC["scenarios"] if s["job"] == "CONDJOB"} == {"run", "bypass"}  # ONLY
    assert {s["expect"]["S5"] for s in DOC["scenarios"] if s["job"] == "CONDJOB"} == {"run"}  # EVEN, no test coded
    assert {s["expect"]["T2"] for s in DOC["scenarios"] if s["job"] == "EVNJOB"} == {"run", "bypass"}
    for step in ("I2", "I3", "I4", "I5", "I6"):
        assert {s["expect"][step] for s in DOC["scenarios"] if s["job"] == "IFJOB"} == {"run", "bypass"}, step
    # an abend of the first step runs only the steps whose condition names it (COND EVEN / ONLY, IF ABEND)
    assert by_id["cond-s1-abend"]["S4"] == "bypass"
    assert by_id["if-i1-abend"]["I4"] == "bypass"


def test_what_is_not_found_in_ibms_text_is_refused_or_assumed_by_name():
    refused = [r["by"] for r in DOC["refused"]]
    assert refused == [
        "jcl_flow.evaluate_if",
        "jcl_flow.parse_cond",
        "jcl_flow.JclFlow.run",
        "jcl_flow.job_cond_refusal",
    ]
    unanswered = " ".join(r["construct"] for r in DOC["not_refused"])
    assert "JOB statement COND" in " ".join(r["construct"] for r in DOC["refused"])
    for name in ("COND on a step inside", "final completion code", "RESTART", "time expiry"):
        assert name in unanswered, name
    assert [a["id"] for a in DOC["assumed"]] == ["A1", "A2", "A3", "A4"]
    assert "undefined by IBM" in DOC["datasets"].replace("Undefined by IBM", "undefined by IBM")


def test_every_construct_listed_as_refused_is_refused():
    from gitgalaxy.core.jcl_flow import JclFlow, JclFlowRefused, parse_cond

    mixed = "//J JOB (A)\n//A EXEC PGM=X\n// IF (A.RC = 0 & A.RC = 1 | A.RC = 2) THEN\n//B EXEC PGM=Y\n// ENDIF\n"
    with pytest.raises(JclFlowRefused, match="AND and OR mixed"):
        JclFlow(job_flow.jcl_job_flow(mixed)).run("J", {"A": {"rc": 0}})
    nine = "(" + ",".join(["(4,LT)"] * 9) + ")"
    for cond in (nine, "((4,LT),,EVEN)", "(,LT)", "((4,LT),)", "(4,,A)"):
        with pytest.raises(JclFlowRefused):
            parse_cond(cond)


def test_a_job_statement_cond_is_refused_by_name():
    from gitgalaxy.core.jcl_flow import JclFlow, JclFlowRefused

    jcl = "//J JOB (A),COND=(0,LE)\n//A EXEC PGM=X\n//B EXEC PGM=Y\n"
    with pytest.raises(JclFlowRefused, match="JOB statement codes COND=.0,LE."):
        JclFlow(job_flow.jcl_job_flow(jcl)).run("J", {})


def _actions(jcl, given):
    from gitgalaxy.core.jcl_flow import JclFlow

    return JclFlow(job_flow.jcl_job_flow(jcl)).run("J", given).actions


def test_what_is_listed_as_not_refused_is_accepted_today():
    """Pins `not_refused`: a change that starts refusing or reading one of these moves its entry and F4.md with it."""
    two = "//A EXEC PGM=X\n//B EXEC PGM=Y\n"
    in_then = "//J JOB (A)\n//A EXEC PGM=X\n// IF (A.RC = 0) THEN\n//B EXEC PGM=Y,COND=(0,EQ,A)\n// ENDIF\n"
    assert _actions(in_then, {"A": {"rc": 0}}) == {"A": "run", "B": "bypass"}


# --- #10025: a cancel abend (S122 / S222) is refused by name, whatever the later steps code ---

_LATER = {
    "plain": "//B EXEC PGM=Y\n",
    "even": "//B EXEC PGM=Y,COND=EVEN\n",
    "only": "//B EXEC PGM=Y,COND=ONLY\n",
    "even-test": "//B EXEC PGM=Y,COND=((4,LT),EVEN)\n",
    "if-abend": "// IF ABEND THEN\n//B EXEC PGM=Y\n// ENDIF\n",
    "if-not-abend": "// IF (NOT ABEND) THEN\n//B EXEC PGM=Y\n// ENDIF\n",
    "if-abendcc": "// IF (A.ABENDCC = S222) THEN\n//B EXEC PGM=Y\n// ENDIF\n",
    "else": "// IF (A.RC = 0) THEN\n//B EXEC PGM=Y\n// ELSE\n//C EXEC PGM=Z\n// ENDIF\n",
    "last-step": "",
}


@pytest.mark.parametrize("code", ["S122", "S222", "s222"])
@pytest.mark.parametrize("later", _LATER.values(), ids=_LATER)
def test_a_cancel_abend_is_refused_by_name(code, later):
    from gitgalaxy.core.jcl_flow import JclFlowRefused

    with pytest.raises(JclFlowRefused, match=f"step A: {code.upper()} is a cancel abend"):
        _actions("//J JOB (A)\n//A EXEC PGM=X\n" + later, {"A": {"abend": code}})


def test_a_cancel_abend_of_a_step_an_abend_let_run_is_refused():
    from gitgalaxy.core.jcl_flow import JclFlowRefused

    jcl = "//J JOB (A)\n//A EXEC PGM=X\n//B EXEC PGM=Y,COND=EVEN\n"
    with pytest.raises(JclFlowRefused, match="step B: S122"):
        _actions(jcl, {"A": {"abend": "S0C7"}, "B": {"abend": "S122"}})


@pytest.mark.parametrize("code", ["S0C7", "S806", "S322", "U0122", "U0222"])
def test_another_abend_is_still_an_ordinary_one(code):
    """S322 included: the two IBM pages do not name it (job and step time expiry share it)."""
    jcl = "//J JOB (A)\n//A EXEC PGM=X\n//B EXEC PGM=Y,COND=EVEN\n"
    assert _actions(jcl, {"A": {"abend": code}, "B": {"rc": 0}}) == {"A": "run", "B": "run"}


# --- #10025: duplicate stepnames and IF nesting past 15, refused by name by jcl_flow and the forged job alike ---

_HEAD = "//J JOB (A)\n//A EXEC PGM=X\n"


def _flow(jcl, given):
    from gitgalaxy.core.jcl_flow import JclFlow

    return JclFlow(job_flow.jcl_job_flow(jcl)).run("J", given)


def _nested(depth, in_else=False):
    inner = "// ELSE\n//B EXEC PGM=Y\n" if in_else else "//B EXEC PGM=Y\n"
    return _HEAD + "// IF (A.RC = 0) THEN\n" * depth + inner + "// ENDIF\n" * depth


def _forge(*steps):
    """The forged job `J` of steps given as `job_steps` facts (every program is an estate program)."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
    from gitgalaxy.tools.cobol_to_java.java_target import load_target

    progs = {p["program"] for s in steps for p in [s, *s.get("expands_to", [])] if p.get("program")}
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in progs}
    facts = [
        {"file": "j.jcl", "job": "J", "cond": None, "steps": [{**s, "ordinal": n} for n, s in enumerate(steps, 1)]}
    ]
    forge = BatchForge(skeletons, {"sections": {"job_steps": {"facts": facts}}}, "com.gitgalaxy", load_target(None))
    (src,) = forge.sources().values()
    (config,) = (t for k, t in src.items() if k.endswith("JobConfig"))
    return forge.jobs[0].steps, config


def _forge_jcl(jcl):
    rows = job_flow.jcl_job_flow(jcl)
    keys = ("program", "cond", "if_cond", "if_chain", "line")
    return _forge(*({"step": r["step_name"], **{k: r.get(k) for k in keys}} for r in rows if r["kind"] == "STEP"))


def _refusal(jcl, given=None):
    """The reason jcl_flow refuses the job, which the forged job states on every step, running none."""
    from gitgalaxy.core.jcl_flow import JclFlowRefused

    with pytest.raises(JclFlowRefused) as e:
        _flow(jcl, given or {})
    steps, config = _forge_jcl(jcl)
    assert {st.job_refused for st in steps} == {str(e.value)}
    assert config.count("steps.utility(") == len(steps)
    assert "steps.program(" not in config and "steps.ifChain(" not in config
    assert config.count(", null, null, null, ") == len(steps)
    return str(e.value)


@pytest.mark.parametrize("in_else", [False, True])
def test_if_nesting_is_refused_past_ibms_15_levels(in_else):
    ok = {"A": {"rc": 0}} if in_else else {"A": {"rc": 0}, "B": {"rc": 0}}
    assert _flow(_nested(15, in_else), ok).actions == {"A": "run", "B": "bypass" if in_else else "run"}
    steps, config = _forge_jcl(_nested(15, in_else))
    assert not any(st.job_refused for st in steps) and "steps.ifChain(" in config
    assert "maximum of 15 levels" in _refusal(_nested(16, in_else))


@pytest.mark.parametrize("clause", ["", "// ELSE\n"], ids=["then", "else"])
@pytest.mark.parametrize("around_step", [0, 15], ids=["all-empty", "empty-16th"])
def test_assumed_an_if_level_that_encloses_no_step_does_not_count_toward_the_15(around_step, clause):
    """ASSUMED (F4): accepted by jcl_flow and the forged job alike. A change here moves the mark and F4.md with it."""
    opening, endif = "// IF (A.RC = 0) THEN\n", "// ENDIF\n"
    if around_step:  # 15 levels around step B, then a 16th that holds nothing
        jcl = _HEAD + opening * 15 + "//B EXEC PGM=Y\n" + opening + clause + endif * 16
    else:  # 16 levels with no step in any of them
        jcl = _HEAD + opening * 16 + clause + endif * 16 + "//B EXEC PGM=Y\n"
    assert _flow(jcl, {"A": {"rc": 0}, "B": {"rc": 0}}).actions == {"A": "run", "B": "run"}
    steps, _config = _forge_jcl(jcl)
    assert not any(st.job_refused for st in steps)


def test_a_procedures_own_ifs_count_with_those_around_its_call():
    def call(inner):
        proc = [{"step": "P", "program": "Y", "if_chain": [[n, "RC = 0", False] for n in range(inner)]}]
        return _forge(
            {"step": "C", "proc": "PR", "if_chain": [[n, "RC = 0", False] for n in range(8)], "expands_to": proc}
        )

    assert not call(7)[0][0].job_refused
    assert "nested 16 levels" in call(8)[0][0].job_refused


@pytest.mark.parametrize(
    "tail",
    [
        "//C EXEC PGM=Z,COND=(0,NE,A)\n",
        "// IF (A.RC = 0) THEN\n//C EXEC PGM=Z\n// ENDIF\n",
        "// IF (A.RUN) THEN\n//C EXEC PGM=Z\n// ENDIF\n",
        "// IF (A.ABEND = TRUE) THEN\n//C EXEC PGM=Z\n// ENDIF\n",
        "// IF (A.ABENDCC = S0C7) THEN\n//C EXEC PGM=Z\n// ENDIF\n",
    ],
)
def test_a_cond_or_if_naming_a_repeated_stepname_is_refused(tail):
    assert "names A, which is not a unique stepname" in _refusal(_HEAD + "//A EXEC PGM=Y\n" + tail)


def test_a_repeated_procedure_step_or_a_call_name_shared_with_a_step_is_not_unique():
    from gitgalaxy.core.jcl_flow import flow_refusal

    twice = [("C.P", None, [], 0), ("C.P", None, [], 0), ("Z", "(0,NE,C.P)", [], 0)]
    assert "names C.P," in flow_refusal(twice)
    shared = [("C", None, [], 0), ("C.P", None, [], 0), ("Z", None, ["C.P.RC = 0"], 1)]
    assert "names C.P," in flow_refusal(shared)
    two_calls = [("C1.P", None, [], 0), ("C2.P", None, [], 0), ("Z", "(0,NE,C1.P)", ["C2.P.RC = 0"], 1)]
    assert flow_refusal(two_calls) is None
    call = {"proc": "PR", "expands_to": [{"step": "P", "program": "Y"}]}
    steps, _config = _forge(
        {"step": "C", **call}, {"step": "C", **call}, {"step": "Z", "program": "Z", "cond": "(0,NE,C.P)"}
    )
    assert all("names C.P," in st.job_refused for st in steps)


def _expanded_refusal(jcl):
    """The reason jcl_flow refuses `jcl` once its procedure calls are spliced in (no outcome is owed)."""
    from gitgalaxy.core.jcl_flow import JclFlow, JclFlowRefused
    from gitgalaxy.core.jcl_proc import expand_flow_rows

    rows = expand_flow_rows(job_flow.jcl_job_flow(jcl), "J", jcl, {})
    with pytest.raises(JclFlowRefused) as e:
        JclFlow(rows).run("J", {})
    return str(e.value)


_PROC = "//J JOB (A)\n//PR PROC\n//P EXEC PGM=Y\n{more}// PEND\n"


@pytest.mark.parametrize(
    ("more", "body", "name"),
    [
        ("//P EXEC PGM=Z\n", "//C EXEC PR\n//D EXEC PGM=W,COND=(0,NE,C.P)\n", "C.P"),
        ("", "//C EXEC PR\n//C EXEC PR\n//D EXEC PGM=W,COND=(0,NE,C.P)\n", "C.P"),
        ("", "//C EXEC PR\n//C EXEC PR\n// IF (C.P.RC = 0) THEN\n//D EXEC PGM=W\n// ENDIF\n", "C.P"),
        ("", "//C EXEC PGM=X\n//C EXEC PR\n//D EXEC PGM=W,COND=(0,NE,C)\n", "C"),
        ("//P EXEC PGM=Z\n//Q EXEC PGM=Z,COND=(0,NE,P)\n", "//C EXEC PR\n", "C.P"),
    ],
    ids=["twice-in-proc", "call-twice-cond", "call-twice-if", "call-shares-step-name", "proc-step-cond"],
)
def test_a_reference_to_a_repeated_stepname_is_refused_after_expansion(more, body, name):
    assert f"names {name}, which is not a unique stepname" in _expanded_refusal(_PROC.format(more=more) + body)


_TWO_PROCS = "//J JOB (A){job}\n//PR PROC\n//P EXEC PGM=Y\n// PEND\n//QR PROC\n//Q EXEC PGM=Z\n// PEND\n"
_C_TWICE = "//C EXEC PR\n//C EXEC QR\n"


@pytest.mark.parametrize("name", ["C.P", "C.Q", "C.NONE"])
@pytest.mark.parametrize(
    "tail",
    [
        "//D EXEC PGM=W,COND=(0,NE,{})\n",
        "// IF ({}.RC = 0) THEN\n//D EXEC PGM=W\n// ENDIF\n",
        "// IF ({}.RUN) THEN\n//D EXEC PGM=W\n// ENDIF\n",
        "// IF ({}.ABEND = FALSE) THEN\n//D EXEC PGM=W\n// ENDIF\n",
        "// IF ({}.ABENDCC = S0C7) THEN\n//D EXEC PGM=W\n// ENDIF\n",
    ],
    ids=["cond", "if-rc", "if-run", "if-abend", "if-abendcc"],
)
def test_a_calling_stepname_used_for_two_procedures_cannot_be_referenced(tail, name):
    jcl = _TWO_PROCS.format(job="") + _C_TWICE + tail.format(name)
    assert f"names {name}, which is not a unique stepname" in _expanded_refusal(jcl)


def test_a_calling_stepname_used_for_two_procedures_runs_when_nothing_names_it():
    from gitgalaxy.core.jcl_flow import JclFlow
    from gitgalaxy.core.jcl_proc import expand_flow_rows

    jcl = _TWO_PROCS.format(job="") + _C_TWICE + "//E EXEC PR\n//D EXEC PGM=W,COND=(0,NE,E.P)\n"
    rows = expand_flow_rows(job_flow.jcl_job_flow(jcl), "J", jcl, {})
    got = JclFlow(rows).run("J", {n: {"rc": 0} for n in ("C.P", "C.Q", "E.P", "D")})
    assert set(got.actions.values()) == {"run"}
    assert {r["step_name"] for r in rows if r.get("repeated_call")} == {"C.P", "C.Q"}


@pytest.mark.parametrize("restart", ["C.P", "C.Q"])
def test_a_restart_naming_a_calling_stepname_used_twice_is_refused(restart):
    from gitgalaxy.core.jcl_restart import JclRestartRefused, restart_flow

    jcl = _TWO_PROCS.format(job=f",RESTART={restart}") + _C_TWICE
    with pytest.raises(JclRestartRefused, match="is not unique"):
        restart_flow(job_flow.jcl_job_flow(jcl), "J", {}, text=jcl, libraries={})


@pytest.mark.parametrize(
    "steps",
    [
        _C_TWICE + "//B EXEC PGM=X\n//D EXEC PGM=W,COND=(0,NE,C.P)\n",
        "//A EXEC PGM=X\n//A EXEC PGM=Y\n//B EXEC PGM=X\n//D EXEC PGM=W,COND=(0,NE,A)\n",
    ],
    ids=["call-twice", "step-twice"],
)
def test_skipping_the_repeated_steps_on_restart_does_not_make_the_name_unique(steps):
    from gitgalaxy.core.jcl_flow import JclFlowRefused
    from gitgalaxy.core.jcl_restart import restart_flow

    jcl = _TWO_PROCS.format(job=",RESTART=B") + steps
    with pytest.raises(JclFlowRefused, match="not a unique stepname"):
        restart_flow(job_flow.jcl_job_flow(jcl), "J", {}, text=jcl, libraries={})


def test_a_spliced_steps_cond_text_is_checked_before_any_step_runs():
    jcl = _PROC.format(more="//Q EXEC PGM=Z,COND=(4096,LT)\n") + "//C EXEC PR\n"
    assert "step C.Q: COND test not understood" in _expanded_refusal(jcl)


def test_if_nesting_around_a_procedure_call_is_refused_past_15_after_expansion():
    from gitgalaxy.core.jcl_flow import JclFlow
    from gitgalaxy.core.jcl_proc import expand_flow_rows

    def nest(depth):
        opening = "// IF (A.RC = 0) THEN\n" * depth
        return _PROC.format(more="") + "//A EXEC PGM=X\n" + opening + "//C EXEC PR\n" + "// ENDIF\n" * depth

    rows = expand_flow_rows(job_flow.jcl_job_flow(nest(15)), "J", nest(15), {})
    ran = JclFlow(rows).run("J", {"A": {"rc": 0}, "C.P": {"rc": 0}})
    assert ran.actions == {"A": "run", "C.P": "run"}
    assert "nested 16 levels" in _expanded_refusal(nest(16))


def test_each_unnamed_call_of_a_procedure_reads_its_own_steps():
    jcl = _PROC.format(more="//Q EXEC PGM=Z,COND=(7,LT,P)\n") + "// EXEC PR\n// EXEC PR\n"
    from gitgalaxy.core.jcl_flow import JclFlow
    from gitgalaxy.core.jcl_proc import expand_flow_rows

    rows = expand_flow_rows(job_flow.jcl_job_flow(jcl), "J")
    given = {"1UNNAMED.P": {"rc": 8}, "2UNNAMED.P": {"rc": 0}, "2UNNAMED.Q": {"rc": 0}}
    got = JclFlow(rows).run("J", given)
    assert {k: v.action for k, v in got.steps.items()} == {
        "1UNNAMED.P": "run",
        "1UNNAMED.Q": "bypass",
        "2UNNAMED.P": "run",
        "2UNNAMED.Q": "run",
    }


def test_a_repeated_stepname_nothing_names_keeps_every_outcome():
    twice = _HEAD + "//A EXEC PGM=Y\n//C EXEC PGM=Z,COND=(4,LE)\n"
    # the first A's RC=8 satisfies the bare COND although the later A ends RC=0
    got = _flow(twice, {"A#1": {"rc": 8}, "A#2": {"rc": 0}})
    assert got.actions == {"A": "run", "C": "bypass"} and got.highest_rc == 8
    assert {k: s.rc for k, s in got.occurrences.items()} == {"A#1": 8, "A#2": 0}
    assert _flow(twice, {"A": {"rc": 0}, "C": {"rc": 0}}).actions == {"A": "run", "C": "run"}
    # an abend is not erased by a later step of the same name that is bypassed
    abend = _HEAD + "//A EXEC PGM=Y\n// IF ABEND THEN\n//C EXEC PGM=Z\n// ENDIF\n"
    got = _flow(abend, {"A#1": {"abend": "S0C7"}, "C": {"rc": 0}})
    assert got.actions == {"A": "run", "C": "run"} and got.steps["A"].abend == "S0C7"
    unnamed = "//J JOB (A)\n// EXEC PGM=X\n// EXEC PGM=Y\n//C EXEC PGM=Z,COND=(4,LE)\n"
    assert _flow(unnamed, {"#1": {"rc": 8}, "#2": {"rc": 0}}).actions[None] == "run"
    # a unique stepname may still be named in a job that repeats another
    named = _HEAD + "//B EXEC PGM=Y\n//B EXEC PGM=Y\n//C EXEC PGM=Z,COND=(0,EQ,A)\n"
    assert _flow(named, {"A": {"rc": 0}, "B": {"rc": 0}}).actions["C"] == "bypass"


def test_the_forged_job_keys_each_repeated_step_apart():
    steps, config = _forge_jcl(_HEAD + "//A EXEC PGM=Y\n//C EXEC PGM=Z\n")
    assert [st.name for st in steps] == ["A#1", "A#2", "C"] and not any(st.job_refused for st in steps)
    for name in ("A#1", "A#2", "C"):  # step name and the RC / abend key are the same, unique, text
        assert f'("{name}", "{name}", ' in config


def test_the_flow_evaluator_reproduces_every_scenario():
    from gitgalaxy.core.jcl_flow import JclFlow

    flow = JclFlow(FLOW)
    for sc in DOC["scenarios"]:
        assert flow.run(sc["job"], sc["given"]).actions == sc["expect"], sc["id"]


# --- #8413 tier 1: IF / THEN / ELSE / ENDIF beyond the first fixture (IFFLOW.jcl, ifflow_scenarios.json) ---

IF_DOC = json.loads((FIXTURE / "ifflow_scenarios.json").read_text(encoding="utf-8"))
IF_FLOW = job_flow.jcl_job_flow((FIXTURE / "IFFLOW.jcl").read_text(encoding="utf-8"))


def _if_steps_by_job() -> dict[str, list[str]]:
    jobs: dict[str, list[str]] = {}
    current = None
    for row in IF_FLOW:
        if row["kind"] == "JOB":
            current = row["name"]
            jobs[current] = []
        elif row["kind"] == "STEP":
            jobs[current].append(row["step_name"])
    return jobs


def test_ifflow_every_line_of_the_jcl_fits_columns_1_to_72():
    for n, ln in enumerate((FIXTURE / "IFFLOW.jcl").read_text(encoding="utf-8").splitlines(), 1):
        assert len(ln) <= 72, (n, ln)


def test_ifflow_scenarios_cite_a_basis_and_use_valid_outcomes():
    jobs = _if_steps_by_job()
    assert IF_DOC["issue"] == 8413
    ids = [s["id"] for s in IF_DOC["scenarios"]]
    assert len(ids) == len(set(ids)) == 28
    assert {s["job"] for s in IF_DOC["scenarios"]} == {"NESTJOB", "ABNJOB", "NOTJOB", "PRC5JOB", "PRC6JOB", "MIXJOB"}
    for sc in IF_DOC["scenarios"]:
        assert sc["basis"], sc["id"]
        assert set(sc["expect"].values()) <= {"run", "bypass"}, sc["id"]
        assert set(sc["given"]) == {n for n, a in sc["expect"].items() if a == "run"}, sc["id"]
        for given in sc["given"].values():
            assert (list(given) == ["rc"] and 0 <= given["rc"] <= 4095) or (
                list(given) == ["abend"] and re.fullmatch(r"S[0-9A-F]{3}|U\d{4}", given["abend"])
            ), (sc["id"], given)
        if not sc["job"].startswith("PRC"):
            assert list(sc["expect"]) == jobs[sc["job"]], sc["id"]
    assert [a["id"] for a in IF_DOC["assumed"]] == ["B1", "B2"]
    assert len(IF_DOC["refused"]) == 6


def test_ifflow_reader_nests_if_and_else_into_each_steps_condition():
    ifs = {r["step_name"]: r["if_cond"] for r in IF_FLOW if r["kind"] == "STEP"}
    assert ifs["N1"] is None
    assert all(ifs[s] for s in ("A2", "A4", "A5", "A6", "A7", "T2", "M3", "M4", "M5"))
    assert ifs["A4"].startswith("NOT ")  # ELSE of the first IF
    assert " AND " in ifs["A6"]  # ELSE of the second IF, then the nested IF


def test_ifflow_the_flat_reader_rows_do_not_expand_a_proc_call():
    # The reader alone lists a PROC definition's steps at top level; `jcl_proc.expand_flow_rows` makes them CALL.PROCSTEP.
    seen = {r["step_name"] for r in IF_FLOW if r["kind"] == "STEP"}
    for sc in IF_DOC["scenarios"]:
        if sc["job"].startswith("PRC"):
            assert not set(sc["given"]) <= seen, sc["id"]


def test_ifflow_the_evaluator_matches_every_ibm_answer():
    from gitgalaxy.core.jcl_flow import JclFlow
    from gitgalaxy.core.jcl_proc import expand_flow_rows

    for sc in IF_DOC["scenarios"]:
        rows = expand_flow_rows(IF_FLOW, sc["job"]) if sc["job"].startswith("PRC") else IF_FLOW
        assert JclFlow(rows).run(sc["job"], sc["given"]).actions == sc["expect"], sc["id"]


def test_ifflow_an_if_construct_is_evaluated_once():
    # IBM Example 9: ABNJOB's first IF is true at A2; A2 then abends, A3 still runs and the ELSE step A4 stays bypassed.
    chain = {r["step_name"]: r.get("if_chain") for r in IF_FLOW if r["kind"] == "STEP"}
    assert chain["N1"] is None
    assert chain["A2"][0][0] == chain["A3"][0][0] == chain["A4"][0][0]
    assert [c[2] for c in (chain["A2"][0], chain["A4"][0])] == [False, True]
    assert chain["A6"][1][2] is False and chain["A6"][0][2] is True  # nested IF inside an ELSE
