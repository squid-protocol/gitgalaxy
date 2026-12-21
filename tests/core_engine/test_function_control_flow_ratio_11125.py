# ruff: noqa: S101
"""#11125: a function's control_flow_ratio is decision points per coding line, as the file's is since #2770.

The structural_boundaries family is being retired (docs/structural_boundaries_decision.md), so the per-function
ratio must not move with that tally. The rules here are minimal mocks: the arithmetic is under test, not a
language's vocabulary.
"""

import re

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

BRANCH = re.compile(r"\b(if|elif|for|while)\b")
VOCABULARY = re.compile(r"\b(return|print)\b")

# family, func_start, a function with 2 decisions on 6 coding lines
CASES = {
    "brace": (
        "c_style_comment",
        r"^[ \t]*\w+\s+([a-zA-Z_]\w*)\s*\([^)]*\)\s*\{",
        "int f(int a) {\n  if (a) {\n    while (a) { a--; }\n  }\n  return a;\n}\n",
    ),
    "indent": (
        "single_line_only",
        r"^[ \t]*def\s+([a-zA-Z_]\w*)\s*\(",
        "def f(a):\n    if a:\n        while a:\n            a -= 1\n    print(a)\n    return a\n",
    ),
}


def _scan(family, func_start, code, vocabulary=VOCABULARY):
    lang = {
        "lexical_family": family,
        "rules": {"func_start": re.compile(func_start, re.M), "branch": BRANCH, "structural_boundaries": vocabulary},
    }
    return StructuralExtractor("mock", {"mock": lang}).splice(code, "")


def _function(case, code=None, **kwargs):
    family, func_start, default = CASES[case]
    functions = _scan(family, func_start, default if code is None else code, **kwargs)["functions"]
    assert [f["name"] for f in functions] == ["f"]
    return functions[0]


@pytest.mark.parametrize("case", sorted(CASES))
def test_ratio_is_branches_over_coding_lines(case):
    assert _function(case)["control_flow_ratio"] == round(2 / 6, 3)


def test_a_keyword_end_language_counts_its_end_lines():
    """The shipped ruby profile: 2 decisions on 8 coding lines."""
    code = "def f(a)\n  if a\n    while a\n      a -= 1\n    end\n  end\n  a\nend\n"
    result = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")
    assert result["functions"][0]["control_flow_ratio"] == 0.25


def test_no_branch_is_zero_and_ninety_degrees():
    function = _function("brace", "int f(int a) {\n  return a;\n}\n")
    assert function["control_flow_ratio"] == 0.0
    assert function["angle"] == 90.0


def test_straight_line_vocabulary_does_not_move_it():
    with_words = _function("indent")
    without = _function("indent", vocabulary=re.compile(r"(?!)"))
    assert with_words["control_flow_ratio"] == without["control_flow_ratio"]
    assert with_words["angle"] == without["angle"]


def test_blank_lines_are_not_coding_lines():
    code = "int f(int a) {\n\n  if (a) {\n\n    while (a) { a--; }\n  }\n\n  return a;\n}\n"
    assert _function("brace", code)["control_flow_ratio"] == round(2 / 6, 3)


def test_code_lines_opening_with_a_comment_marker_character_count():
    """`*p = 0;` and `#define` are code; only the comment-stripped stream says what is not."""
    code = "int f(int *p) {\n#define N 1\n  *p = 0;\n  if (*p) {\n  }\n}\n"
    assert _function("brace", code)["control_flow_ratio"] == round(1 / 6, 3)


def test_several_decisions_on_one_line_exceed_one_and_the_angle_stays_in_range():
    function = _function("brace", "int f(int a) { if (a) if (a) while (a) a--; }\n")
    assert function["control_flow_ratio"] == 3.0
    assert function["angle"] == 22.5


def test_a_one_function_file_has_the_same_ratio_at_both_levels():
    family, func_start, code = CASES["brace"]
    result = _scan(family, func_start, code)
    assert result["functions"][0]["control_flow_ratio"] == result["total_control_flow_ratio"]
