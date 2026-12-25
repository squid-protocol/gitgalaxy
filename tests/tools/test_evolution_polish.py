# ruff: noqa: S101, S603, S607
"""Tests for `gitgalaxy evolution` multi-language support (--lang all + Java/C#/JS/TS/PHP/Ruby/Perl/COBOL),
git release tag markers on timeline charts, and Go/Rust import-graph self-check baselines."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.sensors import evolution as EV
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


@pytest.mark.parametrize(
    ("lang", "ctx", "expected"),
    [
        ("java", "public static int compute(int x) {", "compute"),
        ("csharp", "private async Task<int> FetchAsync(string id)", "FetchAsync"),
        ("javascript", "export async function renderChart(el) {", "renderChart"),
        ("javascript", "const formatPct = (x) => {", "formatPct"),
        ("php", "public function &getHandle($id)", "getHandle"),
        ("ruby", "  def process_order(item)", "process_order"),
        ("perl", "sub parse_record {", "parse_record"),
        ("cobol", "       MAIN-PROCESS SECTION.", "MAIN-PROCESS"),
        ("cobol", "       CALC-TOTAL.", "CALC-TOTAL"),
    ],
)
def test_func_name_for_new_languages(lang: str, ctx: str, expected: str) -> None:
    assert EV.func_name(ctx, lang) == expected


def test_cobol_and_ruby_comment_classifiers() -> None:
    assert EV.COMMENT["cobol"].match("000100* THIS IS A FIXED-FORM COMMENT")
    assert EV.COMMENT["cobol"].match("      * STAR COMMENT")
    assert not EV.COMMENT["cobol"].match("       MOVE A TO B.")
    assert EV.COMMENT["ruby"].match("  # ruby comment")
    assert not EV.COMMENT["ruby"].match("  x = 1 # trailing")


def test_multilang_all_tracks_mixed_repo_and_release_tags(tmp_path: Path) -> None:
    d = tmp_path / "poly"
    d.mkdir()
    _git(d, "init", "-q")
    (d / "core.c").write_text("int c_add(int a, int b)\n{\n    return a + b;\n}\n", encoding="utf-8")
    (d / "app.py").write_text("def py_run(x):\n    y = x\n    return y\n", encoding="utf-8")
    (d / "ui.ts").write_text("export function tsDraw(n: number) {\n  const k = n;\n  return k;\n}\n", encoding="utf-8")
    _commit(d, "initial polyglot", "2020-01-10T00:00:00 +0000")
    _git(d, "tag", "-a", "v1.0.0", "-m", "v1", env={**ENV, "GIT_COMMITTER_DATE": "2020-01-15T00:00:00 +0000"})

    (d / "core.c").write_text("int c_add(int a, int b)\n{\n    return a + b + 1;\n}\n", encoding="utf-8")
    (d / "app.py").write_text("def py_run(x):\n    y = x + 1\n    return y\n", encoding="utf-8")
    (d / "ui.ts").write_text(
        "export function tsDraw(n: number) {\n  const k = n + 1;\n  return k;\n}\n", encoding="utf-8"
    )
    sha = _commit(d, "update all three languages", "2020-07-10T00:00:00 +0000")
    _git(d, "tag", "-a", "v2.0.0", "-m", "v2", env={**ENV, "GIT_COMMITTER_DATE": "2020-07-10T00:00:00 +0000"})

    diff = EV.diff_pass(d, "all", tmp_path / "cache", "poly")
    funcs = set(diff[sha]["funcs"])
    assert ("core.c", "c_add") in funcs
    assert ("app.py", "py_run") in funcs
    assert ("ui.ts", "tsDraw") in funcs

    out_dir = tmp_path / "out"
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "gitgalaxy.cli",
            "evolution",
            str(d),
            "--name",
            "poly",
            "--lang",
            "all",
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
    data = json.loads((out_dir / "poly_evolution.json").read_text(encoding="utf-8"))
    assert data["lang"] == "all"
    assert [r["tag"] for r in data["releases"]] == ["v1.0.0", "v2.0.0"]

    html = (out_dir / "poly_evolution.html").read_text(encoding="utf-8")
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
        runner = tmp_path / "smoke_tags.js"
        runner.write_text(
            harness
            + "\n"
            + script
            + "\nif (errors.length) { process.stderr.write(errors.join('\\n')); process.exit(1); }\n",
            encoding="utf-8",
        )
        nres = subprocess.run(["node", str(runner)], capture_output=True, text=True, check=False)
        assert nres.returncode == 0, nres.stderr


def test_go_import_baseline_matches_package_directory_pairs(tmp_path: Path) -> None:
    db = tmp_path / "go.db"
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE file_data(id INTEGER PRIMARY KEY, file_path TEXT);
        CREATE TABLE edge_data(src_file_id INTEGER, dst_file_id INTEGER, edge_kind TEXT);
        INSERT INTO file_data VALUES (1, 'cmd/app/main.go'), (2, 'pkg/util/util.go');
        INSERT INTO edge_data VALUES (1, 2, 'import');
        """
    )
    con.commit()
    con.close()

    items = [
        ("go.mod", b"module example.com/demo\n\ngo 1.22\n"),
        ("cmd/app/main.go", b'package main\nimport (\n  "fmt"\n  "example.com/demo/pkg/util"\n)\n'),
        ("pkg/util/util.go", b"package util\n"),
    ]
    res = ESC.import_baseline(items, db, "go")
    assert res is not None
    assert res["level"] == "package (directory) pairs"
    assert res["baseline"] == 1
    assert res["recall"] == pytest.approx(1.0)
    assert res["precision"] == pytest.approx(1.0)


def test_rust_import_patterns_read_every_visibility_form_within_one_line() -> None:
    src = b"mod a;\npub mod b;\npub(crate) mod c;\npub(in crate::x) mod d;\npub(\n) mod e;\n"
    assert ESC._RS_MOD.findall(src) == [b"a", b"b", b"c", b"d"]
    use = b"use crate::a;\npub(super) use crate::b::C;\npub(\n) use crate::e;\n"
    assert ESC._RS_USE.findall(use) == [(b"crate", b"a"), (b"crate", b"b::C")]


def test_rust_import_baseline_matches_mod_and_crate_use(tmp_path: Path) -> None:
    db = tmp_path / "rs.db"
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE file_data(id INTEGER PRIMARY KEY, file_path TEXT);
        CREATE TABLE edge_data(src_file_id INTEGER, dst_file_id INTEGER, edge_kind TEXT);
        INSERT INTO file_data VALUES
            (1, 'src/lib.rs'),
            (2, 'src/net.rs'),
            (3, 'src/cli.rs');
        INSERT INTO edge_data VALUES (1, 2, 'import'), (3, 2, 'import');
        """
    )
    con.commit()
    con.close()

    items = [
        ("src/lib.rs", b"pub mod net;\npub mod cli;\n"),
        ("src/net.rs", b"pub fn connect() {}\n"),
        ("src/cli.rs", b"use crate::net::connect;\n"),
    ]
    res = ESC.import_baseline(items, db, "rust")
    assert res is not None
    assert res["baseline"] == 3  # lib->net, lib->cli, cli->net
    assert res["both"] == 2
    assert res["precision"] == pytest.approx(1.0)
