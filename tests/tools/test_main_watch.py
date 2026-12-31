"""main_watch (#4859): decide() and the run selection, plus lint of the workflows that wire it."""

import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import main_watch as mw  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
URL = "https://github.com/x/y/actions/runs/101"
WF = "Full Suite Gate (All OS x Python)"


def snap(**kw):
    s = {"wf": WF, "conclusion": "failure", "event": "workflow_dispatch", "sha": "a" * 40, "run_url": URL,
         "via": "event", "failed": [], "cancelled": [], "after_issue": True, "issue": None}  # fmt: skip
    s.update(kw)
    return s


def issue(text="old"):
    return {"number": 4840, "text": text}


def test_failure_without_issue_opens_one():
    (a,) = mw.decide(snap())
    assert a["op"] == "create" and a["title"] == f"main is red: {WF}" and URL in a["body"]


def test_failure_with_issue_comments_once_per_run():
    (a,) = mw.decide(snap(issue=issue()))
    assert a["op"] == "comment" and a["number"] == 4840 and a["body"].startswith("Failed again (workflow_dispatch)")
    assert mw.decide(snap(issue=issue(f"opened for {URL}"))) == []  # already reported (event path or reconcile)


def test_success_closes_only_after_the_issue_was_opened():
    (a,) = mw.decide(snap(conclusion="success", issue=issue()))
    assert a["op"] == "close" and "Green again" in a["body"]
    assert mw.decide(snap(conclusion="success", issue=issue(), after_issue=False)) == []
    assert mw.decide(snap(conclusion="success")) == []  # nothing open: nothing to do


GREEN = f"Green again (workflow_dispatch) at `{'a' * 12}`: {URL}"


@pytest.mark.parametrize(
    "text",
    [
        f"**{WF}** failed on main (schedule) at `abc`: {URL}",  # the body main-watch opened it with
        f"opened for another run\nFailed again (push) at `abc`: {URL}",
        f"**{WF}** failed on main (push) at `abc`: {URL}\n\nEvery failed job lost its runner: rerun once. "
        "This issue closes when that rerun, or the next run, is green on main.",  # #8673's automatic rerun
        f"someone pasted {URL} and wrote Green again about it",
        f"{GREEN}7",  # another run whose id this one's id is a prefix of
    ],
)
@pytest.mark.parametrize("via", ["event", "reconcile"])
def test_a_green_rerun_closes_the_issue_that_lists_its_url_as_red(text, via):
    (a,) = mw.decide(snap(conclusion="success", issue=issue(text), via=via))  # #9981
    assert a["op"] == "close" and a["body"].startswith("Green again")


@pytest.mark.parametrize("text", [GREEN, f"opened for {URL}\n{GREEN} (found by reconcile)"])
def test_success_already_reported_is_not_closed_twice(text):
    assert mw.decide(snap(conclusion="success", issue=issue(text))) == []


def test_a_listed_url_still_needs_a_run_that_finished_after_the_issue():
    assert mw.decide(snap(conclusion="success", issue=issue(URL), after_issue=False)) == []


def test_the_close_comment_is_recognised_as_its_own_report():
    (a,) = mw.decide(snap(conclusion="success", issue=issue(URL)))
    assert mw.decide(snap(conclusion="success", issue=issue(f"{URL}\n{a['body']}"))) == []


def test_a_failure_is_not_repeated_for_a_listed_run_but_a_longer_run_id_is_another_run():
    assert mw.decide(snap(issue=issue(GREEN))) == []
    assert [a["op"] for a in mw.decide(snap(issue=issue(f"opened for {URL}7")))] == ["comment"]


def test_reconcile_says_so_in_the_comment():
    (a,) = mw.decide(snap(issue=issue(), via="reconcile"))
    assert "found by reconcile" in a["body"]


