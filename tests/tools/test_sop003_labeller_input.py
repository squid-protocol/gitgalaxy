"""The frozen SOP-003 labeller input: whole span, imports, enclosing class, nothing else (#8863)."""

from __future__ import annotations

import sop003_labeller_input as li

SRC = """import os
from re import match


class Outer:
    @staticmethod
    @cached
    def f(x):
        def inner():
            return match("a", x)
        return os.getcwd() + inner()
"""


def test_the_input_is_the_whole_span_with_decorators_nested_defs_imports_and_the_class():
    out = li.render(SRC, "f", start=8, alias_start=6)
    t = out["text"]
    assert out["first_line"] == 6 and out["last_line"] == 11  # decorators through the last line
    assert "    6      @staticmethod" in t and "    9      def f(x):" not in t.replace(
        "   8      def f(x):", ""
    )  # the def line is line 8
    assert "def inner():" in t and "return match" in t  # nested definition included, as the parser oracle counts it
    assert "    1  import os" in t and "    2  from re import match" in t
    assert "    5  class Outer:" in t
    assert out["renderer"] == li.RENDERER_VERSION


def test_the_def_line_or_the_decorator_line_finds_the_function_and_a_missing_one_is_none():
    assert li.render(SRC, "f", start=6, alias_start=6)["first_line"] == 6  # reached by the decorator line
    assert li.render(SRC, "f", start=99, alias_start=None) is None


def test_the_input_never_names_a_family_or_a_score():
    t = li.render(SRC, "f", start=8)["text"].lower()
    assert not any(w in t for w in ("recall", "precision", "oracle", "engine", "family", "score"))
