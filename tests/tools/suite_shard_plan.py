#!/usr/bin/env python3
"""Parts and job timeouts for the Smoke full-suite parts (#5133) and the Full Suite Gate legs (#5156), from the measured
per-test seconds in `.test_durations` through ci_shard_plan (#5919 slice 3). Stdlib only: a plan job runs before
anything is installed.

    --smoke        emits `matrix` ({"group": [1..N]}), `splits` (N) and `timeout` (minutes of a part job)
    --gate         emits `matrix` (the leg `include` list: os, python-version, part, splits, [even], timeout,
                   step_timeout) for the Full Suite Gate
    --e2e          emits `matrix` ({"group": [1..N]}), `splits` (N) and `timeout` for the Equivalence E2E shards, from
                   tests/equivalence_e2e_durations.json (#5919)

The workflow's plan job calls this module, so adding tests moves the plan, not the YAML. The committed durations are
Linux CI seconds: a Windows or macOS leg multiplies them by its SPEED. The model constants were calibrated so the
durations reproduce the proven part counts (Smoke 3; Gate ubuntu 2, macOS 2, Windows 3.11 3 and
3.12 2); a durations refresh moves the plan (#6146's halved ground-truth seconds plan Smoke 2).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_shard_plan as sp

REPO_ROOT = Path(__file__).resolve().parents[2]
DURATIONS = REPO_ROOT / ".test_durations"

# Smoke: a part installs (SMOKE_SETUP_S), then runs its tests with pytest -n auto (about JOBS at once on a 4-core runner).
SMOKE_SETUP_S = 300
JOBS = 3
SMOKE_TARGET_S = 13 * 60
SMOKE_MAX_PARTS = 6  # this workflow's share of the 20-job pool
SMOKE_TIMEOUT_FLOOR, SMOKE_TIMEOUT_CEILING = 25, 30  # minutes

# Equivalence E2E: a shard installs, loads the GnuCOBOL image and warms Maven (E2E_SETUP_S), then runs pytest -n 4 (one proof per vCPU).
E2E_DURATIONS = REPO_ROOT / "tests" / "equivalence_e2e_durations.json"
E2E_SETUP_S = 180
E2E_JOBS = 4
E2E_TARGET_S = 12 * 60
E2E_MAX_SHARDS = 4  # this workflow's share of the 20-job pool
E2E_TIMEOUT_FLOOR, E2E_TIMEOUT_CEILING = 30, 45  # minutes

# Gate: every leg is (os, python, SPEED over the Linux seconds). A leg's parts share GATE_MAX_PARTS of the pool each.
GATE_SETUP_S = 480  # recalibrated #5919: Windows and macOS installs take ~8 min; 240 s planned one Ubuntu part and caps below the measured legs
GATE_TARGET_S = 20 * 60
GATE_MAX_PARTS = (
    6  # #10961: windows 3.11 ran 4 parts at 17-31 min against the 32 min ceiling; a slow leg splits further.
    # #11392: at 5 parts windows 3.11 parts 4-5 and 3.12 part 4 measured 29.4-29.9 min (margin 2.1-2.6 min), no part left
)
# #12141: windows 3.11 parts 3 and 6 of 6 walled 29.1 / 29.4 min against the 32 min step cap a 35 ceiling allowed (margin
# 2.9 / 2.6), no part left. A cap holds no runner slot, so the ceiling moved to 40 rather than adding a seventh part.
GATE_TIMEOUT_FLOOR, GATE_TIMEOUT_CEILING = 20, 40
STEP_MARGIN_MIN = 3  # step_timeout = leg timeout - 3 (#5764): expressions have no arithmetic
# #8701: windows 3.12 planned at speed 1.3 got 2 parts (18 min planned) but part 1 measured 25 min; it now plans at 1.6 like 3.11 (3 parts).
# #8701: the cap is already raised: SLOWEST_SEEN_MIN 25 x SEEN_HEADROOM gives windows 3.12 timeout 33 / step 30, 3+ min over
# the 25:06 that failed. Lower that 25 only after 5 scheduled runs on the 3-part plan are measured (it was seen on 2 parts).
# #8572: windows 3.12 part 1 ran 25 min on 2026-11-19 (all tests passed, the 25-min step cap killed it); 3.11 reached 21.
# #5764: the slowest minutes seen per (os, python) part on the Gate's runs of 2026-10-14..20 (windows 3.11 was 25 min as 2
# parts; as 3 parts it is an estimate: re-measure). A leg's cap keeps SEEN_HEADROOM over it whatever the durations say: a
# cache on another basis than the committed file (2026-10-26: the wall-calibrated nightly planned every leg at the floor)
# must not plan a cap below a time a leg has actually taken.
SLOWEST_SEEN_MIN = {
    ("windows-latest", "3.11"): 21,
    ("windows-latest", "3.12"): 25,
    ("macos-latest", "3.11"): 16,
    ("macos-latest", "3.12"): 17,
}
SEEN_HEADROOM = 1.3
# #9660: the step cap is the leg cap - STEP_MARGIN_MIN, so worst x 1.3 alone leaves 0.3 x worst - 3 min: under the 3 min
# gate_leg_margin demands for any leg whose worst wall is under 20 min (ubuntu 3.11 part 2: 18.1 min, cap 21, margin 2.9).
# The step cap itself is floored at worst + GATE_MIN_MARGIN_MIN + GATE_MARGIN_SLACK_MIN.
GATE_MIN_MARGIN_MIN = 3  # gate_leg_margin's --min-margin default (a test pins them equal)
GATE_MARGIN_SLACK_MIN = 1
# 2026-11-23 (#8701): SLOWEST_SEEN_MIN above is a hand-typed table that a person re-typed after every red night (#8944,
# #8975: bump, fail, bump). It is now only the cold-start default. The plan reads the real wall minutes of each
# (os, python, parts) leg over the latest HISTORY_RUNS Gate runs of main: with HISTORY_MIN_OBS or more observations the
# MEASURED worst wall x SEEN_HEADROOM is the cap's floor, and a leg measured slower than SPLIT_ABOVE_MIN at n parts is
# planned with one more part (up to the pool cap), so a slow leg is rebalanced before its cap is raised past the ceiling.
# A cut leg counts at its cap (gate_leg_margin.is_measured), so a leg that was killed raises its own next cap. History
# that cannot be read never fails the plan: the table is used.
# #10235: the runs are the nightly AND the post-merge dispatches (about 10 a day; windows 3.12 part 3 of 3 was cut at
# 24 min while the plan read nightlies only). 20 runs is about two days. A part count with too few observations of its
# own (a busy queue halves the parts; a leg just rebalanced) is judged from the walls measured at MORE parts, scaled up
# (`split_wall`), and a split that measured walls ask for is bounded by GATE_MAX_PARTS, not the busy cap.
# #10552: that leg's CAP is also never sized below the walls measured at fewer parts (`worst_wall`).
# #12045: nor below the scaled walls measured at more parts: ubuntu went back from 6 parts to 5, the 6-part walls said
# 21 min (under SPLIT_ABOVE_MIN, so no split) and sized nothing, and the 20/17 cap cut a part.
HISTORY_RUNS = 20
HISTORY_MIN_OBS = 3
SPLIT_ABOVE_MIN = GATE_TARGET_S / 60 * 1.15
LEGS = (
    ("ubuntu-latest", "3.11", 1.0), ("ubuntu-latest", "3.12", 1.0),
    ("windows-latest", "3.11", 1.6), ("windows-latest", "3.12", 1.6),
    ("macos-latest", "3.11", 1.3), ("macos-latest", "3.12", 1.3),
)  # fmt: skip


def leg_walls(jobs_by_run: list[list[dict]]) -> dict[tuple[str, str, int], list[float]]:
    """(os, python, parts) -> the wall minutes of every measured `Full Suite` step of that leg in the runs' jobs."""
    import gate_leg_margin as glm  # only the plan job with history needs it, and its sparse checkout

    out: dict[tuple[str, str, int], list[float]] = {}
    for jobs in jobs_by_run:
        for job in jobs:
            leg = glm.parse_leg(job.get("name", ""))
            if (
                not leg
                or not job.get("completed_at")
                or job.get("conclusion") == "skipped"
                or not glm.is_measured(job, leg)
            ):
                continue
            out.setdefault((leg["os"], leg["python"], leg["splits"]), []).append(glm.step_minutes(job))
    return out


