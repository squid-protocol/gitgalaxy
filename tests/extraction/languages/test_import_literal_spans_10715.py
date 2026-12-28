"""#10715: `import_skip_literal_spans` and `import_capture_blank` read an unclosed quote once."""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _timing import REDOS_LIMIT_S, assert_cpu_below, assert_scales_linearly  # type: ignore


def _tokens(lang: str, code: str) -> set[str]:
    definition = LANGUAGE_DEFINITIONS[lang]
    return extract_raw_imports(definition["rules"]["_dependency_capture"], code, definition)


@pytest.mark.parametrize("unit", ['\\"', "\\'", '"\\', "'\\"])
@pytest.mark.parametrize("lang", ["scala", "perl", "lua", "haskell", "rust"])
def test_import_literal_spans_are_linear_on_unclosed_quotes(lang, unit):
    spans = re.compile(LANGUAGE_DEFINITIONS[lang]["import_skip_literal_spans"])
    assert_scales_linearly(lambda n: list(spans.finditer(unit * n)), 20_000, 80_000)


@pytest.mark.parametrize(
    "lang, code, expected",
    [
        ("scala", 'val a = "oops; import a.b.C\n', "a.b.C"),
        ("perl", "eval ' use A::B qw();\n  A::B::run();\n';\n", "A::B"),
        ("perl", 'my $a = "oops; require A::B;\n', "A::B"),
        ("lua", "local a = \"oops; local b = require('a.b')\n", "a.b"),
        ("haskell", 'a = "oops\nimport A.B\n', "A.B"),
        ("rust", 'const A: &str = "oops;\nuse a::b;\n', "a::b"),
    ],
)
def test_an_unclosed_quote_hides_no_import(lang, code, expected):
    assert expected in _tokens(lang, code)


@pytest.mark.parametrize(
    "lang, code, hidden",
    [
        ("scala", 'val a = "; import no.Line"\n', "no.Line"),
        ("perl", "my $a = 'x; use No::Line;';\n", "No::Line"),
        ("haskell", 'a = "x \\\n   \\; import No.Gap"\n', "No.Gap"),
        ("rust", 'const A: &str = "a\nuse no::multiline;\n";\n', "no::multiline"),
    ],
)
def test_an_import_inside_a_closed_string_is_still_text(lang, code, hidden):
    assert hidden not in _tokens(lang, code)


@pytest.mark.parametrize("unit", ['\\"', '"\\', '\\"\n'])
@pytest.mark.parametrize("lang", ["elixir", "erlang", "nim", "julia", "r"])
def test_import_capture_blank_is_linear_on_unclosed_quotes(lang, unit):
    blank = re.compile(LANGUAGE_DEFINITIONS[lang]["import_capture_blank"])
    assert_scales_linearly(lambda n: blank.sub("", unit * n), 20_000, 80_000)


def test_r_import_capture_blank_is_linear_on_unclosed_single_quotes():
    blank = re.compile(LANGUAGE_DEFINITIONS["r"]["import_capture_blank"])
    assert_scales_linearly(lambda n: blank.sub("", "\\'" * n), 20_000, 80_000)


@pytest.mark.parametrize("unit", ['\\"', '"\\', '\\"\n', "\\'", "'\\", "\\`"])
@pytest.mark.parametrize("lang", ["go", "hcl"])
def test_capped_import_capture_blank_reads_unclosed_quotes_once(lang, unit):
    # The string alternatives are length-capped, so a re-scan per quote is linear too, only ~1000x slower: a
    # ratio cannot see it. 400k characters take ~0.02 s of CPU, and 5 s (Go) or 10 s (HCL) when re-scanned.
    blank = re.compile(LANGUAGE_DEFINITIONS[lang]["import_capture_blank"])
    text = unit * (400_000 // len(unit))
    assert_cpu_below(lambda: blank.sub("", text), REDOS_LIMIT_S)


@pytest.mark.parametrize(
    "lang, code, expected",
    [
        ("go", '// say \\"\nimport "a/b"\n', "a/b"),
        ("hcl", '# say \\"\nmodule "m" {\n  source = "./mod"\n}\n', "./mod"),
        ("hcl", 'a = "oops\nmodule "m" {\n  source = "./mod"\n}\n', "./mod"),
        ("elixir", 'a = ?"\nimport A.B\n', "A.B"),
        ("erlang", 'f() -> $".\n-import(a, [b/0]).\n', "a"),
        ("nim", 'let a = "oops\nimport b\n', "b"),
        ("julia", 'a = "oops\nusing A\n', "A"),
        ("r", 'a <- "oops\nlibrary(dplyr)\n', "dplyr"),
        ("r", "a <- 'oops\nlibrary(dplyr)\n", "dplyr"),
    ],
)
def test_an_unclosed_quote_blanks_nothing(lang, code, expected):
    assert expected in _tokens(lang, code)


@pytest.mark.parametrize(
    "lang, code, hidden",
    [
        ("elixir", 'a = "\nimport No.Text\n"\n', "No.Text"),
        ("erlang", 'f() -> "\n-include("no.hrl").\n".\n', "no.hrl"),
        ("nim", 'let a = """\nimport no\n"""\n', "no"),
        ("julia", 'a = "\nusing No\n"\n', "No"),
        ("r", 'a <- "\nlibrary(no)\n"\n', "no"),
        ("go", 'var a = "\\""\nvar b = `\nimport "no/text"\n`\n', "no/text"),
        ("hcl", 'a = "\\""\nb = <<EOT\nmodule "m" {\n  source = "./no"\n}\nEOT\n', "./no"),
    ],
)
def test_an_import_inside_a_multiline_literal_is_still_text(lang, code, hidden):
    assert hidden not in _tokens(lang, code)


@pytest.mark.parametrize(
    "lang, code, hidden",
    [
        ("nim", 'let a = "oops #[\nimport no\n]#\n', "no"),
        ("julia", 'a = "oops #=\nusing No\n=#\n', "No"),
    ],
)
def test_a_block_after_an_unclosed_quote_is_still_text(lang, code, hidden):
    assert hidden not in _tokens(lang, code)


@pytest.mark.parametrize(
    "lang, code, expected",
    [
        ("elixir", 'a = ?\\"\nimport A.B\nb = "x"\n', "A.B"),
        ("erlang", 'f() -> $\\".\n-import(a, [b/0]).\ng() -> "x".\n', "a"),
    ],
)
def test_an_escaped_quote_character_opens_no_string(lang, code, expected):
    assert expected in _tokens(lang, code)