def test_cancelled_legs_are_distinguished():
    (a,) = mw.decide(snap(issue=issue(), failed=["m (win, 3.10)"], cancelled=["m (mac, 3.12)"]))
    assert "1 job(s) failed" in a["body"] and "1 more were cancelled" in a["body"]
    (b,) = mw.decide(snap(issue=issue(), cancelled=["m (mac, 3.12)", "m (mac, 3.10)"]))
    assert "No job failed on its own" in b["body"] and "not a verdict on the code" in b["body"]
    (c,) = mw.decide(snap(issue=issue(), failed=["m"]))
    assert "cancelled" not in c["body"]


def test_legs_split_jobs():
    jobs = [{"name": "a", "conclusion": "failure"}, {"name": "b", "conclusion": "timed_out"},
            {"name": "c", "conclusion": "cancelled"}, {"name": "d", "conclusion": "success"}]  # fmt: skip
    assert mw.legs(jobs) == (["a", "b"], ["c"])


def run(i, name=WF, conclusion="failure", event="schedule", branch="main"):
    return {"id": i, "name": name, "conclusion": conclusion, "event": event, "head_branch": branch}


def test_latest_verdicts_skips_cancelled_prs_and_other_branches():
    runs = [run(5, conclusion="cancelled"), run(4, conclusion="success"), run(3), run(9, branch="x"),
            run(8, event="pull_request"), run(7, name="Other", conclusion="success")]  # fmt: skip
    v = mw.latest_verdicts(runs)
    assert v[WF]["id"] == 4 and v["Other"]["id"] == 7


def test_latest_verdicts_takes_newest_by_id():
    assert mw.latest_verdicts([run(1, conclusion="success"), run(2)])[WF]["conclusion"] == "failure"


# --- infra reruns and re-verify -------------------------------------------------------------------------------------

LOST = "The hosted runner lost communication with the server. Anything in your workflow that terminates it..."


def test_infra_loss_is_read_from_the_annotations():
    assert mw.infra_loss(["x", LOST]) and mw.infra_loss(["The runner has received a shutdown signal."])
    assert not mw.infra_loss(["Process completed with exit code 1."]) and not mw.infra_loss([])


def test_rerun_only_when_every_failed_job_lost_its_runner_on_a_first_attempt():
    lost, real = ("det-mutation (3)", [LOST]), ("refresh", ["Process completed with exit code 1."])
    assert mw.rerun_wanted(1, [lost]) and mw.rerun_wanted(1, [lost, ("det-mutation (2)", [LOST])])
    assert not mw.rerun_wanted(1, [lost, real])  # one real failure: a person looks
    assert not mw.rerun_wanted(2, [lost])  # never a second retry
    assert not mw.rerun_wanted(1, [])  # only cancelled legs: nothing to rerun


EXIT = "Process completed with exit code 1."
HUNG = "The action 'Check out repository code' has timed out after 3 minutes."  # run 51941301348 (#12125)
FETCH = "INFRASTRUCTURE (not a code defect): 'mvn -B -q -U dependency:get' failed after 4 attempts (exit 1); re-run the job."
REFRESH = "Evidence Refresh"
# run 47834070193 (#10444): one Db2 shard could not fetch the driver; `db2` and `refresh` only summarise it
SHARD = ("db2 1/6", [EXIT, FETCH])
DB2 = ("db2", [EXIT, "a Db2 shard or the Db2 records failed, or the merged sweep broke the ratchet"])
SUMMARY = ("refresh", [EXIT, "a record's proof, the det sweep, the Db2 job or the blocker-feed leak scan failed"])


def test_a_network_fetch_that_gave_up_is_infra_in_ci_retrys_own_words():
    assert mw.infra_loss([EXIT, FETCH]) and mw.rerun_wanted(1, [SHARD])
    said = (REPO / "tests/tools/ci_retry.sh").read_text(encoding="utf-8")
    assert said.count("::error::INFRASTRUCTURE (not a code defect)") == 2  # both modes still emit the mark


