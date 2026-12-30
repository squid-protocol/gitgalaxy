#!/usr/bin/env python3
"""Every `EXEC` step of an S2 job case's JCL is accounted for (#12139).

The S2 record (`s2_job_proofs.py`) checks only the steps a case declares, so a JCL step the case leaves out was
silently credited. This accounts each step of each JCL job a job case names, from the case's own declarations:

* `run`      a case step runs it (named by the case, run by a runner that runs the whole JCL, or the same program);
* `assumed`  the case's `assumed_steps` names it;
* `bypass`   the case states it does not run (`jcl_only`, `jcl_if`, `ibm_stops`), a step the runner does not issue
             (SDSF, register X79), or an IEFBR14 whose datasets no step of the job reads;
* `gap`      none of these: listed in KNOWN_GAPS with its reason (the list only shrinks), else the check fails.

It changes no S2 credit. The JCL's steps are read from `tests/fixtures/s2_job_steps.json`, written from the burned
corpora, so the check runs without them.

    python tests/tools/s2_step_accounts.py            # print the accounts, exit 1 on a problem
    python tests/tools/s2_step_accounts.py --write    # rewrite the fixture (needs GITGALAXY_MAINFRAME_CORPORA)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import s2_job_proofs as s2  # noqa: E402

FIXTURE = REPO_ROOT / "tests" / "fixtures" / "s2_job_steps.json"
CORPUS_PREFIX = "@corpus/"
# the step kinds whose runner runs every EXEC step of the JCL it is pointed at, or refuses the deck
WHOLE_JCL = ("dsntiaul", "dsntiad", "dsntep2", "ftp", "txt2pdf")
UTILITIES = ("IEFBR14", "IEBGENER")
DATA_COMMANDS = ("REPRO", "LISTCAT", "ALTER", "PRINT", "VERIFY", "EXPORT", "IMPORT")  # IDCAMS, defines nothing
# the case.json program of a DFSORT case is its wrapper (DFSORTST): these are the JCL programs it stands for
SORT_PROGRAMS, ICETOOL_PROGRAMS = ("SORT", "ICEMAN", "DFSORT"), ("ICETOOL",)
# declared job names no JCL member of the estate carries: the case's own name for a chain of jobs' steps. Such a name
# earns no S2 credit for any JCL job; a case that names nothing else (the posttran chains) has no step to account
NO_JCL = {
    "carddemo-job-posttran-intcalc": {"POSTTRAN-INTCALC"},
    "carddemo-job-posttran-intcalc-forged": {"POSTTRAN-INTCALC-FORGED"},
    "carddemo-job-posttran-tranidx": {"POSTTRAN-TRANIDX"},
    "carddemo-job-posttran-tranidx-onekey": {"POSTTRAN-TRANIDX-ONEKEY"},
    "carddemo-job-s4-authorizations": {"S4-AUTHORIZATIONS"},
    "carddemo-job-s4-billpay": {"S4-BILLPAY"},
    "carddemo-job-s4-first-day": {"S4-FIRST-DAY"},
    "carddemo-job-s4-transaction-types": {"S4-TRANSACTION-TYPES"},
    "cbsa-job-s4-accounts": {"S4-ACCOUNTS"},
    "genapp-job-s4-db2": {"S4-GENAPP-DB2"},
    "genapp-job-s4-vsam": {"S4-GENAPP-VSAM"},
    "hcaz-job-s4-patient": {"S4-PATIENT"},
    "hcaz-job-s4-patient-db1s": {"S4-PATIENT-DB1S"},
}
# (case, job, step) -> why the step is neither run, assumed nor bypassed. The list only shrinks.
_DELDEF01 = "DELDEF01 deletes and defines the KSDS STEP020 loads; the case declares no deck for it"
KNOWN_GAPS: dict[tuple[str, str, str], str] = {
    ("carddemo-job-creastmt", "CREASTMT", "DELDEF01"): _DELDEF01,
    ("carddemo-job-creastmt-padded", "CREASTMT", "DELDEF01"): _DELDEF01,
    ("carddemo-nightly", "CREASTMT", "DELDEF01"): _DELDEF01,
    ("carddemo-job-intcalc-combtran-gdg", "COMBTRAN", "STEP10"): (
        "STEP10 REPROs the combined generation into the transaction KSDS; the case stops after the sort"
    ),
}


# ---------------------------------------------------------------------------
# the JCL side
# ---------------------------------------------------------------------------


def _dd_uses(text: str) -> list[tuple[str, str, str, str]]:
    """(step, DSN, DISP status, DISP normal end) of every DD that names a dataset, in JCL order."""
    from gitgalaxy.core import job_flow

    out, step = [], ""
    for _, name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        if op == "EXEC":
            step = name
        elif op == "DD" and step:
            keys = {k: v for k, v in job_flow._split(operands) if k}
            if "DSN" in keys or "DSNAME" in keys:
                disp = [p.strip().upper() for p in keys.get("DISP", "").strip("()").split(",")] + ["", ""]
                out.append((step, keys.get("DSN") or keys["DSNAME"], disp[0] or "NEW", disp[1]))
    return out


def unread_iefbr14(step: str, uses: list[tuple[str, str, str, str]]) -> bool:
    """True when every dataset the IEFBR14 step names is one no step of the job reads: the step deletes it and no
    later step opens it again without creating it, or allocates it new and a later IEFBR14 step deletes it."""
    at = [i for i, u in enumerate(uses) if u[0] == step]
    for i in at:
        _, dsn, status, normal = uses[i]
        later = [u for u in uses[i + 1 :] if u[1] == dsn and u[0] != step]
        if normal == "DELETE":
            if later and later[0][2] not in ("NEW", "MOD"):
                return False
        elif status != "NEW" or not later or any(u[3] != "DELETE" or u[2] == "NEW" for u in later):
            return False
    return True


def _member_procs(root: Path) -> dict[str, list[Any]]:
    """Cataloged proc member name -> its steps. `EXEC X` resolves the MEMBER X, whatever PROC label it carries;
    `job_class.read_estate` also indexes by label, so two members sharing a label would be run together."""
    import job_class

    from gitgalaxy.core import job_flow
    from gitgalaxy.core.source_text import read_source

    out: dict[str, list[Any]] = {}
    for f in job_class._members(root):
        rows = job_flow.jcl_job_flow(read_source(f).text)
        if any(r["kind"] == "JOB" for r in rows):
            continue
        body = [
            job_class._Def(r.get("step_name") or "", (r.get("program") or "").upper(), (r.get("proc") or "").upper(),
                           job_class._symbols(r), r.get("parm") or "")
            for r in rows
            if r["kind"] == "STEP"
        ]  # fmt: skip
        if body:
            out.setdefault(f.stem.upper(), body)
    return out


def commands(deck: str) -> list[str]:
    """The IDCAMS commands of a SYSIN that name what they act on (DEFINE, DELETE, BLDINDEX), as `VERB OBJECT NAME`.
    REPRO names only DD names, which a case's own deck may choose, so it is never matched this way."""
    text = re.sub(r"/\*.*?\*/", " ", deck.replace("\r\n", "\n"), flags=re.S)
    text = re.sub(r"[-+][ \t]*\n", " ", "\n".join(line[:72] for line in text.split("\n")))
    out = []
    for line in text.upper().split("\n"):
        words = line.replace("(", " ( ").split()
        verb = words[0] if words else ""
        if verb == "DELETE" and len(words) > 1:
            out.append(f"DELETE {words[1]}")
        elif verb in ("DEFINE", "BLDINDEX") and len(words) > 1:
            key = "NAME" if verb == "DEFINE" else "INDATASET"
            named = re.search(rf"\b{key}\s*\(\s*([^\s()]+)", line.upper())
            if named:
                out.append(f"{verb} {words[1] if verb == 'DEFINE' else ''} {named.group(1)}")
    return out


