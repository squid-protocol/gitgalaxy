"""#10128: a perl regex or quote-like body is not code for the `calls_out` scan.

The literal shield pairs `'` and `"` only, so one quote inside a regex flipped the pairing for the rest of the sub
(real calls blanked, string text read as calls), and a regex's own words were reported as callees.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards.languages.perl import _perl_calls_out_pre_shield

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly  # type: ignore


def _calls(body: str) -> set[str]:
    code = "sub unit {\n" + body + "\n}\n"
    res = StructuralExtractor("perl", LANGUAGE_DEFINITIONS).splice(code, "")
    return set(res["functions"][0]["calls_out_to"])


@pytest.mark.parametrize(
    "literal",
    [
        r"$x =~ m{^/opt(/local)?/?$};",
        r"$x =~ m!ab(c)!;",
        r"$x =~ m#ab(c)#;",
        r"$x =~ m[ab(c)];",
        r"$x =~ m<ab(c)>;",
        r"$x =~ m (ab(c));",
        r"$x =~ /^AB(\d*)-(x)/;",
        r"if (/^E(\d)/) { }",
        r"return 1 unless /^c(a|b)$/;",
        r"$r = qr/ab(c)/i;",
        r"@w = qw(foo bar(1));",
        r"$s = q{open(a {nested(b)} c)};",
        r"$s = qq|ab(c)|;",
        r"s{_([A-Z](?:x))_}{$1}g;",
        r"s {ab(c)} {de(f)}x;",
        r"s|ab(c)|de(f)|;",
        r"s'ab(c)'de(f)';",
        r"tr/a(b)/c(d)/;",
        r"y/a(b)/c(d)/;",
        "$s = `ab(c)`;",
        "$x =~ m/\n  ab(1)  # an x-mode comment's quote\n/x;",
    ],
)
def test_literal_body_is_not_a_call(literal):
    assert _calls(literal + "\nreal();") == {"real"}


@pytest.mark.parametrize(
    "opener",
    [
        r"""$a =~ /'/;""",
        r"""$a =~ tr/"//d;""",
        r"""$a =~ s/(["\t\\])/x/g;""",
        r"""$a =~ m{don't};""",
        "my $n = $#list;",
        "print STDERR $';",
        'local $" = ", ";',
        "my $s = <<'END';\n it's text(1)\nEND",
    ],
)
def test_quote_or_hash_does_not_flip_the_pairing_of_what_follows(opener):
    calls = _calls(opener + "\nreal();\nmy $t = 'inside(1)';\nlast_one();")
    assert {"real", "last_one"} <= calls
    assert not {"inside", "text"} & calls


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (r"s/(\w+)/ucfirst(lc($1))/ge;", {"ucfirst", "lc"}),
        (r"$s =~ s{(.)}{sprintf('%X', ord($1))}ge;", {"sprintf", "ord"}),
        ("$n = $total / count($x) / 2;", {"count"}),
        ("$n = $h{a} / scale(2) / 3;", {"scale"}),
        ("$v = $x // fallback(1); $y //= other(2);", {"fallback", "other"}),
        ("my %h = (s => one(), y => 2, q => 3); $h{y} = two($h{q});", {"one", "two"}),
        ("$o->m(1); $o->y(2); build(-s $file);", {"m", "y", "build"}),
        ("$out = qx(ls -l);", {"qx"}),
        ("@p = split /=/, $line; finish();", {"split", "finish"}),
        ("$x = $y << SHIFT;\nreal();", {"real"}),
    ],
)
def test_code_around_the_literals_is_kept(body, expected):
    assert expected <= _calls(body)


def test_the_pre_shield_keeps_length_and_line_breaks():
    text = "$a =~ m{\n x(1)\n}x;\n=head1 X\nit's\n=cut\nmy $s = <<~EOT . q(a);\n  b\n  EOT\n"
    out = _perl_calls_out_pre_shield(text)
    assert len(out) == len(text)
    assert [i for i, c in enumerate(out) if c == "\n"] == [i for i, c in enumerate(text) if c == "\n"]