def test_a_checkout_that_hung_to_its_step_timeout_is_rerun():
    leg = ("smoke-test (ubuntu-latest, 3.11)", [HUNG])
    assert mw.rerun_wanted(1, [leg])
    assert not mw.rerun_wanted(2, [leg])
    assert not mw.rerun_wanted(1, [leg, ("smoke-test (macos-latest, 3.11)", [EXIT])])


@pytest.mark.parametrize("step", ["Run tests", "Install dependencies", "Run python tests/tools/pr_gates.py"])
def test_a_step_that_runs_our_code_and_times_out_is_not_infra(step):
    assert not mw.infra_loss([f"The action '{step}' has timed out after 10 minutes."])


def test_every_fetch_only_step_in_the_workflows_reads_as_one_when_it_hangs():
    """GitHub names a step in the timeout annotation by `name:`, else `Run <uses>` / `Run <first line of run>`."""
    yaml = pytest.importorskip("yaml")
    fetch_only = re.compile(r"(actions/checkout|actions/setup-[\w-]+|gradle/actions/setup-gradle)@")
    wrong, seen = [], 0
    for path in sorted((REPO / ".github/workflows").glob("*.yml")):
        for job in (yaml.safe_load(path.read_text(encoding="utf-8")).get("jobs") or {}).values():
            for step in job.get("steps") or []:
                uses, script = step.get("uses", ""), step.get("run", "")
                if uses.startswith("./"):
                    continue
                name = step.get("name") or f"Run {uses or script.splitlines()[0]}"
                fetches = bool(fetch_only.match(uses))
                seen += fetches
                if mw.infra_loss([f"The action '{name}' has timed out after 3 minutes."]) != fetches:
                    wrong.append(f"{path.name}: {name}")
    assert seen > 100 and not wrong, wrong


@pytest.mark.parametrize(
    "jobs", [[SHARD, DB2, SUMMARY], [SUMMARY, DB2, SHARD], [("db2 records", [FETCH]), DB2, SUMMARY]]
)
def test_summary_jobs_over_a_flaked_db2_part_are_rerun(jobs):
    assert mw.rerun_wanted(1, jobs, REFRESH)
    assert not mw.rerun_wanted(2, jobs, REFRESH)  # never a second retry


@pytest.mark.parametrize(
    "jobs",
    [
        [DB2, SUMMARY],  # no failed part: the summary failed on its own (ratchet, leak scan)
        [SUMMARY],
        [SHARD, ("db2 2/6", [EXIT]), DB2, SUMMARY],  # one real shard among the flakes
        [SHARD, DB2, SUMMARY, ("sweep 2/5", [EXIT])],
        [SHARD, DB2, SUMMARY, ("records 1/5", [EXIT])],
        [SHARD, DB2, SUMMARY, ("det-mutation (1)", [EXIT])],
    ],
)
def test_a_real_failure_beside_the_flake_is_not_rerun(jobs):
    assert not mw.rerun_wanted(1, jobs, REFRESH)


def test_evidence_summary_names_apply_to_that_workflow_only():
    # elsewhere `db2` is a job with proofs of its own and `refresh` is any job at all
    assert not mw.rerun_wanted(1, [SHARD, DB2], "Equivalence E2E")
    assert not mw.rerun_wanted(1, [SHARD, SUMMARY], "Det Sweep")


@pytest.mark.parametrize(
    ("summary", "part"),
    [
        ("full-suite", "full-suite part 2/5"),
        ("ground-truth", "ground-truth part 1/3"),
        ("det", "shard 3/8"),
        ("equivalence-e2e", "db2"),
        ("crucible", "measure (shard 1/4)"),
        ("likeness-ratchet", "translate 1/4"),
    ],
)
def test_every_ci_digest_summary_over_a_flaked_part_is_rerun(summary, part):
    assert set(mw.ci_digest.PARTS) == {
        "full-suite",
        "ground-truth",
        "det",
        "equivalence-e2e",
        "crucible",
        "likeness-ratchet",
    }
    assert mw.rerun_wanted(1, [(part, [FETCH]), (summary, [EXIT])])
    assert not mw.rerun_wanted(1, [(part, [EXIT]), (summary, [EXIT])])


