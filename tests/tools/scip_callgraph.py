"""
SCIP -> call-graph contract: one adapter for every language with a SCIP indexer (#3783,
epic #3772).

A SCIP index (https://github.com/sourcegraph/scip) records every definition and every
reference of a symbol, resolved by the language's own compiler, and -- for the indexers
that emit it -- each definition's `enclosing_range` (its whole extent). A call edge is
then a reference IN CALL POSITION that sits inside a named callable definition's extent:

    caller  = the innermost callable definition (with a body) whose extent holds the
              reference -- an anonymous function's calls belong to the named unit around
              it, as the engine's calls_out rule C8 says;
    callee  = the referenced symbol, when the repo defines it with a body;
    external= the referenced symbol is callable and defined outside the repo (the JDK,
              an npm package): the call resolved ONLY outside the repo;
    a reference is a call when the next source character is `(` (after a `<...>` type
    argument list), or it is `new X(`. A method reference (`Foo::bar`), a type or a
    field reference is not a call.

Names follow the engine (callgraph-language-onboarding, "Name units the way the engine
names them"): an overload's `(+1)` disambiguator is dropped (each overload stays its own
def, at its own line); a Java constructor is its class's name, a TypeScript one is
`constructor`; a method of an anonymous class is a local symbol carrying its name. A
bodyless declaration (an abstract or interface method, an overload signature) is not a
def: no code runs there (#3757). Lines are the 1-based line of the declared name.

The reader is a dependency-free protobuf decoder for the fields used here; the schema
is scip.proto (Index 1 metadata, 2 documents; Document 1 relative_path, 2 occurrences,
3 symbols; Occurrence 1 range, 2 symbol, 3 symbol_roles, 7 enclosing_range, and the typed
forms newer indexers write instead of the packed 1 and 7 (scip-java 0.13's Kotlin indexer):
8 single_line_range / 9 multi_line_range, 10 / 11 the same for the enclosing range, each a
message {1 line, 2 start, 3 end} / {1 start_line, 2 start_char, 3 end_line, 4 end_char};
SymbolInformation 1 symbol, 5 kind, 6 display_name; Metadata 2 tool_info {1 name, 2
version}).

    python tests/tools/scip_callgraph.py contract <index.scip> <source-root>   # contract JSON
    python tests/tools/scip_callgraph.py compare <a.json> <b.json>              # edge agreement
    python tests/tools/scip_callgraph.py compdb <source-root> --lang c|cpp      # for scip-clang
"""

from __future__ import annotations

import argparse
import ast
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from collections.abc import Iterator

from gitgalaxy.core.source_text import read_source
from maven_exe import maven_utf8_env, mvn_executable, run_decoded

# ----------------------------------------------------------------------------- protobuf


def _varint(b: bytes, i: int) -> tuple[int, int]:
    x = s = 0
    while True:
        c = b[i]
        i += 1
        x |= (c & 0x7F) << s
        if c < 0x80:
            return x, i
        s += 7


def _fields(b: bytes) -> Iterator[tuple[int, int, Any]]:
    i, n = 0, len(b)
    while i < n:
        key, i = _varint(b, i)
        num, wire = key >> 3, key & 7
        if wire == 0:
            v, i = _varint(b, i)
        elif wire == 2:
            ln, i = _varint(b, i)
            v, i = b[i : i + ln], i + ln
        elif wire == 5:
            v, i = b[i : i + 4], i + 4
        elif wire == 1:
            v, i = b[i : i + 8], i + 8
        else:
            raise ValueError(f"scip_callgraph: unsupported protobuf wire type {wire}")
        yield num, wire, v


def _ints(wire: int, v: Any, acc: list[int]) -> list[int]:
    """A repeated int32: packed (wire 2) or one element at a time (wire 0)."""
    if wire == 0:
        return acc + [v]
    out, i = list(acc), 0
    while i < len(v):
        x, i = _varint(v, i)
        out.append(x)
    return out


def _typed_range(v: bytes, multi: bool) -> list[int]:
    """A typed SingleLineRange {1 line, 2 start, 3 end} or MultiLineRange {1..4} as the packed form
    ([line, start, end] / [line, start, end_line, end]); a zero field is omitted on the wire."""
    f = {num: x for num, _w, x in _fields(v)}
    return [f.get(k, 0) for k in ((1, 2, 3, 4) if multi else (1, 2, 3))]


@dataclass
class Occurrence:
    range: list[int]
    symbol: str
    roles: int
    enclosing: list[int]

    @property
    def is_definition(self) -> bool:
        return bool(self.roles & 1)


@dataclass
class Document:
    path: str
    occurrences: list[Occurrence] = field(default_factory=list)
    symbols: dict[str, tuple[int, str]] = field(default_factory=dict)  # symbol -> (kind, display_name)


