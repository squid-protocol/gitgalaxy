"""The code a Go or Rust file runs outside every function (#10708).

Both languages allow only declarations outside a function, and only one part of a declaration runs: the initialiser.
So `module_text` keeps those expressions and blanks everything else (a whitelist: an interface method, a `#[derive(..)]`
attribute, a tuple struct or a `macro_rules!` pattern all look like calls and are none). C8: a call dropped is better
than one given a wrong caller.

* Go: the right side of a column-0 `var` / `const`, alone or in a `( ... )` group;
* Rust: the right side of a `const NAME: T =` / `static NAME: T =` item, at any depth (an associated const sits in an
  `impl` or `trait`). Not read: a `macro_rules!` or `quote!` body (a template, not code), a `fn` body (that function
  already owns its calls), a block initialiser that declares items (`const _: () = { fn f() {} };`), and a const
  generic's default (`<const N: usize = 4>`), which is not an item.

A call inside a type (`[u8; size()]`) is not read. `safe` is the literal-shielded copy of `text`, index for index;
newlines are kept. Each file is walked once per declaration, and every pattern is a bounded class run.
"""

from __future__ import annotations

import re

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

DECL_MODULE_LANGS = ("go", "rust")

_NON_NEWLINE = re.compile(r"[^\n]")
_OPENERS = "([{"
_CLOSERS = ")]}"

_GO_DECL = re.compile(r"^(?:var|const)\b[ \t]{0,16}", re.MULTILINE)
# a line ending in one of these ends its statement (Go's semicolon insertion)
_GO_LINE_END = re.compile(r"[" + ID_CONTINUE + r"\"'`)\]}]|\+\+|--")

_RUST_ITEM = re.compile(
    r"\b(?:const|static[ \t\r\n]{1,16}(?:(?:mut|ref)\b)?)[ \t\r\n]{0,16}(?:r#)?"
    r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}[ \t\r\n]{0,16}:(?!:)"
)
_RUST_TEMPLATE = re.compile(
    r"\b(?:macro_rules![ \t\r\n]{0,16}[" + ID_CONTINUE + r"#]{1,128}|quote(?:_spanned)?!)[ \t\r\n]{0,16}(?=[({\[])"
)
_RUST_FN = re.compile(r"\bfn[ \t\r\n]{1,16}(?:r#)?[" + ID_START + r"]")
_RUST_NESTED_ITEM = re.compile(r"\b(?:fn|struct|enum|impl|trait|mod|union)\b")
_RUST_VISIBILITY = re.compile(r"(?:\bpub[ \t]{0,8}\([^()]{0,200}\)|\b(?:pub|default))$")


def _group_end(safe: str, opener: int) -> int:
    """Index after the bracket closing `safe[opener]`, or the end of the text."""
    depth = 0
    for i in range(opener, len(safe)):
        if safe[i] in _OPENERS:
            depth += 1
        elif safe[i] in _CLOSERS:
            depth -= 1
            if depth == 0:
                return i + 1
    return len(safe)


def _go_line_ends(text: str, newline: int) -> bool:
    i = newline - 1
    while i >= 0 and text[i] in " \t\r":
        i -= 1
    return i < 0 or text[i] == "\n" or bool(_GO_LINE_END.match(text[i])) or text[i - 1 : i + 1] in ("++", "--")


def _go_spec(safe: str, text: str, start: int) -> tuple[int | None, int]:
    """One `name T = expr` spec from `start`: (index after its `=`, or None; index where it ends)."""
    depth = 0
    value: int | None = None
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch in _OPENERS:
            depth += 1
        elif ch in _CLOSERS:
            if depth == 0:
                return value, i  # the group's `)`
            depth -= 1
        elif depth:
            continue
        elif ch == ";" or (ch == "\n" and _go_line_ends(text, i)):
            return value, i
        elif ch == "=" and value is None:
            value = i + 1
    return value, len(safe)


