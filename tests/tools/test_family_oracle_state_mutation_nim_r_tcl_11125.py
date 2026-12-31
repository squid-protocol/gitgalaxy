"""#11125: `state_mutation` parser oracles for Nim, R and Tcl, and the rules they corrected."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import family_oracle as fo
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_WRAP = {
    "nim": "proc f(a: var seq[int]) =\n  {}\n",
    "r": "f <- function(p) {{\n  {}\n}}\n",
    "tcl": "proc f {{p}} {{\n    {}\n}}\n",
}
_WRITES = {
    "nim": [
        "result = 1",
        "result.add(1)",
        "a.b = 1",
        "a[0] = 1",
        "x += 1",
        "inc x",
        "inc(x)",
        "x.inc",
        "s.excl 1",
        'a.add "v"',
        "a.setLen(0)",
        "if p: x = 1",
        "if p: result = 1",
        "x = 1",
        "x = g(a)",
        'add(a, "v")',
        "clear(a)",
        "reset(x)",
    ],
    "r": [
        "x <<- 1",
        "1 ->> x",
        "assign('a', 1)",
        "x$a <- 1",
        "x$a = 1",
        "x@slot <- 1",
        "x[2] = 1",
        "x[[i]] <- 1",
        "names(x) <- v",
        "p <- c(p, 1)",
        "p <- 2",
    ],
    "tcl": [
        "set x 1",
        "set x {}",
        "set a.b 1",
        "set org.x.y [llength $p]",
        'set a(1) "v"',
        "set x [llength $p]",
        "incr n",
        "append s a",
        "lappend l 1",
        "lset l 0 1",
        "dict set d k v",
        "dict lappend d k v",
        "dict incr d k",
        "array set a {k v}",
    ],
}
_NOT_WRITES = {
    "nim": [
        "var x = 1",
        "let y = 2",
        "const z = 3",
        "g(k = 1)",
        "if a == b: discard",
        "if a <= b: discard",
        "discard a.add",
        'echo "x.y = 1"',
        "# a.b = 1",
        "var\n    x = 1\n    y = 2",
        "g(a,\n    k = 1)",
    ],
    "r": ["x <- 1", "g(k = 1)", "g(p = p)", "if (p == 1) stop()", "y <- g(p)"],
    "tcl": ["puts $p", "set p", "set a.b", "puts [set p]", "variable q", "global g", "dict get $p k"],
}
# Writes the oracle counts that the rule leaves out: a one-line routine body.
_RULE_GAPS = {"nim": "template t(i) = i.x = 0"}


def _oracle_sites(lang, statement):
    oracle = fo.get_oracle(lang)
    functions = oracle.index(_WRAP[lang].format(statement))
    return sum(oracle.count(fn)[0].get("mutation", 0) for (name, _), fn in functions.items() if name == "f")


def _rule_sites(lang, statement):
    if lang in ("nim", "r") and not statement.startswith("#"):  # a scope filter decides a plain assignment
        equations = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(_WRAP[lang].format(statement), "")
        return equations["equations"].get("state_mutation", 0)
    body = statement if not statement.startswith("#") else ""  # the engine drops comments before the rules
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"].findall(f"  {body}\n"))


def _cases(table):
    return [(lang, statement) for lang, statements in table.items() for statement in statements]


@pytest.mark.parametrize(("lang", "statement"), _cases(_WRITES))
def test_oracle_and_rule_count_a_write(lang, statement):
    pytest.importorskip("tree_sitter_language_pack")
    assert _oracle_sites(lang, statement) == 1
    assert _rule_sites(lang, statement) == 1


@pytest.mark.parametrize(("lang", "statement"), _cases(_NOT_WRITES))
def test_oracle_and_rule_leave_a_non_write(lang, statement):
    pytest.importorskip("tree_sitter_language_pack")
    assert _oracle_sites(lang, statement) == 0
    # The rule sees code with strings and comments already removed by the engine.
    if '"' not in statement:
        assert _rule_sites(lang, statement) == 0


@pytest.mark.parametrize(("lang", "statement"), list(_RULE_GAPS.items()))
def test_known_rule_gap(lang, statement):
    pytest.importorskip("tree_sitter_language_pack")
    assert _oracle_sites(lang, statement) == 1
    assert _rule_sites(lang, statement) == 0


@pytest.mark.parametrize(
    ("lang", "unit"),
    [("nim", "  a.b"), ("nim", "  if a:"), ("r", "x$a[1]"), ("r", "x <- a("), ("tcl", "set a(")],
)
def test_rules_scale_linearly(lang, unit):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"]
    assert_scales_linearly(lambda n: rule.findall(unit * n), 2000, 16000)
