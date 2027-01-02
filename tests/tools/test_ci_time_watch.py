"""ci_time_watch: what counts as abnormally slow, what the baseline may do, and how a finding reaches the fleet."""

import io
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import ci_time_watch as tw  # noqa: E402

WORKFLOWS = TOOLS.parents[1] / ".github" / "workflows"


def times(jobs=None, files=None, suite=1000, latest=None):
    return {"jobs": jobs or {}, "latest": latest or {}, "test_files": files or {}, "suite_s": suite}


def job(name, minutes, steps=(), conclusion="success"):
    def span(m):
        return {"started_at": "2026-12-01T00:00:00Z", "completed_at": f"2026-12-01T{m // 60:02d}:{m % 60:02d}:00Z"}

    return {
        "name": name,
        "conclusion": conclusion,
        "steps": [{"name": n, **span(m)} for n, m in steps],
        **span(minutes),
    }


# ---- what is abnormal


@pytest.mark.parametrize(
    ("was", "now", "found"),
    [
        (36.0, 47.0, True),  # +31%, 11 min: the real rise on 2026-12-05
        (36.0, 46.0, False),  # +28%
        (4.0, 6.5, False),  # +63%, but 2.5 min
        (None, 5.5, True),
        (None, 4.5, False),
        (100.0, 50.0, True),  # a baseline this stale would hide the next doubling
        (100.0, 80.0, False),
        (10.0, 5.0, False),
    ],
)
def test_a_job_is_abnormal_past_both_the_ratio_and_the_minutes(was, now, found):
    base = times({} if was is None else {"W / j": was})
    assert bool(tw.findings(times({"W / j": now}), base)) is found


def test_the_first_good_night_after_a_fix_clears_a_job():
    base = times({"W / j": 36.0})
    assert tw.findings(times({"W / j": 90.0}, latest={"W / j": 91.0}), base)
    assert tw.findings(times({"W / j": 90.0}, latest={"W / j": 37.0}), base) == []


def test_a_test_file_and_the_whole_suite_are_watched_too():
    base = times(files={"tests/a.py": 100.0}, suite=1000)
    now = times(files={"tests/a.py": 900.0, "tests/new.py": 300.0, "tests/small.py": 40.0}, suite=2200)
    assert [(f["what"], f["key"]) for f in tw.findings(now, base)] == [
        ("suite", "the full suite"),
        ("test file", "tests/a.py"),
        ("new test file", "tests/new.py"),
    ]


def test_the_parts_of_a_matrix_add_up_whatever_their_number():
    one = tw.per_kind([job("full-suite part 1/2", 20), job("full-suite part 2/2", 20)])
    six = tw.per_kind([job(f"full-suite part {i}/6", 7) for i in range(1, 7)] + [job("x", 9, conclusion="skipped")])
    assert one == {"full-suite part #/#": 40.0} and six == {"full-suite part #/#": 42.0}


def test_a_planned_out_pull_request_run_does_not_pull_the_median_down():
    assert tw.median_kinds([{"j": 20.0}, {"j": 0.2}, {"j": 0.1}, {"j": 22.0}], tw.PR_MIN_WORK) == {"j": 21.0}


def _by_run(monkeypatch, tmp_path, event: str, minutes: list[int]) -> dict:
    """measure() on one workflow whose runs of `event`, newest first, took `minutes`."""
    monkeypatch.setattr(tw, "REPO_ROOT", tmp_path)

    class Gh:
        def workflows(self):
            return [{"id": 1, "name": "W", "path": "dynamic/w"}]

        def runs(self, workflow, asked, count, days):
            return [{"id": n} for n in range(len(minutes))] if asked == event else []

        def jobs(self, run):
            return [job("j", minutes[run])]

    return tw.measure(Gh())[0]


def test_slow_runners_on_two_nights_of_three_are_not_a_finding(monkeypatch, tmp_path):
    """#12728: graph-accuracy-audit took 23, 24 and 17 min on the same code."""
    now = _by_run(monkeypatch, tmp_path, "schedule", [23, 24, 17])
    assert tw.findings(now, times({"W / j": 17.0})) == []


def test_a_job_slow_on_all_three_nights_is_a_finding(monkeypatch, tmp_path):
    now = _by_run(monkeypatch, tmp_path, "schedule", [23, 24, 23])
    assert [f["key"] for f in tw.findings(now, times({"W / j": 17.0}))] == ["W / j"]