def read_index(data: bytes) -> tuple[dict[str, str], list[Document]]:
    """(tool info, documents) of a serialized SCIP Index."""
    tool: dict[str, str] = {}
    docs: list[Document] = []
    for num, _w, v in _fields(data):
        if num == 1:
            for mnum, _mw, mv in _fields(v):
                if mnum == 2:
                    for tnum, _tw, tv in _fields(mv):
                        if tnum in (1, 2):
                            tool[{1: "name", 2: "version"}[tnum]] = tv.decode()
        elif num == 2:
            doc = Document("")
            for dnum, _dw, dv in _fields(v):
                if dnum == 1:
                    doc.path = dv.decode().replace("\\", "/")
                elif dnum == 2:
                    occ = Occurrence([], "", 0, [])
                    typed_range: list[int] = []
                    typed_enclosing: list[int] = []
                    for onum, ow, ov in _fields(dv):
                        if onum == 1:
                            occ.range = _ints(ow, ov, occ.range)
                        elif onum == 2:
                            occ.symbol = ov.decode()
                        elif onum == 3:
                            occ.roles = ov
                        elif onum == 7:
                            occ.enclosing = _ints(ow, ov, occ.enclosing)
                        elif onum in (8, 9):
                            typed_range = _typed_range(ov, onum == 9)
                        elif onum in (10, 11):
                            typed_enclosing = _typed_range(ov, onum == 11)
                    # the typed forms stand in only where the packed field is absent
                    occ.range = occ.range or typed_range
                    occ.enclosing = occ.enclosing or typed_enclosing
                    if len(occ.range) >= 3:  # an occurrence with no position cannot be placed
                        doc.occurrences.append(occ)
                elif dnum == 3:
                    sym, kind, display = "", 0, ""
                    for snum, _sw, sv in _fields(dv):
                        if snum == 1:
                            sym = sv.decode()
                        elif snum == 5:
                            kind = sv
                        elif snum == 6:
                            display = sv.decode()
                    doc.symbols[sym] = (kind, display)
            docs.append(doc)
    return tool, docs


# ----------------------------------------------------------------------------- symbols

# SymbolInformation.Kind values that run code when called; AbstractMethod (66) is bodyless.
CALLABLE_KINDS = frozenset({9, 17, 26, 80})  # Constructor, Function, Method, StaticMethod
ABSTRACT_KIND = 66
_CONSTRUCTOR_NAMES = {"<init>", "<constructor>", "constructor"}
# languages whose conventions (extents, names, call rule, scope) are in scip_lang.py (#8161 PR 5)
_LANG_CONVENTIONS = frozenset({"csharp", "kotlin", "php", "c", "cpp", "ruby"})
# scip-clang names a symbol by its signature, not its file: two files' `static` helpers share one (#10127)
_C_LANGS = frozenset({"c", "cpp"})
# the indexers whose every enclosing extent is a body's: no `{` or `=>` to look for. scip-python (#3641)
# gives each `def` and `class` an enclosing_range; its body is an indented block.
_BODY_EXTENTS = _LANG_CONVENTIONS | {"python"}


def _descriptors(symbol: str) -> list[tuple[str, str]]:
    """(name, suffix) of each descriptor of a global SCIP symbol; suffix is one of
    `/` namespace, `#` type, `.` term, `().` method, `:` meta, `!` macro, `[]` type
    parameter, `()` parameter. Names may be `backtick`-quoted."""
    # scheme, manager, package name, version, then the descriptors ("  " escapes a space)
    parts = re.split(r"(?<! ) (?! )", symbol, maxsplit=4)
    text = parts[-1] if len(parts) == 5 else ""
    out: list[tuple[str, str]] = []
    i = 0
    while i < len(text):
        if text[i] == "`":
            j = i + 1
            while j < len(text) and not (text[j] == "`" and text[j + 1 : j + 2] != "`"):
                j += 2 if text[j] == "`" else 1
            name, i = text[i + 1 : j].replace("``", "`"), j + 1
        elif text[i] in "[(":
            close = "]" if text[i] == "[" else ")"
            j = text.index(close, i)
            if text[i] == "[" and "`" in text[i:j]:  # rust: `[`[u8]`]`, a quoted type holding `]`
                q = text.index("`", i)
                j = text.index(close, text.index("`", q + 1))
            out.append((text[i + 1 : j], "[]" if close == "]" else "()"))
            i = j + 1
            continue
        else:
            m = re.match(r"[\w$+\-<>]+", text[i:])
            if not m:
                i += 1
                continue
            name, i = m.group(0), i + m.end()
        if text[i : i + 1] == "(":  # a method: name(disambiguator).
            j = text.index(")", i)
            out.append((name, "()."))
            i = j + 2
        elif i < len(text):
            out.append((name, text[i]))
            i += 1
    return out


def _ctor_names(lang: str) -> frozenset[str]:
    """The constructor names of `lang`'s SCIP symbols (C# `.ctor`, PHP `__construct`, else `<init>`...)."""
    import scip_lang

    if lang == "python":
        return frozenset({"__init__"})
    return frozenset(_CONSTRUCTOR_NAMES) | scip_lang.CONSTRUCTOR_NAMES.get(lang, frozenset())


