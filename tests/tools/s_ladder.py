#!/usr/bin/env python3
"""What to work on next on the system ladder: every operating JCL job below S3, with what blocks it, grouped by blocker.

    python tests/tools/s_ladder.py next [--estate NAME] [--json]     # needs the corpora for the S3 reasons
    python tests/tools/s_ladder.py show JCLJOB                       # one job: its rung, its cases, its blocker

Read-only: it reads the committed records (job_class, s1_wired, s2_job_proofs, s3_job_proofs) and proves nothing. A group is
the unit of work: one harness or model change that lifts all of its jobs (the alternate-index comparison lifted CARDFILE,
TRANFILE and XREFFILE together). Each job is in exactly one group, by the first of these that holds:

  not wired (S1)       the generated job has a hole; `s1_wired.py` names it
  unprovable (S2)      a step no oracle can prove, with its issue; listed last, it is not work
  assumed (S2)         the job runs only on a modelled assumption; an IBM statement or a z/OS output would settle it. One the
                       owner allowed credit is counted apart, "+n assumed", never with the proven jobs, at S2 or, when its
                       generated job passes the same test, at S3
  no chain proof (S2)  no job case, or its case is not proven
  S3, no forged run    its case runs a program step with no `forged_job`, or why no Spring run could be derived from it
                       (`equivalence_forged_utility.derive`)
  S3, steps not equal  the generated job ran and these steps earned no credit

S4 is a job's part in an operating cycle, not a next step for every S3 job: `s4_cycle_proofs.py` records it.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import equivalence_forged_utility as utility  # noqa: E402
import job_class  # noqa: E402
import s1_wired  # noqa: E402
import s2_job_proofs  # noqa: E402
import s3_job_proofs  # noqa: E402

UNPROVABLE = "unprovable"


@dataclass
class Job:
    estate: str
    job: str
    rung: str  # the highest rung it holds: S0, S1, S2 or S3
    group: str = ""  # what blocks the next rung; "" at S3
    detail: str = ""
    cases: list[str] = field(default_factory=list)
    assumed: str = (
        ""  # "S2" / "S3": there on an assumption the owner allowed, counted apart from the proven rung (2026-12-23)
    )
    file: str = ""  # its JCL member: a job name can repeat within an estate


def _s3_record() -> dict[str, dict[str, Any]]:
    path = s3_job_proofs.RECORD
    return dict(json.loads(path.read_text(encoding="utf-8")).get("estates") or {}) if path.is_file() else {}


def no_run_reason(name: str) -> tuple[str, str]:
    """(why the case gives no Spring run, which steps): program steps with no `forged_job`, else the deriver's own refusal."""
    case = json.loads((s2_job_proofs.JOB_CASES / f"{name}.json").read_text(encoding="utf-8"))
    steps = case["steps"]
    cases = s2_job_proofs.CASES_DIR
    if programs := [s["case"] for s in steps if "forged_job" not in s and (cases / s["case"] / "case.json").is_file()]:
        return "a program step has no `forged_job`", ", ".join(programs)
    try:
        utility.derive(case, utility.corpus_of(case))
    except (utility.NotDerivable, utility.job_harness.Unsupported) as e:
        return str(e), name
    except OSError:
        return "corpus not fetched, reason not measured", name
    return "derivable: re-measure S3", name


def classify(
    estate: str,
    job: str,
    s1: set[str],
    s2: dict[str, Any],
    s3: dict[str, Any] | None,
    cases: list[dict[str, Any]],
    reason: Callable[[str], tuple[str, str]] = no_run_reason,
) -> Job:
    """One operating job's rung and blocker, from the records of its estate."""
    out = Job(estate, job, "S0", cases=sorted(c["case"] for c in cases))
    if job not in s1:
        out.group = "not wired (S1)"
        out.detail = "s1_wired.py names the hole"
        return out
    out.rung = "S1"
    if job not in (s2.get("proven_jobs") or []):
        if why := (s2.get("unprovable_jobs") or {}).get(job):
            out.group = f"{UNPROVABLE} (S2): {s2_job_proofs.KIND_LABEL[why['kind']]}"
            out.detail = f"{why['program']}, {why['issue']}"
        elif why := (s2.get("assumed_jobs") or {}).get(job):
            out.group = f"assumed (S2): register {why['register']}"
            out.detail = why["issue"]
            if s2_job_proofs.credited_on_assumption(estate, {job: why}):
                out.assumed = "S3" if job in ((s3 or {}).get("assumed_jobs") or {}) else "S2"
                if not_yet := ((s3 or {}).get("assumed_not") or {}).get(job):
                    out.detail += f"; not at S3 (assumed): {not_yet}"
        else:
            out.group = "no chain proof (S2)"
            out.detail = "; ".join(f"{c['case']} {c['verdict']}" for c in cases) or "no job case"
        return out
    out.rung = "S2"
    if s3 is None:
        out.group = "S3 not measured"
    elif job not in (s3.get("proven_jobs") or []):
        why_not = (s3.get("not_proven") or {}).get(job, "not in the S3 record: re-measure S3")
        if why_not == "no forged run of the job":
            # the shortest case is the job alone; a chain that merely passes through the job explains less
            best = min(cases, key=lambda c: (c["steps"], c["case"]), default=None)
            why, out.detail = reason(best["case"]) if best else ("no job case", "")
            out.group = f"S3, no forged run: {why}"
        else:
            out.group, _, out.detail = why_not.partition(": ")
            out.group = f"S3, {out.group}"
    else:
        out.rung = "S3"
    return out