def test_the_rollup_map_names_jobs_evidence_refresh_has():
    text = (REPO / ".github/workflows/evidence-refresh.yml").read_text(encoding="utf-8")
    assert set(mw.ROLLUPS) == {REFRESH} and f"name: {REFRESH}\n" in text
    for job in (*mw.ROLLUPS[REFRESH], "db2-part"):
        assert f"\n  {job}:\n" in text, job
    assert "name: db2 ${{ matrix.part }}" in text


def test_the_event_path_reruns_the_flaked_evidence_run(monkeypatch):
    calls, applied = [], []
    for k, v in {"WF": REFRESH, "CONCLUSION": "failure", "EVENT": "schedule", "SHA": "a" * 40, "RUN_URL": URL,
                 "RUN_ID": "101", "RUN_ATTEMPT": "1"}.items():  # fmt: skip
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(mw, "open_issues", lambda repo: {})
    monkeypatch.setattr(mw, "reopen_candidate", lambda repo, wf, run_id: None)
    monkeypatch.setattr(mw, "run_legs", lambda repo, run_id: (["db2 1/6", "db2", "refresh"], []))
    monkeypatch.setattr(mw, "failed_jobs", lambda repo, run_id: [SHARD, DB2, SUMMARY])
    monkeypatch.setattr(mw, "apply", lambda repo, acts, dry: applied.extend(acts))
    monkeypatch.setattr(mw, "report_of", lambda repo, wf, run_id: "")
    monkeypatch.setattr(mw, "gh", lambda *args: calls.append(args))
    mw.cmd_event("x/y", False)
    assert [a["op"] for a in applied] == ["create"] and "rerun once" in applied[0]["body"]
    assert calls == [("api", "-X", "POST", "repos/x/y/actions/runs/101/rerun-failed-jobs")]


def test_a_retried_failure_says_so_in_the_issue():
    (a,) = mw.decide(snap(retry=True))
    assert a["op"] == "create" and "lost its runner" in a["body"] and "rerun once" in a["body"]
    (b,) = mw.decide(snap())
    assert "lost its runner" not in b["body"]


def test_reconcile_reads_the_workflows_own_runs_not_a_window_of_all_main_runs(monkeypatch):
    """#8572: the nightly's green run was invisible in the newest 300 runs of main, so its issue never closed."""
    asked, applied = [], []

    def fake_paged(path, key=None, limit=3):
        asked.append(path)
        if path.endswith("/actions/workflows"):
            return [{"name": WF, "id": 77}]
        return [{"id": 9, "name": WF, "conclusion": "success", "event": "schedule", "head_branch": "main",
                 "head_sha": "b" * 40, "html_url": URL, "updated_at": "2026-11-18T13:00:00Z"}]  # fmt: skip

    monkeypatch.setattr(mw, "paged", fake_paged)
    monkeypatch.setattr(
        mw, "open_issues", lambda repo: {f"main is red: {WF}": {"number": 8572, "created_at": "2026-11-17T14:00:00Z"}}
    )
    monkeypatch.setattr(mw, "issue_text", lambda repo, i: {"number": i["number"], "text": "old"})
    monkeypatch.setattr(mw, "apply", lambda repo, acts, dry: applied.extend(acts))
    mw.cmd_reconcile("x/y", True)
    assert any("/actions/workflows/77/runs?branch=main" in p for p in asked)
    assert [a["op"] for a in applied] == ["close"] and applied[0]["number"] == 8572
    applied.clear()  # #9981: the same when the green run is a rerun of the very run the issue lists as red
    monkeypatch.setattr(mw, "issue_text", lambda repo, i: {"number": i["number"], "text": f"failed on main: {URL}"})
    mw.cmd_reconcile("x/y", True)
    assert [a["op"] for a in applied] == ["close"]


