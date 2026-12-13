"""#4891: the GENERATED Spring Batch jobs against the PROC level's IBM-written answers (run / bypass, `flow`).

`tests/equivalence/jcl/proc/scenarios.json` was written from IBM's JCL Reference before any evaluator ran on it. Unlike
the sibling forge tests, nothing here builds the `job_steps` facts by hand: the job and its libraries are laid out as a
repository, scanned, read back through `galaxy_ir.job_steps` and forged, and the forge's own `JclConditions` Java decides
each step (the driver is `test_jcl_forged_job_fixture`'s).

A procedure or group whose member name is in two libraries is taken from the first library of the job's JCLLIB ORDER
that holds it, a library being a directory named for it. `REFUSED` pins the calls the forge does not expand: the forged
job holds one step for each, which names the procedure and cannot run; the list is empty, and the test fails if a call
here stops expanding.

Every `resolve` answer (program, PARM, COND, DD datasets of each step) either agrees with the forged job or is
refused by name. This path applies a call's symbolic parameters (EXEC value over PROC default over job SET) to PARM,
DSN, PGM (never a runner's), COND, DISP and SYSOUT class, searches JCLLIB ORDER, splices a job-level INCLUDE group of SET,
OUTPUT, DD and EXEC statements (a DD joins the step above it; not a group inside a procedure, nor one whose SET precedes
a procedure call it holds), flattens nested
procedure calls (each level with its own values; not with a SET or IF inside them) and carries no DD
override that names no dataset: `RESOLVE_REFUSED` pins which answers that costs, and why. A refusal is about the call (or, for INCLUDE, the job), not a claim that the answer would differ.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "tools"))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
import test_jcl_forged_job_fixture as level  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.core import jcl_gdg  # noqa: E402
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge_mod  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_worklist import classify  # noqa: E402

DOC = json.loads((HERE.parent / "equivalence/jcl/proc/scenarios.json").read_text(encoding="utf-8"))
# (job, calling step) -> the procedure the forged job refuses to run
REFUSED: dict[tuple[str, str], str] = {}


# resolve id -> a piece of the refusal the forged job states for it
_INCLUDE, _NESTED_SET = "uses INCLUDE MEMBER=", "holds a SET statement"
_NO_DSN = "with a statement that names none"
# reason -> the resolve ids refused for it
_REFUSED_FOR = [
    # a SET inside a procedure that calls another: which levels it reaches is not carried
    (_NESTED_SET, "proc-set-reaches-a-nested-procedure"),
]
RESOLVE_REFUSED = {name: reason for reason, names in _REFUSED_FOR for name in names.split()}


def _jobs(lines: list[str]) -> dict[str, list[str]]:
    """The level's one listing as one member per job (the way its jobs were measured)."""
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
def scanned(tmp_path_factory):
    """The IR of a real scan of the level's job and libraries."""
    tmp = tmp_path_factory.mktemp("jclproc")
    repo = tmp / "repo"
    for job, lines in _jobs(DOC["flow_jcl"]).items():
        _write(repo / f"jcl/{job}.jcl", lines)
    for lib, members in DOC["libraries"].items():
        for member, lines in members.items():
            _write(repo / lib / f"{member}.prc", lines)
    ir = load_galaxy_ir(scan_to_db(repo, tmp / "scan"))
    ir.source_root = repo  # JCLLIB ORDER and INCLUDE groups are read from the source
    return ir


@pytest.fixture(scope="module")
def facts(scanned) -> dict[str, dict]:
    """job -> its `job_steps` fact."""
    return {j["job"]: j for j in scanned.job_steps() if j["file"].startswith("jcl/")}


@pytest.fixture(scope="module")
def dds(scanned) -> list[dict]:
    return scanned.job_dds()


def _plan(fact: dict, dds: list[dict] | None = None, sysin: list[dict] | None = None):
    """The forge's planned steps of one job, every program given an empty skeleton so it is an application job."""
    inner = [s for c in fact["steps"] for s in [c, *(c.get("expands_to") or [])]]
    progs = sorted({s["program"].upper() for s in inner if s.get("program")})
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in progs}
    mine = [d for d in dds or [] if d["file"] == fact["file"]]
    sections = {"job_steps": {"facts": [fact]}, "job_dds": {"facts": mine}}
    sections["job_sysin"] = {"facts": [d for d in sysin or [] if d["file"] == fact["file"]]}
    forge = forge_mod.BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    (job,) = forge.jobs
    return forge, job


def test_each_refused_call_is_one_step_that_names_its_procedure(facts):
    got = {}
    for name, fact in facts.items():
        forge, job = _plan(fact)
        for st in job.steps:
            if "not expanded" in (st.refused or ""):  # a refused job's TODO states the job's reason instead
                got[(name, st.jcl)] = st.refused
    for key, proc in REFUSED.items():
        assert f"calls procedure {proc}, which is not expanded" in got.get(key, ""), (key, sorted(got))
    assert set(got) == set(REFUSED), got  # the nested procedures' inner calls are expanded


@pytest.mark.parametrize("job", ["IFPJOB", "LIFJOB"])
def test_the_generated_config_keeps_every_step_and_refuses_by_name(facts, job):
    forge, planned = _plan(facts[job])
    names = [s["name"] for s in slice1._forged_steps(forge)]
    assert names == [s.jcl for s in planned.steps]
    (cfg,) = (t for src in forge.sources().values() for k, t in src.items() if k.endswith("JobConfig"))
    assert "which is not expanded" not in cfg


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
    assert (len(answered), refused) == (7, [])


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


def _differences(st, call: str, want: dict) -> list:
    """How one forged step differs from the resolve answer for it."""
    got = {"pgm": st.program, "dd": [(d["dd"], d["dsn"]) for d in st.dds if d.get("dsn")]}
    expected = {"pgm": want["pgm"], "dd": list(want.get("dd", {}).items())}
    if "parm" in want:
        got["parm"], expected["parm"] = st.parm, want["parm"]
    if "cond" in want:  # the answer names the procedure step; the forged COND names it under its call
        got["cond"], expected["cond"] = (st.cond or "").replace(f"{call}.", "") or None, want["cond"]
    return [] if got == expected else [(st.jcl, got, expected)]


