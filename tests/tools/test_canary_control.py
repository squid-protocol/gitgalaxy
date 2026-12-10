"""#7155 part 2: the canary catalog is safe and names real gates, and the opener refuses anything but a canary/ branch."""

import ast
import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import canary_control as cc  # noqa: E402
import gate_controls as gc  # noqa: E402

WORKFLOW = TOOLS.parents[1] / ".github" / "workflows" / "canary-control.yml"


def test_the_shipped_catalog_is_safe_and_names_real_gates():
    assert cc.problems() == []


def test_each_unsafe_shape_is_named():
    bad = (
        cc.Defect("wf", ".github/workflows/x.yml", "", ("mypy-audit",), "w"),
        cc.Defect("up", "../outside.py", "", ("mypy-audit",), "w"),
        cc.Defect("exists", "tests/tools/canary_control.py", "", ("mypy-audit",), "w"),
        cc.Defect("ghost", "gitgalaxy/new_canary_x.py", "", ("no-such-gate",), "w"),
        cc.Defect("none", "gitgalaxy/new_canary_y.py", "", (), "w"),
        cc.Defect("pub", "tools/publish.yml", "", ("mypy-audit",), "w"),
    )
    out = cc.problems(bad)
    for key, word in (
        ("wf:", "workflow"),
        ("up:", "leaves"),
        ("exists:", "already exists"),
        ("ghost:", "no gate named"),
        ("none:", "no gate to go red"),
        ("pub:", "workflow"),
    ):
        assert any(p.startswith(key) and word in p for p in out), (key, out)
    twice = (cc.DEFECTS[0], cc.DEFECTS[0])
    assert any("planted twice" in p for p in cc.problems(twice))


def test_the_plan_lists_every_gate_that_must_go_red_once():
    p = cc.plan()
    assert p["must_go_red"] == sorted(set(p["must_go_red"]))
    assert {g for d in cc.DEFECTS for g in d.red} == set(p["must_go_red"])
    assert {g.name for g in gc.GATES} >= set(p["must_go_red"])


def test_the_pr_body_carries_a_parseable_expectation_and_a_do_not_merge_note():
    body = cc.pr_body()
    m = re.search(rf"<!-- {cc.MARKER} (\{{.*\}}) -->", body)
    assert m and json.loads(m.group(1)) == cc.plan()
    assert "do not merge" in body


def test_a_non_canary_branch_is_refused_and_a_dry_run_changes_nothing(capsys, monkeypatch):
    monkeypatch.setattr(cc.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran a command")))
    assert cc.open_pr("feature/x") == 2
    assert cc.open_pr("main", dry_run=True) == 2
    assert cc.open_pr("canary/20261122T0000Z", dry_run=True) == 0
    assert "must_go_red" in capsys.readouterr().out


def test_branch_names_are_canary_prefixed():
    assert cc.branch_name(datetime(2026, 11, 22, 3, 17, tzinfo=UTC)) == "canary/20261122T0317Z"


def test_plant_writes_only_the_catalog_files(tmp_path):
    paths = cc.plant(tmp_path)
    assert paths == [d.path for d in cc.DEFECTS]
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()) == sorted(paths)


def test_the_workflow_only_opens_a_pr_never_merges_and_has_no_pr_trigger():
    text = WORKFLOW.read_text(encoding="utf-8")
    doc = yaml.safe_load(text)
    on = doc.get(True) or doc.get("on")
    assert set(on) == {"schedule", "workflow_dispatch"}
    assert "merge" not in re.sub(r"#.*", "", text).lower().replace("never merge", "")
    assert "shepherd:" not in text
    assert doc["permissions"] == {"contents": "read"}


def _run(name, conclusion="success", status="completed"):
    return {
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "started_at": "2026-11-22T03:20:00Z",
        "completed_at": "2026-11-22T03:22:05Z",
    }


HOUR = cc.timedelta(hours=1)


def test_every_red_gate_has_a_check_and_the_clean_pr_expects_nothing():
    assert {g for d in cc.DEFECTS for g in d.red} <= set(cc.CHECK_OF)
    assert cc.problems(cc.CLEAN_SET, clean=True) == []
    assert cc.plan(cc.CLEAN_SET)["kind"] == "clean" and cc.plan(cc.CLEAN_SET)["must_go_red"] == []


