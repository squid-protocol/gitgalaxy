# ruff: noqa: S101
"""#9890: a JavaScript arrow or anonymous `function` is no unit, so its parameters ride `anonymous_literals`."""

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
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "javascript")
    return StructuralExtractor("javascript", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )


def _literals(code: str) -> list[int]:
    return [a["args"] for a in _scan(code).get("anonymous_literals", [])]


def _inside(body: str) -> str:
    return f"function outer(q) {{\n  {body}\n}}\n"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        # arrows passed or returned
        ("xs.map((o) => o);", [1]),
        ("xs.forEach((r, p) => {\n    r;\n  });", [2]),
        ("xs.map(o => o);", [1]),
        ("xs.map(async o => o);", [1]),
        ("xs.map(async (a, b) => a);", [2]),
        ("run(() => 1);", [0]),
        ("xs.reduce(\n    (sum, line) => sum,\n    0,\n  );", [2]),
        ("xs.map(({ a, b }, [c, d]) => a);", [2]),
        ("xs.map((a = f(1, 2), b = (3)) => a);", [2]),
        ("xs.map((a, ...rest) => a);", [2]),
        ("return (a) => (b, c) => a;", [1, 2]),
        ("const v = q ? (a) => a : b => b;", [1, 1]),
        ("((a, b) => a)(1, 2);", [2]),
        ("return <A onClick={(e) => go(e)} />;", [1]),
        ("s.replace(/(a) => b/g, (m, g) => g);", [2]),
        # anonymous function expressions
        ("on('x', function (e, f) { });", [2]),
        ("run(function* (a) { });", [1]),
        ("run(async function (a) { });", [1]),
        ("(function (a) { })(1);", [1]),
        ("define(['a'], function (a) { });", [1]),
        # a wrapped literal behind a name, and a curried tail, are not the name's own header
        ("const f = useCallback((a) => a, []);", [1]),
        ("const f = memo(function (a, b) { });", [2]),
        ("const f = (a) => (b) => a + b;", [1]),
        ("const f = a => b => a + b;", [1]),
        # the name's own header: its unit counts it
        ("const n = (v) => v;", []),
        ("const n = v => v;", []),
        ("const n = async (v) => v;", []),
        ("const n = function (v) { };", []),
        ("const o = {\n    k: (v) => v,\n    j: function (w) { },\n  };", []),
        ("this.h = (e) => e;\n  exports.g = function (z) { };", []),
        ("o['k'] = (v) => v;", []),
        # not an anonymous callable
        ("function inner(a, b) { }", []),
        ("lib.function(a, b) { }", []),
        ("if (a >= b && (c) <= d) { }", []),
        ("const s = 'xs.map((a) => a)'; // (b) => b", []),
        ("/* (a) => a */", []),
    ],
)
def test_literals_inside_a_function(body, expected):
    assert _literals(_inside(body)) == expected


@pytest.mark.parametrize(
    ("code", "total"),
    [
        ("p.then(r => r).catch(err => err);\n", 2),
        ("const a = 1\nxs.map((v) => v)\n", 1),
        ("export default (a, b) => a;\n", 2),
        ("export default function (a, b) { }\n", 2),
        ("module.exports = function (a) { };\n", 1),
        ("module.exports = async (a, b) => { };\n", 2),
        ("class A {\n  h = (e) => e;\n  static s = x => x;\n  m(y) { return [y].map(z => z); }\n}\n", 4),
        (_inside("const f = a => b => a + b;"), 3),
        # properties on one line get no unit, so both are literals
        (_inside("const o = { k: (v) => v, j: w => w };"), 3),
        (_inside("o['k'] = (v) => v;"), 2),
    ],
)
def test_each_declared_parameter_counts_once(code, total):
    assert _args_from_functions(_scan(code)) == total


def test_runner_ignores_the_module_bucket():
    res = {"functions": [{"args": 1, "calls_only": True}, {"args": 2}], "anonymous_literals": [{"args": 1}]}
    assert _args_from_functions(res) == 3


@pytest.mark.parametrize(
    "payload",
    ["(" * 20000, "(" + "()" * 20000, "(()()" * 4000, "a" * 20000, "function " * 4000, "(a) " * 5000],
    ids=["opens", "pairs", "unclosed", "name", "keyword", "groups"],
)
def test_pattern_is_redos_immune(payload):
    pattern = LANGUAGE_DEFINITIONS["javascript"]["rules"]["_anonymous_literals"]["pattern"]
    assert_cpu_below(lambda: list(pattern.finditer(payload)), 1.0, what="javascript _anonymous_literals")
