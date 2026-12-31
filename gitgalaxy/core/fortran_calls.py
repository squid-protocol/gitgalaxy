# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Fortran call sites for `calls_out_to` (#5638).

Fortran spells an array element and a function reference the same way, `NAME(...)`, so a
regex cannot tell them apart. A statement scan can: a `NAME(` is a function reference unless
the unit declares NAME an array (`REAL W(3,3)`, `DIMENSION`, `COMMON`, `DIMENSION(n) ::`), it
heads an assignment (`A(I) = ...` is an element store, `F(X) = ...` a statement-function
definition, never a call), it follows `%` (a component), or it is a statement keyword or an
intrinsic. `CALL NAME` records with or without an argument list. A name defined nowhere in
the scanned tree is dropped later by core/call_resolver.py (an external or an array declared
in another file), so this only has to exclude what the unit itself shows is not a call.
"""

import re
from typing import Any

_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_NAME_PAREN = re.compile(r"(?<![\w%])(" + _NAME + r")[ \t]*\(")
_CALL = re.compile(r"(?i)^call[ \t]+(" + _NAME + r")")
_LABEL = re.compile(r"^\d+[ \t]+")
# `IF (cond) stmt`, `WHERE (mask) stmt`, `FORALL (...) stmt`: the guarded statement is scanned too
_GUARD = re.compile(r"(?i)^(?:if|where|forall)[ \t]*\(")
# fixed form: a non-blank, non-zero character in column 6 continues the previous line. Only a punctuation
# mark or a lone digit counts: a free-form line indented five spaces starts with a letter or a label
_FIXED_CONTINUATION = re.compile(r"\n[ \t]{5}(?:[^\w\s]|[1-9](?=[ \t]))")
_FREE_CONTINUATION = re.compile(r"&[ \t]*\n[ \t]*&?")
_DECL = re.compile(
    r"(?i)^(?:integer|real|double[ \t]+precision|complex|logical|character|byte|type(?=[ \t]*\()|class(?=[ \t]*\()|"
    r"dimension|common|allocatable|pointer|target|save|equivalence|data|parameter|external|intrinsic|"
    r"implicit|use|format|namelist|optional|intent|volatile|value|public|private|protected|"
    r"(?:pure|elemental|recursive|impure|module)[ \t]+(?:function|subroutine)|function|subroutine|"
    r"entry|program|module|interface|end|contains)(?![A-Za-z0-9_])"
)
_TYPE_HEAD = re.compile(
    r"(?i)(?:dimension|common|equivalence|double[ \t]+precision|[a-z]+(?:[ \t]*\*[ \t]*(?:\d+|\([^)]*\)))?"
    r"(?:[ \t]*\([^)]*\))?)[ \t]*"
)
_DIMENSION_ATTR = re.compile(r"(?i)\b(?:dimension|allocatable)\b")
_KEYWORD_WORDS = (
    "if elseif while do select case where forall read write print open close inquire rewind backspace "
    "endfile return stop pause allocate deallocate nullify goto assign associate block format wait flush "
    "type class selectcase kind len"
)
# `character(len=n)` is a type (`allocate (character(len=n) :: s)`), `intent (in)` and `procedure (iface)` attributes
_KEYWORDS = frozenset(_KEYWORD_WORDS.split()) | {"character", "intent", "procedure"}
_TYPE_GUARD = re.compile(r"(?i)^(?:type|class)[ \t]+is\b")  # `type is (integer)` in a `select type`
_COMPUTED_GO_TO = re.compile(r"(?i)^go[ \t]*to[ \t]*(?=\()")  # `GO TO (10, 20), I`
# `elemental logical function f(a) result(b)`: any prefix, which `_DECL` does not list
_HEADER = re.compile(r"(?i)^(?!end\b)[^'\"=!%:]*\b(?:subroutine|function)[ \t]+" + _NAME + r"[ \t]*(?:\(|$)")


def _statements(text: str) -> list[str]:
    text = _FIXED_CONTINUATION.sub(" ", text)
    text = _FREE_CONTINUATION.sub(" ", text)
    out: list[str] = []
    for line in text.split("\n"):
        out.extend(part.strip() for part in line.split(";") if part.strip())
    return out


def _balanced_end(s: str, open_idx: int) -> int:
    """Index just past the `)` matching the `(` at open_idx, or -1."""
    depth = 0
    for i in range(open_idx, len(s)):
        if s[i] == "(":
            depth += 1
        elif s[i] == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


def _split_top(s: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    cur: list[str] = []
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


def _declared_arrays(stmt: str) -> set[str]:
    """Names this declaration statement makes arrays."""
    head, sep, entities = stmt.partition("::")
    all_arrays = False
    if sep:
        all_arrays = bool(_DIMENSION_ATTR.search(head))
    else:
        m = _TYPE_HEAD.match(stmt)
        entities = stmt[m.end() :] if m else stmt
        # `COMMON /blk/ A(10), B`: drop each block name
        entities = re.sub(r"/[^/]*/", " ", entities)
        all_arrays = bool(re.match(r"(?i)dimension\b", stmt))
    names: set[str] = set()
    for part in _split_top(entities):
        m2 = re.match(r"\A[ \t]*+(" + _NAME + r")[ \t]*(\()?", part)
        if m2 and (m2.group(2) or all_arrays):
            names.add(m2.group(1).casefold())
    return names


def _heads_assignment(stmt: str) -> bool:
    """`NAME(...)... = value` at statement level: an element store or a statement-function definition."""
    m = _NAME_PAREN.match(stmt)
    if not m:
        return False
    i = m.end() - 1
    while i != -1 and i < len(stmt) and stmt[i] == "(":
        i = _balanced_end(stmt, i)
        while 0 <= i < len(stmt) and stmt[i] in " \t":
            i += 1
    if i == -1:
        return False
    while i < len(stmt) and stmt[i] == "%":
        m3 = re.match(r"%[ \t]*" + _NAME + r"[ \t]*", stmt[i:])
        if not m3:
            return False
        i += m3.end()
        while i < len(stmt) and stmt[i] == "(":
            i = _balanced_end(stmt, i)
            if i == -1:
                return False
            while i < len(stmt) and stmt[i] in " \t":
                i += 1
    return stmt[i : i + 1] == "=" and stmt[i + 1 : i + 2] != "="


def fortran_call_names(block: str, ignore: frozenset[str]) -> list[str]:
    """Callee names of one program unit, in source order, with duplicates (the caller dedups)."""
    statements = [_LABEL.sub("", s) for s in _statements(block)]
    arrays: set[str] = set()
    for s in statements:
        if _DECL.match(s):
            arrays |= _declared_arrays(s)
    calls: list[str] = []
    for stmt in statements:
        if _DECL.match(stmt) or _HEADER.match(stmt) or _TYPE_GUARD.match(stmt):
            continue
        while True:
            g = _GUARD.match(stmt)
            if not g:
                break
            end = _balanced_end(stmt, g.end() - 1)
            if end == -1:
                break
            # the condition is scanned like any expression; the guarded statement is what remains
            calls.extend(_references(stmt[g.end() : end - 1], arrays, ignore))
            rest = stmt[end:].strip()
            if not rest or re.match(r"(?i)then\b", rest):
                stmt = ""
                break
            stmt = rest
        if not stmt:
            continue
        stmt = _COMPUTED_GO_TO.sub("", stmt)
        m = _CALL.match(stmt)
        if m:
            calls.append(m.group(1))
            stmt = stmt[m.end() :]
        elif _heads_assignment(stmt):
            stmt = stmt[stmt.index("(") :]
            # the subscripts and the right-hand side still hold references
        calls.extend(_references(stmt, arrays, ignore))
    return calls


def _split_top_colon_free(expr: str, open_idx: int) -> str:
    """The argument text of the `(` at open_idx with nested parentheses blanked, to find a top-level `:`."""
    end = _balanced_end(expr, open_idx)
    inner = expr[open_idx + 1 : end - 1 if end != -1 else len(expr)]
    out: list[str] = []
    depth = 0
    for ch in inner:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _references(expr: str, arrays: set[str], ignore: frozenset[str]) -> list[str]:
    out = []
    for m in _NAME_PAREN.finditer(expr):
        key = m.group(1).casefold()
        if key in arrays or key in _KEYWORDS or key in ignore:
            continue
        if ":" in _split_top_colon_free(expr, m.end() - 1):
            continue
        out.append(m.group(1))
    return out


# ---------------------------------------------------------------- what only the whole file, or another module, shows
#
# Three facts of a unit go to core/legacy_targets.py in `calls_out_receiver_types`, under keys no receiver can have:
#   `@use`            the modules the unit sees: `module|*` or `module|only`, each followed by `|local=remote` names
#   `@bound:NAME`     `call obj%NAME(..)`: each way the object is typed, `type` or `type.component.component`
#   `@boundref:NAME`  the same for `x = obj%NAME(..)`, which may be an array component instead
# and a module or a derived type tells what it holds in its class row's `field_types` (`fortran_type_facts`).

_USE = re.compile(
    r"(?i)^use(?:[ \t]*,[ \t]*(?:non_)?intrinsic\b)?(?:[ \t]*::)?[ \t]*(" + _NAME + r")[ \t]*(?:,(.*))?$", re.S
)
_ONLY = re.compile(r"(?i)^only[ \t]*:(.*)$", re.S)
_OBJECT_DECL = re.compile(r"(?i)^(?:type|class)[ \t]*\([ \t]*(" + _NAME + r")(?:[^\w)][^)]*)?\)[^:]*::(.*)$", re.S)
_MEMBER_CHAIN = re.compile(
    r"(?<![\w%])(" + _NAME + r"(?:[ \t]*\((?:[^()]|\([^()]*\))*\))?"
    r"(?:[ \t]*%[ \t]*" + _NAME + r"(?:[ \t]*\((?:[^()]|\([^()]*\))*\))?){1,6})"
)
_GROUPS = re.compile(r"\((?:[^()]|\([^()]*\))*\)")
_TYPE_OPEN = re.compile(
    r"(?i)^type(?:[ \t]*,(?P<attrs>[^:]*)::[ \t]*|[ \t]*::[ \t]*|[ \t]+)(?P<name>" + _NAME + r")(?:[ \t]*\([^)]*\))?$"
)
_EXTENDS = re.compile(r"(?i)extends[ \t]*\([ \t]*(" + _NAME + r")")
_MODULE_OPEN = re.compile(r"(?i)^module[ \t]+(?!procedure\b|subroutine\b|function\b)(" + _NAME + r")$")
# `procedure [, attributes] [::] name [=> target], ...`; group 1 is a deferred binding's interface
_PROCEDURE = re.compile(r"(?i)^procedure[ \t]*(\([^)]*\))?(?:[^:]*::|(?![ \t]*,))[ \t]*(.+)$", re.S)
_GENERIC = re.compile(r"(?i)^generic\b[^:]*::[ \t]*(" + _NAME + r")[ \t]*=>[ \t]*([^ \t].*)$", re.S)
_LITERAL_OR_COMMENT = re.compile(r"""'[^'\n]*'|"[^"\n]*"|![^\n]*""")
_STRING_BLANK = re.compile(r"[^\n]")


