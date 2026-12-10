# #10128: C-family declaration and statement syntax that the call graph misread.
import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(lang: str, body: str, header: str = "void f()") -> list[str]:
    code = header + " {\n" + body + "\n}\n"
    funcs = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return funcs[0]["calls_out_to"]


@pytest.mark.parametrize(
    "body",
    [
        "  OBJ_LOCK\n\n  if (a) { g(); }",
        "  OBJ_LOCK\n  while (a) { g(); }",
        "  OBJ_LOCK\n  for (;;) { g(); }",
        "  OBJ_LOCK\n  switch (a) { default: g(); }",
        "  OBJ_LOCK\n  return (g());",
        "  OBJ_LOCK\n  static_cast<void>(g());",
    ],
)
def test_macro_line_before_a_statement_word_is_not_a_declaration(body: str) -> None:
    assert "OBJ_LOCK" not in _calls("cpp", body)
    assert "g" in _calls("cpp", body)


def test_macro_line_before_a_declaration_still_constructs_the_type() -> None:
    assert _calls("cpp", "  Guard lock(m);") == ["Guard"]


@pytest.mark.parametrize("lang", ["cpp", "c"])
def test_function_pointer_declarator_is_no_cast(lang: str) -> None:
    header = "void f(bool (*filter)(int), void (&done)(int))"
    assert _calls(lang, "  bool (*cb)(void);\n  int(*table[4])(int);\n  g();", header) == ["g"]


def test_functional_cast_and_a_call_on_a_dereference_stay() -> None:
    assert _calls("cpp", "  int n = bool(x) + int(*p);\n  g(*p);\n  h(*fn)(x);") == ["g", "h"]


@pytest.mark.parametrize("lang", ["cpp", "c", "objective-c"])
def test_inline_assembly_calls_nothing(lang: str) -> None:
    body = '  asm("nop");\n  __asm__ volatile("x");\n  __asm("y");\n  g();'
    assert _calls(lang, body) == ["g"]


@pytest.mark.parametrize(
    ("body", "callee"),
    [
        ("  r.insert<a::B,\n           c::D>();", "insert"),
        ("  isa<A, B, \n      C>(op);", "isa"),
        ("  make<std::pair<int,\n                 int>>(x);", "make"),
        (
            "  r.insert<" + ",\n                  ".join(f"mlir::dialect{i}::Dialect" for i in range(8)) + ">();",
            "insert",
        ),
        ("  std::hash<std::wstring>{}(x);", "hash"),
    ],
)
def test_wrapped_or_braced_template_argument_list(body: str, callee: str) -> None:
    assert callee in _calls("cpp", body)


def test_a_comparison_wrapped_without_a_comma_stays_a_comparison() -> None:
    assert _calls("cpp", "  bool r = a <\n      b && c > (d);") == []


@pytest.mark.parametrize("receiver", ["cast<const A *>(m)->", "static_cast<A *>(m)->", "get().", "items[0]."])
def test_same_name_call_on_an_expression_is_kept(receiver: str) -> None:
    assert "size" in _calls("cpp", f"  return {receiver}size();", "int V::size() const")


def test_own_class_qualified_recursion_is_still_dropped() -> None:
    assert _calls("cpp", "  return V::size() + this->size();", "int V::size() const") == []


def test_wrapped_template_list_is_linear() -> None:
    pattern = LANGUAGE_DEFINITIONS["cpp"]["rules"]["calls_out"]
    assert_scales_linearly(
        lambda n: list(pattern.finditer("a<" + "b,\n" * n)), 5000, 40000, what="a wrapped template list"
    )
