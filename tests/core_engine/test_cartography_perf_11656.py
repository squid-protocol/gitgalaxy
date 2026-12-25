# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Edge-case parity tests for the #11626 / #11656 Cartography hot-path optimizations."""

from __future__ import annotations

import re

from gitgalaxy.core.detector import (
    StructuralExtractor,
    _cpp_header_arity_range,
    _java_field_text,
)
from gitgalaxy.core.java_module_text import _pairs as _java_pairs
from gitgalaxy.core.python_outside_receivers import _statement_matches
from gitgalaxy.core.receiver_types import (
    _blank_bodies,
    _blank_parens,
    _brace_closes,
    file_field_types,
    js_field_namespaces,
    ts_fields_and_namespaces,
)
from gitgalaxy.core.template_holes import _js_bracket_pairs, expose_python_holes


def test_expose_python_holes_edge_cases():
    # Fast-path: no f-string prefix at all (only dict literal)
    plain = "d = {'a': 1, 'b': 2}\nx = {1, 2}\n"
    assert expose_python_holes(plain) == plain

    # Comment containing f"..." must stay untouched; real f-string must expose holes
    src = '# f"{ignored()}"\na = rf"val={foo(1)}"\nb = arf"not_a_prefix"\nc = \'escaped\\\' {bar()}\'\n'
    out = expose_python_holes(src)
    assert '# f"{ignored()}"' in out
    assert "foo(1)" in out
    assert 'arf"not_a_prefix"' in out
    assert "'escaped\\' {bar()}'" in out

    # Triple-quoted plain string with embedded braces + f-string afterward
    src2 = 's = """{not_a_hole}"""\nt = f"{real_call()}"\n'
    out2 = expose_python_holes(src2)
    assert '"""{not_a_hole}"""' in out2
    assert "real_call()" in out2


def test_brace_and_paren_helpers_preserve_newlines_and_unbalanced():
    text = "class A {\n  void f(int x,\n         int y) {\n    int z = 1;\n  }\n  int field;\n}\n"
    closes = _brace_closes(text)
    assert closes[text.index("{")] == len(text) - 1

    blanked_p = _blank_parens(text)
    assert blanked_p.count("\n") == text.count("\n")
    assert "int x" not in blanked_p
    assert "int y" not in blanked_p
    assert "int field;" in blanked_p

    # Unclosed paren still blanks to EOF while keeping newlines
    unclosed = "foo(a\nb"
    bp_unclosed = _blank_parens(unclosed)
    assert bp_unclosed == "foo( \n "

    # _blank_bodies preserves newlines and keeps fields outside method bodies
    blanked_b = _blank_bodies(text, re.compile(r"\)\s*\{"))
    assert blanked_b.count("\n") == text.count("\n")
    assert "int z = 1;" not in blanked_b
    assert "int field;" in blanked_b

    # _java_field_text blanks both method bodies and parameter lists while preserving newlines
    jf = _java_field_text(text)
    assert jf.count("\n") == text.count("\n")
    assert "int x" not in jf
    assert "int z = 1;" not in jf
    assert "int field;" in jf


def test_ts_fields_and_namespaces_matches_separate_helpers():
    ts = """
class Svc {
    private sock: net.Socket;
    readonly cfg: Config;
    constructor(private logger: log.Logger) {
        this.client = new http.Client();
    }
    run() {
        const local = new Other();
    }
}
"""
    fields, ns = ts_fields_and_namespaces(ts)
    assert fields == file_field_types("typescript", ts)
    assert ns == js_field_namespaces(ts)
    assert fields.get("sock") == "Socket"
    assert ns.get("sock") == "net"


def test_bracket_and_paren_pairs():
    code = "function f(a, [b, {c}]) { return (a + b); }"
    pairs = _js_bracket_pairs(code)
    assert pairs[code.index("(")] == code.index(")")
    assert pairs[code.index("[")] == code.index("]")
    assert pairs[code.index("{")] == code.index("}")

    jp = _java_pairs("foo(a, bar(b))")
    assert jp[3] == 13
    assert jp[10] == 12


def test_cpp_header_arity_range_matches_bounds():
    assert _cpp_header_arity_range("int Foo::bar(int a, int b = 1) { return a + b; }", "bar") == (1, 2, 2)
    assert _cpp_header_arity_range("void Foo::baz(int a, ...) {}", "baz") == (1, None, 2)
    # Must not match destructor `~bar(` when looking for `bar`
    assert _cpp_header_arity_range("Foo::~bar() {}", "bar") is None
    # Must not match prefix of a longer word (`mybar(`)
    assert _cpp_header_arity_range("int mybar(int a) {}", "bar") is None


def test_is_orphan_non_word_names_parity():
    code = "void A::f() { A::f(); }\nvoid caller() { A::f(); }\n"
    fn = {"start_idx": 0, "end_idx": code.index("\n")}
    assert StructuralExtractor._is_orphan(code, fn, "A::f") is False

    code_orphan = "void A::f() { A::f(); }\nvoid caller() { A::f_other(); }\n"
    fn_o = {"start_idx": 0, "end_idx": code_orphan.index("\n")}
    assert StructuralExtractor._is_orphan(code_orphan, fn_o, "A::f") is True

    # Operator name ending in non-word char
    code_op = "bool operator==(int x) {}\nbool use() { return operator==(1); }\n"
    fn_op = {"start_idx": 0, "end_idx": code_op.index("\n")}
    assert StructuralExtractor._is_orphan(code_op, fn_op, "operator==") is False


def test_statement_matches_skips_inside_brackets():
    pat = re.compile(r"^[ \t]*([a-z_]\w*)\s*=", re.M)
    text = "a = 1\nf(\n  b = 2,\n)\nc = 3\n"
    found = [m.group(1) for m in _statement_matches(pat, text)]
    assert found == ["a", "c"]
