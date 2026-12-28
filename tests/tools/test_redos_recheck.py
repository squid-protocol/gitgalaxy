"""redos_recheck.py: what it collects, what counts as changed, how it re-writes for ECMAScript, and when it fails.

The analyser is faked, so these run without Node. The one real-recheck test skips unless ci/recheck is installed; in
CI the tool's own canary proves the installed analyser answers before any verdict is read.
"""

import itertools
import json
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


NAMESPACE = {
    "WORD": "[a-z]+",
    "LIMIT": 8,
    "PARTS": ("a+", "b+"),
    "KEYS": {"bb", "c", "aa"},
    "TABLE": {"k": "v"},
    "OTHER": type("Other", (), {"ID": "i+"}),
    "COMPILED": re.compile("held+"),
    "name": "module-value",
}


def built(code):
    run_time: list = []
    found = rr.literal_patterns("import re\n" + code, "gitgalaxy/m.py", NAMESPACE, run_time)
    return [v[0] for v in found.values()], run_time


@pytest.mark.parametrize(
    ("code", "source"),
    [
        ("def f(x): re.search(WORD, x)", "[a-z]+"),
        ("def f(x): re.search(OTHER.ID, x)", "i+"),
        ("def f(x): re.search(COMPILED.pattern, x)", "held+"),
        ("def f(x): re.search('^' + WORD + '$', x)", "^[a-z]+$"),
        ("def f(x): re.search(rf'({WORD}){{0,{LIMIT}}}', x)", "([a-z]+){0,8}"),
        ("def f(x): re.search('|'.join(PARTS), x)", "a+|b+"),
        ("def f(x): re.search('|'.join((WORD, 'z')), x)", "[a-z]+|z"),
        ("def f(x): re.search('|'.join(sorted(KEYS)), x)", "aa|bb|c"),
        ("def f(x): re.search('|'.join(sorted(KEYS, key=len, reverse=True)), x)", "aa|bb|c"),
        ("def f(x): re.search('|'.join(TABLE), x)", "k"),
        ("def f(x):\n    head = WORD + ':'\n    re.search(head + 'v', x)", "[a-z]+:v"),
        ("def f(x):\n    head: str = 'h+'\n    def g(): re.search(head, x)", "h+"),
        ("def f(x, name): re.search(r'\\b' + re.escape(name) + r'\\b', x)", r"\bNAME\b"),
        ("def f(x, name): re.search(f'<{re.escape(name)}>', x)", "<NAME>"),
        ("def f(x, ns): re.search('|'.join(re.escape(n) for n in ns), x)", "NAME"),
        ("def f(x): re.search(re.escape('a.b'), x)", r"a\.b"),
        ("class K:\n    ID = 'c+'\n    P = re.compile(ID)", "c+"),
    ],
)
def test_a_pattern_built_from_constants_is_read(code, source):
    assert built(code) == ([source], [])


@pytest.mark.parametrize(
    "code",
    [
        "def f(x, pattern): re.search(pattern, x)",
        "def f(x, name): re.search(name, x)",  # a parameter shadows the module's value
        "def f(x):\n    re.search('a' + name, x)\n    name = other()",
        "def f(x):\n    p = 'a'\n    p += 'b'\n    re.search(p, x)",
        "def f(x):\n    p = 'a'\n    p = 'b'\n    re.search(p, x)",
        "def f(x):\n    ps = []\n    ps.append(x)\n    re.search('|'.join(ps), x)",
        "def f(x):\n    global WORD\n    WORD = 'a'\n    re.search(WORD, x)",
        "def f(x):\n    from other import WORD\n    re.search(WORD, x)",
        "def f(x): [re.search(WORD, x) for WORD in x]",
        "def f(x, cfg): re.search(cfg['end'], x)",
        "def f(self, x): re.search(self.number, x)",
        "def f(x): re.search(make(x), x)",
        "def f(x, p): re.search(p or WORD, x)",
        "def f(x, c): re.search('a' if c else 'b', x)",
        "def f(x, n): re.search('{}+'.format(n), x)",
        "def f(x, n): re.search('%s+' % n, x)",
        "def f(x): re.search('|'.join(KEYS), x)",  # set order differs between processes
        "def f(x, n): re.search('|'.join(f'{v}' for v in n), x)",
        "class K:\n    WORD = 'a'\n    def f(self, x, WORD): re.search(WORD, x)",
    ],
)
def test_a_run_time_pattern_is_named_never_guessed(code):
    sources, run_time = built(code)
    assert sources == []
    assert len(run_time) == 1 and run_time[0].startswith("gitgalaxy/m.py::")


