# ruff: noqa: S101, S603, S607
"""Tests for `gitgalaxy evolution --db` and `--snapshots` (#8717): growth, lifetimes, hubs,
function archetypes, comments, older-DB column compatibility, scan self-checks, and JS smoke."""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.sensors import evolution_scans as ES
from gitgalaxy.tools.sensors import evolution_self_check as ESC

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


def _make_scan_db(
    path: Path,
    files: list[tuple[int, str, str, int, int, int, int, int, str | None]],
    funcs: list[tuple[int, int, str, int, int, int, int, float, str | None, int]],
    edges: list[tuple[int, int]] | None = None,
    *,
    legacy_schema: bool = False,
) -> Path:
    con = sqlite3.connect(path)
    if legacy_schema:
        con.executescript(
            """
            CREATE TABLE file_data(id INTEGER PRIMARY KEY, file_path TEXT, total_loc INTEGER, coding_loc INTEGER);
            CREATE TABLE function_data(id INTEGER PRIMARY KEY, file_id INTEGER, func_name TEXT, loc INTEGER);
            """
        )
        for fid, fp, _lang, tloc, cloc, *_ in files:
            con.execute("INSERT INTO file_data VALUES (?, ?, ?, ?)", (fid, fp, tloc, cloc))
        for fnid, fid, name, loc, *_ in funcs:
            con.execute("INSERT INTO function_data VALUES (?, ?, ?, ?)", (fnid, fid, name, loc))
    else:
        con.executescript(
            """
            CREATE TABLE file_data(
                id INTEGER PRIMARY KEY, file_path TEXT, language TEXT, total_loc INTEGER,
                coding_loc INTEGER, doc_loc INTEGER, state_planned_debt INTEGER,
                state_fragile_debt INTEGER, composition_file_archetype TEXT
            );
            CREATE TABLE function_data(
                id INTEGER PRIMARY KEY, file_id INTEGER, func_name TEXT, loc INTEGER,
                has_header_comment INTEGER, is_documented INTEGER, func_fan_in INTEGER,
                func_pagerank REAL, func_archetype TEXT, is_public INTEGER
            );
            CREATE TABLE edge_data(src_file_id INTEGER, dst_file_id INTEGER, edge_kind TEXT);
            CREATE TABLE fcall_data(src_func_id INTEGER, dst_func_id INTEGER, kind TEXT, candidates INTEGER);
            """
        )
        con.executemany("INSERT INTO file_data VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", files)
        con.executemany("INSERT INTO function_data VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", funcs)
        for src, dst in edges or ():
            con.execute("INSERT INTO edge_data VALUES (?, ?, 'import')", (src, dst))
    con.commit()
    con.close()
    return path


def test_kaplan_meier_matches_exact_hand_calculation() -> None:
    # 4 subjects: deaths at t=1 and t=3, censored at t=2 and t=4
    # At t=1: at_risk=4, d=1 -> S=0.75
    # At t=3: at_risk=2, d=1 -> S=0.75 * 0.5 = 0.375
    sv = ES.km([1.0, 2.0, 3.0, 4.0], [True, False, True, False], [0.0, 1.0, 2.0, 3.0, 4.0])
    assert sv == pytest.approx([1.0, 0.75, 0.75, 0.375, 0.375])


def test_parse_snapshot_interval_and_select_commits(tmp_path: Path) -> None:
    assert ES.parse_snapshot_interval_days("3m") == 90
    assert ES.parse_snapshot_interval_days("1y") == 365
    assert ES.parse_snapshot_interval_days("14d") == 14
    with pytest.raises(ValueError, match="invalid --snapshots"):
        ES.parse_snapshot_interval_days("bad")

    d = tmp_path / "repo"
    d.mkdir()
    _git(d, "init", "-q")
    (d / "a.c").write_text("int f(void) { return 1; }\n", encoding="utf-8")
    c1 = _commit(d, "c1", "2020-01-01T00:00:00 +0000")
    (d / "a.c").write_text("int f(void) { return 2; }\n", encoding="utf-8")
    _commit(d, "c2", "2020-01-15T00:00:00 +0000")
    (d / "a.c").write_text("int f(void) { return 3; }\n", encoding="utf-8")
    c3 = _commit(d, "c3", "2020-06-01T00:00:00 +0000")
    picked = ES.select_snapshot_commits(d, 90)
    assert [sha for sha, _ in picked] == [c1, c3]


