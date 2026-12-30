#!/usr/bin/env python3
"""main-watch (#4825, #4859): one `ci-red-main` issue per workflow that fails on main; closed when it next succeeds.

Run by .github/workflows/main-watch.yml:

    python tests/tools/main_watch.py event [--dry-run]        # a watched run completed (env: WF, CONCLUSION, RUN_ID, ...)
    python tests/tools/main_watch.py reconcile [--dry-run]    # every open ci-red-main issue, from the run list

`event` reacts to one `workflow_run`. `reconcile` is the safety net for events GitHub never delivered: a run created
with the repo GITHUB_TOKEN (post-merge.yml's dispatches) raises no `workflow_run` (#4859). For each
open issue it looks at the latest completed, non-cancelled run of that workflow on main and comments or closes.

Rules, all in decide() (pure: a snapshot in, actions out):
  * failure, no open issue -> open one;  failure, open issue -> one "Failed again" comment per run (the run's URL in
    the issue's body or comments means it was already reported, so the event path and reconcile never double-post);
  * (event path) failure, no open issue, but the workflow's issue was closed as completed within REOPEN_WITHIN_H and
    no run of it has succeeded on main since it was opened -> reopen it instead of opening a duplicate. A merged PR's
    closing keyword closes the issue before any run proves the fix, and GitHub reads the keyword even in a sentence
    that negates it (#9746 closed that way, and #9906 was its duplicate);
  * success with an open issue -> comment and close, but only for a run that finished after the issue was opened, and
    (#11156) not for a push run of a PUSH_RUNS_FEWER workflow whose issue reports a schedule / dispatch failure;
    A rerun keeps the run's URL, so a green run the issue already lists as a FAILURE still closes it (#9981: attempt 2
    went green and the issue stayed open); only a URL named by a "Green again" comment is not acted on twice (an issue
    reopened by hand stays open until another run);
  * a failed job may hand its own report to the issue: an error annotation titled with the workflow's name is copied in
    (CI time watch says which job slowed down and when). A workflow in NO_REVERIFY is never dispatched early;
  * a failure with cancelled legs says so, and one with NO failed leg (only cancelled ones) says that it is not a
    verdict on the code;
  * (event path) a first-attempt failure whose every failed job is infra, not code, gets its failed jobs rerun ONCE, and
    the issue says so. Infra: it lost its runner ("The hosted runner lost communication with the server", or "not
    acquired by Runner", where the job ends `cancelled` with no steps, #8673), or ci_retry.sh gave up on a network fetch
    (its INFRASTRUCTURE annotation), or a checkout / toolchain setup step hung until its step timeout
    (ci_digest.HUNG_FETCH_STEP, #12125). A summary job (ci_digest.PARTS, ROLLUPS) over only such jobs does not count against
    the rerun. A runner lost in det-mutation kept Evidence Refresh red for 38 h in Nov 2026, and one Db2 shard's driver
    download did the same in Dec 2026 (#10444): the next scheduled run was the only retry;
  * (reconcile path) a red that has stood REVERIFY_AFTER_H with newer commits on main, no run of that workflow queued or
    running, and no re-verify in REVERIFY_EVERY_H, gets the workflow dispatched on main (a fix that merged hours
    after the nightly failed waited a day for the next nightly to close its issue: Full Suite Gate, 22 h). Runs made
    with the repo GITHUB_TOKEN raise no `workflow_run` (#4859); the next hourly reconcile reads their verdict.
Nothing here checks out or runs pull-request code: it reads run metadata through the GitHub API.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_digest

LABEL = "ci-red-main"
PREFIX = "main is red: "
EVENTS = ("push", "schedule", "workflow_dispatch")
FAILED_JOB = ("failure", "timed_out")
# Annotation text of a failure that is not the job's own: GitHub's when the runner dies, ci_retry.sh's when it gives up
INFRA_MARKS = (
    "infrastructure (not a code defect)",  # ci_retry.sh: a network fetch failed every attempt (#10444)
    "lost communication with the server",
    "received a shutdown signal",
    "was not acquired by runner",  # a hosted runner that never came (macOS capacity, #8673): the job ends `cancelled`
)
REVERIFY_AFTER_H = 4  # a red must have stood this long before a re-verify (the fix needs time to land)
REVERIFY_EVERY_H = 12  # at most one re-verify dispatch per issue per this many hours
REVERIFY_MARK = "<!-- main-watch reverify at="
REOPEN_WITHIN_H = 72  # an issue closed longer ago than this is history: a new red gets a new issue
# workflow -> summary job -> the jobs it summarises, where ci_digest.PARTS (the PR check names) does not say it
ROLLUPS: dict[str, dict[str, str]] = {
    "Evidence Refresh": {"db2": r"^db2 (\d+/\d+|records)$", "refresh": r"^db2( (\d+/\d+|records))?$"},
}


# #11156: workflows whose push run skips tests that the schedule / dispatch run has (GITGALAXY_NIGHTLY). A red from the
# fuller run is not ended by a green push run, which never ran the failing test (#11077 closed that way, still red).
PUSH_RUNS_FEWER = ("Mainframe Ground Truth",)
# It measures last night's runs: until another night has passed, a second run can only repeat the first.
NO_REVERIFY = ("CI time watch",)
REPORT_MAX = 20_000  # characters of a job's own report copied into the issue (GitHub's limit is 65,536)


def title_of(wf: str) -> str:
    return f"{PREFIX}{wf}"


NO_RUNNER = " (no steps ran: never got a runner)"


def legs_note(failed: list[str], cancelled: list[str]) -> str:
    """Words for a failure's legs ('' when no leg was cancelled or none are known)."""
    if not cancelled:
        return ""
    if not failed and all(c.endswith(NO_RUNNER) for c in cancelled):
        return (
            f"\n\nNo job failed on its own: {len(cancelled)} were cancelled with no steps run "
            f"({', '.join(cancelled[:8])}). No runner took them (runner capacity, not a hang or a test result): "
            "rerun the cancelled legs."
        )
    if not failed:
        return (
            f"\n\nNo job failed on its own: {len(cancelled)} were cancelled ({', '.join(cancelled[:8])}), "
            "so this is not a verdict on the code, unless a leg ran into its job time limit (a hang: compare the run "
            "times with the job's timeout-minutes). Otherwise rerun the cancelled legs."
        )
    return (
        f"\n\n{len(failed)} job(s) failed ({', '.join(failed[:8])}); {len(cancelled)} more were cancelled "
        f"({', '.join(cancelled[:8])}); those say nothing about the code unless one ran into its job time limit (a hang)."
    )


