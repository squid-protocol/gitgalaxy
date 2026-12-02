"""#9328: a unit named by a test macro (`TEST(chrono, weekday) {`) makes calls but is never called by that name.

Read as an ordinary free function it shadowed the real `weekday` in its own file (`fmt::weekday(6)` resolved to
nothing) and received links from other callers. A same-named call in its body was dropped as recursion.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.call_resolver import C_MACRO_NAMED_SHAPE, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_HEADER = """#pragma once
namespace fmt {
inline int weekday(int d) {
  return d;
}
}
"""

_SRC = """#include "w.h"
TEST(chrono_test, weekday) {
  auto d = fmt::weekday(6);
}
void other() {
  weekday(1);
}
"""


def _units(code: str, lang: str = "cpp") -> dict[str, dict]:
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {f["name"]: f for f in res["functions"]}


@pytest.mark.parametrize(
    "opener, name",
    [
        ("TEST(suite, plain)", "plain"),
        ("TEST_F(Fixture, with_fixture)", "with_fixture"),
        ("TEST_P(Fixture, parameterised)", "parameterised"),
        ("TYPED_TEST(Fixture, typed)", "typed"),
        ("TYPED_TEST_P(Fixture, typed_p)", "typed_p"),
        ("BOOST_AUTO_TEST_CASE(boost_case)", "boost_case"),
        # the unit takes the last argument here; it must not shadow the fixture class either
        ("BOOST_FIXTURE_TEST_CASE(boost_fixture, Fixture)", "Fixture"),
        ("TEST_METHOD(method_case)", "method_case"),
    ],
)
def test_a_test_macro_unit_is_marked_as_macro_named(opener, name):
    units = _units(opener + " {\n  run();\n}\n")
    assert units[name].get("def_shape") == C_MACRO_NAMED_SHAPE


def test_c_test_macro_unit_is_marked():
    units = _units("TEST(group, c_case) {\n  run();\n}\n", "c")
    assert units["c_case"].get("def_shape") == C_MACRO_NAMED_SHAPE


@pytest.mark.parametrize(
    "code, name",
    [
        ("inline bool EE_PLATFORM_TEST(int flags) {\n  return flags;\n}\n", "EE_PLATFORM_TEST"),
        ("int TESTS_run(int n) {\n  return TESTS_run(n - 1);\n}\n", "TESTS_run"),
        ("void plain_helper(int n) {\n  run(n);\n}\n", "plain_helper"),
    ],
)
def test_an_ordinary_function_is_not_marked(code, name):
    assert _units(code)[name].get("def_shape") != C_MACRO_NAMED_SHAPE


def _sites() -> list[dict]:
    parsed = []
    for path, code in {"src/w.h": _HEADER, "src/w-test.cc": _SRC}.items():
        res = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(code, "")
        res["path"] = path
        res["lang_id"] = "cpp"
        parsed.append(res)
    sites, _ = resolve_calls(parsed, [{"src": "src/w-test.cc", "dst": "src/w.h"}])
    return sites


@pytest.mark.parametrize("caller", ["weekday", "other"])
def test_calls_reach_the_real_function_not_the_test_unit(caller):
    (row,) = [s for s in _sites() if s["src_name"] == caller and s["callee"] == "weekday"]
    assert row["dst_path"] == "src/w.h"
