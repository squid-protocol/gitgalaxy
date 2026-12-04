"""#3641: a Ruby class or module body that says `include M` / `prepend M` has M's methods as its own, so a bare call
reaches them. Lookup order is Ruby's: prepended and included modules (a later statement first), then the superclass."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor, _ruby_class_mixins
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly


def _module(name: str, method: str = "run", body: str = "") -> str:
    return f"module {name}\n{body}  def {method}\n    1\n  end\nend\n"


def _edges(files: dict[str, str]) -> set[tuple[str, str]]:
    """(caller, `file:target`) for every call out of `main` that landed on a repository definition."""
    parsed = []
    for path, code in files.items():
        out = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")
        parsed.append(
            {"path": path, "lang_id": "ruby", "functions": out["functions"], "classes": out.get("classes", [])}
        )
    sites, _ = resolve_calls(parsed)
    return {
        (s["src_name"], f"{s['dst_path']}:{s['dst_name']}") for s in sites if s["src_name"] == "main" and s["dst_name"]
    }


def _app(header: str, **modules: str) -> set[tuple[str, str]]:
    """`class App`, its body starting with `header`, whose `main` calls a bare `run()`."""
    requires = "".join(f'require_relative "{name}"\n' for name in modules)
    files = {"app.rb": f"{requires}\nclass App\n{header}\n  def main\n    run()\n  end\nend\n"}
    files.update({f"{name}.rb": code for name, code in modules.items()})
    return _edges(files)


HIT = {("main", "helpers.rb:run")}


@pytest.mark.parametrize(
    "header",
    [
        "  include Helpers\n",
        "  include(Helpers)\n",
        "  include ::Helpers\n",
        "  include Helpers # shared\n",
        "  include Helpers if true\n",
        "  prepend Helpers\n",
        "  prepend(Helpers)\n",
        "  include Comparable, Helpers\n",
        "  include Comparable,\n    Helpers\n",
        "  include Comparable\n  include Helpers\n",
        "  attr_reader :a\n\n  include Helpers\n",
    ],
)
def test_every_written_form_mixes_the_module_in(header):
    assert _app(header, helpers=_module("Helpers")) == HIT


def test_namespaced_module():
    code = "module Util\n  module Helpers\n    def run\n      1\n    end\n  end\nend\n"
    assert _app("  include Util::Helpers\n", helpers=code) == HIT


def test_module_including_a_module():
    other = _module("Outer", "noop", "  include Helpers\n")
    assert _app("  include Outer\n", other=other, helpers=_module("Helpers")) == HIT


@pytest.mark.parametrize(
    "header",
    [
        "",
        "  # include Helpers\n",
        '  X = "include Helpers"\n',
        "  def setup\n    include Helpers\n  end\n",
        "  class Inner\n    include Helpers\n  end\n",
        "  include?(Helpers)\n",
        "  include Helpers.build\n",
        "  includes Helpers\n",
        "  other.include Helpers\n",
        "  class << self\n    include Helpers\n  end\n",
    ],
)
def test_not_a_mixin_of_this_class(header):
    assert _app(header, helpers=_module("Helpers")) == set()


@pytest.mark.parametrize(
    ("header", "winner"),
    [
        ("  include Alpha\n  include Zeta\n", "zeta"),
        ("  include Zeta\n  include Alpha\n", "alpha"),
        ("  include Alpha, Zeta\n", "alpha"),
        ("  include Zeta, Alpha\n", "zeta"),
        ("  prepend Alpha\n  include Zeta\n", "alpha"),
    ],
)
def test_module_precedence(header, winner):
    got = _app(header, alpha=_module("Alpha"), zeta=_module("Zeta"))
    assert got == {("main", f"{winner}.rb:run")}


def _child(header: str, **others: str) -> set[tuple[str, str]]:
    requires = "".join(f'require_relative "{name}"\n' for name in others)
    files = {"app.rb": f"{requires}\nclass App < Base\n{header}\n  def main\n    run()\n  end\nend\n"}
    files.update({f"{name}.rb": code for name, code in others.items()})
    return _edges(files)


BASE = "class Base\n  def run\n    1\n  end\nend\n"


def test_mixin_comes_before_the_superclass():
    assert _child("  include Helpers\n", base=BASE, helpers=_module("Helpers")) == HIT


def test_a_mixins_own_mixin_comes_before_the_superclass():
    outer = _module("Outer", "noop", "  include Helpers\n")
    assert _child("  include Outer\n", base=BASE, outer=outer, helpers=_module("Helpers")) == HIT


def test_mixin_of_the_superclass_is_inherited():
    base = 'require_relative "helpers"\n\nclass Base\n  include Helpers\nend\n'
    assert _child("", base=base, helpers=_module("Helpers")) == HIT


def test_own_method_beats_a_mixin():
    got = _app("  include Helpers\n\n  def run\n    2\n  end\n", helpers=_module("Helpers"))
    assert got == {("main", "app.rb:run")}


def test_mixins_are_listed_in_lookup_order():
    src = "class A\n  include B, C\n  prepend D\n  include E\nend\n"
    start = src.index("A")
    assert _ruby_class_mixins(src, start, len(src) - 4) == ["D", "E", "B", "C"]


@pytest.mark.parametrize("line", ["  include " + "A, ", "  include " + "A::", "  include" + " " * 8])
def test_hostile_input_scales_linearly(line):
    def run(n: int) -> None:
        src = "class A\n" + (line * 40 + "\n") * n + "end\n"
        _ruby_class_mixins(src, 6, len(src) - 4)

    assert_scales_linearly(run, 200, 1600)
