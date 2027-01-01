"""
#10128: where a Haskell construct ends. A name ends after its last prime, a name quote (`'foo`, `''Foo`) is not a
char literal, a clause head may close on a later line, and an application may take its argument from the next one.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS_DIR = str(Path(__file__).resolve().parent.parent.parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)
from _timing import assert_cpu_below  # noqa: E402 # type: ignore


def _calls(code: str) -> set[str]:
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice("run :: Int -> Int\n" + code, "")["functions"]
    return {callee for func in funcs for callee in func["calls_out_to"]}


@pytest.mark.parametrize("primes", ["'", "''", "'''"])
def test_a_primed_name_is_whole_as_head_and_as_argument(primes):
    assert _calls(f"run x = foo{primes} x (bar{primes} y)\n") == {f"foo{primes}", f"bar{primes}"}
    assert _calls(f"run x = foo x{primes} (bar y{primes})\n") == {"foo", "bar"}


@pytest.mark.parametrize("primes", ["'", "''"])
def test_a_primed_binder_in_a_case_pattern_adds_no_constructor_call(primes):
    code = f"run t = case uncons t of\n  Just (t{primes}, _) -> t{primes}\n  Nothing -> t\n"
    assert _calls(code) == {"uncons"}


@pytest.mark.parametrize("quoted", ["'foo 'bar", "''Foo ''Bar", "'True x"])
def test_a_name_quote_does_not_open_a_char_literal(quoted):
    assert "f" in _calls(f"run x = do\n  f {quoted}\n  g (h x)\n")


@pytest.mark.parametrize("literal", ["'a'", "'\\n'", "'\\''", "'\\\\'", "'\\x41'", "'('"])
def test_a_char_literal_still_hides_its_content(literal):
    assert _calls(f"run x = g (h {literal}) x\n") == {"g", "h"}
    assert _calls(f"run x = g 'a' {literal} x\n") == {"g"}


@pytest.mark.parametrize(
    "code, expected",
    [
        ("run r1@(Rectangle x1 y1) r2@(Rectangle x2 y2)\n = and [ r1 ]\n", {"and"}),
        ("run (Rectangle sx sy) (W.RationalRect rx ry)\n = floor sx\n", {"floor"}),
        ("run opts (Div (a,b)\n          (Header lvl ils : xs)) = do\n  ask\n", {"ask"}),
        ("run x = y\n  where go (Div a)\n          (Header b)\n          = sp a\n", {"sp"}),
    ],
    ids=["as-patterns", "qualified-constructor", "open-bracket", "where-bound"],
)
def test_a_clause_head_closing_on_a_later_line_is_a_pattern(code, expected):
    assert _calls(code) == expected


@pytest.mark.parametrize(
    "code, expected",
    [
        (
            "run r = inTags\n  $ literal\n  $ fixNS\n  $ removeAttr r\n",
            {"inTags", "literal", "fixNS", "removeAttr"},
        ),
        ('run s = do\n  Context $ M.fromList\n  [ ("a", s)\n  ]\n', {"Context", "fromList"}),
        ('run w = do\n      T.pack $ printf\n      "a = %s"\n      (T.unpack w)\n', {"pack", "printf", "unpack"}),
    ],
    ids=["dollar-lines", "list-argument", "string-argument"],
)
def test_an_application_takes_its_argument_from_the_next_line(code, expected):
    assert _calls(code) == expected


@pytest.mark.parametrize(
    "second, expected",
    [
        ("(a, b) <- bar w", {"foo", "bar", "qux"}),
        ("[c] <- baz w", {"foo", "baz", "qux"}),
        ("Rec {f = v} <- baz w", {"foo", "baz", "qux"}),
    ],
)
def test_a_bind_at_the_same_indent_is_a_new_statement(second, expected):
    assert _calls(f"run w = do\n  foo w\n  {second}\n  qux w\n") == expected


def test_a_comprehension_line_keeps_its_own_calls():
    assert _calls("run xs = concat\n  [ f x | x <- g xs ]\n") == {"concat", "f", "g"}


@pytest.mark.parametrize(
    "code",
    [
        "run x = f x" + "'" * 20000 + "\n",
        "run (A a)\n" + "  (B b)\n" * 3000,
        "run x = f\n" + "  $ g\n" * 3000,
        'run x = do\n  f\n  "' + "\\\\" * 20000 + "\n",
    ],
    ids=["primes", "head-lines", "dollar-lines", "open-string"],
)
def test_the_new_passes_stay_bounded(code):
    assert_cpu_below(lambda: _calls(code), 2.0)
