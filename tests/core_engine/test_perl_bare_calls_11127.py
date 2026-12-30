"""Perl calls written as a bare name, `sort NAME` or `new CLASS` (#11127). The edges are pinned by
CALL-PL-003/004/010/014 in the graph-shape catalog; this pins the reading itself."""

import pytest

from gitgalaxy.core.perl_calls import indirect_class, known_subs, unwritten_calls

SOURCE = "sub helper { }\nsub other;\n"


def calls(text):
    return [name for name, _ in unwritten_calls(text, known_subs(SOURCE, ""), None)]


@pytest.mark.parametrize(
    "text",
    [
        "helper;",
        "my $x = helper;",
        "helper || die;",
        "helper if $x;",
        "return helper }",
        "sub { helper }",
        "do { helper }",
        "if ($x) { helper }",
        "f(helper, 1);",
        "sort helper @list;",
    ],
)
def test_a_known_bare_name_is_a_call(text):
    assert calls(text) == ["helper"]


@pytest.mark.parametrize(
    "text",
    [
        "unknown;",
        "$helper;",
        "$x{helper};",
        "@h{helper};",
        "$r->{helper};",
        "(helper => 1);",
        "$object->helper;",
        "helper::sub_of_package();",
        "helper $x;",
        "helper(1);",
        "helper: while (1) { }",
        "goto helper;",
        "sort keys %h;",
    ],
)
def test_other_uses_of_the_word_are_not_read_here(text):
    assert calls(text) == []


def test_a_ternary_takes_both_names():
    assert calls("my $v = $y ? helper : other;") == ["helper", "other"]


def test_a_use_list_makes_a_name_known():
    known = known_subs("", "use Helper qw(assist :all $value);\n")
    assert known == {"assist": 0}


def test_a_name_declared_below_the_use_stays_a_bareword():
    known = known_subs("sub run {\n    helper;\n}\nsub helper { }\n", "")
    assert list(unwritten_calls("sub run {\n    helper;\n}", known, 1)) == []


def test_sort_keeps_the_comparator_package():
    assert list(unwritten_calls("sort My::Order::by_name @list;", {}, None)) == [("by_name", "My.Order")]


def test_indirect_object_names_the_class():
    assert indirect_class("new My::Helper;", 3) == "My.Helper"
    assert indirect_class("new($x);", 3) == ""
