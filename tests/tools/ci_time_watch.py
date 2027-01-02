#!/usr/bin/env python3
"""CI time watch: is a CI job, or a test file, much slower than its recorded time? (ci-time-watch.yml, daily)

    python tests/tools/ci_time_watch.py check  [--summary PATH] [--json PATH] [--annotate]   # exit 1 on a finding
    python tests/tools/ci_time_watch.py update [--json PATH] [--accept KEY --reason TEXT]    # write the baseline

Runner time per merged pull request doubled between mid-November and late December 2026 and nobody was told: one test
file, added 2026-12-02, had grown to 60% of the full suite. The suite had a time budget, but the shell line that read
its verdict was `... | tee report.txt || status=$?`, which reads tee's exit code, so the budget never failed.

What it compares with tests/ci_time_baseline.json:
  * `jobs`: runner-minutes per run of each job kind (the parts of a matrix added up), from its latest runs.
    Nightly runs on main where the workflow has them: they do the same work every night, so the FASTEST of the latest
    three is taken (a slow hosted runner stretches every step alike; a real slowdown is in all three). Otherwise the
    median of the latest pull-request runs in which the job did real work (over PR_MIN_WORK minutes). What main no longer
    runs is not measured: a deleted workflow, the nightlies of a removed schedule, a job the latest night does not list,
    and a job whose name the checked-out workflow file no longer declares (renamed or split, no run of it yet).
  * `test_files`: seconds per test file in the latest nightly full suite (the `test-times-part-*` artifacts).

A finding is a job over JOB_RATIO x its baseline and JOB_SLACK_MIN minutes more, a job not in the baseline that costs over
NEW_JOB_MIN minutes, a test file over FILE_RATIO x and FILE_SLACK_S more, a new test file over NEW_FILE_S, or the
suite's total over TOTAL_RATIO x. The baseline is fixed, not a moving average, so a slow creep is found too. A nightly
job counts only while its latest night is over the limit as well, so the first good night after a fix clears it. An
entry far above what is measured (STALE_RATIO) is a finding too: it would hide the next growth.

For the WORST findings it walks back through the nightlies: the night the time jumped, or for a creep the night it first
passed its limit, with the steps that grew and a link to the commits merged in between. The report goes to the job summary and, with --annotate, to an error
annotation, which Main Watch copies into the `main is red: CI time watch` issue the fleet works.

`update` lowers a baseline entry to the measured time and adds entries for jobs and files it has never seen under the
"new" limits. It raises nothing: a cost that is worth it needs `--accept KEY --reason TEXT`, kept in the file.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import statistics
import subprocess
import sys
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = REPO_ROOT / "tests" / "ci_time_baseline.json"
CRON = re.compile(r"(?m)^[ \t]*-[ \t]*cron:")
JOB_ID = re.compile(r"  ([A-Za-z_][\w-]*):\s*(#.*)?")
EXPRESSION = re.compile(r"\$\{\{.*?\}\}")
SUFFIX = r"( \(.*\))?( / .*)?"  # what GitHub adds: the matrix values, the job of a reusable workflow
SELF = "CI time watch"
SUITE = "GitGalaxy Smoke Tests"

NIGHTLIES = 3  # the fastest of three: slow hosted runners or a retried download are not a finding (#12728)
PR_RUNS = 9
PR_MIN_WORK = 1.0  # minutes: under this a planned-out job only started and stopped
WINDOW_DAYS = 10
HISTORY = 30  # nightlies walked back to find the jump
JOB_RATIO, JOB_SLACK_MIN, NEW_JOB_MIN = 1.3, 3.0, 5.0
FILE_RATIO, FILE_SLACK_S, NEW_FILE_S = 1.5, 120.0, 200.0
TOTAL_RATIO = 1.3  # runner speed alone moves the total by 20% from night to night
STALE_RATIO, STALE_SLACK_MIN = 0.7, 10.0  # an entry this far above the measured time no longer guards anything
LOWER_AT = 0.85  # `update` lowers an entry only for a real drop, not to one lucky night
FILE_KEEP_S = 30.0  # a test file under this is not recorded
WORST = 3  # findings explained in full
THREADS = 6

# Jobs whose work differs from night to night by design, so their time says nothing about speed.
VARIABLE = {
    "Evidence Refresh / det-mutation (#)": "mutates only the programs whose inputs changed (15 to 229 min a night)",
}

Runs = list[dict[str, Any]]


# ------------------------------------------------------------------------------------------------ pure


def minutes(item: dict[str, Any]) -> float:
    """Wall minutes of a job or a step; 0 when it never ran."""
    try:
        a, b = (datetime.fromisoformat(item[k].replace("Z", "+00:00")) for k in ("started_at", "completed_at"))
    except (KeyError, TypeError, AttributeError, ValueError):
        return 0.0
    return max(0.0, (b - a).total_seconds() / 60)


def kind(name: str) -> str:
    """A job name without its numbers, so `full-suite part 3/6` and `part 1/3` are one kind."""
    return re.sub(r"\d+", "#", name)


def per_kind(jobs: Runs) -> dict[str, float]:
    """job kind -> runner-minutes in this run, the parts of a matrix added up."""
    out: dict[str, float] = defaultdict(float)
    for j in jobs:
        if j.get("conclusion") != "skipped":
            out[kind(j["name"])] += minutes(j)
    return dict(out)


def per_step(jobs: Runs, job_kind: str) -> dict[str, float]:
    """step -> minutes, over every job of the kind in this run."""
    out: dict[str, float] = defaultdict(float)
    for j in jobs:
        if kind(j["name"]) == job_kind:
            for s in j.get("steps") or []:
                out[kind(s["name"])] += minutes(s)
    return dict(out)


def median_kinds(runs: list[dict[str, float]], floor: float = 0.0) -> dict[str, float]:
    """job kind -> the median of its minutes over the runs where it took more than `floor`."""
    seen: dict[str, list[float]] = defaultdict(list)
    for run in runs:
        for k, m in run.items():
            if m > floor:
                seen[k].append(m)
    return {k: round(statistics.median(v), 1) for k, v in seen.items()}


def fastest_kinds(runs: list[dict[str, float]]) -> dict[str, float]:
    """job kind -> its fastest run that did real work (over PR_MIN_WORK); the fastest of all when none did.

    Nightlies do the same work every night, so what differs is the hosted runner (graph-accuracy: 15-17 min on a fast one,
    23-24 on a slow one). A run that stopped early must not pass for the fast one."""
    seen: dict[str, list[float]] = defaultdict(list)
    for run in runs:
        for k, m in run.items():
            seen[k].append(m)
    return {k: round(min([m for m in v if m > PR_MIN_WORK] or v), 1) for k, v in seen.items()}


def per_file(times: list[dict[str, Any]]) -> dict[str, float]:
    """test file -> seconds, from the parts' `{"seconds": {test id: s}}`."""
    out: dict[str, float] = defaultdict(float)
    for part in times:
        for test, s in part.get("seconds", {}).items():
            out[test.split("::")[0]] += float(s)
    return dict(out)