@pytest.mark.parametrize("sc", DOC["resolve"], ids=lambda sc: sc["id"])
def test_every_resolve_answer_agrees_or_is_refused_by_name(facts, dds, sc):
    forge, planned = _plan(facts[sc["job"]], dds)
    steps = {s.jcl: s for s in planned.steps}
    refused = [s.job_refused for s in planned.steps if s.job_refused]
    wrong: list = []
    if not refused:  # a refused job runs nothing, so none of its steps is compared
        mine = {k: s for k, s in steps.items() if k == sc["call"] or k.startswith(sc["call"] + ".")}
        refused = [why for s in mine.values() if (why := s.call_refused or s.symbol_refused or s.refused)]
        for s in mine.values():
            if why := s.call_refused or s.symbol_refused or s.refused:
                assert why in forge._step_todo(s), s.jcl
            elif s.jcl in sc["expect"]:
                wrong += _differences(s, sc["call"], sc["expect"][s.jcl])
            else:
                wrong.append(f"{s.jcl}: not a step of the answer")
        if not refused:  # a step of the answer the forge lacks is allowed only on a refused call
            wrong += [f"{k}: missing" for k in sc["expect"] if k not in mine]
    assert not wrong
    reason = RESOLVE_REFUSED.get(sc["id"])
    assert bool(refused) == bool(reason), refused
    assert all(reason in why for why in refused), refused


def test_every_call_of_the_symbol_job_runs_its_program(facts, dds):
    forge, planned = _plan(facts["SYMJOB"], dds)
    assert any("." in s.jcl for s in planned.steps)
    assert not any(s.call_refused or s.symbol_refused for s in planned.steps)
    (cfg,) = (t for src in forge.sources().values() for k, t in src.items() if k.endswith("JobConfig"))
    assert "unsubstituted" not in cfg and cfg.count("steps.program(") == len(planned.steps)


# #4891: one call of the library procedure CAT each. case -> (the job's lines, the procedure's lines after PROC,
# the (PARM, DSN) the program gets, or None when the call must be refused)
_ECHO = ["//C        EXEC PGM=PGMC,PARM='&HLQ'", "//IN       DD DSN=&HLQ..IN,DISP=SHR"]
CALLS = {
    "exec_over_default": (["//S1 EXEC CAT,HLQ=CALLER"], "HLQ=DFLT", _ECHO, ("CALLER", "CALLER.IN")),
    "default_over_set": (["// SET HLQ=FROMSET", "//S1 EXEC CAT"], "HLQ=DFLT", _ECHO, ("DFLT", "DFLT.IN")),
    "set_when_no_default": (["// SET HLQ=FROMSET", "//S1 EXEC CAT"], "", _ECHO, ("FROMSET", "FROMSET.IN")),
    # nothing below may fall back to a lower layer, or run a name this path cannot form
    "unassigned_exec_value": (["//S1 EXEC CAT,HLQ=&NOPE"], "HLQ=DFLT", _ECHO, None),
    "value_with_a_blank": (["//S1 EXEC CAT,HLQ='A B'"], "HLQ=DFLT", _ECHO, None),
    "qualifier_too_long": (["//S1 EXEC CAT,HLQ=NINECHARS"], "HLQ=DFLT", _ECHO, None),
    "set_in_the_procedure": (["//S1 EXEC CAT"], "HLQ=DFLT", ["//         SET HLQ=INNER", *_ECHO], None),
}  # fmt: skip


@pytest.mark.parametrize("case", CALLS)
def test_a_call_binds_its_symbols_or_is_refused(tmp_path, case):
    job, defaults, body, want = CALLS[case]
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", *job])
    _write(repo / "proc/CAT.prc", [f"//CAT      PROC {defaults}".rstrip(), *body])
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    (fact,) = (j for j in ir.job_steps() if j["file"].startswith("jcl/"))
    forge, planned = _plan(fact, ir.job_dds())
    (st,) = planned.steps
    why = st.call_refused or st.symbol_refused or st.refused
    if want is None:
        assert why and why in forge._step_todo(st), case
    else:
        assert (why, st.parm, [d["dsn"] for d in st.dds]) == (None, want[0], [want[1]])


# #4891: PGM, DD DSN and generation, DISP, SYSOUT class and COND of a called procedure's step. The procedure is
# shaped like an assemble job: its PROC defaults name the program and the output class.
_BUILD_PROC = [
    "//BUILD    PROC ASM=ASMPGM,OUTC=A,ST=NEW,END=CATLG,GEN=+1,RC=4",
    "//ASM      EXEC PGM=&ASM,COND=(&RC,LT)",
    "//OUT      DD DSN=A.GDG(&GEN),DISP=(&ST,&END)",
    "//PRT      DD SYSOUT=&OUTC",
]
# case -> (the call's operands, the (program, cond, dsn, generation, disp, disp_normal, class) it runs, or the
# symbol the refusal names)
_PGM_RAN = ("ASMPGM", "(4,LT)", "A.GDG", "+1", "NEW", "CATLG", "A")
FIELDS = {
    "the_procedures_defaults": ("", _PGM_RAN),
    "the_calls_values": (",ASM=OTHER,OUTC=*,ST=OLD,END=KEEP,GEN=0,RC=8",
                         ("OTHER", "(8,LT)", "A.GDG", "0", "OLD", "KEEP", "*")),
    "no_program": (",ASM=", "&ASM"),
    "not_a_program_name": (",ASM=NINECHARS", "&ASM"),
    "a_runner": (",ASM=IKJEFT01", "&ASM"),  # what a runner runs is read from the PGM as written
    "not_a_class": (",OUTC=AB", "&OUTC"),
    "not_a_status": (",ST=MAYBE", "&ST"),
    "not_a_disposition": (",END='(A,B)'", "&END"),
    "not_a_generation": (",GEN=+X", "&GEN"),
    "a_condition_with_delimiters": (",RC='(4'", "&RC"),
}  # fmt: skip