def survey(estate: str | None = None) -> list[Job]:
    classes, s1, s2, s3 = job_class.load(), s1_wired.load(), s2_job_proofs.load_full(), _s3_record()
    if estate and estate not in classes:
        raise SystemExit(f"unknown estate {estate}; the records have {', '.join(sorted(classes))}")
    rows = s2.get("cases") or []
    out = []
    for name, row in sorted(classes.items()):
        if estate and name != estate:
            continue
        for key, job in sorted(row["operating_keys"].items(), key=lambda kv: (kv[1], kv[0])):
            mine = [c for c in rows if c["corpus"] == name and job in c["declared_jobs"]]
            wired = set((s1.get(name) or {}).get("wired_jobs") or [])
            chain = (s2.get("estates") or {}).get(name) or {}
            got = classify(name, job, wired, chain, s3.get(name) if s3 else None, mine)
            got.file = key.rsplit("#", 1)[0]
            out.append(got)
    return out


def groups(jobs: list[Job]) -> list[tuple[str, list[Job]]]:
    """(blocker, its jobs), biggest first; what no work can lift comes last."""
    by: dict[str, list[Job]] = {}
    for j in jobs:
        if j.group:
            by.setdefault(j.group, []).append(j)
    return sorted(by.items(), key=lambda g: (g[0].startswith(UNPROVABLE), -len(g[1]), g[0]))


def render(jobs: list[Job]) -> str:
    out = []
    twice = {k for k, n in Counter((j.estate, j.job) for j in jobs).items() if n > 1}
    for estate in sorted({j.estate for j in jobs}):
        mine = [j for j in jobs if j.estate == estate]
        at = {r: sum(j.rung >= r for j in mine) for r in ("S1", "S2", "S3")}
        extra = {r: sum(j.assumed >= r for j in mine) for r in ("S2", "S3")}  # cumulative, as the proven counts
        said = {r: f"{r} {n}" + (f" (+{extra[r]} assumed)" if extra.get(r) else "") for r, n in at.items()}
        out.append(f"{estate}: {len(mine)} operating jobs; " + ", ".join(said.values()))
    for why, members in groups(jobs):
        out += ["", f"[{len(members)}] {why}"]
        for j in members:
            where = f" [{j.file}]" if (j.estate, j.job) in twice else ""
            out.append(f"    {j.job}{where} ({j.estate}, at {j.rung})" + (f": {j.detail}" if j.detail else ""))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next", help="every operating job below S3, grouped by what blocks it")
    n.add_argument("--estate")
    n.add_argument("--json", action="store_true")
    w = sub.add_parser("show", help="one JCL job")
    w.add_argument("job")
    args = ap.parse_args(argv)
    if args.cmd == "show":
        found = [j for j in survey() if j.job == args.job]
        if not found:
            raise SystemExit(f"{args.job} is not an operating job of a recorded estate")
        for j in found:
            also = f", {j.assumed} (assumed)" if j.assumed else ""
            print(f"{j.job} ({j.estate}, {j.file}): {j.rung}{also}" + (f"\n  blocked by: {j.group}" if j.group else ""))
            print("\n".join([f"  {j.detail}"] * bool(j.detail) + [f"  case: {c}" for c in j.cases]))
        return 0
    jobs = survey(args.estate)
    print(json.dumps([asdict(j) for j in jobs], indent=1) if args.json else render(jobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
