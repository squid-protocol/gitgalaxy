"""call_kind (#11136): one test per overlapping-case row of tests/graph_shapes/call_kind_spec.md, section 3.

`test_call_kind.py` pins one whole-file fixture per language; this file pins the spec's table cell by cell, so a row
the spec states cannot drift without a test naming it. Each case is `(row, language, source, (callee, kind, reason))`
for the call named by `callee` (the LAST such site in the source, so `this.a().b()` asserts the outer `b`).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("tree_sitter_language_pack")

import call_kind

JAVA_THIS = "class A extends B { void g() { this.a().b(); } }"
CS_THIS = "class A : B { void G() { this.a().b(); } }"
PHP_THIS = "<?php class A extends B { function g() { $this->a()->b(); } }"
TS_THIS = "class A extends B { g() { this.a().b(); } }"
CPP_THIS = "class A : public B { void g() { this->a().b(); } };"

# (row, lang, source, callee, kind, reason-or-None); reason None means "not pinned".
CASES = [
    # this.a().b(): the outer link is chained (row 3), the inner `a` is inherited (row 2)
    ("this.a().b() outer", "java", JAVA_THIS, "b", "chained", ""),
    ("this.a().b() outer", "csharp", CS_THIS, "b", "chained", ""),
    ("this.a().b() outer", "php", PHP_THIS, "b", "chained", ""),
    ("this.a().b() outer", "typescript", TS_THIS, "b", "chained", ""),
    ("this.a().b() outer", "cpp", CPP_THIS, "b", "chained", ""),
    ("this.a().b() inner", "java", JAVA_THIS, "a", "inherited", "this"),
    ("this.a().b() inner", "csharp", CS_THIS, "a", "inherited", "this-or-base"),
    ("this.a().b() inner", "php", PHP_THIS, "a", "inherited", "this"),
    ("this.a().b() inner", "typescript", TS_THIS, "a", "inherited", "this"),
    ("this.a().b() inner", "cpp", CPP_THIS, "a", "inherited", "this"),
    # this.field.m(): the receiver token is `this` but the member path makes it a variable: object
    ("this.field.m()", "python", "class A(B):\n    def g(self):\n        self.x.f()\n", "f", "object", ""),
    ("this.field.m()", "java", "class A extends B { void g() { this.field.m(); } }", "m", "object", ""),
    ("this.field.m()", "csharp", "class A : B { void G() { this.field.M(); } }", "M", "object", ""),
    ("this.field.m()", "php", "<?php class A extends B { function g() { $this->x->f(); } }", "f", "object", None),
    ("this.field.m()", "typescript", "class A extends B { g() { this.x.f(); } }", "f", "object", "field-path"),
    # Base.m(self): a same-file type qualifier is static; the self argument is ignored
    (
        "Base.m(self)",
        "python",
        "class Base: pass\nclass A(Base):\n    def g(self):\n        Base.m(self)\n",
        "m",
        "static",
        "",
    ),
    # super().m(): the super() call is its own `other` site, m is inherited
    (
        "super().m() link",
        "python",
        "class A(B):\n    def g(self):\n        super().m()\n",
        "super",
        "other",
        "super-lookup",
    ),
    ("super().m()", "python", "class A(B):\n    def g(self):\n        super().m()\n", "m", "inherited", ""),
    ("super.m()", "java", "class A extends B { void g() { super.m(); } }", "m", "inherited", "super"),
    ("base.M()", "csharp", "class A : B { void G() { base.M(); } }", "M", "inherited", "this-or-base"),
    ("parent::m()", "php", "<?php class A extends B { function g() { parent::m(); } }", "m", "inherited", "parent"),
    ("super.m()", "typescript", "class A extends B { g() { super.m(); } }", "m", "inherited", "super"),
    ("super.m()", "kotlin", "class A : B() { fun g() { super.m() } }", "m", "inherited", "super_expression"),
    # self:: / static::
    ("self::m()", "php", "<?php class A extends B { function g() { self::m(); } }", "m", "inherited", "self"),
    ("static::m()", "php", "<?php class A extends B { function g() { static::m(); } }", "m", "inherited", "static"),
    # Enum.CONST.m(): static when the root type is declared or imported, else object
    (
        "Enum.CONST.m() declared",
        "java",
        "class Color {} class A { void g() { Color.RED.m(); } }",
        "m",
        "static",
        "qualified-type",
    ),
    (
        "Enum.CONST.m() declared",
        "csharp",
        "class Color {} class A { void G() { Color.Red.M(); } }",
        "M",
        "static",
        "qualified-type",
    ),
    ("Enum.CONST.m() declared", "typescript", "class Color {}\nColor.RED.m();\n", "m", "static", ""),
    (
        "Enum.CONST.m() imported",
        "python",
        "from p import Color\nclass A:\n    def g(self):\n        Color.RED.m()\n",
        "m",
        "static",
        "dotted-module",
    ),
    (
        "Enum.CONST.m() imported",
        "typescript",
        "import {Color} from 'c';\nColor.RED.m();\n",
        "m",
        "static",
        "imported-capitalised",
    ),
    (
        "Enum.CONST.m() unbound",
        "python",
        "class Color: pass\nclass A:\n    def g(self):\n        Color.RED.m()\n",
        "m",
        "object",
        "",
    ),
    ("Enum.CONST.m() unbound", "typescript", "Color.RED.m();\n", "m", "object", "unbound-or-global"),
    # Kotlin: imported (and aliased) enum roots, the unbound form, and `!!` on the receiver
    (
        "Enum.CONST.m() declared",
        "kotlin",
        "enum class Color { RED }\nfun g() { Color.RED.m() }",
        "m",
        "static",
        "qualified-type",
    ),
    ("Enum.CONST.m() imported", "kotlin", "import p.Color\nfun g() { Color.RED.m() }", "m", "static", "qualified-type"),
    ("Enum.CONST.m() aliased", "kotlin", "import p.Color as C\nfun g() { C.RED.m() }", "m", "static", "qualified-type"),
    ("Enum.CONST.m() unbound", "kotlin", "fun g() { Color.RED.m() }", "m", "object", ""),
    (
        "Enum.CONST!!.m()",
        "kotlin",
        "enum class Color { RED }\nfun g() { Color.RED!!.m() }",
        "m",
        "static",
        "qualified-type",
    ),
    ("x!!.m()", "kotlin", "fun g() { a!!.m() }", "m", "object", ""),
    ("f()!!.m()", "kotlin", "fun g() { f()!!.m() }", "m", "chained", ""),
    ("a!!.b.m()", "kotlin", "import p.a\nfun g() { a!!.b.m() }", "m", "static", "qualified-type"),
    ("i++.m()", "kotlin", "fun g() { i++.m() }", "m", "other", "receiver-postfix_expression"),
    # C++ Enum::CONST.m(): the scope nearest the member decides
    (
        "Enum::CONST.m() declared",
        "cpp",
        "enum class Color { RED };\nvoid g() { Color::RED.m(); }",
        "m",
        "static",
        "qualified-type",
    ),
    ("Enum::CONST->m() declared", "cpp", "enum Color { RED };\nvoid g() { Color::RED->m(); }", "m", "static", "qualified-type"),
    ("Type::member.m() declared", "cpp", "struct S { static C c; };\nvoid g() { S::c.m(); }", "m", "static", "qualified-type"),
    ("Type<T>::member.m()", "cpp", "template<class T> struct V {};\nvoid g() { V<int>::v.m(); }", "m", "static", "qualified-type"),
    ("Enum::CONST.m() imported", "cpp", "using ns::Color;\nvoid g() { Color::RED.m(); }", "m", "static", "qualified-type"),
    ("Enum::CONST.m() alias", "cpp", "using Color = ns::C;\nvoid g() { Color::RED.m(); }", "m", "static", "qualified-type"),
    ("Enum::CONST.m() unbound", "cpp", "void g() { Color::RED.m(); }", "m", "object", "scoped-value"),
    (
        "ns::value.m()",
        "cpp",
        "using namespace std;\nvoid g() { std::cout.flush(); }",
        "flush",
        "object",
        "scoped-value",
    ),
    ("::value.m()", "cpp", "void g() { ::obj.m(); }", "m", "object", "scoped-value"),
    # an enum name is not a class name: it must not turn a same-named call into a constructor
    ("Enum(x)", "cpp", "enum class Color { RED };\nvoid g() { Color(1); }", "Color", "static", ""),
    # gap rows: Java and C# take a capitalised member as a type even when the root is unbound
    ("Enum.CONST.m() unbound gap", "java", "class A { void g() { Color.RED.m(); } }", "m", "static", "qualified-type"),
    (
        "Enum.CONST.m() unbound gap",
        "csharp",
        "class A { void G() { Color.Red.M(); } }",
        "M",
        "static",
        "qualified-type",
    ),
    # module singleton mod.inst.f(): a field path off a module is object
    ("mod.inst.f()", "python", "class A(B):\n    def g(self):\n        mod.inst.f()\n", "f", "object", ""),
    ("mod.inst.f()", "java", "class A { void g() { mod.inst.f(); } }", "f", "object", ""),
    ("mod.inst.f()", "csharp", "class A { void G() { mod.inst.F(); } }", "F", "object", ""),
    ("mod.inst.f()", "typescript", "mod.inst.f();\n", "f", "object", "unbound-or-global"),
    ("mod.inst.f()", "kotlin", "class A { fun g() { mod.inst.f() } }", "f", "object", ""),
    # Kotlin trailing lambda: the lambda is an argument, the second call is chained
    ("trailing lambda", "kotlin", "class A { fun g() { xs.map { it }.filter { it } } }", "filter", "chained", ""),
    ("trailing lambda", "kotlin", "class A { fun g() { xs.map { it }.filter { it } } }", "map", "object", ""),
    # Rust Type::m(x) vs x.m()
    ("Type::m(x)", "rust", "struct T;\nfn g() { T::m(x); }\n", "m", "static", "path"),
    ("x.m()", "rust", "fn g() { x.m(); }\n", "m", "object", ""),
    # Go pkg.F() vs v.M(), and a[i].M()
    ("pkg.F()", "go", 'package p\nimport "fmt"\nfunc g() { fmt.Println() }\n', "Println", "static", "package"),
    ("v.M()", "go", "package p\nfunc g() { v.M() }\n", "M", "object", ""),
    ("a[i].M()", "go", "package p\nfunc g() { a[i].M() }\n", "M", "object", "receiver-index_expression"),
    # C++ a.b().f(): chained
    ("a.b().f()", "cpp", "void g() { a.b().f(); }\n", "f", "chained", ""),
]


@pytest.mark.parametrize(
    ("row", "lang", "source", "callee", "kind", "reason"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES]
)
def test_each_overlapping_case_of_the_spec(row, lang, source, callee, kind, reason):
    sites = [s for s in call_kind.classify_calls(lang, source.encode()) if s.callee == callee]
    assert sites, f"{row} ({lang}): no site named {callee!r}"
    got = sites[-1]
    assert got.kind == kind, f"{row} ({lang}): {callee} is {got.kind} ({got.reason}), the spec says {kind}"
    if reason is not None:
        assert got.reason == reason, f"{row} ({lang}): reason {got.reason!r}, expected {reason!r}"