def test_a_held_compiled_pattern_is_neither_read_twice_nor_named():
    assert built("def f(x): re.sub(COMPILED, '', x)") == ([], [])


def test_dependabot_watches_the_pinned_analyser():
    config = (rr.REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    blocks = config.split("- package-ecosystem:")
    assert any(b.lstrip().startswith('"npm"') and 'directory: "/ci/recheck"' in b for b in blocks)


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
    assert (js, approximated) == (expected, "")


def test_flags_possessive_and_wide_characters():
    assert rr.translate("(?ims)a.", 0)[:2] == (r"a[\s\S]", "im")
    assert rr.translate("\U0001f600+", 0)[:2] == (r"\u{1f600}+", "u")
    assert rr.translate("a++b", 0) == ("a+b", "", "possessive/atomic read as greedy")
    assert rr.translate("(?>ab)", 0) == ("(?:ab)", "", "possessive/atomic read as greedy")


@pytest.mark.parametrize(
    ("source", "flags", "expected", "js_flags"),
    [
        (r"(?i:a1)b", 0, r"(?:[aA]1)b", ""),
        (r"a(?-i:b)", re.I, r"[aA](?:b)", ""),
        (r"(?i:[^a-c_x])", 0, r"(?:[^a-cA-C_xX])", ""),
        (r"(?i:[X-b])", 0, r"(?:[X-bA-Bx-z])", ""),
        ("(?i:\xe9)", 0, r"(?:[\xe9\xc9])", ""),
        (r"(?i:q+)", 0, r"(?:[qQ]+)", ""),
        (r"(?i:a(?-i:b(?i:c)))", 0, r"(?:[aA](?:b(?:[cC])))", ""),
        (r"^a(?m:^b$)$", 0, r"^a(?:(?<![^\x0a])b(?![^\x0a]))$", ""),
        (r"^a(?-m:^b$)\Z", re.M, r"(?<![^\x0a])a(?:^b$)$", ""),
        (r".(?s:.).", 0, r"[^\x0a](?:[\s\S])[^\x0a]", ""),
        (r".(?-s:.)", re.S, r"[\s\S](?:[^\x0a])", ""),
        (r"(?a:\w)b", 0, r"(?:[\w])b", ""),
        # A toggled flag is spelled out; the untouched ones stay ECMAScript flags.
        (r"(?s:.)a$", re.I | re.M, r"(?:[\s\S])a$", "im"),
    ],
)
def test_scoped_flags_translate_exactly(source, flags, expected, js_flags):
    assert rr.translate(source, flags) == (expected, js_flags, "")


@pytest.mark.parametrize(
    ("source", "flags"),
    [
        (r"(?i:ab)c", 0),
        (r"AB(?-i:cd)ef", re.I),
        (r"(?i:[a-c]{2}[^x]y)", 0),
        (r"(?i:[Y-b]+)z", 0),
        (r"(?i:a(?-i:b(?i:c)))", 0),
        (r"a(?m:$)", 0),
        (r"(?m:^)b", 0),
        (r"^a(?-m:$)", re.M),
        (r"(?-m:^)a$", re.M),
        (r"a(?s:.)b.", 0),
        (r"a(?-s:.)b.", re.S),
        (r"(x)(?i:y)\1", 0),
        ("(?i:[\xe0-\xff]+)a", 0),
    ],
)
def test_a_scoped_flag_translation_matches_what_the_pattern_matches(source, flags):
    """Python reads these translations too, so the two can be compared without Node."""
    js, js_flags, _ = rr.translate(source, flags)
    translated = re.compile(js, (re.I if "i" in js_flags else 0) | (re.M if "m" in js_flags else 0))
    atoms = ["a", "A", "b", "B", "c", "C", "x", "y", "Y", "z", "[", "_", "\n", "\xe9", "\xc9", "\u0178"]
    texts = ["".join(p) for n in range(4) for p in itertools.product(atoms, repeat=n)]
    texts += ["abC", "aBc", "ABcdEF", "abCDef", "abcz", "YaBz", "a\nb\n", "b\na\nc", "a\nbc", "xYx", "xyX"]

    def spans(pattern):
        # A final newline is left out: ECMAScript's `$` never matched before it, with or without these flags.
        return [[m.span() for m in pattern.finditer(t)] for t in texts if not t.endswith("\n")]

    assert spans(translated) == spans(re.compile(source, flags))


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (r"(a)?(?(1)b|c)", r"(a)?(?:b|c)"),
        (r"(a)?(?(1)b)d", r"(a)?(?:b|)d"),
        (r"(?P<q>a)?(?(q)b|c)+", r"(a)?(?:(?:b|c))+"),
        (r"(a)?(?(1)(?i:b)|c)", r"(a)?(?:(?:[bB])|c)"),
    ],
)
def test_a_conditional_group_is_either_branch_and_only_advisory(source, expected):
    assert rr.translate(source, 0) == (expected, "", "conditional group read as either branch")
    results = rr.judge([entry(source)], fake({expected: EXPONENTIAL}))
    assert results[0][0] == "warn" and "advisory: conditional group read as either branch" in results[0][2]