def test_older_engine_db_missing_columns_degrades_gracefully(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.c").write_text("int f(void)\n{\n return 1;\n}\n", encoding="utf-8")
    _commit(repo, "init", "2020-01-01T00:00:00 +0000")

    db = _make_scan_db(
        tmp_path / "legacy.db",
        files=[(1, "a.c", "c", 10, 8, 0, 0, 0, None)],
        funcs=[(1, 1, "f", 4, 0, 0, 0, 0.0, None, 0)],
        legacy_schema=True,
    )
    out_dir = tmp_path / "out"
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "gitgalaxy.cli",
            "evolution",
            str(repo),
            "--name",
            "legacy",
            "--lang",
            "c",
            "--db",
            str(db),
            "--no-validate",
            "--out",
            str(out_dir),
            "--cache",
            str(tmp_path / "cache"),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        check=False,
    )
    assert res.returncode == 0, res.stderr
    data = json.loads((out_dir / "legacy_evolution.json").read_text(encoding="utf-8"))
    assert data["mode"] == "scans"
    assert data["hubs"] is None
    assert data["archetypes"] is None
    assert any("func_fan_in" in n for n in data["scan_notes"])
    assert not (tmp_path / "legacy.db-wal").exists()


def test_former_hub_pattern_is_portable_ere_and_matches_whole_names(tmp_path: Path) -> None:
    # macOS git has no `\b` in -E patterns: a backslash may only escape an ERE metacharacter.
    for name in ("log_emit", "operator+", "~Logger", "a.b$c", "operator[]"):
        assert not re.search(r"\\[^][\\.^$*+?(){}|]", ES._name_call_ere(name)), name

    _git(tmp_path, "init", "-q")
    (tmp_path / "a.c").write_text(
        "int my_log_emit(int x);\nint log_emit2(int x);\nlog_emit(1);\n\tx = log_emit(2);\nT operator+(T a);\n",
        encoding="utf-8",
    )
    _commit(tmp_path, "init", "2020-01-01T00:00:00 +0000")

    def lines(name: str) -> list[str]:
        out = _git(tmp_path, "grep", "-n", "-E", ES._name_call_ere(name), "HEAD")
        return [row.split(":")[2] for row in out.splitlines()]

    assert lines("log_emit") == ["3", "4"]
    assert lines("operator+") == ["5"]


