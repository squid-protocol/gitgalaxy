"""#10705: R `calls_out` reads `name(` and `pkg::name(`; a brace-less `f <- function(x) x` is a unit of one line."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import CALLS_OUT_R, QUALIFIED_CALLS_OUT_PATTERNS


def _fns(src: str) -> dict[str, list[str]]:
    fns = StructuralExtractor("r", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    return {f["name"]: f["calls_out_to"] for f in fns}


def test_the_pattern_is_registered_as_qualified():
    assert CALLS_OUT_R in QUALIFIED_CALLS_OUT_PATTERNS


def test_a_braceless_function_is_a_unit_and_its_call_is_listed():
    fns = _fns("helper <- function(x) x\nmain <- function() helper(1)\nother <- function() 2\n")
    assert fns["main"] == ["helper"]
    assert fns["other"] == []


def test_a_braceless_body_runs_past_an_open_bracket_and_a_trailing_operator():
    src = "a <- function(x) list(\n  helper(x)\n)\nb <- function(x) x |>\n  step()\nc <- function() 1\n"
    fns = _fns(src)
    assert fns["a"] == ["list", "helper"]
    assert fns["b"] == ["step"]
    assert fns["c"] == []


def test_a_braceless_body_ends_at_its_line():
    fns = _fns("a <- function(x) x\nif (cond) {\n  helper(1)\n}\n")
    assert fns["a"] == []


def test_a_braceless_equals_argument_is_not_a_definition():
    fns = _fns("env_bind(\n  col = function() 1,\n  fn = function() 2\n)\ndef <- function() 3\n")
    assert "col" not in fns
    assert "fn" not in fns
    assert "def" in fns


@pytest.mark.parametrize(
    "body, expected",
    [
        ("helper(1)", ["helper"]),
        ("pkg::other(y)", ["other"]),
        ("if (a) b else c", []),
        ("for (i in x) i", []),
        ("function(z) z", []),
        ("x$method(1)", []),
        ("obj@slot(1)", []),
        ("helper (1)", ["helper"]),
    ],
)
def test_a_call_is_listed_and_syntax_or_member_is_not(body, expected):
    names = _fns(f"run <- function(x) {{\n  {body}\n}}\n")["run"]
    assert [n for n in names if n != "run"] == expected
