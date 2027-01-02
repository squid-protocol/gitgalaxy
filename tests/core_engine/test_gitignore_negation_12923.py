"""#12923: .gitignore `!` lines count, and a file git tracks is never dropped because of .gitignore."""

import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.aperture import ApertureFilter
from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

REPO_ROOT = Path(__file__).resolve().parents[2]
CODE = "def f():\n    return 1\n"


def _write(path: Path, text: str = CODE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _blocked(root: Path, gitignore: str, rel: str) -> bool:
    _write(root / ".gitignore", gitignore)
    return ApertureFilter(root, LANGUAGE_DEFINITIONS, APERTURE_CONFIG)._ignore_verdict(rel) is not None


@pytest.mark.parametrize(
    ("gitignore", "rel", "blocked"),
    [
        ("*\n!*/\n!*.py\n", "src/a.py", False),
        ("*\n!*/\n!*.py\n", "src/a.c", True),
        ("*\n!/**/\n!*.*\n", "src/a.py", False),  # Nim: ignore files without an extension
        ("*\n!/**/\n!*.*\n", "src/tool", True),
        ("!keep.py\n*.py\n", "keep.py", True),  # the last line that matches decides
        ("*.py\n!keep.py\n", "src/keep.py", False),
        ("gen/\n!gen/a.py\n", "gen/a.py", True),  # nothing under an ignored directory comes back
        ("/top.py\n!x\n", "top.py", True),
        ("/top.py\n!x\n", "src/top.py", False),
        ("gen/\n", "gen/a.py", True),  # no `!` line: as before
    ],
)
def test_lines_apply_in_order_without_git(tmp_path: Path, gitignore: str, rel: str, blocked: bool) -> None:
    assert _blocked(tmp_path, gitignore, rel) is blocked


def _scan(target: Path, out: Path) -> tuple[set[str], str]:
    out.mkdir()
    env = dict(os.environ, PYTHONPATH=str(REPO_ROOT), GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER")
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(target), "--output", str(out), "--db-only"],
        cwd=out,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    con = sqlite3.connect(next(out.glob("*_master.db")))
    try:
        return {row[0] for row in con.execute("SELECT file_path FROM file_data")}, proc.stdout + proc.stderr
    finally:
        con.close()


@pytest.mark.skipif(shutil.which("git") is None, reason="git unavailable")
def test_a_tracked_file_is_scanned_whatever_gitignore_says(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    # more than 16 files, so the worker processes judge them too
    expected = {f"src/m{i}.py" for i in range(20)}
    for i, rel in enumerate(sorted(expected)):
        _write(repo / rel, f"def f{i}(a, b):\n" + "".join(f"    a += b * {n}\n" for n in range(40)) + "    return a\n")
    _write(repo / ".env", "TOKEN=zqx-not-to-be-read\n")
    _write(repo / ".gitignore", "*\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607
    subprocess.run(["git", "add", "-f", "-A"], cwd=repo, check=True)  # noqa: S607
    scanned, _ = _scan(repo, tmp_path / "out")
    assert scanned - {".env"} == expected, "every tracked source file"
    db = next((tmp_path / "out").glob("*_master.db")).read_bytes()
    assert b"zqx-not-to-be-read" not in db, "a password file is listed by name at most, never read"


def test_an_empty_scan_says_so(tmp_path: Path) -> None:
    _write(tmp_path / "repo/a.py")
    _write(tmp_path / "repo/.gitignore", "*\n")
    scanned, log = _scan(tmp_path / "repo", tmp_path / "out")
    assert not scanned
    assert "EMPTY_SCAN" in log
