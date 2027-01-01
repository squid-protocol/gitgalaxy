# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

"""C calls through a pointer variable (#9042, step S1 of `docs/c_indirect_calls_design.md`).

A bare `cb(x)` where `cb` is a parameter, a local or a file-scope function-pointer variable calls whatever the
variable holds, never a function that happens to be named `cb`. The detector records it like any bare call, so the
resolver linked it by name. This pass replaces such a callee's bare qualifier with `VARIABLE_QUALIFIER`; the
resolver leaves that call external. No type or typedef knowledge is needed: any variable of the name hides the
function. A variable anywhere in a unit marks every bare call of that name in the unit.

The same pass records the other half (step S2): a function named as an entry of a file-scope aggregate initializer
(`static const struct ops o = {.open = my_open};`, `handler_t table[] = {on_a, on_b};`) is a use of it. Those names
become the `references_to` of one calls-only `__global_context__` unit. The resolver keeps a row only for a function
of the same file, or of the one visible file that defines the name.

Step S2b reads the same use inside a function body: the right side of a field assignment (`s->cb = on_read;`) and the
entries of a local aggregate initializer. Those names become the function's own `references_to`, behind a shadow
filter: a name the unit's header or a local declares, or a file-scope variable or macro of the file, is dropped.
Where the field is written, the pass also records the binding (struct type, field, name) as `fptr_bindings`, a fact
about the text: whether the name is a function is the resolver's answer.

Step S4 reads one more value position in a body: a whole argument of a call (`atexit(cleanup)`, `&cb`, `(cb_t) cb`),
behind the same shadow filter and with no binding. The arguments of `offsetof`, `container_of`, `va_*`, a
function-like macro of the file, and a call that takes a `struct` / `union` type (member names) are not read.

Step S3 records what a dispatch call needs to be typed, in a unit's `calls_out_receiver_types` under keys no
qualifier can spell: `@recv:<name>` (the declared type of a call's plain receiver) and `@struct:<type>` (the file
defines it). `gitgalaxy/core/call_resolver.py` joins them to the bindings across files.

It is a lexical reading, linear in the file: only the names a unit calls bare, assigns to a field or lists in an
initializer are looked at, and each declaration test reads a bounded stretch of text. Anything it cannot read stays
as it was.
"""

import bisect
from typing import Any

from gitgalaxy.core.reference_unit import reference_unit
from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

VARIABLE_QUALIFIER = "<var>"
# #11127: `(name)(x)` calls `name`, and reads the same as the cast `(T)(x)`. The resolver draws a call only when a
# function of that name is in this file or the one visible definer, and records nothing otherwise.
PAREN_QUALIFIER = "<paren>"

