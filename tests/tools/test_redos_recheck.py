"""redos_recheck.py: what it collects, what counts as changed, how it re-writes for ECMAScript, and when it fails.

The analyser is faked, so these run without Node. The one real-recheck test skips unless ci/recheck is installed; in
CI the tool's own canary proves the installed analyser answers before any verdict is read.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redos_recheck as rr  # noqa: E402

SAFE = {"status": "safe"}
EXPONENTIAL = {"status": "vulnerable", "complexity": {"type": "exponential", "summary": "exponential"}}


def poly(degree):
    return {"status": "vulnerable", "complexity": {"type": "polynomial", "degree": degree, "summary": f"{degree}th"}}


def fake(verdicts=None):
    """An analyser answering by translated source; anything unlisted is safe, the canary answers correctly."""
    table = {"^(?:(a+)+)$": EXPONENTIAL, "^(a+)+$": EXPONENTIAL, **(verdicts or {})}
    asked = []

    def run(items):
        asked.extend(i["source"] for i in items)
        return [dict(table.get(i["source"], SAFE)) for i in items]

    run.asked = asked
    return run


def entry(source, previous=(), flags=0):
    return {"source": source, "flags": flags, "keys": [f"m:{source}"], "previous": [list(p) for p in previous]}


def outcomes(entries, runner):
    return [outcome for outcome, _, _ in rr.judge(entries, runner)]


# ---------------------------------------------------------------- collection


def test_walks_compiled_lazy_nested_and_rules_strings():
    class LazyPattern:
        pattern = "lazy+"
        _flags = re.M

        @property
        def flags(self):
            raise AssertionError("reading .flags compiles the pattern")

    out: dict = {}
    value = {
        "python": {"rules": {"branch": "if|for", "io": [re.compile("open", re.I)], "none": None}, "note": "a+"},
        "shared": (LazyPattern(), {re.compile(b"by+tes")}),
    }
    value["cycle"] = value
    rr.walk_patterns(value, "m:DEFS", out, set())
    assert sorted(v[0] for v in out.values()) == ["by+tes", "if|for", "lazy+", "open"]
    assert out["m:DEFS.python.rules.branch"] == ("if|for", 0, False)
    assert out["m:DEFS.python.rules.io[0]"] == ("open", re.I, False)
    assert out["m:DEFS.shared[0]"] == ("lazy+", re.M, False)
    assert next(v for v in out.values() if v[0] == "by+tes")[2] is True


def test_reads_literal_re_calls_with_their_flags_and_scope():
    code = """
import re as _re, re
TOP = re.compile("t+", re.I | re.M)
def f(x):
    re.sub("a+", "", x, 0, re.S)
    _re.split("b+", x, flags=_re.I)
    re.search(PATTERN, x)
    re.escape("c+")
class K:
    def g(self, x):
        return re.findall(rb"d+", x)
