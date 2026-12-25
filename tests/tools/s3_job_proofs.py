#!/usr/bin/env python3
"""S3 (chain proven from the JCL) of the system ladder, per JCL job (#11323, #8888).

S3 is S2 with the wiring read from the JCL by the GENERATED job. A job is credited when every step of the job the forge
generated (procedure steps expanded) ran inside that generated Spring Batch job and compared equal. Two runs can show it:

  program   a job case step with `forged_job` (the proven port is the service of the generated job's step): the step is
            equal, not assumed. `equivalence.py run <case>`. With `forged_job.whole_job` the same launch also shows the
            job's EARLIER steps: each one named there wrote the records its reference step wrote and ended with its
            return code. They read what the job itself wrote, only the data sets the job finds are staged.
  utility   a run of a job with utility steps only (`equivalence_forged_spring.py`, nothing is stubbed), from a
            `tests/equivalence/jobs/*.forged.json` spec or one derived from a one-step IDCAMS job case
            (`equivalence_forged_utility.py`): every step row of the job is equal as shipped (`strict`), every dataset row of the job is
            equal, and every chain step of the job that wrote data has a dataset row.
  whole     a job case whose one step runs the whole generated job itself (`WHOLE`: DSNTIAUL, DSNTEP2, DSNTIAD, TXT2PDF, FTP):
            the case is equal and every step of the generated job ran (`generated_job` in its report).

**S3 (assumed)** (owner ruling 2026-12-23): a job at S2 (assumed) (`s2_job_proofs.ASSUMED_CREDIT`) whose every step passes the
same test, where "equal" may rest on the job's stated assumption. Recorded in `assumed_jobs` with its register entry (why not, in
`assumed_not`), a count of its own: never in `proven_jobs`, and an assumed step never helps to prove another job.

A `forged_job` job has no spec, so its step list is read from the job config the forge generated for the run
(`generated_steps`). An IEFBR14 step of it is credited (`delete_steps`) only when it is unconditional, runs before the proven step
(a failed step ends the job, so the proven step would not have run) and every data set it names is one the proven step
writes and the case compares: the delete is then followed by an equal rewrite. Any other step keeps the job out.

A program step that ran as the harness's stub service (the `.forged.json` run of an application job) is never credit: it
returns the chain's condition code and writes nothing. A job with no forge step list (no spec, written or derived, names it)
is not credited. Only S2 jobs are recorded (cumulative rungs). The oracle is GnuCOBOL plus stubs and models, not z/OS. A
record format a spec or case states because the job's own DDs do not (`datasets`, `forged_job.dcb`) is test input cited
from the estate, not wiring.

    eval "$(python tests/tools/equivalence_env.py --shell)"; python tests/tools/s3_job_proofs.py [--corpora DIR]
        [--job JCLJOB ... | --case NAME ...] [--jobs N] [--reuse] [--write]

Each job case is one unit: its chain run once, then every Spring run that can credit it. Units run `--jobs` at a time and
`--reuse` takes kept results whose inputs are unchanged (`s_ladder_runs.py`). `--job` / `--case` report on those only and
never write: a record always covers every case.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import equivalence_forged_utility as utility  # noqa: E402
import mainframe_corpus  # noqa: E402
import s2_job_proofs  # noqa: E402
import s_ladder_runs  # noqa: E402

JOB_CASES = s2_job_proofs.JOB_CASES
RECORD = REPO / "tests" / "fixtures" / "s3_job_proofs.json"
FORMAT = "s3-job-proofs/1"


# the job-case steps that run the whole generated job themselves
WHOLE = frozenset({"dsntiaul", "dsntep2", "dsntiad", "txt2pdf", "ftp"})
_UNCOMPARED = ("model_only", "cobol_only")  # the Java side was not compared


def program_steps(case: dict[str, Any], report: dict[str, Any], assumed: bool = False) -> set[tuple[str, str]]:
    """(JCL job, JCL step) each `forged_job` step of one job case proved through its generated job, with the earlier steps of
    that launch its `whole_job` compared (`job_steps`), each only when its own reference step is a proven one. A step IBM
    bypasses after it ends the job (`ibm_stops`) has no reference run: it is credited when the launch bypassed it too. `assumed`: a step equal on an assumption counts."""
    no = _UNCOMPARED if assumed else ("assumed", *_UNCOMPARED)

    def sound(row: dict[str, Any] | None) -> bool:
        return bool(row and row.get("ok")) and not any(row.get(k) for k in no)

    ran = {str(s.get("case")): s for s in report.get("steps") or []}
    out: set[tuple[str, str]] = set()
    for step in case.get("steps") or []:
        forged, got = step.get("forged_job"), ran.get(str(step.get("case")))
        if not forged or not got or not sound(got):
            continue
        out.add((str(forged["job"]), str(forged["step"])))
        for name, row in (got.get("job_steps") or {}).items():
            if row.get("ok") and (row.get("bypassed") or sound(ran.get(str(row.get("case"))))):
                out.add((str(forged["job"]), str(name)))
    return out


_BUILT = re.compile(r'new StepBuilder\("([^"]+)"')
_TASKLET = re.compile(r"\.tasklet\((?:steps\.dropping\()?steps\.(?!dropping\b)(\w+)\(([^()]*)")
_DDS = re.compile(r"List<Dd> (DDS_\w+) = (.*);")
_DD_DSN = re.compile(r'new Dd\("([^"]+)", "([^"]+)"')


def generated_steps(config: str) -> list[dict[str, Any]]:
    """Each step of a generated JobConfig, in order: its JCL name, the `JclSteps` method it runs, whether it has no COND / IF,
    and {DD: DSN}. A step this cannot read is an error, never left out."""
    dds = {name: dict(_DD_DSN.findall(body)) for name, body in _DDS.findall(config)}
    parts = _BUILT.split(config)[1:]
    out = []
    for name, body in zip(parts[::2], parts[1::2], strict=True):
        m = _TASKLET.search(body)
        if not m:
            raise ValueError(f"step {name}: no tasklet read in the generated job")
        conds = [a.strip() for a in m[2].split(",")][2:5]
        out.append({"step": name, "runs": m[1], "always": conds == ["null"] * 3,
                    "dds": dds.get("DDS_" + re.sub(r"\W", "_", name), {})})  # fmt: skip
    return out


def delete_steps(steps: list[dict[str, Any]], proven: str, compared: set[str]) -> set[str]:
    """The IEFBR14 steps credited with the program step `proven` (see the module docstring); `compared` is its DDs."""
    at = next((i for i, s in enumerate(steps) if s["step"] == proven), 0)
    rewritten = {dsn for dd, dsn in steps[at]["dds"].items() if dd in compared} if steps else set()
    return {
        s["step"]
        for s in steps[:at]
        if s["runs"] == "iefbr14" and s["always"] and s["dds"] and set(s["dds"].values()) <= rewritten
    }


def program_job(case: dict[str, Any], report: dict[str, Any], keep: Path) -> tuple[dict[str, list[str]], set]:
    """({job: its generated steps}, the IEFBR14 (job, step) pairs credited) of a case's `forged_job` steps."""
    ran = {str(s.get("case")): s for s in report.get("steps") or []}
    done = program_steps(case, report)
    forge: dict[str, list[str]] = {}
    deleted: set[tuple[str, str]] = set()
    for step in case.get("steps") or []:
        if not (forged := step.get("forged_job")):
            continue
        config = f"{forged['config']}.java"
        found = sorted(keep.glob(f"step*-{step['case']}/java/**/src/main/java/**/batch/{config}"))
        if not found:
            raise SystemExit(f"{step['case']}: the run kept no generated {config}")
        steps = generated_steps(found[0].read_text(encoding="utf-8"))
        job, name = str(forged["job"]), str(forged["step"])
        forge[job] = [s["step"] for s in steps]
        if (job, name) in done:
            outputs = ran[str(step["case"])].get("outputs") or {}
            deleted |= {(job, s) for s in delete_steps(steps, name, set(outputs))}
    return forge, deleted


