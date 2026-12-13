"""#10123: a Crystal type body that says `include M`, or names a superclass, has their methods as its own, so a bare call
reaches them. Lookup order is Crystal's: included modules (a later statement first), then the superclass."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor, _crystal_class_ancestors
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly


def _module(name: str, method: str = "run", body: str = "") -> str:
    return f"module {name}\n{body}  def {method}\n    1\n  end\nend\n"


def _class(header: str, body: str = "", method: str = "run") -> str:
    return f"class {header}\n{body}  def {method}\n    2\n  end\nend\n"


def _edges(files: dict[str, str]) -> set[tuple[str, str]]:
    """(caller, `file:target`) for every call out of `main` that landed on a repository definition."""
    parsed = []
    for path, code in files.items():
        out = StructuralExtractor("crystal", LANGUAGE_DEFINITIONS).splice(code, "")
        parsed.append(
            {"path": path, "lang_id": "crystal", "functions": out["functions"], "classes": out.get("classes", [])}
        )
    sites, _ = resolve_calls(parsed)
    return {
        (s["src_name"], f"{s['dst_path']}:{s['dst_name']}") for s in sites if s["src_name"] == "main" and s["dst_name"]
    }


def _app(body: str, header: str = "class App", **others: str) -> set[tuple[str, str]]:
    """`header`, its body starting with `body`, whose `main` calls a bare `run()`."""
    requires = "".join(f'require "./{name}"\n' for name in others)
    files = {"app.cr": f"{requires}\n{header}\n{body}\n  def main\n    run()\n  end\nend\n"}
    files.update({f"{name}.cr": code for name, code in others.items()})
    return _edges(files)


HIT = {("main", "helpers.cr:run")}
FREE = "def run\n  3\nend\n"


@pytest.mark.parametrize(
    "body",
    [
        "  include Helpers\n",
        "  include(Helpers)\n",
        "  include ::Helpers\n",
        "  include Helpers # shared\n",
        "  include Helpers(Int32)\n",
        "  include Helpers(Array(Int32))\n",
        "  getter a : Int32\n\n  include Helpers\n",
    ],
)
def test_every_written_form_mixes_the_module_in(body):
    assert _app(body, helpers=_module("Helpers")) == HIT


@pytest.mark.parametrize(
    "header", ["class App", "struct App", "module App", "abstract class App(T)", "private class App"]
)
def test_every_type_kind_mixes_in(header):
    assert _app("  include Helpers\n", header, helpers=_module("Helpers")) == HIT


def test_namespaced_module():
    code = "module Util\n  module Helpers\n    def run\n      1\n    end\n  end\nend\n"
    assert _app("  include Util::Helpers\n", helpers=code) == HIT


def test_mixin_beats_an_unrelated_free_method():
    assert _app("  include Helpers\n", helpers=_module("Helpers"), other=FREE) == HIT


@pytest.mark.parametrize(
    "header",
    [
        "class App < Helpers",
        "class App < ::Helpers",
        "class App(T) < Helpers(T)",
        "abstract class App < Helpers(Array(Int32))",
        "struct App < Helpers",
    ],
)
def test_every_superclass_form_is_inherited(header):
    assert _app("", header, helpers=_class("Helpers"), other=FREE) == HIT


@pytest.mark.parametrize(
    ("body", "winner"),
    [
        ("  include Alpha\n  include Zeta\n", "zeta"),
        ("  include Zeta\n  include Alpha\n", "alpha"),
    ],
)
def test_the_later_include_wins(body, winner):
    got = _app(body, alpha=_module("Alpha"), zeta=_module("Zeta"))
    assert got == {("main", f"{winner}.cr:run")}


def test_mixin_comes_before_the_superclass():
    got = _app("  include Helpers\n", "class App < Base", base=_class("Base"), helpers=_module("Helpers"))
    assert got == HIT


def test_a_mixins_own_mixin_comes_before_the_superclass():
    outer = _module("Outer", "noop", "  include Helpers\n")
    got = _app("  include Outer\n", "class App < Base", base=_class("Base"), outer=outer, helpers=_module("Helpers"))
    assert got == HIT


def test_mixin_of_the_superclass_is_inherited():
    base = 'require "./helpers"\n\nclass Base\n  include Helpers\nend\n'
    assert _app("", "class App < Base", base=base, helpers=_module("Helpers"), other=FREE) == HIT


def test_own_method_beats_a_mixin():
    got = _app("  include Helpers\n\n  def run\n    2\n  end\n", helpers=_module("Helpers"))
    assert got == {("main", "app.cr:run")}


@pytest.mark.parametrize(
    "body",
    [
        "",
        "  # include Helpers\n",
        '  X = "include Helpers"\n',
        '  X = "a\n  include Helpers\n  "\n',
        "  def setup\n    include Helpers\n  end\n",
        "  class Inner\n    include Helpers\n  end\n",
        "  macro included\n    include Helpers\n  end\n",
        "  include?(Helpers)\n",
        "  include Helpers.build\n",
        "  other.include Helpers\n",
        "  prepend Helpers\n",
        "  extend Helpers\n",
    ],
)
def test_not_a_mixin_of_this_class(body):
    assert _app(body, helpers=_module("Helpers")) == set()


def test_ancestors_are_listed_in_lookup_order():
    src = "class A(T) < P::Base(T)\n  include B\n  include C(T)\nend\n"
    start = src.index("A")
    assert _crystal_class_ancestors(src, start, start + 1, len(src) - 4) == ["C", "B", "P::Base"]


@pytest.mark.parametrize("header", ["class A(", "class A" + " " * 8, "class A < B::"])
def test_hostile_headers_scale_linearly(header):
    def run(n: int) -> None:
        src = header + header[-1] * n + "\nend\n"
        for _ in range(50):
            _crystal_class_ancestors(src, 6, 7, len(src) - 4)

    assert_scales_linearly(run, 2000, 16000)