"""
    found = rr.literal_patterns(code, "gitgalaxy/m.py")
    assert found == {
        "gitgalaxy/m.py::#0": ("t+", re.I | re.M, False),
        "gitgalaxy/m.py::f#0": ("a+", re.S, False),
        "gitgalaxy/m.py::f#1": ("b+", re.I, False),
        "gitgalaxy/m.py::K.g#0": ("d+", 0, True),
    }


def test_changed_means_a_new_source_flags_pair():
    base = {
        "kept": ("k+", 0, False),
        "edited": ("e+", 0, False),
        "reflagged": ("f+", 0, False),
        "shifted#0": ("s+", 0, False),
        "moved_from": ("m+", 0, False),
    }
    head = {
        "kept": ("k+", 0, False),
        "edited": ("e++x", 0, False),
        "reflagged": ("f+", int(re.M), False),
        "shifted#0": ("new+", 0, False),
        "shifted#1": ("s+", 0, False),
        "moved_to": ("m+", 0, False),
        "added": ("e++x", 0, False),
    }
    got = {e["source"] + str(e["flags"]): e for e in rr.changed(base, head)}
    assert sorted(got) == sorted(["e++x0", f"f+{int(re.M)}", "new+0"])
    assert got["e++x0"]["keys"] == ["added", "edited"]
    assert got["e++x0"]["previous"] == [("e+", 0)]
    # "s+" only shifted to another ordinal, so it is not what "new+" replaced.
    assert got["new+0"]["previous"] == []


# ---------------------------------------------------------------- translation


@pytest.mark.parametrize(
    ("source", "flags", "expected"),
    [
        (r"abc_1", 0, r"abc_1"),
        (r"a b/<", 0, r"a\x20b\x2f\x3c"),
        ("\xe9\u2603", 0, "\\xe9\\u2603"),
        (r"[^a-z\d\s\W]x", 0, r"[^a-z\d\s\W]x"),
        (r"[^x]", 0, r"[^x]"),
        (r".", 0, r"[^\x0a]"),
        (r".", re.S, r"[\s\S]"),
        (r"(?:ab)*c+?d{2}e{1,3}f{2,}g?", 0, r"(?:ab)*c+?d{2}e{1,3}f{2,}g?"),
        (r"(ab)+", 0, r"(ab)+"),
        (r"(?:a+)*", 0, r"(?:a+)*"),
        (r"foo|bar", 0, r"(?:foo|bar)"),
        (r"^a$\b\B", 0, r"^a$\b\B"),
        (r"\Aa\Z", 0, r"^a$"),
        (r"\Aa\Z", re.M, r"(?<![\s\S])a(?![\s\S])"),
        (r"(?=a)(?!b)(?<=c)(?<!d)", 0, r"(?=a)(?!b)(?<=c)(?<!d)"),
        (r"(?P<q>x)(?P=q)\1", 0, r"(x)(?:\1)(?:\1)"),
        ("a  # a comment\n b +", re.X, r"ab+"),
        (r"(?!)", 0, r"(?!)"),
    ],
)
def test_translation(source, flags, expected):
    js, _, approximated = rr.translate(source, flags)
    assert (js, approximated) == (expected, False)


def test_flags_possessive_and_wide_characters():
    assert rr.translate("(?ims)a.", 0)[:2] == (r"a[\s\S]", "im")
    assert rr.translate("\U0001f600+", 0)[:2] == (r"\u{1f600}+", "u")
    assert rr.translate("a++b", 0) == ("a+b", "", True)
    assert rr.translate("(?>ab)", 0) == ("(?:ab)", "", True)


@pytest.mark.parametrize("source", [r"(a)?(?(1)b|c)", r"(?i:a)b"])
def test_untranslatable_is_named_never_counted_safe(source):
    with pytest.raises(rr.Unsupported):
        rr.translate(source, 0)
    assert outcomes([entry(source)], fake()) == ["not-analysed"]


# ---------------------------------------------------------------- verdicts


def test_verdict_policy():
    runner = fake(
        {
            "quad+": poly(2),
            "cube+": poly(3),
            "unk+": {"status": "unknown", "error": "timeout"},
            "late+": {"status": "over-budget"},
            "(?:p+)+": EXPONENTIAL,
        }
    )
    entries = [entry(s) for s in ("ok", "quad+", "cube+", "unk+", "late+")] + [entry("(?:p++)+")]
    assert outcomes(entries, runner) == ["safe", "warn", "fail", "unknown", "over-budget", "warn"]


def test_fails_only_when_worse_than_what_it_replaced():
    runner = fake({"new3+": poly(3), "new4+": poly(4), "old3+": poly(3), "old2+": poly(2), "exp+": EXPONENTIAL})
    same = entry("new3+", previous=[("old3+", 0)])
    worse = entry("new4+", previous=[("old3+", 0)])
    from_quadratic = entry("exp+", previous=[("old2+", 0)])
    untranslatable_before = entry("new3+", previous=[("(?i:a)b", 0)])
    assert outcomes([same, worse, from_quadratic, untranslatable_before], runner) == ["warn", "fail", "fail", "fail"]


def test_a_fuzz_estimate_fails_only_when_python_is_slow_on_the_attack(monkeypatch):
    monkeypatch.setattr(rr, "CONFIRM_TIMEOUT_S", 1)
    fuzz = {"status": "vulnerable", "complexity": {"type": "polynomial", "degree": 4, "summary": "4th", "isFuzz": True}}
    runner = fake(
        {
            "(a+)+$": {**fuzz, "input": "a" * 40 + "!"},
            "b{0,300}c": {**fuzz, "input": "b" * 400},
            "(?=d)e+": fuzz,
        }
    )
    results = rr.judge([entry("(a+)+$"), entry("b{0,300}c"), entry("(?=d)e+")], runner)
    assert [o for o, _, _ in results] == ["fail", "warn", "warn"]
    assert "not confirmed" in results[1][2] and "no attack string" in results[2][2]


def test_previous_patterns_are_analysed_only_for_would_be_failures():
    runner = fake({"quad+": poly(2)})
    rr.judge([entry("quad+", previous=[("before+", 0)])], runner)
    assert "before+" not in runner.asked


@pytest.mark.parametrize(
    "run",
    [
        lambda items: [dict(SAFE) for _ in items],
        lambda items: [dict(EXPONENTIAL) for _ in items],
        lambda items: [{"status": "unknown"} for _ in items],
        lambda items: [],
    ],
)
def test_an_analyser_that_fails_the_canary_is_an_error_even_with_nothing_changed(run):
    with pytest.raises(rr.AnalyserError):
        rr.judge([], run)


def test_a_missing_analyser_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(rr, "RECHECK_DIR", tmp_path)
    with pytest.raises(rr.AnalyserError, match="npm ci"):
        rr.run_recheck([])


# ---------------------------------------------------------------- end to end on a small repository


def git(repo, *args):
    cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    subprocess.run(cmd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    registry = root / "gitgalaxy" / "standards" / "language_standards"
    registry.mkdir(parents=True)
    (root / "gitgalaxy" / "__init__.py").write_bytes(b"")
    (root / "gitgalaxy" / "standards" / "__init__.py").write_bytes(b"")
    (registry / "__init__.py").write_bytes(b'import re\nWORD = r"[a-z]+"\nHEAD = re.compile("^" + WORD)\n')
    (root / "gitgalaxy" / "scan.py").write_bytes(b'import re\ndef f(x):\n    return re.search("x+y", x)\n')
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "checkout", "-q", "-b", "change")
    return root


def run_main(repo, runner, *extra):
    return rr.main(["--repo", str(repo), "--base", "main", *extra], runner=runner)


def test_a_planted_catastrophic_pattern_turns_the_run_red(repo, capsys, monkeypatch, tmp_path):
    """The gate control for the Small Audits step: committed bad pattern in, exit 1 out."""
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    (repo / "gitgalaxy" / "scan.py").write_bytes(b'import re\ndef f(x):\n    return re.search("^(a+)+$", x)\n')
    git(repo, "commit", "-q", "-a", "-m", "bad")
    assert run_main(repo, fake()) == 1
    assert "FAIL: gitgalaxy/scan.py::f#0: exponential" in capsys.readouterr().out
    assert "FAIL: gitgalaxy/scan.py::f#0" in summary.read_text(encoding="utf-8")
    # --all is calibration: it reports and never fails.
    assert run_main(repo, fake(), "--all") == 0


def test_a_shared_fragment_change_is_seen_through_the_composed_pattern(repo, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    path = repo / "gitgalaxy" / "standards" / "language_standards" / "__init__.py"
    path.write_bytes(path.read_bytes().replace(b'r"[a-z]+"', b'r"(?:[a-z]+)+"'))
    runner = fake({"^(?:[a-z]+)+": EXPONENTIAL})
    assert run_main(repo, runner) == 1  # uncommitted work counts
    assert "language_standards:HEAD" in capsys.readouterr().out
    assert "x+y" not in runner.asked


def test_an_unchanged_tree_still_runs_the_canary(repo, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    runner = fake()
    assert run_main(repo, runner) == 0
    assert runner.asked == [c["source"] for c in rr.CANARY]
    assert "0 pattern(s)" in capsys.readouterr().out
    assert run_main(repo, lambda items: [dict(SAFE) for _ in items]) == 2


@pytest.mark.skipif(
    not (rr.RECHECK_DIR / "node_modules" / "recheck").is_dir() or not shutil.which("node"),
    reason="recheck not installed: npm ci --ignore-scripts --prefix ci/recheck",
)
def test_the_real_analyser_agrees_with_the_policy():
    entries = [entry(r"^(a+)+$"), entry(r"^abc$"), entry(r"(?s)\A\s*x"), entry("\U0001f600+x"), entry(r"a*a*a*$")]
    assert outcomes(entries, rr.run_recheck) == ["fail", "safe", "safe", "warn", "fail"]
