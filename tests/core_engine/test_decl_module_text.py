"""#10708: Go and Rust keep the calls of declaration initialisers, and nothing else outside a function."""

import pytest

from gitgalaxy.core.decl_module_text import module_text


def _kept(text: str, lang: str) -> str:
    out = module_text(text, text, lang)
    assert len(out) == len(text) and out.count("\n") == text.count("\n")
    return " ".join(out.split())


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("var v = helper()\n", "helper()"),
        ("const n = uint(helper)\n", "uint(helper)"),
        ("var a, b = one(), two()\n", "one(), two()"),
        ("var v T = helper()\n", "helper()"),
        ("var (\n\ta = one()\n\tb T\n\tc = two()\n)\n", "one() two()"),
        ("var v = build(\n\tone(),\n)\n", "build( one(), )"),
        ("var v = one().\n\tTwo()\n", "one(). Two()"),
        ("var v = one() +\n\ttwo()\n", "one() + two()"),
    ],
)
def test_go_initialisers_are_kept(text, kept):
    assert _kept(text, "go") == kept


@pytest.mark.parametrize(
    "text",
    [
        "type R interface {\n\tSize() int\n}\n",
        "type F func(int) error\n",
        "var f func(int) error\n",
        "var v interface{ Size() int }\n",
        "func size(n int) int\n",
        "func Map[T any](f func(T) T)\n",
        "\tvar indented = helper()\n",
        "struct {\nvar v = helper()\n}\n",
    ],
)
def test_go_declarations_without_an_initialiser_are_blanked(text):
    assert _kept(text, "go") == ""


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("pub const N: usize = size();\n", "size()"),
        ("pub(crate) static mut S: Vec<u8> = Vec::new();\n", "Vec::new()"),
        ("static ref M: Mutex<u8> = Mutex::new(0);\n", "Mutex::new(0)"),
        ("impl T {\n    const A: usize = size();\n}\n", "size()"),
        ("const A: [u8; 2] = [one(), two()];\n", "[one(), two()]"),
        ("const B: Box<dyn Iterator<Item = u8>> = make();\n", "make()"),
        ("const F: fn() -> u8 = pick();\n", "pick()"),
        ("const C: usize = {\n    let a = one();\n    a\n};\n", "{ let a = one(); a }"),
        ("#[allow(dead_code)]\nconst D: u8 = one();\n", "one()"),
    ],
)
def test_rust_initialisers_are_kept(text, kept):
    assert _kept(text, "rust") == kept


@pytest.mark.parametrize(
    "text",
    [
        "#[derive(Debug)]\nstruct S(u8);\n",
        "enum E {\n    A(u8),\n}\n",
        "trait T {\n    const N: usize;\n    fn size(&self) -> usize;\n}\n",
        "struct S<const N: usize = 4>;\n",
        "struct S<\n    T,\n    const N: usize = 4,\n>;\n",
        "fn f(x: &'static str);\n",
        "macro_rules! m {\n    ($n:ident) => {\n        const X: u8 = $n();\n    };\n}\n",
        "pub(crate) struct S(u8);\n",
        "use a::{b, c};\n",
        "fn f() {\n    const X: u8 = one();\n}\n",
        "impl T {\n    fn f(x: [u8; 2]) -> u8 {\n        static Y: u8 = one();\n        Y\n    }\n}\n",
        "quote! {\n    const X: u8 = one();\n}\n",
        "const _: () = {\n    impl T for S {\n        fn f() {\n            one();\n        }\n    }\n};\n",
    ],
)
def test_rust_declarations_without_an_initialiser_are_blanked(text):
    assert _kept(text, "rust") == ""