def whole_job(report: dict[str, Any]) -> tuple[dict[str, list[str]], set[tuple[str, str]]]:
    """({job: its generated steps}, the (job, step) pairs that ran equal) of a case that ran the whole generated job."""
    forge: dict[str, list[str]] = {}
    done: set[tuple[str, str]] = set()
    for row in report.get("steps") or []:
        if made := row.get("generated_job"):
            forge[made["job"]] = list(made["steps"])
            if row.get("ok") and not any(row.get(k) for k in _UNCOMPARED):
                done |= {(made["job"], s) for s in made["ran"]}
    return forge, done


def utility_jobs(result: dict[str, Any], report: dict[str, Any], assumed: bool = False) -> dict[str, set[str]]:
    """job -> the JCL steps a `.forged.json` run proved, for the utility-only jobs whose every row and dataset is equal.
    `assumed`: a step equal on an assumption counts."""
    out: dict[str, set[str]] = {}
    chain = {str(s.get("case")): s for s in report.get("steps") or []}
    for job, info in (result.get("jobs") or {}).items():
        rows = [r for r in result.get("rows") or [] if r["job"] == job]
        data = [d for d in result.get("datasets") or [] if d.get("job") == job]
        if info.get("kind") != "utility (forged)" or not rows or not data:
            continue
        if any(m["modes"]["strict"]["status"] != "equal" for m in (*rows, *data)):
            continue
        steps = [chain.get(r["case"]) for r in rows]
        if any(s is None or not s.get("ok") or (s.get("assumed") and not assumed) for s in steps):
            continue
        compared = {d["case"] for d in data}
        if any((s.get("outputs") or s.get("gdg_created")) and s["case"] not in compared for s in steps if s):
            continue  # a step wrote data the Spring run never compared
        out[job] = {j for r in rows for j in r["jcl_steps"]}
    return out