def findings(now: dict[str, Any], base: dict[str, Any]) -> Runs:
    """What is over its limit, the most added time first. Seconds and minutes are ranked in minutes."""
    out: Runs = []
    for key, m in now["jobs"].items():
        was = base["jobs"].get(key)
        last = now.get("latest", {}).get(key, m)
        if was is None:
            if min(m, last) > NEW_JOB_MIN:
                out.append({"what": "new job", "key": key, "was": None, "now": m, "unit": "min", "added": m})
        elif min(m, last) > was * JOB_RATIO and min(m, last) - was > JOB_SLACK_MIN:
            out.append({"what": "job", "key": key, "was": was, "now": m, "unit": "min", "added": m - was})
        elif m < was * STALE_RATIO and was - m > STALE_SLACK_MIN:
            out.append({"what": "stale baseline", "key": key, "was": was, "now": m, "unit": "min", "added": 0.0})
    for path, s in now["test_files"].items():
        was = base["test_files"].get(path)
        if was is None:
            if s > NEW_FILE_S:
                out.append({"what": "new test file", "key": path, "was": None, "now": s, "unit": "s", "added": s / 60})
        elif s > was * FILE_RATIO and s - was > FILE_SLACK_S:
            out.append({"what": "test file", "key": path, "was": was, "now": s, "unit": "s", "added": (s - was) / 60})
    total, was = now["suite_s"], base["suite_s"]
    if total and was and total > was * TOTAL_RATIO:
        added = (total - was) / 60
        out.append({"what": "suite", "key": "the full suite", "was": was, "now": total, "unit": "s", "added": added})
    return sorted(out, key=lambda f: -f["added"])


