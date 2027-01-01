# ruff: noqa: S101, E402, I001
"""#5156: the cap-headroom survey classifies fixed timeout caps against measured job wall time (offline)."""

from __future__ import annotations

import ast
from pathlib import Path
import sys

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = REPO_ROOT / "tests" / "tools"
sys.path.insert(0, str(TOOLS))

import ci_cap_headroom as chr_
import ports_compile_check as pcc
from maven_exe import DEPENDENCY_CLASSPATH_GOAL


def _job(name: str, minutes: float, conclusion: str = "success") -> dict:
    return {
        "name": name,
        "conclusion": conclusion,
        "started_at": "2026-10-20T00:00:00Z",
        "completed_at": f"2026-10-20T{int(minutes) // 60:02d}:{int(minutes) % 60:02d}:00Z",
    }


WORKFLOW = """
jobs:
  fixed:
    timeout-minutes: 10
  named:
    name: Named job
    timeout-minutes: 20
  planned:
    timeout-minutes: ${{ fromJSON(needs.plan.outputs.timeout) }}
  uncapped:
    runs-on: x
"""


def test_literal_caps_skip_planner_expressions_and_uncapped_jobs():
    assert chr_.literal_caps(WORKFLOW) == {"fixed": 10, "Named job": 20}


def test_cap_for_matches_exact_and_matrix_suffix_longest_first():
    caps = {"leg": 10, "leg (a)": 30}
    assert chr_.cap_for("leg", caps) == ("leg", 10)
    assert chr_.cap_for("leg (x, y)", caps) == ("leg", 10)
    assert chr_.cap_for("leg (a) (b)", caps) == ("leg (a)", 30)
    assert chr_.cap_for("other", caps) is None


def test_headroom_flags_only_caps_under_the_minimum_ratio():
    caps = {"tight": 10, "ok": 30, "edge": 15}
    jobs = [
        _job("tight", 9),
        _job("tight", 4),
        _job("ok", 10),
        _job("edge", 10),  # 15 == 10 * 1.5: exactly the minimum, not tight
        _job("ok", 59, "failure"),  # a failed run says nothing about healthy wall time
    ]
    rows = chr_.headroom(jobs, caps)
    assert rows["tight"][:2] == (10, 9.0)
    assert rows["ok"][1] == 10.0
    assert chr_.tight(rows) == ["tight"]


def test_a_job_without_a_successful_run_is_absent_not_fine():
    assert chr_.headroom([_job("a", 5, "cancelled")], {"a": 10}) == {}


def test_every_workflow_cap_is_a_positive_int_or_an_expression():
    for path in sorted(chr_.WORKFLOWS.glob("*.yml")):
        for key, job in (yaml.safe_load(path.read_text(encoding="utf-8")).get("jobs") or {}).items():
            cap = job.get("timeout-minutes") if isinstance(job, dict) else None
            assert cap is None or (isinstance(cap, int) and cap > 0) or "${{" in str(cap), (path.name, key, cap)


def test_a_job_cut_at_its_cap_is_reported_not_lost():
    caps = {"a": 10, "b": 10, "c": 10, "d": 10}
    jobs = [
        {**_job("a", 10, "cancelled"), "id": 7},  # stopped at the cap
        _job("b", 3, "cancelled"),  # cancelled early by a re-push: says nothing
        _job("c", 5, "timed_out"),
        _job("a", 4, "cancelled"),
    ]
    assert chr_.cut_at_cap(jobs, caps) == {"a": (10.0, 7)}


def test_a_cut_job_with_ample_headroom_is_a_hang_not_a_tight_cap():  # #11083
    caps = {"a": 40, "b": 40, "c": 40}
    rows = chr_.headroom([_job("a", 7), _job("b", 30)], caps)
    assert chr_.is_hang("a", rows) is True  # 5.6x: a hung step
    assert chr_.is_hang("b", rows) is False  # cap within 1.5x of a normal run: really tight
    assert chr_.is_hang("c", rows) is False  # no successful sample: unknown


def test_main_fails_on_a_tight_cut_but_not_on_a_hang(monkeypatch, tmp_path, capsys):  # #11083
    (tmp_path / "w.yml").write_text(
        "jobs:\n  hung:\n    timeout-minutes: 40\n  tight:\n    timeout-minutes: 40\n", encoding="utf-8"
    )
    monkeypatch.setattr(chr_, "WORKFLOWS", tmp_path)
    cut = lambda n: {**_job(n, 40, "cancelled"), "id": 1}  # noqa: E731
    jobs = [_job("hung", 7), _job("tight", 35), cut("hung")]
    monkeypatch.setattr(chr_, "sample_jobs", lambda *_a: (jobs, []))
    monkeypatch.setattr(chr_, "stopped_by_cap", lambda _id: True)
    assert chr_.main(["--since", "2026-01-01", "--workflow", "w.yml"]) == 1
    out = capsys.readouterr().out
    assert "hung: cap 40 min, a run hung until the cap" in out and "HUNG" in out
    jobs[:] = [_job("hung", 7), _job("tight", 20), cut("hung")]
    assert chr_.main(["--since", "2026-01-01", "--workflow", "w.yml"]) == 0