def test_a_gate_that_went_red_is_red_with_its_seconds():
    expect = {"must_go_red": ["mypy-audit", "full-suite"]}
    runs = [_run("mypy-audit", "failure"), _run("full-suite part 2/4", "failure"), _run("full-suite part 1/4")]
    r = cc.evaluate(expect, runs, age=5 * HOUR)
    assert [x["verdict"] for x in r["rows"]] == ["red", "red"]
    assert r["rows"][0]["seconds"] == 125 and r["misses"] == [] and r["settled"]


def test_a_green_skipped_or_absent_gate_is_a_miss_once_settled():
    expect = {"must_go_red": ["mypy-audit", "doc-refs-audit", "full-suite"]}
    runs = [_run("mypy-audit"), _run("Small audits", "skipped")]
    r = cc.evaluate(expect, runs, age=cc.MAX_AGE)
    assert r["misses"] == ["mypy-audit", "doc-refs-audit", "full-suite"]
    assert not cc.evaluate(expect, runs, age=HOUR)["misses"] == r["misses"]  # a missing run is pending while young


def test_every_check_of_name_matches_a_real_workflow_job():
    # #10440: folding doc-refs-audit into `Small audits` silently blinded the canary when CHECK_OF kept the old name.
    workflows_dir = Path(__file__).resolve().parents[2] / ".github" / "workflows"
    wf_text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(workflows_dir.glob("*.yml")))
    for gate, check in cc.CHECK_OF.items():
        assert f"name: {check}" in wf_text or f"\n  {check}:" in wf_text, f"{gate} -> {check!r} not in any workflow"


def test_an_unfinished_check_leaves_the_pr_open_until_it_is_old():
    expect = {"must_go_red": ["mypy-audit"]}
    runs = [_run("mypy-audit", None, "in_progress")]
    assert cc.evaluate(expect, runs, age=HOUR)["settled"] is False
    old = cc.evaluate(expect, runs, age=cc.MAX_AGE)
    assert old["settled"] and old["misses"] == ["mypy-audit"]


def test_the_name_match_is_not_a_loose_substring():
    expect = {"must_go_red": ["mypy-audit"]}
    r = cc.evaluate(expect, [_run("mypy-audit-extra", "failure")], age=cc.MAX_AGE)
    assert r["misses"] == ["mypy-audit"]


def test_a_red_check_on_the_clean_pr_is_a_false_alarm_but_the_hold_is_not():
    expect = {"kind": "clean", "must_go_red": []}
    r = cc.evaluate(expect, [_run("ruff-audit", "failure"), _run("ci-gate", "failure"), _run("det")], age=5 * HOUR)
    assert r["false_alarms"] == ["ruff-audit"]
    assert "False alarms" in cc.render(r) and "ruff-audit" in cc.render(r)


def test_settle_skips_a_pr_that_is_not_a_marked_canary(monkeypatch):
    monkeypatch.setattr(cc, "_gh", lambda *a, **k: (_ for _ in ()).throw(AssertionError("touched a PR")))
    base = {"number": 1, "createdAt": "2026-11-22T03:00:00Z", "headRefOid": "abc"}
    assert cc.settle({**base, "headRefName": "feature/x", "body": cc.pr_body()}) == "skipped"


def test_a_canary_pr_without_its_marker_is_closed_with_a_comment(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _fake_gh(calls, []))
    pr = {"number": 3, "headRefName": "canary/x", "headRefOid": "abc", "createdAt": "2026-11-22T03:00:00Z", "body": "x"}
    assert cc.settle(pr) == "closed"
    assert [c[:2] for c in calls] == [("pr", "comment"), ("pr", "close")]
    calls.clear()
    assert cc.settle(pr, dry_run=True) == "dry-run" and calls == []


def _orphan_gh(calls, refs, delete_rc=0):
    class R:
        def __init__(self, rc=0, out=""):
            self.returncode, self.stdout, self.stderr = rc, out, "boom"

    def gh(*args, check=True):
        calls.append(args)
        if args[0] == "api" and "DELETE" in args:
            return R(delete_rc)
        if args[0] == "api":
            return R(out="\n".join(refs))
        return R()

    return gh


