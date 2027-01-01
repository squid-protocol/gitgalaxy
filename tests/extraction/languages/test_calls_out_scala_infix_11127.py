"""#11127 (#10714): a Scala named infix call (`this plus 1`, `xs map f`) is a call of that name, with the left operand
as its receiver. A pattern, a type, a declaration, a postfix position and XML text are not infix calls."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import scala_infix_calls


def _names(text):
    return [hit.group(1) for hit in scala_infix_calls(text)]


@pytest.mark.parametrize(
    "text,calls",
    [
        ("this plus 1", ["plus"]),
        ("a plus b", ["plus"]),
        ("a f b g c", ["f", "g"]),
        ('xs(0) plus ""', ["plus"]),
        ("foo(x) plus 1", ["plus"]),
        ("_ plus 1", ["plus"]),
        ("x :: xs map f", ["map"]),
        ("case Some(x) if x has y =>", ["has"]),
        ("x shouldBe new Foo", ["shouldBe"]),
        ("if (x) a f b", ["f"]),
        ("while (go(x)) a f b", ["f"]),
        ("for (y <- ys) acc add y", ["add"]),
        ("for { y <- ys } acc add y", ["add"]),
        ("if (x) (a) f b", ["f"]),
        ("gif(x) plus 1", ["plus"]),
    ],
)
def test_named_infix_is_a_call(text, calls):
    assert _names(text) == calls


@pytest.mark.parametrize(
    "text",
    [
        "a ++ b",
        "a f",
        "a plus\n  b",
        "case x Cons y =>",
        "def f: A Or B = ???",
        "class A extends B with C",
        "final case class Foo(a: Int)",
        "open class Foo",
        "end Foo",
        "import a.b as c",
        "extension (x: Int) def y = 1",
        "<p>some text here</p>",
    ],
)
def test_not_an_infix_call(text):
    assert _names(text) == []


def test_a_unit_records_the_infix_name_and_the_block_argument():
    # `xs.should(have { 1 })`: both are calls (moved from the #3641 block-argument file, which predates infix calls)
    source = "object O {\n  def f(xs: Any) = {\n    xs should have { 1 }\n  }\n}\n"
    out = StructuralExtractor("scala", LANGUAGE_DEFINITIONS).splice(source, "")
    unit = next(f for f in out["functions"] if f["name"] == "f")
    assert sorted(unit["calls_out_to"]) == ["have", "should"]


@pytest.mark.parametrize(
    "line,receivers",
    [
        ("a plus b times c", {"plus": ["a"], "times": ["<expr>"]}),
        ("a plus x.y times c", {"plus": ["a"], "times": ["<expr>"]}),
        ("a plus b; c times d", {"plus": ["a"], "times": ["c"]}),
    ],
)
def test_a_chained_call_is_on_the_result_not_on_the_operand(line, receivers):
    source = "object O {\n  def f(a: A, c: C) = {\n    " + line + "\n  }\n}\n"
    out = StructuralExtractor("scala", LANGUAGE_DEFINITIONS).splice(source, "")
    unit = next(f for f in out["functions"] if f["name"] == "f")
    assert unit["calls_out_qualifiers"] == receivers


def test_long_chain_scales_linearly():
    assert_scales_linearly(lambda n: scala_infix_calls("a f b\n" * n), 4000, 16000)
