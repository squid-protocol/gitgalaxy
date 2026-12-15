"""#10700: a multi-alias names each module, and `__MODULE__` in an alias names the enclosing module."""

import pytest

from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANG = LANGUAGE_DEFINITIONS["elixir"]
_REGEX = _LANG["rules"]["_dependency_capture"]


def _imports(src: str) -> set[str]:
    return extract_raw_imports(_REGEX, src, _LANG)


@pytest.mark.parametrize(
    "line, expected",
    [
        ("alias MyApp.{User, Team}", {"MyApp.User", "MyApp.Team"}),
        ("alias MyApp.Accounts.{User,\n    Team}", {"MyApp.Accounts.User", "MyApp.Accounts.Team"}),
        ("alias MyApp.User", {"MyApp.User"}),
        ("alias __MODULE__.User", {"MyApp.Accounts.User"}),
        ("alias __MODULE__.{User, Team}", {"MyApp.Accounts.User", "MyApp.Accounts.Team"}),
    ],
)
def test_alias_forms(line, expected):
    assert _imports(f"defmodule MyApp.Accounts do\n  {line}\nend\n") == expected


def test_a_nested_module_names_the_inner_module():
    src = "defmodule Outer do\n  defmodule Inner do\n    alias __MODULE__.Leaf\n  end\n  alias __MODULE__.Other\nend\n"
    assert _imports(src) == {"Outer.Inner.Leaf", "Outer.Other"}
