"""#11127: ruby calls outside a `def` and after `&.`; Solidity casts to a contract type (#10711)."""

from __future__ import annotations

import pytest

from gitgalaxy.core.call_resolver import CAST_QUALIFIER, INIT_LIST_QUALIFIER, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor, _call_qualifier, _qualifier_separators
from gitgalaxy.core.ruby_endless import module_text
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _units(lang: str, code: str, path: str) -> list[dict]:
    return StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, path)["functions"]


def _calls(code: str) -> set[str]:
    return {c for u in _units("ruby", code, "app.rb") for c in u.get("calls_out_to") or []}


@pytest.mark.parametrize(
    "code",
    [
        "class App\n  assist(1)\n\n  def run\n    2\n  end\nend\n",
        "module App\n  assist 1\nend\n",
        "class App\n  LIMIT = assist(1)\nend\n",
    ],
)
def test_a_class_body_call_is_recorded(code: str) -> None:
    assert "assist" in _calls(code)


def test_a_computed_define_method_body_is_not_the_modules() -> None:
    code = "class App\n  define_method(name) do |x|\n    assist(x)\n  end\nend\n"
    assert "assist" not in _calls(code)
    assert "assist" not in module_text(code)
    assert module_text(code).count("\n") == code.count("\n")


@pytest.mark.parametrize(
    "lang, text, expected",
    [
        ("ruby", "helper&.assist(", "helper"),
        ("crystal", "helper&.assist(", "helper"),
        # Crystal's block shorthand names no receiver
        ("crystal", "items.map &.assist(", "<expr>"),
    ],
)
def test_the_safe_navigation_receiver(lang: str, text: str, expected: str) -> None:
    found = _call_qualifier(text, text.index("assist"), _qualifier_separators(lang), True)
    assert found == expected


_HELPER = "contract Helper {\n    function run() public {}\n}\n"


def _solidity(body: str) -> tuple[dict, list[str]]:
    main = f'import "./Helper.sol";\n\ncontract Main {{\n    function go(address a) public {{\n        {body}\n    }}\n}}\n'
    files = [
        {
            "path": path,
            "lang_id": "solidity",
            **StructuralExtractor("solidity", LANGUAGE_DEFINITIONS).splice(code, path),
        }
        for path, code in (("Main.sol", main), ("Helper.sol", _HELPER))
    ]
    resolve_calls(files)
    go = next(u for u in files[0]["functions"] if u["name"] == "go")
    return go, list(go.get("calls_out_to") or [])


def test_the_detector_marks_a_possible_cast_and_not_a_new() -> None:
    cast, new = (
        _units("solidity", f"contract M {{\n    function go(address a) public {{ {body} }}\n}}\n", "M.sol")
        for body in ("Helper(a);", "new Helper();")
    )
    assert CAST_QUALIFIER in str([u.get("calls_out_qualifiers") for u in cast])
    assert CAST_QUALIFIER not in str([u.get("calls_out_qualifiers") for u in new])


@pytest.mark.parametrize("body, kept", [("Helper(a).run();", False), ("new Helper(); Helper(a).run();", True)])
def test_a_cast_to_a_contract_is_no_call_and_a_new_still_is(body: str, kept: bool) -> None:
    unit, calls = _solidity(body)
    assert ("Helper" in calls) is kept
    assert "run" in calls
    marks = str(unit.get("calls_out_qualifiers"))
    assert CAST_QUALIFIER not in marks and INIT_LIST_QUALIFIER not in marks


def test_a_bodiless_declaration_is_not_a_cast_of_its_own_name() -> None:
    code = "abstract contract G {\n    function CLOCK_MODE() public view virtual returns (string memory);\n}\n"
    units = _units("solidity", code, "G.sol")
    assert CAST_QUALIFIER not in str([u.get("calls_out_qualifiers") for u in units])
