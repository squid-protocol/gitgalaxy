"""The scan-cost gate's judging rules and its synthetic corpora (#11022). The real base/head scans run in CI
(golden-crucible.yml `scan-cost`); these pin what counts as a failure, cheaply and without scanning."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_cost_gate as gate


def _run(cpu: float, files: dict | None = None, dropped: list[str] | None = None) -> dict:
    return {"cpu_s": cpu, "wall_s": cpu, "files": files, "dropped": dropped or []}


def _ok(cpu: float) -> list:
    return ["success", cpu, None]


def test_identical_runs_pass():
    files = {"a.py": _ok(0.2), "b.js": _ok(1.0)}
    v = gate.judge(gate.merge_min([_run(10.0, files)]), gate.merge_min([_run(10.2, files)]))
    assert v["fails"] == [] and v["warns"] == []


def test_whole_scan_cpu_limits():
    assert gate.judge(_run(10.0), _run(10.4))["warns"] == []
    assert gate.judge(_run(10.0), _run(11.0))["warns"] and not gate.judge(_run(10.0), _run(11.0))["fails"]
    assert gate.judge(_run(10.0), _run(12.0))["fails"]


def test_a_file_over_its_limit_fails_even_when_the_total_is_flat():
    # The react shape (#10172): one file 0.1 s -> 9.8 s in a scan whose total barely moves.
    base = {f"f{i}.py": _ok(1.0) for i in range(500)} | {"queue.js": _ok(0.1)}
    head = dict(base) | {"queue.js": _ok(9.8)}
    v = gate.judge(_run(500.0, base), _run(509.7, head))
    assert v["ratio"] < gate.TOTAL_WARN
    assert len(v["fails"]) == 1 and "queue.js 0.10s->9.80s" in v["fails"][0]


def test_small_files_never_flag():
    v = gate.judge(_run(1.0, {"a.py": _ok(0.01)}), _run(1.0, {"a.py": _ok(0.4)}))
    assert v["fails"] == []


def test_a_newly_dropped_file_fails_and_is_final():
    base = {"a.js": _ok(0.5)}
    head = {"a.js": ["parser_bypass", 60.0, "Unparsable (Structural Saturation / Global Regex Timeout)"]}
    v = gate.judge(_run(5.0, base), _run(5.0, head, dropped=["a.js"]))
    assert v["new_drops"] == ["a.js"] and not gate.timing_only(v)


def test_the_gate_scans_with_a_longer_fuse_than_the_product(monkeypatch, tmp_path):  # #12359
    from gitgalaxy import galaxyscope

    assert galaxyscope.FILE_FUSE_S == gate.PRODUCT_FUSE_S
    seen = {}

    def scan(cmd, **kw):
        seen.update(kw["env"])
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(gate.subprocess, "run", scan)
    gate.measure(tmp_path, tmp_path, history=False)
    monkeypatch.setenv("GITGALAXY_FILE_FUSE_S", seen["GITGALAXY_FILE_FUSE_S"])
    assert galaxyscope.file_fuse_seconds() == gate.FUSE_S == 180


def test_a_file_at_the_products_fuse_is_a_warning_not_a_failure():  # #12359: checker.ts on a slow runner
    v = gate.judge(_run(700.0, {"checker.ts": _ok(59.0)}), _run(702.0, {"checker.ts": _ok(61.0)}))
    assert v["fails"] == [] and any("checker.ts 59s->61s" in w for w in v["warns"])
    assert gate.judge(_run(700.0, {"checker.ts": _ok(61.0)}), _run(700.0, {"checker.ts": _ok(61.0)}))["warns"] == []


def test_a_runner_that_slows_down_after_the_first_scan_is_not_a_regression():  # #12359: 550 s -> 680 s, a no-op change
    base, head = gate.merge_min([_run(550.0), _run(682.0)]), gate.merge_min([_run(680.0), _run(681.0)])
    assert head["cpu_s"] / base["cpu_s"] > gate.TOTAL_FAIL
    assert gate.judge(base, head)["fails"] == []


def test_a_real_whole_scan_regression_fails_in_every_round():
    base = gate.merge_min([_run(550.0), _run(682.0), _run(680.0)])
    head = gate.merge_min([_run(825.0), _run(818.0), _run(816.0)])  # 1.2x once the runner has slowed down
    assert gate.judge(base, head)["fails"]


def test_a_file_missing_from_head_fails():
    v = gate.judge(_run(5.0, {"a.js": _ok(0.5), "b.js": _ok(0.5)}), _run(5.0, {"a.js": _ok(0.5)}))
    assert any("missing from the head" in f for f in v["fails"]) and not gate.timing_only(v)


def test_base_without_the_hook_compares_totals_only():
    v = gate.judge(_run(10.0, None), _run(10.0, {"a.js": _ok(9.0)}))
    assert v["fails"] == []
    assert "predates the per-file hook" in gate.render(
        [{"target": "t", "base": gate.merge_min([_run(10.0)]), "head": gate.merge_min([_run(10.0)]), **v}]
    )


def test_merge_min_takes_each_minimum():
    m = gate.merge_min([_run(12.0, {"a": _ok(0.9)}), _run(10.0, {"a": _ok(1.1)})])
    assert m["cpu_s"] == 10.0 and m["files"]["a"][1] == 0.9 and m["rounds"] == 2


@pytest.mark.skipif(subprocess.run(["git", "--version"], capture_output=True).returncode != 0, reason="needs git")  # noqa: S607
def test_prepare_is_deterministic(tmp_path):
    gate.prepare(tmp_path / "a", commits=50)
    gate.prepare(tmp_path / "b", commits=50)
    head = [
        subprocess.run(
            ["git", "-C", str(tmp_path / d / "history"), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for d in "ab"
    ]
    assert head[0] == head[1]
    for rel in ("stress/src/queue.js", "stress/data/grid.json"):
        assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes()
    assert "export function makeQueue0<T>" in (tmp_path / "a" / "stress/src/queue.js").read_text()
