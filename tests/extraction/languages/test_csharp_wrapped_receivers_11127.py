"""#11127: C#'s calls view reads through the syntax that hides a receiver's name (`x!.F()`, `((T)x).F()`)."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_cpu_below  # noqa: E402

REWRITE = LANGUAGE_DEFINITIONS["csharp"]["rules"]["_calls_out_rewrite"]


@pytest.mark.parametrize(
    ("line", "receiver"),
    [
        ("motor!.Run();", "motor"),
        ("x => ((Motor)x).Run();", "Motor"),
        ("    (motor).Run();", "motor"),
        ("    ((Motor)o).Run();", "Motor"),
        ("    (o as Motor).Run();", "Motor"),
        ("    ((Motor)o)?.Run();", "Motor"),
        ("return (this.motor).Run();", "this.motor"),
        ("    (new Motor()).Run();", "new Motor()"),
    ],
)
def test_receiver_is_uncovered(line, receiver):
    out = REWRITE(line)
    assert len(out) == len(line)
    assert out.replace(" ?.", "?.").split(".Run")[0].rstrip(" ?").endswith(receiver)
    assert "(o" not in out and "(motor" not in out


@pytest.mark.parametrize(
    "line",
    [
        "Make(motor).Run();",  # an argument list, not a wrapped receiver
        "typeof(Motor).GetMethod(name);",
        "if (a != b) Run();",
        "Make<int>(x).Run();",
        "if (ok) (motor).Run();",  # open: after `)` it reads like `f(a)(b)`
    ],
)
def test_other_parentheses_are_left_alone(line):
    assert REWRITE(line) == line


def test_long_unclosed_receivers_are_linear():
    assert_cpu_below(lambda: REWRITE("= (" * 20000 + "((A)" * 20000 + "x" + " " * 20000), 1.0)


def test_blank_run_before_an_unclosed_as_cast_is_linear():
    assert_cpu_below(lambda: REWRITE("(n\tas\tA\t" + "\t" * 54773 + "s"), 1.0)
