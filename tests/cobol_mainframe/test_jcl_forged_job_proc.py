"""#4891: the GENERATED Spring Batch jobs against the PROC level's IBM-written answers (run / bypass, `flow`).

`tests/equivalence/jcl/proc/scenarios.json` was written from IBM's JCL Reference before any evaluator ran on it. Unlike
the sibling forge tests, nothing here builds the `job_steps` facts by hand: the job and its libraries are laid out as a
repository, scanned, read back through `galaxy_ir.job_steps` and forged, and the forge's own `JclConditions` Java decides
each step (the driver is `test_jcl_forged_job_fixture`'s).

A procedure whose member name is in two libraries is not expanded (the JCLLIB ORDER search is not applied on this path):
the forged job holds one step for the call, which names the procedure and refuses to run. `REFUSED` pins those calls; the
test fails if one starts to expand, so the list is the measurement.

The `resolve` answers are covered only for what the calling EXEC states (`COND=` / `PARM=` and their `.procstep` forms),
Symbolic parameters, DD overrides, INCLUDE and which library a call searches are not checked here.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "tools"))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
import test_jcl_forged_job_fixture as level  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge_mod  # noqa: E402

DOC = json.loads((HERE.parent / "equivalence/jcl/proc/scenarios.json").read_text(encoding="utf-8"))
# (job, calling step) -> the procedure the forged job refuses to run
REFUSED = {("LIFJOB", "T1"): "PRC4", ("LIBJOB", "X1"): "PRC1", ("LIBJOB2", "Y1"): "PRC1"}


def _jobs(lines: list[str]) -> dict[str, list[str]]:
    """The level's one listing as one member per job: `job_steps` reads a file as a single job."""
    jobs: dict[str, list[str]] = {}
    name = ""  # lines ahead of the first JOB card
    for line in lines:
        head = line.split()
        if line.startswith("//") and head[1:2] == ["JOB"]:
            name = head[0][2:]
            jobs[name] = []
        jobs.setdefault(name, []).append(line)
    jobs.pop("", None)
    return jobs


def _write(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture(scope="module")
def facts(tmp_path_factory) -> dict[str, dict]:
    """job -> its `job_steps` fact, from a real scan of the level's job and libraries."""
    tmp = tmp_path_factory.mktemp("jclproc")
    repo = tmp / "repo"
    for job, lines in _jobs(DOC["flow_jcl"]).items():
        _write(repo / f"jcl/{job}.jcl", lines)
    for lib, members in DOC["libraries"].items():
        for member, lines in members.items():
            _write(repo / lib / f"{member}.prc", lines)
    ir = load_galaxy_ir(scan_to_db(repo, tmp / "scan"))
    return {j["job"]: j for j in ir.job_steps() if j["file"].startswith("jcl/")}


def _plan(fact: dict):
    """The forge's planned steps of one job, every program given an empty skeleton so it is an application job."""
    inner = [s for c in fact["steps"] for s in [c, *(c.get("expands_to") or [])]]
    progs = sorted({s["program"].upper() for s in inner if s.get("program")})
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in progs}
    forge = forge_mod.BatchForge(
        skeletons, {"sections": {"job_steps": {"facts": [fact]}}}, "com.gitgalaxy", slice1.load_target(None)
    )
    (job,) = forge.jobs
    return forge, job


def test_each_refused_call_is_one_step_that_names_its_procedure(facts):
    got = {}
    for name, fact in facts.items():
        forge, job = _plan(fact)
        for st in job.steps:
            todo = forge._step_todo(st) or ""
            if "not expanded" in todo:
                got[(name, st.jcl)] = todo
    for key, proc in REFUSED.items():
        assert f"calls procedure {proc}, which is not expanded" in got.get(key, ""), (key, sorted(got))
    # the other unexpanded calls are the nested procedures' inner calls, refused the same way
    assert all("not expanded" in t for t in got.values())


@pytest.mark.parametrize("job", ["IFPJOB", "LIFJOB"])
def test_the_generated_config_keeps_every_step_and_refuses_by_name(facts, job):
    forge, planned = _plan(facts[job])
    names = [s["name"] for s in slice1._forged_steps(forge)]
    assert names == [s.jcl for s in planned.steps]
    (cfg,) = (t for src in forge.sources().values() for k, t in src.items() if k.endswith("JobConfig"))
    assert ("calls procedure PRC4, which is not expanded" in cfg) == (job == "LIFJOB")


def _compile(tmp_path: Path) -> Path:
    """The forge's own `JclConditions` and the level driver, compiled; returns the class directory."""
    pkg_dir = tmp_path / "src/com/gitgalaxy/batch"
    pkg_dir.mkdir(parents=True)
    runtime = forge_mod._RUNTIME["JclConditions"]
    (pkg_dir / "JclConditions.java").write_text(runtime.replace("{pkg}", slice1.PKG), "utf-8")
    (pkg_dir / "Drive.java").write_text(level.DRIVER.replace("{pkg}", slice1.PKG), "utf-8")
    classes = tmp_path / "classes"
    classes.mkdir()
    built = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(classes), *map(str, pkg_dir.glob("*.java"))],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert built.returncode == 0, built.stderr
    return classes


