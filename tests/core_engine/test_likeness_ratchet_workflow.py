"""#10917: likeness-ratchet.yml translates on 4 shards and one job merges and compares them.

The shape that must hold for the gate to mean anything: every shard index is run and uploaded, the compare job refuses a
partial set, it merges before it checks, and the baseline file is a trigger (editing a reason re-runs the check).
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "likeness-ratchet.yml"


def _doc():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))


def _steps(job):
    return _doc()["jobs"][job]["steps"]


def _step(job, prefix):
    hits = [s for s in _steps(job) if str(s.get("name", "")).startswith(prefix)]
    assert len(hits) == 1, f"expected one step named {prefix!r} in {job}, found {len(hits)}"
    return hits[0]


def test_the_shards_cover_every_index_of_the_count_the_tool_is_told():
    shards = _doc()["jobs"]["translate"]["strategy"]["matrix"]["shard"]
    assert shards == [f"{i}/4" for i in range(4)]
    run = _step("translate", "Translate and measure")["run"]
    assert '--shard "$SHARD"' in run and "likeness_ratchet.py run" in run


def test_each_shard_uploads_the_file_it_wrote_under_a_distinct_name():
    step = _step("translate", "Translate and measure")
    wrote = re.search(r'--out "(metrics-\$\{INDEX\}\.json)"', step["run"]).group(1)
    assert step["env"]["INDEX"] == "${{ strategy.job-index }}"
    up = _step("translate", "Upload this shard's metrics")
    assert up["with"]["path"] == wrote.replace("${INDEX}", "${{ strategy.job-index }}")
    assert "job-index" in up["with"]["name"], "four shards, four artifact names"
    assert up["if"] == "${{ !cancelled() }}"


def test_the_compare_job_refuses_a_partial_set_then_merges_then_checks():
    names = [str(s.get("name", "")) for s in _steps("likeness-ratchet")]
    guard = next(i for i, n in enumerate(names) if n.startswith("Check all four shards"))
    merge = next(i for i, n in enumerate(names) if n.startswith("Merge the shards"))
    check = next(i for i, n in enumerate(names) if n.startswith("Compare with the baseline"))
    assert guard < merge < check
    assert "-ne 4" in _step("likeness-ratchet", "Check all four shards")["run"]
    assert "exit 2" in _step("likeness-ratchet", "Check all four shards")["run"]
    assert "likeness_ratchet.py check" in _step("likeness-ratchet", "Compare")["run"]
    assert _doc()["jobs"]["likeness-ratchet"]["needs"] == ["translate"]


def test_the_baseline_and_the_tools_are_triggers():
    on = _doc().get(True) or _doc()["on"]
    for event in ("pull_request", "push"):
        paths = on[event]["paths"]
        assert "tests/java_likeness_baseline.json" in paths
        assert "tests/tools/likeness_ratchet.py" in paths
        assert ".github/workflows/likeness-ratchet.yml" in paths
    assert "tests/tools/java_likeness_score.py" in on["pull_request"]["paths"], "the markers the numbers come from"
    assert "workflow_dispatch" in on


def test_the_merged_metrics_are_kept_as_the_seed_input():
    up = _step("likeness-ratchet", "Upload the merged metrics")
    assert up["with"]["name"] == "likeness-metrics" and up["with"]["path"] == "metrics.json"
