"""#10703: Julia `calls_out` reads a parenthesised call (bare, `Mod.f(`, broadcast `f.(`), a macro call `@m`, a pipe
target `|> f` and a call in a string interpolation; not a head, keyword or string text."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(src: str, name: str = "run") -> list[str]:
    fns = StructuralExtractor("julia", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    return next(f for f in fns if f["name"] == name)["calls_out_to"]


def _body(body: str) -> str:
    return f"function run(x)\n    {body}\nend\n"


@pytest.mark.parametrize(
    "body, expected",
    [
        ("step(x)", ["step"]),
        ("Helper.step(x)", ["step"]),
        ("step.(x)", ["step"]),
        ("push!(x, 1)", ["push!"]),
        ("map(v -> step(v), x)", ["map", "step"]),
    ],
)
def test_a_parenthesised_call_is_listed(body, expected):
    assert _calls(_body(body)) == expected


@pytest.mark.parametrize("body", ["# step(x)", '"step(x)"', "if x\n        1\n    end", "f = step"])
def test_no_call_is_listed_for_a_comment_string_keyword_or_reference(body):
    assert _calls(_body(body)) == []


def test_a_short_form_head_is_not_a_call_of_the_module():
    src = "helper(x) = x\n\nrun() = helper(1)\n"
    fns = StructuralExtractor("julia", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    assert [f["calls_out_to"] for f in fns if f["name"] == "__global_context__"] in ([], [[]])
    assert _calls(src) == ["helper"]


@pytest.mark.parametrize(
    "body, expected",
    [
        ("@twice 1", ["@twice"]),
        ("@twice(1)", ["@twice"]),
        ("x |> step", ["step"]),
        ("x |> Helper.step", ["step"]),
        ("x |> step(2)", ["step"]),
        ('"v=$(step(x))"', ["step"]),
        ('"v=$(step(x)) and $(other(1))"', ["step", "other"]),
    ],
)
def test_a_macro_call_a_pipe_target_and_an_interpolated_call_are_listed(body, expected):
    assert _calls(_body(body)) == expected


@pytest.mark.parametrize("body", ['"$x and step"', '"step $(x)"', "x |> y -> y", "# x |> step", "a@b"])
def test_a_plain_interpolation_a_lambda_pipe_and_a_comment_draw_no_call(body):
    assert _calls(_body(body)) == []


def test_a_macro_unit_is_named_with_its_at_sign():
    src = "macro twice(x)\n    x\nend\n\nfunction run()\n    @twice 1\nend\n"
    fns = StructuralExtractor("julia", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    assert "@twice" in [f["name"] for f in fns] and "twice" not in [f["name"] for f in fns]