# full-suite-gate.yml drops ubuntu-latest 3.12 from nightly/post-merge main runs (#5953),
# so its history bucket is empty; fall back to ubuntu-latest 3.11 on the same OS (#10425).
HISTORY_FALLBACK_PY: dict[tuple[str, str], str] = {
    ("ubuntu-latest", "3.12"): "3.11",
}


def _seen_walls(
    os_name: str, py: str, splits: int, history: dict[tuple[str, str, int], list[float]] | None
) -> list[float]:
    """Measured walls for `(os_name, py, splits)`, using `HISTORY_FALLBACK_PY` for legs omitted from main runs."""
    hist = history or {}
    exact = hist.get((os_name, py, splits), [])
    if len(exact) >= HISTORY_MIN_OBS:
        return exact
    fb_py = HISTORY_FALLBACK_PY.get((os_name, py))
    if fb_py is not None:
        fb = hist.get((os_name, fb_py, splits), [])
        if len(fb) >= HISTORY_MIN_OBS:
            return fb
    return exact


def worst_wall(os_name: str, py: str, splits: int, history: dict[tuple[str, str, int], list[float]] | None) -> float:
    """The worst wall (minutes) that sizes the cap of a leg at `splits` parts; 0 when there is nothing to go on.

    HISTORY_MIN_OBS or more walls at `splits` (or a sibling Python on the same OS) speak for themselves. Otherwise it
    is the slowest of SLOWEST_SEEN_MIN, the walls measured at FEWER parts (the sibling's when the leg has none) and the
    walls measured at MORE parts scaled to `splits` (`split_wall`): a part count with no walls of its own, newly chosen
    or gone back to, must not get a cap the other counts' walls say is too short (#10552, #12045)."""
    seen = _seen_walls(os_name, py, splits, history)
    if len(seen) >= HISTORY_MIN_OBS:
        return max(seen)
    fewer = 0.0
    for version in (py, HISTORY_FALLBACK_PY.get((os_name, py))):
        fewer = max(
            (
                max(walls)
                for (o, p, parts), walls in (history or {}).items()
                if (o, p) == (os_name, version) and parts < splits and len(walls) >= HISTORY_MIN_OBS
            ),
            default=0.0,
        )
        if fewer:
            break
    more = split_wall(os_name, py, splits, history)  # here: what the walls at more parts imply (#12045)
    return max(fewer, more, SLOWEST_SEEN_MIN.get((os_name, py), 0))


