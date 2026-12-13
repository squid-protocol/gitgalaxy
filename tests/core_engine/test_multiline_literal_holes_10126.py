"""Calls in the holes of a literal prism blanks whole (#10126): groovy `\"\"\"..${..}..\"\"\"`, PowerShell `@\"..$(..)..\"@`."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core import template_holes
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

keep = template_holes.blank_keeping_multiline_holes
HOOKS = {"groovy": "_strip_groovy_triple_quoted_strings", "powershell": "_strip_powershell_herestrings"}


def _strip(lang, text):
    return getattr(Prism, HOOKS[lang])(Prism.__new__(Prism), text)[0]


def _units(lang, code):
    """name -> (start_line, calls) after the prism hook, as a scan reads the file."""
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(_strip(lang, code), "")
    return {fn["name"]: (fn["start_line"], set(fn["calls_out_to"])) for fn in parsed["functions"]}


def _groovy(body):
    return f'def main(g) {{\n  sh """\n{body}\n  """\n}}\ndef after() {{\n  tail()\n}}\n'


@pytest.mark.parametrize(
    ("body", "calls"),
    [
        ("echo ${run()}", {"run"}),
        ("echo ${g.hello()} ${run()}", {"hello", "run"}),
        ("echo ${\n  run(1,\n      other())\n}", {"run", "other"}),
        ("echo ${g.list().collect({ it.name() })}", {"list", "collect", "name"}),
        ('echo ${run("}")} ${other()}', {"run", "other"}),
        ('echo ${run("a ${other()}")}', {"run", "other"}),
        ("echo \\\\${run()}", {"run"}),  # an escaped backslash, then a hole
        ("echo \\${no()} $g.name()", set()),  # an escaped hole; `$a.b` is a property and `()` is text
        ("echo no() $ (no2()) $$ {no3()}", set()),
        ("echo ${unclosed(", set()),
    ],
)
def test_groovy_gstring_holes(body, calls):
    code = _groovy(body)
    units = _units("groovy", code)
    assert units["main"][1] - {"sh"} == calls
    assert units["after"] == (code.split("\n").index("def after() {") + 1, {"tail"})


def test_groovy_literal_text_declares_nothing_and_single_quotes_never_interpolate():
    code = 'def main() {\n  a = """\nclass Fake {\n  def ghost() { no() }\n}\n"""\n  b = \'\'\'${no2()}\'\'\'\n}\n'
    assert _units("groovy", code) == {"main": (1, set())}


def test_groovy_hole_after_a_bare_word_is_not_a_declaration():
    code = 'def main() {\n  buildFile """\n    ${svc()}\n  """\n  run { }\n}\n'
    assert _units("groovy", code) == {"main": (1, {"svc"})}


def _powershell(body):
    return f'function Invoke-Main {{\n  $s = @"\n{body}\n"@\n}}\nfunction Invoke-After {{\n  Get-Tail\n}}\n'


@pytest.mark.parametrize(
    ("body", "calls"),
    [
        ("x $(Get-One) y", {"Get-One"}),
        ("x $(Get-One) y $(Get-Two)", {"Get-One", "Get-Two"}),
        ('x $(Get-One (Get-Two ")") \')\') y', {"Get-One", "Get-Two"}),
        ("x $(\n  # a ) in a comment\n  Get-One\n) y", {"Get-One"}),
        ("x `$(Get-No) y", set()),
        ("Get-No $name\nfunction Get-Ghost { }", set()),
        ("x $(Get-No", set()),
    ],
)
def test_powershell_here_string_subexpressions(body, calls):
    code = _powershell(body)
    units = _units("powershell", code)
    assert set(units) == {"Invoke-Main", "Invoke-After"}
    assert units["Invoke-Main"][1] == calls
    assert units["Invoke-After"] == (code.split("\n").index("function Invoke-After {") + 1, {"Get-Tail"})


def test_powershell_literal_here_string_never_interpolates():
    code = "function Invoke-Main {\n  $s = @'\n$(Get-No)\n'@\n}\n"
    assert _units("powershell", code) == {"Invoke-Main": (1, set())}


@pytest.mark.parametrize(
    ("lang", "literal"),
    [("groovy", '"""a\n${f(\n1)} b\\\n${g()}\n"""'), ("powershell", '@"\na $(f\n) `\n$(g)\n"@')],
)
def test_the_blank_is_index_aligned(lang, literal):
    out = keep(literal, lang)
    assert len(out) == len(literal)
    assert [i for i, c in enumerate(out) if c == "\n"] == [i for i, c in enumerate(literal) if c == "\n"]


@pytest.mark.parametrize(("lang", "piece"), [("groovy", "${a('x')} ${ "), ("powershell", "$(a 'x') $( ")])
def test_blank_is_linear(lang, piece):
    assert_scales_linearly(lambda n: keep(piece * n, lang), 2_000, 16_000)
