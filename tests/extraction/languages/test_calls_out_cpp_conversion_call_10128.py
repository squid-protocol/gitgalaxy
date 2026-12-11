"""
#10128: `return String(operator Vector2());` calls the conversion operator `Vector2`; only a declaration header
(`operator Vector2() const {`) names it without calling it. The call carries the `<conv>` qualifier, so the resolver
binds it to an `operator Vector2` unit and never to the class `Vector2` or its constructor.
"""

import pytest

from gitgalaxy.core.call_resolver import CONVERSION_CALL_QUALIFIER, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _functions(code: str) -> list[dict]:
    return StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]


def _unit(code: str, name: str) -> dict:
    return next(f for f in _functions(code) if f["name"] == name)


@pytest.mark.parametrize(
    "statement, callee",
    [
        ("return operator StringName();", "StringName"),
        ("return String(operator Vector2());", "Vector2"),
        ("use(a, operator Vector2());", "Vector2"),
        ("Vector2 v = operator Vector2();", "Vector2"),
        ("use(x ? operator Vector2() : y);", "Vector2"),
        ("use(!operator Flag());", "Flag"),
        ("out << operator Vector2();", "Vector2"),
        ("return Variant::operator Vector2();", "Vector2"),
        ("Vector<int> a = operator Vector<int>();", "Vector"),
        ("return operator TypedArray<Map<int, T>>();", "TypedArray"),
        ("return operator\n        Vector2 ();", "Vector2"),
    ],
)
def test_a_conversion_operator_call_is_a_call(statement, callee):
    unit = _unit("struct V {\n  void run() {\n    " + statement + "\n  }\n};\n", "run")
    assert callee in unit["calls_out_to"]
    assert CONVERSION_CALL_QUALIFIER in unit["calls_out_qualifiers"][callee]


def test_a_unit_with_a_nested_unit_keeps_the_mark():
    code = "void run() {\n  struct L { void f() { g(); } };\n  use(operator Vector2());\n}\n"
    assert _unit(code, "run")["calls_out_qualifiers"]["Vector2"] == [CONVERSION_CALL_QUALIFIER]


@pytest.mark.parametrize(
    "header",
    [
        "operator Vector2() const",
        "explicit operator Vector2() const",
        "virtual operator Vector2()",
        "inline operator Vector2()",
        "FORCE_INLINE operator Vector2()",
        "V::operator Vector2() const",
        "public:\n  operator Vector2()",
        "template <class T = int>\n  operator Vector2()",
        "[[nodiscard]] operator Vector2()",
    ],
)
def test_a_conversion_operator_header_is_not_a_call(header):
    code = "struct V {\n  int a;\n  " + header + " {\n    return make();\n  }\n};\n"
    functions = _functions(code)
    assert functions
    assert all("Vector2" not in f["calls_out_to"] for f in functions)


def test_a_declaration_in_a_body_is_not_a_call():
    code = "void run() {\n  struct L {\n    operator Vector2() const;\n    int a;\n  };\n  go();\n}\n"
    assert all("Vector2" not in f["calls_out_to"] for f in _functions(code))


def test_operator_new_and_delete_are_no_conversion_calls():
    unit = _unit("void run() {\n  p = operator new(8);\n  use(a, operator delete(p));\n}\n", "run")
    assert all(CONVERSION_CALL_QUALIFIER not in q for q in unit["calls_out_qualifiers"].values())


def _resolved(code: str, caller: str, classes: list[dict]) -> list[tuple[str | None, int | None]]:
    parsed = [{"path": "a.cc", "lang_id": "cpp", "functions": _functions(code), "classes": classes}]
    sites, _ = resolve_calls(parsed, [])
    return [(s["dst_name"], s["dst_line"]) for s in sites if s["src_name"] == caller and s["dst_name"]]


def _class(name: str, line: int, bases: tuple[str, ...] = ()) -> dict:
    return {"name": name, "start_line": line, "inheritance": list(bases)}


def test_the_call_binds_to_the_conversion_operator_not_to_the_class():
    code = (
        "struct Vector2 {};\n"
        "struct V {\n"
        "  operator Vector2() const { return make(); }\n"
        "  void run() { use(operator Vector2()); }\n"
        "};\n"
    )
    assert _resolved(code, "run", [_class("Vector2", 1), _class("V", 2)]) == [("operator Vector2", 3)]


@pytest.mark.parametrize("other", ["", "struct W {\n  operator Vector2() const { return make(); }\n};\n"])
def test_a_class_without_that_operator_gets_no_edge(other):
    code = "struct Vector2 {};\nstruct V {\n  void run() { use(operator Vector2()); }\n};\n" + other
    assert _resolved(code, "run", [_class("Vector2", 1), _class("V", 2), _class("W", 5)]) == []