def test_java_compile_generate_steps_have_a_step_timeout_under_the_job_cap():  # #11083: a hang is cut early
    wf = yaml.safe_load((chr_.WORKFLOWS / "java-compile.yml").read_text(encoding="utf-8"))
    job = wf["jobs"]["compile"]
    steps = [s for s in job["steps"] if str(s.get("name", "")).startswith("Generate and compile")]
    assert len(steps) == 2
    for s in steps:
        assert 10 <= s["timeout-minutes"] < job["timeout-minutes"]


def test_stopped_by_cap_reads_the_timeout_annotation(monkeypatch):
    notes = {
        1: [{"message": "The job has exceeded the maximum execution time of 1h0m0s"}],
        2: [{"message": "canceled"}],
    }
    monkeypatch.setattr(chr_.ci_rerun_stats, "_gh", lambda path: notes[int(path.split("/")[-2])])
    assert chr_.stopped_by_cap(1) is True
    assert chr_.stopped_by_cap(2) is False


def test_path_independence_cap_clears_its_fuse_rescan_run():  # #9897: 14.9 min measured against a 20 min cap
    text = (chr_.WORKFLOWS / "crucible-path-independence.yml").read_text(encoding="utf-8")
    cap = chr_.literal_caps(text)["path-independence"]
    assert chr_.tight({"path-independence": (cap, 14.9, cap / 14.9)}) == []


def test_det_sweep_plan_cap_clears_its_port_diff_run():  # #9897: 23.7 min measured against a 25 min cap
    text = (chr_.WORKFLOWS / "det-sweep.yml").read_text(encoding="utf-8")
    cap = chr_.literal_caps(text)["plan"]
    assert chr_.tight({"plan": (cap, 23.7, cap / 23.7)}) == []


def test_ports_compile_cap_clears_its_slow_estate_builds():  # #11211: 30.9 min measured against a 40 min cap
    text = (chr_.WORKFLOWS / "ports-compile.yml").read_text(encoding="utf-8")
    name = "committed ports compile"
    cap = chr_.literal_caps(text)[name]
    assert chr_.tight({name: (cap, 30.9, cap / 30.9)}) == []


def test_coverage_map_cap_clears_the_suite_under_coverage():  # #12813: 164 min of pytest as one job, now in parts
    text = (chr_.WORKFLOWS / "engine-coverage-map.yml").read_text(encoding="utf-8")
    name = "coverage map part ${{ matrix.group }}"
    cap = chr_.literal_caps(text)[name]
    part = 164 / 4 + 5  # a quarter of the worst whole run, plus the part's setup
    assert chr_.tight({name: (cap, part, cap / part)}) == []
    assert chr_.cap_for("coverage map part 3", chr_.literal_caps(text)) == (name, cap)
    # the old job's name must not come back: the report would judge the new cap against its 165 min runs
    assert chr_.cap_for("build the engine coverage map", chr_.literal_caps(text)) is None


# ---- #11163: one stalled run is not a tight cap ---------------------------------------------------
def _run_main(monkeypatch, tmp_path, first: list[dict], deep: list[dict] | None = None) -> int:
    (tmp_path / "w.yml").write_text("jobs:\n  compile:\n    timeout-minutes: 40\n", encoding="utf-8")
    monkeypatch.setattr(chr_, "WORKFLOWS", tmp_path)
    monkeypatch.setattr(chr_, "sample_jobs", lambda _w, _s, n: (first if n == 4 or deep is None else deep, []))
    return chr_.main(["--since", "2026-01-01", "--workflow", "w.yml", "--max-runs", "4"])


# the real ports-compile walls of run 49706526018, whole minutes
STALL = [28, 10, 8, 5, 5]


def test_one_stalled_run_is_reported_not_failed(monkeypatch, tmp_path, capsys):
    assert _run_main(monkeypatch, tmp_path, [_job("compile", m) for m in STALL]) == 0
    out = capsys.readouterr().out
    assert "STALLED once (28.0 min, next slowest 10.0 min)" in out and "TIGHT" not in out


@pytest.mark.parametrize(
    "walls",
    [
        [28, 28, 8, 5, 5],  # two slow runs
        [30, 29, 28, 28],  # steadily slow
        [28, 15, 8, 5],  # the odd one out is under STALL_FACTOR x the next
        [39, 10, 8],  # too few samples to call one odd
        [35],  # one sample
    ],
)
def test_a_cap_that_is_really_tight_still_fails(monkeypatch, tmp_path, capsys, walls):
    assert _run_main(monkeypatch, tmp_path, [_job("compile", m) for m in walls]) == 1
    out = capsys.readouterr().out
    assert "TIGHT" in out and "STALLED" not in out