def step_floor(os_name: str, py: str, splits: int, history: dict[tuple[str, str, int], list[float]] | None) -> int:
    """The lowest step cap (minutes) the planner writes for a leg at `splits` parts; 0 when it has nothing to go on.

    Built on `worst_wall`. gate_leg_margin's `--replan` asks this too, so the report and the plan cannot disagree
    (#10204, #10425)."""
    worst = worst_wall(os_name, py, splits, history)
    return math.ceil(worst + GATE_MIN_MARGIN_MIN + GATE_MARGIN_SLACK_MIN) if worst else 0


def split_wall(os_name: str, py: str, splits: int, history: dict[tuple[str, str, int], list[float]] | None) -> float:
    """The measured worst wall (minutes) that says whether `splits` parts are too few; 0 with nothing measured.

    HISTORY_MIN_OBS or more observations at `splits` (or a sibling Python on the same OS) speak for themselves.
    Otherwise the walls measured at more parts imply `worst x parts / splits` (#10235). SLOWEST_SEEN_MIN is never
    read here: the table splits nothing."""
    seen = _seen_walls(os_name, py, splits, history)
    if len(seen) >= HISTORY_MIN_OBS:
        return max(seen)
    implied = (
        max(walls) * parts / splits
        for (o, p, parts), walls in (history or {}).items()
        if (o, p) == (os_name, py) and parts > splits and len(walls) >= HISTORY_MIN_OBS
    )
    exact_implied = max(implied, default=0.0)
    if exact_implied > 0.0:
        return exact_implied
    fb_py = HISTORY_FALLBACK_PY.get((os_name, py))
    if fb_py is None:
        return 0.0
    fb_implied = (
        max(walls) * parts / splits
        for (o, p, parts), walls in (history or {}).items()
        if (o, p) == (os_name, fb_py) and parts > splits and len(walls) >= HISTORY_MIN_OBS
    )
    return max(fb_implied, default=0.0)


