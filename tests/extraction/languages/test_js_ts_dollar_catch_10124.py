"""#10124: `$`-named methods are units in JS/TS; a TS own-line `catch(e) {` statement is not."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

LANGS = ("javascript", "typescript")


def _names(lang: str, code: str) -> list[str]:
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    names = [f["name"] for f in out["functions"] if f["name"] != "__global_context__"]
    assert out["equations"]["func_start"] == len(names), (out["equations"]["func_start"], names)
    return names


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("name", ["$", "$$", "$x", "$emit", "jQuery", "jQueryUI"])
@pytest.mark.parametrize("prefix", ["", "static ", "async ", "get ", "set "])
def test_dollar_and_jquery_named_class_method_is_a_unit(lang, name, prefix):
    code = f"class A {{\n  {prefix}{name}(a) {{\n    return a;\n  }}\n}}\n"
    assert _names(lang, code) == [name]


@pytest.mark.parametrize("lang", LANGS)
def test_dollar_call_statements_are_not_units(lang):
    code = (
        "function f() {\n  $('#a').on('click', go);\n  $(function () {\n    go();\n  });\n  $x(1);\n  jQuery(2);\n}\n"
    )
    assert _names(lang, code) == ["f"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "stmt",
    ["  }\n  catch(e) {", "  } catch(e) {", "  } catch (e) {", "  }\n  catch(e: unknown) {"],
)
def test_catch_clause_is_not_a_unit(lang, stmt):
    if lang == "javascript" and ": unknown" in stmt:
        pytest.skip("type annotation is TypeScript")
    code = f"function f() {{\n  try {{\n    x();\n{stmt}\n    y(e);\n  }}\n}}\n"
    assert _names(lang, code) == ["f"]


@pytest.mark.parametrize("lang", LANGS)
def test_catch_class_method_is_still_a_unit(lang):
    assert _names(lang, "class A {\n  catch(a) {\n    return a;\n  }\n}\n") == ["catch"]


def test_ts_catch_signatures_are_still_units():
    code = "interface P {\n  catch<T>(f: (e: Error) => T): P;\n  catch(e: Error): void;\n}\n"
    assert _names("typescript", code) == ["catch", "catch"]