_ID = "[" + ID_START + "][" + ID_CONTINUE + "]*"
_NAME = re.compile(_ID)
# `name(`, `name)(`: one pattern for every unit, compared by name (no per-name compile). A search starts only at the
# head of an identifier run (skipping its leading digits), so a long run is read once, not once per character.
_OPENS_LIST = re.compile(
    "(?<![" + ID_CONTINUE + "])(?:(?![" + ID_START + "])[" + ID_CONTINUE + "])*(" + _ID + r")\s*(?:\)\s*)?\("
)
# comments, literals and directive lines (with their `\` continuations): text that declares no variable here
_NOT_CODE = re.compile(
    r"//[^\n]*"
    r"|/\*(?:[^*]|\*(?!/))*(?:\*/|\Z)"
    r'|"(?:[^"\\\n]|\\.)*"?'
    r"|'(?:[^'\\\n]|\\.)*'?"
    r"|^[ \t]*#(?:[^\n\\/]|\\.|/(?![/*]))*",  # re.S: `\\.` also takes the `\` newline
    re.M | re.S,
)
_BOUNDARY = re.compile(r"[;{}]")
_AGGREGATE_OPEN = re.compile(r"\b(?:struct|union)(?:\s+" + _ID + r")?\s*$")
# `T x`, `static const struct s *x`: type words, then the name that follows this prefix
_TYPE_PREFIX = re.compile(r"\A\s*(?:for\s*\(\s*)?(?:" + _ID + r"(?![" + ID_CONTINUE + r"])[\s*]*)+")
# the first declarator of a comma list: type words and a declarator. Each separator run begins with a character the
# one before it cannot take, so there is one way to read it
_FIRST_DECLARATOR = re.compile(r"^\s*(?:for\s*\(\s*)?" + _ID + r"[\s*]+(?:[(\[][(\[*]*\s*)?" + _ID)
_STARS = re.compile(r"[\s*]*(?:(?:const|volatile|restrict)\b[\s*]*)*")
# `(*x)(`, `(**x)(`, `(*const x)(`, `(*x[4])(`: what precedes the name, and what follows it
_DECLARATOR_OPEN = re.compile(r"\(\s*\*[\s*]*(?:(?:const|volatile)\s+)?$")
_DECLARATOR_CLOSE = re.compile(r"\s*(?:\[[^\]\n]{0,80}\]\s*)*\)\s*\(")
_PARAM_DECLARATOR = re.compile(
    r"\(\s*\*[\s*]*(?:(?:const|volatile)\s+)?(" + _ID + r")\s*(?:\[[^\]\n]{0,80}\]\s*)*\)\s*\("
)
_ARRAY_SUFFIX = re.compile(r"\[[^\[\]]{0,80}\]\s*$")
_PLAIN_FOLLOWERS = frozenset(";=,[")
_NOT_A_TYPE = frozenset(
    {
        "return",
        "goto",
        "else",
        "case",
        "sizeof",
        "do",
        "throw",
        "break",
        "continue",
        "if",
        "while",
        "switch",
        "default",
        "typedef",
    }
)
_MAX_STATEMENT = 400
_MAX_HEADER = 4000
_BRACE = re.compile(r"[{}]")
# one token of an initializer: a number (so its letters are no name), a name, or a single other character
_TOKEN = re.compile("[0-9][" + ID_CONTINUE + r".]*|" + _ID + r"|\S")
_DEFINE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(" + _ID + ")", re.M)
_ENTRY_OPENERS = frozenset("{,=")
# `->f = name`, `.f[i] = (cast) &name`, ended as a whole value. One separator run at a time: nothing to backtrack over
_FIELD_VALUE = re.compile(
    r"(?:->|\.)\s*(" + _ID + r")\s*(?:\[[^\[\]\n]{0,80}\]\s*)?=\s*"
    r"(?:\([^()=;{}\n]{0,80}\)\s*)?(?:&\s*)?(" + _ID + r")(?=\s*[;,)}])"
)
_BRACED_VALUE = re.compile(r"=\s*\{")
# `T x`, `struct T *x`: a declared name and the type written before it
_TYPED_NAME = re.compile(
    "(?<![" + ID_CONTINUE + "])((?:struct|union)\\s+)?(" + _ID + r")(?:\s*\*[\s*]*|\s+)(" + _ID + r")(?=\s*[,;)=\[])"
)
# the declarator an initializer's `=` follows: type, name, array brackets
_INITIALIZED = re.compile(
    "(?<!["
    + ID_CONTINUE
    + "])((?:struct|union)\\s+)?("
    + _ID
    + r")(?:\s*\*[\s*]*|\s+)"
    + _ID
    + r"\s*((?:\[[^\[\]\n]{0,80}\]\s*){0,4})$"
)
# S3: the name a struct or union body is defined by: its tag, or the alias closing a typedef
_STRUCT_TAG = re.compile(r"\b(struct|union)\s+(" + _ID + r")\s*\{")
_CLOSING_ALIAS = re.compile(r"\}\s*(" + _ID + r")\s*;")
_NO_VALUE = frozenset({"NULL", "nullptr", "true", "false", "TRUE", "FALSE", "sizeof"})
# S4: a `(` after one of these opens no call, or a macro whose arguments are types and member names
_NOT_A_CALL = _NOT_A_TYPE.union(
    {"for", "typeof", "__typeof__", "_Alignof", "alignof", "__alignof__", "defined", "_Generic", "__attribute__"},
    {"asm", "__asm__", "offsetof", "__builtin_offsetof", "container_of", "va_start", "va_arg", "va_copy", "va_end"},
)
_FUNCTION_MACRO = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(" + _ID + r")\(", re.M)


# `(name)(`. Only where an expression or statement starts: after a name or a `*` it declares (`int (f)(void);`,
# `char *(f)(int)`), and after `if` / `sizeof` it is an operand.
_PAREN_CALL = re.compile(r"\(\s{0,8}(" + _ID + r")\s{0,8}\)(?=\s{0,80}\()")
_BEFORE_PAREN_CALL = frozenset(";{}=(!?:|,&+-/<>^%[)")
_TYPE_WORDS = frozenset(
    ["void", "int", "char", "short", "long", "signed", "unsigned", "float", "double", "bool", "_Bool"]
)


def _starts_expression(text: str, at: int) -> bool:
    before = text[max(0, at - 80) : at].rstrip()
    if not before or before[-1] in _BEFORE_PAREN_CALL:
        return True
    words = _NAME.findall(before[-8:])
    return bool(words) and before.endswith(words[-1]) and words[-1] in ("return", "else", "do")


def _blank(match: Any) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def _split_top_level(text: str) -> list[str]:
    parts: list[str] = []
    depth = start = 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and not depth:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


def _parameters(code: str, name: str, start: int, end: int) -> set[str]:
    """The parameter names of the unit `name` spanning `code[start:end]` (prototype and K&R styles)."""
    head = code[start : min(end, start + _MAX_HEADER)]
    brace = head.find("{")
    opening = next((m for m in _OPENS_LIST.finditer(head) if m.group(1) == name), None)
    if opening is None:
        return set()
    depth, close = 1, -1
    for i in range(opening.end(), len(head)):
        if head[i] == "(":
            depth += 1
        elif head[i] == ")":
            depth -= 1
            if not depth:
                close = i
                break
    if close < 0:
        return set()
    names: set[str] = set()
    old_style = ";" in head[close + 1 : brace if brace > close else len(head)]
    for part in _split_top_level(head[opening.end() : close]):
        part = part.strip()
        declarator = _PARAM_DECLARATOR.search(part)
        if declarator:
            names.add(declarator.group(1))
            continue
        while suffix := _ARRAY_SUFFIX.search(part):
            part = part[: suffix.start()].rstrip()
        words = _NAME.findall(part)
        # a lone word is a type (`void`), except in a K&R list (`f(a, cb) int a; ...`)
        if words and part.endswith(words[-1]) and (len(words) > 1 or (old_style and part == words[0])):
            names.add(words[-1])
    return names


def _declares_variable(code: str, statement: int, start: int, end: int) -> bool:
    """Whether the name at `code[start:end]`, in the statement beginning at `statement`, declares a variable."""
    if start - statement > _MAX_STATEMENT:
        return False
    prefix = code[statement:start]
    declarator = _DECLARATOR_OPEN.search(prefix)
    if declarator and _DECLARATOR_CLOSE.match(code, end):
        before = prefix[: declarator.start()]
        # inside parentheses it is a prototype's parameter or an expression, not a variable of this scope
        if before.count("(") != before.count(")"):
            return False
        words = _NAME.findall(before)
        return bool(words) and not _NOT_A_TYPE.intersection(words)
    after = end
    while after < len(code) and code[after].isspace():
        after += 1
    if after >= len(code) or code[after] not in _PLAIN_FOLLOWERS:
        return False
    parts = _split_top_level(prefix)
    if len(parts) == 1:
        # one declarator: the whole prefix is type words and stars, ending in a space or a star
        if not prefix or not (prefix[-1].isspace() or prefix[-1] == "*") or not _TYPE_PREFIX.fullmatch(prefix):
            return False
        return not _NOT_A_TYPE.intersection(_NAME.findall(prefix))
    # a later declarator of `T a = 0, *x;`
    first = _FIRST_DECLARATOR.match(parts[0])
    if first is None or _NOT_A_TYPE.intersection(_NAME.findall(first.group(0))):
        return False
    return _STARS.fullmatch(parts[-1]) is not None


def _declarations(text: str, names: set[str], sats: list[Any]) -> tuple[dict[str, list[int]], set[str]]:
    """(name -> offsets of the declarations that make it a variable, the names that are file-scope variables)."""
    boundaries: list[int] = []
    aggregate_stack: list[bool] = []
    states: list[tuple[int, bool]] = [(0, False)]  # after each boundary: brace depth, inside a struct / union body
    previous = 0
    for m in _BOUNDARY.finditer(text):
        if m.group(0) == "{":
            opened = _AGGREGATE_OPEN.search(text, max(previous, m.start() - 120), m.start()) is not None
            aggregate_stack.append(opened or bool(aggregate_stack and aggregate_stack[-1]))
        elif m.group(0) == "}" and aggregate_stack:
            aggregate_stack.pop()
        previous = m.end()
        boundaries.append(m.start())
        states.append((len(aggregate_stack), bool(aggregate_stack and aggregate_stack[-1])))

    declared: dict[str, list[int]] = {}
    file_scope: set[str] = set()
    spans = sorted((int(s["start_idx"]), int(s["end_idx"])) for s in sats if "start_idx" in s and "end_idx" in s)
    span_starts = [s for s, _ in spans]
    for m in _NAME.finditer(text):
        name = m.group(0)
        if name not in names:
            continue
        i = bisect.bisect_left(boundaries, m.start())
        depth, in_aggregate = states[i]
        if in_aggregate:
            continue  # a member, not a variable
        statement = boundaries[i - 1] + 1 if i else 0
        if not _declares_variable(text, statement, m.start(), m.end()):
            continue
        declared.setdefault(name, []).append(m.start())
        unit = bisect.bisect_right(span_starts, m.start()) - 1
        if not depth and (unit < 0 or m.start() >= spans[unit][1]):
            file_scope.add(name)
    return declared, file_scope


def _initializer_spans(text: str) -> list[tuple[int, int]]:
    """The `{...}` of every `= {...}` at file scope. A stray `}` (braces split across `#if` branches) means the
    depth cannot be trusted: nothing is read."""
    spans: list[tuple[int, int]] = []
    stack: list[bool] = []  # per open brace: True for a transparent `extern "C" {`
    depth = 0
    opened = -1
    for m in _BRACE.finditer(text):
        if m.group(0) == "{":
            before = text[max(0, m.start() - _MAX_STATEMENT) : m.start()].rstrip()
            transparent = not depth and before.endswith("extern")
            if not depth and before.endswith("="):
                opened = m.start()
            stack.append(transparent)
            depth += not transparent
        elif not stack:
            return []
        elif not stack.pop():
            depth -= 1
            if not depth and opened >= 0:
                spans.append((opened, m.end()))
                opened = -1
    return spans


def _declared_type(text: str, brace: int) -> tuple[str | None, bool]:
    """(type as written, is an array) of the variable the initializer opening at `text[brace]` belongs to."""
    head = text[max(0, brace - _MAX_STATEMENT // 2) : brace].rstrip()
    if not head.endswith("="):
        return None, False
    declared = _INITIALIZED.search(head[:-1].rstrip())
    if declared is None or declared.group(2) in _NOT_A_TYPE:
        return None, False
    return " ".join(((declared.group(1) or "") + declared.group(2)).split()), bool(declared.group(3))


def _tokens(text: str, begin: int, end: int) -> tuple[list[str], list[int]]:
    """The tokens of `text[begin:end]` and their offsets.

    No `re.Match` is kept: one per token is GC-tracked and several times the memory, which on a large body made this
    linear pass time out its linearity test on a loaded runner (#10451)."""
    parts: list[str] = []
    starts: list[int] = []
    for token in _TOKEN.finditer(text, begin, end):
        parts.append(token.group(0))
        starts.append(token.start())
    return parts, starts


def _entry_names(text: str, begin: int, end: int) -> list[tuple[str, int, str | None, str | None]]:
    """(name, offset, designated field, struct type) of each name that is a whole entry of the initializer
    `text[begin:end]`: `fn`, `&fn`, `(cast) fn`, `.field = fn`.

    A field designator, a struct tag, an operand (`a | b`, `fn(x)`, `x->fn`) and a macro's argument are not. A span
    holding a `;` is no initializer (the braces were misread): nothing is read. The struct type is given only for a
    field of the declared variable itself (or of an element of the declared array), never of a nested member."""
    parts, starts = _tokens(text, begin, end)
    if ";" in parts:
        return []
    struct_type, is_array = _declared_type(text, begin)
    own_depth = 2 if is_array else 1
    entries: list[tuple[str, int, str | None, str | None]] = []
    stack: list[tuple[str, bool]] = []  # (bracket, a `(...)` standing where an entry starts: a cast)
    braces = 0
    cast_closes: set[int] = set()
    for i, part in enumerate(parts):
        previous = parts[i - 1] if i else "="
        if part in ("{", "(", "["):
            stack.append((part, part == "(" and (previous in _ENTRY_OPENERS or i - 1 in cast_closes)))
            braces += part == "{"
        elif part in ("}", ")", "]"):
            if stack:
                bracket, cast = stack.pop()
                braces -= bracket == "{"
                if cast:
                    cast_closes.add(i)
        elif stack and stack[-1][0] == "{" and parts[i + 1 : i + 2] in ([","], ["}"]) and _NAME.fullmatch(part):
            at = i - 1
            if previous == "&":
                at -= 1
            if at >= 0 and (parts[at] in _ENTRY_OPENERS or at in cast_closes):
                while at in cast_closes:  # step back over `(cast)` to what introduces the entry
                    opened, depth = at, 0
                    while opened >= 0:
                        depth += (parts[opened] == ")") - (parts[opened] == "(")
                        if not depth:
                            break
                        opened -= 1
                    at = opened - 1
                field = None
                if at >= 3 and parts[at] == "=" and parts[at - 2] == "." and parts[at - 3] in ("{", ","):
                    field = parts[at - 1]
                entries.append((part, starts[i], field, struct_type if braces == own_depth else None))
    return entries


def _body_initializers(text: str, begin: int, end: int) -> list[tuple[int, int]]:
    """The `{...}` of every `= {...}` inside the unit body `text[begin:end]`."""
    spans: list[tuple[int, int]] = []
    position = begin
    while opening := _BRACED_VALUE.search(text, position, end):
        depth = 0
        for brace in _BRACE.finditer(text, opening.end() - 1, end):
            depth += 1 if brace.group(0) == "{" else -1
            if not depth:
                spans.append((opening.end() - 1, brace.end()))
                position = brace.end()
                break
        else:
            break  # unclosed: nothing after it can be trusted
    return spans


def _body_end(text: str, opening: int, end: int) -> int:
    """Where the body opening at `text[opening]` closes: its matching brace, or the first `}` in column 0.

    A unit's `end_idx` can run past its function (braces split by `#if` leave the depth unbalanced), and what
    follows is not the function's: a file-scope table there would become its false references."""
    depth = 0
    for brace in _BRACE.finditer(text, opening, end):
        depth += 1 if brace.group(0) == "{" else -1
        if brace.group(0) == "}" and (not depth or text[brace.start() - 1] == "\n"):
            return brace.end()
    return end


def _receiver(text: str, begin: int, at: int) -> tuple[bool, str | None]:
    """For the `.` / `->` at `text[at]`: (it is a designator `{ .f` / `, .f`, the receiver's simple name)."""
    i = at - 1
    while i >= begin and text[i].isspace():
        i -= 1
    if i < begin or text[i] in "{,":
        return True, None
    stop = i + 1
    while i >= begin and stop - i <= _MAX_STATEMENT and _NAME.fullmatch("_" + text[i]):
        i -= 1
    name = text[i + 1 : stop]
    while i >= begin and text[i].isspace():
        i -= 1
    # `a->b->f`, `a.b.f`: the type of `b` is its struct's business
    if not _NAME.fullmatch(name) or (i >= begin and (text[i] == "." or text[max(begin, i - 1) : i + 1] == "->")):
        return False, None
    return False, name


def _argument_values(
    text: str, begin: int, end: int, macros: set[str]
) -> list[tuple[str, int, str | None, str | None]]:
    """(name, offset, None, None) of each name that is a whole argument of a call in `text[begin:end]` (S4):
    `fn`, `&fn`, `(cast) fn`.

    A call's `(` follows a name that is no keyword and no known macro, a `]`, or a `(*...)`: a cast, a condition and
    a grouping open none. A list holding a `;` or never closed is not read."""
    parts, starts = _tokens(text, begin, end)
    found: list[tuple[str, int, str | None, str | None]] = []
    # open brackets: (bracket, index of its opener, arguments seen if it is a call's `(`, else None)
    stack: list[tuple[str, int, list[int] | None]] = []
    casts: dict[int, int] = {}  # index of a `)` that may close a cast -> index of its `(`
    pointer_calls: set[int] = set()  # indexes of the `)` of a `(*...)`
    typed: set[int] = set()  # openers of lists that take a `struct` / `union` type
    for i, part in enumerate(parts):
        previous = parts[i - 1] if i else ""
        if part == "(":
            if _NAME.fullmatch(previous):
                is_call = previous not in _NOT_A_CALL and previous not in macros
            else:
                is_call = previous == "]" or i - 1 in pointer_calls
            stack.append((part, i, [] if is_call else None))
        elif part in ("[", "{"):
            stack.append((part, i, None))
        elif part == ";":
            while stack and stack[-1][0] != "{":
                stack.pop()
        elif part == "}":
            while stack and stack.pop()[0] != "{":
                pass
        elif part in (")", "]"):
            if not stack or stack[-1][0] != ("(" if part == ")" else "["):
                continue
            _, opener, arguments = stack.pop()
            if part == "]":
                continue
            if parts[opener + 1] == "*":
                pointer_calls.add(i)
            if arguments is None and not _NAME.fullmatch(parts[opener - 1] if opener else ""):
                casts[i] = opener
            elif opener not in typed:
                found.extend((parts[at], starts[at], None, None) for at in arguments or ())
        elif stack and stack[-1][2] is not None:
            if part in ("struct", "union"):
                typed.add(stack[-1][1])
            elif parts[i + 1 : i + 2] in ([","], [")"]) and _NAME.fullmatch(part):
                at = i - 1
                if parts[at] == "&":
                    at -= 1
                    # `(x) & mask` is an operand: before `&` a cast is read only when it says it is a type
                    # (`(T *)`, `(unsigned long)`)
                    if at in casts and parts[at - 1] != "*":
                        words = parts[casts[at] + 1 : at]
                        if len(words) < 2 or not all(_NAME.fullmatch(w) for w in words):
                            continue
                while at in casts:  # step back over `(cast)` to what introduces the argument
                    at = casts[at] - 1
                if at == stack[-1][1] or parts[at] == ",":
                    stack[-1][2].append(i)
    return found


def _body_values(text: str, begin: int, end: int, macros: set[str]) -> list[tuple[str, int, str | None, str | None]]:
    """(name, offset, field, struct type) of every function-value position in the unit `text[begin:end]`."""
    body = text.find("{", begin, end)
    if body < 0:
        return []
    end = _body_end(text, body, end)
    values: dict[int, tuple[str, int, str | None, str | None]] = {}
    for opening, close in _body_initializers(text, body + 1, end):
        values.update((entry[1], entry) for entry in _entry_names(text, opening, close))
    types: dict[str, set[str]] | None = None
    for m in _FIELD_VALUE.finditer(text, body + 1, end):
        if m.start(2) in values:
            continue  # a designated entry of a local initializer, already read with its type
        designator, receiver = _receiver(text, body, m.start())
        struct_type = None
        if not designator and receiver is not None:
            if types is None:
                types = {}
                for d in _TYPED_NAME.finditer(text, begin, end):
                    if d.group(2) not in _NOT_A_TYPE:
                        written = " ".join(((d.group(1) or "") + d.group(2)).split())
                        types.setdefault(d.group(3), set()).add(written)
            found = types.get(receiver, set())
            struct_type = next(iter(found)) if len(found) == 1 else None  # two readings: unknown
        values[m.start(2)] = (m.group(2), m.start(2), m.group(1), struct_type)
    for entry in _argument_values(text, body, end, macros):
        values.setdefault(entry[1], entry)
    return [values[at] for at in sorted(values)]


def _bindings(text: str, entries: list[tuple[str, int, str | None, str | None]]) -> list[dict[str, Any]]:
    """The `fptr_binding_data` rows of `entries`: those whose field is written."""
    rows: list[dict[str, Any]] = []
    line, read = 1, 0
    for name, offset, field, struct_type in entries:  # in offset order: each newline is counted once
        line, read = line + text.count("\n", read, offset), offset
        if field is not None:
            rows.append({"struct_type": struct_type, "field": field, "implementation": name, "line": line})
    return rows


def _mark_value_references(code: str, text: str, sats: list[Any]) -> None:
    """Add to each unit the functions it assigns to a field, lists in a local initializer (S2b) or passes to a
    call (S4)."""
    found: list[tuple[Any, int, int, list[tuple[str, int, str | None, str | None]]]] = []
    macros = set(_FUNCTION_MACRO.findall(code))
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        values = [v for v in _body_values(text, start, end, macros) if v[0] not in _NO_VALUE]
        if values:
            found.append((sat, start, end, values))
    if not found:
        return
    declared, file_scope = _declarations(text, {v[0] for _, _, _, values in found for v in values}, sats)
    file_hidden = file_scope.union(_DEFINE.findall(code))
    for sat, start, end, values in found:
        # the shadow filter: whatever the header names (every parameter is there, however it is written) ...
        header = set(_NAME.findall(text, start, text.find("{", start, end))) - {str(sat.get("name") or "")}
        kept = []
        for value in values:
            offsets = declared.get(value[0], [])
            at = bisect.bisect_left(offsets, start)  # ... and a local declared anywhere in the unit
            if value[0] not in file_hidden and value[0] not in header and not (at < len(offsets) and offsets[at] < end):
                kept.append(value)
        if bindings := _bindings(text, kept):
            sat["fptr_bindings"] = bindings
        # a use of itself, or of a name it already calls, adds no dependency
        said = {*(sat.get("calls_out_to") or []), str(sat.get("name") or "")}
        if references := [n for n in dict.fromkeys(v[0] for v in kept) if n not in said]:
            sat["references_to"] = references
            sat["references_qualifiers"] = {n: [""] for n in references}


def _mark_parenthesised_calls(code: str, text: str, sats: list[Any]) -> None:
    """Add each unit's `(name)(` callees to its `references_to`, marked `PAREN_QUALIFIER` (#11127)."""
    found: list[tuple[Any, int, int, list[str]]] = []
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        body = text.find("{", start, end)
        if body < 0:
            continue
        found_here = _PAREN_CALL.finditer(text, body, _body_end(text, body, end))
        names = dict.fromkeys(m.group(1) for m in found_here if _starts_expression(text, m.start()))
        if wanted := [n for n in names if n not in _TYPE_WORDS and n not in _NOT_A_CALL]:
            found.append((sat, start, end, wanted))
    if not found:
        return
    declared, file_scope = _declarations(text, {n for _, _, _, names_ in found for n in names_}, sats)
    # a function-like macro is what the parentheses keep from expanding; an object-like one names something else
    hidden = file_scope.union(set(_DEFINE.findall(code)) - set(_FUNCTION_MACRO.findall(code)))
    for sat, start, end, wanted in found:
        header = set(_NAME.findall(text, start, text.find("{", start, end))) - {str(sat.get("name") or "")}
        said = {*(sat.get("calls_out_to") or []), str(sat.get("name") or "")}
        qualifiers = dict(sat.get("references_qualifiers") or {})
        for name in wanted:
            offsets = declared.get(name, [])
            at = bisect.bisect_left(offsets, start)
            if name in hidden or name in header or name in said or (at < len(offsets) and offsets[at] < end):
                continue
            qualifiers[name] = [*qualifiers.get(name, []), PAREN_QUALIFIER]
        if qualifiers:
            sat["references_to"] = list(qualifiers)
            sat["references_qualifiers"] = qualifiers


def _mark_initializer_references(code: str, text: str, sats: list[Any]) -> None:
    """Append the calls-only unit holding the functions the file's initializer tables name (S2)."""
    entries = [e for start, end in _initializer_spans(text) for e in _entry_names(text, start, end)]
    names = dict.fromkeys(e[0] for e in entries)
    if not names:
        return
    # a variable or a macro of this file by that name is what the entry reads, not a function
    hidden = _declarations(text, set(names), sats)[1].union(_DEFINE.findall(code), _NO_VALUE)
    references = [n for n in names if n not in hidden]
    if not references:
        return
    bindings = _bindings(text, [e for e in entries if e[0] not in hidden])
    unit = reference_unit(references)
    if bindings:
        unit["fptr_bindings"] = bindings
    sats.append(unit)


def _mark_receiver_types(text: str, sats: list[Any]) -> None:
    """Record the declared type of each plain receiver a unit calls through (S3): a parameter or local of the unit, else a file-scope variable. A name the text declares two ways, or in a way this cannot read, has no
    type."""
    wanted: list[tuple[Any, int, int, set[str]]] = []
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        quals = sat.get("calls_out_qualifiers") or {}
        if bases := {q for qs in quals.values() for q in qs if _NAME.fullmatch(q)}:
            wanted.append((sat, start, end, bases))
    if not wanted:
        return
    names = set().union(*(bases for _, _, _, bases in wanted))
    declared, file_scope = _declarations(text, names, sats)
    globals_: dict[str, set[str]] = {}
    if file_scope:
        offsets = {(name, at) for name in file_scope for at in declared[name]}
        spans = sorted((int(s["start_idx"]), int(s["end_idx"])) for s in sats if "start_idx" in s and "end_idx" in s)
        starts = [s for s, _ in spans]
        for d in _TYPED_NAME.finditer(text):
            i = bisect.bisect_right(starts, d.start(3)) - 1
            if (d.group(3), d.start(3)) in offsets and (i < 0 or d.start(3) >= spans[i][1]):
                globals_.setdefault(d.group(3), set()).add(" ".join(((d.group(1) or "") + d.group(2)).split()))
    for sat, start, end, bases in wanted:
        body = text.find("{", start, end)
        if body < 0:
            continue
        local: dict[str, set[str]] = {}
        for d in _TYPED_NAME.finditer(text, start, _body_end(text, body, end)):
            if d.group(3) in bases and d.group(2) not in _NOT_A_TYPE:
                local.setdefault(d.group(3), set()).add(" ".join(((d.group(1) or "") + d.group(2)).split()))
        params = _parameters(text, str(sat.get("name") or ""), start, end)
        typed: dict[str, str] = {}
        for base in sorted(bases):
            found = local.get(base)
            if found is None:
                offsets_ = declared.get(base, [])
                at = bisect.bisect_left(offsets_, start)
                if base in params or (at < len(offsets_) and offsets_[at] < end):
                    continue  # the unit's own name, declared in a way not read here: never the global's type
                found = globals_.get(base)
            if found and len(found) == 1:
                typed[f"@recv:{base}"] = next(iter(found))
        if typed:
            sat["calls_out_receiver_types"] = {**(sat.get("calls_out_receiver_types") or {}), **typed}


def _mark_struct_definitions(text: str, sats: list[Any]) -> None:
    """Record the struct types the file defines (S3), so a name two files define has no type. They hang on a unit
    the file already has: one added for them alone would be a call graph node and move every function's PageRank.
    So a file with no unit records none."""
    unit = next((s for s in sats if s.get("calls_only") or not s.get("is_synthetic_slice")), None)
    if unit is None:
        return
    names = [f"{kind} {tag}" for kind, tag in _STRUCT_TAG.findall(text)]
    if "typedef" in text:
        names += _CLOSING_ALIAS.findall(text)
    if names:
        facts = {f"@struct:{name}": "1" for name in names}
        unit["calls_out_receiver_types"] = {**(unit.get("calls_out_receiver_types") or {}), **facts}


def mark_variable_calls(code: str, sats: list[Any]) -> None:
    """`_calls_out_file_pass` for C: mark each unit's bare calls made through a variable it can see (S1), record
    the functions its body stores in fields and local tables or passes to a call (S2b, S4), then those its
    file-scope tables name (S2), and the types a dispatch call is read through (S3)."""
    wanted: list[tuple[Any, int, int, list[str]]] = []
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        quals = sat.get("calls_out_qualifiers") or {}
        bare = [c for c in sat.get("calls_out_to") or [] if "" in quals.get(c, ())]
        if bare:
            wanted.append((sat, start, end, bare))
    text = _NOT_CODE.sub(_blank, code)
    if wanted:
        _mark_bare_calls(text, sats, wanted)
    _mark_value_references(code, text, sats)
    _mark_parenthesised_calls(code, text, sats)
    _mark_initializer_references(code, text, sats)
    _mark_receiver_types(text, sats)
    _mark_struct_definitions(text, sats)


def _mark_bare_calls(text: str, sats: list[Any], wanted: list[tuple[Any, int, int, list[str]]]) -> None:
    declared, file_scope = _declarations(text, {c for _, _, _, bare in wanted for c in bare}, sats)
    for sat, start, end, bare in wanted:
        params = _parameters(text, str(sat.get("name") or ""), start, end)
        for callee in bare:
            offsets = declared.get(callee, [])
            at = bisect.bisect_left(offsets, start)
            if callee in params or callee in file_scope or (at < len(offsets) and offsets[at] < end):
                quals = sat["calls_out_qualifiers"]
                quals[callee] = list(dict.fromkeys(VARIABLE_QUALIFIER if q == "" else q for q in quals[callee]))
