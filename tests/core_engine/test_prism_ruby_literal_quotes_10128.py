"""
#10128 (Ruby): prism's per-line quote reading does not know Ruby's regex, %-literals, `?'` or `$'`. A quote inside one
opened a false multi-line string, so a later `#` inside a real string was cut as a comment: the detector's literal
shield then desynced, a method ran past its `end`, calls were lost and false ones were read from string text.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.galaxyscope import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# one line each, holding a quote that is no string delimiter
_QUOTE_HOLDERS = {
    "regex_pair": """a = x.match(/^require ['"]formula['"]$/)""",
    "regex_double": 'a = /"/',
    "regex_apostrophe": "x =~ /it's/",
    "percent_r": 'a = %r{"}',
    "percent_w": "a = %w[it's]",
    "percent_q": 'a = %q{"}',
    "percent_bare": "a = %(it's)",
    "char_single": "a = ?'",
    "char_double": 'a = ?"',
    "gvar_single": "a = $'",
    "gvar_double": 'a = $"',
    "gvar_backtick": "a = $`",
    "symbol_single": "a = :'it\"s'",
    "symbol_double": 'a = :"it\'s"',
    "other_quote_in_string": """a = "it's" """,
}


def _split(source: str) -> tuple[str, str]:
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, "ruby")
    return streams["code_stream"], streams["comment_stream"]


@pytest.mark.parametrize("holder", _QUOTE_HOLDERS.values(), ids=_QUOTE_HOLDERS.keys())
def test_a_quote_inside_a_literal_does_not_open_a_string(holder):
    source = f"{holder}\nz 'u#frag'\nz \"v#frag\"\nrun # it's a note\n"
    code, comments = _split(source)
    assert "'u#frag'" in code
    assert '"v#frag"' in code
    assert "note" not in code
    assert "note" in comments


@pytest.mark.parametrize("holder", _QUOTE_HOLDERS.values(), ids=_QUOTE_HOLDERS.keys())
def test_a_comment_after_the_literal_is_still_a_comment(holder):
    code, comments = _split(f"{holder} # trailing\n")
    assert "trailing" not in code
    assert "trailing" in comments


@pytest.mark.parametrize(
    "source",
    [
        'a = "one\n#two\n"\nrun # note\n',
        "a = <<~EOS\n  #two it's\nEOS\nrun # note\n",
        'a = x =~ /\n  it\'s  # why\n/x\nb = "#two"\nrun # note\n',
        'a = /\'/; b = "one\n#two\n"\nrun # note\n',
    ],
    ids=["multiline_string", "heredoc", "multiline_x_regex", "regex_then_open_string"],
)
def test_multiline_literals_keep_their_hash(source):
    code, comments = _split(source)
    assert "#two" in code
    assert "note" not in code
    assert "note" in comments


def test_block_comment_with_a_quote_stays_a_comment():
    code, comments = _split('=begin\nit\'s "here\n=end\nz "v#frag"\n')
    assert "here" in comments
    assert "here" not in code
    assert '"v#frag"' in code


def test_two_methods_stay_two_units_and_string_text_calls_nothing():
    source = (
        "def first(x)\n"
        "  x.match(/^require ['\"]formula['\"]$/)\n"
        '  problem "use as#{x} (LibreSSL)"\n'
        "end\n"
        "\n"
        "def second(y)\n"
        '  report "#{y} as (BSD)"\n'
        "  finish(y)\n"
        "end\n"
    )
    code, _ = _split(source)
    functions = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    calls = {f["name"]: set(f["calls_out_to"]) for f in functions}
    assert set(calls) == {"first", "second"}
    assert "finish" in calls["second"]
    assert "finish" not in calls["first"]
    assert not {"as", "LibreSSL", "BSD"} & (calls["first"] | calls["second"])


@pytest.mark.parametrize("holder", _QUOTE_HOLDERS.values(), ids=_QUOTE_HOLDERS.keys())
def test_positional_comment_stream_reads_the_same_lines(holder):
    source = f'{holder}\nlog("i#" + helper(x))  # tail\n'
    positional = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_positional_comment_stream(source, "ruby")
    assert positional.split("\n")[1].strip() == "# tail"