def _steps_of(job: tuple[str, str, list[Any]], procs: dict[str, list[Any]], text: str) -> list[dict[str, Any]]:
    import job_class

    from gitgalaxy.core import job_flow

    rows = [r for r in job_flow.jcl_job_flow(text) if r.get("kind") == "STEP" and not r.get("in_proc")]
    flags: dict[str, dict[str, bool]] = {}
    for r in rows:
        cond = str(r.get("cond") or "").upper()
        flags[str(r.get("step_name"))] = {"only": "ONLY" in cond, "if": bool(r.get("if_cond"))}
    uses = _dd_uses(text)
    out: list[dict[str, Any]] = []
    for d in job[2]:
        body = procs.get(d.proc) if d.proc else None
        names = [b.name for b in body or []]
        # a proc the estate defines once is expanded; one several members define stays the job's own step
        if body and len(names) == len(set(names)):
            ran = [(f"{d.name}.{s.name}", s) for s in job_class._expand(d, procs, frozenset(), {}, 0)]
        else:
            ran = [(d.name, s) for s in job_class._expand(d, {}, frozenset(), {}, 0)]
        defs = {b.name: b for b in (body or [d])}
        for name, s in ran:
            row: dict[str, Any] = {"step": name, "programs": list(s.runs)}
            if s.proc:
                row["proc"] = s.proc
            row.update({k: True for k, v in flags.get(d.name, {}).items() if v})
            if s.program == "IDCAMS" and s.name in defs and commands(defs[s.name].instream.get("SYSIN", "")):
                row["commands"] = commands(defs[s.name].instream["SYSIN"])
            if s.program == "IEFBR14" and unread_iefbr14(d.name, uses):
                row["unread"] = True
            out.append(row)
    return out


