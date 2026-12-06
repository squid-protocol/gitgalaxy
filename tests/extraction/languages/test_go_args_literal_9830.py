# ruff: noqa: S101
"""#9830: a `func name(...)` written inside a Go string literal declares nothing, so `args` does not count it."""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("go", LANGUAGE_DEFINITIONS)


def _args(src: str) -> int:
    streams = _PRISM.split_streams(src, "go")
    res = _EXTRACTOR.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return int(res["equations"].get("args", 0))


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ('package p\nfunc usage() string {\n\treturn "func f(a int, b string)"\n}\n', 1),
        ("package p\nfunc usage() string {\n\treturn `func f(a int)`\n}\n", 1),
        ("package p\nfunc raw() string {\n\treturn `func g(x int)\nfunc h(y int)`\n}\n", 1),
        ('package p\nfunc a() string {\n\treturn "func b[T any](x T)"\n}\n', 1),
        ('package p\nfunc a() string { return "func (s *S) m(x int)" }\nfunc c(x int) {}\n', 2),
        ("package p\nfunc (s *S) m(x int) {}\nfunc G[T any](v T) {}\n", 2),
        ('package p\nfunc m() {\n\tf := func(x int) string { return "func z(y int)" }\n}\n', 1),
    ],
)
def test_args_ignores_signatures_in_literals(src: str, expected: int) -> None:
    assert _args(src) == expected
