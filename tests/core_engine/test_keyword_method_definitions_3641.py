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


@pytest.mark.parametrize("lang", LANGS)
def test_a_signature_without_a_body_is_not_added(lang):
    assert _ts_js_keyword_methods("declare class A {\n  if(a: number): void;\n}\n", lang) == []


@pytest.mark.parametrize(
    "unit",
    [
        "class A {\n  if(a) {}\n}\n",
        "if (x) {\n}\n",
        "class A { if((((( \n",
        "class A {\n  if<<<<<<<<<<\n",
    ],
)
def test_the_scan_is_linear(unit):
    assert_scales_linearly(lambda n: _ts_js_keyword_methods(unit * n, "typescript"), 500, 4000)