def _names(entities: str) -> list[str]:
    """The entity names of a declaration's list, casefolded."""
    found = (re.match(r"\A[ \t]*(" + _NAME + r")", part) for part in _split_top(entities))
    return [m.group(1).casefold() for m in found if m]


def _use_fact(stmt: str) -> str | None:
    m = _USE.match(stmt)
    if not m:
        return None
    rest = (m.group(2) or "").strip()
    only = _ONLY.match(rest)
    names = []
    for part in _split_top(only.group(1) if only else rest):
        local, arrow, remote = (x.strip().casefold() for x in part.partition("=>"))
        if re.fullmatch(_NAME, local) and (only or arrow):
            names.append(f"{local}={remote if arrow else local}")
    return "|".join([m.group(1).casefold(), "only" if only else "*", *names])


def _object_types(statements: list[str]) -> dict[str, str]:
    """Object -> the derived type it is declared with, casefolded."""
    out = {}
    for stmt in statements:
        m = _OBJECT_DECL.match(stmt)
        if m:
            out.update(dict.fromkeys(_names(m.group(2)), m.group(1).casefold()))
    return out


def _outside_types(statements: list[str]) -> list[str]:
    """The statements outside every `type ... end type`."""
    out, inside = [], False
    for stmt in statements:
        if inside:
            inside = not re.match(r"(?i)end[ \t]*type\b", stmt)
        elif _TYPE_OPEN.match(stmt):
            inside = True
        else:
            out.append(stmt)
    return out