def infra_loss(annotations: list[str]) -> bool:
    """True when any annotation says the runner died under the job, a retried network fetch gave up, or a fetch-only
    step hung."""
    return any(any(m in a.lower() for m in INFRA_MARKS) or ci_digest.HUNG_FETCH_STEP.search(a) for a in annotations)


def own_report(wf: str, annotations: list[dict[str, Any]]) -> str:
    """The report a failed job wrote for the issue: its error annotations titled with the workflow's name."""
    texts = [a.get("message") or "" for a in annotations if a.get("title") == wf]
    return "\n\n".join(t for t in texts if t)[:REPORT_MAX]


def rerun_wanted(attempt: int, failed_jobs: list[tuple[str, list[str]]], wf: str = "") -> bool:
    """Rerun the failed jobs only on a first attempt where EVERY failed job is infra, or a summary job whose failed parts
    all are: one real failure among them means a person must look (a rerun would hide it behind a green leg), and a
    second attempt is never retried."""
    if attempt != 1 or not failed_jobs:
        return False
    rollups = {**ci_digest.PARTS, **ROLLUPS.get(wf, {})}
    excused = {name for name, notes in failed_jobs if infra_loss(notes)}
    while True:  # a summary of a summary (Evidence Refresh: db2 shard -> db2 -> refresh) takes a second pass
        more = set()
        for name, _ in failed_jobs:
            if name in excused or name not in rollups:
                continue
            parts = [other for other, _ in failed_jobs if re.match(rollups[name], other)]
            if parts and all(other in excused for other in parts):
                more.add(name)
        if not more:
            return all(name in excused for name, _ in failed_jobs)
        excused |= more


