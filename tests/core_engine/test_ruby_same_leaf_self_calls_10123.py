"""#10123: a message to the caller's own object (`m()`, `self.m`, `self.class.m`) from a class whose leaf two modules
share reaches the class's own path: the leaf alone would take the nearest file's same-named class (Ruby and Crystal)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ruby_constructor_calls_3641 import _edges  # noqa: E402

HELPER = "    def helper\n      1\n    end\n"
BASE = "class Base\n  def helper\n    1\n  end\nend\n"
FORMS = ["helper()", "helper(1)", "self.helper", "self.class.helper"]
LANGS = [("ruby", "rb"), ("crystal", "cr")]


def _cls(ns: str, body: str, head: str = "Widget") -> str:
    return f"module {ns}\n  class {head}\n{body}  end\nend\n"


def _run(name: str, call: str) -> str:
    return f"    def {name}\n      {call}\n    end\n"


def _from(name: str, files: dict[str, str], lang: str) -> set[str]:
    ext = dict(LANGS)[lang]
    return {t for c, t in _edges({f"{p}.{ext}": code for p, code in files.items()}, lang) if c == name}


@pytest.mark.parametrize("lang, ext", LANGS)
@pytest.mark.parametrize("call", FORMS)
def test_each_class_reaches_its_own_method(lang, ext, call):
    files = {"a/a": _cls("Alpha", HELPER + _run("go_a", call)), "b/b": _cls("Beta", HELPER + _run("go_b", call))}
    assert _from("go_a", files, lang) == {f"a/a.{ext}:helper"}
    assert _from("go_b", files, lang) == {f"b/b.{ext}:helper"}


@pytest.mark.parametrize("lang, ext", LANGS)
@pytest.mark.parametrize("call", FORMS)
def test_a_reopening_file_reaches_the_file_of_its_own_module(lang, ext, call):
    # the caller's file sits beside Beta's, so the nearest file is the wrong class
    files = {"b/a": _cls("Alpha", HELPER), "c/b": _cls("Beta", HELPER), "c/z": _cls("Alpha", _run("go", call))}
    assert _from("go", files, lang) == {f"b/a.{ext}:helper"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_the_reopening_file_s_own_method_wins(lang, ext):
    own = HELPER + _run("go", "helper()")
    files = {"b/a": _cls("Alpha", HELPER), "c/b": _cls("Beta", HELPER), "c/z": _cls("Alpha", own)}
    assert _from("go", files, lang) == {f"c/z.{ext}:helper"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_method_only_the_other_module_defines_draws_no_edge(lang, ext):
    files = {"b/a": _cls("Alpha", ""), "c/b": _cls("Beta", HELPER), "c/z": _cls("Alpha", _run("go", "self.helper"))}
    assert not _from("go", files, lang)


@pytest.mark.parametrize("lang, ext", LANGS)
@pytest.mark.parametrize("call", FORMS)
def test_a_subclass_of_a_shared_leaf_picks_none(lang, ext, call):
    sub = _cls("Alpha", _run("go", call), head="Sub < Widget")
    files = {"b/a": _cls("Alpha", HELPER), "c/b": _cls("Beta", HELPER), "c/z": sub}
    assert not _from("go", files, lang)


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_subclass_of_a_unique_base_still_reaches_it(lang, ext):
    sub = _cls("Alpha", _run("go", "helper()"), head="Sub < Base")
    files = {"m/base": BASE, "a/a": _cls("Alpha", HELPER), "b/b": _cls("Beta", HELPER), "c/z": sub}
    assert _from("go", files, lang) == {f"m/base.{ext}:helper"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_shared_leaf_class_does_not_borrow_a_base_the_other_may_own(lang, ext):
    own = _cls("Alpha", _run("go", "self.helper"), head="Widget < Base")
    files = {"m/base": BASE, "a/a": own, "b/b": _cls("Beta", "")}
    assert not _from("go", files, lang)  # the leaf's bases merge across both classes: not told apart


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_lone_class_is_unchanged(lang, ext):
    files = {"a/a": _cls("Alpha", HELPER), "z/z": _cls("Alpha", _run("go", "self.helper"))}
    assert _from("go", files, lang) == {f"a/a.{ext}:helper"}


def test_a_singleton_class_body_reaches_its_own_modules_method():
    own = "    class << self\n      def helper\n        1\n      end\n\n      def go\n        helper()\n      end\n    end\n"
    files = {"a/a": _cls("Alpha", own), "b/b": _cls("Beta", own.replace("go", "go_b"))}
    assert _from("go", files, "ruby") == {"a/a.rb:helper"}
    assert _from("go_b", files, "ruby") == {"b/b.rb:helper"}


def test_self_class_reaches_a_singleton_method_of_a_shared_leaf_class_with_a_base():
    single = "    class << self\n      def helper\n        1\n      end\n    end\n\n"
    files = {
        "a/a": _cls("Alpha", single + _run("go", "self.class.helper"), head="Widget < Base"),
        "b/b": _cls("Beta", "", head="Widget < Base"),
    }
    assert _from("go", files, "ruby") == {"a/a.rb:helper"}
