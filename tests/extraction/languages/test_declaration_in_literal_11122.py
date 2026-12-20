# ruff: noqa: S101
"""#11122: a `class` / `fun` / `defmodule` / `def` written inside a string, raw string or heredoc declares nothing.

Kotlin and Elixir: each literal form must give the same file-level `class_start` and `func_start` count as the same
file with the literal body replaced by prose, and a real declaration after the literal still counts.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

# lang -> (templates with {sig}, the declaration text, a real declaration appended after the literal)
FORMS = {
    "kotlin": (
        [
            'fun a() {{\n  val t = """\n   {sig}\n   """\n}}\n',
            'fun a() {{\n  val t = """{sig}"""\n}}\n',
            'fun a() {{\n  val t = "{sig}"\n}}\n',
        ],
        "class Inner(val x: Int)\nfun inner(x: Int) = x",
        "class Real(val y: Int)\nfun real(y: Int) = y\n",
    ),
    "elixir": (
        [
            'defmodule A do\n  @moduledoc """\n  {sig}\n  """\n  def a, do: 1\nend\n',
            'defmodule A do\n  @doc """\n  {sig}\n  """\n  def a, do: 1\nend\n',
            "defmodule A do\n  @moduledoc '''\n  {sig}\n  '''\n  def a, do: 1\nend\n",
            'defmodule A do\n  def a, do: 1\n  def b, do: "{sig_one}"\nend\n',
        ],
        "      defmodule Inner do\n        def inner(x), do: x\n      end",
        "defmodule Real do\n  def real(x), do: x\nend\n",
    ),
}
CASES = [(lang, form) for lang, (forms, _, _) in FORMS.items() for form in forms]


def _counts(src: str, lang: str) -> tuple[int, int]:
    streams = _PRISM.split_streams(src, lang)
    extractor = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    eq = extractor.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )["equations"]
    return int(eq.get("class_start", 0)), int(eq.get("func_start", 0))


def _fill(form: str, text: str) -> str:
    return form.replace("{sig_one}", text.replace("\n", " ")).replace("{sig}", text)


@pytest.mark.parametrize(("lang", "form"), CASES)
def test_declaration_in_literal_is_not_counted(lang: str, form: str) -> None:
    sig = FORMS[lang][1]
    form = form.replace("{{", "{").replace("}}", "}")
    assert _counts(_fill(form, sig), lang) == _counts(_fill(form, "just some prose"), lang)


@pytest.mark.parametrize("lang", list(FORMS))
def test_real_declaration_after_literal_still_counts(lang: str) -> None:
    forms, sig, real = FORMS[lang]
    base = _fill(forms[0], sig)
    c0, f0 = _counts(base, lang)
    c1, f1 = _counts(base + real, lang)
    assert c1 == c0 + 1
    assert f1 == f0 + 1
