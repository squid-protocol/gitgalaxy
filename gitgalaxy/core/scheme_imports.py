# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Import tokens of a Scheme / Racket file, read from its forms (#3641).

A Scheme load form names several targets, wraps them (`only`, `prefix`, ...) and
spells a library as a list, so one regex capture per form cannot read it. This
reads the file's datums in one pass with an explicit stack and returns:

* a library or module name, parts joined with `/` (`(chibi test)` -> `chibi/test`);
* a path string, spelled relative to the importing file (`"x.scm"` -> `./x.scm`).

Comments, `#;` data and quoted data are never read as imports.
"""

import re
from itertools import pairwise
from typing import Any

_TOKEN = re.compile(
    r"(?P<comment>;[^\n]*)"
    r"|(?P<block>#\|)"
    r"|(?P<skip>#;)"
    r"|(?P<char>#\\(?s:.)?)"
    r'|(?P<string>"(?:[^"\\]|\\(?s:.))*+"?)'
    r"|(?P<open>#?[(\[])"
    r"|(?P<close>[)\]])"
    r"|(?P<quote>#?['`]|#?,@?)"
    r"|(?P<symbol>\|[^|]*+\|?|[^\s()\[\]\";'`,|]+)"
)
_BLOCK = re.compile(r"\|#|#\|")

# An import set that wraps the library it imports from.
_WRAPPERS = frozenset({"only", "except", "prefix", "rename", "for", "library"})
_INCLUDES = frozenset({"include", "include-ci", "include-library-declarations", "load"})
# Racket `require` sub-forms: those whose arguments are all modules, and those
# whose module is one argument (the rest are identifiers).
_REQUIRE_ALL = frozenset({"for-syntax", "for-template", "for-label", "combine-in"})
_REQUIRE_AT = {"only-in": 1, "except-in": 1, "rename-in": 1, "prefix-in": 2, "for-meta": 2}


class _String(str):
    """A string literal, told apart from a symbol."""


def _read(code: str) -> list[list[Any]]:
    """Every list of code in the file, as nested lists. Quoted and `#;` data are left out."""
    forms: list[list[Any]] = []
    stack: list[list[Any]] = [[]]
    waiting = [0]  # per open list: the quote / `#;` prefixes waiting for a datum
    quoted: list[bool] = [False]  # per open list: whether it is itself data
    pos = 0

    def add(item: Any) -> None:
        if waiting[-1]:
            waiting[-1] -= 1
        else:
            stack[-1].append(item)

    while m := _TOKEN.search(code, pos):
        kind, token, pos = m.lastgroup, m.group(), m.end()
        if kind == "block":
            depth = 1
            for edge in _BLOCK.finditer(code, pos):
                depth += 1 if edge.group() == "#|" else -1
                pos = edge.end()
                if not depth:
                    break
            else:
                break
        elif kind == "skip":
            waiting[-1] += 1
        elif kind == "quote":
            if not waiting[-1]:  # `''x` and `,@'x` prefix one datum, `#;#;` skips two
                waiting[-1] = 1
        elif kind == "open":
            quoted.append(quoted[-1] or bool(waiting[-1]) or token.startswith("#"))
            stack.append([])
            waiting.append(0)
        elif kind == "close":
            if len(stack) > 1:
                done = stack.pop()
                waiting.pop()
                if not quoted.pop():
                    forms.append(done)
                add(done)
        elif kind == "string":
            add(_String(token[1:-1] if len(token) > 1 and token.endswith('"') else token[1:]))
        elif kind != "comment":
            add(token)
    # Lists still open at the end of the file (a truncated or unbalanced source).
    forms.extend(form for form, data in zip(stack[1:], quoted[1:], strict=True) if not data)
    return forms


def _symbol(item: Any) -> str:
    """`item` when it can name a module: a symbol that is not a keyword, literal or pattern."""
    if not isinstance(item, str) or isinstance(item, _String) or item.startswith(("#", ".")) or item == "_":
        return ""
    return item


def _library(spec: Any) -> str:
    """The `/`-joined name of one import set, wrappers removed; "" when it names none."""
    while isinstance(spec, list) and len(spec) > 1 and isinstance(spec[0], str) and spec[0] in _WRAPPERS:
        spec = spec[1]
    # Guile: `((a b) #:select (x))`.
    if isinstance(spec, list) and spec and isinstance(spec[0], list):
        spec = spec[0]
    if not isinstance(spec, list):
        return _symbol(spec)
    parts: list[str] = []
    for item in spec:
        part = _symbol(item)  # a trailing version list `(6)` ends the name
        if not part:
            break
        parts.append(part)
    return "/".join(parts)


def _path(text: str) -> str:
    """A path string as a token relative to the importing file; "" when it names no repo path."""
    if not text or text.startswith(("/", "~")) or "\n" in text:
        return ""
    return text if text.startswith(("./", "../")) else "./" + text


def _required(args: list[Any]) -> list[str]:
    """The targets of a Racket / SRFI `require` form."""
    tokens: list[str] = []
    todo: list[tuple[Any, bool]] = [(arg, True) for arg in args]  # (datum, may be a module name)
    while todo:
        item, module = todo.pop()
        if isinstance(item, _String):
            tokens.append(_path(item))
        elif not isinstance(item, list):
            tokens.append(_symbol(item) if module else "")
        elif item and isinstance(item[0], str):
            head = item[0]
            if head in ("quote", "planet", "lib"):
                continue
            at = _REQUIRE_AT.get(head)
            for index, arg in enumerate(item[1:], start=1):
                todo.append((arg, module and (head in _REQUIRE_ALL or index == at)))
    return tokens


def scheme_import_tokens(code: str) -> set[str]:
    """The import tokens of every load form in `code`, at any depth."""
    tokens: list[str] = []
    for form in _read(code):
        if not form or not isinstance(form[0], str) or isinstance(form[0], _String):
            continue
        head, args = form[0], form[1:]
        if head in ("import", "use-modules"):
            tokens.extend(_library(arg) for arg in args)
        elif head == "define-module":
            tokens.extend(_library(b) for a, b in pairwise(args) if a == "#:use-module")
        elif head in _INCLUDES:
            tokens.extend(_path(arg) for arg in args if isinstance(arg, _String))
        elif head == "require":
            tokens.extend(_required(args))
    return {token for token in tokens if token}


def scheme_declared_libraries(code: str) -> set[str]:
    """The `/`-joined names of the libraries `code` declares (#10126).

    `define-library`, an R6RS `library` with a body and a Guile `define-module` each name a library, whatever the
    file is called. A `(library (x))` with nothing after the name is a `cond-expand` requirement, not a declaration.
    """
    names: list[str] = []
    for form in _read(code):
        if not form or not isinstance(form[0], str) or isinstance(form[0], _String) or len(form) < 2:
            continue
        head = form[0]
        if head == "library" and len(form) < 3:
            continue
        if head in ("define-library", "library", "define-module") and isinstance(form[1], list):
            names.append(_library(form[1]))
    return {name for name in names if name}