def test_a_second_slow_run_in_the_deeper_sample_is_tight(monkeypatch, tmp_path, capsys):
    first = [_job("compile", m) for m in STALL]
    assert _run_main(monkeypatch, tmp_path, first, [*first, _job("compile", 29)]) == 1
    assert "TIGHT" in capsys.readouterr().out


def test_the_deeper_sample_can_supply_the_missing_runs(monkeypatch, tmp_path):
    first = [_job("compile", 28), _job("compile", 5)]
    assert _run_main(monkeypatch, tmp_path, first, [*first, _job("compile", 6), _job("compile", 4)]) == 0


def test_only_successful_runs_of_the_job_count_toward_a_stall():
    caps = {"compile": 40}
    jobs = [_job("compile", 28), _job("compile", 5), _job("compile", 5)]
    noise = [_job("compile", 5, "failure"), _job("compile", 5, "cancelled"), _job("other", 5), _job("compile", 0)]
    assert chr_.stalled_once(jobs + noise, caps, "compile") is None
    assert chr_.stalled_once([*jobs, _job("compile", 4)], caps, "compile") == (28.0, 5.0)


def test_matrix_legs_are_judged_by_name_and_counted_by_run():
    caps = {"leg": 40}
    jobs = [{**_job(f"leg ({i})", m), "run_id": 1} for i, m in enumerate([28, 5, 5, 5])]
    assert chr_.stalled_once(jobs, caps, "leg") is None  # four legs of one run: the slow leg may always be slow
    jobs += [{**_job("leg (1)", 5), "run_id": r} for r in (2, 3, 4)]
    assert chr_.stalled_once(jobs, caps, "leg") == (28.0, 5.0)


# #11211: the classpath goal, which the Ports Compile cap above was tripped by, is written once, in full.
SHORT_GOAL = "dependency:build-classpath"
# Builds of a third party's project, run by hand: its own plugin version applies.
SHORT_GOAL_ALLOWED = {"devin_port.py", "scip_callgraph.py", "thirdparty_port.py"}


def test_the_goal_is_fully_qualified_at_the_spring_boot_managed_version():
    group, artifact, version, goal = DEPENDENCY_CLASSPATH_GOAL.split(":")
    assert (group, artifact, goal) == ("org.apache.maven.plugins", "maven-dependency-plugin", "build-classpath")
    assert version == "3.6.1"  # managed by spring-boot-dependencies 3.2.4, the generated project's parent


def test_estate_build_uses_the_goal_and_times_both_phases(monkeypatch, tmp_path, capsys):
    seen: list[list[str]] = []

    def maven(project: Path, args: list[str], offline: bool, log: Path) -> tuple[bool, str]:
        seen.append(args)
        (tmp_path / "classpath.txt").write_text("a.jar\n", encoding="utf-8")
        return True, ""

    monkeypatch.setattr(pcc, "generate", lambda *_: tmp_path / "project")
    monkeypatch.setattr(pcc.cx, "maven", maven)
    classes, classpath, errors = pcc.estate("carddemo", None, tmp_path, False)
    assert (classes, classpath, errors) == (tmp_path / "project" / "target" / "classes", "a.jar", "")
    assert seen[0][:2] == ["compile", DEPENDENCY_CLASSPATH_GOAL]
    assert "carddemo: generate 0s, maven 0s" in capsys.readouterr().out


def test_no_tool_asks_for_the_classpath_by_the_short_form():
    short = {
        path.name
        for path in TOOLS.glob("*.py")
        if not path.name.startswith("test_")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and node.value == SHORT_GOAL
    }
    assert short == SHORT_GOAL_ALLOWED  # both ways: a new use fails, and so does a stale allowance


# #12585: the worst wall minutes measured when the report went red (cache-prune) or was within 1% of it (the others)
MEASURED_WORST = [
    ("cache-prune.yml", "prune", 7.8),
    ("evidence-refresh.yml", "refresh", 39.7),
    ("redos-recheck-sweep.yml", "sweep", 59.6),
]


@pytest.mark.parametrize(("workflow", "job", "worst"), MEASURED_WORST)
def test_a_measured_job_has_headroom_under_its_cap(workflow, job, worst):
    caps = chr_.literal_caps((REPO_ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    assert chr_.tight({job: (caps[job], worst, caps[job] / worst)}) == []


def test_the_old_cache_prune_cap_was_tight():
    assert chr_.tight({"prune": (10, 7.8, 10 / 7.8)}) == ["prune"]