def _hours(a: str, b: str) -> float:
    return (
        datetime.fromisoformat(a.replace("Z", "+00:00")) - datetime.fromisoformat(b.replace("Z", "+00:00"))
    ).total_seconds() / 3600


def reverify_due(now: str, run: dict[str, Any], ahead_by: int, active: bool, issue_text: str) -> str | None:
    """None when a re-verify is due, else the reason it is not. run: the red verdict (updated_at); ahead_by: commits on
    main past the failing run's commit; active: a run of the workflow is queued or running; issue_text: body + comments."""
    if run["conclusion"] != "failure":
        return "latest verdict is green"
    if _hours(now, run["updated_at"]) < REVERIFY_AFTER_H:
        return f"red for under {REVERIFY_AFTER_H} h"
    if ahead_by <= 0:
        return "no new commit on main since the failing run (a rerun could not differ)"
    if active:
        return "a run of it is already queued or running"
    for stamp in re.findall(re.escape(REVERIFY_MARK) + r"(\S+?) ?-->", issue_text):
        if _hours(now, stamp) < REVERIFY_EVERY_H:
            return f"re-verified within {REVERIFY_EVERY_H} h"
    return None


def closed_while_red(now: str, issue: dict[str, Any], greens: list[dict[str, Any]]) -> bool:
    """True when this closed issue's red never ended: closed as completed recently, and none of the workflow's
    successful runs (greens) on main finished after the issue was opened. A main-watch close always has one."""
    if issue.get("state_reason") != "completed" or _hours(now, issue["closed_at"]) > REOPEN_WITHIN_H:
        return False
    return not any(
        r.get("head_branch") == "main" and r.get("event") in EVENTS and r["updated_at"] > issue["created_at"]
        for r in greens
    )


def already_reported(text: str, conclusion: str, url: str) -> bool:
    """True when the issue (body + comments) already carries this verdict of this run. A failure is carried by any
    mention of its URL; a success only by a "Green again" line, because a rerun turns a listed failure green under the
    same URL."""
    run = re.escape(url) + r"(?!\d)"
    if conclusion == "success":
        return re.search(r"^Green again \([^)\n]*\) at `[^`\n]*`: " + run, text, re.MULTILINE) is not None
    return re.search(run, text) is not None


def push_cannot_end(wf: str, event: str, issue_text: str) -> bool:
    """True when this green run is a push that ran less than a schedule / dispatch run the issue reports as failed."""
    return (
        wf in PUSH_RUNS_FEWER
        and event == "push"
        and re.search(r"(?:failed on main|^Failed again) \((?:schedule|workflow_dispatch)\)", issue_text, re.M)
        is not None
    )


def decide(s: dict[str, Any]) -> list[dict[str, Any]]:
    """snapshot -> actions. s: wf, conclusion, event, sha, run_url, via ('event'|'reconcile'), failed, cancelled,
    report (own_report), issue (None | {number, text}), after_issue (the run finished after the issue was opened), reopen (None | the
    number of the issue that was closed while still red)."""
    wf, url, sha, ev = s["wf"], s["run_url"], s["sha"][:12], s["event"]
    issue = s.get("issue")
    if issue and already_reported(issue["text"], s["conclusion"], url):
        return []  # this verdict was already reported on the issue (event path or reconcile)
    via = " (found by reconcile)" if s.get("via") == "reconcile" else ""
    if s["conclusion"] == "failure":
        note = legs_note(s.get("failed", []), s.get("cancelled", []))
        if s.get("retry"):
            note += (
                "\n\nEvery failed job lost its runner or a network fetch, or only summarises one that did (infra, not "
                "the code): its failed jobs were rerun once automatically. This issue closes when that rerun, or the "
                "next run, is green on main."
            )
        if s.get("report"):
            note += f"\n\n{s['report']}"
        if issue:
            return [
                {
                    "op": "comment",
                    "number": issue["number"],
                    "body": f"Failed again ({ev}) at `{sha}`: {url}{via}{note}",
                }
            ]
        if s.get("reopen"):
            return [
                {
                    "op": "reopen",
                    "number": s["reopen"],
                    "body": f"Failed again ({ev}) at `{sha}`: {url}{via}{note}\n\nReopened: this was closed, but {wf} "
                    "has not succeeded on main since it was opened.",
                }
            ]
        body = (
            f"**{wf}** failed on main ({ev}) at `{sha}`: {url}{note}\n\n"
            "Diagnose with the CI digest's local repro (`python tests/tools/ci_digest.py` works on a PR; for main, "
            f"open the run).\nThis issue closes itself when {wf} next succeeds on main (main-watch.yml, #4825)."
        )
        return [{"op": "create", "title": title_of(wf), "body": body}]
    if s["conclusion"] == "success" and issue and s.get("after_issue", True):
        if push_cannot_end(wf, ev, issue["text"]):
            return []
        return [{"op": "close", "number": issue["number"], "body": f"Green again ({ev}) at `{sha}`: {url}{via}"}]
    return []