def test_the_event_path_closes_on_a_green_second_attempt(monkeypatch):
    applied = []
    opened = {"number": 9981, "body": f"**{WF}** failed on main (workflow_dispatch) at `abc`: {URL}"}
    for key, value in {"WF": WF, "CONCLUSION": "success", "EVENT": "workflow_dispatch", "SHA": "a" * 40,
                       "RUN_URL": URL, "RUN_ID": "101", "RUN_ATTEMPT": "2"}.items():  # fmt: skip
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(mw, "open_issues", lambda repo: {f"main is red: {WF}": opened})
    monkeypatch.setattr(mw, "paged", lambda path, key=None, limit=3: [])  # no comments
    monkeypatch.setattr(mw, "apply", lambda repo, acts, dry: applied.extend(acts))
    mw.cmd_event("x/y", True)
    assert [(a["op"], a["number"]) for a in applied] == [("close", 9981)]


NOW = "2026-11-18T12:00:00+00:00"


def red(updated="2026-11-18T01:00:00Z", conclusion="failure"):
    return {"conclusion": conclusion, "updated_at": updated}


def test_reverify_is_due_for_an_old_red_with_newer_commits():
    assert mw.reverify_due(NOW, red(), 5, False, "") is None


@pytest.mark.parametrize(
    ("run", "ahead", "active", "text", "why"),
    [
        (red(conclusion="success"), 5, False, "", "green"),
        (red("2026-11-18T10:00:00Z"), 5, False, "", "under 4 h"),
        (red(), 0, False, "", "no new commit"),
        (red(), 5, True, "", "already queued"),
        (red(), 5, False, f"x {mw.REVERIFY_MARK}2026-11-18T05:00:00+00:00 -->", "within 12 h"),
    ],
)  # fmt: skip
def test_reverify_waits(run, ahead, active, text, why):
    assert why in mw.reverify_due(NOW, run, ahead, active, text)


def test_an_old_reverify_marker_does_not_block_another():
    assert mw.reverify_due(NOW, red(), 1, False, f"{mw.REVERIFY_MARK}2026-11-17T12:00:00+00:00 -->") is None


# --- an issue closed while its workflow was still red ------------------------------------------------------------------


def closed_issue(**kw):
    i = {"number": 9746, "title": f"main is red: {WF}", "state_reason": "completed",
         "created_at": "2026-11-17T06:00:00Z", "closed_at": "2026-11-18T07:00:00Z"}  # fmt: skip
    i.update(kw)
    return i


def green(updated, branch="main", event="schedule"):
    return {"updated_at": updated, "head_branch": branch, "event": event}


@pytest.mark.parametrize(
    ("issue_kw", "greens", "want"),
    [
        ({}, [], True),  # closed by a PR or by hand, never green
        ({}, [green("2026-11-16T00:00:00Z")], True),  # the only green is older than the red
        ({}, [green("2026-11-17T09:00:00Z", branch="x"), green("2026-11-17T09:00:00Z", event="pull_request")], True),
        ({}, [green("2026-11-18T06:59:00Z")], False),  # main-watch closed it on this run
        ({}, [green("2026-11-18T09:00:00Z")], False),  # a PR closed it and the fix then proved out
        ({"state_reason": "not_planned"}, [], False),
        ({"closed_at": "2026-11-10T07:00:00Z"}, [], False),  # closed too long ago
    ],
)  # fmt: skip
def test_closed_while_red(issue_kw, greens, want):
    assert mw.closed_while_red(NOW, closed_issue(**issue_kw), greens) is want


def test_a_failure_reopens_the_issue_closed_while_red():
    (a,) = mw.decide(snap(reopen=9746))
    assert a["op"] == "reopen" and a["number"] == 9746 and URL in a["body"] and "Reopened" in a["body"]
    (b,) = mw.decide(snap(issue=issue(), reopen=9746))
    assert b["op"] == "comment" and b["number"] == 4840  # an open issue wins
    assert mw.decide(snap(conclusion="success", reopen=9746)) == []


