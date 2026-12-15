"""`det_port.py check` translates the base and HEAD side by side (#10961): serially, the det sweep's `plan` job
ran close to its time cap. Every way of naming the base, and a failure on either side."""

import argparse
import subprocess
import sys
import threading
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent.parent))

import det_port as dp  # noqa: E402


class Calls:
    """A fake `subprocess.run`: records the worktree commands and the translations, failing the side named `fail`."""

    def __init__(self, sides: int, fail: str | None = None) -> None:
        self.together = threading.Barrier(sides)  # breaks (after its timeout) unless every side is in flight at once
        self.fail = fail
        self.log: list[str] = []

    def __call__(self, argv: list[str], **kwargs: object) -> None:
        if argv[0] == "git":
            self.log.append(f"worktree {argv[4]}")
            return
        side = Path(argv[argv.index("--work") + 1]).name
        self.together.wait(timeout=10)
        self.log.append(f"translated {side}")
        if side == self.fail:
            raise subprocess.CalledProcessError(1, argv)


def _check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, calls: Calls, base: Path | None) -> int:
    monkeypatch.setattr(dp.subprocess, "run", calls)
    monkeypatch.setattr(dp, "compare", lambda old, new: [])
    args = argparse.Namespace(
        work=tmp_path, cases=["a-case"], base=base, base_ref="origin/main", style="dispatch", typed=True, groups=False
    )
    return dp.check(args)


def test_a_base_ref_is_translated_beside_head(monkeypatch, tmp_path):
    calls = Calls(sides=2)
    assert _check(monkeypatch, tmp_path, calls, base=None) == 0
    assert sorted(x for x in calls.log if x.startswith("translated")) == ["translated base", "translated new"]
    assert [x for x in calls.log if x.startswith("worktree")] == ["worktree remove", "worktree add", "worktree remove"]


@pytest.mark.parametrize("side", ["base", "new"])
def test_a_failed_side_raises_and_leaves_no_base_worktree(monkeypatch, tmp_path, side):
    calls = Calls(sides=2, fail=side)
    with pytest.raises(subprocess.CalledProcessError):
        _check(monkeypatch, tmp_path, calls, base=None)
    assert [x for x in calls.log if x.startswith("worktree")][-1] == "worktree remove"
    assert not (tmp_path / "check.json").exists()


def test_an_earlier_work_directory_translates_head_only(monkeypatch, tmp_path):
    calls = Calls(sides=1)
    assert _check(monkeypatch, tmp_path, calls, base=tmp_path / "earlier") == 0
    assert calls.log == ["translated new"]