def onset(series: list[tuple[str, float]], limit: float) -> tuple[str, str, bool] | None:
    """(last run before, first run after, one jump?) of the rise in an oldest-first series; None when it was never lower.

    One jump: a single night-to-night rise that lasted and makes up at least half of the whole rise. Otherwise the
    time crept up, and the two runs are the last one within `limit` and the first of the unbroken stretch over it."""
    if len(series) < 2:
        return None
    med = statistics.median
    ends = med(m for _, m in series[-3:]) - med(m for _, m in series[:3])
    best, at = 0.0, 0
    for i in range(1, len(series)):
        lasting = med(m for _, m in series[i : i + 3]) - med(m for _, m in series[max(0, i - 3) : i])
        rise = min(series[i][1] - series[i - 1][1], lasting)
        if rise > best:
            best, at = rise, i
    if ends > 0 and best >= ends / 2:
        return series[at - 1][0], series[at][0], True
    first = len(series)
    while first and series[first - 1][1] > limit:
        first -= 1
    if first in (0, len(series)):
        return None
    return series[first - 1][0], series[first][0], False


def updated(now: dict[str, Any], base: dict[str, Any], accept: str | None = None, reason: str = "") -> dict[str, Any]:
    """The baseline after `update`: lower or first-seen values, plus the one accepted rise with its reason."""
    if accept and not reason.strip():
        raise ValueError("--accept needs --reason: say what the added time buys")
    over = {f["key"] for f in findings(now, base) if f["what"] != "stale baseline"}
    if accept and accept not in over:
        raise ValueError(f"{accept!r} is not over its limit; the findings are {sorted(over)}")
    out: dict[str, Any] = {**base, "jobs": dict(base["jobs"]), "test_files": dict(base["test_files"])}
    for section in ("jobs", "test_files"):
        for key, v in now[section].items():
            was = base[section].get(key)
            if key == accept or (was is None and key not in over) or (was is not None and v < was * LOWER_AT):
                out[section][key] = v
    if now["test_files"]:  # a deleted test file leaves the baseline; no artifact read keeps it as it was
        out["test_files"] = {k: v for k, v in out["test_files"].items() if k in now["test_files"]}
    if now["suite_s"] and (accept == "the full suite" or now["suite_s"] < base["suite_s"]):
        out["suite_s"] = now["suite_s"]
    if accept:
        out["accepted"] = [*base.get("accepted", []), {"key": accept, "reason": reason.strip()}]
    out["jobs"], out["test_files"] = dict(sorted(out["jobs"].items())), dict(sorted(out["test_files"].items()))
    return out


def render(found: Runs, notes: dict[str, str]) -> str:
    if not found:
        return "No CI job or test file is over its recorded time."
    lines = [
        f"{len(found)} abnormal CI time(s), most added time first (baseline: tests/ci_time_baseline.json).",
        "",
        "| What | Name | Recorded | Now | Change |",
        "|---|---|---|---|---|",
    ]
    for f in found:
        was = "not recorded" if f["was"] is None else f"{f['was']:.0f} {f['unit']}"
        change = "new" if not f["was"] else f"{f['now'] / f['was'] - 1:+.0%}"
        lines.append(f"| {f['what']} | `{f['key']}` | {was} | {f['now']:.0f} {f['unit']} | {change} |")
    lines += [f"\n**`{key}`**\n{note}" for key, note in notes.items()]
    if any(f["what"] == "stale baseline" for f in found):
        lines.append(
            "\nA stale baseline is good news: the job got faster. Run `ci_time_watch.py update` and commit it."
        )
    lines.append(
        "\nFind the cause and fix it: work repeated in every process, a scan or install done twice, a job that runs on "
        "changes it cannot be moved by. Keep what the check covers. After the fix merges, lower the baseline with "
        "`python tests/tools/ci_time_watch.py update`. Only when the added time is worth it, record it: "
        "`update --accept KEY --reason TEXT`. Do not skip a check or raise a limit to turn this green. Write `Part of`, not `Closes`, in the "
        "pull request: the issue closes itself once a nightly has measured the fix."
    )
    return "\n".join(lines)


