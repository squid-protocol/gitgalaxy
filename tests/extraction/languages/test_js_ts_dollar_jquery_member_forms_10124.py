"""#10124 (c:eaf07d7b): `$` / `jQuery` member forms follow the calls_out contract in JS and TS.

A `$.each(a, function() {` call statement is not a unit, a `$.fn.x = function` assignment is, and a member call
is named by its member (`$.ajax(` calls `ajax`) while a bare `$(` / `jQuery(` calls the whole name.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

LANGS = ("javascript", "typescript")


def _units(lang: str, code: str) -> dict[str, list[str]]:
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {f["name"]: f.get("calls_out_to") or [] for f in out["functions"] if f["name"] != "__global_context__"}


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("head", ["$.each(a, function() {", "jQuery.each(b, () => {", "$.when(a).then(function() {"])
def test_member_call_with_inline_callback_is_not_a_unit(lang, head):
    code = f"function f() {{\n  {head}\n    go();\n  }});\n}}\n"
    assert list(_units(lang, code)) == ["f"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("target", ["$.fn.plugin", "jQuery.fn.other"])
def test_fn_assignment_is_a_unit(lang, target):
    code = f"{target} = function(a) {{\n  return a;\n}};\n"
    assert list(_units(lang, code)) == [target.rsplit(".", 1)[1]]


@pytest.mark.parametrize("lang", LANGS)
def test_member_calls_name_the_member_and_bare_calls_the_whole_name(lang):
    code = "function f() {\n  $.ajax(u);\n  jQuery.extend(a, b);\n  $('#a').hide();\n  jQuery(x).show();\n}\n"
    callees = _units(lang, code)["f"]
    assert {"ajax", "extend", "hide", "show", "$", "jQuery"} <= set(callees)
    assert "fn" not in callees
