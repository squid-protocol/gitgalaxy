#!/usr/bin/env python3
"""S4 (operating cycle proven) and S5 (all-Java cycle) of the system ladder, per JCL job (#8888).

An operating cycle is a job case with `"cycle": true`: batch jobs and online tasks (`cics` steps) over the same data, run as
one chain. It has to cross both ways, a task reading what a job left and a job reading what a task left, or it is refused.
One estate-wide exception (owner ruling 2026-12-24): an estate that ships no batch job reading what an online program writes
(`ONE_WAY`) has no such cycle to prove. There a case says `"one_way": true` and crosses from batch to online only; the record
marks it `one_way`.
A JCL job is credited in a cycle when:

  * it is an S3 job (cumulative rungs), and in THIS run every step of the job the forge generated ran equal inside that
    generated job, by S3's own rule (`s3_job_proofs.credit`): a `forged_job` step, or the cycle's `*.forged.json` run;
  * data passed between it and an online task: through `feeds` and GDG generations, directly or through other steps;
  * every step of the cycle ran equal, and every online task showed on its screen what the case says it shows (`cics.shows`):
    two sides that both answer "not found" are equal too (a task a message starts states its reply, `cics.replies`);
  * nothing it read, directly or through other steps, came from a step with an assumed outcome;
  * neither it nor anything it read is an `authored` step, our own variant of the estate's JCL: that proves the variant, so it
    credits no job, not even as assumed.

**S4 (assumed)** (owner ruling 2026-12-23): a job that meets every other condition but is at S3 (assumed), or read, directly or
through other steps, what a step with an assumed outcome left. It is listed in `assumed_jobs` with the register entries it rests
on, a count of its own and never proven. An assumption with no entry in `s2_job_proofs.ASSUMED_BLOCKERS` credits nothing.

**S5 (all-Java cycle)** (owner ruling 2026-12-24): a job credited at S4 in a cycle that ran with `"java_chain": true` and whose
whole chain was equal (`report["java_chain"]["ok"]`): the Java side of every step read what the Java side of the step before
wrote, not the reference side's bytes (`equivalence_job_java.py`). S5 (assumed) is counted apart like S4 (assumed). It is a claim
about the steps' Java, run one by one by this harness: not about one deployed system running by itself.

What S4 does not say: the order of the jobs and when a task runs between them are the case's statement, not read from a
schedule; each step is given the reference side's bytes, which stand for what the Java step before it wrote because that step
compared equal (S5 checks that); the oracle is GnuCOBOL plus stubs and models, not z/OS.

    eval "$(python tests/tools/equivalence_env.py --shell)"; python tests/tools/s4_cycle_proofs.py [--corpora DIR]
        [--case NAME ...] [--jobs N] [--reuse] [--write]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import mainframe_corpus  # noqa: E402
import s2_job_proofs  # noqa: E402
import s3_job_proofs  # noqa: E402
import s_ladder_runs  # noqa: E402

JOB_CLASS = REPO / "tests" / "fixtures" / "job_class.json"
RECORD = REPO / "tests" / "fixtures" / "s4_cycle_proofs.json"
FORMAT = "s4-cycle-proofs/1"

# The estates the one-way rule holds for (owner ruling 2026-12-24): their only operating jobs build files and Db2 tables.
ONE_WAY = frozenset({"cics-genapp", "example-health-apis"})


def sources(case: dict[str, Any]) -> dict[str, set[str]]:
    """{step: the steps whose data it reads}: its feeds, and the last step before it that catalogued each GDG base it reads."""
    made: dict[str, str] = {}
    out: dict[str, set[str]] = {}
    for step in case["steps"]:
        name = str(step["case"])
        reads = {str(f["step"]) for f in (step.get("feeds") or {}).values()}
        reads |= {made[g["base"]] for g in (step.get("gdg_in") or {}).values() if g["base"] in made}
        out[name] = reads
        made |= {base: name for base in (step.get("gdg_out") or {}).values()}
    return out


def upstream(reads: dict[str, set[str]]) -> dict[str, set[str]]:
    """{step: every step its data came from, through any number of steps}. A step reads only earlier ones."""
    out: dict[str, set[str]] = {}
    for name, direct in reads.items():
        out[name] = direct | {s for d in direct for s in out.get(d, set())}
    return out


def job_steps(case: dict[str, Any]) -> dict[str, list[str]]:
    """{JCL job: its steps in the case}. A step with no `job` belongs to the job of the step before it; a task to none."""
    out: dict[str, list[str]] = {}
    job = str(case.get("job", ""))
    for step in case["steps"]:
        if "cics" in step:
            continue
        job = str(step.get("job", job))
        out.setdefault(job, []).append(str(step["case"]))
    return out


def check(case: dict[str, Any]) -> None:
    """Refuse a cycle case that is not one: it crosses from batch to online and back, and each task says what it shows."""
    name = case.get("name", case.get("job"))
    tasks = {str(s["case"]) for s in case["steps"] if "cics" in s}
    said = ("shows", "replies")
    if mute := sorted(str(s["case"]) for s in case["steps"] if "cics" in s and not any(s["cics"].get(k) for k in said)):
        raise SystemExit(f"{name}: a cycle's online task states what its screen shows (cics.shows) or, with no screen, "
                         f"what its reply holds (cics.replies): {', '.join(mute)}")  # fmt: skip
    up = upstream(sources(case))
    to_online = any(up[t] - tasks for t in tasks)
    to_batch = any(up[s] & tasks for s in up if s not in tasks)
    if case.get("one_way") is True:
        if case.get("corpus") not in ONE_WAY:
            raise SystemExit(
                f"{name}: one_way is for an estate with no batch job that reads online data: {sorted(ONE_WAY)}"
            )
        if not to_online or to_batch:
            raise SystemExit(f"{name}: one_way: data passes from a batch step to an online task, and not back")
    elif not (to_online and to_batch):
        raise SystemExit(f"{name}: not a cycle: data must pass from a batch step to an online task and back")


def credit(
    case: dict[str, Any],
    report: dict[str, Any],
    parts: list[dict[str, Any]],
    s3: set[str],
    s3_assumed: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[str], dict[str, str], dict[str, list[str]]]:
    """(S4 jobs, {job of the cycle not credited: why}, {S4 (assumed) job: the register entries it rests on}) of one run."""
    check(case)
    reads, jobs = sources(case), job_steps(case)
    up = upstream(reads)
    tasks = {str(s["case"]) for s in case["steps"] if "cics" in s}
    ran = {str(s.get("case")): s for s in report.get("steps") or []}
    wrong = [n for n in reads if not (ran.get(n) or {}).get("ok")]
    # `model_only` / `cobol_only`: the Java side was not compared
    uncompared = {n for n in reads if any((ran.get(n) or {}).get(k) for k in ("model_only", "cobol_only"))}
    weak = uncompared | {n for n in reads if (ran.get(n) or {}).get("assumed")}
    authored = {str(s["case"]) for s in case["steps"] if s.get("authored")}
    of_job = {n: job for job, steps in jobs.items() for n in steps}
    held = s3_assumed or {}
    forge: dict[str, list[str]] = {}
    covered: set[tuple[str, str]] = set()
    equal: set[tuple[str, str]] = set()
    for p in sorted(parts, key=lambda p: s3_job_proofs.KINDS.index(p["kind"])):
        covered |= {(j, s) for j, s in p["covered"]}
        equal |= {(j, s) for j, s in p.get("assumed") or []}
        for job, steps in p["forge"].items():
            if p["kind"] != "program" or job not in forge:
                forge[job] = steps
    proven, missing, assumed = [], {}, {}
    in_forge, not_forged = s3_job_proofs.credit(forge, covered, set(jobs))
    ran_equal, _ = s3_job_proofs.credit(forge, covered | equal, set(jobs))

    def rests_on(job: str, bad: list[str]) -> list[str]:
        """The register entries a job at S3, proven or assumed, rests on in this cycle; [] when it earns no assumed credit."""
        blockers = [s2_job_proofs.ASSUMED_BLOCKERS.get((str(case.get("corpus")), of_job.get(n, ""))) for n in bad]
        if (job not in s3 and job not in held) or job not in ran_equal or set(bad) & uncompared or None in blockers:
            return []
        own = [held[job]["register"]] if job in held else []
        return sorted({*own, *(b["register"] for b in blockers if b)})

    for job, steps in jobs.items():
        before = {s for n in steps for s in up[n]}
        after = {n for n in up if up[n] & set(steps)}
        if wrong:
            missing[job] = f"the cycle has a step that is not equal: {', '.join(wrong)}"
        elif ours := sorted((before | set(steps)) & authored):
            missing[job] = f"rests on our own variant of the JCL: {', '.join(ours)}"
        elif ((bad := sorted((before | set(steps)) & weak)) or job in held) and not (
            (before | after) & tasks and (on := rests_on(job, bad))
        ):
            missing[job] = f"rests on an assumed or uncompared step: {', '.join(bad) or 'its own (S3 assumed)'}"
        elif bad or job in held:
            assumed[job] = on
        elif not (before | after) & tasks:
            missing[job] = "no data passed between it and an online task"
        elif job not in in_forge:
            missing[job] = not_forged[job]
        elif job not in s3:
            missing[job] = "not at S3"
        else:
            proven.append(job)
    return sorted(proven), missing, assumed


def cycles() -> list[dict[str, Any]]:
    """Every committed cycle case, checked. Reads this repo only: CI has no corpus clone."""
    out = []
    for path in sorted(s2_job_proofs.JOB_CASES.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        if case.get("cycle") is True:
            case["name"] = path.stem
            check(case)
            out.append(case)
    return out


def cycle_cases(only: set[str] | None = None) -> list[dict[str, Any]]:
    """The committed cycles as `s3_job_proofs.plan` rows (their runs are S3's), each with its case. Needs the corpora."""
    rows = {r["case"]: r for r in s3_job_proofs.plan(s2_job_proofs.load())}
    out = []
    for case in cycles():
        name = case["name"]
        if only and name not in only:
            continue
        if name not in rows:
            raise SystemExit(f"{name}: a cycle with no step run through a generated job")
        out.append({**rows[name], "spec_case": case})
    if only and (unknown := sorted(only - {r["case"] for r in out})):
        raise SystemExit(f"not a cycle case: {', '.join(unknown)}")
    return out


def _members(results: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[tuple[str, str], set[str]]:
    """{(estate, job): the JCL members of that JOB name a cycle credited}, for the steps that name their member."""
    out: dict[tuple[str, str], set[str]] = {}
    for row, result in results:
        for step in row["spec_case"]["steps"]:
            jcl = next((v["jcl"] for v in step.values() if isinstance(v, dict) and "jcl" in v), None)
            if jcl and step.get("job") in {*result["proven"], *(result.get("assumed") or {})}:
                out.setdefault((row["corpus"], step["job"]), set()).add(jcl)
    return out


def _same_name(estate: str) -> dict[str, int]:
    """{JOB name: how many of the estate's operating members have it}, for the names more than one has."""
    jobs = (json.loads(JOB_CLASS.read_text(encoding="utf-8"))["estates"].get(estate) or {}).get("operating_jobs", [])
    return {j: jobs.count(j) for j in set(jobs) if jobs.count(j) > 1}


Results = list[tuple[dict[str, Any], dict[str, Any]]]


def _by_estate(
    results: Results,
) -> tuple[dict[str, set[str]], dict[str, dict[str, list[str]]], dict[str, dict[str, str]]]:
    """({estate: its proven jobs}, {estate: {assumed job: registers}}, {estate: {job: why no cycle credits it}})."""
    done: dict[str, set[str]] = {}
    why: dict[str, dict[str, str]] = {}
    on: dict[str, dict[str, list[str]]] = {}
    for row, result in results:
        done.setdefault(row["corpus"], set()).update(result["proven"])
        for job, registers in (result.get("assumed") or {}).items():
            mine = on.setdefault(row["corpus"], {})
            mine[job] = sorted({*mine.get(job, []), *registers})
        for job, reason in result["missing"].items():
            why.setdefault(row["corpus"], {}).setdefault(job, reason)
    members = _members(results)
    for estate in {*done, *on}:  # the ladder counts by name: a name two members share needs both
        for job, count in _same_name(estate).items():
            if len(members.get((estate, job), ())) < count:
                done.get(estate, set()).discard(job)
                on.get(estate, {}).pop(job, None)
                why.setdefault(estate, {}).setdefault(
                    job, f"{count} members have this JOB name, not all are in a cycle"
                )
    return done, on, why


def record(results: Results, s3: dict[str, list[str]]) -> dict[str, Any]:
    """The record of (cycle row, its result): a job is at S4 when any cycle credits it, at S5 when an all-Java one does."""
    done, on, why = _by_estate(results)
    java, java_on, _ = _by_estate([(row, result) for row, result in results if result.get("all_java")])
    estates = {}
    for estate, jobs in sorted(s3.items()):
        mine = done.get(estate, set())
        reasons = {j: why.get(estate, {}).get(j, "in no cycle case") for j in sorted(set(jobs) - mine)}
        estates[estate] = {"proven_jobs": sorted(mine), "not_proven": reasons}
        if apart := {j: {"registers": r} for j, r in sorted(on.get(estate, {}).items()) if j not in mine}:
            estates[estate]["assumed_jobs"] = apart
            estates[estate]["not_proven"] = {j: r for j, r in reasons.items() if j not in apart}
        at_s5 = java.get(estate, set())
        assumed_s5 = {j: {"registers": r} for j, r in sorted(java_on.get(estate, {}).items()) if j not in at_s5}
        estates[estate]["s5"] = {"proven_jobs": sorted(at_s5), "assumed_jobs": assumed_s5}
    cycles = [{"case": row["case"], "corpus": row["corpus"], "steps": len(row["spec_case"]["steps"]),
               "tasks": [s["case"] for s in row["spec_case"]["steps"] if "cics" in s],
               "proven_jobs": result["proven"], "not_proven": result["missing"],
               **({"assumed_jobs": result["assumed"]} if result.get("assumed") else {}),
               **({"one_way": True} if row["spec_case"].get("one_way") is True else {}),
               **({"all_java": True} if result.get("all_java") else {})}
              for row, result in results]  # fmt: skip
    return {"format": FORMAT, "commit": s2_job_proofs._head_commit(), "cycles": cycles, "estates": estates}


def load(path: Path = RECORD) -> dict[str, list[str]] | None:
    """Recorded S4 job names per estate; None when there is no record (S4 is then "not measured")."""
    return s3_job_proofs.load(path)


def load_assumed(path: Path = RECORD) -> dict[str, dict[str, dict[str, Any]]]:
    """Recorded S4 (assumed) jobs per estate, {} for none."""
    return s3_job_proofs.load_assumed(path)


def _s5(path: Path) -> dict[str, dict[str, Any]] | None:
    if not path.is_file():
        return None
    rows = json.loads(path.read_text(encoding="utf-8"))["estates"]
    return {e: row["s5"] for e, row in rows.items() if "s5" in row} or None


def load_s5(path: Path = RECORD) -> dict[str, list[str]] | None:
    """Recorded S5 job names per estate; None when the record holds none (S5 is then "not measured")."""
    rows = _s5(path)
    return None if rows is None else {e: row["proven_jobs"] for e, row in rows.items()}


def load_s5_assumed(path: Path = RECORD) -> dict[str, dict[str, dict[str, Any]]]:
    """Recorded S5 (assumed) jobs per estate, {} for none."""
    return {e: row["assumed_jobs"] for e, row in (_s5(path) or {}).items() if row["assumed_jobs"]}


def load_one_way(path: Path = RECORD) -> dict[str, list[str]]:
    """{estate: its S4 jobs, proven or assumed, that only a one-way cycle credits}: the report says so beside the count."""
    if not path.is_file():
        return {}
    one: dict[str, set[str]] = {}
    both: dict[str, set[str]] = {}
    for c in json.loads(path.read_text(encoding="utf-8")).get("cycles") or []:
        jobs = {*c["proven_jobs"], *(c.get("assumed_jobs") or {})}
        (one if c.get("one_way") else both).setdefault(c["corpus"], set()).update(jobs)
    return {e: left for e, jobs in sorted(one.items()) if (left := sorted(jobs - both.get(e, set())))}


def run_case(
    row: dict[str, Any], work: Path, env: dict[str, str], s3: set[str], s3_assumed: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    parts = s3_job_proofs.run_case({k: v for k, v in row.items() if k != "spec_case"}, work, env)["parts"]
    report = json.loads((work / row["case"] / "report.json").read_text(encoding="utf-8"))
    case = {**row["spec_case"], "corpus": row["corpus"]}
    proven, missing, assumed = credit(case, report, parts, s3, s3_assumed)
    all_java = (report.get("java_chain") or {}).get("ok") is True
    return {"proven": proven, "missing": missing, "assumed": assumed, "all_java": all_java}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--corpora", type=Path, default=None, help="mainframe corpora root (or GITGALAXY_MAINFRAME_CORPORA)"
    )
    ap.add_argument("--case", action="append", default=[], help="only this cycle; writes nothing")
    ap.add_argument("--write", action="store_true", help=f"rewrite {RECORD.relative_to(REPO)}")
    s_ladder_runs.add_arguments(ap)
    args = ap.parse_args(argv)
    if args.case and args.write:
        ap.error("--write records every cycle: leave out --case")
    if args.corpora is not None:
        os.environ["GITGALAXY_MAINFRAME_CORPORA"] = str(args.corpora)
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    s3 = s3_job_proofs.load() or {}
    rows = cycle_cases(set(args.case) or None)
    with tempfile.TemporaryDirectory(prefix="s4-proofs-") as tmp:

        def unit(row: dict[str, Any]) -> s_ladder_runs.Unit:
            corpus = mainframe_corpus.require_clone(mainframe_corpus.select([row["corpus"]])[0])
            mine = set(s3.get(row["corpus"], []))
            held = s3_job_proofs.load_assumed().get(row["corpus"]) or {}
            return s_ladder_runs.Unit(row["case"], corpus, lambda: run_case(row, Path(tmp), env, mine, held),
                                      lambda r: bool(r["proven"]) and not r["missing"], json.dumps([sorted(mine), sorted(held)]))  # fmt: skip

        results = s_ladder_runs.run_all("s4", [unit(r) for r in rows], args.reuse, args.jobs)
    payload = record(list(zip(rows, results, strict=True)), s3)
    for c in payload["cycles"]:
        rung = "S5" if c.get("all_java") else "S4"
        print(f"{c['case']}: {rung} {len(c['proven_jobs'])}: {', '.join(c['proven_jobs']) or 'none'}")
        for job, registers in (c.get("assumed_jobs") or {}).items():
            print(f"    {rung} (assumed), counted apart: {job}, register {', '.join(registers)}")
        for job, reason in c["not_proven"].items():
            print(f"    not {job}: {reason}")
    if args.write:
        RECORD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {RECORD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
