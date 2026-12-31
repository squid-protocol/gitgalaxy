#!/usr/bin/env python3
"""Push a pull request's branch, mark it ready and watch its CI, without the push and the ready event racing.

    python tests/tools/pr_ship.py N                 # push HEAD, wait for its runs, mark ready, watch until CI settles
    python tests/tools/pr_ship.py N --no-watch      # stop once it is ready
    python tests/tools/pr_ship.py N --watch-only    # push nothing, change nothing: only watch

Why it exists: pushing and marking ready in the same second starts two sets of runs on one head, and the later, draft-state set
cancels the real one (PR #11779). So a draft is marked ready only once GitHub shows the pushed commit as the PR's head and has
registered its pull_request runs, the same number in two reads in a row.

A branch that changes the engine is pushed only with a pass from `engine_ship_check.py` for that engine (#12484 was pushed
five times to find checks that run locally). `--no-engine-check REASON` overrides it, and prints the reason.

It works on the PR whose branch is checked out here, with a clean tree, and pushes without force. It NEVER merges, never adds
or removes a label and never approves: `shepherd:merge` is a maintainer's (`.claude/rules/shepherd-markers.md`). When the
shepherd holds the PR (it drops the label and re-drafts on a new head), this says so and leaves it: marking it ready again
would undo the hold.

A read of GitHub that fails is tried again (`READ_TRIES`): a dropped connection says nothing about the PR's checks. If it keeps
failing the exit code is 5, never the 1 of a failed check.

A cancelled run is not a failure: it is reported as cancelled, and CI is settled only when nothing is pending. Exit codes:
0 green, 1 a check failed, 2 refused (wrong branch, dirty tree, held PR), 3 settled with cancelled checks nothing replaced,
4 the time ran out, 5 GitHub could not be read.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine_ship_check  # noqa: E402
import pr_check  # noqa: E402

HOLDS = ("shepherd:reapprove", "shepherd:hold", "shepherd:needs-owner")
APPROVED = "shepherd:merge"
CANCELLED = " (cancelled)"
OWED = "golden:owed"  # #9119: no snapshots in this PR; golden-group.yml blesses and merges it with others
GOLDEN_CHECK = re.compile(r"crucible-audit \((full-precision|zero-dependency)\)|shard \d+ \(\d+ LOC\)")
Run = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


READ_TRIES = 6  # with the waits below, about ten minutes of an unreachable GitHub


class Unreadable(Exception):
    """GitHub did not answer a read, `READ_TRIES` times."""


def retrying(read: Callable[..., Any], say: Callable[[str], None], clock: Any = time) -> Callable[..., Any]:
    """`read`, tried again when `gh` fails (pr_check raises SystemExit for that). Only for reads: a push or a ready event is
    never repeated."""

    def go(*args: Any) -> Any:
        for i in range(1, READ_TRIES + 1):
            try:
                return read(*args)
            except SystemExit as e:
                if i == READ_TRIES:
                    raise Unreadable(f"GitHub could not be read, {READ_TRIES} times: {e}") from e
                say(f"GitHub read failed ({i} of {READ_TRIES}), trying again")
                clock.sleep(40 * i)
        raise AssertionError("unreachable")

    return go


class Refused(Exception):
    """The PR or the checkout is not in a state this tool may act on."""


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603


def _git(run: Run, *args: str) -> str:
    p = run(["git", *args])
    if p.returncode:
        raise Refused(f"git {args[0]} failed: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def pull(api: pr_check.Api, n: int) -> dict[str, Any]:
    return dict(api(f"repos/{pr_check.REPO_SLUG}/pulls/{n}"))


def held(pr: dict[str, Any]) -> list[str]:
    return [lb["name"] for lb in pr.get("labels") or [] if lb["name"] in HOLDS]


def is_owed(pr: dict[str, Any]) -> bool:
    return any(lb["name"] == OWED for lb in pr.get("labels") or [])


def push(pr: dict[str, Any], run: Run, engine: Callable[[Run], str] = engine_ship_check.refusal) -> str:
    """Push HEAD to the PR's branch (never forced) and return its SHA."""
    if pr["state"] != "open":
        raise Refused(f"the PR is {pr['state']}")
    branch, here = pr["head"]["ref"], _git(run, "rev-parse", "--abbrev-ref", "HEAD")
    if here != branch:
        raise Refused(f"the PR's branch is {branch}, this checkout is on {here}")
    if branch in ("main", "master"):
        raise Refused(f"will not push {branch}")
    if dirty := _git(run, "status", "--porcelain"):
        raise Refused(f"uncommitted changes:\n{dirty[:500]}")
    sha = _git(run, "rev-parse", "HEAD")
    if pr["head"]["sha"] != sha:
        if any(lb["name"] == APPROVED for lb in pr.get("labels") or []):
            # the shepherd would drop the label, turn the PR into a draft and cancel the new head's runs (#12484, twice)
            raise Refused(f"take `{APPROVED}` off first and put it back after the push: it approves the old head only")
        if why := engine(run):
            raise Refused(why)
        _git(run, "push", "origin", f"HEAD:refs/heads/{branch}")
    return sha