def _own_statements(statements: list[str]) -> list[str]:
    """The statements that declare names of their own scope: without the `interface` blocks (each body in one is a
    scope of its own) and the procedure headers, whose `f(a, b)` declares no array."""
    out, inside = [], False
    for stmt in statements:
        if re.match(r"(?i)(?:abstract[ \t]+)?interface\b(?![ \t]*[=(%])", stmt):
            inside = True
        elif inside:
            inside = re.match(r"(?i)end[ \t]*interface\b", stmt) is None
        elif not _HEADER.match(stmt):
            out.append(stmt)
    return out


def fortran_type_facts(code: str) -> dict[str, dict[str, str]]:
    """Module or derived type -> what a name in it is, casefolded: a component's or a module object's type, `()` for an
    array, `%name` -> the procedure a binding runs (only when it names one), and `<` -> the type it extends."""
    facts: dict[str, dict[str, str]] = {}
    module: str | None = None
    current: str | None = None
    bindings = in_procedures = interface = False
    for stmt in _statements(_LITERAL_OR_COMMENT.sub(" ", code)):
        if current is None:
            m = _MODULE_OPEN.match(stmt)
            if m:
                module, in_procedures = m.group(1).casefold(), False
                continue
            if interface:
                interface = re.match(r"(?i)end[ \t]*interface\b", stmt) is None
                continue
            if re.match(r"(?i)(?:abstract[ \t]+)?interface\b(?![ \t]*[=(%])", stmt):
                interface = True  # each body in the block is a scope of its own
                continue
            if re.match(r"(?i)\A(?:contains$|end[ \t]*module\b|[^!'\"=]*\b(?:subroutine|function)[ \t]+\w)", stmt):
                in_procedures = True  # past the module's own declarations
                continue
            m = _TYPE_OPEN.match(stmt)
            if m:
                current, bindings = m.group("name").casefold(), False
                held = facts.setdefault(current, {})
                parent = _EXTENDS.search(m.group("attrs") or "")
                if parent:
                    held["<"] = parent.group(1).casefold()
                continue
            if module is None or in_procedures:
                continue
            held = facts.setdefault(module, {})
        else:
            if re.match(r"(?i)end[ \t]*type\b", stmt):
                current = None
                continue
            if stmt.casefold() == "contains":
                bindings = True
                continue
            held = facts[current]
            if bindings:
                generic = _GENERIC.match(stmt)
                bound = _PROCEDURE.match(stmt)
                if generic:
                    runs = _names(generic.group(2))
                    if len(runs) == 1:
                        held["%" + generic.group(1).casefold()] = "%" + runs[0]
                elif bound and not bound.group(1):
                    for part in _split_top(bound.group(2)):
                        name, arrow, target = (x.strip().casefold() for x in part.partition("=>"))
                        if re.fullmatch(_NAME, name):
                            held["%" + name] = target if arrow else name
                continue
        if not _DECL.match(stmt):
            continue
        m = _OBJECT_DECL.match(stmt)
        if m:
            held.update(dict.fromkeys(_names(m.group(2)), m.group(1).casefold()))
        for name in _declared_arrays(stmt):
            held.setdefault(name, "()")
    return {name: held for name, held in facts.items() if held}


