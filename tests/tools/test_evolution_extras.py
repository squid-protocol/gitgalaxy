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
    rad = EE.repair_radius([("f1", "c1"), ("f2", "c1")], diff, {"c1": 1}, [(1, str(db))])
    assert rad is not None
    assert rad["measured"] == 2
    assert rad["outside_set"] == 2
    assert rad["either1"] is not None
    assert rad["either1"]["ratio"] > 1.5
    assert rad["either1"]["lo"] <= rad["either1"]["ratio"] <= rad["either1"]["hi"]
    assert rad["callers1"] is not None and rad["callers1"]["ratio"] > 1.5
    assert rad["callees1"] is not None and rad["callees1"]["ratio"] > 1.5


def _scan(path: Path, funcs: list[str], calls: list[tuple[str, str]]) -> str:
    """A one-file scan DB: equal-size functions `funcs` in a.c and the call edges `calls`."""
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE file_data(id INTEGER PRIMARY KEY, file_path TEXT);
        CREATE TABLE function_data(id INTEGER PRIMARY KEY, file_id INTEGER, func_name TEXT, loc INTEGER);
        CREATE TABLE fcall_data(src_func_id INTEGER, dst_func_id INTEGER, kind TEXT, candidates INTEGER);
        INSERT INTO file_data VALUES (1, 'a.c');
        """
    )
    ids = {fn: i for i, fn in enumerate(funcs, 1)}
    con.executemany("INSERT INTO function_data VALUES (?, 1, ?, 20)", [(i, fn) for fn, i in ids.items()])
    con.executemany("INSERT INTO fcall_data VALUES (?, ?, 'call', 1)", [(ids[a], ids[b]) for a, b in calls])
    con.commit()
    con.close()
    return str(path)


def _touch(*names: str) -> dict[str, list[tuple[str, str]]]:
    return {"funcs": [("a.c", n) for n in names]}


def test_repair_radius_chance_allows_for_every_function_a_fix_touches(tmp_path: Path) -> None:
    # near: n1. One fix touches n1 and p1; the peers of each are the other four of n1, p1..p4 (cause is excluded).
    db = _scan(tmp_path / "s.db", ["cause", "n1", "p1", "p2", "p3", "p4"], [("n1", "cause")])
    rad = EE.repair_radius([("f", "c")], {"c": _touch("cause"), "f": _touch("n1", "p1")}, {"c": 1}, [(1, db)])
    assert rad is not None
    # n1's peers hold no near function (0/4), p1's hold n1 (1/4): chance of any = 1/4, observed 1.
    assert rad["either1"]["ratio"] == 4.0
    # Two far functions, each with one near peer of four: chance of any = 1 - (3/4)^2 = 7/16, not 1/4.
    pairs = [("f", "c"), ("g", "c")]
    diff = {"c": _touch("cause"), "f": _touch("n1", "p1"), "g": _touch("p1", "p2")}
    rad = EE.repair_radius(pairs, diff, {"c": 1}, [(1, db)])
    assert rad is not None and rad["either1"]["ratio"] == round(1 / (1 / 4 + 7 / 16), 3)


def test_repair_radius_two_calls_is_a_chain_not_a_shared_caller(tmp_path: Path) -> None:
    funcs = ["cause", "up", "up2", "sibling", "p1", "p2"]
    db = _scan(tmp_path / "s.db", funcs, [("up", "cause"), ("up2", "up"), ("up", "sibling")])
    diff = {"c": _touch("cause"), "chain": _touch("up2"), "shared": _touch("sibling")}
    chain = EE.repair_radius([("chain", "c")], diff, {"c": 1}, [(1, db)])
    shared = EE.repair_radius([("shared", "c")], diff, {"c": 1}, [(1, db)])
    assert chain is not None and chain["either2"]["ratio"] > 1.0
    assert shared is not None and shared["either2"]["ratio"] == 0.0


def test_repair_radius_reads_each_cause_at_the_first_scan_after_it_and_drops_sweeps(tmp_path: Path) -> None:
    funcs = ["cause", "n1", "p1", "p2"]
    old = _scan(tmp_path / "old.db", funcs, [("n1", "cause")])
    new = _scan(tmp_path / "new.db", funcs, [("p1", "cause")])  # by the later scan n1 no longer calls cause
    many = [f"m{i}" for i in range(EE.MAX_CAUSE_FUNCS + 1)]
    diff = {"early": _touch("cause"), "late": _touch("cause"), "sweep": _touch(*many), "f": _touch("n1")}
    times = {"early": 5, "late": 15, "sweep": 5}
    scans = [(20, new), (10, old)]  # order in the manifest does not matter
    early = EE.repair_radius([("f", "early")], diff, times, scans)
    late = EE.repair_radius([("f", "late")], diff, times, scans)
    assert early is not None and early["scans_used"] == 1 and early["callers1"] is None  # n1 near, no near peer
    assert late is not None and late["callers1"]["ratio"] == 0.0
    both = EE.repair_radius([("f", "early"), ("f", "late"), ("f", "sweep")], diff, times, scans)
    assert both is not None
    assert (both["measured"], both["scans_used"], both["sweeps_dropped"]) == (2, 2, 1)
    assert EE.repair_radius([("f", "late")], diff, times, [(10, old)]) is None  # cause after the last scan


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
