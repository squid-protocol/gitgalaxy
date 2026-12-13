"""#10123: `Const.new` where no repository class or module carries the constant (`Hash`, `Net::HTTP`, an unknown
name) is a library constructor: it draws no edge to a repository `new` method (Ruby and Crystal)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ruby_constructor_calls_3641 import _edges

LANGS = [("ruby", "rb"), ("crystal", "cr")]
SELF_NEW = "class Other\n  def self.new(x)\n    1\n  end\nend\n"
INSTANCE_NEW = "class Other\n  def new\n    1\n  end\nend\n"
SINGLETON_NEW = "class Other\n  class << self\n    def new\n      1\n    end\n  end\nend\n"
REOPENED_HASH = "class Hash\n  def self.new(x)\n    1\n  end\nend\n"


def _go(files: dict[str, str], lang: str) -> set[str]:
    ext = dict(LANGS)[lang]
    return {t for c, t in _edges({f"{p}.{ext}": code for p, code in files.items()}, lang) if c == "go"}


def _caller(body: str) -> str:
    return f"def go\n  {body}\nend\n"


@pytest.mark.parametrize("lang, ext", LANGS)
@pytest.mark.parametrize("repo_new", [SELF_NEW, INSTANCE_NEW, SINGLETON_NEW])
@pytest.mark.parametrize(
    "body",
    [
        "Hash.new",
        "Hash.new(0)",
        "::Hash.new",
        "Hash::new",
        "Set.new",
        "Struct.new(:a)",
        "Class.new(Object)",
        "Net::HTTP.new",
        "Unknown.new",
        "h = Hash.new\n  h.size",
    ],
)
def test_a_library_constructor_draws_no_edge(lang, ext, repo_new, body):  # noqa: ARG001
    assert _go({"a": repo_new, "b": _caller(body)}, lang) == set()


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_receiver_that_is_not_a_constant_still_resolves(lang, ext):
    assert _go({"a": SELF_NEW, "b": _caller("x.new")}, lang) == {f"a.{ext}:new"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_repository_class_is_still_constructed(lang, ext):
    plain = "class Plain\n  def initialize\n    1\n  end\nend\n"
    assert _go({"a": SELF_NEW, "c": plain, "b": _caller("Plain.new")}, lang) == {f"c.{ext}:initialize"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_reopened_core_class_keeps_the_resolution(lang, ext):
    assert _go({"a": REOPENED_HASH, "b": _caller("Hash.new")}, lang) == {f"a.{ext}:new"}
