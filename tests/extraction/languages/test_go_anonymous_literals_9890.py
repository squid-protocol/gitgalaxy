# ruff: noqa: S101
"""#9890: a Go function literal is no unit, so its parameters ride `anonymous_literals` beside `functions`."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _split_params
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _literals(code: str) -> list[int]:
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "go")
    res = StructuralExtractor("go", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return [a["args"] for a in res.get("anonymous_literals", [])]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("report := func(code int, msg string) { println(msg) }", [2]),
        ("var isOdd = func(n int) bool { return n%2 == 1 }", [1]),
        ("f := func() {}", [0]),
        ('go func(x int, y string) {}(1, "a")', [2]),
        ("defer func() {}()", [0]),
        ("g := func(a, b int, c string) (int, error) { return 0, nil }", [3]),
        ("g := func(cb func(int) int, xs ...int) {}", [2]),
        ("h := func(m map[string][]int, p *T) {}", [2]),
        ('srv.Handle("/", func(w http.ResponseWriter, r *http.Request) {})', [2]),
        ("outer := func(a int) { inner := func(b, c int) {} }", [1, 2]),
        # neighbour forms that are NOT a literal: a function type, a variable of function type, a method
        ("var f func(int) int", []),
        ("var cb func(a int, b int)", []),
        ("type H func(w int, r int) bool", []),
        ('s := "func(a int) {"', []),
        ("// func(a int) {", []),
    ],
)
def test_function_literal_parameters(body, expected):
    code = f"package main\n\nfunc main() {{\n\t{body}\n}}\n"
    assert _literals(code) == expected


def test_named_function_and_method_are_not_literals():
    code = "package main\n\nfunc add(a, b int) int { return a + b }\n\nfunc (s *S) run(x int) {\n}\n"
    assert _literals(code) == []


def test_literal_outside_any_function():
    assert _literals("package main\n\nvar isOdd = func(n int) bool { return n%2 == 1 }\n") == [1]


@pytest.mark.parametrize(
    ("text", "angle", "n"),
    [
        ("", False, 0),
        ("a", False, 1),
        ("a, b", False, 2),
        ("{a, b}, c", False, 2),
        ("Map<A, B> m, int k", True, 2),
        ("a,", False, 1),
    ],
)
def test_split_params(text, angle, n):
    assert _split_params(text, angle) == n


def test_runner_sums_literals_with_named_units():
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from family_planted_runner import _args_from_functions

    assert _args_from_functions({"functions": [{"args": 2}], "anonymous_literals": [{"args": 3}]}) == 5
    assert _args_from_functions({"functions": [{"args": 2}]}) == 2
