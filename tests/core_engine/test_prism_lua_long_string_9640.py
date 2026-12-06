"""#9640: a `--` inside a Lua long string (`[[ ... ]]`, `[=[ ... ]=]`) is data, not a comment."""

from __future__ import annotations

import pytest

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _streams(src: str) -> tuple[str, str]:
    r = _PRISM.split_streams(src, "lua")
    return r["code_stream"], r["comment_stream"]


@pytest.mark.parametrize(
    "src",
    [
        "local s = [[ -- TODO fix ]]\nx = 1\n",
        "local s = [==[ -- TODO ]] still data ]==]\nx = 1\n",
        "local s = [[\n-- TODO fix\n]]\nx = 1\n",
    ],
)
def test_marker_inside_long_string_is_not_a_comment(src):
    code, comment = _streams(src)
    assert "TODO" not in comment
    assert comment.strip() == ""
    assert "TODO" in code


def test_real_comment_after_a_long_string_still_counts():
    code, comment = _streams("local s = [[ -- a ]] -- real\n")
    assert comment.strip() == "-- real"
    assert "-- a" in code


def test_real_comment_after_a_multiline_long_string_still_counts():
    _code, comment = _streams("local s = [[\n-- a\n]]\nx = 1 -- real\n")
    assert comment.strip() == "-- real"


def test_long_comment_is_still_a_comment():
    code, comment = _streams("--[[ TODO ]] x = 1\n--[==[ y ]] z ]==] w = 2\n")
    assert "TODO" in comment
    assert "y ]] z" in comment
    assert "x = 1" in code and "w = 2" in code


def test_long_string_opener_in_a_quoted_string_is_not_one():
    _code, comment = _streams('local s = "[[" -- real\nlocal t = "]]"\n')
    assert comment.strip() == "-- real"