def _go_spans(safe: str, text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    depth = 0
    counted = 0
    for m in _GO_DECL.finditer(safe):
        depth += safe.count("{", counted, m.start()) - safe.count("}", counted, m.start())
        counted = m.start()
        if depth > 0:
            continue
        pos = m.end()
        grouped = safe[pos : pos + 1] == "("
        if grouped:
            pos += 1
        while pos < len(safe):
            value, end = _go_spec(safe, text, pos)
            if value is not None:
                spans.append((value, end))
            if not grouped or safe[end : end + 1] in ("", ")"):
                break
            pos = end + 1
    return spans


def _rust_is_item(safe: str, start: int) -> bool:
    """True when the `const` / `static` at `start` opens an item, not a generic parameter or a `&'static` type."""
    i = start - 1
    while i >= 0:
        while i >= 0 and safe[i].isspace():
            i -= 1
        head = safe[max(0, i - 220) : i + 1]
        visibility = _RUST_VISIBILITY.search(head)
        if visibility is None:
            break
        i -= len(head) - visibility.start()
    return i < 0 or safe[i] in ";{}]"


def _rust_value(safe: str, start: int) -> tuple[int, int] | None:
    """The span of the initialiser of the item whose type starts at `start`, or None when it has none."""
    depth = 0
    value: int | None = None
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch in _OPENERS or (ch == "<" and value is None):
            depth += 1
        elif ch in _CLOSERS or (ch == ">" and value is None and safe[i - 1] != "-"):
            if depth == 0:
                break
            depth -= 1
        elif depth:
            continue
        elif ch == ";":
            break
        elif ch == "=" and value is None:
            value = i + 1
    else:
        i = len(safe)
    return None if value is None else (value, i)


def _rust_body(safe: str, start: int) -> int | None:
    """The `{` opening the body of the `fn` whose name is at `start`, or None for a signature ending in `;`."""
    depth = 0
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch == "{" and depth == 0:
            return i
        if ch in _OPENERS:
            depth += 1
        elif ch in _CLOSERS:
            depth -= 1
            if depth < 0:
                return None
        elif ch == ";" and depth == 0:
            return None
    return None


def _rust_skipped(safe: str) -> list[tuple[int, int]]:
    """The outermost template and `fn` body spans, in order."""
    openers = [(m.start(), m.end()) for m in _RUST_TEMPLATE.finditer(safe)]
    reach = 0
    for m in _RUST_FN.finditer(safe):
        if m.start() < reach:
            continue
        body = _rust_body(safe, m.end())
        if body is not None:
            openers.append((m.start(), body))
            reach = _group_end(safe, body)
    skipped: list[tuple[int, int]] = []
    for head, opener in sorted(openers):
        if not skipped or head >= skipped[-1][1]:
            skipped.append((head, _group_end(safe, opener)))
    return skipped


def _rust_spans(safe: str) -> list[tuple[int, int]]:
    skipped = _rust_skipped(safe)
    spans: list[tuple[int, int]] = []
    reach = 0
    index = 0
    for m in _RUST_ITEM.finditer(safe):
        while index < len(skipped) and skipped[index][1] <= m.start():
            index += 1
        if m.start() < reach or (index < len(skipped) and skipped[index][0] <= m.start()):
            continue
        if not _rust_is_item(safe, m.start()):
            continue
        span = _rust_value(safe, m.end())
        if span is not None:
            reach = span[1]
            if not _RUST_NESTED_ITEM.search(safe, *span):
                spans.append(span)
    return spans


def module_text(text: str, safe: str, lang_id: str) -> str:
    """`text` with everything but its declarations' initialisers blanked (newlines kept)."""
    spans = _go_spans(safe, text) if lang_id == "go" else _rust_spans(safe)
    parts: list[str] = []
    prev = 0
    for a, b in spans:
        parts.append(_NON_NEWLINE.sub(" ", text[prev:a]))
        parts.append(text[a:b])
        prev = b
    parts.append(_NON_NEWLINE.sub(" ", text[prev:]))
    return "".join(parts)