@pytest.mark.parametrize(
    ("closed", "greens", "op"),
    [
        ([closed_issue()], [], "reopen"),
        ([closed_issue()], [green("2999-01-01T00:00:00Z")], "create"),
        ([closed_issue(title="main is red: Other"), closed_issue(pull_request={})], [], "create"),
        ([], [], "create"),
    ],
)  # fmt: skip
def test_event_reopens_or_creates(monkeypatch, closed, greens, op):
    for k, v in {"WF": WF, "CONCLUSION": "failure", "EVENT": "schedule", "SHA": "a" * 40, "RUN_URL": URL,
                 "RUN_ID": "101", "RUN_ATTEMPT": "1"}.items():  # fmt: skip
        monkeypatch.setenv(k, v)
    for c in closed:
        c["closed_at"] = datetime.now(UTC).isoformat()
    applied = []
    monkeypatch.setattr(mw, "open_issues", lambda repo: {})
    monkeypatch.setattr(mw, "run_legs", lambda repo, i: ([], []))
    monkeypatch.setattr(mw, "failed_jobs", lambda repo, i: [])
    monkeypatch.setattr(mw, "gh", lambda *a: {"workflow_id": 77})
    monkeypatch.setattr(mw, "paged", lambda path, *a, **k: greens if "/workflows/77/runs" in path else closed)
    monkeypatch.setattr(mw, "apply", lambda repo, acts, dry: applied.extend(acts))
    mw.cmd_event("x/y", True)
    assert [a["op"] for a in applied] == [op]


def test_apply_reopen_opens_the_issue_then_comments(monkeypatch):
    calls = []
    monkeypatch.setattr(mw, "gh", lambda *a: calls.append(a))
    mw.apply("x/y", [{"op": "reopen", "number": 9746, "body": "b"}], False)
    assert calls == [
        ("api", "-X", "PATCH", "repos/x/y/issues/9746", "-f", "state=open"),
        ("api", "repos/x/y/issues/9746/comments", "-f", "body=b"),
    ]


# --- the workflows ----------------------------------------------------------------------------------------------------


def read(name):
    return (REPO / ".github" / "workflows" / name).read_text(encoding="utf-8")


def test_main_watch_checks_out_main_only_and_has_reconcile():
    wf = read("main-watch.yml")
    assert re.search(r"ref:\s*main\b", wf) and "persist-credentials: false" in wf
    assert "schedule:" in wf and "reconcile" in wf and "head.sha" not in wf.replace("workflow_run.head_sha", "")


def test_post_merge_dispatches_with_a_token_whose_runs_trigger():
    """A dispatch with the workflow's own GITHUB_TOKEN starts no run; the squid-shepherd App's token does, with the PAT
    as the fallback when the mint fails (promoter-bot#64: the App has its own API quota)."""
    wf = read("post-merge.yml")
    assert "DISPATCH_TOKEN: ${{ steps.app-token.outputs.token || secrets.AUTOMATION_PAT }}" in wf
    assert "run: python3 tests/tools/post_merge_dispatch.py" in wf  # #5136: the dispatch rule moved into the script
    script = (REPO / "tests" / "tools" / "post_merge_dispatch.py").read_text(encoding="utf-8")
    assert 'GH_TOKEN=os.environ.get("DISPATCH_TOKEN")' in script and '"gh", "workflow", "run"' in script


def test_a_cancelled_leg_says_how_long_it_ran():
    jobs = [
        {"name": "mac 3", "conclusion": "cancelled", "started_at": "2026-10-10T20:44:16Z",
         "completed_at": "2026-10-10T21:29:35Z"},
        {"name": "old", "conclusion": "cancelled"},  # no timestamps: the bare name
    ]  # fmt: skip
    assert mw.legs(jobs) == ([], ["mac 3 after 45 min", "old"])


