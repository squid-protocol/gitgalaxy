"""#10128: a nested unit that ends past its cut-off parent still owns its calls (contract C8, #3642)."""

import pytest

from gitgalaxy.core import detector
from gitgalaxy.core.detector import StructuralExtractor, _blank_nested_units
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

CODE = "aaaa\nbbbb\ncccc\ndddd\neeee\n"  # five 5-char lines


@pytest.fixture
def tiny_cap(monkeypatch):
    monkeypatch.setattr(detector, "_BODY_CUT_SPAN", 10)


def _blank(sat_span, *others):
    units = sorted([sat_span, *others])
    lo, hi = sat_span
    sat = {"start_idx": lo, "end_idx": hi}
    return _blank_nested_units(units, [u[0] for u in units], CODE, sat, CODE[lo:hi])


@pytest.mark.parametrize(
    "sat, others, expected",
    [
        # fully nested
        ((0, 20), [(5, 10)], "aaaa\n    \ncccc\ndddd\n"),
        # straddles the parent's cut end
        ((0, 14), [(10, 25)], "aaaa\nbbbb\n    "),
        # an earlier nested unit and a straddling one
        ((0, 20), [(5, 10), (15, 25)], "aaaa\n    \ncccc\n    \n"),
        # two levels, both past the cut
        ((0, 14), [(5, 25), (10, 20)], "aaaa\n    \n    "),
        # starts at the cut end: a sibling, not nested
        ((0, 15), [(15, 25)], None),
        # same span
        ((0, 15), [(0, 15)], None),
        # same start, longer: not nested
        ((0, 15), [(0, 25)], None),
        # starts before the parent and ends inside it: not nested
        ((5, 20), [(0, 10)], None),
    ],
)
@pytest.mark.usefixtures("tiny_cap")
def test_blank_nested_units(sat, others, expected):
    assert _blank(sat, *others) == expected


def test_a_parent_under_the_cap_keeps_its_text():
    # The inner unit's end runs long; `sat` was not cut, so its tail is its own.
    assert _blank((0, 14), (10, 25)) is None


@pytest.mark.parametrize("language", ["typescript", "javascript"])
def test_capped_parent_drops_the_straddling_units_calls(language):
    # The parent's brace never closes, so its body is cut at the 50,000-char lookahead,
    # in the middle of `inner`.
    source = (
        "export function outer(a) {\n  early(a);\n"
        + "  const v = 1 + 2 + a;\n" * 2150
        + "  function inner(b) {\n"
        + "    const w = 3 + 4 + b;\n" * 300
        + "    late(b);\n  }\n"
    )
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, language)
    result = StructuralExtractor(language, LANGUAGE_DEFINITIONS).splice(streams["code_stream"], "")
    units = {f["name"]: f for f in result["functions"]}
    assert units["inner"]["start_idx"] < units["outer"]["end_idx"] < units["inner"]["end_idx"]
    assert units["inner"]["calls_out_to"] == ["late"]
    assert units["outer"]["calls_out_to"] == ["early"]
