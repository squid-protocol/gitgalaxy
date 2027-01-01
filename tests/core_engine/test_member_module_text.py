"""#10708: which code outside functions C#, Kotlin and Dart keep as the module's."""

import pytest

from gitgalaxy.core.member_module_text import module_text

KEPT = [
    ("csharp", "class A {\n  int v = F();\n}", "F()"),
    ("csharp", "class A {\n  int V => F();\n}", "F()"),
    ("csharp", "class A {\n  int V { get { return F(); } }\n}", "F()"),
    ("csharp", "var m = 1;\nif (m > 0) { F(); }\n", "F()"),
    ("csharp", "await F();\n", "F()"),
    ("kotlin", "val v = listOf(1)\n    .map { F() }\n", "F()"),
    ("kotlin", "class A {\n    val v by lazy { F() }\n}", "F()"),
    ("kotlin", "class A(val x: Int) : B(), C {\n}", "B()"),
    ("kotlin", "class A {\n    var v = 0\n        set(x) { F() }\n}", "F()"),
    ("dart", "class A {\n  final v = F();\n}", "F()"),
]

DROPPED = [
    # a method the slicer did not take keeps its body to itself
    ("csharp", "class A {\n  public static A operator +(A a, A b) { var x = F(); return x; }\n}"),
    ("csharp", "class A {\n  ~A() { x = F(); }\n}"),
    ("csharp", "class A {\n  [Obsolete(Message = F())]\n  int v;\n}"),
    ("csharp", "namespace N;\nextern static void F();\n"),
    ("kotlin", "interface I {\n    fun g(x: Int = F())\n}"),
    ("kotlin", "class A : B by c {\n}"),
    ("dart", "abstract class A {\n  void g([int p = F()]);\n}"),
    ("dart", "void g() {\n  var v = F();\n}"),
]


@pytest.mark.parametrize("lang, source, call", KEPT)
def test_code_that_runs_outside_functions_is_kept(lang, source, call):
    kept = module_text(source, source, lang)
    assert call in kept
    assert kept.count("\n") == source.count("\n")


@pytest.mark.parametrize("lang, source", DROPPED)
def test_declarations_and_missed_function_bodies_are_blanked(lang, source):
    assert "F()" not in module_text(source, source, lang)
