# ruff: noqa: S101, S603, S607
"""Tests for `gitgalaxy evolution` optional extras (#8719): --blame sampling, --radius repair radius,
and soft-failing --gif embedding."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from gitgalaxy.tools.sensors import evolution_extras as EE

REPO = Path(__file__).resolve().parents[2]
ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


def _git(d: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["git", "-C", str(d), *args],
        capture_output=True,
        text=True,
        env=env or ENV,
        check=True,
    ).stdout


def _commit(d: Path, msg: str, date: str) -> str:
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", msg, env={**ENV, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    return _git(d, "rev-parse", "HEAD").strip()


def _run_cli(repo: Path, name: str, out: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "gitgalaxy.cli",
            "evolution",
            str(repo),
            "--name",
            name,
            "--lang",
            "c",
            "--out",
            str(out),
            "--cache",
            str(out / "cache"),
            *extra,
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        check=False,
    )


def test_blame_sampling_finds_cause_without_fixes_trailer(tmp_path: Path) -> None:
    d = tmp_path / "repo"
    d.mkdir()
    _git(d, "init", "-q")
    (d / "a.c").write_text("int f0(int x)\n{\n    int y = x;\n    return y;\n}\n", encoding="utf-8")
    _commit(d, "initial", "2020-01-01T00:00:00 +0000")
    (d / "a.c").write_text("int f0(int x)\n{\n    int y = x * 2;\n    return y;\n}\n", encoding="utf-8")
    _commit(d, "add doubling", "2020-02-01T00:00:00 +0000")
    (d / "a.c").write_text("int f0(int x)\n{\n    int y = x * 3;\n    return y;\n}\n", encoding="utf-8")
    _commit(d, "fix wrong multiplier", "2020-03-01T00:00:00 +0000")

    out = tmp_path / "out"
    res = _run_cli(d, "blametest", out, "--blame", "10", "--blame-timeout", "30")
    assert res.returncode == 0, res.stderr
    data = json.loads((out / "blametest_evolution.json").read_text(encoding="utf-8"))
    blame = data["label_quality"]["blame"]
    assert blame is not None
    assert blame["sampled"] == 1
    assert blame["found"] == 1
    assert blame["coverage"] == 1.0
    assert data["pairs"] == 1
    assert "fix, cause by blame" in data["categories"]


def test_repair_radius_detects_call_neighbourhood_clustering(tmp_path: Path) -> None:
    db = tmp_path / "scan.db"
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE file_data(id INTEGER PRIMARY KEY, file_path TEXT);
        CREATE TABLE function_data(id INTEGER PRIMARY KEY, file_id INTEGER, func_name TEXT, loc INTEGER);
        CREATE TABLE fcall_data(src_func_id INTEGER, dst_func_id INTEGER, kind TEXT, candidates INTEGER);
        INSERT INTO file_data VALUES (1, 'a.c');
        INSERT INTO function_data VALUES
            (1, 1, 'cause_fn', 20),
            (2, 1, 'caller_fn', 20),
            (3, 1, 'callee_fn', 20),
            (4, 1, 'peer1', 20),
            (5, 1, 'peer2', 20),
            (6, 1, 'peer3', 20);
        -- caller_fn -> cause_fn -> callee_fn
        INSERT INTO fcall_data VALUES (2, 1, 'call', 1), (1, 3, 'call', 1);
        """
    )
    con.commit()
    con.close()

    diff = {
        "c1": {"funcs": [("a.c", "cause_fn")]},
        "f1": {"funcs": [("a.c", "caller_fn")]},
        "f2": {"funcs": [("a.c", "callee_fn")]},
    }
    rad = EE.repair_radius([("f1", "c1"), ("f2", "c1")], diff, db)
    assert rad is not None
    assert rad["measured"] == 2
    assert rad["outside_set"] == 2
    assert rad["either1"] is not None
    assert rad["either1"]["ratio"] > 1.5
    assert rad["either1"]["lo"] <= rad["either1"]["ratio"] <= rad["either1"]["hi"]
    assert rad["callers1"] is not None and rad["callers1"]["ratio"] > 1.5
    assert rad["callees1"] is not None and rad["callees1"]["ratio"] > 1.5


def test_gif_embedding_and_soft_fail(tmp_path: Path) -> None:
    d = tmp_path / "repo"
    d.mkdir()
    _git(d, "init", "-q")
    (d / "a.c").write_text("int f(void)\n{\n    return 1;\n}\n", encoding="utf-8")
    _commit(d, "init", "2020-01-01T00:00:00 +0000")

    # 1. Missing GIF fails soft: warning on stderr, report still written, exit 0
    out_missing = tmp_path / "out_missing"
    res = _run_cli(d, "m", out_missing, "--gif", str(tmp_path / "nope.gif"))
    assert res.returncode == 0
    assert "GIF not embedded" in res.stderr
    assert (out_missing / "m_evolution.html").is_file()
    data = json.loads((out_missing / "m_evolution.json").read_text(encoding="utf-8"))
    assert "gif_note" in data and "gif_data_uri" not in data

    # 2. Oversized GIF fails soft via load_gif
    big = tmp_path / "big.gif"
    big.write_bytes(b"GIF89a" + b"\x00" * 100)
    uri, nbytes, note = EE.load_gif(big, max_bytes=50)
    assert uri is None and nbytes == 106 and note is not None

    # 3. Valid tiny GIF embeds in HTML and stays out of JSON
    tiny = tmp_path / "tiny.gif"
    tiny.write_bytes(b"GIF89a\x01\x00\x01\x00\x00\x00\x00;")
    out_ok = tmp_path / "out_ok"
    res_ok = _run_cli(d, "ok", out_ok, "--gif", str(tiny))
    assert res_ok.returncode == 0, res_ok.stderr
    json_ok = json.loads((out_ok / "ok_evolution.json").read_text(encoding="utf-8"))
    assert json_ok["gif_bytes"] == len(tiny.read_bytes())
    assert "gif_data_uri" not in json_ok
    html_ok = (out_ok / "ok_evolution.html").read_text(encoding="utf-8")
    assert "data:image/gif;base64," in html_ok


def test_help_states_cost_and_dependencies_for_optional_extras() -> None:
    res = subprocess.run(
        [sys.executable, "-m", "gitgalaxy.cli", "evolution", "--help"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        check=True,
    )
    help_text = res.stdout
    for flag in ("--blame", "--radius", "--gif"):
        assert flag in help_text
    assert "cost:" in help_text.lower()
