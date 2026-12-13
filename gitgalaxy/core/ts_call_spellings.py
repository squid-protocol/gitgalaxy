"""TypeScript calls whose callee is parted from its `(` by type syntax, made visible to the call scan (#10128).

`build<A | B>(x)`, `new Map<K, { a: A }>()` and `(this.emit as any)(x)` call `build`, `Map` and `emit`, but the
`calls_out` pattern reads only a bare name, a few simple type arguments and a `(`. `read_typed_calls` blanks the type
syntax (length and newlines kept, so offsets and line numbers hold) and leaves the plain `name(` for the pattern:

* a type-argument list that touches its name and is closed by `>(` or `>?.(`: unions, intersections, object, tuple,
  literal and function types, any depth;
* a parenthesised cast or non-null callee: `(x as T)(`, `(x satisfies T)(`, `(x!)(`, `(<T>x)(`.

Doubt means the text is left alone. A comparison (`a<b || c>(d)`), a type-parameter list of a declaration
(`<T extends A>`, `<T = A>`), an argument list (`f(x as T)(y)`) and a dynamic callee (`(a || b)(x)`) are not rewritten.
Every scan is bounded, so the pass is linear in the text.
"""

import bisect
import re

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

_SCAN_LIMIT = 400  # the longest type-argument list or cast read
_PAIRS = {")": "(", "]": "[", "}": "{", ">": "<"}
_NEVER_IN_A_TYPE = frozenset("+*%^~!@#")

_NAME = rf"[{ID_START}$][{ID_CONTINUE}$]{{0,100}}"
_PATH = rf"{_NAME}(?:!?\??\.{_NAME}){{0,6}}"
_ARGS_OPEN = re.compile(rf"(?:(?<=[{ID_CONTINUE}$])|(?<=\?\.))<(?![<=])")
_ARGS_TAIL = re.compile(r">(?:\?\.)?\(")
# A string-literal type. No bracket or `;` inside, so a scan that starts inside a string cannot swallow code.
_LITERAL_TYPE = re.compile(r"\"[^\"\n(){};]{0,100}\"|'[^'\n(){};]{0,100}'|`[^`\n(){};]{0,100}`")
_COMMENT = re.compile(r"//[^\n]{0,300}|/\*(?:[^*]|\*(?!/)){0,300}\*/")
_EXTENDS = re.compile(rf"(?<![{ID_CONTINUE}$.])extends(?![{ID_CONTINUE}$])")

_CAST_OPEN = re.compile(rf"\((?=[ \t\n]{{0,50}}(?:<|{_PATH}(?:!|[ \t\n]{{1,50}}(?:as|satisfies)[ \t\n])))")
_CAST = re.compile(
    rf"[ \t\n]{{0,50}}(?:<[^<>()]{{0,100}}>[ \t\n]{{0,50}})?(?P<path>{_PATH})"
    rf"(?:!|[ \t\n]{{1,50}}(?:as|satisfies)[ \t\n](?P<type>[\s\S]{{1,300}}?))?[ \t\n]{{0,50}}"
)
_CALLED = re.compile(r"[ \t]{0,50}(?:\?\.)?\(")
_LAST_WORD = re.compile(rf"[{ID_CONTINUE}$]{{1,100}}\Z")
# After one of these a `(` opens an expression; after any other name it opens that name's argument list.
_EXPRESSION_KEYWORDS = frozenset(
    ("await", "case", "delete", "do", "else", "in", "of", "return", "throw", "typeof", "void", "yield")
)


def _blank(chars: list[str], start: int, end: int) -> None:
    for i in range(start, end):
        if chars[i] != "\n":
            chars[i] = " "


def _close_of_type(text: str, open_at: int, commas: bool = True) -> int:
    """Index of the `>` closing the `<` at `open_at`, or -1 when what lies between cannot be a type."""
    stack: list[str] = []
    i = open_at
    stop = min(len(text), open_at + _SCAN_LIMIT)
    while i < stop:
        c = text[i]
        if c in "\"'`":
            literal = _LITERAL_TYPE.match(text, i)
            if literal is None:
                return -1
            i = literal.end()
            continue
        if c == "/":
            comment = _COMMENT.match(text, i)
            if comment is None:
                return -1
            i = comment.end()
            continue
        if c == "=":
            if text[i + 1 : i + 2] != ">":  # `=>` of a function type; a bare `=` is a default or an assignment
                return -1
            i += 2
            continue
        if c in "<([{":
            stack.append(c)
        elif c in _PAIRS:
            if not stack or stack.pop() != _PAIRS[c]:
                return -1
            if not stack:
                return i
        elif (
            c in _NEVER_IN_A_TYPE
            or (c in "&|" and text[i + 1 : i + 2] == c)
            or (c == "-" and not text[i + 1 : i + 2].isdigit())
            or (c == ";" and stack[-1] != "{")
            or (c == "?" and stack == ["<"])
            or (c == "," and not commas and len(stack) == 1)
            or (c == "\n" and text[i + 1 : i + 2] == "\n")
            or (len(stack) == 1 and c == "e" and _EXTENDS.match(text, i))
        ):
            return -1
        i += 1
    return -1


def _blank_type_arguments(text: str) -> str:
    tails = [m.start() for m in _ARGS_TAIL.finditer(text)]
    if not tails:
        return text
    chars = list(text)
    done = 0
    for m in _ARGS_OPEN.finditer(text):
        start = m.start()
        nearest = bisect.bisect_right(tails, start)
        if start < done or nearest == len(tails) or tails[nearest] - start > _SCAN_LIMIT:
            continue
        close = _close_of_type(text, start)
        if close < 0 or not _ARGS_TAIL.match(text, close):
            continue
        _blank(chars, start, close + 1)
        done = close + 1
    return "".join(chars)


def _closing_paren(text: str, open_at: int) -> int:
    depth = 0
    for i in range(open_at, min(len(text), open_at + _SCAN_LIMIT)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _opens_an_expression(text: str, at: int) -> bool:
    """True when the `(` at `at` is no argument or parameter list of what stands before it."""
    i = at - 1
    while i >= 0 and text[i] in " \t":
        i -= 1
    if i < 0:
        return True
    if text[i] in ")]" or (text[i] == ">" and text[i - 1 : i] != "="):
        return False
    word = _LAST_WORD.search(text, max(0, i - 100), i + 1)
    return word is None or word.group(0) in _EXPRESSION_KEYWORDS


def _blank_cast_callees(text: str) -> str:
    chars = list(text)
    for m in _CAST_OPEN.finditer(text):
        open_at = m.start()
        close = _closing_paren(text, open_at)
        if close < 0 or not _CALLED.match(text, close + 1) or not _opens_an_expression(text, open_at):
            continue
        cast = _CAST.fullmatch(text, open_at + 1, close)
        # a path alone, `(f)(x)`, is no cast
        if cast is None or text[open_at + 1 : close].strip() == cast.group("path"):
            continue
        kind = cast.group("type")
        if kind is not None and _close_of_type(f"<{kind}>", 0, commas=False) != len(kind) + 1:
            continue
        _blank(chars, open_at, cast.start("path"))
        _blank(chars, cast.end("path"), close + 1)
    return "".join(chars)


def read_typed_calls(text: str) -> str:
    """`text` with the type syntax between a callee and its `(` blanked, keeping every length and newline."""
    if "<" in text:
        text = _blank_type_arguments(text)
    if ")(" in text or ")?.(" in text or ") (" in text:
        text = _blank_cast_callees(text)
    return text
