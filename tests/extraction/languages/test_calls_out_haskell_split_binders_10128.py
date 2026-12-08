"""#10128 (slice 9): a Haskell binder or pattern whose end is on a later line, or hidden behind a prime.

The `=` of a clause head, the `}` of a record pattern, or the guard of a local function is not where
the engine looked, which lost a unit, read a pattern constructor as a call, or lost a call.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly


def _units(code: str) -> dict[str, set[str]]:
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice("run :: Int -> Int\n" + code, "")["functions"]
    return {f["name"]: set(f["calls_out_to"]) for f in funcs}


@pytest.mark.parametrize("literal", ["' '", "'-'", "'\"'", "'\\n'", "'\\''"])
def test_a_primed_name_before_a_char_literal_is_a_unit(literal):
    units = _units(f"run n = go n\n  where\n    f' c = c == {literal} || emit c\n")
    assert units["f'"] == {"emit"}


@pytest.mark.parametrize("quoted", ["'='", "''Maybe", "'Just"])
def test_a_char_literal_and_a_quoted_name_make_no_call(quoted):
    assert _units(f"run n = emit {quoted} n\n")["run"] == {"emit"}


@pytest.mark.parametrize(
    ("code", "calls"),
    [
        ('run (Raw (Format "h") (lower -> s))\n  = emit s\n', {"emit", "lower"}),
        ("run (Box x)\n\n  = emit x\n", {"emit"}),
        ("run (Box x)\n  -- why\n  = emit x\n", {"emit"}),
    ],
)
def test_a_split_clause_head_records_no_pattern_constructor(code, calls):
    assert _units(code)["run"] == calls


def test_a_construction_before_a_deeper_guard_line_stays_a_call():
    assert _units("run n = emit (Box (wrap n))\n  where\n    wrap = id\n")["run"] >= {"Box", "emit"}


@pytest.mark.parametrize(
    "code",
    [
        "run n = case n of\n  Node { label = l\n       , kids = k } -> emit l k\n",
        "run n = do\n  Node { label = l\n       , kids = k } <- n\n  emit l k\n",
    ],
)
def test_a_record_pattern_split_over_lines_is_no_call(code):
    assert _units(code)["run"] == {"emit"}


def test_a_record_construction_split_over_lines_stays_a_call():
    units = _units("run n = emit Node { label = n\n                 , kids = Leaf n }\n")
    assert units["run"] == {"emit", "Leaf"}


def test_a_split_construction_before_the_next_binding_stays_a_call():
    units = _units("run n = do\n  let p = Params\n        { reader = n\n        }\n\n  doc <- load p\n  emit doc\n")
    assert units["run"] == {"Params", "load", "emit"}


def test_a_guarded_local_function_with_its_equals_below_is_a_unit():
    units = _units(
        "run w = do\n"
        "    let adjust (Rect x) | x > 1 || x < 0\n"
        "                          = Rect (half x)\n"
        "        adjust r = other r\n"
        "\n"
        "        f ws = insert1 (adjust w) ws\n"
        "    windows f\n"
    )
    assert units["adjust"] == {"Rect", "half", "other"}
    assert units["f"] == {"insert1", "adjust"}
    assert units["run"] == {"windows"}


def test_a_list_comprehension_bar_is_no_guard():
    units = _units("run n = do\n  let f m = [ g y | y <- m ]\n  emit [ y | y <- n ]\n          == n\n")
    assert set(units) == {"run", "f"}
    assert units["f"] == {"g"}


def test_a_statement_naming_a_let_function_is_a_call_not_a_clause():
    units = _units("run n = do\n  let f m = emit m\n  f n\n")
    assert units == {"run": {"f"}, "f": {"emit"}}


def test_a_later_clause_at_the_binding_column_stays_in_the_unit():
    units = _units("run n = do\n  let f 0 = zero\n      f m = emit m\n  f n\n")
    assert units["f"] >= {"emit"}
    assert units["run"] == {"f"}


@pytest.mark.parametrize(
    "unit",
    [
        "run (Box (lower -> x))\n\n  = emit x\n",
        "  let f m | m > 0\n",
        "  let f' c = c == ' '\n",
        "  g Node { label = l\n         , kids = k } = l\n",
    ],
)
def test_the_new_passes_scale_linearly(unit):
    assert_scales_linearly(lambda size: _units(unit * size), 100, 800)
