"""
#10128: `where f x = ..` and `let f x = ..` open a layout block at the NAME's column. A sibling binding at that column
ends `f`; its calls belong to the enclosing function (or to its own unit), never to `f`.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _units(code: str) -> dict[str, tuple[set[str], int, int]]:
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice("run :: Int -> Int\n" + code, "")["functions"]
    return {f["name"]: (set(f["calls_out_to"]), f["start_line"], f["end_line"]) for f in funcs}


def _calls(code: str) -> dict[str, set[str]]:
    return {name: unit[0] for name, unit in _units(code).items()}


def _in_where(first: str, *rest: str, gap: str = " ") -> str:
    column = " " * (len("  where") + len(gap))
    return "run x = top x\n  where" + gap + first + "\n" + "".join(column + line + "\n" for line in rest)


def _in_let(first: str, *rest: str, gap: str = " ") -> str:
    column = " " * (len("  let") + len(gap))
    return "run x =\n  let" + gap + first + "\n" + "".join(column + line + "\n" for line in rest) + "  in top x\n"


@pytest.mark.parametrize("block", [_in_where, _in_let])
@pytest.mark.parametrize("gap", [" ", "   "])
def test_a_sibling_value_binding_belongs_to_the_enclosing_function(block, gap):
    calls = _calls(block("f y = inner y", "v = outer x", gap=gap))
    assert calls["f"] == {"inner"}
    assert {"top", "outer"} <= calls["run"]
    assert "inner" not in calls["run"]


@pytest.mark.parametrize("block", [_in_where, _in_let])
@pytest.mark.parametrize(
    "sibling",
    [
        ("g z = other z",),
        ("g :: Int -> Int", "g z = other z"),
    ],
)
def test_a_sibling_function_is_its_own_unit(block, sibling):
    calls = _calls(block("f y = inner y", *sibling))
    assert calls["f"] == {"inner"}
    assert calls["g"] == {"other"}
    assert not {"inner", "other"} & calls["run"]


@pytest.mark.parametrize("block", [_in_where, _in_let])
def test_every_clause_at_the_name_column_stays_in_the_unit(block):
    calls = _calls(block("f 0 = zero x", "f n = more n", "f' = outer x"))
    assert calls["f"] == {"zero", "more"}
    assert "outer" in calls["run"]


@pytest.mark.parametrize("block", [_in_where, _in_let])
def test_guards_deeper_lines_and_a_nested_where_stay_in_the_unit(block):
    code = block(
        "f y",
        "  | ready y = go y",
        "  | otherwise =",
        "      stop (h y)",
        "  where h = deep y",
        "v = outer x",
    )
    calls = _calls(code)
    assert {"ready", "go", "stop", "h", "deep"} <= calls["f"]
    assert "outer" not in calls["f"]
    assert "outer" in calls["run"]


@pytest.mark.parametrize("block", [_in_where, _in_let])
def test_a_one_line_binding_is_a_unit_one_line_long(block):
    _, start, end = _units(block("f y = inner y", "v = outer x"))["f"]
    assert start == end


def test_in_ends_a_let_binding():
    calls = _calls(_in_let("f y = inner y"))
    assert calls["f"] == {"inner"}
    assert "top" in calls["run"]


def test_a_binding_below_a_bare_where_is_unchanged():
    calls = _calls("run x = top x\n  where\n    f y = inner y\n    v = outer x\n")
    assert calls["f"] == {"inner"}
    assert {"top", "outer"} <= calls["run"]
