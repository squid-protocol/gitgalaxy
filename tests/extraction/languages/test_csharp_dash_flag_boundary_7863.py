"""#7863 (siblings of #4108): an alternation member that starts with a non-word char must not sit behind a
leading `\\b`, which can never match after whitespace or punctuation. C# carries no such member in its own
rules (the checklist line `csharp.py:600` went stale); this pins that for every rule."""

import re
import re._parser as sre_parse

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

CSHARP_RULES = LANGUAGE_DEFINITIONS["csharp"]["rules"]

# Shared (all-language) patterns, not C#'s own: `@todo` in GLOBAL_PLANNED_DEBT is a dead member behind `\b`
# (harmless: `TODO` matches inside it). Reported as a sibling gap; changing it moves every language's golden.
SHARED_EXEMPT = {"planned_debt", "fragile_debt"}


def _first_literal(seq):
    for op, av in seq:
        if op == sre_parse.LITERAL:
            return chr(av)
        if op == sre_parse.SUBPATTERN:
            return _first_literal(av[3])
        return None  # a class, repeat, branch...: not a bare leading literal
    return None


def _bad_members(seq):
    bad = []
    for i, (op, av) in enumerate(seq):
        if op == sre_parse.AT and av == sre_parse.AT_BOUNDARY and i + 1 < len(seq):
            nxt_op, nxt_av = seq[i + 1]
            branches = []
            if nxt_op == sre_parse.SUBPATTERN:
                inner = list(nxt_av[3])
                branches = [list(b) for b in inner[0][1][1]] if inner and inner[0][0] == sre_parse.BRANCH else [inner]
            elif nxt_op == sre_parse.BRANCH:
                branches = [list(b) for b in nxt_av[1]]
            for b in branches:
                lit = _first_literal(b)
                if lit is not None and not (lit.isalnum() or lit == "_"):
                    bad.append(lit)
        if op == sre_parse.SUBPATTERN:
            bad += _bad_members(list(av[3]))
        elif op == sre_parse.BRANCH:
            for b in av[1]:
                bad += _bad_members(list(b))
        elif op in (sre_parse.MAX_REPEAT, sre_parse.MIN_REPEAT):
            bad += _bad_members(list(av[2]))
    return bad


def test_scanner_catches_the_defect_shape():
    assert _bad_members(list(sre_parse.parse(r"\b(?:-Xmx|foo)\b"))) == ["-"]
    assert _bad_members(list(sre_parse.parse(r"(?<![\w-])(?:-Xmx|foo)"))) == []


@pytest.mark.parametrize("name", sorted(k for k, v in CSHARP_RULES.items() if isinstance(v, re.Pattern)))
def test_no_nonword_member_behind_leading_boundary(name):
    if name in SHARED_EXEMPT:
        pytest.skip("shared pattern, see SHARED_EXEMPT")
    pat = CSHARP_RULES[name]
    assert _bad_members(list(sre_parse.parse(pat.pattern, pat.flags))) == []


@pytest.mark.parametrize(
    "line",
    ["fixed (int* p = a) {}", "q = p->next;", "a\n  ->b", "stackalloc int[4]"],
)
def test_pointers(line):
    assert CSHARP_RULES["pointers"].search(line)


@pytest.mark.parametrize("line", ["xfixed(1)", "var nintx = 1;"])
def test_pointers_negatives(line):
    assert not CSHARP_RULES["pointers"].search(line)


@pytest.mark.parametrize(
    "line,target",
    [
        ("using System.Text;", "System.Text"),
        ("using static System.Math;", "System.Math"),
        ("global using System.IO;", "System.IO"),
        ("using L = System.Collections.Generic.List<string>;", "System.Collections.Generic.List"),
    ],
)
def test_dependency_capture(line, target):
    m = CSHARP_RULES["_dependency_capture"].search(line)
    assert m and m.group(1) == target