@pytest.mark.parametrize("case", FIELDS)
def test_a_call_binds_every_field_of_a_step_or_refuses_it(tmp_path, case):
    operands, want = FIELDS[case]
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", f"//S1       EXEC BUILD{operands}"])
    _write(repo / "proc/BUILD.prc", _BUILD_PROC)
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    (fact,) = (j for j in ir.job_steps() if j["file"].startswith("jcl/"))
    dds = ir.job_dds()
    forge, planned = _plan(fact, dds)
    (st,) = planned.steps
    why = st.call_refused or st.symbol_refused or st.refused or st.job_refused or None
    if isinstance(want, str):
        assert why and want in why, (case, why)
    else:
        out, printed = (next(d for d in dds if d["dd"] == name) for name in ("OUT", "PRT"))
        got = (st.program, st.cond, out["dsn"], out["generation"], out["disp"], out["disp_normal"], printed["sysout"])
        assert (why, got) == (None, want), case


# #10065: plain steps. step -> (its JCL after EXEC, the symbol and place refused, or None when it runs)
PLAIN = {
    "P1": (["PGM=APP,PARM=&RUN"], "&RUN unsubstituted in its PARM"),
    "P2": (["PGM=APP,PARM='D=&DAY'"], "&DAY unsubstituted in its PARM"),
    "P3": (["PGM=APP,PARM=(A,&OPT)"], "&OPT unsubstituted in its PARM"),
    "P4": (["PGM=APP,PARM='&QUAL'"], "&QUAL unsubstituted in its PARM"),  # SET is not applied to PARM
    "P5": (["PGM=IKJEFT01,PARM='&CMD'", "//SYSTSIN  DD *", " DSN SYSTEM(D)", " RUN PROGRAM(APP)", " END", "/*"],
           "&CMD unsubstituted in its PARM"),
    "D1": (["PGM=APP", "//IN       DD DSN=&HLQ..IN,DISP=SHR"], "&HLQ unsubstituted in DD IN"),
    "D2": (["PGM=APP", "//OUT      DD DSN=A.B(&GEN),DISP=SHR"], "&GEN unsubstituted in DD OUT"),
    "D3": (["PGM=IEFBR14", "//DEL      DD DSN=&HLQ..OLD,DISP=(OLD,DELETE)"], "&HLQ unsubstituted in DD DEL"),
    "D4": (["PGM=IEBGENER", "//SYSUT1   DD DSN=&HLQ..A,DISP=SHR", "//SYSUT2   DD DSN=A.COPY,DISP=OLD",
            "//SYSIN    DD DUMMY"], "&HLQ unsubstituted in DD SYSUT1"),
    "D5": (["PGM=APP", "//T        DD DSN=&WORK,DISP=(NEW,PASS)"], "&WORK unsubstituted in DD T"),
    "G1": (["PGM=&X"], "&X unsubstituted in its PGM"),  # no value anywhere
    "G2": (["PGM=&X."], "&X unsubstituted in its PGM"),
    "G3": (["PGM=&PRE.PGM"], "&PRE unsubstituted in its PGM"),
    "G4": (["PGM=APP&SFX"], "&SFX unsubstituted in its PGM"),
    "G5": (["PGM=&QUAL"], "&QUAL unsubstituted in its PGM"),  # SET is not applied to PGM
    "G6": (["PGM=&X,PARM=&RUN", "//IN       DD DSN=&HLQ..IN,DISP=SHR"], "&X unsubstituted in its PGM"),
    "R1": (["PGM=APP,PARM='A&&B'", "//T        DD DSN=&&WORK,DISP=(NEW,PASS)"], None),
    "R2": (["PGM=APP,PARM=PLAIN", "//IN       DD DSN=&QUAL..IN,DISP=SHR"], None),  # resolved by the SET
    "R3": (["PGM=IDCAMS", "//SYSIN    DD DSN=&LIB(DECK),DISP=SHR"], None),  # the caller supplied the member
}  # fmt: skip


def test_a_plain_step_holding_a_symbol_is_refused_by_name(tmp_path):
    repo = tmp_path / "repo"
    lines = ["//J        JOB 1", "// SET QUAL=PAYR"]
    for step, (body, _) in PLAIN.items():
        lines += [f"//{step}       EXEC {body[0]}", *body[1:]]
    _write(repo / "jcl/J.jcl", lines)
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    (fact,) = ir.job_steps()
    sections = {"job_steps": {"facts": [fact]}, "job_dds": {"facts": ir.job_dds()},
                "job_sysin": {"facts": ir.job_sysin()}}  # fmt: skip
    skeletons = {"APP": {"program": {"program_ids": ["APP"], "file": "cbl/APP.cbl"}}}
    forge = forge_mod.BatchForge(skeletons, {"sections": sections, "control_members": {"DECK": " SET MAXCC = 0"}},
                                 "com.gitgalaxy", slice1.load_target(None))  # fmt: skip
    (job,) = forge.jobs
    steps = {s.jcl: s for s in job.steps}
    assert list(steps) == list(PLAIN)
    for name, (_, why) in PLAIN.items():
        st = steps[name]
        if why is None:
            assert st.symbol_refused is None, name
        else:
            assert st.symbol_refused == f"leaves the symbol {why}", name
            assert st.symbol_refused in forge._step_todo(st) and "not run" in forge._step_todo(st), name
            assert forge._run_tasklet(job, st, "DDS").startswith("steps.utility("), name
            category = "job-symbol" if why.endswith("its PGM") else "batch-utility"
            assert classify(forge._step_todo(st)).id == category, name


# #4891: nested calls. P1 of OUTER calls INNER; the levels are one flat step list under the job's calling step
def _outer(*after_call: str, call: str = "EXEC INNER,A=INA") -> list[str]:
    return ["//OUTER    PROC A=OUTA,C=OUTC", f"//P1       {call}", *after_call,
            "//P2       EXEC PGM=IEFBR14", "//D        DD DSN=&A..&B..&C,DISP=SHR"]  # fmt: skip


_INNER = ["//INNER    PROC A=INDFLT", "//Q1       EXEC PGM=IEFBR14", "//D        DD DSN=&A..&B..&C,DISP=SHR"]


def _nested(tmp_path, outer: list[str], inner: list[str], *job: str):
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", "// SET B=FROMSET", "//S1       EXEC OUTER,C=CALL", *job])
    _write(repo / "proc/OUTER.prc", outer)
    _write(repo / "proc/INNER.prc", inner)
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    (fact,) = (j for j in ir.job_steps() if j["file"].startswith("jcl/"))
    dds = ir.job_dds()
    forge, job = _plan(fact, dds)
    return forge, job, dds


