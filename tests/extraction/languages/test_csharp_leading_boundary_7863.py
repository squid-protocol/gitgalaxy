"""#7863: csharp has no alternation member starting with a non-word char behind a leading `\\b`
(`\\b(?:a|\\.b\\()` can never match `.b(` after whitespace). Structural guard plus behaviour pins,
including the shared planned_debt `@todo` member that was dead."""

import re

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

RULES = LANGUAGE_DEFINITIONS["csharp"]["rules"]
WORDISH = re.compile(r"(\\[wbdsWDS]|[A-Za-z0-9_(\[]|[^\x00-\x7f])")


def _bad_alternatives(pattern):
    """Top-level alternatives of every `\\b(...)` group that begin with a literal non-word char."""
    bad = []
    for m in re.finditer(r"\\b\((?:\?:)?", pattern):
        i = m.end()
        depth, j, cur, alts = 1, i, i, []
        while j < len(pattern) and depth:
            c = pattern[j]
            if c == "\\":
                j += 2
                continue
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            elif c == "|" and depth == 1:
                alts.append(pattern[cur:j])
                cur = j + 1
            j += 1
        alts.append(pattern[cur : j - 1])
        bad += [a for a in alts if a and not WORDISH.match(a) and not a.startswith("?")]
    return bad


def test_no_nonword_first_alternative_behind_leading_boundary():
    offenders = {
        (k, tuple(_bad_alternatives(v.pattern)))
        for k, v in RULES.items()
        if getattr(v, "pattern", None) and _bad_alternatives(v.pattern)
    }
    assert not offenders


def test_guard_detects_the_defect_shape():
    assert _bad_alternatives(r"\b(?:a|@b)") == ["@b"]
    assert not _bad_alternatives(r"\b(?:a|b)\b|@b")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("// @todo wire this up", 1),
        ("\t@todo x", 1),
        ("x@todo", 1),
        ("// TODO: x", 1),
        ("// todo-ish-identifier", 0),
        ("// 待办", 1),
        ("// nothing here", 0),
    ],
)
def test_planned_debt_counts_todo_forms(text, expected):
    assert len(RULES["planned_debt"].findall(text)) == expected


@pytest.mark.parametrize(
    "rule,text",
    [
        ("listeners", "  handler += OnX;"),  # ruling 2026-12-29 (#12170): not events'
        ("pointers", "  p->x = 1;"),
        ("dependency_injection", "  [Inject] IFoo foo;"),
    ],
)
def test_top_level_nonword_members_match_after_whitespace(rule, text):
    assert RULES[rule].search(text)
