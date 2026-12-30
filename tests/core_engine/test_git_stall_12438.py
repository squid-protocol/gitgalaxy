"""#12438: a git that goes silent must not hang the scan.

The stalled git is a real child process. A child that outlives its silence leaves the file `OUTLIVED`, so a limit that
does not kill it is caught without measuring elapsed time.
"""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from gitgalaxy import galaxyscope
from gitgalaxy.core import git_limits
from gitgalaxy.metrics import chronometer
from gitgalaxy.metrics.chronometer import Chronometer
from gitgalaxy.security import shadow_patch

ENGINE = Path(galaxyscope.__file__).resolve().parent
HEADER = "@@GIT_COMMIT@@|abc|1700000000|1700000000|Dev"
_popen = subprocess.Popen


def _child(first: str, silent_s: float) -> list[str]:
    """Prints `first`, says nothing for `silent_s`, then leaves `OUTLIVED` in its directory and names one more file."""
    code = (
        f"import time; print({first!r}, end='', flush=True); time.sleep({silent_s}); "
        "open('OUTLIVED', 'w').close(); print('late.py', flush=True)"
    )
    return [sys.executable, "-c", code]


@pytest.fixture
def chrono(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Chronometer:
    monkeypatch.delenv(chronometer.HISTORY_ASOF_ENV, raising=False)
    with patch.object(Chronometer, "_initialize_history_scan"):
        c = Chronometer(tmp_path)
    c.repo_max_time = 1700000000.0
    return c


def _sweep(chrono: Chronometer, cmd: list[str], budget_s: float) -> None:
    chrono._stream_git_log(cmd, set(), {"src/a.py"}, 100, budget_s, start_time=time.time())


def _serve(monkeypatch: pytest.MonkeyPatch, cmd: list[str]) -> None:
    monkeypatch.setattr(chronometer.subprocess, "Popen", lambda _cmd, **kw: _popen(cmd, **kw))


def test_the_sweep_ends_at_its_budget_when_git_is_silent(chrono: Chronometer, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        _sweep(chrono, _child(f"{HEADER}\nsrc/a.py\nsrc/hal", 15), 3.0)
    assert not (chrono.root / "OUTLIVED").exists(), "git was not killed at the budget"
    assert chrono.churn_map == {"src/a.py": 1}, "keeps what was read, without the half line or anything later"
    assert "went silent" in caplog.text


def test_a_sweep_that_finishes_in_time_is_untouched(chrono: Chronometer, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        _sweep(chrono, _child(f"{HEADER}\nsrc/a.py\n", 0), 60.0)
    assert chrono.churn_map == {"src/a.py": 1, "late.py": 1}
    assert not caplog.text


def test_a_silent_activity_pass_is_reported_as_incomplete(chrono: Chronometer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chronometer, "GIT_CALL_TIMEOUT_S", 0.5)
    _serve(monkeypatch, _child(f"{HEADER}\n", 15))
    chrono._scan_activity({"late.py"}, set())
    assert not (chrono.root / "OUTLIVED").exists(), "a silent git was not killed"
    assert chrono.activity_complete is False
    assert not chrono.act_commits


def test_silent_backfill_does_not_guess_a_date(chrono: Chronometer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chronometer, "GIT_CALL_TIMEOUT_S", 0.5)
    _serve(monkeypatch, _child("@@GIT_COMMIT@@|abc|1700000000\n", 15))
    out: dict[str, float] = {}
    assert chrono._backfill_last_commit_times({"late.py"}, set(), target=out) is False
    assert not (chrono.root / "OUTLIVED").exists(), "a silent git was not killed"
    assert out == {}


def test_as_of_mode_has_no_limit(chrono: Chronometer, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its result must not depend on machine speed, so it waits for a slow git."""
    monkeypatch.setattr(chronometer, "GIT_CALL_TIMEOUT_S", 0.1)
    chrono.history_as_of = True
    _serve(monkeypatch, _child(f"{HEADER}\n", 1.5))
    assert chrono._git_limit() is None
    chrono._scan_activity({"late.py"}, set())
    assert chrono.activity_complete is True
    assert chrono.act_commits == {"late.py": 1}


def test_the_idle_limit_restarts_with_every_line() -> None:
    process = SimpleNamespace(kill=lambda: pytest.fail("git was still printing"))

    def stream():
        for i in range(8):
            time.sleep(0.25)
            yield f"{i}\n"

    dog = git_limits.GitWatchdog(process, idle_s=1.5)  # type: ignore[arg-type]
    assert len(list(dog.lines(stream()))) == 8, "2 s of output in all, never 1.5 s of silence"
    assert not dog.fired


def _stalled(cmd, **kw):
    assert kw["timeout"] == git_limits.GIT_CALL_TIMEOUT_S
    raise subprocess.TimeoutExpired(cmd, kw["timeout"])


def test_a_stalled_worktree_check_falls_back_to_the_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    for env in (chronometer.HISTORY_ASOF_ENV, "GITGALAXY_DISABLE_GIT_HISTORY"):
        monkeypatch.delenv(env, raising=False)
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(chronometer.subprocess, "run", _stalled)
    c = Chronometer(tmp_path)
    assert c.is_git_enabled is False
    assert "a.py" in c.mtime_map
    assert "did not answer" in caplog.text


def test_stalled_git_calls_of_the_scan_fall_back_and_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(subprocess, "check_output", _stalled)
    walked: list[bool] = []
    scope = SimpleNamespace(root=tmp_path, _fallback_filesystem_walk=lambda: walked.append(True))
    assert galaxyscope._untracked_files(tmp_path) == []
    assert "untracked files are not reported" in caplog.text
    galaxyscope.Orchestrator._build_file_census(scope)  # type: ignore[arg-type]
    assert walked == [True]
    audit = galaxyscope.Orchestrator._get_git_audit(scope)  # type: ignore[arg-type]
    assert audit["commit_hash"] == "Unknown"
    assert "git audit is incomplete" in caplog.text
    assert shadow_patch.detect_against_ref(str(tmp_path), "HEAD") == []
    assert "shadow patches were not checked" in caplog.text


@pytest.mark.parametrize("rel", ["galaxyscope.py", "metrics/chronometer.py", "security/shadow_patch.py"])
def test_every_one_shot_call_of_the_scan_states_a_timeout(rel: str) -> None:
    calls = [
        n
        for n in ast.walk(ast.parse((ENGINE / rel).read_text(encoding="utf-8")))
        if isinstance(n, ast.Call) and ast.unparse(n.func) in {"subprocess.run", "subprocess.check_output"}
    ]
    assert calls
    missing = [n.lineno for n in calls if "timeout" not in {k.arg for k in n.keywords}]
    assert not missing, f"{rel}: git calls with no timeout (#12438): lines {missing}"
