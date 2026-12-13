"""
#9328: a lone scope-delimiter macro line before a definition is not that definition's return type.

fmt closes its namespace with `FMT_END_NAMESPACE` (no `;`) right before a gtest `TEST(suite, name) {`. The generic
`func_start` branch read the macro as a return type and `TEST` as the name, so ~20 test bodies were units named
`TEST`; `FMT_BEGIN_EXPORT` before a doc comment and `inline auto gmtime(...)` made the unit start at the macro line.
Both left the call-graph reference's caller unmapped (`caller_unmapped`). Driven through `splice()`, the scan path.
"""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _functions(code: str) -> dict[str, dict]:
    found = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in found}


@pytest.mark.parametrize(
    "macro",
    [
        "FMT_END_NAMESPACE",
        "FMT_BEGIN_NAMESPACE",
        "FMT_BEGIN_EXPORT",
        "FMT_END_EXPORT",
        "G_END_DECLS",
        "QT_BEGIN_NAMESPACE",
        "EXTERN_C_BEGIN",
        "FMT_END_NAMESPACE()",
        "FMT_END_NAMESPACE   ",
    ],
)
def test_a_test_macro_after_a_scope_macro_is_named_by_its_second_argument(macro):
    functions = _functions(f"{macro}\n\nTEST(compile_test, format_default) {{\n  go(1);\n}}\n")
    assert list(functions) == ["format_default"]
    assert functions["format_default"]["start_line"] == 3
    assert "go" in functions["format_default"]["calls_out_to"]


def test_a_definition_after_a_scope_macro_starts_at_its_own_line():
    code = "FMT_BEGIN_EXPORT\n\n/** Doc. */\ninline auto gmtime(long t) -> int {\n  return call(t);\n}\n"
    functions = _functions(code)
    assert list(functions) == ["gmtime"]
    assert functions["gmtime"]["start_line"] == 4


def test_every_test_after_a_closing_macro_is_named():
    code = (
        "TEST(a, one) { go(1); }\n"
        "FMT_BEGIN_NAMESPACE\nstruct S {};\nFMT_END_NAMESPACE\n"
        "TEST(a, two) { go(2); }\n"
        "FMT_END_NAMESPACE\nTEST(a, three) { go(3); }\n"
    )
    assert {"one", "two", "three"} <= set(_functions(code))
    assert "TEST" not in _functions(code)


@pytest.mark.parametrize("ret", ["HRESULT", "BOOL\nWINAPI", "NTSTATUS", "PyObject"])
def test_an_all_caps_return_type_line_is_still_a_return_type(ret):
    functions = _functions(f"{ret}\nDoThing(int x)\n{{\n  go(x);\n}}\n")
    assert "DoThing" in functions
    assert functions["DoThing"]["start_line"] == 1


def test_a_lowercase_line_before_a_definition_is_unchanged():
    functions = _functions("static int\nrun(int x)\n{\n  go(x);\n}\n")
    assert functions["run"]["start_line"] == 1


def test_a_long_run_of_scope_macro_lines_is_bounded():
    code = "FMT_END_NAMESPACE\n" * 5000 + "void f() { go(); }\n"
    assert "f" in _functions(code)
    assert_cpu_below(lambda: _functions(code), 10, repeats=1, what="5000 scope-macro lines")