def annotation(text: str) -> str:
    """A GitHub error command carrying the whole report (its newlines and percent signs escaped)."""
    body = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::error title={SELF}::{body}"


# ------------------------------------------------------------------------------------------------ GitHub


class GitHub:
    def __init__(self, repo: str) -> None:
        self.repo = repo

    def raw(self, path: str) -> bytes:
        for attempt in (1, 2, 3):
            res = subprocess.run(["gh", "api", f"repos/{self.repo}/{path}"], capture_output=True, check=False)  # noqa: S603, S607
            if not res.returncode:
                return res.stdout
            if attempt == 3:
                raise RuntimeError(f"gh api {path[:100]} failed: {res.stderr.decode('latin-1').strip()[:300]}")
        raise AssertionError  # unreachable

    def get(self, path: str) -> Any:
        return json.loads(self.raw(path))

    def workflows(self) -> Runs:
        return [w for w in self.get("actions/workflows?per_page=100")["workflows"] if w["state"] == "active"]

    def runs(self, workflow: int, event: str, count: int, days: int) -> Runs:
        """The newest successful runs of the workflow, newest first."""
        since = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
        branch = "&branch=main" if event == "schedule" else ""
        query = f"event={event}{branch}&status=success&created=%3E%3D{since}&per_page={count}"
        return self.get(f"actions/workflows/{workflow}/runs?{query}")["workflow_runs"]

    def jobs(self, run: int) -> Runs:
        out: Runs = []
        for page in (1, 2, 3):
            got = self.get(f"actions/runs/{run}/jobs?per_page=100&page={page}")["jobs"]
            out += got
            if len(got) < 100:
                break
        return out

    def test_times(self, run: int) -> list[dict[str, Any]]:
        """The parsed `times-part-N.json` of every part of a full-suite run."""
        arts = self.get(f"actions/runs/{run}/artifacts?per_page=100")["artifacts"]
        out = []
        for a in arts:
            if a["name"].startswith("test-times-part-") and not a["expired"]:
                with zipfile.ZipFile(io.BytesIO(self.raw(f"actions/artifacts/{a['id']}/zip"))) as z:
                    out += [json.loads(z.read(n)) for n in z.namelist() if Path(n).name.startswith("times-part-")]
        return out


def declared(flow: dict[str, Any]) -> tuple[bool, bool]:
    """(is the workflow still on main, does it still have a schedule), read from the checked-out file.

    GitHub keeps a deleted workflow "active" and keeps the runs of a removed `schedule:` for days, so the watch would go
    on reporting jobs main no longer runs (#12618). A workflow with no file (GitHub's own `dynamic/...`) is taken as both.
    """
    path = flow.get("path", "")
    if not path.startswith(".github/workflows/"):
        return True, True
    file = REPO_ROOT / path
    if not file.is_file():
        return False, False
    return True, bool(CRON.search(file.read_text(encoding="utf-8")))