def test_a_cancelled_leg_with_no_steps_never_got_a_runner_8673():
    jobs = [
        {"name": "mac", "conclusion": "cancelled", "started_at": "2026-11-19T14:11:06Z",
         "completed_at": "2026-11-19T14:26:07Z", "steps": []},
        {"name": "hung", "conclusion": "cancelled", "started_at": "2026-11-19T14:11:06Z",
         "completed_at": "2026-11-19T14:26:07Z", "steps": [{"name": "x", "conclusion": "cancelled"}]},
        {"name": "old", "conclusion": "cancelled"},  # no steps key: unknown, not claimed
    ]  # fmt: skip
    _, cancelled = mw.legs(jobs)
    assert cancelled == ["mac after 15 min" + mw.NO_RUNNER, "hung after 15 min", "old"]
    only = mw.legs_note([], cancelled[:1])
    assert "never got a runner" in only and "rerun" in only and "hang:" not in only
    assert "a hang: compare" in mw.legs_note([], cancelled)  # mixed: the hang caveat stays
    assert "a hang: compare" in mw.legs_note([], cancelled[1:2])
    assert "never got a runner" in mw.legs_note(["f"], cancelled[:1])  # failed + starved: names the leg


def test_main_watch_may_rerun_and_dispatch():
    """The rerun (event path) and the dispatch (reconcile) both need actions: write; the rerun reads the attempt."""
    wf = read("main-watch.yml")
    assert wf.count("actions: write") == 2 and "actions: read" not in wf
    assert "RUN_ATTEMPT: ${{ github.event.workflow_run.run_attempt }}" in wf


def _on(doc):
    return doc.get("on", doc.get(True)) or {}  # PyYAML reads the bare key `on` as True


def _runs_on_main(trigger):
    """True when the workflow's `on:` block can produce a run whose head branch is main."""
    if "schedule" in trigger or "workflow_dispatch" in trigger:
        return True
    push = trigger.get("push")
    if push is None:
        return False
    branches = (push or {}).get("branches")
    if branches is None:
        return not (push or {}).get("tags")  # tags-only push never runs on the main branch
    return "main" in branches


def test_every_watched_workflow_exists_and_runs_on_main():
    """Main Watch must not subscribe to a workflow that cannot complete on main (each such event is a wasted run)."""
    yaml = pytest.importorskip("yaml")
    by_name = {}
    for p in sorted((REPO / ".github" / "workflows").glob("*.yml")):
        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        by_name[doc.get("name", p.stem)] = (p.name, doc)
    watched = _on(yaml.safe_load(read("main-watch.yml")))["workflow_run"]["workflows"]
    assert watched, "main-watch.yml lists no workflows"
    assert len(watched) == len(set(watched)), "a workflow is listed twice"
    for name in watched:
        assert name in by_name, f"{name!r} is not the `name:` of any workflow file"
        fname, doc = by_name[name]
        assert _runs_on_main(_on(doc)), f"{fname} ({name!r}) never runs on main (no main push, schedule or dispatch)"
        assert "workflow_run" not in _on(doc), f"{fname} is itself a workflow_run consumer: Main Watch would loop"


def test_a_never_acquired_cancelled_leg_is_a_runner_loss_8673(monkeypatch):
    notacq = "The job was not acquired by Runner of type hosted even after multiple attempts"
    assert mw.infra_loss([notacq])
    jobs = [
        {"id": 1, "name": "mac 3.11", "conclusion": "cancelled"},
        {"id": 2, "name": "hang", "conclusion": "cancelled"},
        {"id": 3, "name": "ok", "conclusion": "success"},
        {"id": 4, "name": "real", "conclusion": "failure"},
    ]
    notes = {
        1: [notacq],
        2: ["The job exceeded the maximum execution time"],
        4: ["Process completed with exit code 1."],
    }
    monkeypatch.setattr(mw, "paged", lambda *a, **k: jobs)
    monkeypatch.setattr(mw, "gh", lambda *a: [{"message": m} for m in notes[int(a[1].split("/")[4])]])
    got = mw.failed_jobs("x/y", 5)
    assert [n for n, _ in got] == ["mac 3.11", "real"]  # the hang is not a runner loss
    assert not mw.rerun_wanted(1, got)  # a real failure beside it: a person looks
    assert mw.rerun_wanted(1, got[:1])
    assert not mw.rerun_wanted(1, [])


