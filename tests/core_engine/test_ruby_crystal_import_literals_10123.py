"""Ruby / Crystal literal text is not read as an import (#10123): a `require`, `load`, `autoload` or `include` spelled
in a string, heredoc, `%literal`, regex or command literal draws nothing, and every real load next to one is kept."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core import template_holes
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

LANGS = ("ruby", "crystal")


def _imports(lang, source):
    definition = LANGUAGE_DEFINITIONS[lang]
    return extract_raw_imports(definition["rules"]["_dependency_capture"], source, definition)


# each `{}` is the line of literal text that spells a load
BOTH = {
    "dq": 'x = "{}"\n',
    "dq_multiline": 'x = "one\n{}\ntwo"\n',
    "heredoc_dash": "x = <<-SQL\n  {}\n  SQL\n",
    "heredoc_dash_single": "x = <<-'SQL'\n  {}\n  SQL\n",
    "two_heredocs": "q(<<-A, <<-B)\none\nA\n{}\nB\n",
    "percent_paren": "x = %(one (nested)\n{})\n",
    "percent_angle": "x = %<{}>\n",
    "percent_w": "x = %w[one\n{}\n]\n",
    "percent_q": "x = %q{{one\n{}}}\n",
    "percent_big_q": "x = %Q|{}|\n",
    "percent_command_argument": "puts %[{}]\n",
    "regex": "x = /{}/\n",
    "backtick": "x = `{}`\n",
    "backtick_multiline": "x = `one\n{}\ntwo`\n",
    "regex_command_argument": "puts /{}/\n",
    "regex_command_argument_more": "x.split /{}/i, 2\n",
    "regex_command_argument_modifier": "match? /{}/ if y\n",
    "regex_command_argument_comment": "scan /{}/ # why\n",
    "regex_eq_command_argument": "puts /={}/\n",
    "regex_eq_command_argument_split": "x.split /={}/i, 2\n",
    "regex_eq_after_plus": "x = a + /={}/.source\n",
    "regex_eq_multiline_command": "puts /=a\n{}\n/\n",
    "regex_after_greater": "x = a > /{}/\n",
    "regex_after_plus": "x = a + /{}/.source\n",
    "regex_after_hash_rocket": "x = {{ a => /{}/ }}\n",
    "regex_after_then": "case a\nwhen 1 then /{}/\nend\n",
    "regex_after_else": "x = a ? b : c\nif a then b else /{}/ end\n",
    "regex_multiline": "x = /one\n{}\ntwo/x\n",
    "regex_multiline_open_line": "x = /\n  {}\n/x\n",
    "regex_multiline_argument": "foo(/a\n{}\n/)\n",
    "regex_multiline_in_array": "x = [1, /a\n{}\n/, 2]\n",
    "regex_multiline_command": "puts /a\n{}\n/\n",
    "regex_multiline_command_modifier": "match? /a\n{}\n/x if y\n",
    "regex_multiline_after_plus": "x = a + /a\n{}\n/.source\n",
    "regex_multiline_after_then": "case a\nwhen 1 then /a\n{}\n/\nend\n",
    "heredoc_in_string_hole": 'x = "#{{ f(<<-A) }}"\n  {}\n  A\n',
    "heredoc_in_string_hole_text": 'x = "a #{{ <<-A }} b"\n  {}\n  A\n',
    "regex_multiline_match": "s =~ /a\n{}\n/\n",
}
RUBY_ONLY = {
    "heredoc_tilde": "x = <<~SQL\n  {}\n  SQL\n",
    "heredoc_tilde_single": "x = <<~'SQL'\n  {}\n  SQL\n",
    "heredoc_bare": "x = <<SQL\n{}\nSQL\n",
    "sq": "x = '{}'\n",
    "sq_multiline": "x = 'one\n{}\ntwo'\n",
    "string_in_hole": "x = \"#{{ y('{}') }}\"\n",
    "end_marker": "__END__\n{}\n",
    "block_comment": "=begin\n{}\n=end\n",
}
# (the text inside the literal, the token it would draw)
LOADS = {
    "ruby": ['require "zz"', "require_relative 'zz'", 'load "zz.rb"', 'autoload :Zz, "zz"', "\n  include Zz\n"],
    "crystal": ['require "zz"', "\n  include Zz\n  extend Zz\n"],
}


def _spell(template, load):
    # a quote the surrounding literal would end at is swapped for the other one
    if template.startswith(('x = "#', "x = 'one")) or template == "x = '{}'\n":
        load = load.replace("'", '"')
    elif template.startswith('x = "'):
        load = load.replace('"', "'")
    elif (
        "/={}" in template
        or "/=a\n" in template
        or "/{}" in template
        or "/a\n" in template
        or "/one" in template
        or "/\n" in template
    ):
        load = load.replace(".rb", "")  # a `/` would close the regex
    return template.format(load)


CASES = [(lang, name) for lang in LANGS for name in BOTH] + [("ruby", name) for name in RUBY_ONLY]


@pytest.mark.parametrize(("lang", "name"), CASES)
def test_a_load_spelled_in_literal_text_is_no_import(lang, name):
    template = {**BOTH, **RUBY_ONLY}[name]
    for load in LOADS[lang]:
        if load.startswith("\n") and name in (
            "regex_command_argument",
            "regex_command_argument_more",
            "regex_command_argument_modifier",
            "regex_command_argument_comment",
            "regex_eq_command_argument",
            "regex_eq_command_argument_split",
            "regex_eq_after_plus",
            "regex_after_greater",
            "regex_after_plus",
            "regex_after_hash_rocket",
            "regex_after_then",
            "regex_after_else",
        ):
            continue  # a one-line template with a newline load: a `/` then a newline opens no regex here (sibling gap)
        source = _spell(template, load)
        assert _imports(lang, source) == set(), source
        if name != "end_marker":  # a real load after the literal is still read
            assert _imports(lang, source + 'require "real"\n') == {"real"}, source


REAL = [
    'x = "#{ a << b }"\nrequire "real"\n',
    'x = "#{ f(<<-A) }"\nrequire "real"\n',  # no terminator: nothing is blanked
    'x = "#{ f(<<-A) }"\n  text\n  A\nrequire "real"\n',
    'require "real"\n',
    'x = "require "\nrequire "real"\n',
    'x = <<-A\n  text\n  A\nrequire "real"\n',
    'c = ?"\nrequire "real"\n',
    'x = $\'\nrequire "real"\n',
    'a <<B\nrequire "real"\n',
    'x = a / b\nrequire "real"\ny = c / d\n',
    'x = "never closed\nrequire "real"\n',
    "# it's a comment\nrequire \"real\"\n# don't\n",
    'require "real" # require "zz"\n',
    'x = "__END__"\nrequire "real"\n',
    # division, and a `/` that closes nothing, are not regexes
    'x = a /b\nrequire "real"\ny = c /d\n',
    'x = @a /2\nrequire "real"\ny = 4 /2\n',
    'def /(o)\nend\nrequire "real"\ny = c / d\n',
    'x = [:+, :/]\nrequire "real"\ny = c / d\n',
    'x = (/never\nrequire "real"\n',
    'x = foo /2\nrequire "real"\ny = bar /3\n',
    'x = a + /b\nrequire "real"\ny = c /d\n',
    # `/=` is op-assign unless a regex really closes
    'x = 4\nx /= 2\nrequire "real"\ny = c / d\n',
    'x = 4\nx /=2\nrequire "real"\ny = c / d\n',
    'def /=(o)\nend\nrequire "real"\ny = c / d\n',
]
RUBY_REAL = [  # crystal reads a `require` only at the start of a line
    'x = 4\nx /=2; require "real"; y = c/d\n',
    'x = "a # b"; require "real"\n',
    'x = a /b; require "real"; y = "c/d"\n',
    'x = a /b; require "real"; y = "c/#{d}"\n',
    'x = a - /b; require "real"; y = "c/d"\n',
    'x = a /b\nrequire "real"\ny = "c/d"\n',
    'x = (a, / b\nrequire "real"\ny = "c/d"\n',
    'x = "require \'zz\'"; require "real"\n',
    'require_relative "real"\n',
    'Kernel.require "real"\n',
    'require("real")\n',
    'x = "#{require "real"}"\n',
    'x = <<~A\n  #{require "real"}\n  A\n',
    'x = <<~A\n__END__\nA\nrequire "real"\n',
]


@pytest.mark.parametrize(
    ("lang", "source"), [(lang, s) for lang in LANGS for s in REAL] + [("ruby", s) for s in RUBY_REAL]
)
def test_a_real_load_is_kept(lang, source):
    assert _imports(lang, source) == {"real"}


@pytest.mark.parametrize(
    ("source", "token"),
    [
        ('require File.join(__dir__, "real")\n', "./real"),
        ('require "#{__dir__}/real"\n', "./real"),
    ],
)
def test_a_path_that_is_a_literal_is_still_read(source, token):
    assert _imports("ruby", source) == {token}


def test_a_comment_draws_nothing():
    assert _imports("ruby", '# require "zz"\nx = 1 # include Zz\n') == set()


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("source", ["puts /zz(1) #{kept(2)}/\n", "x = /\n  zz(1) #{kept(2)}\n/x\n"])
def test_the_call_shield_blanks_the_regex_and_keeps_its_hole(lang, source):
    view = template_holes.blank_literal_text(source, lang)
    assert "zz" not in view and "kept(2)" in view
    assert view.count("\n") == source.count("\n")


def test_the_view_keeps_offsets_and_lines():
    source = "# one\nx = 'two' # three\n__END__\nfour\n"
    view, in_literal = template_holes.import_view(source, "ruby")
    assert len(view) == len(source)
    assert view.count("\n") == source.count("\n")
    assert "x = 'two'" in view and "three" not in view and "four" not in view
    assert in_literal(source.index("two"))
    assert not in_literal(source.index("x ="))


def test_the_recorder_does_not_change_the_shield():
    source = "".join(t.format("zz(1) #{a}") for t in {**BOTH, **RUBY_ONLY}.values())
    seen = []
    recorded = template_holes.blank_literal_text(source, "ruby", lambda *span: seen.append(span))
    plain = template_holes.blank_literal_text(source, "ruby")
    assert recorded == plain
    assert seen


@pytest.mark.parametrize(
    "unit",
    [
        'require "a"\nx = "require "\n',
        "x = <<-A\n require 'zz'\nA\n",
        "x = %q(require)\ny = <<-NEVER\n",
        "z = /require/\n",
        "x = /require\n",
        "x = /#{require\n",
        "x = /[require\n",
        "x = (/[ ,/[\n",
        "puts /require\n",
        "puts /=require\n",
        "puts /=a\n",
        "a > /require ",
    ],
)
def test_the_import_scan_is_linear(unit):
    assert_scales_linearly(lambda n: _imports("ruby", unit * n), 2000, 16000, what=repr(unit))
