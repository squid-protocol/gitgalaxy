#!/usr/bin/env python3
"""Shard counts and job timeouts from measured durations (#5919, generalizing #5882), for the `plan` job of a sharded
workflow. Stdlib only: a plan job runs before anything is installed.

    shards   the fewest shards (1..cap) whose slowest shard, `setup_s` + its work over `jobs` parallel proofs (never
             less than its longest case: one case is not split across jobs), fits the target job length x `headroom`
             (run-to-run noise: a plan that just fits the target misses it in most runs, #5882); the cap when none does. A fixed setup cost (Db2's start) is paid per shard, so it is
             part of the model: more shards are not free.
    timeout  the slowest planned shard x a margin, rounded up to whole minutes, between a floor and a ceiling: emitted by
             the plan, never typed into the YAML.
    cap      the workflow's share of the 40-job pool (set when it was 20); `pool_cap` halves it while PR jobs queue (as the ground-truth layout does).

A case with no measured seconds takes the median of the measured ones (it only unbalances the shards). When more than
MAX_UNMEASURED of the cases have none the plan WARNS (a `::warning::` on stderr: the durations are going stale); when more
than FAIL_UNMEASURED have none it fails loudly (`PlanError`): the durations cache is not being fed. 2026-11-23: the
committed file had fallen to ~25% unmeasured (the nightly feeds a CI cache, never the file), so PRs that added three
cases failed four planner tests at the old single 25% cliff although every unmeasured case already had an estimate.
"""

from __future__ import annotations

import json
import math
import statistics
import subprocess
import sys
from collections.abc import Iterable, Mapping
from datetime import datetime

MARGIN = 1.5  # timeout = the slowest planned shard x this
MAX_UNMEASURED = 0.25  # fraction of the cases that may lack a measurement before the plan warns ...
FAIL_UNMEASURED = 0.5  # ... and before it fails: past this the durations are not being fed at all
GRACE_CASES = 2  # ... and this many always may (a PR adding a couple of cases is no failure)
HEADROOM = 0.8  # the share of a target a noise-sensitive plan (the Db2 shards) aims at: case seconds move 30-50% run to run (#5882)
BUSY_ABOVE = 16  # queued PR jobs, about 0.4 of the 40-job pool (8 when it was 20). Every planner reads this one


class PlanError(RuntimeError):
    """The plan cannot be sized from what was measured."""


def weights(cases: Iterable[str], durations: Mapping[str, float]) -> tuple[dict[str, float], list[str]]:
    """({case: planned seconds}, the cases with no measurement). Unmeasured cases take the measured median; with none
    measured at all every case weighs 1 (an even split by count)."""
    names = sorted(set(cases))
    known = sorted(float(durations[c]) for c in names if c in durations)
    fill = statistics.median(known) if known else 1.0
    return {c: float(durations.get(c, fill)) for c in names}, [c for c in names if c not in durations]


def check_measured(unmeasured: list[str], total: int, what: str = "case") -> None:
    """Warn when many of the `total` cases have no measured seconds (past the grace allowance); fail the plan when most do."""
    if len(unmeasured) > GRACE_CASES and len(unmeasured) > MAX_UNMEASURED * total:
        shown = ", ".join(unmeasured[:8]) + (" ..." if len(unmeasured) > 8 else "")
        msg = f"{len(unmeasured)} of {total} {what}s have no measured duration ({shown})"
        if len(unmeasured) > FAIL_UNMEASURED * total:
            raise PlanError(
                f"{msg}: the durations cache is not being fed; run the nightly sweep or update the durations file"
            )
        print(
            f"::warning::{msg}: they plan at the measured median; refresh tests/equivalence/det_sweep_durations.json",
            file=sys.stderr,
        )


def _shard_loads(weight: Mapping[str, float], n: int) -> list[tuple[float, float]]:
    """(work, longest case) of each of `n` shards, longest case first into the lightest shard (what the sweep does)."""
    loads = [0.0] * max(1, n)
    longest = [0.0] * max(1, n)
    for w in sorted(weight.values(), reverse=True):
        k = loads.index(min(loads))
        loads[k] += w
        longest[k] = max(longest[k], w)
    return list(zip(loads, longest, strict=True))


def slowest_shard(weight: Mapping[str, float], n: int) -> float:
    """Seconds of work in the slowest of `n` shards, longest case first into the lightest shard (what the sweep does)."""
    return max(w for w, _ in _shard_loads(weight, n))


