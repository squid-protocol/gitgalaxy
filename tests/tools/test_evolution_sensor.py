# ruff: noqa: S101, S603, S607
"""Tests for `gitgalaxy evolution` (git-only core, #8716): diff parser fixtures, language diff drivers,
comment classifier, trailer resolution, streaming commit loader, empty/hostile repos, JSON schema,
offline HTML guarantees, and a Node.js console-error smoke test."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.sensors import evolution as EV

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


def _new_repo(tmp: Path) -> Path:
    d = tmp / "r"
    d.mkdir(parents=True)
    _git(d, "init", "-q")
    _git(d, "config", "commit.gpgsign", "false")
    return d


def _commit(d: Path, msg: str, date: str = "2020-01-01T00:00:00 +0000") -> str:
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", msg, env={**ENV, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    return _git(d, "rev-parse", "HEAD").strip()


def _cfile(n: int, body: str = "return 1;") -> str:
    return "".join(f"int f{i}(int x)\n{{\n    {body}\n}}\n\n" for i in range(n))


def _run_cli(repo: Path, name: str, out: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(REPO)}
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
        env=env,
        check=False,
    )


# ---------------------------------------------------------------------------
# Diff parser fixtures
# ---------------------------------------------------------------------------


def test_paths_with_spaces_non_ascii_and_deletions(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "with space.c").write_text(_cfile(2), encoding="utf-8")
    (d / "é.c").write_text(_cfile(2), encoding="utf-8")
    (d / "gone.c").write_text(_cfile(2), encoding="utf-8")
    _commit(d, "add files")

    (d / "with space.c").write_text(_cfile(2, "return 2;"), encoding="utf-8")
    (d / "é.c").write_text(_cfile(2, "return 3;"), encoding="utf-8")
    sha = _commit(d, "change", "2020-01-02T00:00:00 +0000")

    (d / "gone.c").unlink()
    (d / "with space.c").write_text(_cfile(2, "return 4;"), encoding="utf-8")
    sha2 = _commit(d, "delete one, edit another", "2020-01-03T00:00:00 +0000")

    data = EV.diff_pass(d, "c", tmp_path / "cache", "x")
    assert "with space.c" in data[sha]["files"]
    assert "é.c" in data[sha]["files"]
    assert any(f[0] == "é.c" for f in data[sha]["funcs"])
    assert "gone.c" in data[sha2]["files"]
    assert data[sha2]["rem"] > 0


def test_renames_and_binary_files(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "old.c").write_text(_cfile(2), encoding="utf-8")
    (d / "blob.bin").write_bytes(b"\x00\x01\x02\x03\xff\xfe")
    _commit(d, "init")

    _git(d, "mv", "old.c", "renamed.c")
    (d / "renamed.c").write_text(_cfile(2, "return 9;"), encoding="utf-8")
    (d / "blob.bin").write_bytes(b"\x00\x99\x88\x77\xff\xfe")
    sha = _commit(d, "rename and update binary", "2020-01-02T00:00:00 +0000")

    data = EV.diff_pass(d, "c", tmp_path / "cache", "x")
    assert "renamed.c" in data[sha]["files"]
    assert "blob.bin" not in data[sha]["files"]
    assert any(f[0] == "renamed.c" for f in data[sha]["funcs"])


def test_content_lines_that_look_like_headers(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text("int f(void)\n{\n    int x = 0;\n-- x;\n    return x;\n}\n", encoding="utf-8")
    _commit(d, "init")
    (d / "a.c").write_text("int f(void)\n{\n    int x = 0;\n    x -- ;\n    return x;\n}\n", encoding="utf-8")
    sha = _commit(d, "change", "2020-01-02T00:00:00 +0000")
    data = EV.diff_pass(d, "c", tmp_path / "cache", "x")
    assert data[sha]["add"] == 1
    assert data[sha]["rem"] == 1
    assert data[sha]["files"] == ["a.c"]


def test_cache_key_changes_with_language(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(1), encoding="utf-8")
    _commit(d, "init")
    EV.diff_pass(d, "c", tmp_path / "cache", "x")
    EV.diff_pass(d, "python", tmp_path / "cache", "x")
    assert len(list((tmp_path / "cache").glob("diff_x_*.json.gz"))) == 2


# ---------------------------------------------------------------------------
# Language diff drivers & classifiers
# ---------------------------------------------------------------------------


def _edit_names(tmp_path: Path, fname: str, v1: str, v2: str, lang: str) -> set[str]:
    d = _new_repo(tmp_path)
    (d / fname).write_text(v1, encoding="utf-8")
    _commit(d, "add")
    (d / fname).write_text(v2, encoding="utf-8")
    sha = _commit(d, "change", "2020-01-02T00:00:00 +0000")
    data = EV.diff_pass(d, lang, tmp_path / "cache", "x")
    return {f[1] for f in data[sha]["funcs"]}


def test_python_method_edit_is_attributed_to_the_method(tmp_path: Path) -> None:
    def body(n: int) -> str:
        return (
            "class A:\n"
            "    def helper(self):\n"
            "        return 1\n\n"
            "    def target(self):\n"
            "        x = 1\n"
            "        y = 2\n"
            f"        return {n}\n\n"
            "    def other(self):\n"
            "        return 3\n"
        )

    assert _edit_names(tmp_path, "m.py", body(1), body(2), "python") == {"target"}


def test_rust_method_edit_is_attributed_to_the_method(tmp_path: Path) -> None:
    def body(n: int) -> str:
        return (
            "struct A;\n"
            "impl A {\n"
            "    fn helper(&self) -> i32 {\n"
            "        1\n"
            "    }\n\n"
            "    fn target(&self) -> i32 {\n"
            "        let x = 1;\n"
            "        let y = 2;\n"
            f"        {n}\n"
            "    }\n\n"
            "    fn other(&self) -> i32 {\n"
            "        3\n"
            "    }\n"
            "}\n"
        )

    assert _edit_names(tmp_path, "m.rs", body(1), body(2), "rust") == {"target"}


def test_fortran_free_and_fixed_form_and_uppercase_extensions(tmp_path: Path) -> None:
    def free(n: int) -> str:
        return (
            "module m\ncontains\n"
            "  subroutine helper(a)\n    real :: a\n    a = 1.0\n  end subroutine helper\n\n"
            f"  subroutine target(a)\n    real :: a\n    a = 2.0\n    a = a + {n}.0\n  end subroutine target\n\n"
            "  real function other(a)\n    real :: a\n    other = a\n  end function other\n"
            "end module m\n"
        )

    assert _edit_names(tmp_path / "free", "m.F90", free(1), free(2), "fortran") == {"target"}

    def fixed(n: int) -> str:
        return (
            "      SUBROUTINE HELPER(A)\n      REAL A\n      A = 1.0\n      RETURN\n      END\n\n"
            f"      SUBROUTINE TARGET(A)\n      REAL A\n      A = 2.0\n      A = A + {n}.0\n      RETURN\n      END\n"
        )

    (tmp_path / "fixed").mkdir()
    assert _edit_names(tmp_path / "fixed", "m.F", fixed(1), fixed(2), "fortran") == {"TARGET"}


def test_fortran_comment_classifier() -> None:
    cm = EV.COMMENT["fortran"]
    for line in (
        "! free-form comment",
        "   ! indented comment",
        "C fixed-form comment",
        "c lower-case fixed",
        "* star comment",
        "",
        "   ",
    ):
        assert cm.match(line), line
    for line in ("call foo(a)", "      CALL FOO(A)", "  x = 1.0 ! trailing", "      continue", "cat = 1"):
        assert not cm.match(line), line


def test_fortran_function_name_forms() -> None:
    cases = (
        ("subroutine foo(a, b)", "foo"),
        ("SUBROUTINE FOO(A)", "FOO"),
        ("end subroutine foo", "foo"),
        ("real function bar(x)", "bar"),
        ("module m", "m"),
        ("program main", "main"),
    )
    for ctx, want in cases:
        assert EV.func_name(ctx, "fortran") == want, ctx


def test_c_comment_classifier() -> None:
    cm = EV.COMMENT["c"]
    for line, is_comment in (
        ("/* x */", True),
        (" * text", True),
        (" */", True),
        ("// x", True),
        ("", True),
        ("*q = 2;", False),
        ("**p = 1;", False),
        ("x = 1; // y", False),
    ):
        assert bool(cm.match(line)) is is_comment, line


def test_is_test() -> None:
    assert EV.is_test("tests/foo.c")
    assert EV.is_test("src/foo_test.c")
    assert not EV.is_test("src/latest.c")


def test_trailer_resolution_same_second_and_short_hash_and_streaming(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(1), encoding="utf-8")
    a = _commit(d, "cause")
    (d / "a.c").write_text(_cfile(1, "return 2;"), encoding="utf-8")
    b = _commit(d, f'fix a thing\n\nLong commit body text.\nFixes: {a[:12]} ("cause")')
    commits = EV.load_commits(d)
    assert EV.resolve_pairs(commits) == [(b, a)]
    # Streaming memory guarantee: full commit bodies are not retained in memory.
    for entry in commits.values():
        assert "body" not in entry


# ---------------------------------------------------------------------------
# End-to-end, security, schema, offline & JS console-error smoke tests
# ---------------------------------------------------------------------------


def test_empty_repository_fails_clearly(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    r = _run_cli(d, "empty", tmp_path / "o")
    assert r.returncode != 0
    assert "Traceback" not in r.stderr


def test_repository_without_fixes_or_trailers(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(2), encoding="utf-8")
    _commit(d, "add code")
    r = _run_cli(d, "clean", tmp_path / "o")
    assert r.returncode == 0, r.stderr
    data = json.loads((tmp_path / "o" / "clean_evolution.json").read_text(encoding="utf-8"))
    assert data["pairs"] == 0
    assert data["mode"] == "git-only"


def test_hostile_text_does_not_reach_the_page_unescaped(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(70), encoding="utf-8")
    _commit(d, "init")
    (d / "a.c").write_text(_cfile(70, "return 2;"), encoding="utf-8")
    _commit(d, 'Cleanup </script><script>document.title="PWNED"</script> "q" \u2028', "2020-01-02T00:00:00 +0000")
    r = _run_cli(d, "hostile", tmp_path / "o")
    assert r.returncode == 0, r.stderr
    html = (tmp_path / "o" / "hostile_evolution.html").read_text(encoding="utf-8")
    data_block = html[html.index("const DATA = ") : html.index("const Q = ")]
    assert "</script" not in data_block.lower()
    assert "<script" not in data_block.lower()
    assert "\u2028" not in data_block


def test_bad_name_and_bad_link_base_rejected(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(1), encoding="utf-8")
    _commit(d, "init")
    assert _run_cli(d, "bad/name", tmp_path / "o").returncode != 0
    assert _run_cli(d, "ok", tmp_path / "o", "--link-base", "javascript:alert(1)").returncode != 0
    assert _run_cli(d, "ok", tmp_path / "o", "--link-base", "http://example.com").returncode != 0


def test_json_schema_and_self_check_invariants(tmp_path: Path) -> None:
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(3), encoding="utf-8")
    _commit(d, "initial import", "2020-01-01T00:00:00 +0000")
    (d / "a.c").write_text(_cfile(3, "return 10;"), encoding="utf-8")
    cause = _commit(d, "add core feature logic", "2020-01-10T00:00:00 +0000")
    (d / "a.c").write_text(_cfile(3, "return 2;"), encoding="utf-8")
    _commit(d, f"fix null check\n\nFixes: {cause[:12]}\nCc: stable@vger.kernel.org", "2020-02-10T00:00:00 +0000")

    out_dir = tmp_path / "o"
    r = _run_cli(d, "sample", out_dir)
    assert r.returncode == 0, r.stderr

    data = json.loads((out_dir / "sample_evolution.json").read_text(encoding="utf-8"))
    required_keys = {
        "schema_version",
        "name",
        "lang",
        "generated",
        "mode",
        "span",
        "commits",
        "commits_with_functions",
        "function_edits",
        "composition_edits",
        "composition_commits",
        "categories",
        "label_quality",
        "largest_sweeps",
        "sweep_count",
        "lag_hist",
        "lag_median_days",
        "pairs",
        "pairs_all",
        "pairs_dropped_no_function_share",
        "same_function_overall",
        "cause_types",
        "stable_lag",
        "repeat_spots",
        "most_fixed",
        "size_bands",
        "fix_definition",
        "blame_complete",
        "size_bands_basis",
        "git_quarters",
        "self_check",
        "link_base",
    }
    assert required_keys <= set(data.keys())
    assert data["schema_version"] == 1
    assert data["commits"] == 3
    assert data["pairs"] == 1
    assert abs(sum(data["composition_edits"].values()) - 1.0) < 1e-6

    checks = {row["id"]: row for row in data["self_check"]["rows"]}
    assert set(checks.keys()) == {"commits", "reconcile", "shares", "pairs"}
    assert checks["commits"]["status"] == "ok"
    assert checks["reconcile"]["status"] == "ok"
    assert checks["shares"]["status"] == "ok"
    assert checks["pairs"]["status"] == "fail"  # < 30 pairs

    # Offline HTML guarantee: zero CDN / external script / external font links
    html = (out_dir / "sample_evolution.html").read_text(encoding="utf-8")
    assert "cdnjs.cloudflare.com" not in html
    assert "fonts.googleapis.com" not in html
    assert not re.search(r"<script[^>]+src=", html, re.I)
    assert not re.search(r"<link[^>]+href=[\"']https?://", html, re.I)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_rendered_page_js_smoke_no_console_errors(tmp_path: Path) -> None:
    """Execute the rendered page's inline script under Node with a minimal DOM mock and assert zero errors."""
    d = _new_repo(tmp_path)
    (d / "a.c").write_text(_cfile(65), encoding="utf-8")
    c0 = _commit(d, "add initial suite", "2020-01-01T00:00:00 +0000")
    (d / "a.c").write_text(_cfile(65, "return 2;"), encoding="utf-8")
    _commit(d, "sweep all functions", "2020-04-01T00:00:00 +0000")
    # Add 32 fix commits citing c0 so repair timing & histograms exercise their populated branches too.
    for i in range(32):
        (d / "a.c").write_text(_cfile(65, f"return {i + 3};"), encoding="utf-8")
        _commit(d, f"fix bug {i}\n\nFixes: {c0[:12]}", f"2021-01-{(i % 28) + 1:02d}T00:00:00 +0000")

    out_dir = tmp_path / "o"
    r = _run_cli(d, "smoke", out_dir)
    assert r.returncode == 0, r.stderr
    html = (out_dir / "smoke_evolution.html").read_text(encoding="utf-8")
    assert "<script>" in html and "</script>" in html
    script = html.split("<script>", 1)[1].rsplit("</script>", 1)[0]

    harness = """
const errors = [];
console.error = (...a) => errors.push(a.join(" "));
function makeNode(tag) {
  const n = {
    tagName: tag,
    children: [],
    attrs: {},
    dataset: { wiki: "08-31-evolution-report", base: "Section" },
    hidden: false,
    innerHTML: "",
    textContent: "",
    href: "",
    target: "",
    rel: "",
    onclick: null,
    setAttribute(k, v) { this.attrs[k] = String(v); },
    appendChild(c) { this.children.push(c); return c; },
    querySelector(sel) { return makeNode(sel); },
  };
  return n;
}
const nodes = new Map();
global.document = {
  getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, makeNode(id));
    return nodes.get(id);
  },
  querySelectorAll() { return [makeNode("a")]; },
  createElementNS(_ns, tag) { return makeNode(tag); },
};
"""
    runner = tmp_path / "smoke_check.js"
    runner.write_text(
        harness
        + "\n"
        + script
        + "\nif (errors.length) { process.stderr.write(errors.join('\\n')); process.exit(1); }\n",
        encoding="utf-8",
    )
    res = subprocess.run(["node", str(runner)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