def test_a_night_that_stopped_early_is_not_the_fastest_one(monkeypatch, tmp_path):
    assert _by_run(monkeypatch, tmp_path, "schedule", [30, 1, 31])["jobs"] == {"W / j": 30}


def test_a_job_that_is_always_tiny_is_still_measured(monkeypatch, tmp_path):
    assert _by_run(monkeypatch, tmp_path, "schedule", [1, 1, 1])["jobs"] == {"W / j": 1}


def test_pull_request_runs_are_still_judged_by_their_median(monkeypatch, tmp_path):
    assert _by_run(monkeypatch, tmp_path, "pull_request", [5, 30, 31, 32, 33, 34, 35, 36, 37])["jobs"] == {"W / j": 33}


def _nights(monkeypatch, tmp_path, nights: list[list[dict]], prs: list[dict] | None = None) -> dict:
    """measure() on one workflow whose nightlies listed these jobs, newest first, and whose PR runs each list `prs`."""
    monkeypatch.setattr(tw, "REPO_ROOT", tmp_path)

    class Gh:
        def workflows(self):
            return [{"id": 1, "name": "W", "path": "dynamic/w"}]

        def runs(self, workflow, event, count, days):
            if event == "schedule":
                return [{"id": n} for n in range(len(nights))]
            return [{"id": 100}] if prs else []

        def jobs(self, run):
            return prs if run >= 100 else nights[run]

    return tw.measure(Gh())[0]


@pytest.mark.parametrize(
    "latest",
    [
        [job("map part 1/2", 40), job("map part 2/2", 40), job("merge", 2)],  # renamed (#12823)
        [job("other", 2)],  # removed
    ],
)
def test_a_job_the_latest_night_no_longer_lists_is_not_judged_from_older_nights(monkeypatch, tmp_path, latest):
    now = _nights(monkeypatch, tmp_path, [latest, [job("build", 80)], [job("build", 90)]])
    assert "W / build" not in now["jobs"]
    assert not [f for f in tw.findings(now, times()) if f["key"] == "W / build"]
    assert "W / build" not in tw.updated(now, times())["jobs"]


def test_a_job_skipped_on_the_latest_night_is_still_judged(monkeypatch, tmp_path):
    older = [job("build", 80)]
    now = _nights(monkeypatch, tmp_path, [[job("build", 0, conclusion="skipped")], older, older])
    assert [f["key"] for f in tw.findings(now, times())] == ["W / build"]


def test_a_new_job_on_the_latest_night_is_still_reported(monkeypatch, tmp_path):
    now = _nights(monkeypatch, tmp_path, [[job("fresh", 20)], [job("build", 2)], [job("build", 2)]])
    assert [(f["what"], f["key"]) for f in tw.findings(now, times())] == [("new job", "W / fresh")]


def test_a_job_that_moved_from_the_nightly_to_pull_requests_is_judged_by_them(monkeypatch, tmp_path):
    older = [job("build", 80)]
    now = _nights(monkeypatch, tmp_path, [[job("other", 2)], older, older], prs=[job("build", 9)])
    assert now["jobs"]["W / build"] == 9


# ---- when it started


def test_a_jump_is_dated_and_one_slow_night_is_not_taken_for_it():
    s = [("a", 10.0), ("b", 60.0), ("c", 10.0), ("d", 11.0), ("e", 30.0), ("f", 31.0), ("g", 30.0)]
    assert tw.onset(s, 13.0) == ("d", "e", True)


def test_a_creep_is_dated_at_the_night_it_passed_its_limit():
    s = [(str(i), 36.0 + 3 * i) for i in range(20)]
    assert tw.onset(s, 48.0) == ("4", "5", False)


def test_a_job_that_was_always_this_slow_has_no_onset():
    assert tw.onset([("a", 50.0), ("b", 50.0), ("c", 50.0)], 13.0) is None
    assert tw.onset([("a", 50.0)], 13.0) is None


# ---- the baseline


