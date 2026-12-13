"""#10040: performance hardening of the file filter's patterns.

The filter reads a file before the per-file time budget starts, so each of its class-level patterns must scale
well by itself. The sweep times every such pattern on repeated units built from the characters its parts accept.
"""

import itertools
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402

from gitgalaxy.core.aperture import ApertureFilter  # noqa: E402

PATTERNS = {name: value for name, value in vars(ApertureFilter).items() if isinstance(value, re.Pattern)}
ATOMS = ("a", " ", "\t", "\n", "*", "&", ":", "<", "~", ",", "-", "(")
UNITS = sorted(set(ATOMS) | {a + b for a, b in itertools.product(ATOMS, repeat=2)})
LEADS = ("", "a", "a ", ",", "-")
# Head patterns only ever see one line of at most _DEF_LINE_MAX chars; multiline ones see a whole file window.
LINE_LENGTH = ApertureFilter._DEF_LINE_MAX
WINDOW_LENGTH = 40_000


def test_the_sweep_sees_the_patterns():
    assert {"_DEF_HEAD", "_DEF_NAME_ONLY", "_SQL_STRUCTURE_LINE", "_PIPELINE_KEY_PATTERN"} <= set(PATTERNS)


@pytest.mark.parametrize("name", sorted(n for n, p in PATTERNS.items() if not p.flags & re.MULTILINE))
def test_line_patterns_scale_on_repeated_units(name):
    pattern = PATTERNS[name]
    for lead, unit in itertools.product(LEADS, UNITS):
        text = (lead + unit * LINE_LENGTH)[: LINE_LENGTH - 1] + "!"
        assert_cpu_below(lambda t=text: pattern.search(t), REDOS_LIMIT_S, what=f"{name} on {lead!r} + {unit!r}")


@pytest.mark.parametrize("name", sorted(n for n, p in PATTERNS.items() if p.flags & re.MULTILINE))
@pytest.mark.parametrize("unit", [" ", "\t", "\n", " \n", "- \n", "a ", ", "])
def test_multiline_patterns_scale_on_a_file_window(name, unit):
    text = (unit * WINDOW_LENGTH)[:WINDOW_LENGTH] + "!"
    assert_cpu_below(lambda: list(PATTERNS[name].finditer(text)), REDOS_LIMIT_S, what=f"{name} on {unit!r}")


@pytest.mark.parametrize(
    "line",
    [
        "int main(void)",
        "char *name(void)",
        "char* name(void)",
        "const char * const *names (int n)",
        "static int a * * f(",
        "T &A::operator*(",
        "bool operator&&(const T &o)",
        "std::map<int*> *make(",
        "~Foo()",
        "    public int Count(string s)",
        "int f    (void)",
    ],
)
def test_definition_head_still_matches(line):
    assert ApertureFilter._DEF_HEAD.match(line)


@pytest.mark.parametrize("line", ["int f     (void)", "int *     (void)", "a b c d e f g(", "x = f(", "  (a)"])
def test_definition_head_still_refuses(line):
    assert not ApertureFilter._DEF_HEAD.match(line)


@pytest.mark.parametrize("head", ["if (x) {", "if*x (y) {", "while(more) {"])
def test_keyword_heads_are_not_definitions(head):
    assert ApertureFilter._has_definitions([head]) is False


@pytest.mark.parametrize(
    "line",
    [
        "totals as (select",
        "  , totals as (select",
        ",totals AS(x",
        "\t,\ttotals as (select",
        "  select a",
        "left join t",
    ],
)
def test_sql_structure_lines_still_count(line):
    assert ApertureFilter._SQL_STRUCTURE_LINE.search("x\n" + line + "\n")


def test_pipeline_keys_still_count():
    text = "\n\n   \njobs:\n  build:\n\n    steps :\n      - run: make\n      -\n        run: make\r\n"
    assert len(ApertureFilter._PIPELINE_KEY_PATTERN.findall(text)) == 4
