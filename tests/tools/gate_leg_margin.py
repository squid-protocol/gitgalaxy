#!/usr/bin/env python3
"""#8701: how close each Full Suite Gate leg's "Full Suite" step finishes to its step cap, over main's runs.

    python tests/tools/gate_leg_margin.py [--runs 5] [--min-margin 3] [--os windows]

The gate's caps are planner-written (`${{ matrix.timeout }}`), so ci_cap_headroom skips them. This reads the leg name
`full-suite-matrix (os, py, part, splits[, even], timeout, step_timeout)` of the latest completed Gate runs on main (nightly
`schedule` and post-merge `workflow_dispatch`: most runs of main are dispatches, #10235), takes
the wall minutes of the step named `Full Suite ...` (the job wall when that step is missing), and reports, per leg
(os, python, part), the worst wall against its step cap. Exit 1 when any leg is within `--min-margin` minutes of its
cap (a leg cut at its cap has a negative margin) or when fewer than `--runs` of those runs had a measured leg (a leg that never ran its tests to the end is not one): the
check is unconfirmed until main has run.

The planner floors each cap at the measured worst wall plus the margin, so the run that sets a new worst is often within
the margin of the cap it ran under although the next plan already raises it. `--replan` (the daily report) judges a
passed step against that next cap (#10204), and skips a step run under a part count the planner has since raised
(a cut at 3 parts once the leg has 3+ measured runs at 4, #10333), and a cut step that a newer run of the same leg
(os, python, part, part count) passed under a higher step cap (#10565). Still tight: any other cut step, a wall the cap
ceiling cannot cover, and a leg the planner has no floor for (too few runs at that part count and no table entry).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import ci_rerun_stats  # noqa: E402

WORKFLOW = "full-suite-gate.yml"
LEG = re.compile(r"^full-suite-matrix \((?P<args>[^)]*)\)$")
STEP_PREFIX = "Full Suite ("
CUT_SLACK_S = 60  # a step ending this close to its cap was cut by it
MAIN_EVENTS = ("schedule", "workflow_dispatch")  # the nightly and post_merge_dispatch.py's runs of main


def parse_leg(name: str) -> dict | None:
    """The leg of a job name, or None for another job: os, python, part, splits, timeout, step_timeout (minutes)."""
    m = LEG.match(name)
    if not m:
        return None
    parts = [p.strip() for p in m.group("args").split(",")]
    if len(parts) < 6 or not all(p.isdigit() for p in parts[2:4] + parts[-2:]):
        return None
    return {
        "os": parts[0],
        "python": parts[1],
        "part": int(parts[2]),
        "splits": int(parts[3]),
        "timeout": int(parts[-2]),
        "step_timeout": int(parts[-1]),
    }


def full_suite_step(job: dict) -> dict | None:
    for step in job.get("steps") or []:
        if str(step.get("name", "")).startswith(STEP_PREFIX):
            return step
    return None


def is_measured(job: dict, leg: dict) -> bool:
    """True when the leg's `Full Suite` step ran its tests to the end or was cut at its cap.

    A leg that never reached the step, or whose step failed early (an install or import error, a cancelled run) has a
    short wall that says nothing about margin, so it is not an observation (#8701).
    """
    step = full_suite_step(job)
    if step is None or step.get("conclusion") == "skipped":
        return False
    if step.get("conclusion") == "success":
        return True
    return ci_rerun_stats._secs(step) >= leg["step_timeout"] * 60 - CUT_SLACK_S


def step_minutes(job: dict) -> float:
    """Wall minutes of the job's `Full Suite (...)` step, else of the whole job."""
    for step in job.get("steps") or []:
        if str(step.get("name", "")).startswith(STEP_PREFIX):
            return ci_rerun_stats._secs(step) / 60
    return ci_rerun_stats._secs(job) / 60


def replanned_cap(leg: dict, history: dict[tuple[str, str, int], list[float]]) -> int:
    """The step cap the planner's next run writes at least for `leg` given `history`, never below the recorded one."""
    import suite_shard_plan as ssp  # lazy: it imports this module

    floor = ssp.step_floor(leg["os"], leg["python"], leg["splits"], history)
    return max(leg["step_timeout"], min(floor, ssp.GATE_TIMEOUT_CEILING - ssp.STEP_MARGIN_MIN))


def _superseded(leg: dict, history: dict[tuple[str, str, int], list[float]]) -> bool:
    """True when the planner has since moved this leg to more parts (HISTORY_MIN_OBS or more walls at a larger count).

    A step run (or cut) under the older, smaller plan says nothing about the cap the current plan writes (#10333)."""
    import suite_shard_plan as ssp  # lazy: it imports this module

    return any(
        (o, p) == (leg["os"], leg["python"]) and parts > leg["splits"] and len(walls) >= ssp.HISTORY_MIN_OBS
        for (o, p, parts), walls in history.items()
    )


def _split_pending(leg: dict, history: dict[tuple[str, str, int], list[float]]) -> bool:
    """True when the next plan gives this leg one more part: measured over SPLIT_ABOVE_MIN at its part count, below the
    part maximum. The planner rebalances such a leg instead of raising its cap, so its wall at the old count is not a
    cap problem (#10961); a leg already at the maximum has nowhere to go and is judged as before."""
    import suite_shard_plan as ssp  # lazy: it imports this module

    return (
        leg["splits"] < ssp.GATE_MAX_PARTS
        and ssp.split_wall(leg["os"], leg["python"], leg["splits"], history) > ssp.SPLIT_ABOVE_MIN
    )


def margins(
    jobs_by_run: list[list[dict]], os_prefix: str = "", replan: bool = False
) -> dict[tuple, tuple[int, float, int]]:
    """(os, python, part) -> (step cap, wall minutes of the tightest run, runs seen) over the runs' completed jobs.

    `jobs_by_run` is newest first (`main_jobs`). `replan`: a step that passed is judged against `replanned_cap` (the
    next plan's cap, from these runs' walls) instead of the cap it ran under; a step that was cut keeps its recorded
    cap, and is left out when a newer run passed the same leg and part count under a higher cap (#10565)."""
    history: dict[tuple[str, str, int], list[float]] = {}
    if replan:
        import suite_shard_plan as ssp  # lazy: it imports this module

        history = ssp.leg_walls(jobs_by_run)
    rows: dict[tuple, tuple[int, float, int]] = {}
    raised: dict[tuple[str, str, int, int], int] = {}  # highest step cap a newer run passed this leg under
    for jobs in jobs_by_run:
        passes: list[tuple[tuple[str, str, int, int], int]] = []  # this run's: they answer older runs only
        for job in jobs:
            leg = parse_leg(job.get("name", ""))
            if not leg or not leg["os"].startswith(os_prefix) or not job.get("completed_at"):
                continue
            if job.get("conclusion") == "skipped" or not is_measured(job, leg):
                continue
            if replan and _superseded(leg, history):
                continue
            key = (leg["os"], leg["python"], leg["part"])
            cap, wall, seen = rows.get(key, (leg["step_timeout"], 0.0, 0))
            passed = full_suite_step(job).get("conclusion") == "success"
            if replan and passed and _split_pending(leg, history):
                continue  # a cut step stays judged on its cap: it is the evidence the split is needed
            plan_key = (*key, leg["splits"])
            if passed:
                passes.append((plan_key, leg["step_timeout"]))
            elif replan and raised.get(plan_key, 0) > leg["step_timeout"]:
                continue
            this = (replanned_cap(leg, history) if replan and passed else leg["step_timeout"], step_minutes(job))
            # the tightest observation, each judged against its own cap (the plan moves between runs)
            if seen == 0 or this[0] - this[1] < cap - wall:
                cap, wall = this
            rows[key] = (cap, wall, seen + 1)
        for plan_key, step_cap in passes:
            raised[plan_key] = max(raised.get(plan_key, 0), step_cap)
    return rows


def measured_runs(jobs_by_run: list[list[dict]], os_prefix: str = "") -> int:
    """Runs with at least one measured leg: only those count toward the required runs of main."""
    n = 0
    for jobs in jobs_by_run:
        for job in jobs:
            leg = parse_leg(job.get("name", ""))
            if leg and leg["os"].startswith(os_prefix) and job.get("completed_at") and is_measured(job, leg):
                n += 1
                break
    return n


def tight(rows: dict[tuple, tuple[int, float, int]], min_margin: float) -> list[tuple]:
    """Legs whose cap is under `min_margin` minutes over the worst wall (compared against the bound, not a ratio)."""
    return sorted(k for k, (cap, wall, _n) in rows.items() if cap < wall + min_margin)


def run_jobs(run_id: int) -> list[dict]:
    """Every job of every attempt of a run, once each: a rerun must not hide the leg an earlier attempt cut (#10235).
    A later attempt lists the jobs it did not rerun again, with the same name and start."""
    jobs = ci_rerun_stats._gh(f"repos/{ci_rerun_stats.REPO}/actions/runs/{run_id}/jobs?filter=all&per_page=100")["jobs"]
    return list({(j.get("name"), j.get("started_at")): j for j in jobs}.values())


def main_jobs(n_runs: int, since: str = "") -> list[list[dict]]:
    """The jobs of each of the latest `n_runs` completed Gate runs of main (MAIN_EVENTS), newest first (#10235)."""
    page = ci_rerun_stats._gh(
        f"repos/{ci_rerun_stats.REPO}/actions/workflows/{WORKFLOW}/runs?branch=main&status=completed&per_page=100"
        + (f"&created=%3E{since}" if since else "")
    )["workflow_runs"]
    runs = [r for r in page if r.get("event") in MAIN_EVENTS]
    return [run_jobs(r["id"]) for r in runs[:n_runs]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=int, default=5, help="runs of main required and sampled")
    ap.add_argument("--min-margin", type=float, default=3.0, help="minutes a leg must finish under its step cap")
    ap.add_argument("--os", default="windows", help="leg os prefix to check ('' for every leg)")
    ap.add_argument(
        "--since",
        default="",
        help="YYYY-MM-DD: only runs created after it (e.g. 2026-11-22, the day #8975 raised the caps)",
    )
    ap.add_argument(
        "--replan",
        action="store_true",
        help="judge a passed step against the cap the planner's next run writes, not the one it ran under (#10204)",
    )
    args = ap.parse_args(argv)
    by_run = main_jobs(args.runs, args.since)
    rows = margins(by_run, args.os, args.replan)
    flagged = set(tight(rows, args.min_margin))
    label = "next step cap" if args.replan else "step cap"
    for key, (cap, wall, seen) in sorted(rows.items()):
        mark = "  TIGHT" if key in flagged else ""
        print(
            f"{key[0]} {key[1]} part {key[2]}: {label} {cap} min, tightest {wall:.1f} min, margin {cap - wall:.1f} min, {seen} runs{mark}"
        )
    used = measured_runs(by_run, args.os)
    short = used < args.runs
    if short:
        print(f"UNCONFIRMED: {used} of {args.runs} main runs measured ({len(by_run)} sampled)")
    return 1 if flagged or short or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