def test_update_lowers_real_drops_and_adds_small_jobs_but_raises_nothing():
    base = times({"slower": 10.0, "faster": 10.0, "noise": 10.0}, {"tests/gone.py": 50.0, "tests/a.py": 50.0}, 1000)
    now = times({"slower": 30.0, "faster": 5.0, "noise": 9.5, "small": 2.0, "big": 50.0}, {"tests/a.py": 60.0}, 900)
    new = tw.updated(now, base)
    assert new["jobs"] == {"slower": 10.0, "faster": 5.0, "noise": 10.0, "small": 2.0}
    assert new["test_files"] == {"tests/a.py": 50.0} and new["suite_s"] == 900


def test_a_rise_is_recorded_only_by_name_and_with_a_reason():
    base, now = times({"W / j": 10.0}), times({"W / j": 30.0})
    with pytest.raises(ValueError, match="--reason"):
        tw.updated(now, base, "W / j", "  ")
    with pytest.raises(ValueError, match="not over its limit"):
        tw.updated(now, base, "W / typo", "why")
    new = tw.updated(now, base, "W / j", "proves twice as many ports")
    assert new["jobs"] == {"W / j": 30.0}
    assert new["accepted"] == [{"key": "W / j", "reason": "proves twice as many ports"}]
    assert tw.findings(now, new) == []


def test_the_committed_baseline_is_well_formed():
    base = json.loads(tw.BASELINE.read_text(encoding="utf-8"))
    assert set(base) == {"jobs", "test_files", "suite_s", "accepted"}
    assert all(v > 0 for v in (*base["jobs"].values(), *base["test_files"].values(), base["suite_s"]))
    assert all(a["key"] and a["reason"] for a in base["accepted"])
    assert not set(base["jobs"]) & set(tw.VARIABLE)


# ---- end to end on a planted GitHub


class FakeGitHub:
    """One nightly workflow whose job goes from 36 to 80 minutes on night 6, and one pull-request workflow."""

    slow_from = 6

    def __init__(self, repo):
        self.repo = repo

    def workflows(self):
        return [{"id": 1, "name": tw.SUITE}, {"id": 2, "name": "PR only"}, {"id": 3, "name": tw.SELF}]

    def runs(self, workflow, event, count, days):
        assert workflow != 3, "it must not measure itself"
        if (workflow, event) == (1, "schedule"):
            nights = range(12, 0, -1)
            return [
                {"id": n, "head_sha": f"night{n}".ljust(40, "."), "created_at": f"2026-12-{n:02d}T09:00:00Z"}
                for n in nights
            ][:count]
        return [{"id": 100 + n} for n in range(count)] if (workflow, event) == (2, "pull_request") else []

    def jobs(self, run):
        if run >= 100:
            return [job("pr job", 4)]
        return [job("full-suite part 1/1", m := 80 if run >= self.slow_from else 36, [("Pytest", m - 1), ("Setup", 1)])]

    def test_times(self, run):
        return [{"seconds": {"tests/slow.py::a": 400.0, "tests/slow.py::b": 500.0, "tests/ok.py::c": 100.0}}]


KEY = f"{tw.SUITE} / full-suite part #/#"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(tw, "GitHub", FakeGitHub)
    monkeypatch.setattr(tw, "BASELINE", tmp_path / "base.json")

    def write(jobs, files=None, suite=1000):
        base = {"jobs": jobs, "test_files": files or {"tests/slow.py": 900, "tests/ok.py": 100}, "suite_s": suite}
        tw.BASELINE.write_text(json.dumps({**base, "accepted": []}))

    return write


def test_a_slowdown_fails_the_run_and_says_what_when_and_which_commits(world, capsys, tmp_path):
    world({KEY: 36.0, "PR only / pr job": 4.0})
    summary = tmp_path / "s.md"
    assert tw.main(["--repo", "o/r", "check", "--annotate", "--summary", str(summary)]) == 1
    text = summary.read_text()
    assert f"| job | `{KEY}` | 36 min | 80 min | +122% |" in text
    assert "jumped from 36 to 80 min between 2026-12-05 and 2026-12-06" in text
    assert "https://github.com/o/r/compare/night5.........night6......" in text
    assert "`Pytest` 35 -> 79 min" in text and "`Setup`" not in text
    (note,) = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("::error ")]
    assert f"title={tw.SELF}::" in note and "%0A" in note and "+122%25" in note


def test_a_normal_day_passes(world):
    world({KEY: 78.0, "PR only / pr job": 4.0})
    assert tw.main(["check"]) == 0