def test_multi_snapshot_growth_hubs_former_hub_grep_and_skips_tiny_first_scan(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.c").write_text('#include "a.h"\nint hub_main(void) { return 1; }\n', encoding="utf-8")
    (repo / "a.h").write_text("int hub_main(void);\n", encoding="utf-8")
    (repo / "log").mkdir()
    (repo / "log" / "logger.c").write_text("int log_emit(int x) { return x; }\n", encoding="utf-8")
    (repo / "third_party").mkdir()
    (repo / "third_party" / "ext.c").write_text("int ext_fn(void) { return 0; }\n", encoding="utf-8")
    c0 = _commit(repo, "tiny initial", "2020-01-01T00:00:00 +0000")
    (repo / "a.c").write_text('#include "a.h"\nint hub_main(void) { return 2; }\n', encoding="utf-8")
    c1 = _commit(repo, "grow to 105 funcs", "2021-01-01T00:00:00 +0000")
    (repo / "a.c").write_text('#include "a.h"\nint hub_main(void) { return 3; }\n', encoding="utf-8")
    c2 = _commit(repo, "move and drop", "2022-01-01T00:00:00 +0000")

    # Snap 0: tiny (< 100 functions) -> should be skipped automatically
    db0 = _make_scan_db(
        tmp_path / "s0.db",
        files=[(1, "a.c", "c", 20, 15, 3, 1, 0, "Compute Cores")],
        funcs=[(1, 1, "hub_main", 10, 1, 1, 5, 0.2, "Compute Cores", 1)],
    )
    # Snap 1: 105 functions including `log_emit` as a big hub
    funcs1 = [
        (i, 1, f"fn_{i}", 10 + (i % 5), 1, 1, 100 - i if i < 20 else 1, 0.5 / i, "Compute Cores", 1)
        for i in range(1, 105)
    ]
    funcs1.append((200, 1, "log_emit", 15, 1, 1, 500, 0.9, "Defensive Guards", 1))
    db1 = _make_scan_db(
        tmp_path / "s1.db",
        files=[
            (1, "a.c", "c", 500, 400, 80, 4, 2, "Compute Cores"),
            (2, "a.h", "c", 50, 40, 10, 0, 0, "file_cluster_0"),
        ],
        funcs=funcs1,
        edges=[(1, 2)],
    )
    # Snap 2: 110 functions; `log_emit` missing from scan (simulating #8708 ignored `log/` dir), `fn_1` moved to a.h
    funcs2 = [
        (1, 2, "fn_1", 12, 1, 1, 200, 0.8, "Compute Cores", 1),
        *((i, 1, f"fn_{i}", 10, 1, 1, 100 - i if i < 20 else 1, 0.4 / i, "State Mutators", 1) for i in range(2, 111)),
    ]
    db2 = _make_scan_db(
        tmp_path / "s2.db",
        files=[
            (1, "a.c", "c", 550, 440, 90, 5, 1, "Compute Cores"),
            (2, "a.h", "c", 60, 50, 10, 0, 0, "file_cluster_0"),
        ],
        funcs=funcs2,
        edges=[(1, 2)],
    )
    manifest = tmp_path / "snapshots.json"
    manifest.write_text(
        json.dumps(
            [
                {"label": "2020 Q1", "date": "2020-01-01", "commit": c0, "db": str(db0)},
                {"label": "2021 Q1", "date": "2021-01-01", "commit": c1, "db": str(db1)},
                {"label": "2022 Q1", "date": "2022-01-01", "commit": c2, "db": str(db2)},
            ]
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "gitgalaxy.cli",
            "evolution",
            str(repo),
            "--name",
            "multi",
            "--lang",
            "c",
            "--db",
            str(manifest),
            "--out",
            str(out_dir),
            "--cache",
            str(tmp_path / "cache"),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        check=False,
    )
    assert res.returncode == 0, res.stderr
    data = json.loads((out_dir / "multi_evolution.json").read_text(encoding="utf-8"))

    # Tiny first scan (1 function) was skipped -> only 2 quarters remain
    assert len(data["quarters"]) == 2
    assert data["quarters"][0]["label"] == "2021 Q1"
    assert data["quarters"][1]["births_moved"] >= 1  # fn_1 moved from a.c to a.h

    # Former hub `log_emit` is caught by `git grep` as still defined in log/logger.c
    former_by_name = {f["function"]: f for f in data["hubs"]["former"]}
    assert "log_emit" in former_by_name
    assert former_by_name["log_emit"]["still_defined_in"] == "log/logger.c"

    # Archetypes present with engine definitions, and file_cluster_0 withheld
    assert data["archetypes"] is not None
    assert any(a["label"] == "State Mutators" for a in data["archetypes"]["now"])

    # Coverage self-check separates vendored third_party/ from default-ignored log/ (#8708)
    checks = {r["id"]: r for r in data["self_check"]["rows"]}
    assert "coverage" in checks
    cov = checks["coverage"]["data"]
    assert cov["vendored_on_purpose"] == 1
    assert cov["unexplained"] == 1
    assert any(d["directory"] == "log" and d["default_ignore_name"] for d in cov["top_missing"])

    # Import baseline matched a.c -> a.h
    assert "imports" in checks
    assert checks["imports"]["data"]["recall"] == pytest.approx(1.0)

    # Standing rating present for C
    assert data["self_check"]["standing"]["reference"] == "libclang"

    # HTML smoke test in Node (if available)
    html = (out_dir / "multi_evolution.html").read_text(encoding="utf-8")
    assert "cdnjs.cloudflare.com" not in html
    if shutil.which("node"):
        assert "<script>" in html and "</script>" in html
        script = html.split("<script>", 1)[1].rsplit("</script>", 1)[0]
        harness = """
const errors = [];
console.error = (...a) => errors.push(a.join(" "));
function makeNode(tag) {
  return {
    tagName: tag, children: [], attrs: {},
    dataset: { wiki: "08-31-evolution-report", base: "Section" },
    hidden: false, innerHTML: "", textContent: "", href: "", target: "", rel: "", onclick: null,
    setAttribute(k, v) { this.attrs[k] = String(v); },
    appendChild(c) { this.children.push(c); return c; },
    querySelector(sel) { return makeNode(sel); },
  };
}
const nodes = new Map();
global.document = {
  getElementById(id) { if (!nodes.has(id)) nodes.set(id, makeNode(id)); return nodes.get(id); },
  querySelectorAll() { return [makeNode("a")]; },
  createElementNS(_ns, tag) { return makeNode(tag); },
};
"""
        runner = tmp_path / "smoke_scan.js"
        runner.write_text(
            harness
            + "\n"
            + script
            + "\nif (errors.length) { process.stderr.write(errors.join('\\n')); process.exit(1); }\n",
            encoding="utf-8",
        )
        nres = subprocess.run(["node", str(runner)], capture_output=True, text=True, check=False)
        assert nres.returncode == 0, nres.stderr


def test_rating_combines_live_and_standing() -> None:
    rows = [
        {"id": "coverage", "status": "ok"},
        {"id": "imports", "status": "ok"},
        {"id": "functions", "status": "warn"},
    ]
    r = ESC.rating(rows, "c")
    assert r is not None
    assert r["label"] == "Fair"
    assert r["standing_label"] == "Fair"
    assert "libclang" in r["text"]