def _name(symbol: str, display: str, lang: str) -> str | None:
    """The engine's name for a callable symbol, or None if it is not one we name."""
    if symbol.startswith("local "):
        return display or None
    desc = _descriptors(symbol)
    if not desc:
        return None
    name, suffix = desc[-1]
    if suffix not in ("().", "."):
        return None
    if lang in _LANG_CONVENTIONS:
        import scip_lang

        named = scip_lang.name(symbol, lang)
        if named is not None:
            return named
    if name in _CONSTRUCTOR_NAMES:
        if lang == "java":  # the engine names a Java constructor after its class
            owner = [n for n, s in desc[:-1] if s == "#"]
            return owner[-1] if owner else None
        return "constructor"
    return name


# ----------------------------------------------------------------------------- contract

# a definition's key in the contract: (path, name, line)
DefKey = tuple[str, str, int]


def _span(r: list[int]) -> tuple[int, int, int, int]:
    """SCIP range [line, char, end_char] or [line, char, end_line, end_char], 0-based."""
    return (r[0], r[1], r[0], r[2]) if len(r) == 3 else (r[0], r[1], r[2], r[3])


def _within(pos: tuple[int, int], span: tuple[int, int, int, int]) -> bool:
    return (span[0], span[1]) <= pos <= (span[2], span[3])


def _text(lines: list[str], span: tuple[int, int, int, int]) -> str:
    if span[0] == span[2]:
        return lines[span[0]][span[1] : span[3]] if span[0] < len(lines) else ""
    body = [lines[span[0]][span[1] :]] + lines[span[0] + 1 : span[2]] + [lines[min(span[2], len(lines) - 1)][: span[3]]]
    return "\n".join(body)


def _rust_enclosing(lines: list[str], after: tuple[int, int]) -> list[int]:
    """rust-analyzer emits no enclosing_range (#3785), so a fn's extent is read from the source:
    from the end of its name to the `;` of a bodyless declaration, or through the `{...}` block
    that closes it. Strings, raw strings, chars and comments are skipped. [] when unterminated."""
    line, col = after
    depth_sig = 0  # () and [] nesting in the signature, so `[u8; 4]` is not a terminator
    depth = 0  # braces of the body
    in_body = False
    block = 0  # nested /* */ depth
    raw: int | None = None  # open raw string: number of # to close it
    while line < len(lines):
        text = lines[line]
        while col < len(text):
            ch = text[col]
            two = text[col : col + 2]
            if block:
                if two == "/*":
                    block += 1
                    col += 2
                elif two == "*/":
                    block -= 1
                    col += 2
                else:
                    col += 1
                continue
            if raw is not None:
                if ch == '"' and text[col + 1 : col + 1 + raw] == "#" * raw:
                    col += 1 + raw
                    raw = None
                else:
                    col += 1
                continue
            if two == "//":
                break
            if two == "/*":
                block = 1
                col += 2
                continue
            if ch == "r" and (col == 0 or not (text[col - 1].isalnum() or text[col - 1] == "_")):
                hashes = len(text[col + 1 :]) - len(text[col + 1 :].lstrip("#"))
                if text[col + 1 + hashes : col + 2 + hashes] == '"':
                    raw = hashes
                    col += 2 + hashes
                    continue
            if ch == '"':
                col += 1
                while col < len(text) and text[col] != '"':
                    col += 2 if text[col] == "\\" else 1
                col += 1  # a string that runs past the line is closed by the next quote only when on one line
                continue
            if ch == "'":  # a char literal ('{', '\''), not a lifetime ('a)
                m = text[col + 1 : col + 3]
                if m.startswith("\\"):
                    close = text.find("'", col + 3)
                    col = close + 1 if close >= 0 else col + 1
                    continue
                if len(m) == 2 and m[1] == "'":
                    col += 3
                    continue
            elif ch in "([":
                if not in_body:
                    depth_sig += 1
            elif ch in ")]":
                if not in_body:
                    depth_sig -= 1
            elif ch == ";" and not in_body and depth_sig <= 0:
                return [after[0], after[1], line, col + 1]
            elif ch == "{":
                in_body = True
                depth += 1
            elif ch == "}" and in_body:
                depth -= 1
                if depth == 0:
                    return [after[0], after[1], line, col + 1]
            col += 1
        line += 1
        col = 0
    return []


def _has_body(lines: list[str], enclosing: list[int], after: tuple[int, int], lang: str = "") -> bool:
    """Code runs there: a `{` block or an arrow `=>` after the declared name. For a _BODY_EXTENTS
    language every extent is a body's (scip_lang.source_extent gives a bodyless declaration none)."""
    if not enclosing:
        return False
    if lang in _BODY_EXTENTS:
        return True
    span = _span(enclosing)
    rest = _text(lines, (after[0], after[1], span[2], span[3]))
    return "{" in rest or "=>" in rest