def latest_verdicts(runs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """workflow name -> its newest completed non-cancelled main run (push/schedule/dispatch, success or failure)."""
    out: dict[str, dict[str, Any]] = {}
    for r in runs:
        if (
            r.get("head_branch") != "main"
            or r.get("event") not in EVENTS
            or r.get("conclusion") not in ("success", "failure")
        ):
            continue
        if r["name"] not in out or r["id"] > out[r["name"]]["id"]:
            out[r["name"]] = r
    return out


def _minutes(job: dict[str, Any]) -> int | None:
    try:
        start, end = (datetime.fromisoformat(job[k].replace("Z", "+00:00")) for k in ("started_at", "completed_at"))
    except (KeyError, TypeError, AttributeError, ValueError):
        return None
    return int((end - start).total_seconds() // 60)


def legs(jobs: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(failed, cancelled) job names. A cancelled leg carries its run time: a job that hit its `timeout-minutes` is
    reported as cancelled too, and "after 45 min" is what tells a hang from a superseded run (#4840)."""
    failed = [j["name"] for j in jobs if j.get("conclusion") in FAILED_JOB]
    cancelled = []
    for j in jobs:
        if j.get("conclusion") == "cancelled":
            m = _minutes(j)
            label = j["name"] if m is None else f"{j['name']} after {m} min"
            if j.get("steps") == []:  # the API lists steps: none means no runner ever took the job (#8673)
                label += NO_RUNNER
            cancelled.append(label)
    return failed, cancelled


# --- GitHub I/O -----------------------------------------------------------------------------------------------------


def gh(*args: str) -> Any:
    res = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)  # noqa: S603, S607
    if res.returncode:
        raise SystemExit(f"gh {' '.join(args)[:120]} failed: {res.stderr.strip()[:300]}")
    return json.loads(res.stdout) if res.stdout.strip() else None


def paged(path: str, key: str | None = None, limit: int = 3) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page in range(1, limit + 1):
        doc = gh("api", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        items = doc.get(key, []) if key else doc
        out += items
        if len(items) < 100:
            break
    return out


def apply(repo: str, acts: list[dict[str, Any]], dry: bool) -> None:
    for a in acts:
        print(json.dumps(a))
        if dry:
            continue
        if a["op"] == "create":
            subprocess.run(  # noqa: S603
                ["gh", "label", "create", LABEL, "--repo", repo, "--color", "B60205", "--description",
                 "A check failing on main (opened/closed by main-watch.yml, #4825)"],  # noqa: S607
                capture_output=True, check=False,
            )  # fmt: skip
            gh(
                "api",
                f"repos/{repo}/issues",
                "-f",
                f"title={a['title']}",
                "-f",
                f"body={a['body']}",
                "-f",
                f"labels[]={LABEL}",
            )
        else:
            if a["op"] == "reopen":
                gh("api", "-X", "PATCH", f"repos/{repo}/issues/{a['number']}", "-f", "state=open")
            gh("api", f"repos/{repo}/issues/{a['number']}/comments", "-f", f"body={a['body']}")
            if a["op"] == "close":
                gh(
                    "api",
                    "-X",
                    "PATCH",
                    f"repos/{repo}/issues/{a['number']}",
                    "-f",
                    "state=closed",
                    "-f",
                    "state_reason=completed",
                )


def open_issues(repo: str) -> dict[str, dict[str, Any]]:
    """title -> issue (the oldest), for open ci-red-main issues."""
    out: dict[str, dict[str, Any]] = {}
    for i in paged(f"repos/{repo}/issues?labels={LABEL}&state=open"):
        if "pull_request" not in i:
            out.setdefault(i["title"], i)
    return out


def issue_text(repo: str, issue: dict[str, Any]) -> dict[str, Any]:
    comments = paged(f"repos/{repo}/issues/{issue['number']}/comments")
    text = (issue.get("body") or "") + "\n" + "\n".join(c.get("body") or "" for c in comments)
    return {"number": issue["number"], "text": text}


def reopen_candidate(repo: str, wf: str, run_id: int) -> int | None:
    """The number of this workflow's newest closed issue when it was closed while still red, else None."""
    closed = [
        i
        for i in paged(f"repos/{repo}/issues?labels={LABEL}&state=closed&sort=updated&direction=desc", limit=1)
        if "pull_request" not in i and i["title"] == title_of(wf)
    ]
    if not closed:
        return None
    issue = max(closed, key=lambda i: i["closed_at"])
    wid = gh("api", f"repos/{repo}/actions/runs/{run_id}")["workflow_id"]
    greens = paged(f"repos/{repo}/actions/workflows/{wid}/runs?branch=main&status=success", "workflow_runs", 1)
    return issue["number"] if closed_while_red(datetime.now(UTC).isoformat(), issue, greens) else None


def run_legs(repo: str, run_id: int) -> tuple[list[str], list[str]]:
    return legs(paged(f"repos/{repo}/actions/runs/{run_id}/jobs?filter=latest", "jobs", limit=2))


def annotations_of(repo: str, job: dict[str, Any]) -> list[dict[str, Any]]:
    return gh("api", f"repos/{repo}/check-runs/{job['id']}/annotations") or []


def report_of(repo: str, wf: str, run_id: int) -> str:
    jobs = paged(f"repos/{repo}/actions/runs/{run_id}/jobs?filter=latest", "jobs", limit=2)
    return own_report(wf, [n for j in jobs if j.get("conclusion") in FAILED_JOB for n in annotations_of(repo, j)])


def failed_jobs(repo: str, run_id: int) -> list[tuple[str, list[str]]]:
    """(name, annotation messages) of the failed jobs of the run's latest attempt."""
    out = []
    for j in paged(f"repos/{repo}/actions/runs/{run_id}/jobs?filter=latest", "jobs", limit=2):
        if j.get("conclusion") in FAILED_JOB or j.get("conclusion") == "cancelled":
            msgs = [n.get("message") or "" for n in annotations_of(repo, j)]
            # a cancelled job counts only when it is infra: a superseded run or a timeout hang says nothing
            if j.get("conclusion") in FAILED_JOB or infra_loss(msgs):
                out.append((j["name"], msgs))
    return out


def cmd_event(repo: str, dry: bool) -> None:
    env = os.environ
    issues = open_issues(repo)
    wf = env["WF"]
    snap: dict[str, Any] = {
        "wf": wf, "conclusion": env["CONCLUSION"], "event": env["EVENT"], "sha": env["SHA"], "run_url": env["RUN_URL"],
        "via": "event", "failed": [], "cancelled": [], "after_issue": True, "issue": None,
    }  # fmt: skip
    rerun = False
    if env["CONCLUSION"] == "failure" and env.get("RUN_ID"):
        snap["failed"], snap["cancelled"] = run_legs(repo, int(env["RUN_ID"]))
        rerun = rerun_wanted(int(env.get("RUN_ATTEMPT") or 1), failed_jobs(repo, int(env["RUN_ID"])), wf)
        snap["retry"] = rerun
        snap["report"] = report_of(repo, wf, int(env["RUN_ID"]))
    if title_of(wf) in issues:
        snap["issue"] = issue_text(repo, issues[title_of(wf)])
    elif env["CONCLUSION"] == "failure" and env.get("RUN_ID"):
        snap["reopen"] = reopen_candidate(repo, wf, int(env["RUN_ID"]))
    apply(repo, decide(snap), dry)  # the issue first: a rerun that dies again must not leave the red unrecorded
    if rerun:
        print(f"{wf}: every failed job is infra or summarises one; rerunning the failed jobs once")
        if not dry:
            gh("api", "-X", "POST", f"repos/{repo}/actions/runs/{env['RUN_ID']}/rerun-failed-jobs")


def cmd_reconcile(repo: str, dry: bool) -> None:
    issues = {t: i for t, i in open_issues(repo).items() if t.startswith(PREFIX)}
    if not issues:
        print("no open ci-red-main issue")
        return
    ids = {w["name"]: w["id"] for w in paged(f"repos/{repo}/actions/workflows", "workflows", limit=5)}
    for title, issue in issues.items():
        name = title[len(PREFIX) :]
        # per workflow, not one list of main's newest runs: push suites finish hundreds of runs a day, so a nightly's
        # verdict fell out of a 300-run window within a day and its green run could never close the issue (#8572)
        runs = (
            paged(f"repos/{repo}/actions/workflows/{ids[name]}/runs?branch=main&status=completed", "workflow_runs", 1)
            if name in ids
            else []
        )
        run = latest_verdicts(runs).get(name)
        if not run:
            print(f"{title}: no completed non-cancelled main run in the last {len(runs)} runs of it")
            continue
        snap: dict[str, Any] = {
            "wf": run["name"], "conclusion": run["conclusion"], "event": run["event"], "sha": run["head_sha"],
            "run_url": run["html_url"], "via": "reconcile", "failed": [], "cancelled": [],
            "after_issue": run["updated_at"] > issue["created_at"], "issue": issue_text(repo, issue),
        }  # fmt: skip
        if run["conclusion"] == "failure":
            snap["failed"], snap["cancelled"] = run_legs(repo, run["id"])
            snap["report"] = report_of(repo, run["name"], run["id"])
        apply(repo, decide(snap), dry)
        if run["conclusion"] == "failure":
            reverify(repo, issue, run, snap["issue"]["text"], dry)


def active_workflows(repo: str) -> set[str]:
    """Names of the workflows with a run queued or in progress on main."""
    names: set[str] = set()
    for st in ("queued", "in_progress"):
        names |= {r["name"] for r in paged(f"repos/{repo}/actions/runs?branch=main&status={st}", "workflow_runs", 1)}
    return names


def reverify(repo: str, issue: dict[str, Any], run: dict[str, Any], text: str, dry: bool) -> None:
    if run["name"] in NO_REVERIFY:
        print(f"{run['name']}: no re-verify (it measures last night's runs)")
        return
    now = datetime.now(UTC).isoformat()
    ahead = gh("api", f"repos/{repo}/compare/{run['head_sha']}...main", "--jq", ".ahead_by")
    why = reverify_due(now, run, int(ahead or 0), run["name"] in active_workflows(repo), text)
    if why:
        print(f"{run['name']}: no re-verify ({why})")
        return
    print(f"{run['name']}: red {_hours(now, run['updated_at']):.0f} h, {ahead} newer commit(s) on main: dispatching it")
    if dry:
        return
    res = subprocess.run(  # noqa: S603
        ["gh", "workflow", "run", run["name"], "--repo", repo, "--ref", "main"],  # noqa: S607
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    if res.returncode:
        print(f"{run['name']}: dispatch refused: {res.stderr.strip()[:200]}")  # e.g. no workflow_dispatch trigger
        return
    gh(
        "api", f"repos/{repo}/issues/{issue['number']}/comments", "-f",
        f"body=Re-verifying: this stood red for {_hours(now, run['updated_at']):.0f} h and {ahead} commit(s) have landed "
        f"on main since the failing run, so {run['name']} was dispatched on main now instead of waiting for its next "
        f"scheduled run. The issue closes when that run is green (found by the next hourly reconcile).\n"
        f"{REVERIFY_MARK}{now} -->",
    )  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("event", "reconcile"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--repo", default=os.environ.get("REPO", "squid-protocol/gitgalaxy"))
    a = ap.parse_args()
    (cmd_event if a.cmd == "event" else cmd_reconcile)(a.repo, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