def test_untranslatable_is_named_never_counted_safe():
    source = r"(a)(?i:\1)"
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
    # Quadratic fails since the #3641 linear sweep (FAIL_RANK 2); the possessive form stays advisory (warn).
    assert outcomes(entries, runner) == ["safe", "fail", "fail", "unknown", "over-budget", "warn"]


def test_fails_only_when_worse_than_what_it_replaced():
    runner = fake({"new3+": poly(3), "new4+": poly(4), "old3+": poly(3), "old2+": poly(2), "exp+": EXPONENTIAL})
    same = entry("new3+", previous=[("old3+", 0)])
    worse = entry("new4+", previous=[("old3+", 0)])
    from_quadratic = entry("exp+", previous=[("old2+", 0)])
    untranslatable_before = entry("new3+", previous=[(r"(a)(?i:\1)", 0)])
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
    runner = fake({"lin+": poly(rr.FAIL_RANK - 1)})
    rr.judge([entry("lin+", previous=[("before+", 0)])], runner)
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
    entries += [entry(r"^(?i:(a+)+)$"), entry(r"(?m:^)(?i:abc)(?s:.)(?m:$)"), entry(r"^(x)?(?(1)y|z)$")]
    # `\U0001f600+x` is quadratic in Python too (an unanchored search retries every start of a long emoji run).
    assert outcomes(entries, rr.run_recheck) == ["fail", "safe", "safe", "fail", "fail", "fail", "safe", "safe"]


