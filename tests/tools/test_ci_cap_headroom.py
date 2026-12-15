# ruff: noqa: S101, E402, I001
"""#5156: the cap-headroom survey classifies fixed timeout caps against measured job wall time (offline)."""

from __future__ import annotations

from pathlib import Path
import sys

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import ci_cap_headroom as chr_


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


def test_coverage_map_cap_clears_the_suite_under_coverage():  # #10723: 82.5 min measured against a 120 min cap
    text = (chr_.WORKFLOWS / "engine-coverage-map.yml").read_text(encoding="utf-8")
    name = "build the engine coverage map"
    cap = chr_.literal_caps(text)[name]
    assert chr_.tight({name: (cap, 82.5, cap / 82.5)}) == []
