"""#11127: the only code a C++ file runs outside a function is an initialiser; only that is kept (#10708)."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.decl_module_text import module_text
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly


def kept(source: str) -> str:
    return " ".join(module_text(source, source, "cpp").split())


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("int total = motor.run(1);", "motor.run(1)"),
        ("static const auto x = drv::spin(1);", "drv::spin(1)"),
        ("int t = compute(1,\n              2);", "compute(1, 2)"),
        ("namespace a::b {\nint t = f();\n}", "f()"),
        ('extern "C" {\nint t = f();\n}', "f()"),
        ("Table t = { make(1), make(2) };", "{ make(1), make(2) }"),
        ("int A::count = start();", "start()"),
        ("struct S { int x; } s = make();", "make()"),
    ],
)
def test_an_initialiser_is_kept(source, expected):
    assert kept(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "int compute(int a, int b);",
        "void run(int a = compute(1));",
        "Motor motor(make());",
        "struct A { int x = f(); A() = default; virtual void g() = 0; };",
        "A& operator=(const A& other);",
        "bool operator==(A a, A b);",
        "A& operator+=(int n);",
        "template <class T = decltype(f())> struct S;",
        "template <class T> constexpr bool ok = check<T>();",
        "using T = decltype(f());",
        "typedef decltype(f()) T;",
        "auto h = [] { g(); };",
        "auto h = wrap([&](int a) { g(a); });",
        "#define INIT int x = f();",
        "#define INIT \\\n    int x = f();",
        "int go() { int x = f(); return x; }",
    ],
)
def test_what_runs_nothing_at_file_scope_is_blanked(source):
    assert "(" not in kept(source)


@pytest.mark.parametrize(
    "source",
    [
        "void f() {\n#if A\n}\n#else\n}\n#endif\nint t = g();\n",
        "void f() {\n#if A\n  if (a) {\n#else\n  if (b) {\n#endif\n  }\n}\nint t = g();\n",
    ],
)
def test_unpaired_braces_read_nothing(source):
    assert kept(source) == ""


def test_a_body_the_slicer_cut_short_is_not_file_scope():
    source = "int t = start();\nvoid setup() {\n#ifdef A\n  x = one();\n#endif\n  bool b = two();\n}\n"
    units = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(source, "")["functions"]
    assert [u["calls_out_to"] for u in units if u["name"] == "__global_context__"] == [["start"]]


def test_line_numbers_are_kept():
    source = "#include <a>\nnamespace n {\nint t = f();\n}\n"
    assert module_text(source, source, "cpp").count("\n") == source.count("\n")


@pytest.mark.parametrize(
    "piece",
    ["#define A 1\n", "int x = f();\n", "((((((((", "{ = ", "class T = U, ", "a = [", "namespace n {\n"],
)
def test_a_long_file_is_read_in_linear_time(piece):
    head = "template <" if piece.startswith("class") else ""
    small = 100_000 // len(piece)
    assert_scales_linearly(lambda n: module_text(head + piece * n, head + piece * n, "cpp"), small, small * 4)