def test_an_orphan_canary_branch_is_deleted_and_an_open_prs_branch_is_kept(monkeypatch):
    calls = []
    refs = ["refs/heads/canary/old", "refs/heads/canary/live", "refs/heads/canaryx/no"]
    monkeypatch.setattr(cc, "_gh", _orphan_gh(calls, refs))
    assert cc.sweep_orphans({"canary/live"}) == ["orphan-deleted"]
    deletes = [c for c in calls if "DELETE" in c]
    assert len(deletes) == 1 and deletes[0][-1].endswith("heads/canary/old")


def test_a_dry_run_sweep_deletes_nothing_and_a_failed_delete_raises_an_issue(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _orphan_gh(calls, ["refs/heads/canary/old"]))
    assert cc.sweep_orphans(set(), dry_run=True) == ["orphan:canary/old"]
    assert not any("DELETE" in c for c in calls)
    calls.clear()
    monkeypatch.setattr(cc, "_gh", _orphan_gh(calls, ["refs/heads/canary/old"], delete_rc=1))
    assert cc.sweep_orphans(set()) == ["orphan-delete-failed"]
    assert any(c[:2] == ("issue", "create") and "priority: high" in c for c in calls)


def test_results_exits_nonzero_when_an_orphan_cannot_be_deleted(monkeypatch, capsys):
    calls = []
    out = _orphan_gh(calls, ["refs/heads/canary/old"], delete_rc=1)

    def gh(*args, check=True):
        r = out(*args, check=check)
        if args[:2] == ("pr", "list"):
            r.stdout = "[]"
        return r

    monkeypatch.setattr(cc, "_gh", gh)
    assert cc.results() == 1


def _fake_gh(calls, runs, close_rc=0):
    class R:
        def __init__(self, rc=0, out=""):
            self.returncode, self.stdout, self.stderr = rc, out, "boom"

    def gh(*args, check=True):
        calls.append(args)
        if args[0] == "api":
            return R(out="\n".join(json.dumps(r) for r in runs))
        return R(close_rc if args[:2] == ("pr", "close") else 0)

    return gh


def test_settle_comments_raises_the_miss_issue_then_closes_and_deletes(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _fake_gh(calls, [_run("mypy-audit")]))
    pr = {
        "number": 7,
        "headRefName": "canary/x",
        "headRefOid": "abc",
        "createdAt": "2020-01-01T00:00:00Z",
        "body": cc.pr_body(),
    }
    assert cc.settle(pr) == "closed"
    kinds = [c[:2] for c in calls]
    assert ("pr", "comment") in kinds and ("issue", "create") in kinds
    issue = next(c for c in calls if c[:2] == ("issue", "create"))
    assert "priority: high" in issue
    assert ("pr", "close", "7", "--delete-branch") == next(c for c in calls if c[:2] == ("pr", "close"))
    assert not any("merge" in c or "edit" in c for c in calls)


def _pr(body):
    return {
        "number": 9,
        "headRefName": "canary/x",
        "headRefOid": "abc",
        "createdAt": "2020-01-01T00:00:00Z",
        "body": body,
    }


def test_every_gate_that_stays_green_gets_its_own_priority_high_issue(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _fake_gh(calls, []))
    assert cc.settle(_pr(cc.pr_body())) == "closed"
    titles = [c[3] for c in calls if c[:2] == ("issue", "create")]
    gates = [g for d in cc.DEFECTS for g in d.red]
    assert len(titles) == len(gates) > 0
    assert all(any(f" {g} " in t for t in titles) for g in gates)
    assert all("priority: high" in c for c in calls if c[:2] == ("issue", "create"))


def test_a_blind_gate_with_an_open_issue_gets_a_comment_not_a_duplicate(monkeypatch):
    calls = []
    base = _fake_gh(calls, [])

    def gh(*args, check=True):
        r = base(*args, check=check)
        if args[:2] == ("issue", "list"):
            r.stdout = json.dumps(
                [{"number": 5, "title": "Canary miss: gate mypy-audit stayed green on a planted defect"}]
            )
        return r

    monkeypatch.setattr(cc, "_gh", gh)
    assert cc.settle(_pr(cc.pr_body((cc.DEFECTS[2],)))) == "closed"
    assert any(c[:3] == ("issue", "comment", "5") for c in calls)
    assert not any(c[:2] == ("issue", "create") for c in calls)