def wanted_jobs(cases: list[dict[str, Any]]) -> dict[str, set[str]]:
    """corpus -> the JCL job names its job cases declare."""
    out: dict[str, set[str]] = {}
    for c in cases:
        names = set(c["declared_jobs"]) | set(c["step_jobs"])
        out.setdefault(c["corpus"], set()).update(names - NO_JCL.get(c["case"], set()))
    return out


def jcl_steps(cases: list[dict[str, Any]], corpora: Path) -> dict[str, dict[str, dict[str, list[dict[str, Any]]]]]:
    """corpus -> job -> member (estate-relative path) -> its steps."""
    import job_class
    import s1_wired

    from gitgalaxy.core.source_text import read_source

    out: dict[str, dict[str, dict[str, list[dict[str, Any]]]]] = {}
    with tempfile.TemporaryDirectory() as work:
        for corpus, names in sorted(wanted_jobs(cases).items()):
            root = s1_wired.estate_dir(corpora, corpus, Path(work))
            jobs, procs = job_class.read_estate(root)
            procs = {**procs, **_member_procs(root)}
            for job in jobs:
                if job[1] in names:
                    steps = _steps_of(job, procs, read_source(root / job[0]).text)
                    out.setdefault(corpus, {}).setdefault(job[1], {})[job[0]] = steps
    return out


# ---------------------------------------------------------------------------
# the case side
# ---------------------------------------------------------------------------


def _program(case: str, step: dict[str, Any], cases_dir: Path) -> str:
    if "idcams" in step:
        return "IDCAMS"
    path = cases_dir / case / "case.json"
    return str(json.loads(path.read_text(encoding="utf-8")).get("program") or "").upper() if path.is_file() else ""


def _pointers(value: Any) -> set[str]:
    """Every `@corpus/<path>` a case step's declaration names, without the prefix."""
    if isinstance(value, str):
        return {value[len(CORPUS_PREFIX) :]} if value.startswith(CORPUS_PREFIX) else set()
    if isinstance(value, dict):
        value = list(value.values())
    return set().union(*(_pointers(v) for v in value)) if isinstance(value, list) else set()


def pick_member(data: dict[str, Any], members: dict[str, Any]) -> list[str]:
    """The members of a job name the case means: those it points at, else all of them."""
    named = _pointers(data) & set(members)
    return sorted(named or members)


def _job_steps(data: dict[str, Any], job: str) -> list[dict[str, Any]]:
    """The case steps that belong to JCL job `job`: a step names its job, else it follows the step before it."""
    current = str(data.get("job"))
    by_job: dict[str, list[dict[str, Any]]] = {}
    for s in data.get("steps", []):
        current = str(s.get("job") or current)
        by_job.setdefault(current, []).append(s)
    # a chain case named for itself, or a job no step is filed under: any step may run it
    return by_job.get(job) or data.get("steps", [])