def job_names(flow: dict[str, Any]) -> re.Pattern[str] | None:
    """A pattern for the job kinds the checked-out workflow file declares, or None when they cannot all be read.

    Read without yaml (the watch runs on a bare python3). None keeps every measured job: a file this cannot follow must
    not hide one from the watch.
    """
    path = flow.get("path", "")
    file = REPO_ROOT / path
    if not path.startswith(".github/workflows/") or not file.is_file():
        return None
    names: dict[str, str] = {}
    job_id, in_jobs = "", False
    for line in file.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            in_jobs = line.split("#")[0].rstrip() == "jobs:"
        elif in_jobs and len(line) - len(line.lstrip(" ")) == 2:
            found = JOB_ID.fullmatch(line)
            if not found:
                return None
            job_id = found[1]
            names[job_id] = job_id
        elif in_jobs and job_id and line.startswith("    name:"):
            value = line.split(":", 1)[1].strip()
            quoted = value[:1] in ("'", '"')
            value = value[1:].rsplit(value[0], 1)[0] if quoted else value.split(" #")[0].rstrip()
            # a name continued on the next lines (block scalar) could be anything
            names[job_id] = "${{ any }}" if value[:1] in ("", ">", "|") else value
    patterns = [".*".join(re.escape(kind(part)) for part in EXPRESSION.split(n)) + SUFFIX for n in names.values()]
    return re.compile("|".join(f"(?:{p})" for p in patterns)) if patterns else None


def measure(gh: GitHub) -> tuple[dict[str, Any], dict[str, tuple[int, str]]]:
    """(the measured times, job key -> (workflow id, the event it was measured on))."""
    now: dict[str, Any] = {"jobs": {}, "latest": {}, "test_files": {}, "suite_s": 0}
    source: dict[str, tuple[int, str]] = {}
    on_main = [(w, declared(w)) for w in gh.workflows() if w["name"] != SELF]
    flows = [w for w, (there, _) in on_main if there]
    scheduled = {w["id"] for w, (_, cron) in on_main if cron}
    with ThreadPoolExecutor(THREADS) as pool:
        nightly = list(
            pool.map(
                lambda w: gh.runs(w["id"], "schedule", NIGHTLIES, WINDOW_DAYS) if w["id"] in scheduled else [], flows
            )
        )
        pulls = list(pool.map(lambda w: gh.runs(w["id"], "pull_request", PR_RUNS, WINDOW_DAYS), flows))
        ids = [r["id"] for runs in (*nightly, *pulls) for r in runs]
        jobs = dict(zip(ids, pool.map(gh.jobs, ids), strict=True))
    kinds = {i: per_kind(got) for i, got in jobs.items()}
    for w, nights, prs in zip(flows, nightly, pulls, strict=True):
        found = {"pull_request": median_kinds([kinds[r["id"]] for r in prs], PR_MIN_WORK)}
        if len(nights) == NIGHTLIES:
            # A job the latest night does not even list (skipped ones are listed) was renamed or removed: the older
            # nights say nothing about what main runs now (#12837).
            listed = {kind(j["name"]) for j in jobs[nights[0]["id"]]}
            found["schedule"] = {
                k: m for k, m in fastest_kinds([kinds[r["id"]] for r in nights]).items() if k in listed
            }
            now["latest"] |= {f"{w['name']} / {k}": round(m, 1) for k, m in kinds[nights[0]["id"]].items()}
        declares = job_names(w)
        for event, by_kind in found.items():  # the nightly comes last: where both ran a job, its time is the one kept
            for k, m in by_kind.items():
                key = f"{w['name']} / {k}"
                if m > 0 and key not in VARIABLE and (declares is None or declares.fullmatch(k)):
                    now["jobs"][key], source[key] = m, (w["id"], event)
        if w["name"] == SUITE and nights:
            files = per_file(gh.test_times(nights[0]["id"]))
            now["suite_s"] = round(sum(files.values()))
            now["test_files"] = {k: round(s) for k, s in sorted(files.items()) if s > FILE_KEEP_S}
    return now, source