def test_an_issue_that_cannot_be_raised_leaves_the_pr_open_and_exits_nonzero(monkeypatch):
    calls = []
    base = _fake_gh(calls, [])

    def gh(*args, check=True):
        r = base(*args, check=check)
        if args[:2] == ("issue", "create"):
            r.returncode = 1
        if args[:2] == ("pr", "list"):
            r.stdout = json.dumps([_pr(cc.pr_body((cc.DEFECTS[2],)))])
        if args[:3] == ("api", "--paginate", "repos/{owner}/{repo}/git/matching-refs/heads/canary/"):
            r.stdout = ""
        return r

    monkeypatch.setattr(cc, "_gh", gh)
    assert cc.settle(_pr(cc.pr_body((cc.DEFECTS[2],)))) == "issue-failed"
    assert not any(c[:2] == ("pr", "close") for c in calls)
    assert cc.results() == 1


def test_a_gate_that_went_red_raises_no_issue(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _fake_gh(calls, [_run("mypy-audit", "failure")]))
    assert cc.settle(_pr(cc.pr_body((cc.DEFECTS[2],)))) == "closed"
    assert not any(c[:2] == ("issue", "create") for c in calls)


def test_a_close_that_fails_raises_an_issue_and_a_nonzero_exit(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _fake_gh(calls, [_run("mypy-audit", "failure")], close_rc=1))
    body = cc.pr_body((cc.DEFECTS[2],))
    pr = {
        "number": 8,
        "headRefName": "canary/x",
        "headRefOid": "abc",
        "createdAt": "2020-01-01T00:00:00Z",
        "body": body,
    }
    assert cc.settle(pr) == "close-failed"
    assert any(c[:2] == ("issue", "create") and "did not close" in c[3] for c in calls)


def test_the_tool_and_workflow_never_merge_or_label():
    src = Path(cc.__file__).read_text(encoding="utf-8")
    assert '"merge"' not in src and '"--add-label"' not in src
    text = WORKFLOW.read_text(encoding="utf-8")
    doc = yaml.safe_load(text)
    assert set(doc["jobs"]) == {"control"}
    assert doc["permissions"] == {"contents": "read"}


def _area(path: str) -> tuple[str, str]:
    p = Path(path)
    return p.parts[0] if p.parts[0] != "tests" else "/".join(p.parts[:2]), p.suffix


def test_the_clean_set_reaches_every_area_a_defect_reaches():
    assert {_area(d.path) for d in cc.DEFECTS} <= {_area(d.path) for d in cc.CLEAN_SET}
    assert all(d.red == () for d in cc.CLEAN_SET)


def test_the_clean_twins_are_valid_python_and_a_live_link(tmp_path):
    for d in cc.CLEAN_SET:
        if d.path.endswith(".py"):
            ast.parse(d.content)
        else:
            (link,) = re.findall(r"\]\(([^)]+)\)", d.content)
            assert (cc.REPO / Path(d.path).parent / link).exists(), link
    ruff = shutil.which("ruff")
    if ruff:
        for d in cc.CLEAN_SET:
            if d.path.endswith(".py"):
                f = tmp_path / Path(d.path).name
                f.write_text(d.content, encoding="utf-8", newline="\n")
                for args in (["format", "--check"], ["check", "--isolated", "--select", "F"]):
                    r = subprocess.run([ruff, *args, str(f)], capture_output=True, text=True)
                    assert r.returncode == 0, (d.path, args, r.stdout)


def test_the_clean_pr_reports_how_many_checks_ran():
    runs = [_run("ruff-audit"), _run("full-suite part 1/4"), _run("det", "skipped")]
    r = cc.evaluate({"kind": "clean", "must_go_red": []}, runs, age=5 * HOUR)
    assert r["checks_run"] == 2 and "Checks that ran: 2" in cc.render(r)


def _tick_gh(calls, listed):
    class R:
        def __init__(self, out=""):
            self.returncode, self.stdout, self.stderr = 0, out, ""

    def gh(*args, check=True):
        calls.append(args)
        if args[:2] == ("pr", "list") and "--search" in args:
            return R(json.dumps(listed))
        if args[:2] == ("pr", "list"):
            return R("[]")
        return R("")

    return gh


NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def _listed(state, created, branch="canary/x"):
    return {"number": 1, "headRefName": branch, "createdAt": created, "state": state}