@slice1.needs_javac
def test_the_forged_jobs_decide_every_flow_answer_or_refuse_the_call(facts, tmp_path):
    classes = _compile(tmp_path)
    lines, answered, refused = [], [], []
    for sc in DOC["flow"]:
        fact = facts[sc["job"]]
        _, planned = _plan(fact)
        calls = {step for (job, step) in REFUSED if job == sc["job"]}
        if calls:  # the answers name the procedure's steps, which a refused call does not have
            assert {s.jcl for s in planned.steps} >= calls, sc["id"]
            refused.append(sc["id"])
            continue
        assert [s.jcl for s in planned.steps] == list(sc["expect"]), sc["id"]
        forged = [
            {"name": s.jcl, "job_cond": planned.cond, "cond": s.cond, "if_cond": s.if_cond, "if_chain": s.if_chain}
            for s in planned.steps
        ]
        for s in forged:
            s["if_chain"] = [[c if isinstance(c, str) else str(c).lower() for c in row] for row in s["if_chain"]]
        lines.append(level._line(sc["id"], forged, sc["given"]))
        answered.append(sc)
    decided = {row[0]: dict(c.split("=") for c in row[1:]) for row in slice1._drive(classes, lines)}
    assert {sc["id"]: decided[sc["id"]] for sc in answered} == {sc["id"]: sc["expect"] for sc in answered}
    assert (len(answered), refused) == (5, ["ifp-lib-all-zero", "ifp-lib-m1-rc8"])


@pytest.mark.parametrize("answer", ["proc-called-unchanged", "exec-parm-cond-override",
                                    "exec-parm-first-step-only", "exec-cond-every-step"])  # fmt: skip
def test_the_forged_steps_carry_the_calling_exec_parm_and_cond(facts, answer):
    sc = next(s for s in DOC["resolve"] if s["id"] == answer)
    _, planned = _plan(facts[sc["job"]])
    steps = {s.jcl: s for s in planned.steps}
    for key, want in sc["expect"].items():
        call = key.split(".")[0]
        st = steps[key]
        assert (st.program, st.parm) == (want["pgm"], want.get("parm", st.parm)), key
        if "cond" in want:  # the answer names the procedure step; the forged COND names it under its call
            cond = want["cond"]
            if cond and cond.count(",") == 2:
                head, step = cond.rsplit(",", 1)
                cond = f"{head},{call}.{step}"
            assert st.cond == cond, key


CALL = {"step": "R1", "proc": "PP"}
INNER = [{"step": "Q1", "program": "PGMA", "parm": "A"}, {"step": "Q2", "program": "PGMB"}]


@pytest.mark.parametrize(
    "call, inner, why",
    [
        ({"parm": "X", "parm_overrides": [{"step": "Q2", "parm": "Y"}]}, INNER, "both with and without .procstep"),
        ({"cond": "(0,NE)", "cond_overrides": [{"step": "Q2", "cond": "(4,LT)"}]}, INNER, "both with and without"),
        ({"parm_overrides": [{"step": "Q9", "parm": "Y"}]}, INNER, "overrides Q9, which procedure PP has no step"),
        ({"cond": "(0,NE)"}, [{"step": "N1", "proc": "OTHER"}], "which calls procedures"),
        ({"parm": "X"}, [{"step": "Q1", "runner_programs": [{"source": "parm"}]}], "names the program of Q1"),
        ({}, [], "which is not expanded"),
    ],
)
def test_a_call_the_forge_cannot_answer_is_refused_by_name(call, inner, why):
    steps, refused = forge_mod._called_steps({**CALL, **call, "expands_to": inner})
    assert steps is None and why in refused


@slice1.needs_javac
def test_an_if_inside_the_procedure_tests_this_calls_steps(tmp_path):
    inner = [INNER[0], {**INNER[1], "if_cond": "Q1.RC = 0", "if_chain": [[3, "Q1.RC = 0", False]]}]
    steps, _ = forge_mod._called_steps({**CALL, "expands_to": inner})
    assert steps[1]["if_cond"] == "R1.Q1.RC = 0"
    forged = [
        {"name": f"R1.{s['step']}", "job_cond": None, "cond": s["cond"], "if_cond": s["if_cond"],
         "if_chain": [[f"R1.{n}", expr, str(other).lower()] for n, expr, other in s.get("if_chain") or []]}
        for s in steps
    ]  # fmt: skip
    classes = _compile(tmp_path)
    given = {k: {"R1.Q1": {"rc": rc}, "R1.Q2": {"rc": 0}} for k, rc in (("zero", 0), ("eight", 8))}
    rows = slice1._drive(classes, [level._line(k, forged, v) for k, v in given.items()])
    assert {row[0]: row[-1] for row in rows} == {"zero": "R1.Q2=run", "eight": "R1.Q2=bypass"}
