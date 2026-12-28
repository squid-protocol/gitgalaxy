"""#10715: `import_skip_literal_spans` reads an unclosed quote once (Scala, Perl, Lua, Haskell, Rust)."""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _timing import assert_scales_linearly  # type: ignore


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
        ("lua", 'local a = "oops; local b = require(\'a.b\')\n', "a.b"),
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
