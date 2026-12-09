"""#10124: a javascript / typescript control statement on its own line is not a unit; the same name as a member is."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _ts_js_drop_statements
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly

LANGS = ("javascript", "typescript")

STATEMENTS = {
    "catch": "try {\n}\ncatch(e) {\n  run(e);\n}\n",
    "catch-allman": "try\n{\n}\ncatch(e)\n{\n  run(e);\n}\n",
    "catch-allman-spaced": "try\n{\n}\ncatch (e)\n{\n  run(e);\n}\n",
    "catch-typed": "try {\n}\ncatch(e: unknown)\n{\n  run(e);\n}\n",
    "catch-destructured-default": "try {\n}\ncatch({ a = g() }) {\n  run(a);\n}\n",
    "with": "with(o) {\n  run(o);\n}\n",
    "return": "return(x)\n{\n  run(x);\n}\n",
    "throw": "throw(x)\n{\n  run(x);\n}\n",
    "case": "switch (k) {\n  case(A): {\n    run(k);\n  }\n  case (B): {\n  }\n  case (f(C)): {}\n}\n",
    "await": "await(x)\n{\n  run(x);\n}\n",
    "void": "void(x)\n{\n  run(x);\n}\n",
    "yield": "yield(x)\n{\n  run(x);\n}\n",
    "else": "else(a) {\n  run(a);\n}\n",
    "do": "do(x)\n{\n  run(x);\n}\n",
}

NAMES = ["catch", "return", "throw", "with", "case", "do", "else", "await", "void", "yield"]

MEMBERS = {
    "class": "class A {{\n  {n}(a) {{\n  }}\n}}\n",
    "class-allman": "class A\n{{\n  {n}(a)\n  {{\n  }}\n}}\n",
    "class-after-method": "class A {{\n  one() {{\n  }}\n  {n}(a) {{\n  }}\n}}\n",
    "class-static": "class A {{\n  static {n}(a) {{\n  }}\n}}\n",
    "literal": "const o = {{\n  {n}(a) {{\n  }},\n}};\n",
}

# Literals the keyword-method pass does not recognise: only the func_start rule finds a member there, so the
# statement filter must not drop what the rule matches.
RULE_ONLY_LITERALS = {
    "after-or": "const o = given || {{\n  {n}(a) {{\n  }},\n}};\n",
    "after-and": "const o = given && {{\n  {n}(a) {{\n  }},\n}};\n",
    "ternary": "const o = c ? d : {{\n  {n}(a) {{\n  }},\n}};\n",
}

TS_MEMBERS = {
    "class-generic": "class A {{\n  {n}<T = never>(a: T): Promise<T> {{\n  }}\n}}\n",
    "interface": "interface A {{\n  {n}(a): void;\n}}\n",
    "type-literal": "type A = {{\n  {n}(a): void;\n}};\n",
}


def _wrap(where: str, body: str) -> str:
    if where == "function":
        return f"function outer(k) {{\n{body}}}\n"
    if where == "nested-block":
        return f"function outer(k) {{\n  if (k) {{\n{body}  }}\n}}\n"
    return body


def _scan(lang: str, code: str) -> tuple[list[dict], dict]:
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    functions = [f for f in out["functions"] if f["name"] != "__global_context__"]
    assert out["equations"]["func_start"] == len(functions), (out["equations"], functions)  # #2753
    return functions, out["equations"]


@pytest.mark.parametrize("where", ["top", "function", "nested-block"])
@pytest.mark.parametrize("statement", STATEMENTS)
@pytest.mark.parametrize("lang", LANGS)
def test_control_statement_is_not_a_unit(lang, statement, where):
    functions, equations = _scan(lang, _wrap(where, STATEMENTS[statement]))
    outer = [] if where == "top" else ["outer"]
    assert [f["name"] for f in functions] == outer
    assert equations.get("args", 0) == len(outer)
    if outer and "run(" in STATEMENTS[statement]:
        assert "run" in functions[0]["calls_out_to"]


@pytest.mark.parametrize("shape", MEMBERS)
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("lang", LANGS)
def test_member_with_a_statement_name_stays_a_unit(lang, name, shape):
    functions, _ = _scan(lang, MEMBERS[shape].format(n=name))
    assert name in [f["name"] for f in functions]


@pytest.mark.parametrize("shape", RULE_ONLY_LITERALS)
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("lang", LANGS)
def test_filter_keeps_what_the_rule_matches_in_a_literal(lang, name, shape):
    code = RULE_ONLY_LITERALS[shape].format(n=name)
    matches = list(LANGUAGE_DEFINITIONS[lang]["rules"]["func_start"].finditer(code))
    assert _ts_js_drop_statements(matches, code, lang) == matches


@pytest.mark.parametrize("shape", TS_MEMBERS)
@pytest.mark.parametrize("name", NAMES)
def test_typescript_member_forms_stay_units(name, shape):
    functions, _ = _scan("typescript", TS_MEMBERS[shape].format(n=name))
    assert name in [f["name"] for f in functions]


@pytest.mark.parametrize("lang", LANGS)
def test_cost_is_linear(lang):
    func_start = LANGUAGE_DEFINITIONS[lang]["rules"]["func_start"]

    def run(n: int) -> None:
        code = "function f() {\n" + "  case (A): {\n  }\n" * n + "}\n"
        _ts_js_drop_statements(list(func_start.finditer(code)), code, lang)

    assert_scales_linearly(run, 2000, 16000, what="statement filter")
