"""#11125: the `state_mutation` parser oracle for Julia, and the rule scored against it."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import family_oracle as fo
from _timing import assert_scales_linearly

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_RULE = LANGUAGE_DEFINITIONS["julia"]["rules"]["state_mutation"]

# Each statement sits in `function f(x, v)`: the oracle and the rule must read it the same way.
_WRITES = [
    "x += 1",
    "x .|= v",
    "x .= v",
    "x[1] = v",
    "x[i][j] = v",
    "x.total = v",
    "parent(x)[!, v] = v",
    "x[1], x[2] = x[2], x[1]",
    "return x[v] = v",
    "v > 0 && (x[v] = v)",
    "@inbounds x[v] = v",
    "global count = v",
    "@. x = v + 1",
    "x = x + 1",
    "v = view(v, x[1]:x[2])",
    "push!(x, v)",
    "Base.empty!(x)",
    "sort!.(x)",
    "do_thing!(x)",
    "!delete_all!(x)",
]

_NOT_WRITES = [
    "count = 0",
    "local count = 0",
    "const N = 4",
    "count::Int = 0",
    "a, b = 1, 2",
    "if x == v\n g()\n end",
    "if x != v\n g()\n end",
    "if x <= v\n g()\n end",
    "y = !(x isa Int)",
    "g(x, copycols=false)",
    "g(x[1], key=v)",
    "y = (a=1, b=2)",
    "y = [a.b for a in x]",
    "function g!(a)\n end",
    "g!(a) = a",
    "Base.push!(a::Vector{Int},\n b) = a",
]


def _sites(statement: str) -> int:
    oracle = fo.get_oracle("julia")
    source = f"function f(x, v)\n {statement}\nend\n"
    fn = next(node for (name, _), node in oracle.index(source).items() if name == "f")
    return oracle.count(fn)[0].get("mutation", 0)


@pytest.mark.parametrize(("statement", "writes"), [(s, True) for s in _WRITES] + [(s, False) for s in _NOT_WRITES])
def test_oracle_and_rule_agree(statement, writes):
    assert bool(_sites(statement)) is writes, "oracle"
    assert bool(_RULE.search(statement)) is writes, "rule"


def test_a_plain_rebinding_is_a_gap_of_the_rule():
    """`x` is a parameter, so `x = v` writes existing state; one line cannot tell it from a first binding."""
    assert _sites("x = v")
    assert not _RULE.search("x = v")


@pytest.mark.parametrize(
    "statement",
    [
        "for i in x\n y = i\n end\n y = v",  # the loop's `y` is local to the loop
        "if v\n y = 1\n else\n y = 2\n end",  # one of two branches runs
    ],
)
def test_the_oracle_does_not_call_an_invisible_binding_a_rebind(statement):
    assert not _sites(statement)


def test_the_family_is_registered():
    assert "state_flux" in {f.column for f in fo.get_oracle("julia").families}


@pytest.mark.parametrize("unit", ["a[1], b.c, ", ")a.", "x = x(", "f.g.h!", "a!(((", "[[["])
def test_the_rule_is_linear(unit):
    assert_scales_linearly(lambda n: _RULE.findall(unit * n), 20_000, 160_000)
