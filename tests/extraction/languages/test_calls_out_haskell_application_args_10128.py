"""
#10128 (calls_out contract, docs/calls_out_rule_contract.md): a Haskell head is applied when its argument comes
through a `$` / `$!` that ends the line, or when its first arguments are string literals one after another. The dot of
a qualified name is not a composition, so a qualified name in argument position stays an argument.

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
        # `$` / `$!` ends the line, after each context a head can follow
        ("run x =\n  unsafeBuilder $\n    x\n", {"unsafeBuilder"}),
        ("run x = unlines $\n    [x]\n", {"unlines"}),
        ("run x = do\n  let msg = unlines $\n        [x]\n  pure msg\n", {"unlines", "pure"}),
        ("run x = do\n  y <- forever $\n    x\n  pure y\n", {"forever", "pure"}),
        ("run x = putStr . unlines $\n    x\n", {"unlines"}),
        ("run x = drop (x - 1) $ cycle $\n    x\n", {"drop", "cycle"}),
        ("run x = evaluate $!\n    x\n", {"evaluate"}),
        ("run x = M.fromList $\n    x\n", {"fromList"}),
        ("run x = Context $\n    x\n", {"Context"}),
        ("run x = go' $\n    x\n", {"go'"}),
        ('run x = T.replace "a" " " $\n    x\n', {"replace"}),
        # a string argument followed by another string argument
        ('run s = T.replace "</v>" "<v>" s\n', {"replace"}),
        ('run s = a <> T.replace "a" "b" s <> c\n', {"replace"}),
        ('run s = replace "a" "b" "c"\n', {"replace"}),
        ('run s = do\n  Parameter "alt" "text"\n', {"Parameter"}),
        ('run s = wrap (RawInline "latex" "x") s\n', {"wrap", "RawInline"}),
        ("run s = notes '[' ']' s\n", {"notes"}),
        # a spaced composition into a qualified head still applies it
        ("run x = a . Jira.Str $\n    x\n", {"Str"}),
    ],
)
def test_the_head_is_a_call(body, callees):
    assert _callees(body) == callees


@pytest.mark.parametrize(
    "body, callees",
    [
        # an argument before the line-final `$` is no head
        ("run x = mapM_ print x $\n    x\n", {"mapM_"}),
        # a string pair in a pattern is matched, not applied
        ('run x = case x of\n  Pair "a" "b" -> pure x\n', {"pure"}),
        # the dot of a qualified name is no composition: the name stays an argument
        ("run x = intersperse B.linebreak $\n    x\n", {"intersperse"}),
        ("run x = map T.singleton x\n", {"map"}),
        ("run x = styled Jira.Strong x\n", {"styled"}),
        ("run x = decodeWith TE.lenient x\n", {"decodeWith"}),
        ("run x = mapM_ Data.Map.empty x\n", {"mapM_"}),
        # a type annotation names types
        ("run x = (x :: Maybe Int)\n", set()),
    ],
)
def test_no_call_is_added(body, callees):
    assert _callees(body) == callees


def test_a_splice_is_not_an_application_of_the_name_before_it():
    assert "name" not in _callees("run x = name $(splice x)\n")


@pytest.mark.parametrize("unit", ['f "a" ', "f $\n", 'f "', "f $!"])
def test_the_argument_lookahead_stays_linear(unit):
    body = "run x = " + unit * 4000 + "\n"
    assert_cpu_below(lambda: _callees(body), 5.0, what=f"calls_out over {unit!r}")
