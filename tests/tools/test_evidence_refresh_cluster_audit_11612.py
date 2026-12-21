"""The nightly Evidence Refresh runs tests/cluster_audit.py and files one issue on a new cluster (#11612)."""

from pathlib import Path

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


def test_no_step_hand_writes_a_shepherd_marker():
    assert "shepherd" not in WF.read_text(encoding="utf-8").split("cluster-audit:")[1]