def test_a_watch_that_read_nothing_is_not_a_pass(world, monkeypatch):
    world({})
    monkeypatch.setattr(FakeGitHub, "runs", lambda *a: [])
    assert tw.main(["check"]) == 2


def test_update_refuses_a_rise_without_a_reason(world):
    world({KEY: 36.0})
    assert tw.main(["update", "--accept", KEY]) == 2
    assert json.loads(tw.BASELINE.read_text())["jobs"] == {KEY: 36.0}
    assert tw.main(["update"]) == 0
    assert json.loads(tw.BASELINE.read_text())["jobs"] == {KEY: 36.0, "PR only / pr job": 4.0}


def _measured(monkeypatch, tmp_path, path: str, text: str | None) -> dict:
    """measure() on one workflow whose nightlies ran `old` and whose pull requests run `shard`."""
    monkeypatch.setattr(tw, "REPO_ROOT", tmp_path)
    if text is not None:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    class Gh:
        def workflows(self):
            return [{"id": 1, "name": "W", "path": path}]

        def runs(self, workflow, event, count, days):
            return [{"id": (1 if event == "schedule" else 101) + n} for n in range(count)]

        def jobs(self, run):
            return [job("shard", 30), job("old", 18)] if run < 100 else [job("shard", 6)]

    return tw.measure(Gh())[0]["jobs"]


FLOW = ".github/workflows/w.yml"


def test_a_removed_schedule_is_not_measured_nor_the_job_removed_with_it(monkeypatch, tmp_path):
    """#12618: DOOM-rosetta dropped its schedule and `callgraph`; the old nightlies kept being reported."""
    text = "on:\n  pull_request:\n# the old cron: is gone\n"
    assert _measured(monkeypatch, tmp_path, FLOW, text) == {"W / shard": 6}


@pytest.mark.parametrize(
    "path,text",
    [
        (FLOW, "on:\n  schedule:\n    - cron: '1 2 * * *'\n"),
        ("dynamic/github-code-scanning/codeql", None),
    ],
)
def test_a_live_schedule_is_still_measured(monkeypatch, tmp_path, path, text):
    assert _measured(monkeypatch, tmp_path, path, text) == {"W / shard": 30, "W / old": 18}


def test_a_deleted_workflow_is_not_measured(monkeypatch, tmp_path):
    assert _measured(monkeypatch, tmp_path, FLOW, None) == {}


def test_every_scheduled_workflow_of_this_repo_is_seen_as_scheduled():
    yaml = pytest.importorskip("yaml")
    for file in sorted(WORKFLOWS.glob("*.yml")):
        doc = yaml.safe_load(file.read_text(encoding="utf-8"))
        on = doc.get("on") or doc.get(True)
        flow = {"path": f".github/workflows/{file.name}"}
        assert tw.declared(flow) == (True, "schedule" in on), file.name


