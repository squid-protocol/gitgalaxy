"""The code a Java or Apex class runs outside every method (#10708).

A field initialiser (`int v = helper();`), a static initialiser (`static { helper(); }`) and an Apex property
accessor (`get { return load(); }`) sit in no function unit, so their calls had no caller. The detector hands the
text left after the sliced units are blanked to `module_text`, which blanks what is not a call either, so the
rest can be read as the module unit's calls (C8: a call dropped is better than one given a wrong caller):

* an annotation (`@Table(name = "t")`): its arguments are values, not calls;
* a declaration with a parameter list and no body the slicer took: an interface or abstract method
  (`int size();`), an annotation member, a record header (`record P(int x) {`), with a trailing `throws` list.

A statement head is the text between the last `;` `{` `}` and the `(`; it is a declaration when it is two or more
plain words (a type and a name) and no `new`, `=`, operator or control keyword. Every loop is bounded by the
text and every pattern is a single bounded class run.
"""

from __future__ import annotations

import re

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

JAVA_MODULE_LANGS = ("java", "apex", "groovy")

_NON_NEWLINE = re.compile(r"[^\n]")
_WORD = r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}"
_ANNOTATION = re.compile(r"@" + _WORD + r"(?:\.[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}){0,8}")
_GENERICS = re.compile(r"<[^<>]{0,200}>")
_HEAD_WORDS = re.compile(r"[" + ID_START + r"][" + ID_CONTINUE + r".]{0,255}")
_PLAIN_HEAD = re.compile(r"[\s" + ID_CONTINUE + r".<>,?\[\]&]{1,400}")
_THROWS = re.compile(r"[ \t\r\n]{0,40}throws\b[^;{]{0,300}")
# words that start a statement and make `word name(` a call, not a declaration
_STATEMENT_WORDS = frozenset(
    {
        "new",
        "return",
        "throw",
        "else",
        "do",
        "if",
        "for",
        "while",
        "switch",
        "try",
        "catch",
        "finally",
        "synchronized",
        "assert",
        "case",
        "default",
        "yield",
        "await",
        "super",
        "this",
    }
)
_BOUNDARY = frozenset(";{}")


_PAREN_RE = re.compile(r"[()]")


def _pairs(safe: str) -> dict[int, int]:
    """Each `(` index -> its `)` index, one pass; unbalanced text leaves an opener unpaired."""
    pairs: dict[int, int] = {}
    stack: list[int] = []
    for m in _PAREN_RE.finditer(safe):
        i = m.start()
        if safe[i] == "(":
            stack.append(i)
        elif stack:
            pairs[stack.pop()] = i
    return pairs


def _head_start(safe: str, opener: int) -> int:
    """Index just after the last `;` `{` `}` before `opener` (the start of its statement)."""
    i = opener - 1
    depth = 0
    while i >= 0:
        ch = safe[i]
        if ch == ")":
            depth += 1
        elif ch == "(":
            if depth == 0:
                break  # an enclosing call's argument: not a statement head
            depth -= 1
        elif ch in _BOUNDARY and depth == 0:
            break
        i -= 1
    return i + 1


def _is_declaration(head: str) -> bool:
    """True when `head` (a statement's text before its `(`) is a type and a name, so `(` opens a parameter list."""
    if not _PLAIN_HEAD.fullmatch(head):
        return False  # an operator, a `=` or a paren group: an expression
    stripped = head
    while True:
        smaller = _GENERICS.sub("", stripped)
        if smaller == stripped:
            break
        stripped = smaller
    words = _HEAD_WORDS.findall(stripped)
    return len(words) >= 2 and not _STATEMENT_WORDS.intersection(words)


def module_text(text: str, safe: str) -> str:
    """`text` with annotations and bodiless declarations blanked (newlines kept). `safe` is its literal-shielded copy."""
    spans: list[tuple[int, int]] = []
    pairs = _pairs(safe)
    for m in _ANNOTATION.finditer(safe):
        end = m.end()
        after = end
        while after < len(safe) and safe[after] in " \t":
            after += 1
        if after < len(safe) and safe[after] == "(" and after in pairs:
            end = pairs[after] + 1
        spans.append((m.start(), end))
    annotations = sorted(spans)
    blanked = _blank(safe, annotations)
    reach = 0
    for opener in sorted(pairs):
        if opener < reach:
            continue  # inside a span already taken, or inside a call's arguments
        closer = pairs[opener]
        start = _head_start(blanked, opener)
        if _is_declaration(blanked[start:opener]):
            end = closer + 1
            throws = _THROWS.match(blanked, end)
            if throws:
                end = throws.end()
            spans.append((start, end))
        reach = closer + 1
    return _blank(text, sorted(spans))


def _blank(text: str, spans: list[tuple[int, int]]) -> str:
    parts: list[str] = []
    prev = 0
    for a, b in spans:
        if b <= prev:
            continue
        a = max(a, prev)
        parts.append(text[prev:a])
        parts.append(_NON_NEWLINE.sub(" ", text[a:b]))
        prev = b
    parts.append(text[prev:])
    return "".join(parts)