def test_tick_opens_both_prs_when_the_last_pair_is_a_week_old(monkeypatch):
    calls, opened = [], []
    monkeypatch.setattr(cc, "_gh", _tick_gh(calls, [_listed("CLOSED", "2026-11-23T11:56:00Z")]))
    monkeypatch.setattr(cc, "open_pr", lambda branch, **k: opened.append((branch, k.get("clean", False))) or 0)
    assert cc.tick(now=NOW) == 0
    assert opened == [("canary/20261130T1200Z", False), ("canary/20261130T1200Z-clean", True)]


def test_tick_opens_nothing_while_a_canary_pr_is_open(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _tick_gh(calls, [_listed("OPEN", "2026-11-20T11:56:00Z")]))
    monkeypatch.setattr(cc, "open_pr", lambda *a, **k: (_ for _ in ()).throw(AssertionError("opened")))
    assert cc.tick(now=NOW) == 0


def test_tick_opens_nothing_before_the_cadence_and_ignores_non_canary_branches(monkeypatch):
    calls = []
    recent = [
        _listed("CLOSED", "2026-11-25T11:56:00Z"),
        _listed("OPEN", "2026-11-29T00:00:00Z", branch="churn/canary-words"),
    ]
    monkeypatch.setattr(cc, "_gh", _tick_gh(calls, recent))
    monkeypatch.setattr(cc, "open_pr", lambda *a, **k: (_ for _ in ()).throw(AssertionError("opened")))
    assert cc.tick(now=NOW) == 0
    # a late run the next week still opens: the cadence is a week less half a day
    opened = []
    monkeypatch.setattr(cc, "open_pr", lambda branch, **k: opened.append(branch) or 0)
    assert cc.tick(now=datetime(2026, 12, 2, 0, 0, tzinfo=UTC)) == 0
    assert len(opened) == 2


def test_tick_settles_before_it_decides(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _tick_gh(calls, []))
    monkeypatch.setattr(cc, "open_pr", lambda *a, **k: 0)
    cc.tick(now=NOW)
    lists = [c for c in calls if c[:2] == ("pr", "list")]
    assert "--search" not in lists[0] and "--search" in lists[1]  # results() listed the open PRs first


def test_on_the_canary_pr_its_own_planted_files_are_not_a_problem(tmp_path, monkeypatch):
    """#9657: the full suite runs on the canary PR, where every planted file exists with the planted text; only a file
    with other content (one the canary would overwrite) is flagged."""
    monkeypatch.setattr(cc, "REPO", tmp_path)
    cc.plant(tmp_path, cc.CLEAN_SET)
    cc.plant(tmp_path, cc.DEFECTS)
    assert cc.problems(cc.CLEAN_SET, clean=True) == []
    assert cc.problems() == []
    first = cc.CLEAN_SET[0]
    (tmp_path / first.path).write_text("something else\n", encoding="utf-8")
    assert cc.problems(cc.CLEAN_SET, clean=True) == [
        f"{first.key}: {first.path} already exists (a defect is a new file)"
    ]


def test_the_clean_probe_module_needs_no_package_readme_row():
    """#9657: doc-refs-audit wants a gitgalaxy/README.md row for every public module; the clean probe is private."""
    for d in cc.CLEAN_SET:
        if d.path.startswith("gitgalaxy/") and d.path.endswith(".py"):
            assert d.path.rsplit("/", 1)[-1].startswith("_"), d.path


STUCK = "Canary PR #9 did not close"
OPENED = datetime(2020, 1, 1, tzinfo=UTC)  # _pr()'s createdAt
OVERDUE = OPENED + cc.RESULTS_WINDOW + HOUR
YOUNG = OPENED + cc.MAX_AGE + HOUR  # settled by now, but inside the window
# Each way a canary PR stays open: the gh call that fails (None: the marker itself is broken), the PR body, the outcome.
STAYS_OPEN = {
    "check-runs": (("api",), cc.pr_body(), "settle-failed"),
    "matrix-comment": (("pr", "comment"), cc.pr_body(), "settle-failed"),
    "no-marker-comment": (("pr", "comment"), "x", "settle-failed"),
    "bad-marker": (None, f"<!-- {cc.MARKER} {{not json}} -->", "settle-failed"),
    "miss-issue": (("issue", "create"), cc.pr_body((cc.DEFECTS[2],)), "issue-failed"),
}


