"""#10708: Zig, Tcl and Scheme keep the calls a file runs outside every function, and no data or definition."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.decl_module_text import module_text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly


def _kept(text: str, lang: str) -> str:
    out = module_text(text, text, lang)
    assert len(out) == len(text) and out.count("\n") == text.count("\n")
    return " ".join(out.split())


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ('const std = @import("std");\n', '@import("std")'),
        ("pub var n: usize = size();\n", "size()"),
        ("const S = struct {\n    a: u8 = dflt(),\n};\n", "dflt()"),
        ("const S = struct {\n    const n = size();\n};\n", "size()"),
        ('test "name" {\n    helper();\n}\n', "helper();"),
        ("comptime {\n    helper();\n}\n", "helper();"),
    ],
)
def test_zig_top_level_code_is_kept(text, kept):
    assert _kept(text, "zig") == kept


@pytest.mark.parametrize(
    "text",
    [
        "extern fn size(n: c_int) c_int;\n",
        "const S = struct { fn f() void { helper(); } };\n",
        "const S = struct {\n    a: u8,\n    b: List(u8),\n};\n",
    ],
)
def test_zig_text_without_top_level_code_is_blanked(text):
    assert "helper" not in _kept(text, "zig") and "List" not in _kept(text, "zig")


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("helper 1\n", "helper 1"),
        ("set a [helper 1]\n", "set a [helper 1]"),
        ('puts "n: [helper 1] [two]"\n', "puts [helper 1] [two]"),
        ("if {[ready]} { go } else { stop }\n", "if [ready] ; go else ; stop"),
        ("namespace eval n { helper }\n", "namespace eval n ; helper"),
        ("catch {helper} e\n", "catch ;helper e"),
        ("switch -- $x { a { f } default g }\n", "switch -- $x ; f"),
        ("expr {[q] + 1}\n", "expr [q]"),
    ],
)
def test_tcl_evaluated_text_is_kept(text, kept):
    assert _kept(text, "tcl") == kept


@pytest.mark.parametrize(
    "text",
    [
        "set d {helper x}\n",
        "proc p {} $body; bind . <1> {helper}\n",
        'set x "\nhelper 1\n"\n',
        "test n-1 d { helper } {}\n",
        "oo::class create C { method m {} { helper } }\n",
    ],
)
def test_tcl_braced_data_is_blanked(text):
    assert "helper" not in _kept(text, "tcl")


@pytest.mark.parametrize(
    "text",
    [
        "(helper)\n",
        "(define x (helper))\n",
        "(let loop ((i (helper))) (loop i))\n",
        "(define-library (a b) (begin (helper)))\n",
        "(f #\\( (helper))\n",
    ],
)
def test_scheme_evaluated_forms_are_kept(text):
    assert "(helper)" in _kept(text, "scheme")


@pytest.mark.parametrize(
    "text",
    [
        '(define banner "\n(helper)\n")\n',
        "'(helper 1)\n",
        "`(a (helper))\n",
        "(quote (helper))\n",
        "#;(helper)\n",
        "(define (f) (helper))\n",
        "(define f (lambda () (helper)))\n",
        "(define-record-type point (helper x) p? (x px))\n",
        "(define-syntax s (syntax-rules () ((_) (helper))))\n",
        "(import (helper))\n",
    ],
)
def test_scheme_data_and_definitions_are_blanked(text):
    assert "helper" not in _kept(text, "scheme")


@pytest.mark.parametrize(
    ("lang", "piece"),
    [("tcl", "set a [helper {x}]\n"), ("scheme", "(define x (helper 'y))\n"), ("zig", "const a = helper();\n")],
)
def test_module_text_scales_linearly(lang, piece):
    assert_scales_linearly(
        lambda n: module_text(piece * n, piece * n, lang),
        small=3000,
        large=12000,
        what=f"{lang} module text",
    )