@pytest.mark.parametrize("unit", ["m{", "m!", "s{a}", "/x ", "split /", "<<A\n", "q(", "\\/", "=a\n"])
def test_unclosed_and_repeated_openers_stay_linear(unit):
    assert_scales_linearly(lambda n: _perl_calls_out_pre_shield(unit * n), 20_000, 80_000)


# --- interpolation holes: `@{[ f() ]}` and `${\ f() }` are code inside a literal ---------------------------------


@pytest.mark.parametrize(
    "body",
    [
        r'warn "a(1) @{[$self->held]} b(2)";',
        r'warn "a(1) ${\ held()} b(2)";',
        r"$s = qq{a(1) @{[ held() ]} b(2)};",
        r"$s = qq(a(1) @{[ held() ]} b(2));",
        r'$s = qq"a(1) @{[ held() ]} b(2)";',
        r"$s = qx{a(1) @{[ held() ]} b(2)};",
        r"$s = `a(1) @{[ held() ]} b(2)`;",
        r"s/x/a(1) @{[ held() ]} b(2)/g;",
        r"$x =~ m{@{[ held() ]}b(2)};",
        "print <<EOT;\na(1) @{[ held() ]} b(2)\nEOT",
        'print <<~"EOT";\n  a(1) @{[ held() ]} b(2)\n  EOT',
        'warn "a(1)\n@{[ held() ]}\nb(2)";',
        r'warn "\\@{[ held() ]}";',  # an escaped backslash, then a real hole
    ],
)
def test_a_call_in_an_interpolation_hole_is_kept(body):
    calls = _calls(body + "\nreal();")
    assert {"held", "real"} <= calls
    assert not {"a", "b", "EOT"} & calls


def test_every_hole_of_a_string_is_read():
    body = 'warn "@{[ one({ k => two() }) ]}:@{[ $o->three ]}-${\\ four()}";'
    assert {"one", "two", "three", "four"} <= _calls(body)


@pytest.mark.parametrize(
    "body",
    [
        r"$s = '@{[ held() ]}';",
        r"$s = q{@{[ held() ]}};",
        r"@s = qw(@{[ held() ]});",
        r"tr'@{[ held() ]}'x';",
        r"$x =~ m'@{[ held() ]}';",
        "print <<'EOT';\n@{[ held() ]}\nEOT",
        r'warn "\@{[ held() ]}";',
        r'warn "\${\ held() }";',
        r'warn "@{[ held() ";',  # no closer: nothing is a hole
        r'# warn "@{[ held() ]}";',
    ],
)
def test_a_literal_that_does_not_interpolate_stays_text(body):
    assert "held" not in _calls(body + "\nreal();")


# --- paren-less calls after a modifier, with a nested block, or on a qualified method -----------------------------


@pytest.mark.parametrize("word", ["if", "unless", "while", "until"])
def test_a_paren_less_call_after_a_statement_modifier_is_read(word):
    assert "blessed" in _calls(f"return 1 {word} blessed $x;")


def test_a_paren_less_call_in_an_elsif_condition_is_read():
    assert "blessed" in _calls("if ($a) { } elsif blessed $x { }")


def test_a_block_argument_may_hold_hash_subscripts():
    assert "first" in _calls("my $k = first { $seen{$_} } @list;")


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("$x->UNIVERSAL::can('m');", {"can"}),
        ("$self->SUPER::new(%args);", {"new"}),
        ("$self->Foo::Bar::build;", {"build"}),
    ],
)
def test_a_qualified_method_records_its_last_segment(body, expected):
    assert _calls(body) == expected


@pytest.mark.parametrize(
    "body",
    ["return 1 if $x;", "return 1 if DEBUG;", "$x = 1 unless $y{if} || $z;", "$n++ while $n < MAX;"],
)
def test_a_condition_with_no_argument_after_the_word_is_no_call(body):
    assert _calls(body) == set()


@pytest.mark.parametrize("unit", ["if ", "first { $a{ ", "{ x{} ", "->A::", "unless f {{} "])
def test_the_calls_rule_stays_linear(unit):
    rule = LANGUAGE_DEFINITIONS["perl"]["rules"]["calls_out"]
    assert_scales_linearly(lambda n: rule.findall(unit * n), 5_000, 20_000)
