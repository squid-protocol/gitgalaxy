# ruff: noqa: S101
"""Two graph-tool regexes that backtracked exponentially (CodeQL py/redos, #12074): each stays fast on its worst input and
still reads the declarations it is for."""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE)]

import graph_shape_miner as gsm  # noqa: E402
import import_graph_accuracy as iga  # noqa: E402
from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402

# 22 repeats took the old patterns over half a second, and each further repeat doubled it
SLOW = {
    "zscript": (gsm._ZS_DECLARATION, ";_<" + ">\t_<" * 2000 + "!"),
    "groovy": (iga._GV_DECL, "@" + "$a\t@" * 2000 + "!"),
}


@pytest.mark.parametrize("name", SLOW)
def test_the_worst_input_is_not_exponential(name):
    pattern, text = SLOW[name]
    assert_cpu_below(lambda: pattern.search(text), REDOS_LIMIT_S)


@pytest.mark.parametrize(
    "text", ["void ", "override int ", "Array<int> ", "Map<int, Array<int> > ", "{ private(1) int a, "]
)
def test_a_zscript_type_before_a_name_is_still_a_declaration(text):
    assert gsm._ZS_DECLARATION.search(text)


@pytest.mark.parametrize("text", ["return ", "x = ", "a + b "])
def test_a_zscript_expression_is_still_not_a_declaration(text):
    assert not gsm._ZS_DECLARATION.search(text)


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("@Foo class A {", "A"),
        ("@Foo(x = 1)class A {", "A"),
        ("@Foo@Bar(1) final class A {", "A"),
        ("@interface A {", "A"),
        ("  public static enum A {", "A"),
    ],
)
def test_a_groovy_declaration_behind_annotations_is_still_read(text, name):
    assert [m.group(1) for m in iga._GV_DECL.finditer(text)] == [name]


def test_a_keyword_glued_to_an_annotation_name_declares_nothing():
    assert not iga._GV_DECL.search("@Myclass A")
