"""#10128: a brace or quote inside a perl literal does not end (or extend) a sub.

Unit slicing counts braces on a shielded copy. Its quote pass is bounded and it lexed only some quote-like forms, so
a bare `/re/`, `m!..!` or a long `eval '...'` moved the end of the sub.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards.languages.perl import _perl_brace_pre_shield

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly  # type: ignore

LONG = "x = 1; " * 60  # past the bounded quote pass


def _units(body: str) -> list[tuple[str, int, list[str]]]:
    code = "sub unit {\n  if (1) {\n" + body + "\n  }\n  after();\n}\n\nsub following {\n  other();\n}\n"
    res = StructuralExtractor("perl", LANGUAGE_DEFINITIONS).splice(code, "")
    return [(f["name"], f["loc"], f["calls_out_to"]) for f in res["functions"]]


@pytest.mark.parametrize(
    "literal",
    [
        # quotes and braces inside regexes and quote-like operators
        r"""$x =~ m!^\s*["']?(.+?)["']?(?:;|$)!i;""",
        r"""$x =~ m@^(?:a/b);\s*"?}@;""",
        r"""$x =~ /["'}]+/;""",
        r"""$x =~ s{'}{\}}g;""",
        r"""$x =~ m#"}#;""",
        r"""$x =~ m[}"];""",
        r"""tr/}"//d;""",
        r"""$r = qr{^\s*([\}$chars"]*)\z};""",
        r"""$s = q(} ');""",
        # strings of any length holding braces or the other quote
        "eval ' " + LONG + '{ a(sub { b("}") }) } \';',
        "eval '\n" + LONG + '\n}\n\' or do { warn "x" };',
        'eval "\n' + LONG + '\n}\n";',
        "$s = '" + LONG * 12 + "}';",
        "$s = '# not a comment }';",
        # heredoc and POD bodies
        'print <<"END";\n} \' "\nEND',
        "print <<'END';\n}\nEND",
        "\n=pod\n\n} it's\n\n=cut\n",
    ],
)
def test_the_sub_ends_at_its_own_brace(literal):
    first, second = _units(literal)
    assert first[0] == "unit" and "after" in first[2]
    assert first[1] == literal.count("\n") + 6
    assert second[0] == "following" and second[2] == ["other"]


@pytest.mark.parametrize(
    "code",
    [
        r"$y = $a / 2; $z = { b => $c / 3 };",  # division, not a regex opening
        r"$y = $a // {};",  # defined-or
        r"""$y = $'; $z = { a => $" };""",  # punctuation variables
        r"$y = $#a; $z = { a => $#{$b} };",  # `$#` is not a comment
        r"$y = $h{s} + $h{y} + $h{q};",  # one-letter keys are not operators
        r"$y = \$x; $z = [ \$h{a}, { b => 1 } ];",
    ],
)
def test_code_that_looks_like_a_literal_keeps_its_braces(code):
    first, second = _units(code)
    assert (first[1], second[0]) == (6, "following")


def test_the_shield_keeps_length_and_lines():
    text = 'sub a {\n  $x = "{\n}"; $y = /}/;\n  print <<E;\n}\nE\n}\n'
    out = _perl_brace_pre_shield(text)
    assert len(out) == len(text)
    assert [len(line) for line in out.split("\n")] == [len(line) for line in text.split("\n")]
    assert (out.count("{"), out.count("}")) == (1, 1)


@pytest.mark.parametrize("unit", ['"', "'", "@{[", "${\\", '\\"', "/x", "<<E\n", "m{"])
def test_the_shield_is_linear(unit):
    assert_scales_linearly(lambda n: _perl_brace_pre_shield(unit * n), 20_000, 80_000)