def shard_seconds(weight: Mapping[str, float], n: int, setup_s: float, jobs: int) -> float:
    """Planned start-to-end seconds of the slowest of `n` shards: `setup_s` + its work over `jobs` parallel proofs, but
    no less than its longest case (a long pole bounds the pool however many jobs it has)."""
    return setup_s + max(max(w / max(1, jobs), c) for w, c in _shard_loads(weight, n))


def shards_for(weight: Mapping[str, float], setup_s: float, jobs: int, target_s: float, cap: int,
               headroom: float = 1.0) -> int:  # fmt: skip
    """The fewest shards in 1..cap whose slowest takes <= `target_s` x `headroom`; `cap` when none does."""
    cap = max(1, cap)
    if not weight:
        return 0
    for n in range(1, min(cap, len(weight)) + 1):
        if shard_seconds(weight, n, setup_s, jobs) <= target_s * headroom:
            return n
    return min(cap, len(weight))


def timeout_minutes(weight: Mapping[str, float], n: int, setup_s: float, jobs: int, floor: int, ceiling: int,
                    margin: float = MARGIN) -> int:  # fmt: skip
    """The job timeout for `n` shards of `weight`: the slowest shard's planned seconds x `margin`, whole minutes."""
    planned = shard_seconds(weight, n, setup_s, jobs) if weight else setup_s
    return int(max(floor, min(ceiling, math.ceil(planned * margin / 60))))


def pool_cap(cap: int, waiting: int | None, busy_above: int = BUSY_ABOVE) -> int:
    """The workflow's shard cap: halved (at least 1) while more than `busy_above` PR jobs wait; unreadable = calm."""
    if waiting is not None and waiting > busy_above:
        return max(1, cap // 2)
    return cap


HISTORY_HEADROOM = 1.3
HISTORY_MIN_MARGIN = 4  # minutes over worst measured wall
HISTORY_MIN_OBS = 3


def measured_timeout_minutes(
    base: int,
    walls: Iterable[float],
    *,
    floor: int,
    ceiling: int,
    headroom: float = HISTORY_HEADROOM,
    min_margin: int = HISTORY_MIN_MARGIN,
    min_obs: int = HISTORY_MIN_OBS,
) -> int:
    """Raise a static planned timeout `base` (minutes) using recent measured job walls (minutes).

    Never lowers below `base` or `floor`, never exceeds `ceiling`, and is a no-op with fewer than `min_obs`
    observations so sparse or unavailable history falls back cleanly to the static plan (#10425).
    """
    obs = [float(w) for w in walls if w > 0]
    if len(obs) < min_obs:
        return int(max(floor, min(ceiling, base)))
    worst = max(obs)
    raised = max(base, floor, math.ceil(worst * headroom), math.ceil(worst + min_margin))
    return int(min(ceiling, raised))


def _wall_minutes(job: Mapping[str, object]) -> float:
    start, end = job.get("started_at"), job.get("completed_at")
    if not isinstance(start, str) or not isinstance(end, str) or not start or not end:
        return 0.0
    try:
        t0 = datetime.fromisoformat(start.replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return max(0.0, (t1 - t0).total_seconds() / 60.0)
    except ValueError:
        return 0.0


def recent_job_walls(
    workflow: str,
    job_prefix: str,
    runs: int = 10,
    repo: str = "squid-protocol/gitgalaxy",
) -> list[float]:
    """Measured wall minutes of matching jobs (`success` or `timed_out`) across the latest `runs` completed runs.

    Returns [] (with a note on stderr) when GitHub history cannot be read, so a plan job never fails on API noise.
    """
    if runs <= 0:
        return []
    try:
        raw = subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/{repo}/actions/workflows/{workflow}/runs?status=completed&per_page={runs}",
            ],
            text=True,
        )
        run_ids = [r["id"] for r in json.loads(raw).get("workflow_runs", [])[:runs] if r.get("id")]
        walls: list[float] = []
        for rid in run_ids:
            jraw = subprocess.check_output(
                ["gh", "api", f"repos/{repo}/actions/runs/{rid}/jobs?per_page=100"],
                text=True,
            )
            for job in json.loads(jraw).get("jobs", []):
                name = str(job.get("name", ""))
                if not name.startswith(job_prefix):
                    continue
                if job.get("conclusion") not in ("success", "timed_out"):
                    continue
                mins = _wall_minutes(job)
                if mins > 0:
                    walls.append(mins)
        return walls
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
        print(f"history ({workflow}): unavailable ({type(e).__name__}); using static timeout", file=sys.stderr)
        return []