_UNIT_LINE = re.compile(
    r"(?im)^[ \t]*(?:(?P<block>end[ \t]*interface\b)|(?P<interface>(?:abstract[ \t]+)?interface\b)"
    r"|(?P<end>end(?:[ \t]*(?:program|(?:sub)?module|subroutine|function)\b[^\n]*|[ \t]*$))"
    r"|(?P<open>program[ \t]+\w|module[ \t]+(?!procedure\b|subroutine\b|function\b)\w|submodule[ \t]*\("
    r"|(?!end\b)[^\n'\"=!%]{0,120}?\b(?:subroutine|function)[ \t]+\w))"
)


def _hosts(text: str) -> dict[int, tuple[int, ...]]:
    """The line start of each program unit -> those of the units that contain it, outermost first."""
    out: dict[int, tuple[int, ...]] = {}
    stack: list[int] = []
    in_interface = False
    for m in _UNIT_LINE.finditer(text):
        if m.group("block"):
            in_interface = False
        elif m.group("interface"):
            in_interface = True
        elif in_interface:
            continue
        elif m.group("end"):
            if stack:
                stack.pop()
        else:
            out[m.start()] = tuple(stack)
            stack.append(m.start())
    return out


def fortran_call_pass(code: str, sats: list[Any]) -> None:
    """`_calls_out_file_pass`: records the facts above on each unit. `call obj%go` calls `go`, never `obj`, and an
    element of an array the enclosing module declares is no call."""
    text = _LITERAL_OR_COMMENT.sub(lambda m: _STRING_BLANK.sub(" ", m.group(0)), code)
    units = [s for s in sats if isinstance(s.get("start_idx"), int) and isinstance(s.get("end_idx"), int)]
    spans = sorted({(s["start_idx"], s["end_idx"]) for s in units})

    def own(start: int, end: int) -> list[str]:
        """The statements of `text[start:end]` outside the units nested in it."""
        out = text[start:end]
        for a, b in spans:
            if start <= a and b <= end and (a, b) != (start, end):
                out = out[: a - start] + _STRING_BLANK.sub(" ", out[a - start : b - start]) + out[b - start :]
        return [_LABEL.sub("", s) for s in _statements(out)]

    host = _own_statements(_outside_types(own(0, len(text))))
    scopes = {span: own(*span) for span in spans}
    defined = {str(s.get("name") or "").casefold() for s in sats}
    host_arrays = {n for s in host if _DECL.match(s) for n in _declared_arrays(s)} - defined
    hosts = _hosts(text)
    by_start = {text.rfind("\n", 0, a) + 1: s for (a, _), s in scopes.items()}
    for sat in units:
        span = (sat["start_idx"], sat["end_idx"])
        # a contained procedure sees its host's names (host association); its span is not inside the host's
        around = [by_start[a] for a in hosts.get(text.rfind("\n", 0, span[0]) + 1, ()) if a in by_start]
        visible = [host, *around, scopes[span]]
        types: dict[str, str] = {}
        uses: dict[str, None] = {}
        arrays = set(host_arrays)
        for statements in map(_own_statements, visible):
            types.update(_object_types(statements))
            uses.update(dict.fromkeys(u for s in statements if (u := _use_fact(s))))
        for statements in around:
            arrays |= {n for s in _own_statements(statements) if _DECL.match(s) for n in _declared_arrays(s)} - defined
        calls: list[str] = sat.setdefault("calls_out_to", [])
        calls[:] = [c for c in calls if c.casefold() not in arrays]
        facts: dict[str, dict[str, None]] = {}
        plain = {
            c.casefold()
            for s in scopes[span]
            for c in re.findall(r"(?i)\bcall[ \t]+(" + _NAME + r")(?![ \t]*[(%\w])", s)
        }
        plain |= {
            m.group(1).casefold()
            for s in scopes[span]
            for m in re.finditer(r"(?i)\bcall[ \t]+(" + _NAME + r")[ \t]*(?=\()", s)
            if not s[_balanced_end(s, m.end()) :].lstrip().startswith("%") or _balanced_end(s, m.end()) == -1
        }
        receivers: set[str] = set()
        for stmt in scopes[span]:
            if "%" not in stmt or _DECL.match(stmt):
                continue
            store = _MEMBER_CHAIN.match(stmt)
            for m in _MEMBER_CHAIN.finditer(stmt):
                verb = re.search(r"(?i)\bcall[ \t]+$", stmt[: m.start()])
                chain = m.group(1).rstrip()
                if not verb and (
                    not chain.endswith(")")
                    or (
                        store is not None
                        and m.start() == store.start()
                        and re.match(r"\A[ \t]*=(?!=)", stmt[m.end() :])
                    )
                ):
                    continue  # a component, or a store into one
                segments = [x.strip().casefold() for x in _GROUPS.sub("", chain).split("%")]
                base, name = segments[0], segments[-1]
                if verb:
                    receivers.add(base)
                    if name not in (c.casefold() for c in calls):
                        calls.append(name)
                path = ".".join([types.get(base, "?" + base), *segments[1:-1]])
                facts.setdefault(("@bound:" if verb else "@boundref:") + name, {})[path] = None
        calls[:] = [c for c in calls if c.casefold() not in receivers - plain]
        if facts or uses:
            held = sat.setdefault("calls_out_receiver_types", {})
            held.update({key: " ".join(paths) for key, paths in facts.items()})
            if uses and (calls or facts):
                held["@use"] = ";".join(uses)