def _deck_runs(deck: str, row: dict[str, Any]) -> bool:
    """Whether a case's own IDCAMS deck can stand for the JCL step: it holds the step's commands, or, for a step that
    defines and deletes nothing (REPRO, LISTCAT ...), the deck holds a command of that kind too."""
    if row.get("commands"):
        return set(row["commands"]) <= set(commands(deck))
    return any(line.split()[:1] and line.split()[0] in DATA_COMMANDS for line in deck.upper().splitlines())


def account(
    data: dict[str, Any],
    job: str,
    member: str,
    steps: list[dict[str, Any]],
    cases_dir: Path = s2.CASES_DIR,
    jobs_dir: Path = s2.JOB_CASES,
) -> list[tuple[str, str, str]]:
    """(step, how, why) for every JCL step of `member`, from the job case `data`; how is run / assumed / bypass / gap."""
    got: dict[str, tuple[str, str]] = {}
    names = [s["step"] for s in steps]
    mine = _job_steps(data, job)

    def claim(step: str, how: str, why: str) -> None:
        for name in names:  # a step that calls a proc stands for the proc's steps
            if (name == step or name.startswith(step + ".")) and name not in got:
                got[name] = (how, why)

    for step, register in (data.get("assumed_steps") or {}).items():
        claim(step, "assumed", f"assumed_steps {register}")

    used: set[int] = set()  # case steps already tied to a JCL step
    for i, s in enumerate(mine):
        forged = s.get("forged_job") or {}
        if forged.get("job") == job:
            claim(str(forged.get("step")), "run", s["case"])
            used.add(i)
            whole = forged.get("whole_job") or {}
            for part in ("writes", "defines"):
                for step, w in (whole.get(part) or {}).items():
                    claim(step, "run", str(w.get("step")))
                    used.update(n for n, other in enumerate(mine) if other["case"] == w.get("step"))
        gdg = s.get("gdg_jcl") or {}
        if str(gdg.get("deck", ""))[len(CORPUS_PREFIX) :] == member:
            claim(str(gdg.get("step")), "run", s["case"])
            used.add(i)
        ieb = s.get("ieb") or {}
        if str(ieb.get("jcl", ""))[len(CORPUS_PREFIX) :] == member:
            for step in ieb.get("steps", []):
                claim(step, "run", s["case"])
            used.add(i)
        for kind in WHOLE_JCL:
            if str((s.get(kind) or {}).get("jcl", ""))[len(CORPUS_PREFIX) :] == member:
                for step in names:
                    claim(step, "run", f"{s['case']}: {kind} runs the JCL")
                used.add(i)
        if str((s.get("idcams") or {}).get("deck", "")) == CORPUS_PREFIX + member:
            for row in steps:
                first = (row["programs"] or [""])[0]
                if first == "SDSF":
                    claim(row["step"], "bypass", "SDSF is not issued (register X79)")
                elif first == "IDCAMS" or first in UTILITIES:
                    claim(row["step"], "run", f"{s['case']}: idcams runs the JCL")
            used.add(i)
    if str(data.get("utility_steps", ""))[len(CORPUS_PREFIX) :] == member:
        for row in steps:
            if (row["programs"] or [""])[0] not in UTILITIES:
                break
            claim(row["step"], "run", "utility_steps")

    # every case step not tied to a JCL step yet takes one unclaimed step that runs its program
    for i, s in enumerate(mine):
        if i in used:
            continue
        program = _program(s["case"], s, cases_dir)
        deck = str((s.get("idcams") or {}).get("deck", ""))
        own_deck = None
        if deck and not deck.startswith(CORPUS_PREFIX):  # a deck of its own runs only the commands it holds
            own_deck = (jobs_dir / deck).read_text(encoding="utf-8")
        wanted = {program} - {""}
        if program == "DFSORTST":
            wanted = set(ICETOOL_PROGRAMS if "icetool" in s["case"] else SORT_PROGRAMS)
        free = [
            row["step"]
            for row in steps
            if wanted & set(row["programs"])
            and row["step"] not in got
            and (own_deck is None or _deck_runs(own_deck, row))
        ]
        if free:
            own = [n for n in free if n.split(".")[-1].lower() in s["case"].lower().split("-")]
            claim((own or free)[0], "run", s["case"])

    # a case deck of its own may fold several JCL steps' commands into one run
    held: set[str] = set()
    for s in mine:
        deck = str((s.get("idcams") or {}).get("deck", ""))
        if deck and not deck.startswith(CORPUS_PREFIX):
            held |= set(commands((jobs_dir / deck).read_text(encoding="utf-8")))
    for row in steps:
        if row.get("commands") and set(row["commands"]) <= held:
            claim(row["step"], "run", "the case's IDCAMS deck holds its commands")

    stop = ((data.get("ibm_stops") or {}).get("cond_jcl") or {})  # fmt: skip
    if str(stop.get("deck", ""))[len(CORPUS_PREFIX) :] == member and stop.get("step") in names:
        for step in names[names.index(stop["step"]) + 1 :]:
            got[step] = ("bypass", f"IBM ends the job at {stop['step']} and COND=(0,NE) bypasses it (ibm_stops)")
    for row in steps:
        if row.get("only") and data.get("jcl_only"):
            claim(row["step"], "bypass", "COND=ONLY (jcl_only)")
        if row.get("if") and data.get("jcl_if"):
            claim(row["step"], "bypass", "inside an IF the reference runs judge (jcl_if)")
        if row.get("unread"):
            claim(row["step"], "bypass", "IEFBR14: no step of the job reads its datasets")
    return [(n, *got.get(n, ("gap", ""))) for n in names]


