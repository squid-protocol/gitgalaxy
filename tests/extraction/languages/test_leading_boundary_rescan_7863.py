"""#7863 re-scan (go, javascript, lua, ruby, swift, dart): a `\\b(...)` group must not lead with an alternation
member that starts with a non-word char (it can never match after whitespace). The re-scan found no functional miss;
this pins the constructs and guards the class."""

import re

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

LANGS = ["go", "javascript", "lua", "ruby", "swift", "dart"]

# Dead but count-neutral members: the tail alternative (`is`, `Array[..]`) still matches the same construct.
# `@todo` is in the shared GLOBAL_PLANNED_DEBT (all languages, IGNORECASE: the `todo` tail still counts it).
# Dart's annotation arm `@name\b(?:\([^)]*\))?`: the `\b` TRAILS the identifier run before it (`[...]*\b`), it is not a leading boundary
# in front of the `\(`, so the `\([^)]*\)` member is reachable (word char, then the paren).
ALLOWED = {
    ("ruby", "generics", "::T::"),
    ("dart", "safety", "!is"),
    ("dart", "func_start", "\\([^)]*\\)"),
    ("dart", "class_start", "\\([^)]*\\)"),
} | {(lang, "planned_debt", "@todo") for lang in LANGS}

CASES = [
    ("go", "sync_locks", "\tatomic.AddInt64(&x, 1)"),
    ("go", "sync_locks", "  sync.Map{}"),
    ("javascript", "globals", "  window.foo = 1"),
    ("lua", "cleanup", "  f:close()"),
    ("lua", "cleanup", "local x <close> = y"),
    ("ruby", "generics", "  x = T::Array[Integer]"),
    ("ruby", "generics", "  x = ::T::Array[Integer]"),
    ("ruby", "closures", "  a.each { |x| x }"),
    ("ruby", "closures", "f = ->(x) { x }"),
    ("swift", "reflection_metaprogramming", "  @objc func f()"),
    ("dart", "safety", "  if (x !is Foo) {}"),
]


@pytest.mark.parametrize("lang,rule,line", CASES)
def test_whitespace_preceded_construct_matches(lang, rule, line):
    assert LANGUAGE_DEFINITIONS[lang]["rules"][rule].search(line)


def _leading_b_members(pattern):
    """Top-level alternation members of every `\\b(` / `\\b(?:` group in `pattern`."""
    for m in re.finditer(r"(?<![\w\\])\\b\((?:\?:|(?!\?))", pattern):
        depth, members, i = 0, [""], m.end()
        while i < len(pattern):
            ch = pattern[i]
            if ch == "\\":
                members[-1] += pattern[i : i + 2]
                i += 2
                continue
            if ch == "[":
                # A character class is opaque: `(`, `)` and `|` inside it are literals, not groups.
                j = i + 1
                if pattern[j : j + 1] == "^":
                    j += 1
                if pattern[j : j + 1] == "]":
                    j += 1
                while j < len(pattern) and pattern[j] != "]":
                    j += 2 if pattern[j] == "\\" else 1
                members[-1] += pattern[i : j + 1]
                i = j + 1
                continue
            if ch == "[":
                # a character class is opaque: its `)`, `|` and `(` are literals, not group syntax (a negative lookahead such as
                # `(?![=.,;)\]}|&?+*/<>%-])` used to end the group early and read `&?+*/<>%-]` as an alternation member)
                j = i + 1
                if pattern[j : j + 1] == "^":
                    j += 1
                if pattern[j : j + 1] == "]":
                    j += 1
                while j < len(pattern) and pattern[j] != "]":
                    j += 2 if pattern[j] == "\\" else 1
                members[-1] += pattern[i : j + 1]
                i = j + 1
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            elif ch == "|" and depth == 0:
                members.append("")
                i += 1
                continue
            members[-1] += ch
            i += 1
        yield from members


@pytest.mark.parametrize("lang", LANGS)
def test_no_non_word_leading_member_behind_leading_boundary(lang):
    bad = []
    for rule, pat in LANGUAGE_DEFINITIONS[lang]["rules"].items():
        # A rule is a lazy pattern until something compiles it, so checking only `re.Pattern` made this test pass or fail by
        # test order (whatever ran earlier had compiled that language). Read the source text whichever form the rule is in.
        text = pat if isinstance(pat, str) else getattr(pat, "pattern", None)
        if not isinstance(text, str):
            continue
        for mem in _leading_b_members(text):
            if mem and not re.match(r"[\w(\[]|\\[wsdbWSD]|\?", mem) and (lang, rule, mem) not in ALLOWED:
                bad.append((rule, mem))
    assert not bad


def test_guard_treats_a_character_class_as_opaque():
    # `(`, `)` and `|` inside `[...]` are literals: they must not open, close or split a group.
    assert list(_leading_b_members(r"\b(?:foo[(|)]x|bar[^(]y)\b")) == ["foo[(|)]x", "bar[^(]y"]
    assert list(_leading_b_members(r"\b(?:a[]|]b|c)\b")) == ["a[]|]b", "c"]
