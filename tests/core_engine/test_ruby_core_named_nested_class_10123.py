"""#10123: a repository class nested in a module under a core class name (`Foo::Hash`) is what an unscoped `Hash`
means from inside `Foo`; from anywhere else it is the core class and draws nothing (Ruby and Crystal)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_ruby_constructor_calls_3641 import _edges  # noqa: E402

LANGS = [("ruby", "rb"), ("crystal", "cr")]
CORE = ["Hash", "Array", "File", "Set", "Logger", "Time", "Struct"]


def _nested(core: str, ns: str = "Foo", extra: str = "") -> str:
    body = f"    def initialize\n      1\n    end\n    def self.mk\n      1\n    end\n    def hi\n      2\n    end\n{extra}"
    return f"module {ns}\n  class {core}\n{body}  end\nend\n"


def _user(body: str, ns: str = "Foo") -> str:
    return f"module {ns}\n  class User\n    def go\n      {body}\n    end\n  end\nend\n"


def _go(files: dict[str, str], lang: str) -> set[str]:
    ext = dict(LANGS)[lang]
    return {t for c, t in _edges({f"{p}.{ext}": code for p, code in files.items()}, lang) if c == "go"}


@pytest.mark.parametrize("lang, ext", LANGS)
@pytest.mark.parametrize("core", CORE)
@pytest.mark.parametrize(
    "body, want",
    [
        ("{c}.new", {"initialize"}),
        ("{c}.new(1)", {"initialize"}),
        ("{c}.mk", {"mk"}),
        ("{c}.new.hi", {"initialize", "hi"}),
        ("h = {c}.new\n      h.hi", {"initialize", "hi"}),
    ],
)
def test_the_scope_s_nested_class_is_found(lang, ext, core, body, want):
    files = {"a": _nested(core), "b": _user(body.format(c=core))}
    assert _go(files, lang) == {f"a.{ext}:{w}" for w in want}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_caller_in_the_same_file_finds_it(lang, ext):
    code = _nested("Hash").removesuffix("end\n") + "  class User\n    def go\n      Hash.new\n    end\n  end\nend\n"
    assert _go({"a": code}, lang) == {f"a.{ext}:initialize"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_outside_the_module_it_is_the_core_class(lang, ext):
    files = {"a": _nested("Hash"), "b": "class User\n  def go\n    Hash.new\n    Hash.mk\n  end\nend\n"}
    assert not _go(files, lang)


@pytest.mark.parametrize("lang, ext", LANGS)
def test_another_module_does_not_reach_it(lang, ext):
    files = {"a": _nested("Hash"), "b": _user("Hash.new", ns="Bar")}
    assert not _go(files, lang)


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_top_level_reopening_of_the_core_class_stays_core(lang, ext):
    files = {
        "a": _nested("Hash"),
        "c": "class Hash\n  def extra\n    1\n  end\nend\n",
        "b": _user("Hash.new", ns="Bar"),
    }
    assert not _go(files, lang)


@pytest.mark.parametrize("lang, ext", LANGS)
def test_two_modules_with_the_name_each_reach_their_own(lang, ext):
    files = {
        "a": _nested("Hash"),
        "c": _nested("Hash", ns="Bar"),
        "b": _user("Hash.new"),
        "d": _user("Hash.new", ns="Bar").replace("def go", "def go2"),
    }
    assert _go(files, lang) == {f"a.{ext}:initialize"}


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_class_with_its_own_new_is_not_guessed(lang, ext):
    own = "    def self.new(*a)\n      1\n    end\n"
    files = {"a": _nested("Hash", extra=own), "b": _user("Hash.new.hi")}
    assert f"a.{ext}:initialize" not in _go(files, lang)


@pytest.mark.parametrize("lang, ext", LANGS)
def test_a_core_method_on_a_plain_receiver_draws_nothing(lang, ext):
    files = {"a": _nested("Hash"), "b": _user("x = 5\n      x.to_s")}
    assert not _go(files, lang)