def _stuck_gh(calls, fails=None, *, existing=(), listed=(), close_rc=0, alarm_rc=0):
    base = _fake_gh(calls, [], close_rc=close_rc)

    def gh(*args, check=True):
        r = base(*args, check=check)
        if args[:2] == ("issue", "create"):
            r.returncode = alarm_rc if args[3] == STUCK else int(fails == ("issue", "create"))
        elif fails and args[: len(fails)] == fails and "matching-refs" not in str(args):
            if check:
                raise subprocess.CalledProcessError(1, ["gh", *args], stderr="gh: HTTP 502")
            r.returncode = 1
        if args[:2] == ("issue", "list"):
            r.stdout = json.dumps([{"number": i, "title": title} for i, title in existing])
        if args[:2] == ("pr", "list"):
            r.stdout = json.dumps(list(listed))
        if "matching-refs" in str(args):
            r.stdout = "refs/heads/canary/old"
        return r

    return gh


def _alarms(calls):
    return [c for c in calls if c[:2] == ("issue", "create") and c[3] == STUCK]


@pytest.mark.parametrize(("fails", "body", "outcome"), STAYS_OPEN.values(), ids=STAYS_OPEN)
def test_a_pr_left_open_past_the_window_alerts_the_owner(monkeypatch, fails, body, outcome):
    calls = []
    monkeypatch.setattr(cc, "_gh", _stuck_gh(calls, fails))
    assert cc.settle_and_alert(_pr(body), now=OVERDUE) == [outcome, "overdue"]
    (alarm,) = _alarms(calls)
    assert "priority: high" in alarm and f"`{outcome}`" in alarm[-1] and "#9" in alarm[-1]
    assert not any(c[:2] == ("pr", "close") for c in calls)


@pytest.mark.parametrize(("fails", "body", "outcome"), STAYS_OPEN.values(), ids=STAYS_OPEN)
def test_a_pr_still_inside_the_window_raises_no_alarm(monkeypatch, fails, body, outcome):
    calls = []
    monkeypatch.setattr(cc, "_gh", _stuck_gh(calls, fails))
    assert cc.settle_and_alert(_pr(body), now=YOUNG) == [outcome]
    assert not _alarms(calls)


def test_a_stuck_pr_with_an_open_issue_gets_a_comment_not_a_duplicate(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _stuck_gh(calls, ("api",), existing=[(5, STUCK)]))
    assert cc.settle_and_alert(_pr(cc.pr_body()), now=OVERDUE) == ["settle-failed", "overdue"]
    assert any(c[:3] == ("issue", "comment", "5") for c in calls) and not _alarms(calls)


def test_a_failed_close_of_an_overdue_pr_raises_one_issue_not_two(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _stuck_gh(calls, close_rc=1))
    assert cc.settle_and_alert(_pr("x"), now=OVERDUE) == ["close-failed"]
    assert len(_alarms(calls)) == 1 and not any(c[:2] == ("issue", "comment") for c in calls)


def test_an_overdue_pr_that_closes_and_a_dry_run_raise_no_alarm(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_gh", _stuck_gh(calls))
    assert cc.settle_and_alert(_pr("x"), now=OVERDUE) == ["closed"]
    assert cc.settle_and_alert(_pr(cc.pr_body()), dry_run=True, now=OVERDUE) == ["dry-run"]
    assert not _alarms(calls)


@pytest.mark.parametrize("alarm_rc", [0, 1])
def test_one_stuck_pr_does_not_stop_the_next_or_the_sweep_and_the_run_exits_nonzero(monkeypatch, alarm_rc):
    calls = []
    listed = [_pr(f"<!-- {cc.MARKER} {{bad}} -->"), {**_pr("x"), "number": 10, "headRefName": "canary/y"}]
    monkeypatch.setattr(cc, "_gh", _stuck_gh(calls, listed=listed, alarm_rc=alarm_rc))
    assert cc.results(now=OVERDUE) == 1
    assert any(c[:3] == ("pr", "close", "10") for c in calls)
    assert any("DELETE" in c and c[-1].endswith("heads/canary/old") for c in calls)
    assert len(_alarms(calls)) == 1


def test_the_window_allows_for_the_age_limit_and_a_dropped_daily_run():
    assert cc.RESULTS_WINDOW >= cc.MAX_AGE + cc.timedelta(days=2)
    assert cc.RESULTS_WINDOW < cc.CADENCE  # a stuck pair is reported before the next one is due
