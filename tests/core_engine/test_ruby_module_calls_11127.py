"""#11127: ruby calls outside a `def` and after `&.`."""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _call_qualifier, _qualifier_separators, _ruby_module_text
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
    assert "assist" not in _ruby_module_text(code)
    assert _ruby_module_text(code).count("\n") == code.count("\n")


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
