"""#10709: a Lua `name = function(...)` binding is a unit named for the variable, so its calls belong to it."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _functions(code: str) -> dict:
    stream = _PRISM.split_streams(code, "lua")["code_stream"]
    res = StructuralExtractor("lua", LANGUAGE_DEFINITIONS).splice(stream, "", raw_content=code)
    return {f["name"]: f for f in res["functions"]}


@pytest.mark.parametrize(
    "head, name",
    [
        ("local go = function()", "go"),
        ("go = function()", "go"),
        ("M.go = function(a, b)", "M.go"),
        ("local go = function (a)", "go"),
    ],
)
def test_assigned_anonymous_function_owns_its_calls(head, name):
    fns = _functions("local function helper()\n  return 1\nend\n\n" + head + "\n  return helper()\nend\n")
    assert name in fns
    assert "helper" in fns[name]["calls_out_to"]


def test_a_string_holding_the_binding_is_not_a_unit():
    fns = _functions('local function helper()\n  return 1\nend\n\nlocal s = "go = function()"\nreturn s\n')
    assert "go" not in fns
