# ruff: noqa: S101
"""#9890: a Java lambda is no unit, so its declared parameters ride `anonymous_literals`; a switch arm's `->` declares none."""

from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
for _path in (_HERE, os.path.join(_HERE, os.pardir), os.path.join(_HERE, os.pardir, os.pardir)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from _timing import assert_cpu_below  # noqa: E402
from family_planted_runner import _args_from_functions  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def _scan(code: str) -> dict:
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "java")
    return StructuralExtractor("java", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )


def _literals(code: str) -> list[int]:
    return [a["args"] for a in _scan(code).get("anonymous_literals", [])]


def _inside(body: str) -> str:
    return f"class W {{\n  void outer(int q) {{\n    {body}\n  }}\n}}\n"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        # parameter-list forms
        ("run(() -> 1);", [0]),
        ("xs.map(o -> o);", [1]),
        ("xs.map((o) -> o);", [1]),
        ("xs.sort((a, b) -> a - b);", [2]),
        ("f((int a, String b) -> a);", [2]),
        ("f((var a, var b) -> a);", [2]),
        ("f((final int a, @Nonnull String b) -> a);", [2]),
        ('f((@Size(min = 1, max = 3) String s, @Tag("x") int n) -> s);', [2]),
        ("f((Map<String, List<Integer>> m, int[] xs, String... rest) -> m);", [3]),
        ("f((a, b)\n        -> a);", [2]),
        ("f((a,\n       b) -> {\n      go(a);\n    });", [2]),
        # positions
        ("Function<A, B> g = x -> y -> x;", [1, 1]),
        ("g = q > 0 ? a -> a : (b, c) -> b;", [1, 2]),
        ("Runnable r = (Runnable & Serializable) () -> work();", [0]),
        ("return (a, b) -> a;", [2]),
        ("items.forEach(i -> pool.execute(() -> handle(i)));", [1, 0]),
        # switch arms hold lambdas
        ("switch (q) { case 1 -> run(v -> v); default -> run((a, b) -> a); }", [1, 2]),
        ("switch (q) { case 1: run(v -> v); break; }", [1]),
        ("g = switch (q) { case 1 -> v -> v; default -> (a, b) -> a; };", [1, 2]),
        ("switch (o) { case X x when x.items().stream().anyMatch(e -> e > 0) -> go(); }", [1]),
        # switch arms declare nothing
        ("switch (q) { case 1 -> go(); default -> stop(); }", []),
        ("switch (c) { case RED, GREEN, BLUE -> go(); case Color.BLACK -> stop(); }", []),
        ('switch (s) { case "a", "b" -> go(); case \'c\' -> go(); case -1 -> go(); }', []),
        ("switch (o) { case null, default -> go(); }", []),
        ("switch (o) { case String s -> go(s); case Point(int x, int y) -> go(x); }", []),
        ("switch (o) { case Line(Point(var a, var b), Point c) -> go(c); }", []),
        ("switch (o) { case X x when x.ok() -> go(); case Y y when y.n > limit -> go(); }", []),
        ("switch (o) { case X x when (flag) -> go(); case Box(var v) when v.has(q, w) -> go(); }", []),
        ("switch (o) { case X x when x.opt().map(String::trim).isPresent() && flag -> go(); }", []),
        # not a lambda
        ("xs.map(String::length);", []),
        ('String s = "xs.map((a, b) -> a)"; // c -> c', []),
        ("/* (a, b) -> a */", []),
        ('String s = """\n      (a, b) -> a\n      """;', []),
        ("while (q-->0) { }", []),
    ],
)
def test_lambdas_inside_a_method(body, expected):
    assert _literals(_inside(body)) == expected


@pytest.mark.parametrize(
    ("code", "total"),
    [
        ("class A {\n  static final Comparator<Integer> C = (a, b) -> a - b;\n}\n", 2),
        ("class A {\n  static {\n    on(e -> e);\n  }\n}\n", 1),
        ("class A {\n  A(int n) {\n    on((a, b) -> n);\n  }\n}\n", 3),
        ("class A {\n  public <T> List<T> m(List<T> xs, int n) {\n    return xs.map(x -> x);\n  }\n}\n", 3),
        ("class A {\n  Runnable m() { return () -> {}; }\n}\n", 0),
        ("interface I {\n  default F id() { return x -> x; }\n}\n", 1),
        ("class A {\n  F f = x -> x;\n\n  void m(int y) {}\n\n  F g = (a, b) -> a;\n}\n", 4),
    ],
)
def test_each_declared_parameter_counts_once(code, total):
    assert _args_from_functions(_scan(code)) == total


@pytest.mark.parametrize(
    "payload",
    ["(" * 20000, "(" + "()" * 20000, "(()()" * 4000, "a" * 20000, "(a) " * 5000, "default " * 4000],
    ids=["opens", "pairs", "unclosed", "name", "groups", "keyword"],
)
def test_pattern_is_redos_immune(payload):
    pattern = LANGUAGE_DEFINITIONS["java"]["rules"]["_anonymous_literals"]["pattern"]
    assert_cpu_below(lambda: list(pattern.finditer(payload)), 1.0, what="java _anonymous_literals")


@pytest.mark.parametrize(
    "payload",
    ["case " * 40, "case (" * 33, "case ()" * 28, "case ::" * 28, "case " + "-" * 195, "case " + "(" * 195],
    ids=["words", "opens", "pairs", "colons", "dashes", "unclosed"],
)
def test_label_lookback_is_redos_immune(payload):
    reject = LANGUAGE_DEFINITIONS["java"]["rules"]["_anonymous_literals"]["reject_before"]
    assert_cpu_below(lambda: [reject.search(payload) for _ in range(200)], 1.0, what="java case label lookback")