def _is_call(lines: list[str], span: tuple[int, int, int, int], lang: str = "", symbol: str = "") -> bool:
    """The reference is followed by an argument list: `f(`, `f<T>(`, Go's `f[T](`, or preceded
    by `new` (Kotlin also without one: scip_lang.is_call)."""
    if lang in _LANG_CONVENTIONS:
        import scip_lang

        if lang in _C_LANGS and scip_lang.passed_in_macro(lines, span, symbol):
            return False
        if scip_lang.is_call(lines, span, lang, symbol):
            return True
    line, end = span[2], span[3]
    tail = lines[line][end:] if line < len(lines) else ""
    rest = tail + "".join("\n" + x for x in lines[line + 1 : line + 3])
    s = rest.lstrip()
    if s.startswith("::<"):  # rust turbofish `f::<T>(`
        s = s[2:]
    # explicit type arguments: skip a balanced <...> (Go: [...], and a function cannot be indexed)
    opener, closer = ("[", "]") if lang == "go" else ("<", ">")
    if s.startswith(opener):
        depth = 0
        for k, ch in enumerate(s):
            depth += {opener: 1, closer: -1}.get(ch, 0)
            if depth == 0:
                s = s[k + 1 :].lstrip()
                break
        else:
            return False
    return s.startswith("(")


def contract_from_index(data: bytes, root: Path, lang: str) -> dict[str, Any]:
    """The call-graph contract (callgraph_refs.py) of a SCIP index whose relative paths are
    under `root` (the source root the indexer ran on)."""
    tool, docs = read_index(data)
    sources: dict[str, list[str]] = {}
    for d in docs:
        try:
            sources[d.path] = re.split(r"\r\n|\n|\r", read_source(root / d.path).text) or [""]
        except OSError:
            sources[d.path] = [""]
    if lang in _LANG_CONVENTIONS:
        import scip_lang

        scip_lang.normalize(docs, sources, lang)
    if lang == "python":
        for d in docs:
            _python_redefinitions(d.occurrences, sources[d.path])
    ctor_names = _ctor_names(lang)

    # every symbol the repo DEFINES, callable or not: a reference to a symbol defined here
    # that is not a def (a field, an abstract method) is neither an edge nor external
    defined: set[str] = {o.symbol for d in docs for o in d.occurrences if o.is_definition}
    kinds: dict[str, int] = {}
    for d in docs:
        for sym, (kind, _display) in d.symbols.items():
            kinds.setdefault(sym, kind)

    defs_by_symbol: dict[str, DefKey] = {}
    indents: dict[str, int] = {}  # Python: the indent of a symbol's first `def`
    same_symbol: dict[str, list[DefKey]] = collections.defaultdict(list)  # C / C++: every body of a symbol
    ctor_arity: dict[DefKey, int | None] = {}  # #4124: a class reference picks among these
    scopes: dict[str, list[tuple[tuple[int, int, int, int], DefKey]]] = collections.defaultdict(list)
    for d in docs:
        lines = sources[d.path]
        for o in d.occurrences:
            if not o.is_definition:
                continue
            kind, display = d.symbols.get(o.symbol, (0, ""))
            if kind == ABSTRACT_KIND or (kind and kind not in CALLABLE_KINDS):
                continue
            if not kind and o.symbol.startswith("local "):
                continue  # an untyped local (a variable, a parameter)
            name = _name(o.symbol, display, lang)
            if not name:
                continue
            if lang in _C_LANGS:
                import scip_lang

                name = scip_lang.c_name(lines, _span(o.range), o.symbol) or name
            is_term = not o.symbol.startswith("local ") and _descriptors(o.symbol)[-1][1] == "."
            if is_term and kind not in CALLABLE_KINDS and not _binds_function(lines, o):
                continue  # a term is a def only when it is bound to a function (`const f = () =>`)
            span = _span(o.range)
            enclosing = o.enclosing or (_rust_enclosing(lines, (span[2], span[3])) if lang == "rust" else [])
            if not _has_body(lines, enclosing, (span[2], span[3]), lang):
                continue
            if lang == "python":
                enclosing = _from_def_line(enclosing, span[0])
            key: DefKey = (d.path, name, span[0] + 1)
            if _descriptors(o.symbol)[-1:] and _descriptors(o.symbol)[-1][0] in ctor_names:
                ctor_arity[key] = _arg_count(lines, span[2], span[3], declaration=True)
            if o.symbol.startswith("local "):
                defs_by_symbol[f"{d.path}\0{o.symbol}"] = key
            elif lang != "python" or _indent(lines[span[0]]) <= indents.setdefault(o.symbol, _indent(lines[span[0]])):
                # Python: a call lands on the LAST `def` of a name (an overload set's implementation),
                # never on a nested function scip-python gave the enclosing method's symbol
                defs_by_symbol[o.symbol] = key
                same_symbol[o.symbol].append(key)
            scopes[d.path].append((_span(enclosing), key))

    edges: dict[tuple[DefKey, DefKey], int] = {}
    external: set[tuple[DefKey, str]] = set()
    classes = _constructors_by_class(defs_by_symbol, ctor_names)
    for d in docs:
        lines = sources[d.path]
        spans = sorted(scopes[d.path], key=lambda s: (s[0][0], s[0][1]))
        for o in d.occurrences:
            if o.is_definition or not o.symbol:
                continue
            span = _span(o.range)
            pos = (span[0], span[1])
            holders = [(s, k) for s, k in spans if _within(pos, s)]
            if not holders:
                continue
            caller = max(holders, key=lambda h: (h[0][0], h[0][1]))[1]  # innermost: latest start
            sym = f"{d.path}\0{o.symbol}" if o.symbol.startswith("local ") else o.symbol
            callee = defs_by_symbol.get(sym)
            constructs = _is_call(lines, span, lang) if lang == "python" else _after_new(lines, span)
            if callee is None and o.symbol in classes and constructs:
                # TypeScript `new X(`, Java `new X<T>() {}` (an anonymous subclass), Python `X(`:
                # the reference is to the class, so the constructor is chosen by argument count
                # (Python has one `__init__`; an inherited one is not followed)
                callee = _pick_constructor(classes[o.symbol], ctor_arity, lines, span)
            if callee is not None:
                callees = [callee]
                if lang in _C_LANGS and sym in same_symbol:  # this file's body, else every one
                    callees = [k for k in same_symbol[sym] if k[0] == d.path]
                    if not callees:
                        callees = same_symbol[sym]
                        if lang == "c":
                            import scip_lang

                            callees = scip_lang.link_group(root, d.path, lines, callees)
                if _is_call(lines, span, lang, o.symbol):
                    for target in callees:
                        if target != caller:
                            edges.setdefault((caller, target), span[0] + 1)
                continue
            if o.symbol.startswith("local ") or o.symbol in defined:
                continue
            ext = _external_name(o.symbol, kinds.get(o.symbol, 0), lang)
            if ext and _is_call(lines, span, lang, o.symbol):
                external.add((caller, ext))

    # Python redeclarations (overloads, a property's setter) and C's `#if` variants share one symbol:
    # every body is a def
    redeclared = (
        {k for spans in scopes.values() for _span_, k in spans} if lang in {"python", "go"} | _C_LANGS else set()
    )
    all_defs = sorted(set(defs_by_symbol.values()) | redeclared)
    return {
        "tool": tool.get("name", "scip"),
        "version": tool.get("version", ""),
        "files": len(docs),
        "defs": [list(k) for k in all_defs],
        "edges": [[list(a), list(b), line] for (a, b), line in sorted(edges.items())],
        "external": [[list(a), n] for a, n in sorted(external)],
    }


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _python_redefinitions(occurrences: list[Occurrence], lines: list[str]) -> None:
    """scip-python 0.6.8 marks only the FIRST `def` of a name as its definition: the later ones (an
    `@overload` set's implementation, a property's setter) read as references with no enclosing_range,
    so their calls would have no caller. Mark each as a definition, its extent taken from `ast`."""
    first = {o.symbol for o in occurrences if o.is_definition and o.symbol.endswith(").")}
    later = [
        o
        for o in occurrences
        if not o.is_definition
        and o.symbol in first
        and o.range[0] < len(lines)
        and re.fullmatch(r"\s*(?:async\s+)?def\s+", lines[o.range[0]][: o.range[1]])
    ]
    if not later:
        return
    try:
        tree = ast.parse("\n".join(lines))
    except (SyntaxError, ValueError):
        return
    ends = {
        n.lineno - 1: (n.end_lineno - 1, len(lines[n.end_lineno - 1]))
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno
    }
    for o in later:
        if end := ends.get(o.range[0]):
            o.roles |= 1  # SymbolRole.Definition
            o.enclosing = [o.range[0], 0, *end]