def test_a_catastrophic_pattern_built_in_a_function_turns_the_run_red(repo, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (repo / "gitgalaxy" / "scan.py").write_bytes(
        b"import re\nfrom gitgalaxy.standards.language_standards import WORD\n"
        b"def f(x, name):\n    return re.search('^(' + WORD + ')+' + re.escape(name), x)\n"
    )
    assert run_main(repo, fake({"^([a-z]+)+NAME": EXPONENTIAL})) == 1
    assert "FAIL: gitgalaxy/scan.py::f#0: exponential" in capsys.readouterr().out


def test_only_a_new_run_time_pattern_is_noted(repo, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    path = repo / "gitgalaxy" / "scan.py"
    path.write_bytes(b"import re\ndef f(x, p):\n    return re.search(p, x)\n")
    git(repo, "commit", "-q", "-a", "-m", "run time")
    git(repo, "branch", "-f", "main")
    path.write_bytes(path.read_bytes() + b"def g(x, q):\n    return re.match(q, x)\n")
    assert run_main(repo, fake()) == 0
    out = capsys.readouterr().out
    assert "NOTE: gitgalaxy/scan.py::g: q: built at run time, not analysed" in out
    assert "scan.py::f:" not in out


# ---------------------------------------------------------------- the weekly sweep (#10127)


def sweep(repo, runner, baseline, *extra):
    return rr.main(["--repo", str(repo), "--sweep", "--baseline", str(baseline), *extra], runner=runner)


def test_the_sweep_fails_on_an_untouched_bad_pattern_the_baseline_lacks(repo, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (repo / "gitgalaxy" / "scan.py").write_bytes(b'import re\ndef f(x):\n    return re.search("^(a+)+$", x)\n')
    git(repo, "commit", "-q", "-a", "-m", "bad")
    git(repo, "branch", "-f", "main")  # nothing changed against main: the change run is blind to it
    assert run_main(repo, fake()) == 0
    baseline = tmp_path / "baseline.json"
    assert sweep(repo, fake(), baseline) == 1
    assert "SWEEP NEW: gitgalaxy/scan.py::f#0" in capsys.readouterr().out
    # --all stays report-only
    assert run_main(repo, fake(), "--all") == 0


def test_the_sweep_passes_on_a_baselined_pattern_and_fails_when_it_goes_stale(repo, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    path = repo / "gitgalaxy" / "scan.py"
    path.write_bytes(b'import re\ndef f(x):\n    return re.search("^(a+)+$", x)\n')
    baseline = tmp_path / "baseline.json"
    assert sweep(repo, fake(), baseline, "--write-baseline") == 0
    assert json.loads(baseline.read_text(encoding="utf-8")) == {"failing": ["0:^(a+)+$"]}
    assert sweep(repo, fake(), baseline) == 0
    path.write_bytes(b'import re\ndef f(x):\n    return re.search("^a+$", x)\n')
    assert sweep(repo, fake(), baseline) == 1
    assert "SWEEP STALE" in capsys.readouterr().out


def test_the_sweep_baseline_holds_exact_verdicts_only(repo, monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(rr, "CONFIRM_TIMEOUT_S", 1)
    fuzz = {
        "status": "vulnerable",
        "complexity": {"type": "polynomial", "degree": 4, "summary": "4th (fuzz)", "isFuzz": True},
    }
    runner = fake({"(b+)+$": {**fuzz, "input": "b" * 40 + "!"}})
    (repo / "gitgalaxy" / "scan.py").write_bytes(b'import re\ndef f(x):\n    return re.search("(b+)+$", x)\n')
    baseline = tmp_path / "baseline.json"
    assert sweep(repo, runner, baseline, "--write-baseline") == 0
    assert json.loads(baseline.read_text(encoding="utf-8")) == {"failing": []}
    assert sweep(repo, runner, baseline) == 0


def test_a_timed_out_baselined_pattern_is_not_stale(repo, monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (repo / "gitgalaxy" / "scan.py").write_bytes(b'import re\ndef f(x):\n    return re.search("(c+)+$", x)\n')
    baseline = tmp_path / "baseline.json"
    assert sweep(repo, fake({"(c+)+$": EXPONENTIAL}), baseline, "--write-baseline") == 0
    # the same pattern, answered "unknown: timeout" on a loaded runner (the canary still answers)
    runner = fake({"(c+)+$": {"status": "unknown", "error": "timeout"}})
    assert sweep(repo, runner, baseline) == 0


def test_the_sweep_with_a_broken_analyser_exits_2(repo, tmp_path):
    assert sweep(repo, lambda items: [dict(SAFE) for _ in items], tmp_path / "baseline.json") == 2


def test_a_sweep_that_left_the_registry_unread_is_not_a_pass(repo, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"failing": []}', encoding="utf-8")

    def tired(items):
        canary = [dict(v) for v in fake()(items[:2])]
        return canary + [{"status": "over-budget"} for _ in items[2:]]

    assert sweep(repo, tired, baseline) == 1
    assert "SWEEP INCOMPLETE" in capsys.readouterr().out
    assert sweep(repo, tired, baseline, "--write-baseline") == 1  # never bless a partial read
    assert baseline.read_text(encoding="utf-8") == '{"failing": []}'


def test_shards_are_dealt_and_rejoined_in_order(monkeypatch, tmp_path):
    package = tmp_path / "node_modules" / "recheck"
    package.mkdir(parents=True)
    monkeypatch.setattr(rr, "RECHECK_DIR", tmp_path)
    monkeypatch.setattr(rr, "JOBS", 3)
    monkeypatch.setattr(rr, "_run_shard", lambda _pkg, shard: [{"echo": i["source"]} for i in shard])
    items = [{"source": f"p{n}", "flags": ""} for n in range(8)]
    assert [v["echo"] for v in rr.run_recheck(items)] == [i["source"] for i in items]


# ---------------------------------------------------------------- keys survive a Unicode upgrade (#11021)


@pytest.mark.parametrize("name", rr.IDENTIFIER_CLASSES)
def test_a_baseline_key_names_each_identifier_class(name):
    contents = dict(rr.identifier_classes())[name]
    assert rr.baseline_key(entry(f"^[{contents}]+x", flags=8)) == f"8:^[<{name}>]+x"


def test_a_baseline_key_names_the_classes_of_a_composed_pattern():
    classes = dict(rr.identifier_classes())
    source = f"([{classes['ID_START']}$][{classes['ID_CONTINUE']}]*)[^{classes['CAPITAL']}]"
    assert rr.baseline_key(entry(source)) == "0:([<ID_START>$][<ID_CONTINUE>]*)[^<CAPITAL>]"


def test_two_unicode_versions_give_one_key(monkeypatch):
    keys = []
    for contents in ("a-z", "a-z\U000105c0-\U000105f3"):
        monkeypatch.setattr(rr, "identifier_classes", lambda c=contents: (("ID_START", c),))
        keys.append(rr.baseline_key(entry(f"[{contents}]+$")))
    assert keys == ["0:[<ID_START>]+$"] * 2


def test_a_pattern_without_an_identifier_class_keeps_its_key():
    assert rr.baseline_key(entry(r"\s*[A-Za-z_]\w*$", flags=2)) == r"2:\s*[A-Za-z_]\w*$"


def test_no_committed_baseline_key_holds_an_expanded_unicode_class():
    failing = json.loads(rr.BASELINE.read_text(encoding="utf-8"))["failing"]
    # U+00AA is the first non-ASCII letter: every expanded identifier class but VIRAMA holds it, on any Unicode.
    assert [key[:80] for key in failing if "\u00aa" in key] == []


def test_the_sweep_runs_the_pr_gates_python():
    pinned = {}
    for name in ("small-audits.yml", "redos-recheck-sweep.yml"):
        text = (rr.REPO_ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        pinned[name] = set(re.findall(r'python-version: "([^"]+)"', text))
        assert "python3 tests/tools/redos_recheck.py" not in text  # the image's own interpreter
    assert pinned["redos-recheck-sweep.yml"] == pinned["small-audits.yml"] != set()


# ---------------------------------------------------------------- a change that orphans a baseline entry (#12390)


def add(repo, name, body):
    (repo / "gitgalaxy" / name).write_bytes(b"import re\n" + body)
    git(repo, "add", "-A")


def base_with(repo, *keys, files=None):
    """Commit `files` and a baseline of `keys` on main; the change starts from there."""
    for name, body in (files or {}).items():
        add(repo, name, body)
    (repo / "tests").mkdir(exist_ok=True)
    path = repo / "tests" / "redos_recheck_baseline.json"
    path.write_text(json.dumps({"failing": list(keys)}), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "listed")
    git(repo, "branch", "-f", "main")
    return path


def call(name, pattern):
    return f'def {name}(x):\n    return re.search(r"{pattern}", x)\n'.encode()


@pytest.mark.parametrize("change", ["edited", "removed", "file deleted"])
def test_a_change_that_orphans_a_baseline_entry_fails(repo, capsys, monkeypatch, change):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    base_with(repo, "0:old+", files={"held.py": call("f", "old+")})
    path = repo / "gitgalaxy" / "held.py"
    if change == "file deleted":
        path.unlink()
    else:
        path.write_bytes(b"import re\n" + (call("f", "new") if change == "edited" else b""))
    git(repo, "commit", "-q", "-a", "-m", change)
    assert run_main(repo, fake()) == 1
    out = capsys.readouterr().out
    assert "BASELINE STALE" in out and "'0:old+'" in out and "--prune-gone" in out


def test_an_orphaned_identifier_class_entry_is_found_by_its_name(repo, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    contents = dict(rr.identifier_classes())["ID_START"]
    source = f"import re\nHEAD = re.compile({('[' + contents + ']+')!r})\n".encode("ascii", "backslashreplace")
    base_with(repo, "0:[<ID_START>]+")
    (repo / "gitgalaxy" / "held.py").write_bytes(source)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "held")
    git(repo, "branch", "-f", "main")
    (repo / "gitgalaxy" / "held.py").write_bytes(b"")
    git(repo, "commit", "-q", "-a", "-m", "gone")
    assert run_main(repo, fake()) == 1
    assert "[<ID_START>]+" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["moved", "held elsewhere", "entry removed", "unlisted", "orphaned before"])
def test_a_change_that_orphans_nothing_passes(repo, capsys, monkeypatch, case):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    files = {"held.py": call("f", "old+")}
    if case == "held elsewhere":
        files["other.py"] = call("g", "old+")
    listed = {"unlisted": [], "orphaned before": ["0:never+"]}.get(case, ["0:old+"])
    baseline = base_with(repo, *listed, files=files)
    (repo / "gitgalaxy" / "held.py").write_bytes(b"import re\n" + call("f", "new"))
    if case == "moved":
        add(repo, "moved.py", call("g", "old+"))
    if case == "entry removed":
        baseline.write_text('{"failing": []}', encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", case)
    assert run_main(repo, fake()) == 0
    assert "BASELINE STALE" not in capsys.readouterr().out


def test_prune_gone_only_removes_the_orphans_and_needs_no_analyser(repo, capsys):
    baseline = base_with(repo, "0:old+", "0:x+y", files={})

    def no_analyser(items):
        raise AssertionError("--prune-gone runs no analysis")

    assert run_main(repo, no_analyser, "--prune-gone") == 0
    assert json.loads(baseline.read_text(encoding="utf-8")) == {"failing": ["0:x+y"]}
    assert "1 entry(ies) pruned, 1 kept" in capsys.readouterr().out


def test_prune_gone_refuses_when_a_module_was_not_read(repo, capsys):
    baseline = base_with(repo, "0:old+", files={"broken.py": b"def (\n"})
    before = baseline.read_bytes()
    assert run_main(repo, fake(), "--prune-gone") == 1
    assert baseline.read_bytes() == before
    assert "not pruned" in capsys.readouterr().out