def credit(
    forge_steps: dict[str, list[str]], covered: set[tuple[str, str]], s2: set[str]
) -> tuple[list[str], dict[str, str]]:
    """(S3 jobs, {S2 job not credited: why}) over the jobs a forge run lists."""
    proven: list[str] = []
    missing: dict[str, str] = {}
    for job in sorted(s2):
        steps = forge_steps.get(job)
        if not steps:
            missing[job] = "no forged run of the job"
        elif rest := [s for s in steps if (job, s) not in covered]:
            missing[job] = f"not run equal through the generated job: {', '.join(rest)}"
        else:
            proven.append(job)
    return proven, missing


def credited(estate: str) -> dict[str, dict[str, Any]]:
    """The estate's S2 (assumed) jobs with their recorded entry: the only ones that can be at S3 (assumed)."""
    mine = s2_job_proofs.load_assumed().get(estate) or {}
    allowed = s2_job_proofs.credited_on_assumption(estate, mine)
    return {job: why for job, why in mine.items() if job in allowed}


def load_assumed(path: Path = RECORD) -> dict[str, dict[str, dict[str, Any]]]:
    """Recorded `assumed_jobs` per estate ({} for none): the jobs at this rung on a named assumption, never proven ones."""
    estates = json.loads(path.read_text(encoding="utf-8")).get("estates") or {} if path.is_file() else {}
    return {estate: row["assumed_jobs"] for estate, row in estates.items() if row.get("assumed_jobs")}


def load(path: Path = RECORD) -> dict[str, list[str]] | None:
    """Recorded S3 job names per estate; None when there is no record (S3 is then "not measured")."""
    if not path.is_file():
        return None
    estates = json.loads(path.read_text(encoding="utf-8")).get("estates") or {}
    return {estate: list(row.get("proven_jobs") or []) for estate, row in estates.items()}


def _run(argv: list[str], env: dict[str, str], wrote: Path) -> dict[str, Any]:
    """Run a harness. Its exit code is not the verdict (a case with one unproven job exits 1); a missing result is an
    error, never an empty one: a rewrite of the record must not drop a credit because the box lacks a tool."""
    wrote.unlink(missing_ok=True)
    proc = subprocess.run([sys.executable, *argv], cwd=REPO, env=env, capture_output=True, text=True, check=False)  # noqa: S603
    if not wrote.is_file():
        raise SystemExit(f"{' '.join(argv)}: wrote no {wrote.name}\n{proc.stdout[-3000:]}{proc.stderr[-3000:]}")
    return dict(json.loads(wrote.read_text(encoding="utf-8")))


# What one job case can be credited by, in the order the record merges them: a later kind's step list replaces an earlier one's.
KINDS = ("program", "spec", "derived", "whole")


def plan(s2: dict[str, list[str]], only: set[str] | None = None) -> list[dict[str, Any]]:
    """Each job case with a run that could credit a job: {case, corpus, program, specs, derived}. `only`: these cases, or
    the ones that declare or forge these JCL jobs."""
    out: dict[str, dict[str, Any]] = {}
    for info in s2_job_proofs.discover_job_cases():
        case = json.loads((JOB_CASES / f"{info['case']}.json").read_text(encoding="utf-8"))
        jobs = set(case.get("declared_jobs") or info["declared_jobs"])
        derived = False
        if jobs & {*s2.get(info["corpus"], []), *credited(info["corpus"])}:  # else nothing a derived run could credit
            try:
                utility.derive(case, utility.corpus_of(case))
                derived = True
            except (utility.NotDerivable, utility.job_harness.Unsupported):
                pass
        program = any("forged_job" in s for s in case["steps"])
        whole = any(WHOLE & set(s) for s in case["steps"])
        out[info["case"]] = {"case": info["case"], "corpus": info["corpus"], "program": program, "specs": [],
                             "derived": derived, "whole": whole, "jobs": jobs}  # fmt: skip
    for path in sorted(JOB_CASES.glob("*.forged.json")):
        spec = json.loads(path.read_text(encoding="utf-8"))
        name = str(spec["case"])
        row = out.setdefault(name, {"case": name, "corpus": str(spec["corpus"]), "program": False, "specs": [],
                                    "derived": False, "whole": False, "jobs": set()})  # fmt: skip
        row["specs"].append(path.name)
        row["jobs"] |= set(spec.get("jobs") or {})
    rows = [r for r in out.values() if r["program"] or r["specs"] or r["derived"] or r["whole"]]
    if only is None:
        return rows
    if unknown := sorted(only - {r["case"] for r in rows} - {j for r in rows for j in r["jobs"]}):
        raise SystemExit(f"no forged run covers: {', '.join(unknown)} (`s_ladder.py next` says why)")
    return [r for r in rows if r["case"] in only or r["jobs"] & only]


