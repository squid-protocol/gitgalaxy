"""
#3641 (calls_out contract C3, docs/calls_out_rule_contract.md): a Scala method whose argument is a block needs no
parentheses. `xs.foreach { .. }`, `x.map[T] { case .. }` never reached `calls_out_to`; nor did the receiver-less
form, `synchronized { .. }`, `intercept[E] { .. }`, nor Scala 3's colon argument, `xs.map: x =>` (#10126).

The `{` may sit on the next line, and the receiver's `.` may end the line above the member (#10126).

A name before `{` also ends a TYPE or a declaration (`extends a.B {`, `object A {`), which is not a call.

Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS_DIR = Path(__file__).resolve().parents[2]
for _dir in (str(_TESTS_DIR), str(_TESTS_DIR / "extraction")):
    if _dir not in sys.path:
        sys.path.insert(0, _dir)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore
from _timing import assert_scales_linearly  # noqa: E402 # type: ignore

_RULES = LANGUAGE_DEFINITIONS["scala"]["rules"]


def _unit(body: str) -> dict:
    code = f"object O {{\n  def run(xs: List[Int]): Unit = {{\n    {body}\n  }}\n}}\n"
    functions = StructuralExtractor("scala", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in functions}["run"]


@pytest.mark.parametrize(
    "body, callees",
    [
        ("xs.foreach { x => x }", {"foreach"}),
        ("xs.foreach{ x => x }", {"foreach"}),
        ("xs.foreach { case (a, b) => a }", {"foreach"}),
        ("xs.map[String, List[String]] { x => x }", {"map"}),
        ("xs.filter { x => x }.flatMap { x => x }", {"filter", "flatMap"}),
        ("xs.sliding(2).foreach {\n      x => x\n    }", {"sliding", "foreach"}),
        ("xs\n      .collect { case x => x }", {"collect"}),
        ("val y = if (xs.isEmpty) 0 else cache.getOrElse { 1 }", {"getOrElse"}),
        ("elem +: xs.map { x => x }", {"map"}),  # `+:` is an operator, not a type ascription
        ("new Base(xs.map { x => x })", {"Base", "map"}),
        ("class Local extends Base(xs.map { x => x })", {"map"}),  # a parent's argument, still a call
    ],
)
def test_block_argument_calls_are_recorded(body, callees):
    assert callees <= set(_unit(body)["calls_out_to"])


def test_block_argument_call_keeps_its_qualifier():
    assert _unit("handler.partitions.foreach { p => p }")["calls_out_qualifiers"]["foreach"] == ["handler.partitions"]


@pytest.mark.parametrize(
    "body, absent",
    [
        ("package kafka.server {\n    }", "server"),
        ("class A extends pkg.Base {\n    }", "Base"),
        ("object A extends pkg.Base[Int] {\n    }", "Base"),
        ("class A extends Root with pkg.Mixin {\n    }", "Mixin"),
        ("class A extends Root(1), pkg.Mixin {\n    }", "Mixin"),
        ("class A derives pkg.Show {\n    }", "Show"),
        ("def f(): pkg.Shape {\n    }", "Shape"),
        ("val r = xs.head.match { case x => x }", "match"),
        ("import scala.util.{Failure, Success}", "util"),
        ("val t = xs.size\n\n    { t }", "size"),  # a blank line ends the statement: its own block
        ("if (ok) { 1 } else { 2 }", "else"),
        ("class Box[T] {\n    }", "Box"),
        ("class A extends B with C {\n    }", "C"),
        ("class A(x: Int) extends B(x) with C {\n    }", "C"),
        ("case class A(x: Int) extends B {\n    }", "B"),
        ("sealed trait A extends B {\n    }", "B"),
        ("val o = new A with B {\n    }", "B"),
        ("type T = A with B { def x: Int }", "B"),
        ("given Show[Int] with {\n    }", "with"),
        ("private object Local {\n    }", "Local"),
        ("inline given Local {\n    }", "Local"),
        ("opaque type T = Int\n    object X {\n    }", "X"),
        ("// xs.foreach { x => x }", "foreach"),
        ('val s = "xs.foreach { x }"', "foreach"),
    ],
)
def test_types_keywords_and_text_are_not_calls(body, absent):
    assert absent not in _unit(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body, callees",
    [
        ("synchronized { xs }", {"synchronized"}),
        ("synchronized{ xs }", {"synchronized"}),
        ("intercept[IllegalArgumentException] { xs }", {"intercept"}),
        ("assertThrows[java.lang.Error] { xs }", {"assertThrows"}),
        ("val ex = intercept[Error] {\n      xs\n    }", {"intercept"}),
        ("val n: Int = synchronized { 1 }", {"synchronized"}),
        ("before { xs }", {"before"}),
        ("val f = Future { 1 }", {"Future"}),
        ("{ synchronized { 1 } }", {"synchronized"}),
        ("xs.foreach { x => synchronized { x } }", {"foreach", "synchronized"}),
        ("for (x <- xs) synchronized { x }", {"synchronized"}),
        ("if (xs.isEmpty) synchronized { 1 }", {"synchronized"}),
        ("if (xs.isEmpty)\n      synchronized { 1 }", {"synchronized"}),
        ("if (xs.isEmpty) 1 else synchronized { 2 }", {"synchronized"}),
        ("try intercept[Error] { 1 } finally cleanup { 2 }", {"intercept", "cleanup"}),
        ("register(first, synchronized { 1 }); locked { 2 }", {"locked"}),
        ("wrap(synchronized { 1 })", {"wrap", "synchronized"}),
        ("val a = 1\n    synchronized { a }", {"synchronized"}),
        ("xs.foreach { x =>\n      x\n    }\n    synchronized { 1 }", {"synchronized"}),
        ("val s = xs\n      .mkString\n    synchronized { s }", {"synchronized"}),
        ('val s = "a"\n\n    // note\n    synchronized { s }', {"synchronized"}),
        ("object Inner:\n      before { 1 }", {"before"}),
        ("new Base { }", {"Base"}),
        ("new Base[Int] { }", {"Base"}),
    ],
)
def test_bare_block_argument_calls_are_recorded(body, callees):
    assert callees <= set(_unit(body)["calls_out_to"])


def test_bare_block_argument_call_has_no_qualifier():
    assert _unit("intercept[Error] { 1 }")["calls_out_qualifiers"]["intercept"] == [""]


@pytest.mark.parametrize(
    "body, callees",
    [
        ("xs map { x => x }", {"map"}),
        ("xs map{ x => x }", {"map"}),
        ("lock synchronized { 1 }", {"synchronized"}),
        ("xs filter { x => x } map { x => x }", {"filter", "map"}),
        ("foo(1) map { x => x }", {"map"}),
        ("xs.toList map { x => x }", {"map"}),
        ("xs(0) flatMap { x => x }", {"flatMap"}),
        ("val ys = arr[Int] map { x => x }", {"map"}),
        ("val y = xs map[Int] { x => x }", {"map"}),
        ('"a list" in { 1 }', {"in"}),
        ('s"a ${xs}" should { 1 }', {"should"}),
        ("1 to { 3 }", {"to"}),
        ("val y = if (xs.isEmpty) a map { x => x } else b", {"map"}),
        ("xs foreach { x => x map { y => y } }", {"foreach", "map"}),
        ("val ys = for (x <- xs) yield x map { y => y }", {"map"}),
    ],
)
def test_infix_block_argument_calls_are_recorded(body, callees):
    assert callees <= set(_unit(body)["calls_out_to"])


def test_infix_call_has_no_qualifier():
    assert _unit("xs map { x => x }")["calls_out_qualifiers"]["map"] == [""]


@pytest.mark.parametrize(
    "body, absent",
    [
        ("class Local {\n    }", "Local"),
        ("object Local {\n    }", "Local"),
        ("trait Local {\n    }", "Local"),
        ("enum Local {\n    }", "Local"),
        ("def local {\n    }", "local"),
        ("def local[T] {\n    }", "local"),
        ("class A extends Base {\n    }", "Base"),
        ("class A extends Root with Mixin {\n    }", "Mixin"),
        ("class A extends Root, Mixin {\n    }", "Mixin"),
        ("class A\n      extends Root with\n      Mixin {\n    }", "Mixin"),
        ("class A extends Root,\n      Mixin {\n    }", "Mixin"),
        ("def f(): Shape {\n    }", "Shape"),
        ("def f():\n      Shape {\n    }", "Shape"),
        ("val x: AnyRef { def a: Int } = null", "AnyRef"),
        ("type T = AnyRef { def a: Int }", "AnyRef"),
        ("type T =\n      AnyRef { def a: Int }", "AnyRef"),
        ("try { 1 } finally { 2 }", "try"),
        ("try { 1 } finally { 2 }", "finally"),
        ("val y = for (x <- xs) yield { x }", "yield"),
        ("xs.head match { case x => x }", "match"),
        ("// synchronized { 1 }", "synchronized"),
        ('val s = "synchronized { 1 }"', "synchronized"),
        ("@volatile { }", "volatile"),
    ],
)
def test_declarations_types_infix_and_text_are_not_bare_calls(body, absent):
    assert absent not in _unit(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body, word",
    [
        ("log match { case _ => 1 }", "log"),  # the word before `match {` is not the call
        ("lock synchronized { 1 }", "lock"),
        ("xs map { x => x }", "xs"),
        ("xs should have { 1 }", "should"),
        ("leader.log match { case _ => 1 }\n    x match {\n    }", "x"),
        ('s"a" + error should { 1 }', "error"),
    ],
)
def test_a_non_call_brace_does_not_hand_its_call_to_the_word_before(body, word):
    assert word not in _unit(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body, callees",
    [
        ("xs.foreach:\n      x => x", {"foreach"}),
        ("xs.foreach: x =>\n      x", {"foreach"}),
        ("xs.map: (x) =>\n      x", {"map"}),
        ("xs.map: (x: Int) =>\n      x", {"map"}),
        ("xs.map: (a, b: (Int, Int)) =>\n      a", {"map"}),
        ("xs.map: _ =>\n      1", {"map"}),
        ("xs.map: implicit x =>\n      x", {"map"}),
        ("xs.run: ctx ?=>\n      ctx", {"run"}),
        ("xs.map[Int]: x =>\n      x", {"map"}),
        ("val ys = xs.map: x =>\n      x", {"map"}),
        ("xs\n      .map: x =>\n        x\n      .filter:\n        x => true", {"map", "filter"}),
        ("xs.map: x => // double\n      x", {"map"}),
        ("xs.collect:\n      case x => x", {"collect"}),
        ("wrap(\n      xs\n    ).foreach: x =>\n      x", {"foreach"}),
        ("xs.foreach: x =>\n      x.foreach: y =>\n        y", {"foreach"}),
        ("val c = '('\n    xs.foreach:\n      x => x", {"foreach"}),
        ("locally:\n      1", {"locally"}),
        ("val n = synchronized:\n      1", {"synchronized"}),
        ("intercept[Error]:\n      boom", {"intercept"}),
        ("val a = 1\n    locally:\n      a", {"locally"}),
        ("xs.foreach: x =>\n      locally:\n        x", {"foreach", "locally"}),
        ("if (ok) then\n      locally:\n        1", {"locally"}),
    ],
)
def test_colon_argument_calls_are_recorded(body, callees):
    assert callees <= set(_unit(body)["calls_out_to"])


def test_colon_argument_call_keeps_its_qualifier():
    assert _unit("handler.partitions.foreach: p =>\n      p")["calls_out_qualifiers"]["foreach"] == [
        "handler.partitions"
    ]


@pytest.mark.parametrize(
    "body, absent",
    [
        ("class Local:\n      val a = 1", "Local"),
        ("object Local extends pkg.Base:\n      val a = 1", "Base"),
        ("class A(x: Int = 1) extends pkg.Base:\n      val a = 1", "Base"),
        ("trait A extends Root with pkg.Mixin:\n      val a = 1", "Mixin"),
        ("class A extends Root,\n      pkg.Mixin:\n      val a = 1", "Mixin"),
        ("class A extends\n      pkg.Base:\n      val a = 1", "Base"),
        ("class A derives pkg.Show:\n      val a = 1", "Show"),
        ("class A extends Root\n      , pkg.Mixin:\n      val a = 1", "Mixin"),
        ("class A extends Root(\n      1\n    ), pkg.Mixin:\n      val a = 1", "Mixin"),
        ("given pkg.Ord[Int]:\n      val a = 1", "Ord"),
        ("given [T] => (o: Ord[T]) => pkg.Ord[T]:\n      val a = 1", "Ord"),
        ("package kafka.server:\n      val a = 1", "server"),
        ("val limit:\n      Int = 1", "limit"),
        ("def make(first: Int, second:\n        Boolean): Int = 1", "second"),
        ("def make(\n      second:\n        Boolean): Int = 1", "second"),
        ("def make(\n      @unused\n      second:\n        Boolean): Int = 1", "second"),
        ("val v = (other.value:\n      Int)", "value"),
        ("val v = (\n      other.value:\n        Int\n    )", "value"),
        ("x match\n      case e: Throwable =>\n        1", "e"),
        ("self: Base =>\n      val a = 1", "self"),
        ("outer: pkg.Base =>\n      val a = 1", "outer"),
        ("run(xs: _*)", "xs"),
        ("val z = head ::\n      tail", "head"),
        ("val z = xs.head +:\n      tail", "head"),
        ("val z = xs.foo_:\n      tail", "foo_"),
        ("val z = xs.map: x => x", "map"),  # one line: a type ascription, not an argument
        ("val z = xs.size:\n    next", "size"),  # nothing indented below
        ('val s = "xs.foreach:"\n      s', "foreach"),
        ("// xs.foreach:\n      xs", "foreach"),
    ],
)
def test_a_line_ending_in_a_colon_is_not_always_a_call(body, absent):
    assert absent not in _unit(body)["calls_out_to"]


@pytest.mark.parametrize(
    "body, callees",
    [
        ("xs.foreach\n    { x => x }", {"foreach"}),
        ("xs.foreach\n      {\n      x => x\n    }", {"foreach"}),
        ("xs.foreach // each\n    { x => x }", {"foreach"}),
        ("xs.map[Int]\n    { x => x }", {"map"}),
        ("synchronized\n    { 1 }", {"synchronized"}),
        ("intercept[Error]\n    { 1 }", {"intercept"}),
        ("val f = Future\n    { 1 }", {"Future"}),
        ("xs map\n    { x => x }", {"map"}),
        ("xs\n      .collect\n      { case x => x }", {"collect"}),
        ("new Base\n    { }", {"Base"}),
        ("xs.\n      map { x => x }", {"map"}),
        ("xs.\nmap { x => x }", {"map"}),
        ("xs.\n\n      map { x => x }", {"map"}),
        ("xs.\n      map(x => x)", {"map"}),
        ("xs.\n      map[Int] { x => x }", {"map"}),
        ("xs.\n      foreach:\n        x => x", {"foreach"}),
        ("xs.\n      map\n      { x => x }", {"map"}),
        ("xs.filter { x => x }.\n      flatMap { x => x }", {"filter", "flatMap"}),
    ],
)
def test_calls_split_across_lines_are_recorded(body, callees):
    assert callees <= set(_unit(body)["calls_out_to"])


@pytest.mark.parametrize(
    "body, callee",
    [
        ("handler.partitions.\n      foreach { p => p }", "foreach"),
        ("handler.partitions.foreach\n    { p => p }", "foreach"),
    ],
)
def test_calls_split_across_lines_keep_their_qualifier(body, callee):
    assert _unit(body)["calls_out_qualifiers"][callee] == ["handler.partitions"]


@pytest.mark.parametrize(
    "body, absent",
    [
        ("class Local\n    {\n    }", "Local"),
        ("object Local\n    {\n    }", "Local"),
        ("trait Local\n    {\n    }", "Local"),
        ("package kafka.server\n    {\n    }", "server"),
        ("object A extends pkg.Base\n    {\n    }", "Base"),
        ("class A extends Root with Mixin\n    {\n    }", "Mixin"),
        ("class A extends Root,\n      pkg.Mixin\n    {\n    }", "Mixin"),
        ("class A extends\n      Base\n    {\n    }", "Base"),
        ("def local\n    {\n    }", "local"),
        ("def f(): Shape\n    {\n    }", "Shape"),
        ("def f(): pkg.Shape\n    {\n    }", "Shape"),
        ("def f():\n      Shape\n    {\n    }", "Shape"),
        ("val x: pkg.Shape\n    { def a: Int } = null", "Shape"),
        ("type T = pkg.Shape\n    { def a: Int }", "Shape"),
        ("val a = xs.head match\n    { case x => x }", "match"),
        ("if (ok) 1 else\n    { 2 }", "else"),
        ("try\n    { 1 } finally\n    { 2 }", "try"),
        ("val y = for (x <- xs) yield\n    { x }", "yield"),
        ("synchronized\n\n    { 1 }", "synchronized"),
        ("class A extends pkg.\n      Base {\n    }", "Base"),
        ("val f = foo _\n    { 1 }", "_"),
        ("// see xs.\n    Local", "Local"),
        ('val s = "xs.foreach\\n{"', "foreach"),
        ("// xs.foreach\n    { 1 }", "foreach"),
    ],
)
def test_declarations_split_across_lines_are_not_calls(body, absent):
    assert absent not in _unit(body)["calls_out_to"]


@pytest.mark.parametrize("text", ["new pkg.\n  Base", "class A extends pkg.\n  Base {", "val x: pkg.\n  Base"])
def test_a_type_path_split_after_its_dot_is_left_split(text):
    assert ".\n" in _RULES["_calls_out_rewrite"](text)


@pytest.mark.parametrize("text", ["xs.\n  map\n{ x }\n", "a.\r\n\r\nb[C]\r\n{ }", "class A\n{\n}\n", "x.\n.\ny\n\n{"])
def test_the_rewrite_keeps_length_and_line_count(text):
    rewritten = _RULES["_calls_out_rewrite"](text)
    assert (len(rewritten), rewritten.count("\n")) == (len(text), text.count("\n"))


@pytest.mark.parametrize(
    "unit", ["a.\n", "a.\n\n\n\n", "f\n{\n", "\n\n\n\nf\n{", "x = f\n{ ", "a[b]\n \n", "def = " * 4 + "f\n{\n"]
)
def test_split_line_rewrites_scale_linearly(unit):
    rewrite = _RULES["_calls_out_rewrite"]
    assert_scales_linearly(lambda n: rewrite(unit * n), 4000, 16000, what="scala split line rewrite")


@pytest.mark.parametrize(
    "payload",
    ["a." * 20000, ".a[" * 20000, "extends a.b {" * 3000, "a.b[[" * 10000, "a[" * 20000, "a[b]" * 10000],
)
def test_pattern_and_rewrite_are_redos_immune(payload):
    assert_redos_immune(_RULES["calls_out"], payload)


def test_rewrite_scales_linearly():
    rewrite = _RULES["_calls_out_rewrite"]
    assert_scales_linearly(lambda n: rewrite("x extends a.b { y.f { z map { " * n), 4000, 16000, what="scala rewrite")


@pytest.mark.parametrize(
    "unit", ["a b { c { ", "x\n  f {\n", "\n\n\n\nf {", "a.f:\n\n\n  ", "a.f: (x, ", "( a.f:\n  ", "given => a.f:\n  "]
)
def test_bare_brace_rewrite_scales_linearly(unit):
    rewrite = _RULES["_calls_out_rewrite"]
    assert_scales_linearly(lambda n: rewrite(unit * n), 4000, 16000, what="scala bare brace rewrite")


def test_a_long_declaration_line_scales_linearly():
    rewrite = _RULES["_calls_out_rewrite"]
    assert_scales_linearly(lambda n: rewrite("given => " * n + "= a.f:\n  x"), 2000, 8000, what="scala template head")
