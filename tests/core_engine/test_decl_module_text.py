"""#10708: Go and Rust keep the calls of declaration initialisers, and nothing else outside a function."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.decl_module_text import module_text
from gitgalaxy.standards.language_standards.languages.rust import DEFINITION

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import REDOS_LIMIT_S, assert_cpu_below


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


def test_rust_call_rewrite_is_fast_on_the_blanked_module_text():
    # The module text is mostly blanked space, and the match-arm pattern took 60 s on one real 500-line file,
    # which the scan then dropped as timed out. The old pattern needs about 15 s here.
    src = "const A: S = S { a: one() };\nfn f() {\n" + "    x();\n" * 700 + "}\n"
    text = module_text(src, src, "rust")
    assert text.split() == ["S", "{", "a:", "one()", "}"]
    rewrite = DEFINITION["rules"]["_calls_out_rewrite"]
    assert_cpu_below(lambda: rewrite(text), REDOS_LIMIT_S, what="rust call rewrite over blank text")


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("let h: Helper = .make()\n", ".make()"),
        ("Helper.make()\n", "Helper.make()"),
        ("class     {\n    static let shared = Helper.make()\n}\n", "Helper.make()"),
        ("final class A: Base {\n    private(set) var h = Helper.make()\n}\n", "Helper.make()"),
        ("enum E {\n    static let all = one() ??\n        two()\n}\n", "one() ?? two()"),
    ],
)
def test_swift_initialisers_and_file_statements_are_kept(text, kept):
    assert _kept(text, "swift") == kept


@pytest.mark.parametrize(
    "text",
    [
        "class     {\n    var size: Int {\n        Helper.make()\n    }\n}\n",
        "struct S {\n    var v = 0 {\n        didSet { Helper.make() }\n    }\n}\n",
        "extension S {\n    class var v: Int {\n        Helper.make()\n    }\n}\n",
        "protocol P {\n    var v: Int { get }\n}\n",
        "enum E {\n    case one(Int)\n}\n",
    ],
)
def test_swift_bodies_that_run_later_are_blanked(text):
    assert "Helper" not in _kept(text, "swift") and "one(" not in _kept(text, "swift")


def test_swift_preview_closure_is_not_the_modules_when_the_safe_stream_blanked_its_opener():
    text = "#Preview {\n    ContentView()\n}\n"
    safe = "          \n    ContentView()\n}\n"
    assert not module_text(text, safe, "swift").strip()


@pytest.mark.parametrize(
    "unit",
    ["let (\n", "var a[\n", "var a<\n", "let a = (\n", "let a +\n", "let a\n+ "],
    ids=["paren", "square", "angle", "value-paren", "trailing-operator", "leading-operator"],
)
def test_swift_module_text_is_linear_on_unbalanced_input(unit):
    # a few hundredths of a second when linear; a scan to the end from every binding takes seconds
    text = unit * 8000
    assert_cpu_below(lambda: module_text(text, text, "swift"), REDOS_LIMIT_S, what="swift module text")
