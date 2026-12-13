"""#9558: F# `(* ... *)` block comments (single-line, multi-line, nested) go to the comment stream, `//` still does."""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _streams(src: str):
    st = _PRISM.split_streams(src, "fsharp")
    return st["code_stream"], st["comment_stream"]


def test_fsharp_uses_the_fsharp_family():
    assert LANGUAGE_DEFINITIONS["fsharp"]["lexical_family"] == "recursive_block_fsharp"


def test_issue_reproducer():
    code, comment = _streams("(* if x then 1 else 0 *)\n")
    assert "if x then" not in code
    assert "if x then" in comment


def test_multiline_comment_leaves_code():
    code, comment = _streams("let f x =\n  (* match\n  while z *)\n  x\n")
    assert "match" not in code and "while" not in code
    assert "let f x" in code
    assert "while z" in comment


def test_nested_comments_close_on_the_matching_delimiter():
    code, comment = _streams("(* outer (* inner if *) still_outer while *)\nlet g y = y\n")
    assert "still_outer" not in code and "while" not in code
    assert "still_outer" in comment
    assert "let g y" in code


def test_doc_block_comment():
    code, comment = _streams("(** Doc: returns if *)\nlet f x = x\n")
    assert "Doc" not in code
    assert "Doc" in comment


def test_line_comment_still_stripped():
    code, comment = _streams("let a = 1 // if hidden\nlet b = 2\n")
    assert "hidden" not in code
    assert "hidden" in comment
    assert "let b" in code


def test_line_comment_holding_a_block_opener_does_not_open_one():
    code, _ = _streams("let a = 1 // see (* here\nlet b = while_loop\n")
    assert "while_loop" in code


@pytest.mark.parametrize(
    "src",
    [
        'let s = "a (* not a comment *) b"\nlet t = visible\n',
        'let s = @"a (* not a comment *) b"\nlet t = visible\n',
        'let s = """a (* not a comment *) b"""\nlet t = visible\n',
        'let s = "multi\nline (* open\nstill string"\nlet t = visible\n',
    ],
)
def test_delimiter_in_a_string_is_not_a_comment(src):
    code, comment = _streams(src)
    assert "visible" in code
    assert "(*" in code
    assert "(*" not in comment


def test_verbatim_string_backslash_is_literal():
    code, _ = _streams('let p = @"C:\\"\n(* c *)\nlet t = visible\n')
    assert "visible" in code
    assert " c " not in code


def test_char_literal_paren_is_not_an_opener():
    code, _ = _streams("let c = '('\nlet d = '*'\nlet t = visible\n")
    assert "visible" in code


def test_multiplication_operator_is_code():
    code, _ = _streams("let times = (*)\nlet t = visible\n")
    assert "(*)" in code
    assert "visible" in code


def test_type_variable_apostrophe_is_not_a_char_literal():
    code, comment = _streams("let id (x: 'a) : 'a = x (* hidden *)\nlet t = visible\n")
    assert "hidden" not in code
    assert "visible" in code


def test_unterminated_comment_does_not_crash():
    code, _ = _streams("let a = 1\n(* never closed\nlet b = 2\n")
    assert "let a" in code


def test_positional_stream_keeps_block_comment_text_in_place():
    src = "let a = 1 (* note *)\nlet b = 2\n"
    pos = _PRISM.split_positional_comment_stream(src, "fsharp")
    lines = pos.split("\n") if isinstance(pos, str) else list(pos)
    assert "note" in lines[0]
    assert "let b" not in "".join(lines[1:])


def test_redos_poison_is_bounded():
    poison = "(* " * 3000 + "x" * 2000 + '\n"' * 500 + "'" * 2000
    assert_cpu_below(lambda: _PRISM.split_streams(poison, "fsharp"), 2.0, what="recursive_block_fsharp")
