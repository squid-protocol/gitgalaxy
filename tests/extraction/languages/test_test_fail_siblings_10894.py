# ruff: noqa: S101
"""Unconditional test-framework fail calls are `panics_and_aborts` sites (#10894, owner ruling 2026-12-11).

Siblings of Go's `t.Fatal`: JUnit `Assert.fail` / `Assertions.fail` (Java, Kotlin), `pytest.fail` (Python). A check
that stops only when it fails (`assertEquals`, `assert x`) stays out.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _n(lang: str, src: str) -> int:
    streams = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return int(res["equations"].get("panics_and_aborts", 0))


@pytest.mark.parametrize(
    ("lang", "src", "want"),
    [
        ("java", 'class T { void f() { Assert.fail("x"); } }', 1),
        ("java", 'class T { void f() { Assertions.fail("x"); } }', 1),
        ("java", 'class T { void f() { org.junit.Assert.fail("x"); } }', 1),
        ("java", 'class T { void f() { Assert.fail("a"); Assertions.fail("b"); } }', 2),
        ("java", "class T { void f() { assertEquals(1, 2); } }", 0),
        ("java", "class T { void fail() {} void g() { this.fail(); } }", 0),
        ("kotlin", 'fun f() { Assertions.fail("x") }', 1),
        ("kotlin", 'fun f() { Assert.fail("x") }', 1),
        ("kotlin", "fun f() { assertEquals(1, 2) }", 0),
        ("python", "def f():\n    pytest.fail('x')\n", 1),
        ("python", "def f():\n    assert x\n", 0),
        ("python", "def f():\n    pytest.skip('x')\n", 0),
    ],
)
def test_unconditional_test_fail_is_a_site(lang: str, src: str, want: int) -> None:
    assert _n(lang, src) == want
