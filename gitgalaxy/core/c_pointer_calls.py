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

It is a lexical reading, linear in the file: only the names a unit calls bare (and the entries of initializers) are
looked at, and each declaration test reads a bounded stretch of text. Anything it cannot read stays as it was.
"""

import bisect
from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

VARIABLE_QUALIFIER = "<var>"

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
_TYPE_PREFIX = re.compile(r"\s*(?:for\s*\(\s*)?(?:" + _ID + r"(?![" + ID_CONTINUE + r"])[\s*]*)+")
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
_REFERENCE_UNIT = "__global_context__"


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


def _entry_names(span: str) -> list[str]:
    """The names that are a whole entry of the initializer `span`: `fn`, `&fn`, `(cast) fn`, `.field = fn`.

    A field designator, a struct tag, an operand (`a | b`, `fn(x)`, `x->fn`) and a macro's argument are not. A span
    holding a `;` is no initializer (the braces were misread): nothing is read."""
    parts = _TOKEN.findall(span)
    if ";" in parts:
        return []
    names: list[str] = []
    stack: list[tuple[str, bool]] = []  # (bracket, a `(...)` standing where an entry starts: a cast)
    cast_closes: set[int] = set()
    for i, part in enumerate(parts):
        previous = parts[i - 1] if i else "="
        if part in ("{", "(", "["):
            stack.append((part, part == "(" and (previous in _ENTRY_OPENERS or i - 1 in cast_closes)))
        elif part in ("}", ")", "]"):
            if stack and stack.pop()[1]:
                cast_closes.add(i)
        elif stack and stack[-1][0] == "{" and parts[i + 1 : i + 2] in ([","], ["}"]) and _NAME.fullmatch(part):
            at = i - 1
            if previous == "&":
                at -= 1
            if at >= 0 and (parts[at] in _ENTRY_OPENERS or at in cast_closes):
                names.append(part)
    return names


def _mark_initializer_references(code: str, text: str, sats: list[Any]) -> None:
    """Append the calls-only unit holding the functions the file's initializer tables name (S2)."""
    entries = [name for start, end in _initializer_spans(text) for name in _entry_names(text[start:end])]
    names = dict.fromkeys(entries)
    if not names:
        return
    # a variable or a macro of this file by that name is what the entry reads, not a function
    hidden = _declarations(text, set(names), sats)[1].union(_DEFINE.findall(code))
    references = [n for n in names if n not in hidden]
    if not references:
        return
    # No line, no span, no size: it is no function, only the file's own uses (`calls_only`).
    sats.append(
        {
            "name": _REFERENCE_UNIT,
            "calls_only": True,
            "is_synthetic_slice": True,
            "references_to": references,
            "references_qualifiers": {n: [""] for n in references},
            "calls_out_to": [],
            "calls_out_qualifiers": {},
            "calls_out_receiver_types": {},
            "calls_out_arities": {},
            "transfers_to": [],
            "hit_vector": {},
            "start_line": 0,
            "end_line": 0,
            "loc": 0,
            "coding_loc": 0,
            "branch": 0,
            "branch_count": 0,
            "args": 0,
            "args_count": 0,
            "magnitude": 0.0,
            "mag": 0.0,
            "impact": 0.0,
        }
    )


def mark_variable_calls(code: str, sats: list[Any]) -> None:
    """`_calls_out_file_pass` for C: mark each unit's bare calls made through a variable it can see (S1), then
    record the functions its initializer tables name (S2)."""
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
    _mark_initializer_references(code, text, sats)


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