# --- #11156: a push run that skips the nightly tests does not end a red from the fuller run ------------------------

MGT = "Mainframe Ground Truth"


def green(event, text, wf=MGT):
    return mw.decide(snap(wf=wf, conclusion="success", event=event, issue=issue(text)))


@pytest.mark.parametrize(
    "text",
    [
        f"**{MGT}** failed on main (schedule) at `abc`: u",
        f"**{MGT}** failed on main (workflow_dispatch) at `abc`: u",
        f"**{MGT}** failed on main (push) at `abc`: u\nFailed again (schedule) at `def`: v",
        f"**{MGT}** failed on main (schedule) at `abc`: u\nFailed again (push) at `def`: v",
    ],
)
def test_a_push_green_leaves_a_nightly_red_open(text):
    assert green("push", text) == []
    for event in ("schedule", "workflow_dispatch"):
        assert [a["op"] for a in green(event, text)] == ["close"]


def test_a_push_green_still_ends_a_push_red():
    text = f"**{MGT}** failed on main (push) at `abc`: u\nFailed again (push) at `def`: v"
    assert [a["op"] for a in green("push", text)] == ["close"]


def test_other_workflows_close_on_any_green():
    assert [a["op"] for a in green("push", f"**{WF}** failed on main (schedule) at `abc`: u", wf=WF)] == ["close"]


def test_the_issue_text_the_watcher_writes_is_recognised():
    (opened,) = mw.decide(snap(wf=MGT, event="schedule"))
    (again,) = mw.decide(snap(wf=MGT, event="schedule", issue=issue()))
    assert green("push", opened["body"]) == [] and green("push", again["body"]) == []


def test_the_push_runs_fewer_workflows_exist():
    names = {
        line.split(":", 1)[1].strip().strip("\"'")
        for p in (REPO / ".github/workflows").glob("*.yml")
        for line in p.read_text(encoding="utf-8").splitlines()
        if line.startswith("name:")
    }
    assert set(mw.PUSH_RUNS_FEWER) <= names


REPORT = "| job | `Smoke / part #/#` | 36 min | 80 min |"


def test_a_job_hands_its_own_report_to_the_issue():
    """CI time watch names what slowed down in an error annotation titled with its workflow's name."""
    notes = [
        {"title": "", "message": "Process completed with exit code 1."},
        {"title": "CI time watch", "message": REPORT},
        {"title": "another tool", "message": "x"},
    ]
    assert mw.own_report("CI time watch", notes) == REPORT and mw.own_report(WF, notes) == ""
    assert len(mw.own_report("w", [{"title": "w", "message": "x" * 99_999}])) == mw.REPORT_MAX
    (a,) = mw.decide(snap(report=REPORT))
    assert a["op"] == "create" and REPORT in a["body"]
    (a,) = mw.decide(snap(report=REPORT, issue=issue()))
    assert a["op"] == "comment" and REPORT in a["body"]
    assert "None" not in mw.decide(snap(report=""))[0]["body"]


def test_a_watch_of_last_nights_runs_is_not_dispatched_again(monkeypatch, capsys):
    monkeypatch.setattr(mw, "gh", lambda *a: pytest.fail(f"asked GitHub: {a}"))
    mw.reverify("o/r", {"number": 1}, {"name": "CI time watch", "head_sha": "a", "updated_at": ""}, "", False)
    assert "no re-verify" in capsys.readouterr().out