def _from_def_line(enclosing: list[int], line: int) -> list[int]:
    """A Python def's extent without its decorators. scip-python starts it at the first `@`, but a
    decorator expression runs in the surrounding scope: it is not a call the function makes."""
    span = _span(enclosing)
    return [line, 0, span[2], span[3]] if span[0] < line else enclosing


def _binds_function(lines: list[str], o: Occurrence) -> bool:
    """`const f = (...) =>` / `= function` / `= async (` on the definition's line."""
    span = _span(o.range)
    tail = lines[span[0]][span[3] :] if span[0] < len(lines) else ""
    return bool(re.match(r"\s*(?::[^=]*)?=\s*(?:async\s+)?(?:function\b|\(|[\w$]+\s*=>|<)", tail))


def _after_new(lines: list[str], span: tuple[int, int, int, int]) -> bool:
    head = lines[span[0]][: span[1]] if span[0] < len(lines) else ""
    return bool(re.search(r"\bnew\s+(?:[\w$]+\s*\.\s*)*$", head))


def _constructors_by_class(defs_by_symbol: dict[str, DefKey], ctor_names: frozenset[str]) -> dict[str, list[DefKey]]:
    """TypeScript `new X(` and Java `new X<T>() {}` reference the class `X#`; map it to
    every constructor def of X, in symbol order (#4124: a dict of one kept only the last
    overload, so every class reference went to it)."""
    out: dict[str, list[DefKey]] = collections.defaultdict(list)
    for sym, key in sorted(defs_by_symbol.items()):
        if sym.startswith(("local ",)) or "\0" in sym:
            continue
        desc = _descriptors(sym)
        if desc and desc[-1][0] in ctor_names:
            out[sym[: sym.rfind("#") + 1]].append(key)
    return dict(out)


