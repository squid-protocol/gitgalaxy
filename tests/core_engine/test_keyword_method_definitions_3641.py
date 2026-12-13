"""#3641: a class method named like a statement keyword (`if(a) {}`) is a unit; the statement is not."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _ts_js_keyword_methods
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly

LANGS = ("javascript", "typescript")
KEYWORDS = [
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "throw",
    "new",
    "typeof",
    "function",
    "with",
    "await",
    "yield",
    "void",
    "class",
    "interface",
    "enum",
    "type",
]


def _scan(lang: str, code: str) -> tuple[list[dict], int]:
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return out["functions"], out["equations"]["func_start"]


def _names(lang: str, code: str) -> list[str]:
    functions, count = _scan(lang, code)
    names = [f["name"] for f in functions if f["name"] != "__global_context__"]
    assert count == len(names), (count, names)  # struct_func_start agrees with the list (#2753)
    return names


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("keyword", KEYWORDS)
def test_keyword_named_method_is_one_unit(lang, keyword):
    code = f"class Chain {{\n  {keyword}(a) {{\n    return run(a);\n  }}\n}}\n"
    functions, _ = _scan(lang, code)
    assert _names(lang, code) == [keyword]
    assert functions[0]["calls_out_to"] == ["run"]
    assert functions[0]["args_count"] == 1


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "header",
    [
        "static if(a, b)",
        "async if (a, b)",
        "static async *if(a, b)",
        "set if(a, b)",
        "if(a = f(1), b = () => 2)",
    ],
)
def test_modifiers_spacing_and_nested_parameters(lang, header):
    code = f"export default class extends Base {{\n  x = 1;\n  {header} {{\n    return a;\n  }}\n}}\n"
    functions, _ = _scan(lang, code)
    assert _names(lang, code) == ["if"]
    assert functions[0]["args_count"] == 2


@pytest.mark.parametrize(
    "header",
    [
        "public static if(a: number, b: string): void",
        "private if<T extends Base<U>>(a: T, b: T): Promise<T>",
        "protected override async if(a: A, b: B)",
    ],
)
def test_typescript_signatures(header):
    code = f"class A<T> implements I {{\n  {header} {{\n    return a;\n  }}\n}}\n"
    functions, _ = _scan("typescript", code)
    assert _names("typescript", code) == ["if"]
    assert functions[0]["args_count"] == 2


@pytest.mark.parametrize("lang", LANGS)
def test_one_line_class(lang):
    assert _names(lang, "class A { if(a) { return a; } while(a) {} }\n") == ["if", "while"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "function go(a) {\n  if (a) {\n  }\n  while (a) {\n  }\n}\n",
        "class A {\n  go(a) {\n    if (a) {\n    }\n    switch (a) {\n    }\n  }\n}\n",
        "class A {\n  go() {}\n}\nif (x) {\n}\n",
        "class A {\n  static {\n    if (x) {\n    }\n  }\n}\n",
        "const o = { class: 'a', go: () => {\n  if (x) {\n  }\n} };\n",
        "go(o.class, () => {\n  for (;;) {\n  }\n});\n",
        "class A {\n  go(a) {\n    const r = /}/;\n    if (a) {\n    }\n  }\n}\n",
        "const s = `class A { if(a) {} }`; // class B { if(a) {} }\n",
        "class A {\n  go() {\n    return 'if(a) {}';\n  }\n}\n",
    ],
)
def test_a_statement_or_quoted_text_is_not_a_unit(lang, code):
    functions, _ = _scan(lang, code)
    assert not {f["name"] for f in functions} & set(KEYWORDS)


def test_javascript_has_no_signatures():
    assert _ts_js_keyword_methods("class A {\n  if(a): void;\n}\n", "javascript") == []


# #10124: bodyless signatures; `{k}` is the name, each source declares one signature of it with two parameters
SIGNATURES = [
    "interface I {{\n  {k}(a: number, b: string): void;\n}}\n",
    "export interface I<T = {{}}> extends J<T> {{\n  x: number;\n  {k}(a: T, b: T): T;\n}}\n",
    "interface I {{\n  {k}?(a: number, b: string): void;\n}}\n",
    "interface I {{\n  {k}<T>(a: T, b: T): Promise<T>;\n}}\n",
    "interface I {{\n  {k}(a: number, b: string): {{ c: number }};\n}}\n",
    "type T = {{\n  {k}(a: number, b: string): void;\n}};\n",
    "type T = A & {{\n  {k}(a: number, b: string): void;\n}};\n",
    "let h: {{ {k}(a: number, b: string): void }};\n",
    "abstract class A {{\n  abstract {k}(a: number, b: string): void;\n}}\n",
    "declare class A {{\n  {k}(a: number, b: string): void;\n}}\n",
]


@pytest.mark.parametrize("source", SIGNATURES)
def test_a_keyword_named_signature_is_a_signature_unit(source):
    for keyword in KEYWORDS:
        code = source.format(k=keyword)
        if keyword == "new" and "class A" not in code:
            continue  # a construct signature, below
        functions, _ = _scan("typescript", code)
        assert _names("typescript", code) == [keyword], code
        assert (functions[0]["def_shape"], functions[0]["args_count"]) == ("signature", 2), code


@pytest.mark.parametrize("keyword", KEYWORDS)
def test_an_overload_signature_sits_beside_its_implementation(keyword):
    code = f"class A {{\n  {keyword}(a: string): void;\n  {keyword}(a: any) {{}}\n}}\n"
    functions, _ = _scan("typescript", code)
    assert _names("typescript", code) == [keyword, keyword]
    assert functions[0]["def_shape"] == "signature" and functions[1]["def_shape"] != "signature"


@pytest.mark.parametrize(
    "code",
    [
        "interface I {\n  new(a: number): I;\n}\n",
        "type T = {\n  new<U>(a: U): { b: U };\n};\n",
        "function f(c) {\n  x = c ?\n    void(0) : other;\n}\n",
        "function f(c) {\n  const o = {\n    a: c ?\n      typeof(c) : 1,\n  };\n}\n",
        "class A {\n  x = flag ?\n    void(0) : 1;\n}\n",
        "function f(c) { outer: {\n  x = c ?\n  await(c) : 2;\n} }\n",
        "function f(a) {\n  typeof(a);\n  void(0);\n  return(a);\n}\n",
        "interface I {\n  if(a: number): void\n}\n",
        "// interface I { if(a): void; }\nconst s = 'type T = { for(a): void; };';\n",
    ],
)
def test_text_that_is_not_a_signature_adds_no_unit(code):
    assert not {f["name"] for f in _scan("typescript", code)[0]} & {"if", "for", "new", "typeof", "void", "await"}


@pytest.mark.parametrize(
    "unit",
    [
        "class A {\n  if(a) {}\n}\n",
        "if (x) {\n}\n",
        "class A { if((((( \n",
        "class A {\n  if<<<<<<<<<<\n",
        "interface I {\n  if(a): void\n",
        "class A {\n  if(a): <<<<<<<<\n",
    ],
)
def test_the_scan_is_linear(unit):
    assert_scales_linearly(lambda n: _ts_js_keyword_methods(unit * n, "typescript"), 500, 4000)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "header",
    [
        "class A extends mix({ a: 1 }) {",
        "class A extends mix({ a: 1 }, { b: { c: 2 } }) {",
        "class A extends mix(class { x() {} }) {",
    ],
)
def test_a_class_header_with_braces_keeps_its_keyword_methods(lang, header):
    code = f"{header}\n  catch(a) {{\n    return run(a);\n  }}\n  async return(a, b) {{}}\n}}\n"
    names = _names(lang, code)
    assert sorted(n for n in names if n in KEYWORDS) == ["catch", "return"]


def test_a_typescript_header_with_braces_in_generics_and_implements():
    code = "class A<T extends { x: number }> extends B<{ y: T }> implements I {\n  if(a) {\n  }\n}\n"
    assert _names("typescript", code) == ["if"]


@pytest.mark.parametrize("lang", LANGS)
def test_a_statement_after_a_braced_expression_is_not_a_class_member(lang):
    code = "class A {}\nconst o = mix({ a: 1 })\nfunction f(a) {\n  if (a) {\n  }\n}\n"
    assert not {f["name"] for f in _scan(lang, code)[0]} & set(KEYWORDS)


@pytest.mark.parametrize(
    "header", ["if(a): () => void", "if(a): (x: number) => Promise<void>", "if(a): Array<() => void>"]
)
def test_typescript_function_typed_return_annotation(header):
    code = f"class A {{\n  {header} {{\n    return a;\n  }}\n}}\n"
    assert _names("typescript", code) == ["if"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("decorators", ["@log() ", "@a.b @c(1, 2) ", "@log() static async "])
def test_a_same_line_decorator_keeps_the_method(lang, decorators):
    code = f"class A {{\n  {decorators}if(a, b) {{\n    return run(a);\n  }}\n}}\n"
    functions, _ = _scan(lang, code)
    assert _names(lang, code) == ["if"]
    assert functions[0]["args_count"] == 2


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "header",
    [
        "class A extends mix({ a: 1 }) {",
        "class A extends mix(class { x() {} }) {",
    ],
)
def test_a_class_header_with_braces_owns_its_methods(lang, header):
    code = f"{header}\n  go(a) {{\n    return a;\n  }}\n  if(a) {{\n  }}\n}}\nfunction free(a) {{\n  return a;\n}}\n"
    functions, _ = _scan(lang, code)
    parents = {f["name"]: f.get("parent_class_name") for f in functions}
    assert parents["go"] == "A" and parents["if"] == "A"
    assert parents["free"] is None


def test_a_typescript_class_header_with_braces_in_generics_owns_its_methods():
    code = "class A<T extends { x: number }> extends B<{ y: T }> {\n  go(a: T) {\n    return a;\n  }\n}\nfunction free() {}\n"
    parents = {f["name"]: f.get("parent_class_name") for f in _scan("typescript", code)[0]}
    assert parents["go"] == "A" and parents["free"] is None


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "const o = {\n  if(a) { return run(a); },\n  go(b) { return b; }\n};\n",
        "const o = { go(b) { return b; }, catch(e) {} };\n",
        "function f() {\n  return {\n    switch(a) { return 1; }\n  };\n}\n",
        "foo({\n  a: 1,\n  while(x) { run(x); }\n});\n",
        "const o = { a: { if(a) { return 1; } } };\n",
    ],
)
def test_an_object_literal_keyword_method_is_a_unit(lang, code):
    names = _names(lang, code)
    assert any(n in names for n in ("if", "catch", "switch", "while")), names


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "const o = { a: foo(1, function(x) { run(x); }) };\n",
        "switch (k) {\n  case 1: {\n    if (a) { run(a); }\n    break;\n  }\n}\n",
        "function f() {\n  if (a) {\n    for (b) { run(); }\n  }\n}\n",
        "function f() { outer: {\n if (a) { run(); }\n } }\n",
        "const o = { a: [1, function(x) { run(x); }] };\n",
    ],
)
def test_a_statement_or_nested_expression_is_not_a_literal_member(lang, code):
    names = _names(lang, code)
    assert not set(names) & {"if", "for", "function", "while"}, names


@pytest.mark.parametrize("lang", LANGS)
def test_an_object_literal_member_reads_its_own_args_and_calls(lang):
    code = "const o = {\n  if(a, b) {\n    return run(a);\n  }\n};\n"
    functions, _ = _scan(lang, code)
    assert _names(lang, code) == ["if"]
    assert functions[0]["args_count"] == 2
    assert functions[0]["calls_out_to"] == ["run"]


# #10124: headers whose braces are followed by text the old guess did not know, or that run past its 500 characters
BRACED_HEADERS = [
    "class A extends mix({ a: 1 }).Base {",
    "class A extends (x || {} || y) {",
    "class A extends (c ? {} : B) {",
    "class A extends f({ a: 1 } as any) {",
    "class A extends mix({ go2() { run(); } }) {",
    "class A extends B<{ a: 1 } | null> {",
    "class A extends B<{ a: 1 }[]> {",
    "class A<T extends { x: number; y: string }> {",
    "class A extends (a < b ? X : Y) {",
    "class A extends mix({ a: n < 1 }) {",
    "class A extends mix(1 << 2) {",
    "class A extends mix({\n  a: 1,\n  b: 2\n}) {",
    "class A extends mix({ " + ", ".join(f"k{i}: {i}" for i in range(80)) + " }) {",
]


@pytest.mark.parametrize("lang", LANGS)
def test_every_braced_header_keeps_and_owns_its_keyword_method(lang):
    for header in BRACED_HEADERS:
        code = f"{header}\n  if(a) {{\n    return a;\n  }}\n}}\nfunction free(z) {{\n  return z;\n}}\n"
        parents = {f["name"]: f.get("parent_class_name") for f in _scan(lang, code)[0]}
        assert parents.get("if", "missing") == "A", header
        assert parents["free"] is None, header


@pytest.mark.parametrize("lang", LANGS)
def test_an_anonymous_class_expression_with_a_braced_header_keeps_its_keyword_method(lang):
    assert "if" in _names(lang, "const A = class extends (x || {}) {\n  if(a) {\n  }\n};\n")


def test_a_braced_header_does_not_make_a_javascript_method_a_branch():
    def branches(header: str) -> int:
        code = f"{header}\n  if(a) {{\n    return a;\n  }}\n}}\n"
        return StructuralExtractor("javascript", LANGUAGE_DEFINITIONS).splice(code, "")["equations"]["branch"]

    for header in BRACED_HEADERS:
        # a ternary in the header is a real decision; the method is not
        assert branches(header) == int(" ? " in header), header


def test_an_interface_header_with_braces_keeps_its_keyword_signature():
    for header in ("interface I<T = { a: 1 } | null> {", "interface I extends J<{ a: 1 }[]> {"):
        assert _names("typescript", f"{header}\n  if(a: number): void;\n}}\n") == ["if"], header


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "const v = (<p>pick a class today</p>)\nfunction f(a) {\n  if (a) {\n  }\n}\n",
        "function g() {\n  h(<p>a class apart</p>)\n}\nfunction f(a) {\n  if (a) {\n  }\n}\n",
        "declare class A;\n{\n  if (a) {\n  }\n}\n",
    ],
)
def test_a_class_word_that_opens_no_body_does_not_reach_a_later_block(lang, code):
    assert not {f["name"] for f in _scan(lang, code)[0]} & set(KEYWORDS)


def test_unclosed_class_headers_stay_linear():
    assert_scales_linearly(lambda n: _ts_js_keyword_methods("class A<( if(a) {} " * n, "typescript"), 500, 4000)


# #10124: the file-level `args` count holds the keyword-named method headers too
def _args(lang: str, code: str) -> int:
    return StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["equations"]["args"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("keyword", KEYWORDS)
@pytest.mark.parametrize(
    "body",
    [
        "  {k}(a, b) {{\n    return a;\n  }}\n",
        "  go(a) {{\n  }}\n  {k}(a, b) {{\n  }}\n",
        "  static async {k}(a, b) {{\n  }}\n",
        "  @log() {k}(a, b) {{\n  }}\n",
    ],
)
def test_file_args_counts_a_keyword_method(lang, keyword, body):
    code = "class A {\n" + body.format(k=keyword) + "}\n"
    assert _args(lang, code) == _scan(lang, code)[1] == len(_names(lang, code))


@pytest.mark.parametrize("lang", LANGS)
def test_file_args_counts_a_one_line_class_and_does_not_double_count(lang):
    assert _args(lang, "class A { if(a) { return a; } while(a) {} }\n") == 2
    assert _args(lang, "class A {\n  with(a) {}\n  get(a) {}\n}\n") == 2


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "function go(a) {\n  if (a) {\n  }\n  while (a) {\n  }\n}\n",
        "class A {\n  static {\n    if (x) {\n    }\n  }\n}\n",
        "class A {\n  go() {\n    return 'if(a) {}';\n  }\n}\n",
    ],
)
def test_file_args_ignores_statements(lang, code):
    assert _args(lang, code) == _scan(lang, code)[1]


# #10124: the file-level `args` count agrees with the unit list on the shapes the sibling slices fixed
_ARGS_SIBLING_SHAPES = [
    ("javascript", "const o = {\n  if(a, b) {},\n  go(a) {}\n};\n", 2),
    ("typescript", "const o = {\n  if(a, b) {},\n  go(a) {}\n};\n", 2),
    ("typescript", "interface I {\n  if(a: number, b: number): void;\n  go(a): void;\n}\n", 2),
    ("typescript", "type T = {\n  while(a: number): void;\n};\n", 1),
    ("javascript", "class A extends B<{ x: 1 }> {\n  if(a, b) {}\n}\n", 1),
    ("typescript", "class A extends B<{ x: 1 }> {\n  if(a, b) {}\n}\n", 1),
    ("typescript", "class A {\n  if(a, b): (x: number) => void {}\n}\n", 1),
    ("javascript", "class A {\n  @d() if(a, b) {}\n}\n", 1),
    ("typescript", "class A {\n  @d() if(a, b) {}\n}\n", 1),
]


@pytest.mark.parametrize(("lang", "code", "expected"), _ARGS_SIBLING_SHAPES)
def test_file_args_agrees_with_units_on_sibling_shapes(lang, code, expected):
    assert _args(lang, code) == _scan(lang, code)[1] == expected
