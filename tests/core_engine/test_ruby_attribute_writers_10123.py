"""#10123: `recv.name = v` calls `name=`; `recv.name += v` calls `name` and `name=`.

The whole operator class, the look-alikes that are no write, and the accuracy reference naming the same calls.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import call_graph_accuracy as cga  # noqa: E402

from gitgalaxy.standards.language_standards._shared_patterns import CALLS_OUT_RUBY, ruby_open_writers  # noqa: E402
from gitgalaxy.standards.language_standards.languages.crystal import DEFINITION as CRYSTAL  # noqa: E402


def calls(line: str) -> list[str]:
    return [m.group(1) for m in CALLS_OUT_RUBY.finditer(ruby_open_writers("  " + line + "\n"))]


@pytest.mark.parametrize("receiver", ["g.", "g&.", "self.", "@g.", "@@g.", "$g.", "a.b.", "A::B.", "g[0].", "f(1)."])
def test_plain_write_calls_the_writer(receiver: str) -> None:
    for spacing in (" = ", "=", "  =  "):
        found = calls(f"{receiver}title{spacing}1")
        assert "title=" in found, spacing
        assert "title" not in found, spacing


@pytest.mark.parametrize("op", ["||=", "&&=", "+=", "-=", "*=", "/=", "%=", "**=", "|=", "&=", "^=", "<<=", ">>="])
def test_compound_write_calls_reader_and_writer(op: str) -> None:
    assert calls(f"g.title {op} 1") == ["title", "title="]
    assert calls(f"a.b.title{op}1") == ["b", "title", "b", "title="]


@pytest.mark.parametrize("op", ["==", "===", "!=", "<=", ">=", "<=>", "=~", "=>"])
def test_comparisons_are_not_writes(op: str) -> None:
    assert calls(f"g.title {op} x") == ["title"]


@pytest.mark.parametrize("line", ["title = 1", "def self.title = 1", "def self.title=(v)", "(0..n).step"])
def test_no_writer_call_without_a_write(line: str) -> None:
    assert not [c for c in calls(line) if c.endswith("=")]


def test_compound_write_on_a_complex_receiver_keeps_the_reader_only() -> None:
    assert calls("f(1).title += 1") == ["f", "title"]


def test_rewrite_keeps_the_line_count() -> None:
    text = "a.x = 1\n\nb.y ||=\n  2\nc.z\n"
    assert ruby_open_writers(text).count("\n") == text.count("\n")


def test_crystal_reads_the_shared_pattern_unchanged() -> None:
    # #10123: Crystal's own rewrite only blanks a generic receiver's type arguments; it is not Ruby's writer rewrite
    assert CRYSTAL["rules"].get("_calls_out_rewrite") is not ruby_open_writers
    assert CRYSTAL["rules"]["_calls_out_rewrite"]("  g.title = 1\n") == "  g.title = 1\n"
    assert [m.group(1) for m in CALLS_OUT_RUBY.finditer("  g.title=1\n")] == ["title"]


def node(kind: str, parent: object = None, receiver: bool = True) -> SimpleNamespace:
    fields = {"receiver": object()} if receiver else {}
    return SimpleNamespace(id=1, type=kind, parent=parent, child_by_field_name=fields.get)


@pytest.mark.parametrize(
    ("parent", "expected"),
    [
        ("assignment", ["title="]),
        ("operator_assignment", ["title", "title="]),
        ("left_assignment_list", ["title="]),
        ("binary", ["title"]),
    ],
)
def test_reference_names_the_writer(parent: str, expected: list[str]) -> None:
    holder = SimpleNamespace(type=parent)
    call = node("call", holder)
    holder.child_by_field_name = {"left": call}.get
    assert cga._ruby_write_names(call, "title") == expected


def test_reference_leaves_the_right_side_and_bare_calls() -> None:
    holder = SimpleNamespace(type="assignment", child_by_field_name={"left": SimpleNamespace(id=2)}.get)
    assert cga._ruby_write_names(node("call", holder), "title") == ["title"]
    assert cga._ruby_write_names(node("call", holder, receiver=False), "title") == ["title"]