def _pick_constructor(
    ctors: list[DefKey], arity: dict[DefKey, int | None], lines: list[str], span: tuple[int, int, int, int]
) -> DefKey | None:
    """#4124: the one constructor a class reference calls. With overloads, the one whose
    parameter count is the call's argument count; None when that does not single one out
    (varargs, two of one arity): the reference is then neither an edge nor external."""
    if len(ctors) == 1:
        return ctors[0]
    n = _arg_count(lines, span[2], span[3])
    hits = [k for k in ctors if n is not None and arity.get(k) == n]
    return hits[0] if len(hits) == 1 else None


_ARG_SCAN_LINES = 30


def _arg_count(lines: list[str], line: int, col: int, declaration: bool = False) -> int | None:
    """The number of entries in the `(...)` list after (line, col), past an optional
    `<...>` type-argument list: a call's arguments, or, with `declaration`, a signature's
    parameters (whose `Map<K, V>` types hold commas). None when no list follows."""
    text = "\n".join([lines[line][col:] if line < len(lines) else "", *lines[line + 1 : line + _ARG_SCAN_LINES]])
    s = text.lstrip()
    if s.startswith("<"):
        depth = 0
        for k, ch in enumerate(s):
            depth += {"<": 1, ">": -1}.get(ch, 0)
            if depth == 0:
                s = s[k + 1 :].lstrip()
                break
        else:
            return None
    if not s.startswith("("):
        return None
    opens = "([{<" if declaration else "([{"
    closes = {"(": ")", "[": "]", "{": "}", "<": ">"}
    stack: list[str] = []
    commas, empty, quote = 0, True, ""
    for k in range(1, len(s)):
        ch = s[k]
        if quote:
            if ch == quote and s[k - 1] != "\\":
                quote = ""
            continue
        if ch in "\"'":
            quote, empty = ch, False
        elif ch in opens:
            stack.append(closes[ch])
        elif stack and ch == stack[-1]:
            stack.pop()
        elif ch == ")" and not stack:
            return 0 if empty else commas + 1
        elif ch == "," and not stack:
            commas += 1
        if not ch.isspace():
            empty = False
    return None


def _external_name(symbol: str, kind: int, lang: str) -> str | None:
    """The name an external callable is reported under, or None if it is not callable."""
    if kind and kind not in CALLABLE_KINDS | {ABSTRACT_KIND}:
        return None
    desc = _descriptors(symbol)
    if not desc or desc[-1][1] != "().":
        return None
    return _name(symbol, "", lang)


# ----------------------------------------------------------------------------- scip-java

# The pinned scip-java the java baseline was measured with, and its javac plugin. Both
# come from Maven Central (com.sourcegraph), fetched once into SCIP_JAVA_HOME.
SCIP_JAVA_VERSION = "0.12.3"
SCIP_JAVA_HOME = Path(
    os.environ.get("GITGALAXY_SCIP_JAVA_HOME", Path.home() / ".cache" / "gitgalaxy" / f"scip-java-{SCIP_JAVA_VERSION}")
)
# Maven Central rate-limits (HTTP 429) bursts of downloads; retry instead of failing.
MAVEN_FLAGS = (
    "-B",
    "-q",
    "-Daether.connector.http.retryHandler.count=10",
    "-Daether.connector.http.retryHandler.interval=3000",
    "-Daether.connector.http.retryHandler.serviceUnavailable=429,503",
)
_FETCH_POM = """<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>
<groupId>gitgalaxy</groupId><artifactId>scip-java-fetch</artifactId><version>1</version><dependencies>
<dependency><groupId>com.sourcegraph</groupId><artifactId>scip-java_2.13</artifactId><version>{v}</version></dependency>
</dependencies></project>
"""


