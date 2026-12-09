"""#10123: a Crystal generic receiver (`Foo(T).new`) is a type, not a call to `Foo` and not an expression: it
constructs the repository class like `Foo.new`, and a library generic (`Hash(K, V).new`) draws no edge."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ruby_constructor_calls_3641 import _edges

BOX = "class Box(T)\n  def initialize(@v : T)\n  end\n  def hello\n    1\n  end\n  def self.make\n    1\n  end\nend\n"
OTHER_NEW = "class Other\n  def self.new(x)\n    1\n  end\nend\n"


def _go(body: str, *extra: str) -> set[str]:
    files = {"a.cr": BOX, "b.cr": f"def go\n  {body}\nend\n"}
    files.update({f"x{i}.cr": code for i, code in enumerate(extra)})
    return {t for c, t in _edges(files, "crystal") if c == "go"}


@pytest.mark.parametrize("extra", [(), (OTHER_NEW,)])
@pytest.mark.parametrize(
    "body",
    [
        "Box(Int32).new(1)",
        "Box(Int32).new 1",
        "Box(Int32)::new(1)",
        "::Box(Int32).new(1)",
        "Box(Array(Int32)).new(x)",
        "Box(Hash(String, Int32)).new(x)",
        "x = Box(Int32).new(1)\n  x.hash",
    ],
)
def test_a_generic_receiver_constructs_the_repository_class(body, extra):
    assert _go(body, *extra) == {"a.cr:initialize"}


@pytest.mark.parametrize("extra", [(), (OTHER_NEW,)])
def test_a_generic_receiver_is_no_call_to_the_class(extra):
    assert _go("Box(Int32).make", *extra) == {"a.cr:make"}


@pytest.mark.parametrize("body", ["Hash(String, Int32).new", "Array(Int32).new", "::Hash(String, Int32).new(0)"])
def test_a_library_generic_draws_no_edge_beside_a_repository_new(body):
    assert _go(body, OTHER_NEW) == set()


def test_the_receiver_type_survives_a_generic_constructor():
    assert _go("x = Box(Int32).new(1)\n  x.hello") == {"a.cr:initialize", "a.cr:hello"}


def test_ruby_is_unchanged():
    ruby = {"a.rb": "class Other\n  def self.new(x)\n    1\n  end\nend\n", "b.rb": "def go\n  Foo(1).new\nend\n"}
    assert {t for c, t in _edges(ruby, "ruby") if c == "go"} == {"a.rb:new"}
