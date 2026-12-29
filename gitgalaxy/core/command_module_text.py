"""The code a Tcl, Scheme or PowerShell file runs outside every function (#10708).

Both write data with the same brackets as code, so only what is known to be evaluated is kept (C8: a call dropped is
better than one given a wrong caller). Units are already blanked by the caller; newlines are kept.

* Tcl: the file's commands and their `[..]` substitutions. A braced word is blanked (data, or a script of a command
  not listed: `proc`, `oo::class`, `test`), unless it is the body of `if` / `while` / `for` / `foreach` / `lmap` /
  `switch` / `catch` / `try` / `eval` / `uplevel` / `after` / `time` / `dict for` / `namespace eval` (read the same
  way, its `{` turned into `;` so a one-line body's first word is at command position) or an expression (`expr`, a
  condition: only its `[..]` are read).
* Scheme: every form, minus strings, quoted data, syntax and record definitions, `import` / `export` clauses, a function
  `define` no slicer took, and a `define`d `lambda`.

* PowerShell: the script's statements, minus any `function` / `filter` / `workflow` / `configuration` / `class` block no
  slicer took: its body runs when it is invoked or constructed, not when the file runs.

The walks are iterative (an explicit stack), so deep nesting costs no recursion.
"""

from __future__ import annotations

import re

COMMAND_MODULE_LANGS = ("tcl", "scheme", "powershell")

_NON_NEWLINE = re.compile(r"[^\n]")
_TCL_BLANKS = " \t\r"
_TCL_BARE_END = " \t\r\n;["


def _blank(out: list[str], a: int, b: int) -> None:
    out[a:b] = _NON_NEWLINE.sub(" ", "".join(out[a:b]))


def _tcl_match(text: str, start: int, end: int) -> int:
    """Index of the closer of the `{` or `[` at `start`, or `end`."""
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth = 0
    i = start
    while i < end:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return end


def _tcl_word_end(text: str, i: int, end: int, subs: list[tuple[int, int]]) -> int:
    """Index after the bare or quoted word at `i`, adding the `[..]` substitutions in it to `subs`."""
    quoted = text[i] == '"'
    if quoted:
        i += 1
    while i < end:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "[":
            close = _tcl_match(text, i, end)
            subs.append((i + 1, close))
            i = close + 1
            continue
        if quoted:
            if ch == '"':
                return i + 1
        elif ch in _TCL_BARE_END:
            return i
        i += 1
    return end


def _tcl_commands(text: str, start: int, end: int) -> list[tuple[list[tuple[int, int]], list[tuple[int, int]]]]:
    """The commands of the script `text[start:end]`: (each word's span, the substitutions in its words)."""
    commands: list[tuple[list[tuple[int, int]], list[tuple[int, int]]]] = []
    words: list[tuple[int, int]] = []
    subs: list[tuple[int, int]] = []
    i = start
    while i < end:
        ch = text[i]
        if ch in "\n;":
            if words:
                commands.append((words, subs))
                words, subs = [], []
            i += 1
        elif ch in _TCL_BLANKS:
            i += 1
        elif ch == "\\" and text[i + 1 : i + 2] in ("\n", "\r"):
            i += 3 if text[i + 1 : i + 3] == "\r\n" else 2
        elif ch == "#" and not words:
            newline = text.find("\n", i, end)
            i = end if newline < 0 else newline
        else:
            if ch == "{":
                stop = _tcl_match(text, i, end) + 1
            elif ch == "[":
                close = _tcl_match(text, i, end)
                subs.append((i + 1, close))
                stop = _tcl_word_end(text, close + 1, end, subs) if close + 1 < end else end
            else:
                stop = _tcl_word_end(text, i, end, subs)
            stop = max(min(stop, end), i + 1)
            words.append((i, stop))
            i = stop
    if words:
        commands.append((words, subs))
    return commands


def _tcl_roles(head: str, args: list[str]) -> dict[int, str]:
    """Argument index to "script", "expr" or "arms" for the braced arguments that are evaluated."""
    last = len(args) - 1
    if head == "if":
        roles = {}
        expect = "expr"
        for k, word in enumerate(args):
            if word == "elseif":
                expect = "expr"
            elif word not in ("then", "else"):
                roles[k] = expect
                expect = "script"
        return roles
    if head == "while":
        return {0: "expr", 1: "script"}
    if head == "for":
        return {0: "script", 1: "expr", 2: "script", 3: "script"}
    if head in ("foreach", "lmap", "time", "after"):
        return {0 if head == "time" else last: "script"}
    if head == "catch":
        return {0: "script"}
    if head == "try":
        roles = {0: "script"}
        for k, word in enumerate(args):
            if word in ("on", "trap"):
                roles[k + 3] = "script"
            elif word == "finally":
                roles[k + 1] = "script"
        return roles
    if head in ("eval", "uplevel"):
        return dict.fromkeys(range(len(args)), "script")
    if (head == "namespace" and args[:1] == ["eval"]) or (head == "dict" and args[:1] == ["for"]):
        return {last: "script"}
    if head == "expr":
        return dict.fromkeys(range(len(args)), "expr")
    if head == "switch":
        k = 0
        while k < len(args) and args[k].startswith("-"):
            k += 2 if args[k] in ("-matchvar", "-indexvar") else 1
            if args[k - 1] == "--":
                break
        if last == k + 1:
            return {last: "arms"}
        return dict.fromkeys(range(k + 2, len(args), 2), "script")
    return {}