def _run(cmd: list[str], cwd: Path, what: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        proc = run_decoded(cmd, cwd=cwd, env=maven_utf8_env())  # fixed tools
    except OSError as exc:
        raise SystemExit(f"scip_callgraph: {what}: {exc}") from exc
    if check and proc.returncode != 0:
        raise SystemExit(f"scip_callgraph: {what} failed ({proc.returncode}):\n{(proc.stdout + proc.stderr)[-3000:]}")
    return proc


def scip_java_tools() -> tuple[Path, Path]:
    """(the scip-java classpath directory, the semanticdb-javac plugin jar), fetched with
    Maven on first use."""
    lib, plugin_dir, done = SCIP_JAVA_HOME / "lib", SCIP_JAVA_HOME / "plugin", SCIP_JAVA_HOME / ".complete"
    if not done.is_file():
        SCIP_JAVA_HOME.mkdir(parents=True, exist_ok=True)
        (SCIP_JAVA_HOME / "pom.xml").write_text(_FETCH_POM.format(v=SCIP_JAVA_VERSION))
        mvn = mvn_executable()
        _run(
            [mvn, *MAVEN_FLAGS, "dependency:copy-dependencies", f"-DoutputDirectory={lib}"],
            SCIP_JAVA_HOME,
            "fetching scip-java",
        )
        _run(
            [
                mvn,
                *MAVEN_FLAGS,
                "dependency:copy",
                f"-Dartifact=com.sourcegraph:semanticdb-javac:{SCIP_JAVA_VERSION}",
                f"-DoutputDirectory={plugin_dir}",
            ],
            SCIP_JAVA_HOME,
            "fetching semanticdb-javac",
        )
        done.write_text(SCIP_JAVA_VERSION)
    return lib, plugin_dir / f"semanticdb-javac-{SCIP_JAVA_VERSION}.jar"


def scip_java_version() -> str | None:
    """The pinned version when java and Maven are on PATH (the jars are fetched on first
    build); None otherwise, so a machine without a JDK skips the java reference."""
    return SCIP_JAVA_VERSION if shutil.which("java") and shutil.which("javac") and shutil.which("mvn") else None


def scip_java_contract(repo: Path) -> dict[str, Any]:
    """scip-java's call graph of a Maven repo.

    Not `scip-java index`: that re-runs the whole Maven build with a forked javac, which
    fails on builds that turn warnings into errors (gson's -Werror) whenever the JVM prints
    anything. Instead:
      1. one reactor `mvn -fae compile dependency:build-classpath` at the root: every
         module's generated sources and compile classpath, with sibling modules resolved to
         their compiled classes (a module that depends on a sibling's unreleased snapshot
         resolves only this way);
      2. per module with main sources, javac with the semanticdb plugin on that classpath;
      3. `scip-java index-semanticdb` over all of it.
    A module whose classpath or compile fails is left out and listed under "skipped". The
    build runs on a copy, so the corpus checkout stays clean. Needs network the first time
    (Maven Central) and a JDK 17+."""
    lib, plugin = scip_java_tools()
    mvn = mvn_executable()
    javac = shutil.which("javac") or "javac"
    with tempfile.TemporaryDirectory(prefix="scip-java-") as tmp:
        tmpdir = Path(tmp)
        work = tmpdir / "src"
        shutil.copytree(repo, work, ignore=shutil.ignore_patterns(".git", "target"))
        if not (work / "pom.xml").is_file():
            raise SystemExit(f"scip_callgraph: {repo} has no root pom.xml (only Maven builds are supported)")
        cp_name = "gitgalaxy-scip-classpath.txt"
        _run(
            [mvn, *MAVEN_FLAGS, "-fae", "compile", "dependency:build-classpath", f"-Dmdep.outputFile={cp_name}"],
            work,
            "resolving the Maven modules",
            check=False,  # -fae: a module that fails is skipped below; the others are indexed
        )
        sdb = tmpdir / "semanticdb"
        indexed, skipped = [], []
        modules = sorted(p.parent for p in work.rglob("pom.xml") if (p.parent / "src" / "main" / "java").is_dir())
        for i, mod in enumerate(modules):
            rel = mod.relative_to(work).as_posix() or "."
            cp_file = mod / cp_name
            if not cp_file.is_file():
                skipped.append(f"{rel} (classpath did not resolve)")
                continue
            main = [mod / "src" / "main" / "java"]
            generated = mod / "target" / "generated-sources"
            main += [g for g in sorted(generated.iterdir()) if g.is_dir()] if generated.is_dir() else []
            test = [mod / "src" / "test" / "java"]
            classpath = [str(plugin), *(c for c in cp_file.read_text().strip().split(os.pathsep) if c)]
            # main and test code together (the engine scans both; the classpath is test scope),
            # falling back to main alone when the tests do not compile here
            for label, roots in (("main+test", main + test), ("main", main)):
                sources = sorted(
                    p for r in roots if r.is_dir() for p in r.rglob("*.java") if p.name != "module-info.java"
                )
                if not sources:
                    break
                argfile = tmpdir / f"sources{i}.txt"
                argfile.write_text("\n".join('"' + str(p).replace("\\", "/") + '"' for p in sources))
                out = tmpdir / "classes" / str(i)
                shutil.rmtree(out, ignore_errors=True)
                proc = _run(
                    [
                        javac,
                        "-d",
                        str(out),
                        "-encoding",
                        "UTF-8",
                        "-nowarn",
                        "-cp",
                        os.pathsep.join(classpath),
                        f"-Xplugin:semanticdb -sourceroot:{work} -targetroot:{sdb}",
                        f"@{argfile}",
                    ],
                    mod,
                    f"javac {rel}",
                    check=False,
                )
                if proc.returncode == 0:
                    indexed.append(f"{rel} ({label})")
                    break
            else:
                skipped.append(f"{rel} (javac failed)")
        if not indexed:
            raise SystemExit(f"scip_callgraph: no Maven module of {repo} compiled; skipped: {skipped}")
        index = tmpdir / "index.scip"
        _run(
            [
                shutil.which("java") or "java",
                "-cp",
                str(lib / "*"),
                "com.sourcegraph.scip_java.ScipJava",
                "index-semanticdb",
                "--output",
                str(index),
                str(sdb),
            ],
            work,
            "scip-java index-semanticdb",
        )
        contract = contract_from_index(index.read_bytes(), work, "java")
        contract["modules"], contract["skipped"] = indexed, skipped
        return contract


# ----------------------------------------------------------------------------- rust-analyzer

# The pinned toolchain whose rust-analyzer the rust baseline is measured with (`rust-analyzer
# --version` reports the toolchain's version). #3785.
RUST_ANALYZER_VERSION = "1.90.0"


def rust_analyzer_version() -> str | None:
    """The installed rust-analyzer's version when it and cargo are on PATH; None otherwise, so
    a machine without a Rust toolchain skips the rust reference."""
    exe = shutil.which("rust-analyzer")
    if not exe or not shutil.which("cargo"):
        return None
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, check=False).stdout.split()
    return out[1] if len(out) > 1 else None