def test_test_times_are_read_from_the_nightly_artifacts(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("times-part-1.json", '{"seconds": {"tests/a.py::t": 2.5}}')
        z.writestr("restored-durations-part-1.json", "{}")  # the weights the part was split by, not its times
    arts = [{"id": 7, "name": "test-times-part-1", "expired": False}, {"id": 8, "name": "other", "expired": False}]
    gh = tw.GitHub("o/r")
    monkeypatch.setattr(gh, "raw", lambda p: buf.getvalue() if p.endswith("/zip") else json.dumps({"artifacts": arts}))
    assert tw.per_file(gh.test_times(1)) == {"tests/a.py": 2.5}


# ---- the wiring


def test_the_watch_runs_daily_reads_only_and_main_watch_carries_its_report():
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((WORKFLOWS / "ci-time-watch.yml").read_text(encoding="utf-8"))
    on = doc.get("on") or doc.get(True)
    assert doc["name"] == tw.SELF and set(on) == {"schedule", "workflow_dispatch"}
    assert [s["cron"].split()[2:] for s in on["schedule"]] == [["*", "*", "*"]]
    assert doc["permissions"] == {"contents": "read", "actions": "read"}
    steps = doc["jobs"]["time-watch"]["steps"]
    assert all(re.search(r"@[0-9a-f]{40}$", s["uses"]) for s in steps if "uses" in s)
    (check,) = [s for s in steps if "ci_time_watch.py check" in str(s.get("run"))]
    assert "--annotate" in check["run"] and "|" not in check["run"] and not check.get("continue-on-error")
    watch = yaml.safe_load((WORKFLOWS / "main-watch.yml").read_text(encoding="utf-8"))
    assert tw.SELF in (watch.get("on") or watch.get(True))["workflow_run"]["workflows"]


def test_the_suite_it_reads_test_times_from_is_the_smoke_workflow():
    text = (WORKFLOWS / "smoke-test.yml").read_text(encoding="utf-8")
    assert text.startswith(f"name: {tw.SUITE}\n") and "name: test-times-part-" in text


# ---- a job the workflow file no longer declares


def _declared(monkeypatch, tmp_path, body: str, ran: str) -> dict:
    """measure() where every nightly and pull-request run lists `ran`, and the file on main declares the jobs `body`."""
    monkeypatch.setattr(tw, "REPO_ROOT", tmp_path)
    (tmp_path / FLOW).parent.mkdir(parents=True, exist_ok=True)
    text = "name: W\non:\n  schedule:\n    - cron: '1 2 * * *'\n  pull_request:\n" + body
    (tmp_path / FLOW).write_text(text, encoding="utf-8")

    class Gh:
        def workflows(self):
            return [{"id": 1, "name": "W", "path": FLOW}]

        def runs(self, workflow, event, count, days):
            return [{"id": n} for n in range(count)]

        def jobs(self, run):
            return [job(ran, 30)]

    return tw.measure(Gh())[0]["jobs"]


SPLIT = (
    "jobs:\n"
    "  part:\n"
    "    name: coverage map part ${{ matrix.group }}\n"
    "    steps:\n"
    "      - name: build the map\n"
    "  map:\n"
    "    name: merge the coverage map\n"
)


@pytest.mark.parametrize(
    "ran",
    [
        "build the engine coverage map",  # split into parts (#12813), no run of the new jobs yet
        "build the map",  # a step's name is not a job's
        "part",  # the id of a job that has a name
    ],
)
def test_a_job_the_workflow_file_no_longer_declares_is_not_measured(monkeypatch, tmp_path, ran):
    assert _declared(monkeypatch, tmp_path, SPLIT, ran) == {}


@pytest.mark.parametrize(
    ("body", "ran"),
    [
        (SPLIT, "coverage map part 3"),
        (SPLIT, "merge the coverage map"),
        ("jobs:\n  build:\n    runs-on: x\n", "build"),
        ("jobs:\n  build:  # why\n    strategy: {}\n", "build (ubuntu-latest, 3.11)"),
        ("jobs:\n  call:\n    uses: ./.github/workflows/x.yml\n", "call / child job"),
        ('jobs:\n  a:\n    name: "shard #1 (db2)"  # why\n', "shard #2 (db2)"),
        ("jobs:\n  a:\n    name: compile # why\n", "compile (zecs)"),
        ("jobs:\n  a:\n    name: ${{ matrix.title }}\n", "anything"),
        ("jobs:\n  a:\n    name: >-\n      folded\n", "anything"),
        ("env:\n  X: 1\njobs:\n# a comment\n  a:\n    name: kept\n", "kept"),
        ("jobs:\n  a:\n    name: x\n  'quoted id':\n    name: y\n", "gone"),  # not all readable: keep all
        ("jobs:\n    a:\n        name: x\n", "gone"),  # another indent: nothing read, keep all
    ],
)
def test_a_declared_or_unreadable_job_is_still_measured(monkeypatch, tmp_path, body, ran):
    assert _declared(monkeypatch, tmp_path, body, ran) == {f"W / {tw.kind(ran)}": 30}


def test_every_job_of_this_repo_is_read_from_its_workflow_file():
    yaml = pytest.importorskip("yaml")
    for file in sorted(WORKFLOWS.glob("*.yml")):
        doc = yaml.safe_load(file.read_text(encoding="utf-8"))
        pattern = tw.job_names({"path": f".github/workflows/{file.name}"})
        assert pattern, file.name
        for job_id, spec in doc["jobs"].items():
            shown = tw.EXPRESSION.sub("1", spec.get("name", job_id))
            assert pattern.fullmatch(tw.kind(shown)), (file.name, job_id)
