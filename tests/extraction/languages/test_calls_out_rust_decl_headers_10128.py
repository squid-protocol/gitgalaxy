"""#10128 (contract C5): a declaration inside a Rust unit body is not a call.

A body-local tuple struct left its `struct` keyword as a callee, and a body-local enum's tuple variants were read
as calls. Calls beside them, including constructions of the declared types, stay calls.
"""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards.languages.rust import _blank_enum_variants


def _callees(body):
    code = "fn t(x: E) -> bool {\n" + body + "\n}\n"
    functions = StructuralExtractor("rust", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "t")["calls_out_to"]


@pytest.mark.parametrize(
    "body",
    [
        "    struct Foo(u32);",
        "    pub(crate) struct Foo<T>(T);",
        "    enum E {\n        Tagged(u32),\n        Other(u8, u8),\n        Plain,\n    }",
        "    enum E { Tagged(u32), Other(u8) }",
        "    enum E<T> where T: Clone {\n        #[cfg(test)]\n        One(T),\n        Two { a: T },\n    }",
        "    let p: *const (u8, u8);\n    let s: &'static (dyn Send);",
    ],
)
def test_a_declaration_is_not_a_call(body):
    assert _callees(body) == []


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("    struct Foo(u32);\n    let a = Foo(1);", ["Foo"]),
        ("    enum E {\n        Tagged(u32),\n    }\n    keep(E::Tagged(1));", ["Tagged", "keep"]),
        ("    enum E {\n        A = first(),\n        B = 1 + second(),\n    }", ["first", "second"]),
        ("    enum E {\n        A,\n    }\n    one(two(), three());", ["one", "three", "two"]),
        ("    loop {\n        break (value());\n    }", ["value"]),
        ("    x.union(y);\n    Self(x);", ["Self", "union"]),
    ],
)
def test_calls_beside_a_declaration_stay(body, expected):
    assert sorted(_callees(body)) == expected


def test_blanking_keeps_every_position():
    code = "enum E {\n    Tagged(u32),\n}\n"
    assert _blank_enum_variants(code) == "enum E {\n          (u32),\n}\n"


def test_enum_scan_is_linear_closed_or_not():
    assert_scales_linearly(lambda n: _blank_enum_variants("enum E { a(b), }\n" * n), 5000, 20000)
    assert _blank_enum_variants("enum E { " * 5000).startswith("enum E { enum")
