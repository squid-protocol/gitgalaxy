"""pr_ship.py: a pushed draft is marked ready only once its runs are registered, and nothing is ever merged or labelled."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_ship as ship

SHA, OLD = "a" * 40, "b" * 40


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, s):
        self.now += s


def _pr(sha=OLD, ref="topic", labels=(), draft=True, state="open"):
    return {"number": 7, "state": state, "draft": draft, "head": {"ref": ref, "sha": sha},
            "labels": [{"name": x} for x in labels]}  # fmt: skip


def _git(calls, branch="topic", dirty=""):
    said = {"rev-parse --abbrev-ref HEAD": branch, "rev-parse HEAD": SHA, "status --porcelain": dirty}

    def run(argv):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, said.get(" ".join(argv[1:]), ""), "")

    return run


def test_push_is_never_forced_and_goes_to_the_prs_own_branch():
    calls = []
    assert ship.push(_pr(), _git(calls)) == SHA
    assert calls[-1] == ["git", "push", "origin", "HEAD:refs/heads/topic"]
    calls.clear()
    ship.push(_pr(sha=SHA), _git(calls))  # already there: nothing to push
    assert not any("push" in c for c in calls)


def test_an_engine_change_without_a_local_pass_is_not_pushed():
    calls = []
    with pytest.raises(ship.Refused, match="no local pass"):
        ship.push(_pr(), _git(calls), lambda _run: "no local pass for: doom-1")
    assert not any("push" in c for c in calls)
    assert (
        ship.push(_pr(sha=SHA), _git(calls), lambda _run: "no local pass") == SHA
    )  # nothing to push: nothing to check


def test_a_pr_approved_for_merge_is_not_pushed_under_its_label():
    calls = []
    with pytest.raises(ship.Refused, match="shepherd:merge"):
        ship.push(_pr(labels=["shepherd:merge"]), _git(calls))
    assert not any("push" in c for c in calls)


@pytest.mark.parametrize(
    ("pr", "git"),
    [
        (_pr(), {"branch": "other"}),
        (_pr(), {"dirty": " M x.py"}),
        (_pr(ref="main"), {"branch": "main"}),
        (_pr(state="closed"), {}),
    ],
)
def test_a_wrong_branch_a_dirty_tree_main_and_a_closed_pr_are_refused(pr, git):
    calls = []
    with pytest.raises(ship.Refused):
        ship.push(pr, _git(calls, **git))
    assert not any("push" in c for c in calls)


def test_waits_for_the_new_head_and_a_stable_set_of_runs():
    heads = iter([OLD, SHA, SHA, SHA])
    counts = iter([9, 12, 12])  # not read while the head is still the old one
    api = lambda path: {"total_count": next(counts)} if "actions/runs" in path else _pr(sha=next(heads))  # noqa: E731
    clock = Clock()
    ship.await_runs(api, 7, SHA, 100, 5, clock)
    assert clock.now == 15 and next(heads, None) is None


def test_no_registered_runs_times_out_instead_of_marking_ready():
    api = lambda path: {"total_count": 0} if "actions/runs" in path else _pr(sha=SHA)  # noqa: E731
    with pytest.raises(TimeoutError):
        ship.await_runs(api, 7, SHA, 20, 5, Clock())


def _checks(**kw):
    return {"passed": [], "failed": [], "pending": [], "neutral": [], **kw}


@pytest.mark.parametrize(
    ("checks", "code"),
    [
        (_checks(passed=["a"], neutral=["b (skipped)"]), 0),
        (_checks(passed=["a"], failed=["b (failure)"], pending=["c (queued)"]), 1),
        (_checks(passed=["a"], failed=["b (cancelled)"], pending=["c (queued)"]), None),
        (_checks(passed=["a"], failed=["b (cancelled)"]), 3),
        (_checks(), None),  # nothing has reported yet: not green
    ],
)
def test_a_cancelled_run_is_not_a_failure_and_no_checks_is_not_green(checks, code):
    assert ship.verdict(checks)[0] == code


def _watch(reads, deadline=1000):
    it, said = iter(reads), []
    code = ship.watch(lambda: next(it), SHA, deadline, 60, said.append, Clock())
    return code, said


def test_green_must_hold_for_two_reads():
    green, part = _checks(passed=["a"]), _checks(passed=["a"], pending=["rollup (queued)"])
    reads = [{"head_sha": SHA, "checks": c} for c in (green, part, green, green)]
    assert _watch(reads)[0] == 0


def test_a_moved_head_stops_the_watch_and_time_runs_out():
    assert _watch([{"head_sha": OLD, "checks": _checks(passed=["a"])}])[0] == 2
    assert _watch([{"head_sha": SHA, "checks": _checks(pending=["a (queued)"])}], deadline=0)[0] == 4


def test_a_held_pr_is_left_alone(monkeypatch):
    calls = []
    api = lambda path: {"total_count": 3} if "actions/runs" in path else _pr(sha=SHA, labels=["shepherd:reapprove"])  # noqa: E731
    monkeypatch.setattr(ship.time, "sleep", lambda s: None)
    assert ship.main(["7"], api, _git(calls)) == 2
    assert not any(c[0] == "gh" for c in calls)


def test_the_only_change_it_makes_on_github_is_ready(monkeypatch):
    calls = []
    api = lambda path: {"total_count": 3} if "actions/runs" in path else _pr(sha=SHA)  # noqa: E731
    monkeypatch.setattr(ship.time, "sleep", lambda s: None)
    assert ship.main(["7", "--no-watch"], api, _git(calls)) == 0
    assert [c for c in calls if c[0] == "gh"] == [["gh", "pr", "ready", "7", "-R", ship.pr_check.REPO_SLUG]]


def test_a_failed_read_is_tried_again_and_is_never_a_failed_check(monkeypatch):
    """PR #11791: one dropped connection ended the watch with exit 1, the code of a failed check."""
    monkeypatch.setattr(ship.time, "sleep", lambda s: None)
    left = [2]

    def flaky(path):
        if left[0]:
            left[0] -= 1
            raise SystemExit("gh api failed: check your internet connection")
        return {"total_count": 3} if "actions/runs" in path else _pr(sha=SHA)

    assert ship.main(["7", "--no-watch"], flaky, _git([])) == 0

    def down(path):
        raise SystemExit("gh api failed: check your internet connection")

    assert ship.main(["7", "--watch-only"], down, _git([])) == 5


def _checks(failed=(), pending=(), passed=("det",)):
    return {"failed": list(failed), "pending": list(pending), "passed": list(passed), "neutral": []}


def test_an_owed_prs_golden_checks_are_red_on_purpose_and_no_other_is():
    # as pr_check names a red check: with its conclusion (#12643)
    golden = ["crucible-audit (full-precision) (failure)", "shard 2 (1675695 LOC) (failure)"]
    code, text = ship.verdict(_checks(golden, ["ci-gate"]), owed=True)
    assert code == 0 and "2 golden check(s) wait" in text
    assert ship.verdict(_checks(golden, ["ci-gate"]))[0] == 1
    assert ship.verdict(_checks([*golden, "full-suite (failure)"]), owed=True)[0] == 1
    assert ship.verdict(_checks(["crucible-audit (full-precision) (timed_out)"]), owed=True)[0] == 1
    assert ship.verdict(_checks(golden, ["full-suite"]), owed=True)[0] is None