def _tcl_text(text: str) -> str:
    out = list(text)
    stack: list[tuple[str, int, int]] = [("script", 0, len(text))]
    while stack:
        kind, start, end = stack.pop()
        if kind == "expr":
            i = start
            while i < end:
                if text[i] == "[":
                    close = _tcl_match(text, i, end)
                    _blank(out, start, i)
                    stack.append(("script", i + 1, close))
                    i = start = close + 1
                else:
                    i += 2 if text[i] == "\\" else 1
            _blank(out, start, end)
            continue
        if kind == "arms":
            words = [w for command, _ in _tcl_commands(text, start, end) for w in command]
            for k, (a, b) in enumerate(words):
                if k % 2 and text[a] == "{":
                    out[a] = ";"
                    _blank(out, b - 1, b)
                    stack.append(("script", a + 1, b - 1))
                else:
                    _blank(out, a, b)
            continue
        for words, subs in _tcl_commands(text, start, end):
            args = [text[a:b] for a, b in words[1:]]
            roles = _tcl_roles(text[words[0][0] : words[0][1]].lstrip(":"), args)
            stack.extend(("script", a, b) for a, b in subs)
            for a, b in words:
                if text[a] == '"':  # only the substitutions of a quoted word run
                    for x, y in subs:
                        if a < x < b:
                            _blank(out, a, x - 1)
                            a = y + 1
                    _blank(out, a, b)
            for k, (a, b) in enumerate(words[1:]):
                if text[a] != "{":
                    continue
                role = roles.get(k)
                if role is None:
                    _blank(out, a, b)
                    continue
                out[a] = ";" if role == "script" else " "
                _blank(out, b - 1, b)
                stack.append((role, a + 1, b - 1))
    return "".join(out)


_SCHEME_TOKEN = re.compile(
    r'"(?:\\.|[^"\\])*"?|;[^\n]*|#\|.*?(?:\|#|\Z)|\|[^|\n]*\|?|#\\.[^\s()\[\]";]*'
    r"|#;|,@|#?['`]|[(\[]|[)\]]|,|[^\s()\[\]\"';`,]+",
    re.DOTALL,
)
_SCHEME_QUOTES = ("'", "`", "#'", "#`", "#;")
_SCHEME_DROPPED = frozenset(
    {
        "quote",
        "quasiquote",
        "syntax",
        "quasisyntax",
        "syntax-rules",
        "syntax-case",
        "define-syntax",
        "define-syntax-rule",
        "let-syntax",
        "letrec-syntax",
        "define-macro",
        "defmacro",
        "define-record-type",
        "define-struct",
        "struct",
        "import",
        "export",
        "require",
        "provide",
    }
)


def _scheme_drops(out: list[str], items: list[tuple[str, int, int]]) -> None:
    """Blank what the list with these children (kind, start, end) does not evaluate here."""
    head = out_head = ""
    if items and items[0][0] == "atom":
        head = out_head = "".join(out[items[0][1] : items[0][2]])
    if out_head in _SCHEME_DROPPED:
        head = "drop"
    elif head.startswith("define") and len(items) > 1:
        if items[1][0] == "list":
            # a function form no slicer took; `define-library (name)` and `define-values (a b)` evaluate their body
            head = head if head in ("define-library", "define-values") else "drop"
        elif len(items) == 3 and items[2][0] == "lambda":
            head = "drop"
    if head == "drop":
        for _, a, b in items:
            _blank(out, a, b)


def _scheme_text(text: str) -> str:
    out = list(text)
    # one frame per open list: its children, its start, and whether a quote prefixes it
    stack: list[tuple[list[tuple[str, int, int]], int, bool]] = []
    quoted = False
    for m in _SCHEME_TOKEN.finditer(text):
        token = m.group()
        if token[0] == ";" or token.startswith("#|"):
            continue
        if token in _SCHEME_QUOTES:
            quoted = True
        elif token in ("(", "["):
            stack.append(([], m.start(), quoted))
            quoted = False
        elif token in (")", "]"):
            quoted = False
            if not stack:
                continue
            items, start, was_quoted = stack.pop()
            kind = "list"
            if was_quoted:
                _blank(out, start, m.end())
            else:
                _scheme_drops(out, items)
                if items and items[0][0] == "atom" and text[items[0][1] : items[0][2]] in ("lambda", "case-lambda"):
                    kind = "lambda"
            if stack:
                stack[-1][0].append((kind, start, m.end()))
        elif token not in (",", ",@"):
            if token[0] == '"':
                _blank(out, m.start(), m.end())  # a string's text is never applied
            if stack:
                stack[-1][0].append(("atom", m.start(), m.end()))
            quoted = False
    return "".join(out)


_PS_DEFINITION = re.compile(r"(?im)^[ \t]*(?:function|filter|workflow|configuration|class)(?![\w-])")
_PS_BRACKETS = re.compile(r"[(){}]")


def _powershell_text(text: str, safe: str) -> str:
    out = list(text)
    done = 0
    for header in _PS_DEFINITION.finditer(safe):
        if header.start() < done:
            continue
        parens = braces = 0
        done = len(safe)  # an unclosed block is dropped to the end of the file
        for m in _PS_BRACKETS.finditer(safe, header.end()):
            ch = m.group()
            if ch in "()":
                parens += 1 if ch == "(" else -1
            elif parens <= 0:  # a `@{}` default in the parameter list does not open the body
                braces += 1 if ch == "{" else -1
                if braces <= 0:
                    done = m.end()
                    break
        _blank(out, header.start(), done)
    return "".join(out)


def module_text(text: str, lang_id: str, safe: str) -> str:
    """`text` with what a Tcl, Scheme or PowerShell file does not evaluate at load blanked (newlines kept).

    `safe` is `text` with its literals shielded, index for index.
    """
    if lang_id == "powershell":
        return _powershell_text(text, safe)
    return _tcl_text(text) if lang_id == "tcl" else _scheme_text(text)
