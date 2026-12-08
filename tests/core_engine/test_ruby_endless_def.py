"""#10128: a ruby endless method (`def name = expr`) has no `end`, so its unit stops where its body does."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction"))
from _extraction_harness import assert_redos_immune

from gitgalaxy.core import ruby_endless
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _units(code, lang="ruby"):
    found = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: (f["start_line"], f["end_line"], f["calls_out_to"]) for f in found}


# What follows the method in every case: none of it may belong to the endless unit.
_AFTER = "\n  attr_reader :x\n  sig { returns(later()) }\n  def other\n    z()\n  end\nend\n"


def _in_class(method):
    units = _units("class App\n" + method + _AFTER)
    lines = method.count("\n") + 1
    # `other` keeps its own span, so nothing above it was left open.
    assert units["other"] == (lines + 4, lines + 6, ["z"])
    return units


@pytest.mark.parametrize(
    ("head", "name"),
    [
        ("def main", "main"),
        ("def main()", "main"),
        ("def main(a, b)", "main"),
        ("def main(a = (1 + 2), b: pick(a))", "main"),
        ("def self.main(a)", "main"),
        ("private def main", "main"),
        ("def main?", "main?"),
        ("def main!(*a, **k, &b)", "main!"),
    ],
)
def test_head_forms(head, name):
    units = _in_class(f"  {head} = run()")
    assert units[name][:2] == (2, 2)
    assert "run" in units[name][2]
    assert "later" not in units[name][2]


def test_parameters_over_several_lines():
    units = _in_class("  def main(a,\n           b = 2) = run(a, b)")
    assert units["main"] == (2, 3, ["run"])


@pytest.mark.parametrize("name", ["==", "<=>", "[]", "[]=", "+", "<<", "!"])
def test_operator_methods_leave_no_scope_open(name):
    _in_class(f"  def {name}(o) = run(o)")


@pytest.mark.parametrize(
    "method",
    [
        "  def main =\n    run()",
        "  def main = a()\n    .b()\n    .run()",
        "  def main = a()\n    # then\n    .b()\n    .run()",
        "  def main = a() &&\n    run()",
        "  def main = a() ||\n    b() +\n    run()",
        "  def main = a()\n    || run()",
        "  def main = [\n    run(),\n  ]",
        "  def main = run(1,\n    2)",
        "  def main = {\n    k: run(),\n  }",
        "  def main = items.map do |i|\n    run(i)\n  end",
        "  def main = if ready?\n    run()\n  else\n    nil\n  end",
        "  def main = case kind\n  when 1 then run()\n  end",
        "  def main = begin\n    run()\n  end",
        "  def main = ready? ?\n    run() :\n    nil",
    ],
)
def test_a_body_over_several_lines(method):
    units = _in_class(method)
    assert units["main"][:2] == (2, method.count("\n") + 2)
    assert "run" in units["main"][2]


@pytest.mark.parametrize(
    "method",
    [
        "  def main = run() if ready?",
        "  def main = run() unless done",
        "  def main = if ready? then run() else nil end",
        "  def main = items.map { |i| run(i) }",
        '  def main = run("a ) { end do")',
        "  def main = run() # then (",
    ],
)
def test_a_one_line_body_ends_on_its_line(method):
    units = _in_class(method)
    assert units["main"][:2] == (2, 2)
    assert "run" in units["main"][2]


def test_a_heredoc_body_runs_to_its_terminator():
    units = _in_class("  def main = <<~TEXT.run()\n    def not_a_method = nope()\n    end\n  TEXT")
    assert units["main"][:2] == (2, 5)
    assert "run" in units["main"][2]
    assert "not_a_method" not in units


def test_several_in_a_singleton_class_keep_their_own_calls():
    code = (
        "class App\n  class << self\n    def command = one()\n\n    def dev? = two()\n  end\n\n  private\n\n"
        "  sig { later() }\n  def cmd(&block)\n    three()\n  end\nend\n"
    )
    units = _units(code)
    assert units["command"] == (3, 3, ["one"])
    assert units["dev?"] == (5, 5, ["two"])
    assert units["cmd"] == (11, 13, ["three"])


def test_at_top_level_the_line_is_read_once():
    units = _units("def main = run()\n\ndef other\n  z()\nend\n")
    assert units["main"] == (1, 1, ["run"])
    assert units["other"] == (3, 5, ["z"])
    assert "__global_context__" not in units


@pytest.mark.parametrize(
    "method",
    [
        "def main =\n  if ready?\n    run()\n  end",
        "def main = if ready?\n    run()\n  end",
        "def main = [\n  items.map do |i|\n    run(i)\n  end,\n]",
        "def main = items.each do |i|\n  run(i)\nend",
    ],
)
def test_a_top_level_body_with_blocks_is_one_unit(method):
    found = StructuralExtractor("ruby", LANGUAGE_DEFINITIONS).splice(method + "\n\nz()\n", "")["functions"]
    named = [f for f in found if f["name"] != "__global_context__"]
    assert [(f["name"], f["start_line"], f["end_line"]) for f in named] == [("main", 1, method.count("\n") + 1)]
    assert "run" in named[0]["calls_out_to"]
    # Only the call after the method is top-level code.
    assert [f["calls_out_to"] for f in found if f["name"] == "__global_context__"] == [["z"]]


@pytest.mark.parametrize(
    "head",
    [
        "def main=(value)",
        "def ==(other)",
        "def []=(key, value)",
        "def main(a = 1)",
        "def main a, b = 1",
        "def main a = 1",
    ],
)
def test_a_head_that_only_looks_endless_keeps_its_end(head):
    lines = [f"  {head}\n", "    run()\n", "  end\n"]
    # `def main a = 1` is a paren-less head with a default: ruby reads `a = 1` as the parameter, not a body.
    net = [1, 0, -1]
    assert ruby_endless.endless_methods(lines, lines, net) == {}
    assert net == [1, 0, -1]


def test_def_text_in_a_string_or_comment_is_not_a_head():
    units = _units('class App\n  def main\n    log("def fake = x()")  # def other = y()\n    run()\n  end\nend\n')
    assert units["main"][:2] == (2, 5)
    assert "fake" not in units
    assert "other" not in units


def test_crystal_has_no_endless_method():
    units = _units("class App\n  def main(a) =\n    run()\n  end\nend\n", lang="crystal")
    assert units["main"][:2] == (2, 4)


@pytest.mark.parametrize(
    "pattern", [ruby_endless._HEAD, ruby_endless._OPEN_TAIL, ruby_endless._HEREDOC], ids=["head", "tail", "heredoc"]
)
def test_patterns_are_redos_immune(pattern):
    for payload in ("def " * 5000, "def a." * 5000, "<<~" * 5000, " " * 20000 + "x", "a:" * 10000):
        assert_redos_immune(pattern, payload)