def load_history(runs: int = HISTORY_RUNS) -> dict[tuple[str, str, int], list[float]]:
    """Measured leg walls over the latest Gate runs of main; {} (and a note on stderr) when they cannot be read."""
    try:
        import gate_leg_margin as glm

        return leg_walls(glm.main_jobs(runs))
    except (ImportError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
        print(f"history: unavailable ({type(e).__name__}); leg caps use the committed table", file=sys.stderr)
        return {}


def load_durations(path: Path | None = None) -> dict[str, float]:
    """{test id: seconds}; an unreadable or empty file is a PlanError (the durations cache is not being fed)."""
    path = Path(path) if path else DURATIONS
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise sp.PlanError(f"cannot read the durations file {path}: {e}") from e
    if not data:
        raise sp.PlanError(f"the durations file {path} is empty: the durations cache is not being fed")
    return {k: float(v) for k, v in data.items()}


def smoke_plan(durations: dict[str, float], waiting: int | None = None) -> dict:
    """{"matrix": {"group": [1..N]}, "splits": N, "timeout": minutes} for the Smoke full-suite parts."""
    cap = sp.pool_cap(SMOKE_MAX_PARTS, waiting)
    n = max(1, sp.shards_for(durations, SMOKE_SETUP_S, JOBS, SMOKE_TARGET_S, cap))
    t = sp.timeout_minutes(durations, n, SMOKE_SETUP_S, JOBS, SMOKE_TIMEOUT_FLOOR, SMOKE_TIMEOUT_CEILING)
    return {"matrix": {"group": list(range(1, n + 1))}, "splits": n, "timeout": t}


def select_durations(durations: dict[str, float], paths: list[str]) -> dict[str, float]:
    """The durations of the tests a `select` run's `paths` (test files or directories) name (#11754). A selected path the
    durations do not list (a new test file, a stale durations file) weighs what the average listed file does: weighing
    nothing would plan one part for any number of them."""
    out: dict[str, float] = {}
    seen: set[str] = set()
    for test, seconds in durations.items():
        file = test.split("::")[0]
        hit = [p for p in paths if file == p or file.startswith(p.rstrip("/") + "/")]
        if hit:
            out[test] = seconds
            seen.update(hit)
    files = {t.split("::")[0] for t in durations}
    per_file = sum(durations.values()) / len(files) if files else 0.0
    out.update({p: per_file for p in paths if p not in seen})
    return out


def e2e_plan(durations: dict[str, float], waiting: int | None = None, walls: list[float] | None = None) -> dict:
    """{"matrix": {"group": [1..N]}, "splits": N, "timeout": minutes} for the Equivalence E2E shards."""
    cap = sp.pool_cap(E2E_MAX_SHARDS, waiting)
    n = max(1, sp.shards_for(durations, E2E_SETUP_S, E2E_JOBS, E2E_TARGET_S, cap))
    t = sp.timeout_minutes(durations, n, E2E_SETUP_S, E2E_JOBS, E2E_TIMEOUT_FLOOR, E2E_TIMEOUT_CEILING)
    if walls:
        t = sp.measured_timeout_minutes(t, walls, floor=E2E_TIMEOUT_FLOOR, ceiling=E2E_TIMEOUT_CEILING)
    return {"matrix": {"group": list(range(1, n + 1))}, "splits": n, "timeout": t}


def gate_plan(
    durations: dict[str, float],
    waiting: int | None = None,
    history: dict[tuple[str, str, int], list[float]] | None = None,
) -> dict:
    """{"matrix": [leg, ...]}: every leg of every part, the shape the Gate's `include` has today. A Windows leg runs
    `even` (the Linux seconds mislead there, #4906), so its tests weigh the same."""
    cap = sp.pool_cap(GATE_MAX_PARTS, waiting)
    mean = sum(durations.values()) / len(durations) if durations else 0.0
    legs: list[dict] = []
    for os_name, py, speed in LEGS:
        even = os_name.startswith("windows")
        weight = {k: (mean if even else v) * speed for k, v in durations.items()}
        n = max(1, sp.shards_for(weight, GATE_SETUP_S, JOBS, GATE_TARGET_S, cap))
        while n < GATE_MAX_PARTS and split_wall(os_name, py, n, history) > SPLIT_ABOVE_MIN:
            n += 1  # measured too slow at n parts: one more part, not a longer cap
        t = sp.timeout_minutes(weight, n, GATE_SETUP_S, JOBS, GATE_TIMEOUT_FLOOR, GATE_TIMEOUT_CEILING)
        worst = worst_wall(os_name, py, n, history)
        floor = step_floor(os_name, py, n, history)
        margin_floor = floor + STEP_MARGIN_MIN if floor else 0
        t = min(GATE_TIMEOUT_CEILING, max(t, math.ceil(worst * SEEN_HEADROOM), margin_floor))
        for part in range(1, n + 1):
            leg = {"os": os_name, "python-version": py, "part": part, "splits": n}
            if even:
                leg["even"] = True
            legs.append({**leg, "timeout": t, "step_timeout": t - STEP_MARGIN_MIN})
    return {"matrix": legs}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--smoke", action="store_true", help="the Smoke full-suite parts")
    what.add_argument("--gate", action="store_true", help="the Full Suite Gate legs")
    what.add_argument("--e2e", action="store_true", help="the Equivalence E2E shards")
    ap.add_argument(
        "--select", help="--smoke: size the parts for these space-separated test paths only (a `select` run)"
    )
    ap.add_argument("--durations", type=Path, help="the durations file (default: .test_durations)")
    ap.add_argument("--waiting", type=int, help="queued PR jobs (halves the part cap past ci_shard_plan.BUSY_ABOVE)")
    ap.add_argument(
        "--history-runs",
        type=int,
        default=0,
        help="--gate / --e2e: read this many recent completed runs' measured shard walls (0 = off)",
    )
    args = ap.parse_args(argv)
    try:
        d = load_durations(args.durations or (E2E_DURATIONS if args.e2e else None))
        if args.gate:
            p = gate_plan(d, args.waiting, load_history(args.history_runs) if args.history_runs else None)
        elif args.e2e:
            walls = (
                sp.recent_job_walls("equivalence-e2e.yml", "shard ", args.history_runs) if args.history_runs else None
            )
            p = e2e_plan(d, args.waiting, walls)
        else:
            if args.select is not None:
                d = select_durations(d, args.select.split())
            p = smoke_plan(d, args.waiting)
    except sp.PlanError as e:
        print(f"::error::{e}", file=sys.stderr)
        return 1
    print("matrix=" + json.dumps(p["matrix"]))
    if args.smoke or args.e2e:
        print(f"splits={p['splits']}")
        print(f"timeout={p['timeout']}")
        print(f"plan: {p['splits']} part(s), {p['timeout']} min", file=sys.stderr)
    else:
        print(f"plan: {len(p['matrix'])} leg(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
