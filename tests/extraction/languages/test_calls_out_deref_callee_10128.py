"""#10128: a call through a dereferenced pointer, `(*name)(..)`, is a call in the C family.

The pointer holds what it holds, so a bare name carries `VARIABLE_QUALIFIER` and the resolver links no unit of that
name. A function-pointer declarator, a cast and an array dereference call nothing.
"""

import pytest

from gitgalaxy.core.c_pointer_calls import VARIABLE_QUALIFIER
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGS = ["c", "cpp", "objective-c"]


def _unit(lang: str, body: str) -> dict:
    code = "void caller(int a) {\n" + body + "\n}\n"
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "caller")


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "statement",
    [
        "(*target)();",
        "(**target)(a);",
        "( * target ) (a);",
        "if (a) (*target)();",
        "a = (*target)(a);",
        "return (*target)(a);",
        "if ((*target)(a)) { }",
        "if (a) { } else (*target)(a);",
        "a = a && (*target)(a);",
        "a = 1 + (*target)(a);",
        "(void) (*target)(a);",
        "a = 1;\n    (*target)\n        (a);",
        "(*target)((int) a);",
        "(*target)(constant);",
    ],
)
def test_a_call_through_a_pointer_is_a_variable_call(lang, statement):
    unit = _unit(lang, statement)
    assert "target" in unit["calls_out_to"]
    assert unit["calls_out_qualifiers"]["target"] == [VARIABLE_QUALIFIER]


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "statement",
    [
        "(*tp->target)(a);",
        "(*s.target)(a);",
        "a = (*x->y.target)(a);",
        "a = (*Py_TYPE(a)->tp_as_number->target)(a);",
        "(*table[a].target)(a);",
    ],
)
def test_a_member_pointer_call_keeps_its_receiver(lang, statement):
    unit = _unit(lang, statement)
    assert "target" in unit["calls_out_to"]
    assert unit["calls_out_qualifiers"]["target"] != [VARIABLE_QUALIFIER]


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "statement",
    [
        "void (*target)(int);",
        "void (*target)(void) = 0;",
        "static PyObject *(*target)(int);",
        "typedef int (*target)(char);",
        "unsigned long (**target)(struct s *);",
        "int (*first)(int), (*target)(int);",
        "int &(*target)(int);",
        "DECL(int) (*target)(void);",
        "DECL(int) (*target)(const char *);",
        "a = ((target_t) (a >> 1));",
        "a = (*target)[a];",
        "a = (*target).size;",
        "a = (*this)(a);",
        "a = sizeof(int (*)(void));",
        'puts("(*target)()"); // (*target)()',
        "/* a = (*target)(); */",
    ],
)
def test_a_declarator_or_cast_calls_nothing(lang, statement):
    calls = _unit(lang, statement)["calls_out_to"]
    assert "target" not in calls
    assert "this" not in calls


@pytest.mark.parametrize("lang", _LANGS)
def test_a_function_pointer_parameter_is_no_call(lang):
    code = "void caller(int a, void (*target)(int)) {\n    a = 1;\n}\n"
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    assert "target" not in functions[0]["calls_out_to"]


def test_a_language_without_the_flag_is_unchanged():
    assert "calls_out_deref_callees" not in LANGUAGE_DEFINITIONS["java"]
