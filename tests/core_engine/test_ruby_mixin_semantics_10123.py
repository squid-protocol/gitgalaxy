"""#10123: which mixin statements a Ruby / Crystal class reads (those inside a body-level conditional), which
definitions a bare call from an instance method can reach (never a `def self.x`), and `prepend` order."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ruby_mixin_forms_10123 import MAIN, _edges, _hit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

SINGLETON_MOD = "module Helpers\n  def self.run\n    1\n  end\nend\n"
OWN = "  def run\n    2\n  end\n  def main\n    run()\n  end\n"


@pytest.mark.parametrize("lang", ["ruby", "crystal"])
@pytest.mark.parametrize(
    "body",
    [
        "  if true\n    include Helpers\n  end\n",
        "  unless false\n    include Helpers\n  end\n",
        "  if a\n    x = 1\n  else\n    include Helpers\n  end\n",
        "  if a\n    x = 1\n  elsif b\n    include Helpers\n  end\n",
        "  case a\n  when 1\n    include Helpers\n  end\n",
        "  if a\n    if b\n      include Helpers\n    end\n  end\n",
        "  if a then x = 1 end\n  include Helpers\n",
    ],
)
def test_include_in_a_body_level_conditional_mixes_in(body, lang):
    assert _edges(f"class App\n{body}{MAIN}end\n", lang) == _hit(
        target=f"helpers.{'rb' if lang == 'ruby' else 'cr'}:run"
    )


@pytest.mark.parametrize(
    "body",
    [
        "  def setup\n    include Helpers\n  end\n",
        "  if a\n    def setup\n      include Helpers\n    end\n  end\n",
        "  items.each do |x|\n    include Helpers\n  end\n",
        "  if a\n    items.each do |x|\n      include Helpers\n    end\n  end\n",
        "  class << self\n    include Helpers\n  end\n",
        "  if a\n    x = 1\n  end\n  def z\n    1\n  end\n",
    ],
)
def test_include_in_other_blocks_does_not_mix_in(body):
    assert _edges(f"class App\n{body}{MAIN}end\n") == set()


@pytest.mark.parametrize("lang", ["ruby", "crystal"])
@pytest.mark.parametrize(
    "app",
    [
        f"class App\n  include Helpers\n{MAIN}end\n",
        f"class App\n  include Helpers\n  def main\n    self.run\n  end\nend\n",
    ],
)
def test_a_singleton_method_is_not_an_instance_method(app, lang):
    assert _edges(app, lang, helpers=SINGLETON_MOD) == set()


def test_a_singleton_method_reaches_a_singleton_method():
    app = "class App < Helpers\n  def self.main\n    run()\n  end\nend\n"
    assert _edges(app, helpers=SINGLETON_MOD.replace("module", "class")) == _hit()
    assert _edges(app.replace("self.main", "main"), helpers=SINGLETON_MOD.replace("module", "class")) == set()


def test_class_level_methods_carry_the_singleton_shape():
    code = "module H\n  def self.a\n    1\n  end\n  def b\n    2\n  end\n  class << self\n    def c\n      3\n    end\n  end\nend\n"
    out = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")
    assert {f["name"]: f.get("def_shape") for f in out["functions"]} == {
        "a": "singleton:H",
        "b": None,
        "c": "singleton:H",
    }


def test_a_prepended_module_beats_the_classs_own_method():
    assert _edges(f"class App\n  prepend Helpers\n{OWN}end\n") == _hit()


def test_an_included_module_does_not_beat_the_classs_own_method():
    assert _edges(f"class App\n  include Helpers\n{OWN}end\n") == _hit(target="app.rb:run")


def test_a_prepend_written_outside_the_class_and_the_later_prepend_win():
    assert _edges(f"class App\n{OWN}end\nApp.prepend(Helpers)\n") == _hit()
    assert _edges(f"class App\n  prepend Helpers\n  prepend Other\n{OWN}end\n") == _hit(target="other.rb:run")


def test_a_prepended_module_without_the_method_falls_back_to_the_class():
    app = f"class App\n  prepend Empty\n{OWN}end\n"
    assert _edges(app, empty="module Empty\nend\n") == _hit(target="app.rb:run")


def test_nested_conditionals_scale_linearly():
    # Nesting is read from indentation, so n levels are about n*n/2 bytes (#10867): the unit of work is the input byte.
    def run(size: int) -> None:
        n = math.isqrt(2 * size)
        code = "class App\n" + "".join(f"{' ' * (i + 1)}if a\n" for i in range(n)) + "include A\n" + "end\n" * (n + 1)
        StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")

    assert_scales_linearly(run, 60_000, 480_000, repeats=3)
