"""#9328: `T x(args);` calls T's constructor; the most vexing parse `T x(U);` declares a function and calls nothing."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(stmt):
    src = "struct Foo {};\nvoid run(int unit) {\n  " + stmt + "\n}\n"
    out = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(src, "")
    return next(f for f in out["functions"] if f["name"] == "run").get("calls_out_to")


@pytest.mark.parametrize(
    "stmt",
    [
        "Foo a(unit);",
        "Foo a(unit, 2);",
        "Foo a(1);",
        "Foo a(x.y());",
        "Foo a(new Bar);",
        "Foo a(Bar::value);",
        "Foo a(x * y);",
        "Foo a(sizeof(int));",
        "Foo a(static_cast<int>(u));",
        "Foo a(int(u));",
        "ns::Foo a(unit);",
        "std::vector<int> a(10);",
    ],
)
def test_constructor_arguments_stay_a_call_to_the_type(stmt):
    assert _calls(stmt)[0] in ("Foo", "vector")


@pytest.mark.parametrize(
    "stmt",
    [
        "Foo a();",
        "Foo a(int);",
        "Foo a(unsigned long);",
        "Foo a(void);",
        "Foo a(Bar b);",
        "Foo a(Bar b, int c);",
        "Foo a(const Bar&);",
        "Foo a(Bar*);",
        "Foo a(Bar&&);",
        "Foo a(std::string s);",
        "Foo a(std::vector<int> v);",
        "Foo a(const Bar& b);",
    ],
)
def test_a_parameter_list_is_a_function_declaration_and_no_call(stmt):
    assert "Foo" not in _calls(stmt)
