"""#10123: `ActiveSupport::Concern` blocks act on the including class: what `included do` includes or prepends is
mixed into it, and a `def` in `class_methods do` is a class method of it."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ruby_mixin_forms_10123 import MAIN, _edges, _hit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

APP = f"class App\n  include Greets\n{MAIN}end\n"
OWN = "  def run\n    2\n  end\n"


def _concern(block: str, body: str = "") -> str:
    return f"module Greets\n  extend ActiveSupport::Concern\n\n  included do\n{block}  end\n{body}end\n"


@pytest.mark.parametrize(
    "block",
    [
        "    include Helpers\n",
        "    include(Helpers)\n",
        "    include Empty, Helpers\n",
        "    send :include, Helpers\n",
        "    self.include Helpers\n",
        "    attr_reader :a\n    include Helpers\n",
        "    if true\n      include Helpers\n    end\n",
        "    scope :all, -> { 1 }\n    before_save do\n      x\n    end\n    include Helpers\n",
        "    prepend Helpers\n",
    ],
)
def test_the_included_block_mixes_into_the_including_class(block):
    assert _edges(APP, greets=_concern(block)) == _hit()


def test_two_blocks_and_a_concern_inside_a_namespace():
    two = _concern("    include Helpers\n", "\n  included do\n    include Empty\n  end\n")
    assert _edges(APP, greets=two) == _hit()
    nested = "module Web\n" + _concern("    include Helpers\n") + "end\n"
    assert _edges(APP, greets=nested) == _hit()


@pytest.mark.parametrize(
    ("block", "target"),
    [
        # the block runs after the concern itself is included, so its module answers first
        ("    include Helpers\n", "helpers.rb:run"),
        ("    prepend Helpers\n", "helpers.rb:run"),
    ],
)
def test_the_blocks_module_beats_the_concerns_own_method(block, target):
    assert _edges(APP, greets=_concern(block, OWN)) == _hit(target=target)


def test_the_classs_own_method_beats_an_included_one_but_not_a_prepended_one():
    app = f"class App\n  include Greets\n{OWN}{MAIN}end\n"
    assert _edges(app, greets=_concern("    include Helpers\n")) == _hit(target="app.rb:run")
    assert _edges(app, greets=_concern("    prepend Helpers\n")) == _hit()


def test_a_later_include_beats_the_blocks_module():
    app = f"class App\n  include Greets\n  include Other\n{MAIN}end\n"
    assert _edges(app, greets=_concern("    include Helpers\n")) == _hit(target="other.rb:run")


def test_the_concerns_own_method_reaches_the_blocks_module():
    greets = _concern("    include Helpers\n", "  def hello\n    run()\n  end\n")
    app = "class App\n  include Greets\n  def main\n    hello()\n  end\nend\n"
    sources = {"app": greets, "greets": app}
    assert _edges(sources["app"], greets=sources["greets"]) == {("hello", "helpers.rb:run")}


def test_a_concern_that_includes_a_concern():
    outer = _concern("    include Inner\n")
    inner = _concern("    include Helpers\n").replace("Greets", "Inner")
    assert _edges(APP, greets=outer, inner=inner) == _hit()


def test_a_top_level_include_of_a_concern():
    app = "include Greets\ndef main\n  run()\nend\n"
    assert _edges(app, greets=_concern("    include Helpers\n")) == _hit()


@pytest.mark.parametrize(
    "app",
    [
        f"class App\n  prepend Greets\n{MAIN}end\n",
        f"class App\n  extend Greets\n{MAIN}end\n",
        f"class App\n{MAIN}end\n",
    ],
)
def test_the_block_runs_only_on_include(app):
    assert _edges(app, greets=_concern("    include Helpers\n")) == set()


@pytest.mark.parametrize(
    "greets",
    [
        _concern("    def setup\n      include Helpers\n    end\n"),
        _concern("    items.each do |x|\n      include Helpers\n    end\n"),
        _concern("    x = 1\n", "\n  def y\n    include Helpers\n  end\n"),
        "module Greets\n  module Inner\n    included do\n      include Helpers\n    end\n  end\nend\n",
        "module Greets\n  DOC = <<~TEXT\n  included do\n    include Helpers\n  end\n  TEXT\nend\n",
        "module Greets\n  configure do\n    include Helpers\n  end\nend\n",
    ],
)
def test_other_statements_do_not_mix_in(greets):
    assert _edges(APP, greets=greets) == set()


CLASS_METHODS = "module Greets\n  class_methods do\n    def run\n      3\n    end\n  end\nend\n"


def test_a_class_method_of_a_concern_is_not_an_instance_method():
    assert _edges(APP, greets=CLASS_METHODS) == set()


def test_a_class_method_of_a_concern_answers_a_class_method():
    app = "class App\n  include Greets\n  def self.main\n    run()\n  end\nend\n"
    assert _edges(app, greets=CLASS_METHODS) == _hit(target="greets.rb:run")


def test_only_defs_inside_class_methods_are_class_level():
    code = CLASS_METHODS.replace("\n  end\nend\n", "\n  end\n  def b\n    2\n  end\nend\n")
    out = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")
    assert {f["name"]: f.get("def_shape") for f in out["functions"] if f["name"] != "__global_context__"} == {
        "run": "singleton:Greets",
        "b": None,
    }


def test_many_concern_blocks_scale_linearly():
    extractor = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS)

    def run(n: int) -> None:
        extractor.splice("module Greets\n" + "  included do\n    include Helpers\n  end\n" * n + "end\n", "")

    assert_scales_linearly(run, 500, 4000)
