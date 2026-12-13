"""#10128: a haskell name that is only passed to a function, or is an operand, is not a call."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS_DIR = str(Path(__file__).resolve().parent.parent.parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from _timing import assert_cpu_below  # noqa: E402 # type: ignore


def _callees(body: str) -> set[str]:
    code = "run :: Int -> Int\n" + body
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {callee for func in funcs for callee in func["calls_out_to"]}


@pytest.mark.parametrize(
    ("body", "argument"),
    [
        ("run x = do\n  when more again\n", "more"),
        ("run x = do\n  unless ctf $ again x\n", "ctf"),
        ("run x = ws \\\\ others x\n", "ws"),
        ("run x = zipWith (-) ns (0:ns)\n", "ns"),
        ('run x = pad "a" width (x)\n', "width"),
        ("run x = case x of\n  A -> B.space\n  (C :< _) -> x\n", "space"),
        ("run x = do\n  grabKey d x True\n    grabModeAsync grabModeSync\n", "grabModeAsync"),
        ("run x = do\n  grabButton d x\n    pointerMode grabModeSync none\n", "pointerMode"),
    ],
)
def test_an_argument_is_not_a_call(body: str, argument: str) -> None:
    assert argument not in _callees(body)


@pytest.mark.parametrize(
    ("body", "callee"),
    [
        ("run x = if f x then 1 else 2\n", "f"),
        ("run x = case g x of\n  _ -> 1\n", "g"),
        ("run x = when (p x) $ again x\n", "p"),
        ("run x = forM xs \\y -> again y\n", "forM"),
        ("run x = f (x)\n", "f"),
        ("run x = do\n  foo x\n  bar x\n", "bar"),
        ("run x = do\n  foo x\n  forM_ x $ \\y ->\n    bar y\n", "bar"),
        ("run x = y\n  where\n    y = foo x\n    z = bar x\n", "bar"),
        ("run x = render\n  (x + 1)\n", "render"),
        ("run x = Org (M.fromList\n  (zip x x))\n", "M.fromList"),
        ("run x = pre x <> T.replicate\n  (x - 1) x\n", "T.replicate"),
    ],
)
def test_neighbouring_forms_stay_calls(body: str, callee: str) -> None:
    assert callee.rsplit(".", 1)[-1] in {name.rsplit(".", 1)[-1] for name in _callees(body)}


def test_many_continued_lines_stay_linear() -> None:
    body = "run x = do\n  foo x x\n" + "    bar baz qux\n" * 4000

    assert_cpu_below(lambda: _callees(body), 5.0, repeats=1)
