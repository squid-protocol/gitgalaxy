"""Ruby / Crystal literal text is not read as calls (#10123): heredoc bodies, `%literals`, regexes and strings that
span lines are blanked before the call scan, and each `#{...}` hole stays code."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core import template_holes
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

blank = template_holes.blank_literal_text

LANGS = ("ruby", "crystal")


def _calls(lang, body):
    code = f"def main\n{body}  after(1)\nend\n"
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {name for fn in parsed["functions"] for name in fn["calls_out_to"]}


# Each body spells `zz(` only as literal text, and `after(1)` follows it.
BOTH = {
    "heredoc_in_string_hole": '  x = "#{f(<<-SQL)}"\n    zz(1)\n  SQL\n',
    "heredoc_dash": "  x = <<-SQL\n    zz(1)\n  SQL\n",
    "heredoc_dash_single": "  x = <<-'SQL'\n    zz(1)\n  SQL\n",
    "heredoc_in_call": "  q(<<-'A', 1)\n  zz(1)\n  A\n",
    "two_heredocs": "  q(<<-A, <<-B)\n  one\n  A\n  zz(1)\n  B\n",
    "dq_multiline": '  x = "one\n  zz(1)\n  two"\n',
    "percent_paren": "  x = %(one (nested)\n  zz(1))\n",
    "percent_angle": "  x = %<one zz(1)>\n",
    "percent_w": "  x = %w[one\n  zz(1)\n  ]\n",
    "percent_i": "  x = %i(zz(1) b)\n",
    "percent_q": "  x = %q{one {n}\n  zz(1)}\n",
    "percent_big_q": "  x = %Q|zz(1)|\n",
    "percent_after_operator": "  io << %(zz(1))\n",
    "percent_command_argument": "  puts %w[zz(1)]\n",
    "regex": "  x = /zz(a|b)/i\n",
    "regex_argument": "  q(/[/]zz(1)/)\n",
    "backtick_multiline": "  x = `one\n  zz(1)\n  two`\n",
}
RUBY_ONLY = {
    "heredoc_tilde": "  x = <<~SQL\n    zz(1)\n    SQL\n",
    "heredoc_tilde_single": "  x = <<~'SQL'\n    zz(1)\n    SQL\n",
    "heredoc_tilde_double": '  x = <<~"SQL"\n    zz(1)\n    SQL\n',
    "heredoc_bare": "  x = <<SQL\nzz(1)\nSQL\n",
    "sq_multiline": "  x = 'one\n  zz(1)\n  two'\n",
    "percent_s": "  x = %s{zz(1)}\n",
}
CASES = [(lang, name) for lang in LANGS for name in BOTH] + [("ruby", name) for name in RUBY_ONLY]


@pytest.mark.parametrize(("lang", "name"), CASES)
def test_literal_text_is_not_a_call(lang, name):
    calls = _calls(lang, {**BOTH, **RUBY_ONLY}[name])
    assert "zz" not in calls
    assert "after" in calls


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "body",
    [
        "  x = <<-A\n    zz(1) #{hole(2)}\n  A\n",
        '  x = "one\n  zz(1) #{hole(2)}"\n',
        "  x = %(zz(1)\n  #{hole(2)})\n",
        "  x = %W[zz(1) #{hole(2)}]\n",
        "  x = /zz(1)#{hole(2)}/\n",
        '  x = "zz(1) #{hole(\n    2)}\n  "\n',
        '  x = <<-A\n    #{"zz(1)\n    #{hole(2)}"}\n  A\n',
    ],
)
def test_hole_calls_survive(lang, body):
    calls = _calls(lang, body)
    assert "zz" not in calls
    assert {"hole", "after"} <= calls


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "body",
    [
        "  x = <<-'A'\n    #{zz(1)}\n  A\n",
        "  x = %q(#{zz(1)})\n",
        "  x = %w[#{zz(1)}]\n",
        "  x = <<-A\n    \\#{zz(1)}\n  A\n",
    ],
)
def test_non_interpolating_forms_keep_no_hole(lang, body):
    calls = _calls(lang, body)
    assert "zz" not in calls
    assert "after" in calls


# Text that only looks like a literal opener: it comes back unchanged.
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "text",
    [
        "a <<B\n  zz(1)\n",  # no terminator line
        "class << self\n  zz(1)\nend\n",
        "x % (y)\nzz(1)\n",
        "a / b + zz(1) / 2\n",
        "def %(other)\n  zz(1)\nend\n",
        "x = [:+, :/, zz(1) / 2]\n",
        "x = %(open\nzz(1)\n",
        'x = "open\nzz(1)\n',
        "x = /open\nzz(1)\n",
        '# <<-A "\nzz(1)\n# A "\n',
    ],
)
def test_non_literals_are_left_alone(lang, text):
    assert blank(text, lang) == text


# `?"` is a character literal, not a string: only its quote is renamed (#10128), so the shield cannot pair it.
@pytest.mark.parametrize(("lang", "quote"), [("ruby", "_"), ("crystal", '"')])
def test_a_character_literal_quote_opens_no_string(lang, quote):
    text = 'x = ?"\nzz(1)\ny = ?"\n'
    assert blank(text, lang) == text.replace('"', quote)


@pytest.mark.parametrize("lang", LANGS)
def test_a_quote_inside_a_percent_literal_does_not_swallow_code(lang):
    # `%(..)` after `<<` holding a quote (crystal's stdlib formdata builder)
    assert {"zz", "after"} <= _calls(lang, '  io << %(; date=")\n  zz(io, "%a")\n')


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "text",
    [
        'x = y /"/ 2\nzz(io, "a")\n',  # a quote inside a `/` this walker reads as division
        'x = "left open by the comment strip\nzz(io)\ny = "a b"\n',
    ],
)
def test_a_quote_that_opens_a_later_string_closes_nothing(lang, text):
    assert blank(text, lang) == text


@pytest.mark.parametrize("lang", LANGS)
def test_a_string_after_a_refused_opener_is_still_read(lang):
    text = 'x = "open\ny = "a"\nz = "one\n  zz(1)\n  two" + "b"\n'
    assert "zz" not in blank(text, lang)


def test_crystal_has_no_bare_or_squiggly_heredoc():
    for text in ("a <<B\nzz(1)\nB\n", "a <<~B\nzz(1)\nB\n"):
        assert blank(text, "crystal") == text


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("name", sorted(BOTH))
def test_line_count_is_kept(lang, name):
    text = f"def main\n{BOTH[name]}end\n"
    assert blank(text, lang).count("\n") == text.count("\n")


def test_other_languages_are_returned_as_is():
    text = 'x = "one\nzz(1)"\n'
    assert blank(text, "kotlin") == text


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "chunk", ["%(#{ ", "(/\\ #{ ", "x = <<-A #{ \n", "(/a ", 'x = "#{ ', "q(<<-A)\n#{ ", "%[ %{ %< "]
)
def test_unclosed_openers_stay_linear(lang, chunk):
    assert_scales_linearly(lambda n: blank(chunk * n, lang), 2000, 8000, what=f"{lang} {chunk!r}")


@pytest.mark.parametrize("lang", LANGS)
def test_many_unterminated_heredoc_tags_stay_linear(lang):
    assert_scales_linearly(
        lambda n: blank("".join(f"x = <<-A{i}\n" for i in range(n)), lang), 2000, 8000, what=f"{lang} heredoc tags"
    )