def _part(
    kind: str, run: str, forge: dict[str, list[str]], covered: set[tuple[str, str]], equal: set[tuple[str, str]]
) -> dict[str, Any]:
    """`covered`: the steps proved; `assumed`: the ones only `equal`, resting on an assumption."""
    return {"kind": kind, "run": run, "forge": forge, "covered": sorted([j, s] for j, s in covered),
            "assumed": sorted([j, s] for j, s in equal - covered)}  # fmt: skip


def run_case(row: dict[str, Any], work: Path, env: dict[str, str]) -> dict[str, Any]:
    """Every credit run of one job case: its chain, then the Spring runs. {"parts": [...]}, JSON-able."""
    name = row["case"]
    keep = work / name
    argv = [str(TOOLS / "equivalence.py"), "run", name, "--keep", str(keep)]
    report = _run(argv, env, keep / "report.json")
    parts: list[dict[str, Any]] = []

    def spring(kind: str, run: str, argv: list[str], out: Path) -> None:
        result = _run([*argv, "--json", str(out)], env, out)
        forge = {job: info["steps"] for job, info in result["jobs"].items()}
        done, equal = ({(job, s) for job, steps in utility_jobs(result, report, a).items() for s in steps}
                       for a in (False, True))  # fmt: skip
        parts.append(_part(kind, run, forge, done, equal))

    if row["program"]:
        case = json.loads((JOB_CASES / f"{name}.json").read_text(encoding="utf-8"))
        steps, deleted = program_job(case, report, keep)
        done = program_steps(case, report) | deleted
        parts.append(_part("program", name, steps, done, program_steps(case, report, True) | deleted))
    for spec in row["specs"]:
        stem = spec.removesuffix(".json")
        argv = [str(TOOLS / "equivalence_forged_spring.py"), "--spec", str(JOB_CASES / spec)]
        spring("spec", stem, [*argv, "--report", str(keep / "report.json")], work / f"{stem}.spring.json")
    if row["derived"]:
        argv = [str(TOOLS / "equivalence_forged_utility.py"), name, "--keep", str(keep)]
        spring("derived", f"{name} (derived)", argv, work / f"{name}.derived.json")
    if row["whole"]:
        steps, equal = whole_job(report)
        on = {str(made["job"]) for s in report["steps"] if (made := s.get("generated_job")) and s.get("assumed")}
        parts.append(_part("whole", name, steps, {(j, s) for j, s in equal if j not in on}, equal))
    print(f"[ran] {name}: {_say(parts)}", flush=True)
    return {"parts": parts}


def _open_steps(part: dict[str, Any]) -> dict[str, list[str]]:
    done = {(j, s) for j, s in [*part["covered"], *part["assumed"]]}
    return {j: rest for j, steps in part["forge"].items() if (rest := [s for s in steps if (j, s) not in done])}


def _say(parts: list[dict[str, Any]]) -> str:
    said = []
    for p in parts:
        left = _open_steps(p)
        on = {j for j, _ in p["assumed"]}
        said += [f"{j} not equal: {', '.join(left[j])}" if j in left else f"{j} equal" + " (assumed)" * (j in on)
                 for j in p["forge"]]  # fmt: skip
    return "; ".join(said)


def full_pass(result: dict[str, Any]) -> bool:
    """Every step of every job of every run is credited: only such a result is kept for reuse."""
    return bool(result["parts"]) and not any(_open_steps(p) for p in result["parts"])


