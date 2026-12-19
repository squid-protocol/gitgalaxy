"""#10709: a Kotlin receiver-less trailing-lambda call (`helper { 1 }`) is a call; block openers and types are not."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _calls(body: str) -> list[str]:
    code = "fun run(a: Int) {\n  " + body + "\n}\n"
    stream = _PRISM.split_streams(code, "kotlin")["code_stream"]
    res = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(stream, "", raw_content=code)
    return {f["name"]: f for f in res["functions"]}["run"]["calls_out_to"]


@pytest.mark.parametrize(
    "body, callee",
    [
        ("helper { 1 }", "helper"),
        ("val x = helper { 1 }", "helper"),
        ("val x by lazy { 1 }", "lazy"),
        ("launch { work() }", "launch"),
        ("helper<Int> { 1 }", "helper"),
    ],
)
def test_bare_trailing_lambda_is_a_call(body, callee):
    assert callee in _calls(body)


@pytest.mark.parametrize(
    "body, word",
    [
        ("if (a > 1) { x() } else { y() }", "else"),
        ("try { x() } finally { y() }", "finally"),
        ("when { a > 1 -> x() }", "when"),
        ("val o = object : Base { }", "Base"),
        ("val o = object : A(), Iface { }", "Iface"),
        ("class Local : Base { }", "Base"),
        ("class Local<T> { }", "Local"),
        ("fun inner(): Int { return 1 }", "Int"),
        ("run { x() }", "run"),
    ],
)
def test_block_openers_and_declared_types_are_not_calls(body, word):
    assert word not in _calls(body)
