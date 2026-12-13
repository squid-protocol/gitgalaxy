"""#10128 (slice 10): a Haskell function bound by a `let` that does not open its line is its own unit.

`x = let f n = ..` made no unit, so the enclosing function was given `f`'s calls (contract C8).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly


def _functions(code: str) -> dict[str, dict]:
    source = "run :: Int -> Int\nrun n = body\n  where\n" + code
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(source, "")["functions"]
    return {f["name"]: f for f in funcs}


def _units(code: str) -> dict[str, set[str]]:
    return {name: set(f["calls_out_to"]) for name, f in _functions(code).items()}


@pytest.mark.parametrize(
    "prefix",
    [
        "body = ",
        "let body = ",
        "body = do ",
        "Just y -> ",
        "emit $ ",
        "if y then ",
        "else ",
        "do ",
    ],
)
def test_an_inline_let_function_owns_its_calls(prefix):
    code = f"    {prefix}let pad k xs = trim k xs\n      in done (pad n n)\n"
    if prefix == "body = do ":
        code = "    body = do\n      do let pad k xs = trim k xs\n         done (pad n n)\n"
    functions = _functions(code)
    assert set(functions["pad"]["calls_out_to"]) == {"trim"}
    assert functions["pad"]["args_count"] == 2
    assert "trim" not in functions["run"]["calls_out_to"]
    assert {"done", "pad"} <= set(functions["run"]["calls_out_to"])


def test_the_where_keyword_on_the_binding_line():
    source = "run :: Int -> Int\nrun n = body\n  where body = let pad k = trim k\n               in done (pad n)\n"
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(source, "")["functions"]
    units = {f["name"]: set(f["calls_out_to"]) for f in funcs}
    assert units["pad"] == {"trim"}
    assert {"done", "pad"} <= units["run"]
    assert "trim" not in units["run"]


def test_a_long_body_second_clause_and_sibling_binding():
    units = _units(
        "    body = let pad 0 = stop 0\n"
        "               pad k = trim k $\n"
        "                 widen k\n"
        "               other k = shift k\n"
        "           in done (pad n)\n"
    )
    assert units["pad"] == {"stop", "trim", "widen"}
    assert units["other"] == {"shift"}
    assert "done" in units["run"]


def test_a_guarded_inline_function():
    units = _units("    body = let pad k | big k = trim k\n               pad k = widen k\n           in done n\n")
    assert units["pad"] == {"big", "trim", "widen"}
    assert "done" in units["run"]


@pytest.mark.parametrize(
    "line",
    [
        "    body = let pad k = trim k in done (pad n)\n",
        "    body = [ y | let pad k = trim k, y <- done pad ]\n",
        "    body = let pad = trim n\n           in done pad\n",
        '    body = emit "x = let pad k = trim k"\n',
        "    body = done n -- x = let pad k = trim k\n",
        "    body = outlet pad k = trim k\n",
    ],
)
def test_no_unit_for_other_lets(line):
    assert "pad" not in _units(line)


def test_a_function_head_keeps_its_own_line():
    units = _units("    body a = let pad k = trim k\n             in done (pad a)\n")
    assert "pad" not in units
    assert {"trim", "done"} <= units["body"]


@pytest.mark.parametrize(
    "payload",
    [
        lambda n: " " * n + "x\n",
        lambda n: "  " + "-> " * n + "\n",
        lambda n: "  do let " * n + "\n",
        lambda n: "  x = let " + "a " * n + "\n",
    ],
)
def test_the_prefix_is_redos_safe(payload):
    pattern = LANGUAGE_DEFINITIONS["haskell"]["rules"]["func_start"]
    assert_scales_linearly(lambda n: list(pattern.finditer(payload(n))), 2000, 16000)