def test_each_level_of_a_nested_call_has_its_own_symbol_values(tmp_path):
    _forge, job, dds = _nested(
        tmp_path, _outer("//Q1.E     DD DSN=ADDED.IN.OUTER,DISP=SHR"), _INNER,
        "//P2.G     DD DSN=ADDED.BY.JOB,DISP=SHR",
    )  # fmt: skip
    assert [(s.jcl, s.call_refused, s.symbol_refused, s.refused) for s in job.steps] == [
        ("S1.Q1", None, None, None),
        ("S1.P2", None, None, None),
    ]
    assert {(d["proc_step"], d["dd"]): d["dsn"] for d in dds if d["file"] == "jcl/J.jcl"} == {
        ("Q1", "D"): "INA.FROMSET.CALL",  # the inner EXEC's value over its PROC default; outer and SET values reach
        ("Q1", "E"): "ADDED.IN.OUTER",
        ("P2", "D"): "OUTA.FROMSET.CALL",  # the inner values do not come back out
        ("P2", "G"): "ADDED.BY.JOB",
    }


@pytest.mark.parametrize("override", ["//Q1.D     DD DUMMY", "//Q1.D     DD DSN=NULLFILE"])
def test_a_dummy_over_a_dataset_inside_a_nested_call_replaces_it_in_place(tmp_path, override):
    """A DUMMY (or NULLFILE) nullifies the DD it overrides, which stays at its place (JCL Reference, DD DUMMY)."""
    _forge, job, dds = _nested(tmp_path, _outer(override), _INNER)
    assert [(s.jcl, s.call_refused, s.symbol_refused, s.refused) for s in job.steps] == [
        ("S1.Q1", None, None, None),
        ("S1.P2", None, None, None),
    ]
    mine = [d for d in dds if d["file"] == "jcl/J.jcl"]
    assert [(d["proc_step"], d["dd"], d["dsn"], d.get("kind")) for d in mine] == [
        ("Q1", "D", None, "DUMMY"),
        ("P2", "D", "OUTA.FROMSET.CALL", None),
    ]


def test_a_nested_value_that_forms_no_dataset_name_is_named_as_unsubstituted(tmp_path):
    _forge, job, _dds = _nested(tmp_path, _outer(call="EXEC INNER,A=NINECHARS"), _INNER)
    assert job.steps[0].call_refused == "leaves the symbol &A unsubstituted in S1.Q1"


def test_a_symbol_may_give_a_later_qualifier_a_leading_digit_but_not_the_first(tmp_path):
    """IBM's nested-symbols example binds `X&A..&B..&C` to X.456.789; a first qualifier starting with a digit is no name."""
    _forge, job, dds = _nested(tmp_path, _outer(call="EXEC INNER,A=INA,B=456"), ["//INNER    PROC A=INDFLT",
        "//Q1       EXEC PGM=IEFBR14", "//D        DD DSN=X&A..&B..&C,DISP=SHR"])  # fmt: skip
    assert job.steps[0].call_refused is None
    assert {(d["proc_step"], d["dd"]): d["dsn"] for d in dds if d["file"] == "jcl/J.jcl"}[
        ("Q1", "D")
    ] == "XINA.456.CALL"
    _forge, job, _dds = _nested(tmp_path / "first", _outer(call="EXEC INNER,A=123"), _INNER)
    assert job.steps[0].call_refused == "leaves the symbol &A unsubstituted in S1.Q1"


@pytest.mark.parametrize("job_lines", [("//P2.E     DD *", " X", "/*"), ()])
def test_a_qualified_in_stream_dd_adding_a_dd_to_a_direct_step_still_runs(tmp_path, job_lines):
    after = ("//Q1.E     DD *", " X", "/*") if not job_lines else ()
    _forge, job, _dds = _nested(tmp_path, _outer(*after), _INNER, *job_lines)
    assert [(s.jcl, s.call_refused, s.refused) for s in job.steps] == [("S1.Q1", None, None), ("S1.P2", None, None)]


NESTED_REFUSED = {
    "recursion": (_outer(), ["//INNER    PROC", "//Q1       EXEC OUTER"], (), "in itself or past 15 levels"),
    "no_such_procedure": (_outer(call="EXEC NOPE"), _INNER, (), "procedure NOPE, which is not expanded"),
    "same_step_twice": (_outer(), ["//INNER    PROC", "//P2       EXEC PGM=IEFBR14"], (), "two steps named P2"),
    "parm_on_inner_call": (_outer(call="EXEC INNER,PARM=X"), _INNER, (), "on the nested call P1 of INNER"),
    "if_in_procedure": (
        _outer(), ["//INNER    PROC", "//         IF (RC = 0) THEN", "//Q1       EXEC PGM=IEFBR14",
                   "//         ENDIF"], (), "holds an IF construct",
    ),
    "cond_names_a_step": (
        _outer(), ["//INNER    PROC", "//Q1       EXEC PGM=IEFBR14,COND=(0,NE,P2)"], (), "the COND of Q1 names a step",
    ),
    "override_of_a_call_step": (_outer(), _INNER, ("//P1.D     DD DSN=A.B,DISP=SHR",), "codes DD D for P1"),
    "unqualified_override": (_outer(), _INNER, ("//D        DD DSN=A.B,DISP=SHR",), "codes DD D on a call of OUTER"),
    "instream_for_a_call_step": (_outer(), _INNER, ("//P1.SYSIN DD *", " X", "/*"), "codes DD SYSIN for P1"),
    "instream_for_a_deeper_step": (_outer(), _INNER, ("//Q1.SYSIN DD *", " X", "/*"), "codes DD SYSIN for Q1"),
    # #10065: a qualified DD * / DATA keeps no body (a DD_STAR row); one aimed at a step the call does not run directly
    "star_for_a_call_step": (_outer(), _INNER, ("//P1.E     DD *", " X", "/*"), "codes DD E for P1"),
    "star_for_a_deeper_step": (_outer(), _INNER, ("//Q1.D     DD *", " X", "/*"), "codes DD D for Q1"),
    "data_for_a_deeper_step": (_outer(), _INNER, ("//Q1.E     DD DATA", " X", "/*"), "codes DD E for Q1"),
    "star_over_a_dataset_inside": (_outer("//Q1.D     DD *", " X", "/*"), _INNER, (), "overrides DD Q1.D"),
    # a SYSOUT override of a dataset DD is carried, not refused (#10086, test_sysout_override_of_proc_dd_10086.py)
    "parm_on_the_job_call": (_outer(), _INNER, (), "which calls procedures"),
}  # fmt: skip


