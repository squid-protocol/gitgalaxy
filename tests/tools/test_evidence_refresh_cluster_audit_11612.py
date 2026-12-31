"""The nightly Evidence Refresh runs tests/cluster_audit.py and files one issue on a new cluster (#11612)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "evidence-refresh.yml"


def _job():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))["jobs"]["cluster-audit"]


def test_the_job_is_independent_of_the_proof_lanes_and_bounded():
    job = _job()
    assert "needs" not in job  # it reads committed ledgers, so no proof job gates it
    assert job["timeout-minutes"] <= 15
    assert job["permissions"] == {"contents": "read", "issues": "write"}


def test_the_step_runs_the_ci_gate_and_dedupes_its_issue():
    run = next(s["run"] for s in _job()["steps"] if "cluster_audit.py" in s.get("run", ""))
    assert "tests/cluster_audit.py --ci" in run
    assert (
        "gh issue list" in run and "gh issue comment" in run and "gh issue create" in run
    )  # one open issue, not one a night
    assert 'exit "$rc"' in run  # a tool failure (not a finding) still fails the job


def _eta_step():
    return next(s for s in _job()["steps"] if "l5_eta.py" in s.get("run", ""))


def test_the_time_to_l5_is_re_estimated_from_the_fetched_runs():  # #11660
    steps = _job()["steps"]
    fetch = next(i for i, s in enumerate(steps) if s.get("id") == "fetch")
    assert "det_mutation.py fetch" in steps[fetch]["run"]
    assert fetch < steps.index(_eta_step())
    # A failed audit does not hide the estimate; a failed fetch does not print one over missing runs.
    assert _eta_step()["if"] == "${{ !cancelled() && steps.fetch.outcome == 'success' }}"
    assert "continue-on-error" not in _eta_step()
    assert "python tests/tools/l5_eta.py" in _eta_step()["run"]


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="runs the step's bash script")
@pytest.mark.parametrize("rc", [0, 1])
def test_the_estimate_reaches_the_summary_and_a_tool_failure_fails_the_step(tmp_path, rc):
    stub = tmp_path / "python"
    stub.write_text(f'#!/bin/sh\necho "ran $1"\nexit {rc}\n', encoding="utf-8")
    stub.chmod(0o755)
    summary = tmp_path / "summary.md"
    env = {
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_STEP_SUMMARY": str(summary),
    }
    done = subprocess.run(["bash", "-e", "-c", _eta_step()["run"]], env=env, capture_output=True, check=False)
    assert done.returncode == rc
    if rc == 0:
        assert summary.read_text(encoding="utf-8") == "ran tests/tools/l5_eta.py\n"


def test_no_step_hand_writes_a_shepherd_marker():
    assert "shepherd" not in WF.read_text(encoding="utf-8").split("cluster-audit:")[1]
