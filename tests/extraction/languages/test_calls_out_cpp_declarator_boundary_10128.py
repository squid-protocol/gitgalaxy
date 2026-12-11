"""
#10128 (slice of the comparison ledger's confirmed cpp defects): where a C++ declarator and a constructor
initializer list start and end.

A templated or line-wrapped qualifier made the variable name a callee (`std::vector<int>::iterator it(` -> `it`); a
statement macro written without `;` was read as the type of the call after it, so the call was lost; a `{` inside the
parentheses of an initializer entry ended the initializer span, so later members read as calls.
"""

import pytest

from gitgalaxy.core.call_resolver import INIT_LIST_QUALIFIER
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _units(code: str) -> dict:
    functions = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in functions}


def _calls(body: str) -> list[str]:
    return _units("void f(int a) {\n" + body + "\n}\n")["f"]["calls_out_to"]


@pytest.mark.parametrize(
    "declaration",
    [
        "std::vector<int>::iterator it(v.begin());",
        "std::map<K, std::vector<int>>::const_iterator it(v.begin());",
        "typename Box<T>::Item it(v.begin());",
        "ns::\n    Item it(v.begin());",
        "Storage<std::pair<int, int>,\n        ns::Bytes>::Item\n    it(v.begin());",
        "Storage<T>::Item* it(v.begin());",
        "::Item it(v.begin());",
    ],
)
def test_a_qualified_type_does_not_make_the_variable_a_callee(declaration):
    calls = _calls(declaration)
    assert "it" not in calls
    assert "begin" in calls


@pytest.mark.parametrize(
    "statement",
    [
        "return ns::\n    go(a);",
        "a = ns::go(a);",
        "Box<int>::go(a);",
        "return ::g_sides && go(a);",
        "return ::ready && ::other && go(a);",
    ],
)
def test_a_qualified_call_stays_a_call(statement):
    assert "go" in _calls(statement)


@pytest.mark.parametrize(
    ("statement", "callee"),
    [
        ("ERR_THREAD_GUARD\n    EXTRACT_PARAM_OR_FAIL(a);", "EXTRACT_PARAM_OR_FAIL"),
        ("OBJ_DEBUG_LOCK\n    emit_signal(a);", "emit_signal"),
        ("OBJ_DEBUG_LOCK\n\n    target.emit_signal(a);", "emit_signal"),
    ],
)
def test_a_statement_macro_is_not_the_type_of_the_next_call(statement, callee):
    calls = _calls(statement)
    assert callee in calls
    assert "OBJ_DEBUG_LOCK" not in calls
    assert "ERR_THREAD_GUARD" not in calls


@pytest.mark.parametrize(
    ("statement", "type_name"), [("LOCK_GUARD guard(a);", "LOCK_GUARD"), ("HWND\n    handle(a);", "HWND")]
)
def test_a_declaration_with_a_capitalised_type_is_unchanged(statement, type_name):
    assert _calls(statement) == [type_name]


@pytest.mark.parametrize("argument", ["{ 1, 2 }", "[this]() { go(); }"])
def test_a_brace_inside_an_entrys_parentheses_does_not_end_the_initializer_list(argument):
    code = "Zone::Zone(int n)\n: observer(" + argument + "),\n  second(n),\n  third(n)\n{\n    start(n);\n}\n"
    qualifiers = _units(code)["Zone::Zone"]["calls_out_qualifiers"]
    assert qualifiers["second"] == [INIT_LIST_QUALIFIER]
    assert qualifiers["third"] == [INIT_LIST_QUALIFIER]
    assert INIT_LIST_QUALIFIER not in qualifiers["start"]