@pytest.mark.parametrize("case", NESTED_REFUSED)
def test_a_nested_call_that_is_not_answered_is_refused_by_name(tmp_path, case):
    outer, inner, job_lines, why = NESTED_REFUSED[case]
    if case == "parm_on_the_job_call":
        job_lines = ("//S2       EXEC OUTER,PARM=X",)
    forge, job, _dds = _nested(tmp_path, outer, inner, *job_lines)
    st = job.steps[-1] if case == "parm_on_the_job_call" else job.steps[0]
    got = st.call_refused or st.refused or st.job_refused
    assert got and why in got, (case, got)
    assert got in forge._step_todo(st), case


CALL = {"step": "R1", "proc": "PP"}
INNER = [{"step": "Q1", "program": "PGMA", "parm": "A"}, {"step": "Q2", "program": "PGMB"}]


@pytest.mark.parametrize(
    "call, inner, why",
    [
        ({"parm": "X", "parm_overrides": [{"step": "Q2", "parm": "Y"}]}, INNER, "both with and without .procstep"),
        ({"cond": "(0,NE)", "cond_overrides": [{"step": "Q2", "cond": "(4,LT)"}]}, INNER, "both with and without"),
        ({"parm_overrides": [{"step": "Q9", "parm": "Y"}]}, INNER, "overrides Q9, which procedure PP has no step"),
        ({"cond": "(0,NE)", "nested": True}, [{"step": "N1"}], "which calls procedures"),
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


# #10065: `&&` in PARM. step -> (its JCL after EXEC, the text the program is passed)
AMPERSANDS = {
    "A1": (["PGM=APP,PARM='A&&B'"], "A&B"),
    "A2": (["PGM=APP,PARM=&&B"], "&B"),
    "A3": (["PGM=APP,PARM=(X,'&&Y',Z&&)"], "X,&Y,Z&"),
    "A4": (["PGM=APP,PARM='&&&&C&&'"], "&&C&"),
    "A5": (["PGM=APP", "//T        DD DSN=&&WORK,DISP=(NEW,PASS)"], None),
    # in-stream PARMS: IBM does no two-to-one compression there
    "A6": (["PGM=IKJEFT01", "//SYSTSIN  DD *", " DSN SYSTEM(D)", " RUN PROGRAM(APP) PARMS('A&&B')", " END", "/*"],
           "A&&B"),
}  # fmt: skip


def test_a_doubled_ampersand_in_parm_reaches_the_program_as_one(tmp_path):
    repo = tmp_path / "repo"
    lines = ["//J        JOB 1"]
    for step, (body, _) in AMPERSANDS.items():
        lines += [f"//{step}       EXEC {body[0]}", *body[1:]]
    lines += ["//X1       EXEC PGM=APP,PARM='&&&NAME'"]  # a literal & and then the symbol NAME
    lines += ["//R1       EXEC CAT", "//R2       EXEC CAT,PARM='C&&D'", "//R3       EXEC CAT,PARM.Q='E&&F'"]
    lines += ["//R4       EXEC CAT,PARM='&&&NAME'"]
    _write(repo / "jcl/J.jcl", lines)
    _write(repo / "proc/CAT.prc", ["//CAT      PROC", "//Q        EXEC PGM=APP,PARM='P&&Q'"])
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    (fact,) = (j for j in ir.job_steps() if j["file"].startswith("jcl/"))
    forge, job = _plan(fact, ir.job_dds(), ir.job_sysin())
    steps = {s.jcl: s for s in job.steps}
    passed = {name: want for name, (_, want) in AMPERSANDS.items()}
    passed |= {"R1.Q": "P&Q", "R2.Q": "C&D", "R3.Q": "E&F"}
    for name, want in passed.items():
        st = steps[name]
        assert (st.parm, st.symbol_refused, st.call_refused) == (want, None, None), name
    assert "leaves the symbol &NAME unsubstituted" in steps["X1"].symbol_refused
    assert "leaves the symbol &NAME unsubstituted" in steps["R4.Q"].call_refused
    (cfg,) = (t for src in forge.sources().values() for k, t in src.items() if k.endswith("JobConfig"))
    for want in ('"A&B"', '"C&D"'):
        assert want in cfg
    assert '"C&&D"' not in cfg


# #10065: a name a procedure's own default gives is not the one a caller binds, so a row says what is written
_CAT = [
    "//CAT      PROC HLQ=DFLT",
    "//C        EXEC PGM=PGMC",
    "//IN       DD DSN=&HLQ..IN,DISP=SHR",
    "//LIB      DD DSN=&HLQ..CTL(DECK),DISP=SHR",
    "//GEN      DD DSN=&HLQ..GDG(+1),DISP=SHR",
]


@pytest.fixture(scope="module")
def defaulted(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("procdefault")
    repo = tmp / "repo"
    _write(repo / "proc/CAT.prc", _CAT)
    _write(
        repo / "jcl/J.jcl",
        ["//J        JOB 1", "//S1       EXEC CAT,HLQ=CALLER",
         "//S2       EXEC CAT,HLQ=&NOPE",
         "//W        EXEC PGM=PGMW", "//OUT      DD DSN=DFLT.IN,DISP=(NEW,CATLG)",
         "//LIT      DD DSN=LIT.OUT,DISP=(NEW,CATLG)",
         "//Y        EXEC PGM=PGMR", "//IN       DD DSN=LIT.OUT,DISP=SHR"],
    )  # fmt: skip
    for job, symbols in (("ALONE", ""), ("OVER", ",HLQ=OVER")):
        _write(
            repo / f"jcl/{job}.jcl",
            [f"//{job:<8} JOB 1", "//IP       PROC HLQ=INDFLT", "//I        EXEC PGM=PGMI",
             f"//{job:<8} DD DSN=&HLQ..IN,DISP=SHR", "//         PEND", f"//S        EXEC IP{symbols}"],
        )  # fmt: skip
    ir = load_galaxy_ir(scan_to_db(repo, tmp / "scan"))
    ir.source_root = repo  # JCLLIB ORDER and INCLUDE groups are read from the source
    return ir


def test_a_defaulted_row_names_the_dataset_as_written(defaulted):
    rows = {(d["file"], d["dd"]): d for d in defaulted.job_dds()}

    def named(step):
        return {
            d["dd"]: (d["dsn"], d["generation"], d.get("proc_default"))
            for d in defaulted.job_dds()
            if d["source"] == "proc/CAT.prc" and d["step"] == step
        }

    # the caller's value is bound; a value nothing assigns leaves the name as written, never the default
    assert named("S1") == {
        "IN": ("CALLER.IN", None, None),
        "LIB": ("CALLER.CTL(DECK)", None, None),
        "GEN": ("CALLER.GDG", "+1", None),
    }
    assert named("S2") == {
        "IN": ("&HLQ..IN", None, "DFLT.IN"),
        "LIB": ("&HLQ..CTL(DECK)", None, "DFLT.CTL(DECK)"),
        "GEN": ("&HLQ..GDG", "+1", "DFLT.GDG"),
    }
    alone, over = rows[("jcl/ALONE.jcl", "ALONE")], rows[("jcl/OVER.jcl", "OVER")]
    # an in-stream procedure's only callers are in this file, so what they pass, or leave to the default, is bound
    assert (alone["dsn"], alone.get("proc_default")) == ("INDFLT.IN", None)
    assert (over["dsn"], over.get("proc_default")) == ("OVER.IN", None)


def test_no_dataset_flow_is_joined_on_a_default(defaulted):
    edges = {(e["dataset"], e["producer"]["step"], e["consumer"]["step"]) for e in defaulted.job_dataset_flow()}
    assert edges == {("LIT.OUT", "W", "Y")}


@pytest.mark.parametrize("dsn, lent", [("A.B", True), ("&&TEMP", True), ("&HLQ..IN", False), (None, False)])
def test_a_record_length_is_lent_only_between_dds_that_name_one_dataset(facts, dds, dsn, lent):
    forge, _ = _plan(facts["SYMJOB"], dds)
    own = {"dd": "SORTIN", "dsn": dsn, "generation": None}
    forge.file_dds = {("u",): [own, {"dd": "OUT", "dsn": dsn, "generation": None, "lrecl": 80, "recfm": "FB"}]}
    got = forge._sort_reclen(("u",), SimpleNamespace(dds=[own]), ["SORTIN"], rebuilt=True)
    assert (got == (80, "the same dataset elsewhere in the job")) is lent, got


# #10065: a `&symbol` this path never substitutes, in DISP or COND. Each step would otherwise run: with no disposition
# (read as "none coded"), a status word the runtime does not know, or a COND test on a step name no step has.
_UNAPPLIED = {
    "STAT": ["//STAT     EXEC PGM=IEFBR14", "//D        DD DSN=A.STAT,DISP=&S"],
    "NORM": ["//NORM     EXEC PGM=IEFBR14", "//D        DD DSN=A.NORM,DISP=(NEW,&N)"],
    # a call that nulls the procedure's default leaves nothing to substitute
    "CALL": ["//CALL     EXEC GITP,DSP="],
}
_BY_COND = ["(4,LT,&W)", "(4,LT,CALL.&W)", "((0,NE,PLAIN),(4,LT,&W))", "&C", "(&N,LT)", "(4,&OP)"]


@pytest.fixture(scope="module")
def unapplied(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("unapplied")
    repo = tmp / "repo"
    _write(
        repo / "jcl/DISPS.jcl",
        ["//DISPS    JOB 1", "//GITP     PROC DSP=CATLG", "//A        EXEC PGM=IEFBR14",
         "//D        DD DSN=A.CALL,DISP=(NEW,&DSP)", "//         PEND",
         *(line for lines in _UNAPPLIED.values() for line in lines),
         "//PLAIN    EXEC PGM=IEFBR14", "//D        DD DSN=A.OK,DISP=(NEW,CATLG)"],
    )  # fmt: skip
    cards = {f"C{n}": ("1", f"PGM=IEFBR14,COND={cond}") for n, cond in enumerate(_BY_COND)}
    cards |= {"JOBC": ("1,COND=(4,LT,&W)", "PGM=IEFBR14"), "JOBW": ("1,COND=&C", "PGM=IEFBR14")}
    cards["OK"] = ("1,COND=(4,LT)", "PGM=IEFBR14,COND=(0,NE)")
    for job, (job_card, step) in cards.items():
        _write(repo / f"jcl/{job}.jcl", [f"//{job:<8} JOB {job_card}", f"//S        EXEC {step}"])
    _write(
        repo / "jcl/IFS.jcl",
        ["//IFS      JOB 1", "//         IF (RC = &R) THEN", "//S        EXEC PGM=IEFBR14", "//         ENDIF"],
    )
    ir = load_galaxy_ir(scan_to_db(repo, tmp / "scan"))
    dds = ir.job_dds()
    return {fact["job"]: _plan(fact, dds) for fact in ir.job_steps()}, dds


def test_a_symbol_in_disp_is_refused_by_name(unapplied):
    forged, dds = unapplied
    forge, job = forged["DISPS"]
    steps = {s.jcl: s for s in job.steps}
    for name, field, symbol in (("STAT", "symbol_refused", "&S"), ("NORM", "symbol_refused", "&N"),
                                ("CALL.A", "call_refused", "&DSP")):  # fmt: skip
        assert f"leaves the symbol {symbol} unsubstituted" in getattr(steps[name], field), name
        assert "-- not run" in forge._step_todo(steps[name])
        assert forge._run_tasklet(job, steps[name], "D").startswith("steps.utility(")
    assert (steps["PLAIN"].symbol_refused, steps["PLAIN"].call_refused) == (None, None)
    assert forge._run_tasklet(job, steps["PLAIN"], "D").startswith('steps.program("PLAIN", "PLAIN",')
    # the fact keeps the symbol; "none coded" would be a different disposition
    assert {d["disp_normal"] for d in dds if d["dsn"] in ("A.NORM", "A.CALL")} == {"&N", "&DSP"}


@pytest.mark.parametrize("job", [*(f"C{n}" for n in range(len(_BY_COND))), "JOBC", "JOBW", "IFS"])
def test_a_symbol_in_a_condition_refuses_the_job_flow(unapplied, job):
    forge, planned = unapplied[0][job]
    (step,) = planned.steps
    assert step.job_refused and "&" in step.job_refused
    assert forge._run_tasklet(planned, step, "D").startswith('steps.utility("S", "S", null, null, null,')


def test_conditions_with_no_symbol_are_not_refused_for_one(unapplied):
    """No symbol, so no symbol refusal: the job's own COND=(4,LT) is refused by name for IBM's missing answer (#10025)."""
    forge, planned = unapplied[0]["OK"]
    (step,) = planned.steps
    assert "&" not in step.job_refused and "JOB statement codes COND=(4,LT)" in step.job_refused
    assert forge._run_tasklet(planned, step, "D").startswith('steps.utility("S", "S", null, null, null,')


@pytest.mark.parametrize("abended", [False, True])
def test_the_gdg_model_refuses_a_symbolic_disposition(abended):
    with pytest.raises(jcl_gdg.JclGdgRefused, match="&N is an unsubstituted symbol"):
        jcl_gdg._step_end({"dd_name": "D", "disp": "NEW", "disp_normal": "&N"}, abended)


# #4891: INCLUDE groups and JCLLIB ORDER. Two libraries hold a group DEFS that SETs the HLQ the procedure reads.
_GROUP_PROC = ["//CAT      PROC", "//C        EXEC PGM=PGMC", "//IN       DD DSN=&HLQ..IN,DISP=SHR"]
_GROUP_LIBS = {
    "A.LIB/DEFS.jcl": ["// SET HLQ=FROMA"],
    "B.LIB/DEFS.jcl": ["// SET HLQ=FROMB"],
    "A.LIB/OUTER.jcl": ["// INCLUDE MEMBER=DEFS"],
    "A.LIB/DDS.jcl": ["//X        DD DSN=GRP.DD,DISP=SHR"],
    "A.LIB/SYMDD.jcl": ["//X        DD DSN=&HLQ..DD,DISP=SHR"],
    "A.LIB/QDD.jcl": ["//S0.X      DD DSN=GRP.DD,DISP=SHR"],
    "A.LIB/CAT.prc": _GROUP_PROC,
}
_CALL = "//S1       EXEC CAT"


def _order(*libraries: str) -> str:
    return f"//         JCLLIB ORDER=({','.join(libraries)})"


# case -> (the job's lines after its card, the DSN the program gets, or the refusal)
GROUPS = {
    "first_library": ([_order("A.LIB", "B.LIB"), "// INCLUDE MEMBER=DEFS", _CALL], "FROMA.IN"),
    "order_reversed": ([_order("B.LIB", "A.LIB"), "// INCLUDE MEMBER=DEFS", _CALL], "FROMB.IN"),
    "nested_group": ([_order("A.LIB"), "// INCLUDE MEMBER=OUTER", _CALL], "FROMA.IN"),
    "later_set_wins": ([_order("A.LIB"), "// SET HLQ=MINE", "// INCLUDE MEMBER=DEFS", _CALL], "FROMA.IN"),
    "set_after_the_group": ([_order("A.LIB"), "// INCLUDE MEMBER=DEFS", "// SET HLQ=MINE", _CALL], "MINE.IN"),
    # never guessed: a library the repository does not show may hold the member
    "unseen_library_first": (
        [_order("SYS1.PROCLIB", "A.LIB"), "// INCLUDE MEMBER=DEFS", _CALL],
        "uses INCLUDE MEMBER=DEFS",
    ),
    "no_order": (["// INCLUDE MEMBER=DEFS", _CALL], "uses INCLUDE MEMBER=DEFS"),
    # after a procedure call a DD overrides the call's own; before any step it belongs to none
    "group_with_a_dd_after_a_call": ([_order("A.LIB"), _CALL, "// INCLUDE MEMBER=DDS"], "uses INCLUDE MEMBER=DDS"),
    "group_with_a_dd_before_any_step": (
        [_order("A.LIB"), "// INCLUDE MEMBER=DDS", "//S0 EXEC PGM=P"],
        "uses INCLUDE MEMBER=DDS",
    ),
    "group_with_a_symbolic_dd": (
        [_order("A.LIB"), "//S0 EXEC PGM=P", "// INCLUDE MEMBER=SYMDD"],
        "uses INCLUDE MEMBER=SYMDD",
    ),
    "group_with_a_qualified_dd": (
        [_order("A.LIB"), "//S0 EXEC PGM=P", "// INCLUDE MEMBER=QDD"],
        "uses INCLUDE MEMBER=QDD",
    ),
    "job_statement_reads_it": (
        [_order("A.LIB"), "// INCLUDE MEMBER=DEFS", "//S0       EXEC PGM=PGMC", "//IN DD DSN=&HLQ..X,DISP=SHR"],
        "FROMA.X",  # bound from the group's SET: the scan read the symbol before the group
    ),
}


@pytest.mark.parametrize("case", GROUPS)
def test_an_include_group_of_sets_reaches_the_call_or_the_job_is_refused(tmp_path, case):
    job, want = GROUPS[case]
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", *job])
    for path, lines in _GROUP_LIBS.items():
        _write(repo / path, lines)
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    ir.source_root = repo
    (fact,) = (j for j in ir.job_steps() if j["file"] == "jcl/J.jcl")
    _, planned = _plan(fact, ir.job_dds())
    if want.startswith("uses "):
        assert planned.steps and all(want in (st.job_refused or "") for st in planned.steps), case
    else:
        (st,) = planned.steps
        assert not (st.job_refused or st.call_refused or st.symbol_refused or st.refused)
        assert [d["dsn"] for d in st.dds] == [want]


@pytest.mark.parametrize(
    ("job", "want"),
    [
        # the group's DD joins the step above it, not the step after
        (["//S0 EXEC PGM=PGMA", "// INCLUDE MEMBER=DDS", "//S1 EXEC PGM=PGMB"], {"S0": ["GRP.DD"], "S1": []}),
        (["//S0 EXEC PGM=PGMA", "//OWN DD DSN=OWN.DD,DISP=SHR", "// INCLUDE MEMBER=DDS"], {"S0": ["OWN.DD", "GRP.DD"]}),
        (["//S0 EXEC PGM=PGMA", "// INCLUDE MEMBER=NEST"], {"S0": ["GRP.DD"]}),  # a nested group of DDs
    ],
)
def test_a_job_level_group_of_dd_statements_joins_the_step_above_it(tmp_path, job, want):
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", _order("A.LIB"), *job])
    _write(repo / "A.LIB/DDS.jcl", ["//X        DD DSN=GRP.DD,DISP=SHR"])
    _write(repo / "A.LIB/NEST.jcl", ["// INCLUDE MEMBER=DDS"])
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    ir.source_root = repo
    (fact,) = (j for j in ir.job_steps() if j["file"] == "jcl/J.jcl")
    assert "include_refused" not in fact
    got: dict[str, list] = {}
    for d in ir.job_dds():
        if d["file"] == "jcl/J.jcl":
            got.setdefault(d["step"], []).append(d["dsn"])
    assert {k: got.get(k, []) for k in want} == want


# #4891: a job-level group holding EXEC steps is spliced as job steps, numbered on, with its DDs on the step above and
# the symbols in force where it sits. case -> (the job lines, the steps (name, program, DSNs) the forged job holds)
EXEC_GROUPS = {
    "step_between_job_steps": (
        ["//S0 EXEC PGM=PGMA", "// INCLUDE MEMBER=EXE", "//S3 EXEC PGM=PGMD"],
        [("S0", "PGMA", []), ("G1", "PGMB", ["GRP.ONE"]), ("G2", "PGMC", []), ("S3", "PGMD", [])],
    ),
    "nested_group_of_steps": (
        ["//S0 EXEC PGM=PGMA", "// INCLUDE MEMBER=EXOUT"],
        [("S0", "PGMA", []), ("G1", "PGMB", ["GRP.ONE"]), ("G2", "PGMC", [])],
    ),
    "dd_binds_the_symbol_in_force": (
        ["// SET HLQ=JOBSET", "// INCLUDE MEMBER=EXSYM"],
        [("G1", "PGMB", ["JOBSET.SYM"])],
    ),
}


@pytest.mark.parametrize("case", EXEC_GROUPS)
def test_a_job_level_group_of_exec_steps_is_spliced_as_job_steps(tmp_path, case):
    job, want = EXEC_GROUPS[case]
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", _order("A.LIB"), *job])
    _write(repo / "A.LIB/EXE.jcl", ["//G1 EXEC PGM=PGMB", "//ONE DD DSN=GRP.ONE,DISP=SHR", "//G2 EXEC PGM=PGMC"])
    _write(repo / "A.LIB/EXOUT.jcl", ["// INCLUDE MEMBER=EXE"])
    _write(repo / "A.LIB/EXSYM.jcl", ["//G1 EXEC PGM=PGMB", "//SYM DD DSN=&HLQ..SYM,DISP=SHR"])
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    ir.source_root = repo
    (fact,) = (j for j in ir.job_steps() if j["file"] == "jcl/J.jcl")
    _, planned = _plan(fact, ir.job_dds())
    assert not any(st.job_refused or st.call_refused or st.symbol_refused or st.refused for st in planned.steps)
    assert [(st.jcl, st.program, [d["dsn"] for d in st.dds]) for st in planned.steps] == want


# #4891: a group INCLUDEd inside an in-stream procedure is spliced into it; one in a cataloged member, or a symbol of
# its SET read by anything but a DD after it, is refused by name. case -> (procedure lines, the steps (name, DSNs))
_PROC_GROUPS = {
    "dd_and_step": (
        ["//A EXEC PGM=PA", "// INCLUDE MEMBER=EXE", "//B EXEC PGM=PB"],
        [("A", "PA", []), ("G1", "PG", ["GRP.ONE"]), ("B", "PB", [])],
    ),
    "dd_joins_the_step_above": (["//A EXEC PGM=PA", "// INCLUDE MEMBER=DDS"], [("A", "PA", ["GRP.DD"])]),
    "set_binds_a_later_dd": (
        ["// INCLUDE MEMBER=SETG", "//A EXEC PGM=PA", "//D DD DSN=&Q..LATE,DISP=SHR"],
        [("A", "PA", ["VAL.LATE"])],
    ),
    "set_read_by_a_parm": (["// INCLUDE MEMBER=SETG", "//A EXEC PGM=PA,PARM=&Q"], "reads the symbol"),
}


@pytest.mark.parametrize("case", _PROC_GROUPS)
def test_a_group_inside_an_in_stream_procedure_is_spliced_or_refused(tmp_path, case):
    body, want = _PROC_GROUPS[case]
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", _order("A.LIB"), "//P PROC", *body, "//   PEND", "//S EXEC P"])
    _write(repo / "A.LIB/EXE.jcl", ["//G1 EXEC PGM=PG", "//ONE DD DSN=GRP.ONE,DISP=SHR"])
    _write(repo / "A.LIB/DDS.jcl", ["//X DD DSN=GRP.DD,DISP=SHR"])
    _write(repo / "A.LIB/SETG.jcl", ["// SET Q=VAL"])
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    ir.source_root = repo
    (fact,) = (j for j in ir.job_steps() if j["file"] == "jcl/J.jcl")
    if isinstance(want, str):
        assert "which an INCLUDE group sets" in fact.get("include_refused", "")
        return
    _, planned = _plan(fact, ir.job_dds())
    assert not any(st.job_refused or st.call_refused or st.symbol_refused or st.refused for st in planned.steps)
    assert [(st.jcl.split(".")[-1], st.program, [d["dsn"] for d in st.dds]) for st in planned.steps] == want


def test_a_group_inside_a_cataloged_procedure_is_refused_by_name(tmp_path):
    repo = tmp_path / "repo"
    _write(repo / "jcl/J.jcl", ["//J        JOB 1", _order("A.LIB"), "//S EXEC CATP"])
    _write(repo / "A.LIB/CATP.prc", ["//CATP PROC", "//A EXEC PGM=PA", "// INCLUDE MEMBER=DDS"])
    _write(repo / "A.LIB/DDS.jcl", ["//X DD DSN=GRP.DD,DISP=SHR"])
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    ir.source_root = repo
    (fact,) = (j for j in ir.job_steps() if j["file"] == "jcl/J.jcl")
    assert "uses INCLUDE MEMBER=DDS" in fact.get("include_refused", "")
