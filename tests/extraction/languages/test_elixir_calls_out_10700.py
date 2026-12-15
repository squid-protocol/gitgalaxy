"""#10700: Elixir `calls_out` reads a parenthesised call, bare or remote, and not a type, keyword or variable call."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(src: str, name: str = "run") -> list[str]:
    fns = StructuralExtractor("elixir", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    return next(f for f in fns if f["name"] == name)["calls_out_to"]


def _body(body: str) -> str:
    return f"defmodule M do\n  def run(x) do\n    {body}\n  end\nend\n"


@pytest.mark.parametrize(
    "body, expected",
    [
        ("step(x)", ["step"]),
        ("Helper.help(x)", ["help"]),
        ("MyApp.User.help(x)", ["help"]),
        ("__MODULE__.step(x)", ["step"]),
        ("x |> Helper.help() |> step()", ["help", "step"]),
        ("Enum.map(x, fn y -> step(y) end)", ["map", "step"]),
        ("valid?(x) and save!(x)", ["valid?", "save!"]),
    ],
)
def test_a_parenthesised_call_is_listed(body, expected):
    assert _calls(_body(body)) == expected


@pytest.mark.parametrize(
    "body",
    [
        "mod.help(x)",  # a module held in a variable
        "socket.assigns.fun(x)",
        "if x do\n      x\n    end",  # keywords
        "case x do\n      _ -> x\n    end",
        "x.step",  # a field read
    ],
)
def test_no_call_is_listed_for_a_keyword_variable_receiver_or_field(body):
    assert not [c for c in _calls(_body(body)) if c in ("help", "fun", "if", "case", "step")]


def test_a_type_attribute_names_no_call():
    src = "defmodule M do\n  def run(x), do: x\n\n  @spec step(integer()) ::\n          integer()\n  defp step(x), do: x\nend\n"
    assert _calls(src) == []


def test_a_function_is_not_its_own_call():
    assert "run" not in _calls(_body("x"))


@pytest.mark.parametrize(
    "body, expected",
    [
        ("Enum.map(x, &step/1)", ["map", "step"]),
        ("Enum.map(x, &Helper.help/1)", ["map", "help"]),
        ("x |> step", ["step"]),
        ("x |> Helper.help", ["help"]),
        ("apply(Helper, :help, [x])", ["help"]),
        ('"total #{step(x)}"', ["step"]),
        ('"""\n    a #{Helper.help(x)}\n    """', ["help"]),
    ],
)
def test_a_capture_a_bare_pipe_an_apply_and_an_interpolation_are_calls(body, expected):
    assert _calls(_body(body)) == expected


@pytest.mark.parametrize(
    "body",
    [
        "x |> y.z",
        "x |> %{a: 1}",
        '"literal \\#{step(x)}"',
        '~S"raw #{step(x)}"',
        "&(&1 + 1)",
        '"no hole step(x)"',
    ],
)
def test_a_decoy_names_no_call(body):
    assert _calls(_body(body)) == []


def test_a_doc_heredoc_is_not_the_call_of_the_function_above():
    src = 'defmodule M do\n  def run(x), do: x\n\n  @doc """\n  see #{step(1)}\n  """\n  def other(y), do: y\nend\n'
    assert _calls(src, "run") == []


def test_a_guard_is_named_and_a_delegate_calls_its_target():
    src = "defmodule M do\n  defguard is_small(n) when n < 5\n  defdelegate go(x), to: Helper, as: :run\nend\n"
    fns = StructuralExtractor("elixir", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    by_name = {f["name"]: f["calls_out_to"] for f in fns}
    assert set(by_name) == {"is_small", "go"}
    assert by_name["go"] == ["run"]