def explain(gh: GitHub, key: str, was: float | None, source: tuple[int, str]) -> str:
    """When a nightly job grew, which steps grew, and the commits merged around that night."""
    workflow, event = source
    if event != "schedule":
        return "Measured on pull requests (no nightly to walk back through): compare the workflow's latest runs."
    job_kind = key.split(" / ", 1)[1]
    runs = {str(r["id"]): r for r in gh.runs(workflow, "schedule", HISTORY, HISTORY + 5)}
    with ThreadPoolExecutor(THREADS) as pool:
        jobs = dict(zip(runs, pool.map(lambda i: gh.jobs(int(i)), runs), strict=True))
    series = [(i, m) for i in reversed(runs) if (m := per_kind(jobs[i]).get(job_kind, 0.0)) > 0]
    limit = max(was * JOB_RATIO, was + JOB_SLACK_MIN) if was else NEW_JOB_MIN
    at = onset(series, limit)
    if at is None:
        return f"It was already this slow at the start of the last {len(series)} nightlies."
    before, after, one_jump = at
    web, values = f"https://github.com/{gh.repo}", dict(series)
    days = {i: runs[i]["created_at"][:10] for i in runs}
    first, last = (before, after) if one_jump else (series[0][0], series[-1][0])
    old, new = per_step(jobs[first], job_kind), per_step(jobs[last], job_kind)
    grew = sorted(((new[s] - old.get(s, 0.0), s) for s in new), reverse=True)[:3]
    steps = "; ".join(f"`{s}` {old.get(s, 0.0):.0f} -> {new[s]:.0f} min" for d, s in grew if d > 1)
    if one_jump:
        when = (
            f"It jumped from {values[before]:.0f} to {values[after]:.0f} min between {days[before]} and {days[after]}"
        )
    else:
        when = (
            f"It crept up from {values[first]:.0f} min on {days[first]} to {values[last]:.0f} on {days[last]}, "
            f"and first passed its limit of {limit:.0f} on {days[after]}"
        )
    shas = f"{runs[before]['head_sha'][:12]}...{runs[after]['head_sha'][:12]}"
    return (
        f"- {when}.\n- Commits merged between those two nights: {web}/compare/{shas}\n"
        f"- Steps that grew: {steps or 'none by over a minute'}\n"
        f"- Runs to compare: {web}/actions/runs/{first} and {web}/actions/runs/{last}"
    )


# ------------------------------------------------------------------------------------------------ commands


def cmd_check(a: argparse.Namespace) -> int:
    gh = GitHub(a.repo)
    now, source = measure(gh)
    if not now["jobs"] or not now["suite_s"]:  # a watch that read nothing must not pass
        print("no job times or no nightly suite times could be read", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(json.dumps(now, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    found = findings(now, base)
    worst = [f for f in found if f["key"] in source and f["what"] != "stale baseline"][:WORST]
    text = render(found, {f["key"]: explain(gh, f["key"], f["was"], source[f["key"]]) for f in worst})
    print(text)
    if a.summary:
        with a.summary.open("a", encoding="utf-8") as fh:
            fh.write(f"## CI time watch\n\n{text}\n")
    if found and a.annotate:
        print(annotation(text))
    return 1 if found else 0


def cmd_update(a: argparse.Namespace) -> int:
    now = json.loads(a.json.read_text(encoding="utf-8")) if a.json else measure(GitHub(a.repo))[0]
    empty = {"jobs": {}, "test_files": {}, "suite_s": 0}
    base = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else empty
    if not BASELINE.exists():
        new = {"jobs": now["jobs"], "test_files": now["test_files"], "suite_s": now["suite_s"], "accepted": []}
    else:
        try:
            new = updated(now, base, a.accept, a.reason)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
    BASELINE.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8")
    print(f"{BASELINE.name}: {len(new['jobs'])} jobs, {len(new['test_files'])} test files, suite {new['suite_s']} s")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "squid-protocol/gitgalaxy"))
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--summary", type=Path)
    c.add_argument("--json", type=Path, help="also write the measured times here (`update --json` reads them)")
    c.add_argument("--annotate", action="store_true", help="print the report as a GitHub error annotation")
    u = sub.add_parser("update")
    u.add_argument("--json", type=Path, help="measured times from `check --json` instead of reading GitHub again")
    u.add_argument("--accept", metavar="KEY", help="record this one finding's higher time")
    u.add_argument("--reason", default="", help="what the added time buys (required with --accept)")
    a = p.parse_args(argv)
    return (cmd_check if a.cmd == "check" else cmd_update)(a)


if __name__ == "__main__":
    sys.exit(main())
