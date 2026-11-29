"""Ruby `=begin`..`=end` block comments and the `__END__` DATA section (#9435, #9436).

Both are multi-line non-code regions the line_exclusive stripper never covered: the body lines
stayed in the code stream. The same span pattern feeds the code stream and the positional
comment stream, so the two agree on line numbers.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _code(src: str) -> str:
    return _PRISM.split_streams(src, "ruby")["code_stream"]


def _comment(src: str) -> str:
    return _PRISM.split_streams(src, "ruby")["comment_stream"]


@pytest.mark.parametrize("tag", ["", " rdoc", " pod", " foo bar"])
def test_block_body_leaves_code_stream(tag):
    src = f"=begin{tag}\nSECRET_BODY\n=end\nvalue = 1\n"
    assert "SECRET_BODY" not in _code(src)
    assert "value = 1" in _code(src)
    assert "SECRET_BODY" in _comment(src)


def test_line_numbers_hold():
    src = "a = 1\n=begin\nx\ny\n=end\nb = 2\n"
    lines = _code(src).split("\n")
    assert lines[0] == "a = 1"
    assert lines[5] == "b = 2"


def test_unterminated_begin_runs_to_end_of_file():
    code = _code("a = 1\n=begin\nBODY\nmore\n")
    assert "BODY" not in code and "a = 1" in code


def test_end_with_trailing_text_closes_the_block():
    code = _code("=begin\nBODY\n=end trailing words\nafter = 1\n")
    assert "BODY" not in code and "after = 1" in code


def test_back_to_back_blocks():
    code = _code("=begin\nONE\n=end\n=begin\nTWO\n=end\nlive = 1\n")
    assert "ONE" not in code and "TWO" not in code and "live = 1" in code


def test_code_between_blocks_stays():
    code = _code("=begin\nONE\n=end\nmid = 1\n=begin\nTWO\n=end\n")
    assert "mid = 1" in code and "ONE" not in code and "TWO" not in code


@pytest.mark.parametrize("marker", ["  =begin", "\t=begin"])
def test_indented_begin_is_code(marker):
    code = _code(f"{marker}\nBODY\n=end\n")
    assert "BODY" in code


def test_begin_prefix_word_is_not_a_marker():
    assert "BODY" in _code("=beginning\nBODY\n=end\n")


def test_begin_inside_hash_comment_is_not_a_marker():
    code = _code("# =begin\nlive = 1\n")
    assert "live = 1" in code


def test_crlf_endings():
    code = _code("=begin\r\nBODY\r\n=end\r\nlive = 1\r\n")
    assert "BODY" not in code and "live = 1" in code


def test_data_section_leaves_code_stream():
    src = "value = 1\n__END__\nDATA_LINE\nmore\n"
    assert "DATA_LINE" not in _code(src)
    assert "value = 1" in _code(src)
    assert "DATA_LINE" in _comment(src)


def test_indented_end_marker_is_code():
    assert "after" in _code("  __END__\nafter\n")


def test_end_marker_prefix_is_not_data_section():
    assert "after" in _code("__END__x\nafter\n")


def test_rdoc_block_still_counts_as_doc():
    comment = _comment("=begin rdoc\nDocs here\n=end\ndef f; end\n")
    assert "=begin rdoc" in comment


def test_positional_stream_keeps_line_numbers_and_text():
    src = "a = 1\n=begin\nBODY\n=end\n# hash\nb = 2\n"
    pos = _PRISM.split_positional_comment_stream(src, "ruby")
    lines = pos.split("\n")
    assert len(lines) == len(src.split("\n"))
    assert lines[2] == "BODY"
    assert lines[0] == "" and lines[5] == ""


def test_unterminated_block_is_linear_time():
    src = "x = 1\n=begin\n" + "filler line\n" * 100_000
    assert_cpu_below(lambda: _code(src), 5.0, what="unterminated =begin block")
    assert "filler" not in _code(src)