def rust_analyzer_contract(repo: Path) -> dict[str, Any]:
    """rust-analyzer's call graph of a Cargo workspace: `rust-analyzer scip <repo>` (it runs
    `cargo metadata`, so dependencies are fetched on first use), read through the shared
    adapter. An `impl` method is named by its method (`impl#[`Type`]method().`), a trait method
    without a default body is not a def (#3757), and a macro-generated call (a derive) is
    invisible to the index: a deliberate limit, not a defect."""
    with tempfile.TemporaryDirectory(prefix="rust-analyzer-") as tmp:
        index = Path(tmp) / "index.scip"
        _run(
            [shutil.which("rust-analyzer") or "rust-analyzer", "scip", str(repo), "--output", str(index)],
            repo,
            "rust-analyzer scip",
        )
        return contract_from_index(index.read_bytes(), repo, "rust")


# ----------------------------------------------------------------------------- compare


def _pairs(contract: dict[str, Any]) -> collections.Counter[tuple[str, str, str, str]]:
    """Edges as (caller path, caller name, callee path, callee name): lines differ between
    references (declaration vs name line), names and paths do not."""
    return collections.Counter((a[0], a[1], b[0], b[1]) for a, b, *_ in contract["edges"])


# why an edge is on one side only, judged against the OTHER side's defs
BUCKETS = ("caller is not a def there", "callee is not a def there", "both are defs there, no edge")


def one_sided(a: dict[str, Any], b: dict[str, Any]) -> dict[str, list[tuple[str, str, str, str]]]:
    """The edges of `a` that `b` lacks, each in one BUCKETS entry, sorted. The caller is tested
    first: an edge whose two ends are both unknown to `b` counts under the caller."""
    defs = {(d[0], d[1]) for d in b["defs"]}
    out: dict[str, list[tuple[str, str, str, str]]] = {k: [] for k in BUCKETS}
    for cp, cn, dp, dn in sorted((_pairs(a) - _pairs(b)).elements()):
        bucket = 0 if (cp, cn) not in defs else 1 if (dp, dn) not in defs else 2
        out[BUCKETS[bucket]].append((cp, cn, dp, dn))
    return out


def compare(a: dict[str, Any], b: dict[str, Any], samples: int = 8) -> str:
    pa, pb = _pairs(a), _pairs(b)
    both = pa & pb
    na, nb = f"{a.get('tool')} {a.get('version')}", f"{b.get('tool')} {b.get('version')}"
    n_both = sum(both.values())
    only_a, only_b = one_sided(a, b), one_sided(b, a)
    out = [
        f"| | {na} | {nb} |",
        "|---|---|---|",
        f"| defs | {len(a['defs'])} | {len(b['defs'])} |",
        f"| edges | {sum(pa.values())} | {sum(pb.values())} |",
        f"| in both | {n_both} | {n_both} |",
        f"| only here | {sum((pa - pb).values())} | {sum((pb - pa).values())} |",
        *(
            f"| only here: {k.replace('there', 'on the other side')} | {len(only_a[k])} | {len(only_b[k])} |"
            for k in BUCKETS
        ),
        f"| agreement (both / this side's edges) | {100 * n_both / max(sum(pa.values()), 1):.1f}% | "
        f"{100 * n_both / max(sum(pb.values()), 1):.1f}% |",
    ]
    for label, only in ((f"only {na}", only_a), (f"only {nb}", only_b)):
        for bucket, edges in only.items():
            if edges and samples:
                out.append(f"\n{label}, {bucket} (first {samples} of {len(edges)}):")
                out += [f"- {cp}:{cn} -> {dp}:{dn}" for cp, cn, dp, dn in edges[:samples]]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("contract", help="print the contract JSON of a SCIP index")
    c.add_argument("index")
    c.add_argument("root")
    c.add_argument("--lang", required=True)
    m = sub.add_parser("compare", help="edge agreement of two contract JSON files")
    m.add_argument("a")
    m.add_argument("b")
    m.add_argument("--samples", type=int, default=8)
    db = sub.add_parser("compdb", help="print the compile_commands.json scip-clang reads")
    db.add_argument("root")
    db.add_argument("--lang", required=True, choices=sorted(_C_LANGS))
    a = ap.parse_args(argv)
    if a.cmd == "compdb":
        import scip_lang

        print(json.dumps(scip_lang.compile_commands(Path(a.root), a.lang), indent=1))
    elif a.cmd == "contract":
        print(json.dumps(contract_from_index(Path(a.index).read_bytes(), Path(a.root), a.lang)))
    else:
        print(compare(json.loads(Path(a.a).read_text()), json.loads(Path(a.b).read_text()), a.samples))
    return 0


if __name__ == "__main__":
    sys.exit(main())
