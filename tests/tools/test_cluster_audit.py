"""tests/cluster_audit.py (#11612): a recurring open-survivor shape the baseline lacks fails --ci."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cluster_audit as ca


def row(op, n, cases):
    return {"op": op, "before": "b", "after": "a", "survivors": n, "cases": [f"c{i}" for i in range(cases)]}


def test_threshold_needs_both_survivors_and_cases():
    got = ca.big([row("ROR", 20, 5), row("NEG", 19, 9), row("CON", 90, 4)])
    assert list(got) == ["ROR | b | a"] and got["ROR | b | a"] == {"survivors": 20, "cases": 5}


def test_compare_splits_new_from_baselined_and_gone():
    cur = {"x": {"survivors": 30, "cases": 6}, "y": {"survivors": 25, "cases": 6}}
    new, gone = ca.compare(cur, {"x": {"survivors": 10, "cases": 5}, "z": {"survivors": 21, "cases": 5}})
    assert list(new) == ["y"] and gone == ["z"]  # a baselined cluster may grow: only an unknown one is new


def test_ci_fails_on_a_new_cluster_and_passes_once_baselined(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ca, "BASELINE_PATH", tmp_path / "b.json")
    monkeypatch.setattr(ca, "read_clusters", lambda: [row("ROR", 40, 8)])
    assert ca.main(["--ci"]) == 1
    assert ca.main(["--write-baseline"]) == 0
    assert json.loads((tmp_path / "b.json").read_text())["clusters"]["ROR | b | a"]["survivors"] == 40
    monkeypatch.setattr(ca, "read_clusters", lambda: [row("ROR", 60, 9)])
    assert ca.main(["--ci"]) == 0
    monkeypatch.setattr(ca, "read_clusters", lambda: [row("ROR", 60, 9), row("NEG", 22, 5)])
    assert ca.main(["--ci"]) == 1
    assert "NEG" in capsys.readouterr().out
