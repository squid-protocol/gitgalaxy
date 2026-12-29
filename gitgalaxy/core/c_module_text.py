"""The code a C file writes outside every function (#11127).

C runs nothing at file scope, but a macro invocation there is still a use of the macro (`SLOT(first, "x")`,
`static DOC(update_doc, ...)`, `{ .name = ID(enter) }`). `module_text` blanks what cannot hold one:

* preprocessor lines, continuations included (a `#define` body is the macro's, not the file's);
* a brace block that is no initializer, aggregate body or `extern "C"` block (a function no slicer took);
* a name in declarator position (`int util(int x);`): after a type word or `*`, unless it is written as a
  macro (no lower-case letter, `static DEFINE_MUTEX(x);`). C8: a call dropped is better than one invented;
* a type word before `(`, and a name before `(*` (`void (*handler)(int);`): neither calls anything.

The resolver keeps only the calls of this unit that reach a macro. `safe` is the literal-shielded copy of
`text`, index for index; newlines are kept. Each file is walked a fixed number of times.
"""

from __future__ import annotations

import re

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

C_MODULE_LANGS = ("c",)

_NON_NEWLINE = re.compile(r"[^\n]")
_BOUNDARY = re.compile(r"[;{}]")
_AGGREGATE = re.compile(r"\b(?:struct|union|enum)\b[" + ID_CONTINUE + r" \t\r\n]{0,200}$")
_EXTERN_BLOCK = re.compile(r"\bextern[ \t\r\n]{0,16}\"[^\"\n]{0,8}\"[ \t\r\n]{0,16}$")
_CALL_HEAD = re.compile(
    r"(?<![" + ID_CONTINUE + r"])([" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})(?=[ \t\r\n]{0,64}\()"
)
_TYPE_WORDS = frozenset(
    {"void", "char", "short", "int", "long", "float", "double", "unsigned", "signed", "typedef", "_Bool"}
)
_HEADER_LIMIT = 400


def _directive_spans(text: str) -> list[tuple[int, int]]:
    """Each preprocessor line with the lines its trailing backslashes continue it onto."""
    spans: list[tuple[int, int]] = []
    pos = 0
    inside = False
    for line in text.split("\n"):
        end = pos + len(line)
        if inside or line.lstrip().startswith("#"):
            spans.append((pos, end))
            inside = line.rstrip().endswith("\\")
        pos = end + 1
    return spans


def _unkept_blocks(safe: str) -> list[tuple[int, int]]:
    """The inside of each outermost brace block that holds neither an initializer nor a declaration list."""
    spans: list[tuple[int, int]] = []
    depth = 0  # braces open inside the block being dropped
    opened = 0
    kept = 0  # braces open inside kept blocks: an initializer's inner braces are its own
    boundary = 0
    for m in _BOUNDARY.finditer(safe):
        ch, i = m.group(0), m.start()
        if depth:
            depth += (ch == "{") - (ch == "}")
            if not depth:
                spans.append((opened, i))
                boundary = i + 1
            continue
        if ch == "{":
            header = safe[max(boundary, i - _HEADER_LIMIT) : i]
            if kept or "=" in header or _AGGREGATE.search(header) or _EXTERN_BLOCK.search(header):
                kept += 1
            else:
                depth = 1
                opened = i + 1
        elif ch == "}" and kept:
            kept -= 1
        boundary = i + 1
    if depth:
        spans.append((opened, len(safe)))
    return spans


def _opens_pointer_declarator(safe: str, end: int) -> bool:
    """`(*` follows the name ending at `end`."""
    rest = safe[end : end + 128].lstrip()
    return rest.startswith("(") and rest[1:].lstrip().startswith("*")


def _declarator_spans(safe: str) -> list[tuple[int, int]]:
    """The names that declare rather than invoke: a type word, or one not spelled as a macro that follows a
    type word or `*`, or opens a pointer declarator."""
    spans: list[tuple[int, int]] = []
    for m in _CALL_HEAD.finditer(safe):
        name = m.group(1)
        if name not in _TYPE_WORDS and name == name.upper():
            continue
        i = m.start() - 1
        while i >= 0 and safe[i] in " \t\r\n":
            i -= 1
        after_type = i >= 0 and (safe[i] == "*" or safe[i].isalnum() or safe[i] == "_")
        if name in _TYPE_WORDS or after_type or _opens_pointer_declarator(safe, m.end()):
            spans.append((m.start(1), m.end(1)))
    return spans


def _blank(text: str, spans: list[tuple[int, int]], mark: str = "") -> str:
    """`text` with each span turned into spaces, newlines kept. `mark` replaces a span's first character."""
    out: list[str] = []
    last = 0
    for start, end in spans:
        out.append(text[last:start])
        blanked = _NON_NEWLINE.sub(" ", text[start:end])
        out.append(mark + blanked[1:] if mark else blanked)
        last = end
    out.append(text[last:])
    return "".join(out)


def c_module_text(text: str, safe: str) -> str:
    """`text` with everything that holds no file-scope macro invocation blanked."""
    directives = _directive_spans(text)
    text, safe = _blank(text, directives), _blank(safe, directives)
    blocks = _unkept_blocks(safe)
    text, safe = _blank(text, blocks), _blank(safe, blocks)
    # `;`, not a space: `EXTERN_C long name(` must not become a call of `long`
    return _blank(text, _declarator_spans(safe), ";")
