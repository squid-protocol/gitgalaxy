#!/usr/bin/env python3
"""S3 (chain proven from the JCL) of the system ladder, per JCL job (#11323, #8888).

S3 is S2 with the wiring read from the JCL by the GENERATED job. A job is credited when every step of the job the forge
generated (procedure steps expanded) ran inside that generated Spring Batch job and compared equal. Two runs can show it:

  program   a job case step with `forged_job` (the proven port is the service of the generated job's step): the step is
            equal, not assumed. `equivalence.py run <case>`.
  utility   a run of a job with utility steps only (`equivalence_forged_spring.py`, nothing is stubbed), from a
            `tests/equivalence/jobs/*.forged.json` spec or one derived from a one-step IDCAMS job case
            (`equivalence_forged_utility.py`): every step row of the job is equal as shipped (`strict`), every dataset row of the job is
            equal, and every chain step of the job that wrote data has a dataset row.

A `forged_job` job has no spec, so its step list is read from the job config the forge generated for the run
(`generated_steps`). An IEFBR14 step of it is credited (`delete_steps`) only when it is unconditional, runs before the proven step
(a failed step ends the job, so the proven step would not have run) and every data set it names is one the proven step
writes and the case compares: the delete is then followed by an equal rewrite. Any other step keeps the job out.

A program step that ran as the harness's stub service (the `.forged.json` run of an application job) is never credit: it
returns the chain's condition code and writes nothing. A job with no forge step list (no spec, written or derived, names it)
is not credited. Only S2 jobs are recorded (cumulative rungs). The oracle is GnuCOBOL plus stubs and models, not z/OS. A
record format a spec or case states because the job's own DDs do not (`datasets`, `forged_job.dcb`) is test input cited
from the estate, not wiring.

    eval "$(python tests/tools/equivalence_env.py --shell)"; python tests/tools/s3_job_proofs.py [--corpora DIR] [--write]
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
import s2_job_proofs  # noqa: E402

JOB_CASES = s2_job_proofs.JOB_CASES
RECORD = REPO / "tests" / "fixtures" / "s3_job_proofs.json"
FORMAT = "s3-job-proofs/1"


def program_steps(case: dict[str, Any], report: dict[str, Any]) -> set[tuple[str, str]]:
    """(JCL job, JCL step) each `forged_job` step of one job case proved through its generated job."""
    ran = {str(s.get("case")): s for s in report.get("steps") or []}
    out: set[tuple[str, str]] = set()
    for step in case.get("steps") or []:
        forged, got = step.get("forged_job"), ran.get(str(step.get("case")))
        if forged and got and got.get("ok") and not any(got.get(k) for k in ("assumed", "model_only", "cobol_only")):
            out.add((str(forged["job"]), str(forged["step"])))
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


def utility_jobs(result: dict[str, Any], report: dict[str, Any]) -> dict[str, set[str]]:
    """job -> the JCL steps a `.forged.json` run proved, for the utility-only jobs whose every row and dataset is equal."""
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
        if any(s is None or not s.get("ok") or s.get("assumed") for s in steps):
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


def measure(work: Path, env: dict[str, str]) -> dict[str, Any]:
    s2 = s2_job_proofs.load()
    reports: dict[str, dict[str, Any]] = {}
    covered: dict[str, set[tuple[str, str]]] = {}
    forge_steps: dict[str, dict[str, list[str]]] = {}
    runs: list[str] = []

    def chain(name: str) -> dict[str, Any]:
        if name not in reports:
            keep = work / name
            argv = [str(TOOLS / "equivalence.py"), "run", name, "--keep", str(keep)]
            reports[name] = _run(argv, env, keep / "report.json")
        return reports[name]

    for info in s2_job_proofs.discover_job_cases():
        case = json.loads((JOB_CASES / f"{info['case']}.json").read_text(encoding="utf-8"))
        if any("forged_job" in s for s in case["steps"]):
            report = chain(info["case"])
            steps, deleted = program_job(case, report, work / info["case"])
            covered.setdefault(info["corpus"], set()).update(program_steps(case, report) | deleted)
            for job, names in steps.items():
                forge_steps.setdefault(info["corpus"], {}).setdefault(job, names)
            runs.append(info["case"])
    for path in sorted(JOB_CASES.glob("*.forged.json")):
        spec = json.loads(path.read_text(encoding="utf-8"))
        estate, name = str(spec["corpus"]), str(spec["case"])
        report = chain(name)
        out = work / f"{path.stem}.json"
        argv = [str(TOOLS / "equivalence_forged_spring.py"), "--spec", str(path)]
        result = _run([*argv, "--report", str(work / name / "report.json"), "--json", str(out)], env, out)
        for job, row in result["jobs"].items():
            forge_steps.setdefault(estate, {})[job] = row["steps"]
        for job, steps in utility_jobs(result, report).items():
            covered.setdefault(estate, set()).update((job, s) for s in steps)
        runs.append(path.stem)

    for info in s2_job_proofs.discover_job_cases():
        case = json.loads((JOB_CASES / f"{info['case']}.json").read_text(encoding="utf-8"))
        estate, name = info["corpus"], info["case"]
        if not set(case.get("declared_jobs") or info["declared_jobs"]) & set(s2.get(estate, [])):
            continue  # no S2 job: nothing this run could credit
        try:
            utility.derive(case, utility.corpus_of(case))
        except (utility.NotDerivable, utility.job_harness.Unsupported):
            continue
        out = work / f"{name}.forged.json"
        argv = [str(TOOLS / "equivalence_forged_utility.py"), name, "--keep", str(work / name), "--json", str(out)]
        result = _run(argv, env, out)
        report = json.loads((work / name / "report.json").read_text(encoding="utf-8"))
        for job, row in result["jobs"].items():
            forge_steps.setdefault(estate, {})[job] = row["steps"]
        for job, steps in utility_jobs(result, report).items():
            covered.setdefault(estate, set()).update((job, s) for s in steps)
        runs.append(f"{name} (derived)")

    estates = {}
    for estate, jobs in sorted(s2.items()):
        proven, missing = credit(forge_steps.get(estate, {}), covered.get(estate, set()), set(jobs))
        estates[estate] = {"proven_jobs": proven, "not_proven": missing}
    return {
        "format": FORMAT,
        "commit": s2_job_proofs._head_commit(),
        "runs": sorted(set(runs)),
        "estates": estates,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--corpora", type=Path, default=None, help="mainframe corpora root (or GITGALAXY_MAINFRAME_CORPORA)"
    )
    ap.add_argument("--write", action="store_true", help=f"rewrite {RECORD.relative_to(REPO)}")
    args = ap.parse_args(argv)
    if args.corpora is not None:
        os.environ["GITGALAXY_MAINFRAME_CORPORA"] = str(args.corpora)  # `derive` reads it here too
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    if args.corpora is not None:
        env["GITGALAXY_MAINFRAME_CORPORA"] = str(args.corpora)
    with tempfile.TemporaryDirectory(prefix="s3-proofs-") as tmp:
        payload = measure(Path(tmp), env)
    for estate, row in payload["estates"].items():
        print(f"{estate}: S3 {len(row['proven_jobs'])} of {len(row['proven_jobs']) + len(row['not_proven'])} S2 jobs: "
              f"{', '.join(row['proven_jobs']) or 'none'}")  # fmt: skip
    if args.write:
        RECORD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {RECORD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
