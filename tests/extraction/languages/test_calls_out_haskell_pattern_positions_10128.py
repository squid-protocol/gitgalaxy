"""
#10128 (calls_out contract C3, docs/calls_out_rule_contract.md): a constructor in a Haskell PATTERN position is
matched, not called. Covers case alternatives (nested, list, tuple, cons, record, as and qualified patterns),
lambda patterns, `<-` binds and pattern guards, and clause heads whose guards start on later lines. Guards, bodies,
scrutinees, view-pattern functions and constructors in expressions stay calls.

Driven through `StructuralExtractor.splice()`, the path a scan takes.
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

_CASE = "run x = case x of\n"


def _callees(body: str) -> set[str]:
    code = "run :: Int -> Int\n" + body
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    out: set[str] = set()
    for f in funcs:
        out.update(f["calls_out_to"])
    return out


@pytest.mark.parametrize(
    "body, callees",
    [
        # case alternatives
        (_CASE + "  Right (output, reports) -> pure ()\n", {"pure"}),
        (_CASE + "  ZipOutput bs | ok bs -> go bs\n", {"ok", "go"}),
        (_CASE + "  Left (_ :: C.SomeException) ->\n    pure ()\n", {"pure"}),
        (_CASE + "  A.ISuccess v -> pure v\n  (A.IError a b) -> err a\n", {"pure", "err"}),
        (_CASE + "  Plain{}:_ -> 1\n  ((Para y:ys) : zs) | not (any isPara ys) -> 2\n", {"not", "any"}),
        (_CASE + "  [RawBlock (Format f) raw] -> use f\n", {"use"}),
        (_CASE + "  (Just (Box !a), ~(Box b)) -> use a\n", {"use"}),
        ("run x = case g x of Just (a, b) -> h a\n", {"g", "h"}),
        # lambda patterns
        ("run x = mapM_ (\\(Foo a) -> use a) x\n", {"mapM_", "use"}),
        # binds and pattern guards
        (
            "run x = do\n  ss@W.StackSet{ W.current = c@W.Screen{ W.workspace = ws }} <- gets windowset\n  pure ss\n",
            {"gets", "pure"},
        ),
        ("run x\n  | Just (Box y) <- find k x = go y\n  | otherwise = x\n", {"find", "go"}),
        # a clause head whose guards come on later lines
        ("run il@(Image _ _ (src,_))\n  | ok src = go src\n  | otherwise = il\n", {"ok", "go"}),
    ],
)
def test_a_constructor_in_a_pattern_is_not_a_call(body, callees):
    assert _callees(body) == callees


@pytest.mark.parametrize(
    "body, callees",
    [
        # a guard and an arrow body keep their calls
        ("run x\n  | isBig x = shrink x\n", {"isBig", "shrink"}),
        # constructors in expressions
        ("run x = Left (Err x)\n", {"Left", "Err"}),
        (_CASE + "  _ -> Right (Box x)\n", {"Right", "Box"}),
        # a scrutinee before `of`
        ("run x = case parseIt x of\n  _ -> done x\n", {"parseIt", "done"}),
        # a comprehension draws from a call
        ("run x = [ wrap y | y <- items x ]\n", {"wrap", "items"}),
        # MultiWayIf guards
        ("run x = if | isBig x -> shrink x\n           | otherwise -> grow x\n", {"isBig", "shrink", "grow"}),
    ],
)
def test_calls_beside_patterns_are_kept(body, callees):
    assert callees <= _callees(body)


def test_a_view_pattern_function_stays_a_call():
    assert {"stripPrefix", "go"} <= _callees(_CASE + "  (T.stripPrefix p -> Just r) -> go r\n")


@pytest.mark.parametrize(
    "line",
    [
        "  " + "(" * 4000 + " -> x\n",
        "  " + "Just " * 4000 + "<- x\n",
        "  " + "a -> " * 4000 + "x\n",
        "  " + "| a " * 4000 + "<- x\n",
    ],
)
def test_long_lines_stay_cheap(line):
    assert_cpu_below(lambda: _callees("run x = do\n" + line), 2.0)
