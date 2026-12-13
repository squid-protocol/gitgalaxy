"""#10123: a ruby method defined by a block with a literal name (`define_method`) is a unit of its own."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction"))
from _extraction_harness import assert_redos_immune  # noqa: E402

from gitgalaxy.core.detector import _RUBY_DEFINE_METHOD_HEAD, StructuralExtractor  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def _units(code):
    found = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: (f["start_line"], f["end_line"], f["calls_out_to"]) for f in found}


@pytest.mark.parametrize(
    "head",
    [
        "define_method(:main) do",
        "define_method :main do |a, b = 1|",
        'define_method("main") do',
        "define_method 'main' do",
        'define_method(:"main") do',
        "self.define_method(:main) do",
        "define_singleton_method(:main) do |a|",
        "self.define_singleton_method :main do",
    ],
)
def test_a_do_block_with_a_literal_name_is_a_unit(head):
    units = _units(f"class App\n  {head}\n    run()\n  end\n\n  def other\n    z()\n  end\nend\n")
    assert units["main"] == (2, 4, ["run"])
    assert units["other"] == (6, 8, ["z"])


@pytest.mark.parametrize(
    ("code", "span"),
    [
        ("class App\n  define_method(:main) { run() }\nend\n", (2, 2)),
        ("class App\n  define_method(:main) do run() end\nend\n", (2, 2)),
        ("class App\n  define_method(:main) {\n    run()\n  }\nend\n", (2, 4)),
        ("define_method(:main) { run() }\n", (1, 1)),
        ("define_method(:main) {\n  run()\n}\n", (1, 3)),
        ("define_method(:main) do\n  run()\nend\n", (1, 3)),
    ],
)
def test_brace_and_one_line_bodies(code, span):
    units = _units(code)
    assert units["main"] == (*span, ["run"])
    # At top level the body's lines are not read a second time as top-level code.
    assert "__global_context__" not in units


def test_control_flow_inside_the_body_stays_in_it():
    units = _units("class App\n  define_method(:a?) do |x|\n    if x\n      run()\n    end\n  end\nend\n")
    assert units["a?"] == (2, 6, ["run"])


@pytest.mark.parametrize(
    "code",
    [
        # no block on the head line
        "class App\n  define_method(:main, instance_method(:run))\n  def other\n    z()\n  end\nend\n",
        # interpolated or variable name
        'class App\n  define_method("#{n}_x") do\n    run()\n  end\nend\n',
        "class App\n  define_method(name) do\n    run()\n  end\nend\n",
        # another receiver
        "class App\n  other.define_method(:main) do\n    run()\n  end\nend\n",
        # text, not code
        "def m\n  s = <<~X\n    define_method(:main) do\n      run()\n    end\n  X\n  s\nend\n",
        "# define_method(:main) do\n",
        'x = "define_method(:main) do"\n',
    ],
)
def test_declares_no_unit(code):
    assert "main" not in _units(code)


def test_head_regex_is_redos_immune():
    for payload in ("define_method(:" + "a" * 100_000, "define_method" + " " * 100_000):
        assert_redos_immune(_RUBY_DEFINE_METHOD_HEAD, payload)
