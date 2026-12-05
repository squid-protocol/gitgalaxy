"""
#3641 (calls_out contract C3, docs/calls_out_rule_contract.md): a Scala method whose argument is a block needs no
parentheses. `xs.foreach { .. }`, `x.map[T] { case .. }` never reached `calls_out_to`.

A dotted name before `{` also ends a TYPE (`package a.b {`, `extends a.B {`), which is not a call.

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
        ("val t = xs.size\n    { t }", "size"),  # a block on the next line is its own expression
        ("if (ok) { 1 } else { 2 }", "else"),
        ("class Box[T] {\n    }", "Box"),
        ("// xs.foreach { x => x }", "foreach"),
        ('val s = "xs.foreach { x }"', "foreach"),
    ],
)
def test_types_keywords_and_text_are_not_calls(body, absent):
    assert absent not in _unit(body)["calls_out_to"]


@pytest.mark.parametrize("payload", ["a." * 20000, ".a[" * 20000, "extends a.b {" * 3000, "a.b[[" * 10000])
def test_pattern_and_rewrite_are_redos_immune(payload):
    assert_redos_immune(_RULES["calls_out"], payload)


def test_rewrite_scales_linearly():
    rewrite = _RULES["_calls_out_rewrite"]
    assert_scales_linearly(lambda n: rewrite("x extends a.b { y.f { " * n), 4000, 16000, what="scala rewrite")
