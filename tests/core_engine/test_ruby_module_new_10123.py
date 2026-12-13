"""#10123: `Name.new` where the repository's `Name` is a module (or a Crystal `lib`) constructs nothing, so it draws no
edge; a class of any other name, and a message to the module (`Util.helper`), still resolve (Ruby and Crystal)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ruby_constructor_calls_3641 import _edges  # noqa: E402

LANGS = [("ruby", "rb"), ("crystal", "cr")]
BODY = "    def initialize\n      1\n    end\n    def hi\n      2\n    end\n"
MODULE = "module Util\n  def self.helper\n    1\n  end\n  def initialize\n    1\n  end\nend\n"
CLASS = "class Plain\n  def initialize\n    1\n  end\n  def hi\n    2\n  end\nend\n"


def _go(files: dict[str, str], lang: str) -> set[str]:
    ext = dict(LANGS)[lang]
    return {t for c, t in _edges({f"{p}.{ext}": code for p, code in files.items()}, lang) if c == "go"}


def _caller(body: str) -> str:
    return f"def go\n  {body}\nend\n"


@pytest.mark.parametrize("lang, ext", LANGS)
@pytest.mark.parametrize(
    "body", ["Util.new", "Util.new(1)", "Util::new", "u = Util.new\n  u.hi", "Util.new.hi", "::Util.new"]
)
def test_new_on_a_module_draws_nothing(lang, ext, body):
    assert _go({"a": MODULE, "b": _caller(body)}, lang) == set()


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_message_to_the_module_still_resolves(lang, ext):
    assert _go({"a": MODULE, "b": _caller("Util.helper")}, lang) == {f"a.{ext}:helper"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_class_is_still_constructed(lang, ext):
    assert _go({"a": MODULE, "c": CLASS, "b": _caller("Plain.new")}, lang) == {f"c.{ext}:initialize"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_scoped_module_draws_nothing(lang, ext):
    nested = f"module Foo\n  module Util\n{BODY}  end\nend\n"
    assert _go({"a": nested, "b": _caller("Foo::Util.new")}, lang) == set()


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_module_in_the_callers_scope_draws_nothing(lang, ext):
    code = f"module Foo\n  module Util\n{BODY}  end\n  class User\n    def go\n      Util.new\n    end\n  end\nend\n"
    assert _go({"a": code}, lang) == set()


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_module_reopened_in_two_files_draws_nothing(lang, ext):
    other = "module Util\n  def more\n    1\n  end\nend\n"
    assert _go({"a": MODULE, "c": other, "b": _caller("Util.new")}, lang) == set()


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_core_named_module_draws_nothing(lang, ext):
    nested = f"module Foo\n  module Hash\n{BODY}  end\n  class User\n    def go\n      Hash.new\n    end\n  end\nend\n"
    assert _go({"a": nested}, lang) == set()


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_class_with_the_name_in_another_namespace_is_not_guessed(lang, ext):
    other = f"module Other\n  class Util\n{BODY}  end\nend\n"
    assert _go({"a": MODULE, "c": other, "b": _caller("Util.new")}, lang) == set()


def test_a_crystal_struct_is_still_constructed():
    code = "struct Point\n  def initialize\n    1\n  end\nend\n"
    assert _go({"a": code, "b": _caller("Point.new")}, "crystal") == {"a.cr:initialize"}
