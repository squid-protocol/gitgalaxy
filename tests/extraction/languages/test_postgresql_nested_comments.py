"""PostgreSQL nested block comments (#9550, SQL Lexical Structure 4.1.5): both streams, the whole input class."""

import pytest

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

LANG = "postgresql"


@pytest.fixture(scope="module")
def prism():
    return Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _code(prism, text):
    return prism.split_streams(text, LANG)["code_stream"]


@pytest.mark.parametrize(
    "src",
    [
        "/* outer /* inner */ IF x > 0 THEN */\n",
        "/* a /* b /* c */ IF d */ IF e */\n",
        "/* a\n/* b\nIF x\n*/\nIF y\n*/\n",
        "/* a /* b */ /* c */ IF z */\n",
        "/*/ IF x */\n",
    ],
)
def test_nested_block_comment_leaves_no_code(prism, src):
    code = _code(prism, src)
    assert "IF" not in code
    assert code.count("\n") == src.count("\n")


def test_code_after_the_outer_close_survives(prism):
    code = _code(prism, "/* a /* b */ c */ SELECT 1;\n")
    assert "SELECT 1;" in code
    assert " c " not in code


def test_comment_markers_inside_strings_are_not_comments(prism):
    for src in ("SELECT '/* x' , 1;\n", "SELECT E'\\'/*', 1;\n", 'SELECT "a/*" , 1;\n', "SELECT 'it''s /*', 1;\n"):
        assert ", 1;" in _code(prism, src), src


def test_line_comment_hides_an_opener(prism):
    code = _code(prism, "-- /* not a block\nSELECT 1;\n")
    assert "SELECT 1;" in code


def test_unclosed_nested_opener_does_not_hang_or_lose_earlier_code(prism):
    code = _code(prism, "SELECT 1;\n/* a /* b */ IF x\n")
    assert "SELECT 1;" in code


def test_positional_comment_stream_keeps_nested_comment_and_line_count(prism):
    src = "SELECT 1; /* a /* b */ IF x */\nSELECT 2;\n"
    pos = prism.split_positional_comment_stream(src, LANG)
    assert "IF x" in pos
    assert pos.count("\n") == src.count("\n")