def evaluate(
    jcl: dict[str, Any], cases: list[dict[str, Any]], jobs_dir: Path = s2.JOB_CASES, cases_dir: Path = s2.CASES_DIR
) -> tuple[list[tuple[str, str, str, str, str]], list[str]]:
    """((case, job, step, how, why) rows, problems) over every job case."""
    rows: list[tuple[str, str, str, str, str]] = []
    problems: list[str] = []
    gaps: set[tuple[str, str, str]] = set()
    for case in cases:
        name = case["case"]
        data = json.loads((jobs_dir / f"{name}.json").read_text(encoding="utf-8"))
        data.setdefault("job", name)
        seen: set[str] = set()
        for job in sorted(wanted := (set(case["declared_jobs"]) | set(case["step_jobs"])) - NO_JCL.get(name, set())):
            members = jcl.get(case["corpus"], {}).get(job)
            if not members:
                # a chain case's own name is not a JCL job when every step names its job
                if not (job == data["job"] and all(s.get("job") for s in data["steps"]) and len(wanted) > 1):
                    problems.append(f"{name}: no JCL of job {job} (run --write, or add it to NO_JCL)")
                continue
            picked = pick_member(data, members)
            if len(picked) > 1:
                problems.append(f"{name}: job {job} is in {len(picked)} members and the case points at none or several")
            for member in picked:
                for step, how, why in account(data, job, member, members[member], cases_dir, jobs_dir):
                    seen.add(step)
                    key = (name, job, step)
                    if how == "gap":
                        gaps.add(key)
                        why = KNOWN_GAPS.get(key, "")
                        if not why:
                            problems.append(f"{name}: {job} step {step} is not run, assumed or bypassed")
                    rows.append((name, job, step, how, why))
        stray = sorted((data.get("assumed_steps") or {}).keys() - seen)
        problems.extend(f"{name}: assumed_steps names {step}, which no JCL of its jobs has" for step in stray)
    stale = sorted(KNOWN_GAPS.keys() - gaps)
    problems.extend(f"KNOWN_GAPS {key} is no longer a gap: delete it" for key in stale)
    return rows, problems


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["jobs"]


def fixture_text(jcl: dict[str, Any]) -> str:
    note = "generated by tests/tools/s2_step_accounts.py --write; never hand-edit"
    return json.dumps({"note": note, "jobs": jcl}, indent=1, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="rewrite the step fixture from the corpora")
    args = ap.parse_args(argv)
    cases = s2.discover_job_cases()
    if args.write:
        corpora = Path(os.environ["GITGALAXY_MAINFRAME_CORPORA"])
        FIXTURE.write_bytes(fixture_text(jcl_steps(cases, corpora)).encode("utf-8"))
    rows, problems = evaluate(load_fixture(), cases)
    for row in rows:
        print(" | ".join(row))
    print("\n".join(problems), file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
