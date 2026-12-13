"""
#10128 (Ruby call graph): a paren-less command call was read only where it opened its line, so `x = f y` and
`each { |p| f p }` lost `f`; and `$'`, `` $` `` or `?"` reached the detector's literal shield as a quote that paired
with a later one and blanked the code between.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(lang: str, body: str) -> set[str]:
    source = f"def main(a, y)\n  {body}\nend\n"
    result = StructuralExtractor(lang, {lang: LANGUAGE_DEFINITIONS[lang]}).splice(source, "")
    return {name for function in result["functions"] for name in function["calls_out_to"]}


_OPENERS = {
    "assignment": "x = helper y",
    "or_assignment": "x ||= helper y",
    "op_assignment": "x += helper y",
    "attribute_write": "a.size = helper y",
    "semicolon": "a; helper y",
    "brace_block": "list.each { helper y }",
    "brace_block_params": "list.each { |p| helper p }",
    "do_block_params": "list.each do |p| helper p end",
    "then": "if a then helper y end",
    "else": "if a then 1 else helper y end",
}
_ARGUMENTS = {
    "name": "x = helper y",
    "constant": "x = helper Gate",
    "number": "x = helper 1",
    "double_quoted": 'x = helper "s"',
    "single_quoted": "x = helper 's'",
    "instance_var": "x = helper @y",
    "global_var": "x = helper $y",
    "symbol": "x = helper :s",
    "bang_name": "x = helper! y",
}
_NOT_CALLS = {
    "modulo_in_block": "list.map { |helper| helper % 2 }",
    "index_with_space": "list.map { |helper| helper [0] }",
    "modifier_if": "x = helper if a",
    "word_operator": "x = helper or y",
    "branch_values": "x = if a then helper else y end",
    "comparison": "a == helper y",
    "uninitialized": "x = uninitialized helper",
    "words_array": "x = %w{helper y}",
    "spaced_words_array": "x = %w{ helper y }",
    "semicolon_literal": "x = %q; helper y;",
    "string": 'x = "a; helper y"',
    "comment": "x = 1 # = helper y",
    "heredoc": "x = <<~TEXT\n    = helper y\n  TEXT",
    "hash_literal": "x = { helper: y }",
    "ternary": "x = a ? helper : y",
}
# a quote that is no string opener, then a quote that would pair with it
_QUOTE_HOLDERS = {
    "gvar_single": "$'",
    "gvar_double": '$"',
    "gvar_backtick": "$`",
    "char_single": "?'",
    "char_double": '?"',
}


@pytest.mark.parametrize("lang", ["ruby", "crystal"])
@pytest.mark.parametrize("body", _OPENERS.values(), ids=_OPENERS.keys())
def test_a_command_call_inside_a_line_is_read(lang, body):
    assert "helper" in _calls(lang, body)


@pytest.mark.parametrize("lang", ["ruby", "crystal"])
@pytest.mark.parametrize("body", _ARGUMENTS.values(), ids=_ARGUMENTS.keys())
def test_each_argument_start_makes_a_command_call(lang, body):
    assert _calls(lang, body) & {"helper", "helper!"}


@pytest.mark.parametrize("body", _NOT_CALLS.values(), ids=_NOT_CALLS.keys())
def test_two_words_that_are_no_command_call(body):
    assert "helper" not in _calls("ruby", body)


@pytest.mark.parametrize("holder", _QUOTE_HOLDERS.values(), ids=_QUOTE_HOLDERS.keys())
def test_a_quote_name_does_not_blank_the_calls_after_it(holder):
    # the second quote is the one the shield used to pair with
    calls = _calls("ruby", f"render(a: [$1.to_sym], b: {holder}, c: y.include?({holder}))")
    assert {"render", "to_sym", "include?"} <= calls