def record(s2: dict[str, list[str]], results: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """The record from each case's (corpus, result)."""
    covered: dict[str, set[tuple[str, str]]] = {}
    equal: dict[str, set[tuple[str, str]]] = {}
    failed: dict[
        str, dict[str, str]
    ] = {}  # two members can share a JOB name: one whole run that is not equal stops both
    forge_steps: dict[str, dict[str, list[str]]] = {}
    runs: set[str] = set()
    parts = [(estate, p) for estate, result in results for p in result["parts"]]
    for estate, p in sorted(parts, key=lambda x: (KINDS.index(x[1]["kind"]), x[1]["run"])):
        covered.setdefault(estate, set()).update((j, s) for j, s in p["covered"])
        equal.setdefault(estate, set()).update((j, s) for j, s in p["assumed"])
        if p["kind"] == "whole":
            failed.setdefault(estate, {}).update({j: f"{p['run']}: not run equal: {', '.join(rest)}"
                                                  for j, rest in _open_steps(p).items()})  # fmt: skip
        mine = forge_steps.setdefault(estate, {})
        for job, steps in p["forge"].items():
            if p["kind"] != "program" or job not in mine:
                mine[job] = steps
        runs.add(p["run"])
    estates = {}
    for estate, jobs in sorted(s2.items()):
        steps, done = forge_steps.get(estate, {}), covered.get(estate, set())
        proven, missing = credit(steps, done, set(jobs))
        estates[estate] = {"proven_jobs": proven, "not_proven": missing}
        allowed = credited(estate)
        passed, left = credit(steps, done | equal.get(estate, set()), set(allowed))
        left |= {j: why for j, why in failed.get(estate, {}).items() if j in allowed}
        if on := {j: {"register": allowed[j]["register"]} for j in passed if j not in left}:
            estates[estate]["assumed_jobs"] = on
        if left:
            estates[estate]["assumed_not"] = left
    return {"format": FORMAT, "commit": s2_job_proofs._head_commit(), "runs": sorted(runs), "estates": estates}


def measure(
    work: Path, env: dict[str, str], only: set[str] | None = None, reuse: bool = False, jobs: int = 1
) -> dict[str, Any]:
    s2 = s2_job_proofs.load()
    rows = plan(s2, only)

    def unit(row: dict[str, Any]) -> s_ladder_runs.Unit:
        corpus = mainframe_corpus.require_clone(mainframe_corpus.select([row["corpus"]])[0])
        what = json.dumps([row["program"], row["specs"], row["derived"], row["whole"], sorted(credited(row["corpus"]))])
        return s_ladder_runs.Unit(row["case"], corpus, lambda: run_case(row, work, env), full_pass, what)

    results = s_ladder_runs.run_all("s3", [unit(r) for r in rows], reuse, jobs)
    return record(s2, [(r["corpus"], got) for r, got in zip(rows, results, strict=True)])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--corpora", type=Path, default=None, help="mainframe corpora root (or GITGALAXY_MAINFRAME_CORPORA)"
    )
    ap.add_argument("--job", action="append", default=[], help="only the cases that run this JCL job; writes nothing")
    ap.add_argument("--case", action="append", default=[], help="only this job case; writes nothing")
    ap.add_argument("--write", action="store_true", help=f"rewrite {RECORD.relative_to(REPO)}")
    s_ladder_runs.add_arguments(ap)
    args = ap.parse_args(argv)
    only = {*args.job, *args.case} or None
    if only and args.write:
        ap.error("--write records every case: leave out --job / --case (--reuse skips the unchanged ones)")
    if args.corpora is not None:
        os.environ["GITGALAXY_MAINFRAME_CORPORA"] = str(args.corpora)  # `derive` reads it here too
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    if args.corpora is not None:
        env["GITGALAXY_MAINFRAME_CORPORA"] = str(args.corpora)
    with tempfile.TemporaryDirectory(prefix="s3-proofs-") as tmp:
        payload = measure(Path(tmp), env, only, args.reuse, args.jobs)
    if only:  # the rows above are the answer: the ladder's counts need every case
        left = {j: why for row in payload["estates"].values() for j, why in row["not_proven"].items() if j in args.job}
        for job, why in sorted(left.items()):
            print(f"{job}: {why}")
        return 1 if left else 0
    for estate, row in payload["estates"].items():
        print(f"{estate}: S3 {len(row['proven_jobs'])} of {len(row['proven_jobs']) + len(row['not_proven'])} S2 jobs: "
              f"{', '.join(row['proven_jobs']) or 'none'}")  # fmt: skip
        if on := row.get("assumed_jobs"):
            print(f"    S3 (assumed), counted apart: {', '.join(on)}")
    if args.write:
        RECORD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {RECORD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
