"""#10128: a perl `#` that is code (`$#a`, `m,a#b,`) must not cut the line as a comment.

The cut dropped the rest of the line, a `{` included, so the sub ended early and its later calls were lost.
"""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import _PERL_HASH_CODE_PATTERN, Prism
from gitgalaxy.galaxyscope import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

CODE_HASHES = [
    "if ($i < $#a) { g(); }",
    "for (0 .. $#{$x}) { g(); }",
    "my $n = $#$r; g();",
    "f($#_, $#::z, $#+, $#-); g();",
    "my $r = \\$#a; g();",
    "$x =~ m,a #b,; g();",
    "$x !~ qr,#,; g();",
    "$x = $y =~ m ,a #,; g();",
    "$x =~ s,a #,b,; g();",
    "$x =~ tr,#,x,; g();",
]

# Forms that already survived the strip; pinned so the shared shield keeps them whole.
OTHER_HASHES = [
    "$x =~ m#a#; g();",
    "$x =~ s#a#b#g; g();",
    "my $y = q#z#; g();",
    "@w = qw#a b#; g();",
    "$x =~ m!a #b!; g();",
    "$x =~ s|a #|b|; g();",
    "$x = qq[a #b]; g();",
    "$x =~ s{a}{ #b}; g();",
    "split /#/, $x; g();",
]

REAL_COMMENTS = [
    ("g(); # real $#x", "# real $#x"),
    ("$$ #c", "#c"),
    ("$$#c", "#c"),
    ("print \\$# c", "# c"),
    ("$h{s}#c", "#c"),
    ("$o->m#c", "#c"),
    ("(s => 1) # c", "# c"),
    ("g(); # x =~ m,a#b,", "# x =~ m,a#b,"),
]


@pytest.fixture(scope="module")
def prism():
    return Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


@pytest.mark.parametrize("line", CODE_HASHES + OTHER_HASHES)
def test_a_hash_that_is_code_stays_in_the_code_stream(prism, line):
    source = line + "\n# note\nh();\n"
    streams = prism.split_streams(source, "perl")
    assert streams["code_stream"].split("\n")[0] == line
    assert "g();" not in streams["comment_stream"]
    positional = prism.split_positional_comment_stream(source, "perl").split("\n")
    assert positional[:2] == ["", "# note"]
    assert len(positional) == len(source.split("\n"))


@pytest.mark.parametrize(("line", "comment"), REAL_COMMENTS)
def test_a_real_comment_is_still_stripped(prism, line, comment):
    streams = prism.split_streams(line + "\n", "perl")
    assert streams["code_stream"].rstrip() == line[: -len(comment)].rstrip()
    assert streams["comment_stream"].strip() == comment
    assert prism.split_positional_comment_stream(line + "\n", "perl").split("\n")[0].strip() == comment


def test_a_sub_with_a_last_index_keeps_its_later_calls(prism):
    source = (
        "sub first_unit {\n"
        "    my @a = @_;\n"
        "    if ($#a > 0) {\n"
        "        pop(@a);\n"
        "    }\n"
        "    for (my $i = 0; $i <= $#a; $i++) {\n"
        "        later_call($i);\n"
        "    }\n"
        "    last_call();\n"
        "}\n"
        "sub second_unit {\n"
        "    return 1;\n"
        "}\n"
    )
    code = prism.split_streams(source, "perl")["code_stream"]
    extractor = StructuralExtractor("perl", LANGUAGE_DEFINITIONS)
    segments = extractor._partition_segments(code, "perl")
    functions, _ = extractor._function_slice(segments, [{} for _ in segments], {}, None)
    first = next(f for f in functions if f["name"] == "first_unit")
    assert {"later_call", "last_call"} <= set(first["calls_out_to"])
    assert first["end_line"] == 10


@pytest.mark.parametrize(
    "payload",
    ["$#" * 50000, "=~ m," + "\\" * 50001, "=~ s," + "a" * 50000, "=~" + " " * 50000, "=~ s,," * 10000],
    ids=["hashes", "backslashes", "open-body", "spaces", "repeated-open"],
)
def test_the_shield_pattern_is_linear(payload):
    assert_cpu_below(lambda: _PERL_HASH_CODE_PATTERN.sub("", payload), 1.0, what="perl hash shield")