def registered(api: pr_check.Api, sha: str) -> int:
    """How many pull_request workflow runs GitHub has for this commit."""
    path = f"repos/{pr_check.REPO_SLUG}/actions/runs?head_sha={sha}&event=pull_request&per_page=100"
    return int((api(path) or {}).get("total_count") or 0)


def await_runs(api: pr_check.Api, n: int, sha: str, deadline: float, every: float, clock: Any = time) -> None:
    """Until the PR's head is `sha` and its runs are registered, unchanged over two reads."""
    before = 0
    while True:
        now = registered(api, sha) if pull(api, n)["head"]["sha"] == sha else 0
        if now and now == before:
            return
        before = now
        if clock.monotonic() >= deadline:
            raise TimeoutError(f"GitHub registered no stable set of runs for {sha[:12]}")
        clock.sleep(every)


def ready(pr: dict[str, Any], run: Run) -> None:
    p = run(["gh", "pr", "ready", str(pr["number"]), "-R", pr_check.REPO_SLUG])
    if p.returncode:
        raise Refused(f"could not mark #{pr['number']} ready: {p.stderr.strip()[:300]}")


def verdict(checks: dict[str, list[str]], owed: bool = False) -> tuple[int | None, str]:
    """(exit code, what to say) of one read of the checks; None while a check is pending and none has failed. The golden
    checks of an owed PR are expected to be red, and its ci-gate to wait for the group."""
    red = [c for c in checks["failed"] if not c.endswith(CANCELLED)]
    failed = [c for c in red if not (owed and GOLDEN_CHECK.fullmatch(c.removesuffix(" (failure)")))]
    if owed:
        checks = {**checks, "pending": [c for c in checks["pending"] if c != "ci-gate"]}
    cancelled = [c for c in checks["failed"] if c.endswith(CANCELLED)]
    if failed:
        return 1, f"{len(failed)} check(s) failed: {', '.join(failed)}"
    if checks["pending"] or not checks["passed"]:
        return None, f"{len(checks['passed'])} passed, {len(checks['pending'])} pending, {len(cancelled)} cancelled"
    if cancelled:
        return 3, f"{len(cancelled)} check(s) cancelled and not run again: {', '.join(cancelled)}"
    waits = f"; {len(red)} golden check(s) wait for the group's bless" if owed else ""
    return 0, f"green: {len(checks['passed'])} passed, {len(checks['neutral'])} skipped{waits}"


def watch(
    read: Callable[[], dict[str, Any]],
    sha: str,
    deadline: float,
    every: float,
    say: Callable[[str], None],
    clock: Any = time,
    owed: bool = False,
) -> int:
    """Read the checks until they settle. A result must hold for two reads: a rollup check can start after the last part."""
    last, settled = "", None
    while True:
        res = read()
        if res["head_sha"] != sha:
            say(f"the PR's head moved to {res['head_sha'][:12]}: not watching a commit this run did not check")
            return 2
        code, text = verdict(res["checks"], owed)
        if text != last:
            say(text)
            last = text
        if code == 1 or (code is not None and code == settled):
            return code
        settled = code
        if clock.monotonic() >= deadline:
            say("time ran out")
            return 4
        clock.sleep(every)


def main(argv: list[str] | None = None, api: pr_check.Api = pr_check.gh_api, run: Run = _run) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("number", type=int)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--no-watch", action="store_true", help="stop once the PR is ready")
    mode.add_argument("--watch-only", action="store_true", help="push and change nothing")
    ap.add_argument("--no-engine-check", metavar="REASON", help="push an engine change without its local pass")
    ap.add_argument("--every", type=float, default=60.0, help="seconds between reads while watching")
    ap.add_argument("--timeout", type=float, default=120.0, help="minutes in all")
    args = ap.parse_args(argv)
    n, deadline = args.number, time.monotonic() + args.timeout * 60

    def say(text: str) -> None:
        print(f"{time.strftime('%H:%M')}  #{n} {text}", flush=True)

    graphql = pr_check.gh_graphql if api is pr_check.gh_api else None
    api = retrying(api, say)
    try:
        pr = pull(api, n)
        sha = pr["head"]["sha"]
        if not args.watch_only:
            if args.no_engine_check:
                say(f"engine check skipped: {args.no_engine_check}")
            owes = is_owed(pr)
            sha = push(pr, run, lambda r: "" if args.no_engine_check else engine_ship_check.refusal(r, owes))
            say(f"head {sha[:12]}")
            await_runs(api, n, sha, time.monotonic() + 600, 15.0)
            pr = pull(api, n)
            if holds := held(pr):
                raise Refused(f"held by {', '.join(holds)}: a maintainer decides; nothing marked ready")
            if pr.get("draft"):
                ready(pr, run)
                say("marked ready: its full CI starts now")
                time.sleep(30)
        if args.no_watch:
            return 0
        code = watch(lambda: pr_check.check(n, api, graphql), sha, deadline, args.every, say, owed=is_owed(pr))
    except Refused as e:
        say(f"refused: {e}")
        return 2
    except Unreadable as e:
        say(str(e))
        return 5
    except TimeoutError as e:
        say(str(e))
        return 4
    if code == 1:
        say(f"next: python tests/tools/pr_check.py {n} --digest")
    return code


if __name__ == "__main__":
    sys.exit(main())
