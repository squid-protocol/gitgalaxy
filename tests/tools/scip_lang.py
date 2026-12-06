"""
Per-language conventions of the SCIP call-graph adapter for C#, Kotlin and PHP (#8161, PR 5).

The LAWS language-admission survey (engine-tuning-study/lang-survey, scripts/survey.py) measured
these three languages against scip-dotnet, scip-java's Kotlin indexer and scip-php; this module is
that survey's adapter conventions, ported into the gate so its lanes score what the survey scored:

  * extents: scip-dotnet and scip-php write no `enclosing_range` and no symbol kinds, so a
    definition's extent is read from the source (as the gate does for rust-analyzer):
    `source_extent()` scans from the end of the declared name to the end of its body -- a `{...}`
    block, a C# `=> expr;` -- and gives a bodyless declaration none (it is not a def).
  * names follow the engine: a C# `.ctor` / `.cctor` is its class's name (as Java's `<init>`); a C#
    explicit interface implementation `System.Collections.IList.Add` is `IList.Add`; PHP keeps
    `__construct`; a Kotlin constructor is `constructor`.
  * a C# definition's line is its first attribute line (`[CLSCompliant(false)]`), the engine's start.
  * Kotlin (scip-java 0.13): each def's typed enclosing range starts at its KDoc and its range is the
    name token -- except a constructor's, which is the whole declaration. A def's line becomes the
    first line after the KDoc; a constructor is its `constructor` keyword, and one without the keyword
    (an implicit primary constructor, an object) or a synthesized member (a property accessor, a data
    class's componentN) is not a def. A reference is a call only when its source token is the
    callee's name -- not a property read through a getter, an operator or a delegate -- and it is a
    call without a `(` too (a trailing lambda, an infix call), except a `::f` reference or a KDoc
    `[f]` link.

C and C++ (scip-clang 0.4.3, the #10127 pilot; a one-off comparison with clang_callgraph.py, no gate
lane): no `enclosing_range`, no symbol kinds, so `c_extent()` reads a body from the source (a
prototype and `= default` / `delete` / `0` have none). Names follow clang_callgraph: bare, `Class::name`
for a method written outside its class, `name` for a body written `MACRO(name) {` and for a gtest
`TEST(suite, name)`. A reference to a constructor or to an operator is a call without a `(`
(`Foo x;`, `a == b`). `compile_commands()` writes the compilation database with that tool's flags.

Ruby (scip-ruby 0.5.1, the #10127 pilot; a one-off comparison with the engine's own graph, no reference and
no gate lane): `enclosing_range` is the whole `def ... end`, but it is also written for an `attr_accessor`
line, a `let`, and a spec block (`<it '...'>`), none of which is a method body, so `normalize()` keeps
an extent only when its source starts with `def`. A method symbol is `Mod#Class#name().` and a singleton
method `Mod#`<Class:Class>`#name().`: both are the bare `name`, as the engine names them. A reference to a
method symbol is a call with or without parentheses (`obj.name`, `name?`, `puts x`), except a symbol
literal (`:name`, `method(:name)`) and the `def` line itself.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import clang_callgraph as cc
import scip_callgraph as sc

from gitgalaxy.core.source_text import read_source

LANGS = frozenset({"csharp", "kotlin", "php"})
C_LANGS = frozenset({"c", "cpp"})  # not gate lanes: no M3 scope
RUBY = "ruby"  # not a gate lane either: no reference to gate against (#10127)
# each language's constructor names in its SCIP symbols (scip-java's Kotlin: `<init>`, as Java)
CONSTRUCTOR_NAMES = {"csharp": frozenset({".ctor", ".cctor"}), "php": frozenset({"__construct"})}


# ----------------------------------------------------------------------------- extents


def _skip_string(lines: list[str], ln: int, c: int, lang: str) -> tuple[int, int]:
    """(ln, c) at an opening quote or string prefix: the position just past the literal."""
    t = lines[ln]
    if lang == "kotlin" and t.startswith('"""', c):
        c += 3
        while ln < len(lines):
            k = lines[ln].find('"""', c)
            if k >= 0:
                k += 3
                while k < len(lines[ln]) and lines[ln][k] == '"':
                    k += 1
                return ln, k
            ln, c = ln + 1, 0
        return ln, 0
    if lang == "csharp" and (t.startswith('@"', c) or t.startswith('$@"', c) or t.startswith('@$"', c)):
        c = t.index('"', c) + 1  # a verbatim string: `""` is a quote, and it may span lines
        while ln < len(lines):
            s = lines[ln]
            while c < len(s):
                if s[c] == '"':
                    if s[c + 1 : c + 2] == '"':
                        c += 2
                        continue
                    return ln, c + 1
                c += 1
            ln, c = ln + 1, 0
        return ln, 0
    if lang == "php" and t.startswith("<<<", c):
        m = re.match(r"<<<\s*['\"]?(\w+)", t[c:])
        if m:  # a heredoc / nowdoc ends at its identifier
            ident = m.group(1)
            ln += 1
            while ln < len(lines):
                if re.match(rf"\s*{ident}\b", lines[ln]):
                    return ln, lines[ln].index(ident) + len(ident)
                ln += 1
            return ln, 0
    if lang == "csharp" and t.startswith('$"', c):
        c += 1
    q = t[c]
    c += 1
    multiline = lang == "php"  # PHP '..' and ".." may span lines
    template = 0  # Kotlin "${ ... }" nesting
    while ln < len(lines):
        s = lines[ln]
        while c < len(s):
            ch = s[c]
            if ch == "\\":
                c += 2
                continue
            if lang == "kotlin" and q == '"' and s.startswith("${", c):
                template += 1
                c += 2
                continue
            if template and ch == "{":
                template += 1
            elif template and ch == "}":
                template -= 1
            elif ch == q and not template:
                return ln, c + 1
            c += 1
        if not multiline:
            return ln, len(s)
        ln, c = ln + 1, 0
    return ln, 0


def _indent(s: str) -> int:
    return len(s) - len(s.lstrip())


def _next_code_line(lines: list[str], ln: int) -> int:
    k = ln + 1
    while k < len(lines) and (not lines[k].strip() or lines[k].strip().startswith(("//", "*", "/*", "@"))):
        k += 1
    return k


def _starts_string(s: str, c: int, lang: str) -> bool:
    ch = s[c]
    return (
        ch in "\"'"
        or (lang == "csharp" and ch in "@$" and re.match(r'[@$]{1,2}"', s[c:]) is not None)
        or (lang == "php" and s.startswith("<<<", c))
    )


def source_extent(lines: list[str], after: tuple[int, int], lang: str, def_line: int) -> list[int]:
    """[l0, c0, l1, c1] from the end of the declared name (`after`) to the end of its body; [] when
    the declaration has none (an abstract or interface member, a Kotlin `fun f(): T` with no body)."""
    ln, c = after
    depth = 0  # () and []
    braces = 0
    mode = "sig"  # sig | block | expr
    block_comment = 0
    base_indent = _indent(lines[def_line]) if def_line < len(lines) else 0
    while ln < len(lines):
        s = lines[ln]
        while c < len(s):
            ch, two = s[c], s[c : c + 2]
            if block_comment:
                if two == "*/":
                    block_comment -= 1
                    c += 2
                elif lang == "kotlin" and two == "/*":
                    block_comment += 1  # Kotlin block comments nest
                    c += 2
                else:
                    c += 1
                continue
            if two == "//" or (lang == "php" and ch == "#" and s[c + 1 : c + 2] != "["):
                break
            if two == "/*":
                block_comment = 1
                c += 2
                continue
            if _starts_string(s, c, lang):
                if ch == "'" and lang in ("csharp", "kotlin"):  # a char literal
                    m = re.match(r"'(\\u[0-9a-fA-F]{4}|\\.|[^\\'])'", s[c:])
                    c += m.end() if m else 1
                    continue
                l2, c2 = _skip_string(lines, ln, c, lang)
                if l2 != ln:
                    ln, c = l2, c2
                    s = lines[ln] if ln < len(lines) else ""
                else:
                    c = c2
                continue
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "{":
                if mode == "sig" and depth <= 0:
                    mode = "block"
                braces += 1
            elif ch == "}":
                braces -= 1
                if mode == "block" and braces == 0 and depth <= 0:
                    return [after[0], after[1], ln, c + 1]
                if braces < 0:  # left the enclosing scope: a bodyless member, or the expression ended
                    return [after[0], after[1], ln, c] if mode == "expr" else []
            elif ch == ";" and depth <= 0 and braces == 0:
                return [after[0], after[1], ln, c + 1] if mode == "expr" else []
            elif mode == "sig" and depth <= 0 and braces == 0:
                if lang == "csharp" and two == "=>":
                    mode = "expr"
                    c += 2
                    continue
                if lang == "kotlin" and ch == "=" and s[c + 1 : c + 2] not in ("=", ">") and s[c - 1 : c] not in "<>!=":
                    mode = "expr"
            c += 1
        if lang == "kotlin" and depth <= 0 and braces == 0 and mode in ("sig", "expr"):
            # Kotlin has no `;`: a signature or an expression body ends with its line unless it continues
            k = _next_code_line(lines, ln)
            nxt = lines[k].lstrip() if k < len(lines) else ""
            tail = s.split("//")[0].rstrip()
            if mode == "sig":
                cont = tail.endswith((",", ":", "=", "(", "<", "->")) or nxt.startswith(
                    ("{", "=", ":", "where", ".", "?.", "?:", ",", ")", ">")
                )
                if not cont:
                    return []
            elif not tail.endswith("=") and (k >= len(lines) or _indent(lines[k]) <= base_indent):
                return [after[0], after[1], ln, len(s)]
        ln, c = ln + 1, 0
    return []


# ----------------------------------------------------------------------------- C and C++

# a comment, a raw / plain string or char literal, a word, `::`, or one character
_C_TOKEN = re.compile(
    r"""(?P<line>//)|(?P<block>/\*)|(?P<raw>(?:u8|[uUL])?R"(?P<delim>[^ ()\\]*)\()"""
    r"""|(?P<str>(?:u8|[uUL])?(?:"(?:\\.|[^"\\])*"?|'(?:\\.|[^'\\])*'))"""
    r"""|(?P<word>(?:\d(?:'?\w)*)|\w+)|(?P<punct>::|\S)"""
)


def c_extent(lines: list[str], after: tuple[int, int]) -> list[int]:
    """[l0, c0, l1, c1] from the end of a function's name to the `}` that closes its body; [] for a
    declaration without one. Preprocessor lines are skipped, and every `#if` arm starts from the brace
    depth the `#if` was met at, so arms that each open the same block count it once. A `{` after a
    member's name or `>` in a constructor's initialiser list is that member's, not the body's."""
    ln, c = after
    paren = braces = 0
    init = closed = False  # in a ctor initialiser list; the parameter list has closed
    prev = ""  # the last significant token
    closing = ""  # the terminator of an open block comment or raw string
    saved: list[tuple[int, int]] = []
    directive = False  # on a preprocessor line continued by a backslash
    while ln < len(lines):
        s = lines[ln]
        if not closing and (directive or (c == 0 and s.lstrip().startswith("#"))):
            word = re.match(r"\s*#\s*(\w+)", s)
            if not directive and word:
                if word[1].startswith("if"):
                    saved.append((paren, braces))
                elif word[1].startswith("el") and saved:
                    paren, braces = saved[-1]
                elif word[1] == "endif" and saved:
                    saved.pop()
            directive = s.endswith("\\")
            ln, c = ln + 1, 0
            continue
        while c < len(s):
            if closing:
                k = s.find(closing, c)
                if k < 0:
                    break
                c, closing = k + len(closing), ""
                continue
            m = _C_TOKEN.search(s, c)
            if not m:
                break
            c = m.end()
            if m["line"]:
                break
            if m["block"]:
                closing = "*/"
                continue
            if m["raw"]:
                closing = f'){m["delim"]}"'
                continue
            tok = m.group(0)
            if tok in ("(", "["):
                paren += 1
            elif tok in (")", "]"):
                paren -= 1
                closed = closed or (tok == ")" and paren == 0)
            elif tok == "{":
                brace_init = init and (prev == ">" or prev.replace("_", "a").isalnum())
                if not braces and not brace_init and paren <= 0:
                    braces = 1
                    init = False
                else:
                    braces += 1
            elif tok == "}":
                braces -= 1
                if braces < 0:
                    return []  # left the enclosing scope
                if braces == 0 and not init and paren <= 0:
                    return [after[0], after[1], ln, c]
            elif tok == ";" and paren <= 0 and braces == 0:
                return []
            elif tok == ":" and closed and paren <= 0 and braces == 0:
                init = True
            prev = tok
        ln, c = ln + 1, 0
    return []


def c_name(lines: list[str], span: tuple[int, int, int, int], symbol: str) -> str | None:
    """clang_callgraph's name for the C / C++ definition at `span`, or None to keep the symbol's own."""
    desc = sc._descriptors(symbol)
    if not desc or span[0] >= len(lines):
        return None
    last, line = desc[-1][0], lines[span[0]]
    if last == "TestBody" and (test := cc.GTEST_MACRO.search(line)):
        return test[1]
    # `TEST_IMPL(kill) {`: the symbol is `run_test_kill`, its range the macro's name
    macro = cc.IMPL_MACRO.match(line)
    if macro and last.endswith(macro[1]) and not line[span[1] :].startswith(last):
        return macro[1]
    head = line[: span[1]].rstrip().removesuffix("~").rstrip()
    if len(desc) > 1 and desc[-2][1] == "#" and head.endswith("::"):  # written outside its class
        return f"{desc[-2][0].split('<')[0]}::{cc.engine_member_name(last, True)}"
    # a specialization is spelled with its arguments (`buffer<T>`), as libclang spells it (#9328)
    return cc.engine_member_name(last, True) if "<" in last or last.startswith("operator ") else None


def _gtest_member(lines: list[str], span: tuple[int, int, int, int], name: str) -> bool:
    """A gtest `TEST(...)` also declares the class's own members at the macro's token: only `TestBody` has
    the braces that follow."""
    token = lines[span[0]][span[1] :] if span[0] < len(lines) else ""
    return name != "TestBody" and cc.GTEST_MACRO.match(token) is not None


def _macro_wrapper(lines: list[str], span: tuple[int, int, int, int], name: str) -> bool:
    """`TEST_FS_IMPL(open) {` may also define a wrapper (`run_test_open_iouring`) wholly inside the macro;
    the braces that follow belong to the function named for the argument, not to the wrapper."""
    if span[0] >= len(lines) or lines[span[0]][span[1] :].startswith(name):
        return False
    macro = cc.IMPL_MACRO.match(lines[span[0]])
    return macro is not None and not name.endswith(macro[1])


def link_group(root: Path, caller: str, lines: list[str], callees: list[sc.DefKey]) -> list[sc.DefKey]:
    """The bodies a C call from `caller` can link to, by clang_callgraph's builds (#3784): a Windows-only
    source never links a `unix/` one; a source that names `_WIN32` is built both ways and may link either;
    any other source is built once and never links a Windows-only body."""
    if cc._is_windows_source(root, root / caller):
        found = [k for k in callees if cc._is_windows_source(root, root / k[0])]
        return found or [k for k in callees if "unix" not in k[0].split("/")[:-1]]
    if any(cc.PLATFORMS[cc.WINDOWS][1].search(line) for line in lines):
        return callees
    return [k for k in callees if not cc._is_windows_source(root, root / k[0])]


def _called_without_parens(lines: list[str], span: tuple[int, int, int, int], symbol: str) -> bool:
    """C++: a reference to a constructor (`Foo x;`, `Foo{}`) or to an operator (`a == b`) runs it."""
    desc = sc._descriptors(symbol)
    if len(desc) > 1 and desc[-2] == (desc[-1][0], "#"):
        return True
    if not desc or not re.match(r"operator\W", desc[-1][0]):
        return False
    head = lines[span[0]][: span[1]].rstrip() if span[0] < len(lines) else ""
    return not head.endswith(("::", "&", "operator"))


def compile_commands(root: Path, lang: str) -> list[dict[str, Any]]:
    """The compilation database scip-clang reads, with clang_callgraph's flags, so both tools parse the
    same program: a C file is listed once per platform build it parses there. The compiler is named by
    its absolute path: scip-clang asks it where the builtin and system headers are."""
    root = root.resolve()
    suffixes, headers = ({".c"}, {".h"}) if lang == "c" else (cc.CPP_SOURCES, cc.CPP_HEADERS)
    compiler = shutil.which("gcc" if lang == "c" else "g++")
    if not compiler:
        raise SystemExit("scip_lang: no host gcc / g++ for the compilation database")
    sources, include_dirs = [], set()
    for p in cc._walk(root, frozenset({".git"}) if lang == "c" else cc.SKIP_DIRS):
        if p.suffix in suffixes:
            sources.append(p)
        elif p.suffix in headers:
            dirs = (p.parent,) if lang == "c" else (p.parent, *p.parent.parents)
            include_dirs.update(str(d) for d in dirs if d == root or root in d.parents)
    if lang == "c":
        builtin = cc.builtin_include()
        flags = ["-x", "c", "-w", f"-I{root}", *(f"-I{d}" for d in sorted(include_dirs))]
        flags += [f"-idirafter{builtin}"] if builtin else []
    else:
        # clang_callgraph also names g++'s own header dirs; here the compiler supplies them
        flags = [*(a for a in cc.CPP_ARGS if a != "-ferror-limit=0"), f"-I{root}"]
        flags += [f"-idirafter{d}" for d in sorted(include_dirs)]
    out = []
    for src in sources:
        builds: list[list[str]] = [[]]
        if lang == "c":  # the base build, then one per other platform the file names a macro of (#3784)
            windows = cc._is_windows_source(root, src)
            text = src.read_bytes().decode("latin-1")
            builds = [] if windows else [[]]
            for group, (macros, trigger) in cc.PLATFORMS.items():
                if (windows and group == cc.WINDOWS) or (not windows and trigger.search(text)):
                    builds.append([*macros, *(["-D_MSC_VER=1800"] if windows else [])])
        for extra in builds:
            argv = [compiler, *flags, *extra, "-ferror-limit=0", "-c", str(src)]
            out.append({"directory": str(root), "file": str(src), "arguments": argv})
    return out


# ----------------------------------------------------------------------------- definitions and references

_COMMENT_LINE = re.compile(r"\s*(/\*|\*|//|$)")


def _kotlin_ref(lines: list[str], o: sc.Occurrence) -> None:
    """A Kotlin reference counts only as a NAMED call: its source token is the callee's name (a
    constructor's: its class, `constructor`, `this` or `super`). A property read (`x.name` ->
    `name.get()`), an operator (`a + b` -> `plus`) or a delegate is not one -- the engine's calls_out
    holds named calls -- so its symbol is cleared (neither an edge nor external)."""
    if o.symbol.startswith("local ") or not o.symbol:
        return
    desc = sc._descriptors(o.symbol)
    if not desc or desc[-1][1] != "().":
        return
    text = sc._text(lines, sc._span(o.range)).strip().strip("`")
    name = desc[-1][0]
    if name == "<init>":
        owner = [n for n, s in desc[:-1] if s == "#"]
        ok = bool(owner) and text in (owner[-1], "constructor", "this", "super")
    else:
        ok = text == name
    if not ok:
        o.symbol = ""


def _kotlin_def(lines: list[str], o: sc.Occurrence) -> None:
    """A scip-java 0.13 Kotlin def, brought to the engine's convention (see the module docstring). A
    non-def keeps its definition role with no extent, so a call to it is neither an edge nor external."""
    if o.symbol.startswith("local "):
        return
    desc = sc._descriptors(o.symbol)
    if not desc or desc[-1][1] != "()." or not o.enclosing:
        return
    span, enc = sc._span(o.range), sc._span(o.enclosing)
    name = desc[-1][0]
    if name != "<init>" and sc._text(lines, (span[0], span[1], span[0], span[1] + len(name))) != name:
        o.enclosing = []  # a synthesized member: a property accessor, a data class's componentN / copy
        return
    start = enc[0]
    while start < span[0] and _COMMENT_LINE.match(lines[start] if start < len(lines) else ""):
        start += 1
    if name == "<init>":
        for ln in range(span[0], min(enc[2], len(lines) - 1) + 1):
            if _COMMENT_LINE.match(lines[ln]):
                continue
            m = re.search(r"\bconstructor\b", lines[ln])
            if m:
                first = enc[0]
                while first < ln and _COMMENT_LINE.match(lines[first]):
                    first += 1
                o.range = [first, 0, ln, m.end()]
                return
            if "{" in lines[ln] or "=" in lines[ln]:
                break
        o.enclosing = []  # an implicit primary constructor, an object or companion: no code of its own
        return
    o.range = [min(start, span[0]), 0, span[2], span[3]]


_SPECIAL_MEMBER = re.compile(r"(?<![\w])(\w+)#`(~?)\1<[^`]*>`\(")


def c_symbols(docs: list[sc.Document], sources: dict[str, list[str]]) -> None:
    """Two spellings scip-clang gives one function, made one: a class template's constructor or destructor
    is defined as `` Box#`Box<T>`(h) `` and referenced as `Box#Box(h)`; `using ns::f;` defines a bodyless
    global `f(h)` that then takes the calls of `ns/f(h)` (the same signature hash)."""
    for d in docs:
        for o in d.occurrences:
            o.symbol = _SPECIAL_MEMBER.sub(lambda m: f"{m[1]}#`~{m[1]}`(" if m[2] else f"{m[1]}#{m[1]}(", o.symbol)
    known = {o.symbol for d in docs for o in d.occurrences if o.is_definition}
    alias: dict[str, str] = {}
    for d in docs:
        for o in d.occurrences:
            if not o.is_definition or not o.symbol.endswith(")."):
                continue
            tail = o.symbol.rsplit(" ", 1)[-1]
            line = sources[d.path][sc._span(o.range)[0]]
            using = re.match(r"\s*using\s+(?:::)?([\w:]+)::" + re.escape(tail.split("(")[0]) + r"\s*;", line)
            if not using or "/" in tail or "#" in tail:
                continue
            scope = using[1].split("::")
            found = [
                k for k in known if k.endswith("/" + tail) and set(scope) <= set(k.rsplit(" ", 1)[-1].split("/")[:-1])
            ]
            if len(found) == 1:
                alias[o.symbol] = found[0]
    for d in docs:
        for o in d.occurrences:
            if o.symbol in alias:
                o.symbol, o.roles = alias[o.symbol], 0


def normalize(docs: list[sc.Document], sources: dict[str, list[str]], lang: str) -> None:
    """Bring `lang`'s definitions and references to the engine's conventions, in place."""
    if lang in C_LANGS:
        c_symbols(docs, sources)
    for d in docs:
        if lang == RUBY:
            _ruby_extents(sources[d.path], d)
            continue
        lines = sources[d.path]
        for o in d.occurrences:
            if lang == "kotlin":
                (_kotlin_def if o.is_definition else _kotlin_ref)(lines, o)
                continue
            if not o.is_definition or o.enclosing:
                continue
            span = sc._span(o.range)
            if lang in C_LANGS:
                desc = sc._descriptors(o.symbol)
                if (
                    desc
                    and desc[-1][1] == "()."
                    and not _gtest_member(lines, span, desc[-1][0])
                    and not _macro_wrapper(lines, span, desc[-1][0])
                ):
                    o.enclosing = c_extent(lines, (span[2], span[3]))
                continue
            o.enclosing = source_extent(lines, (span[2], span[3]), lang, span[0])
            if lang == "csharp" and o.enclosing:
                start = span[0]  # the engine's start_line is the first attribute line above the name
                while (
                    start > 0 and lines[start - 1].strip().startswith("[") and lines[start - 1].rstrip().endswith("]")
                ):
                    start -= 1
                if start != span[0]:
                    o.range = [start, 0, span[2], span[3]]


_RUBY_DEF = re.compile(r"def\b")


def _ruby_extents(lines: list[str], d: sc.Document) -> None:
    """Keep a method definition's `enclosing_range` only when it is a `def ... end`: scip-ruby gives an
    `attr_accessor` line, a `let` and a spec block one too, and no code of a method runs there."""
    for o in d.occurrences:
        if not o.is_definition or not o.enclosing:
            continue
        span = sc._span(o.enclosing)
        text = lines[span[0]][span[1] :] if span[0] < len(lines) else ""
        if not _RUBY_DEF.match(text):
            o.enclosing = []


def _ruby_is_call(lines: list[str], span: tuple[int, int, int, int], symbol: str) -> bool:
    """A reference to a Ruby method symbol runs it, with or without an argument list; a symbol literal
    (`:name`, `method(:name)`) and the name on its own `def` line do not."""
    desc = sc._descriptors(symbol)
    if not desc or desc[-1][1] != "()." or span[0] >= len(lines):
        return False
    head = lines[span[0]][: span[1]]
    return not head.endswith(":") and not re.search(r"\bdef\s+(?:self\.)?$", head)


def name(symbol: str, lang: str) -> str | None:
    """The engine's name for a global callable symbol of `lang`, or None to take the shared rule."""
    desc = sc._descriptors(symbol)
    if not desc:
        return None
    last, suffix = desc[-1]
    if lang == "php" and (last, suffix) == ("__construct", "()."):
        return "__construct"  # the engine keeps PHP's constructor name
    if lang == "csharp" and suffix == "()." and last in CONSTRUCTOR_NAMES["csharp"]:
        owner = [n for n, s in desc[:-1] if s == "#"]
        return owner[-1] if owner else None
    if lang == "csharp" and "." in last and suffix in ("().", "."):
        # an explicit interface implementation `System.Collections.IList.Add` -> `IList.Add`
        return ".".join(re.sub(r"<[^<>]*(<[^<>]*>[^<>]*)*>", "", last).split(".")[-2:])
    return None


def passed_in_macro(lines: list[str], span: tuple[int, int, int, int], symbol: str) -> bool:
    """scip-clang places a reference written in a macro's argument at the macro's name, where the `(` that
    follows is the macro's. A function only named in the arguments (`CHECK(start(h, on_close))`'s
    `on_close`) is passed, not called. A name the arguments do not hold comes from the macro's own body."""
    desc = sc._descriptors(symbol)
    if not desc or span[0] >= len(lines) or (len(desc) > 1 and desc[-2][0] == desc[-1][0]):
        return False
    name, token = desc[-1][0].split("<")[0], sc._text(lines, span)
    rest = "\n".join([lines[span[2]][span[3] :], *lines[span[2] + 1 : span[2] + 40]]).lstrip()
    if token == name or not re.fullmatch(r"\w+", token) or not rest.startswith("("):
        return False
    depth = 0
    for end, ch in enumerate(rest):
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth == 0:
            break
    args, word = rest[: end + 1], rf"(?<!\w){re.escape(name)}(?!\w)"
    return bool(re.search(word, args)) and not re.search(word + r"\s*(<[^()]*>)?\s*[({]", args)


def is_call(lines: list[str], span: tuple[int, int, int, int], lang: str, symbol: str = "") -> bool:
    """Kotlin: a call needs no `(` (a trailing lambda, an infix call); a `::f` reference and a KDoc
    `[f]` link are not calls. C++: a constructor or operator needs none. Ruby: any method reference. Others: the shared rule only."""
    if lang == "cpp":
        return _called_without_parens(lines, span, symbol)
    if lang == RUBY:
        return _ruby_is_call(lines, span, symbol)
    if lang != "kotlin":
        return False
    head = lines[span[0]][: span[1]] if span[0] < len(lines) else ""
    tail = lines[span[2]][span[3] :] if span[2] < len(lines) else ""
    return not head.rstrip().endswith("::") and not (head.endswith("[") and tail.startswith("]"))


# ----------------------------------------------------------------------------- scope (LAWS M3)

EXTENSIONS = {"csharp": (".cs",), "kotlin": (".kt", ".kts"), "php": (".php",)}
_TEST_DIRS = {"test", "tests", "testing", "__tests__", "spec", "testdata", "fixtures"}
_EXAMPLE_DIRS = {"examples", "example", "samples", "benchmarks", "bench", "docs", "doc"}
_VENDOR_DIRS = {"vendor", "third_party", "node_modules"}
_GENERATED = re.compile(r"(?i)(code generated|autogenerated|auto-generated|do not edit)")


def m3_excluded(path: str, head: str) -> bool:
    """LAWS M3's out-of-scope code, as the admission survey read it for these languages: a test,
    example, doc, bench or vendored directory; a test project or source set (`Newtonsoft.Json.Tests`,
    `.FuzzTests`, `.TestConsole`, `jvmTest`, `test-processor`, `src/test`); a file named `*Test`,
    `*Tests` or `*TestCase`; or a file whose first five lines (`head`) say it is generated."""
    parts = path.split("/")
    for comp in parts[:-1]:
        low = comp.lower()
        if low in _TEST_DIRS or low in _EXAMPLE_DIRS or low in _VENDOR_DIRS:
            return True
        if (
            re.search(r"(?i)(^|[.\-_])tests?($|[.\-_])", comp)
            or re.search(r"(Test|Tests)$", comp)
            or "TestConsole" in comp
        ):
            return True
    if "src/test" in path:
        return True
    if re.search(r"(Test|Tests|TestCase)$", parts[-1].rsplit(".", 1)[0]):
        return True
    return bool(_GENERATED.search(head))


def scope(contract: dict[str, Any], lang: str, head_of: Any) -> dict[str, Any]:
    """`contract` without M3's out-of-scope code (`head_of(path)` -> the file's first five lines), with
    `indexed`: the files the reference has a def in, in scope. An engine function anywhere else (a
    non-JVM Kotlin source set the reference never compiled) cannot be judged, so the gate scores it
    as out of scope too."""
    cache: dict[str, bool] = {}

    def out(path: str) -> bool:
        if path not in cache:
            cache[path] = m3_excluded(path, head_of(path))
        return cache[path]

    exts = EXTENSIONS[lang]
    defs = [d for d in contract["defs"] if not out(d[0]) and d[0].endswith(exts)]
    return {
        **contract,
        "defs": defs,
        "edges": [e for e in contract["edges"] if not out(e[0][0]) and not out(e[1][0])],
        "external": [x for x in contract["external"] if not out(x[0][0])],
        "indexed": sorted({d[0] for d in defs}),
    }


# ----------------------------------------------------------------------------- builds
#
# Each reference is pinned as the survey ran it (lang-survey/report.md, "Results"). A corpus entry's
# `callgraph_build` (tests/import_graph_corpus.json) holds what is particular to its repo: the C# project
# and MSBuild environment, the Gradle arguments. Every build runs on a copy of the corpus checkout, so it
# stays clean (callgraph_refs.content_id), and the contract is scoped to M3 before it is cached.

SCIP_DOTNET_VERSION = "0.2.16"  # NuGet `scip-dotnet`
DOTNET_SDK_VERSION = "10.0.403"
# scip-java 0.13.x is not on Maven Central: the GitHub release binary (it reports 0.0.0-SNAPSHOT, so it is
# identified by its sha256), with its bundled scip-kotlinc plugin; run under a JDK 21
SCIP_JAVA_KOTLIN_VERSION = "0.13.2"
SCIP_JAVA_KOTLIN_SHA256 = "5248136592d19ea2c468f64ebd18587d32de7c961536ff19346f8a025af1d13c"
SCIP_JAVA_KOTLIN_URL = (
    "https://github.com/scip-code/scip-java/releases/download/"
    f"v{SCIP_JAVA_KOTLIN_VERSION}/scip-java-v{SCIP_JAVA_KOTLIN_VERSION}"
)
SCIP_JAVA_KOTLIN_HOME = Path.home() / ".cache" / "gitgalaxy" / f"scip-java-{SCIP_JAVA_KOTLIN_VERSION}-bin"
# scip-php's only release (2023-04; main @71a5b11 resolves more phpdoc-typed receivers: a sensitivity run only)
SCIP_PHP_VERSION = "0.0.2"
PHP_VERSION = "8.4"
SCIP_PHP_HOME = Path(
    os.environ.get("GITGALAXY_SCIP_PHP_HOME", Path.home() / ".cache" / "gitgalaxy" / f"scip-php-{SCIP_PHP_VERSION}")
)
_BUILD_TIMEOUT = 3600


def _run(cmd: list[str], cwd: Path, what: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(  # noqa: S603 -- fixed tools on a corpus copy
            cmd, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True, timeout=_BUILD_TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"scip_lang: {what}: {exc}") from exc
    if proc.returncode != 0:
        raise SystemExit(f"scip_lang: {what} failed ({proc.returncode}):\n{(proc.stdout + proc.stderr)[-3000:]}")
    return proc


def _head(root: Path, path: str) -> str:
    try:
        return "\n".join(read_source(root / path).text.splitlines()[:5])
    except OSError:
        return ""


def _scoped(index: Path, work: Path, lang: str) -> dict[str, Any]:
    if not index.is_file():  # scip-java exits 0 when a build command it was given compiled nothing
        raise SystemExit(f"scip_lang: the {lang} indexer wrote no index ({index.name})")
    contract = sc.contract_from_index(index.read_bytes(), work, lang)
    return scope(contract, lang, lambda p: _head(work, p))


def _copy(repo: Path, dst: Path, keep_git: bool = False) -> Path:
    shutil.copytree(repo, dst, ignore=None if keep_git else shutil.ignore_patterns(".git"), symlinks=True)
    return dst


def _version_out(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False).stdout.strip()  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return ""


def scip_dotnet_version() -> str | None:
    """The pinned scip-dotnet when it and a `dotnet` are on PATH (`--version` prints `0.2.16+<sha>`)."""
    exe = shutil.which("scip-dotnet")
    if not exe or not shutil.which("dotnet"):
        return None
    return _version_out([exe, "--version"]).split("+")[0] or None


def scip_dotnet_contract(repo: Path, build: dict[str, Any] | None = None) -> dict[str, Any]:
    """scip-dotnet's call graph of one project (`build["project"]`, else every solution scip-dotnet finds),
    restored and compiled under `build["env"]` (Newtonsoft.Json: `LibraryFrameworks=net10.0`, the one target
    framework indexed; code under `#if` for the others is invisible to it)."""
    build = build or {}
    with tempfile.TemporaryDirectory(prefix="scip-dotnet-") as tmp:
        work = _copy(repo, Path(tmp) / "src")
        index = Path(tmp) / "index.scip"
        _run(
            [shutil.which("scip-dotnet") or "scip-dotnet", "index", *build.get("projects", ()), "--output", str(index)],
            work,
            "scip-dotnet index",
            {str(k): str(v) for k, v in (build.get("env") or {}).items()},
        )
        return _scoped(index, work, "csharp")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_SHA_CACHE: dict[tuple[str, float], str] = {}


def _is_pinned_scip_java(exe: str | None) -> bool:
    if not exe or not os.path.isfile(exe):
        return False
    key = (exe, os.path.getmtime(exe))
    if key not in _SHA_CACHE:
        _SHA_CACHE[key] = _sha256(exe)
    return _SHA_CACHE[key] == SCIP_JAVA_KOTLIN_SHA256


def _scip_java_bin() -> str | None:
    """The pinned release's binary: GITGALAXY_SCIP_JAVA_BIN, a `scip-java` on PATH, or the fetched copy."""
    for exe in (
        os.environ.get("GITGALAXY_SCIP_JAVA_BIN"),
        shutil.which("scip-java"),
        str(SCIP_JAVA_KOTLIN_HOME / "scip-java"),
    ):
        if _is_pinned_scip_java(exe):
            return exe
    return None


def scip_kotlin_tools() -> str:
    """The pinned scip-java binary, fetched from its GitHub release on first use and checked by sha256."""
    exe = _scip_java_bin()
    if exe:
        return exe
    import urllib.request

    SCIP_JAVA_KOTLIN_HOME.mkdir(parents=True, exist_ok=True)
    part = SCIP_JAVA_KOTLIN_HOME / "scip-java.part"
    try:
        with urllib.request.urlopen(SCIP_JAVA_KOTLIN_URL, timeout=300) as resp, open(part, "wb") as fh:  # noqa: S310
            shutil.copyfileobj(resp, fh)
    except OSError as exc:
        raise SystemExit(f"scip_lang: could not fetch {SCIP_JAVA_KOTLIN_URL}: {exc}") from exc
    if _sha256(str(part)) != SCIP_JAVA_KOTLIN_SHA256:
        part.unlink()
        raise SystemExit(f"scip_lang: {SCIP_JAVA_KOTLIN_URL} does not have the pinned sha256")
    part.chmod(0o755)
    part.replace(SCIP_JAVA_KOTLIN_HOME / "scip-java")
    return str(SCIP_JAVA_KOTLIN_HOME / "scip-java")


def scip_kotlin_version() -> str | None:
    """The pinned scip-java release when a `java` is on PATH (the sha256-checked binary is fetched on first build)."""
    return SCIP_JAVA_KOTLIN_VERSION if shutil.which("java") else None


def scip_kotlin_contract(repo: Path, build: dict[str, Any] | None = None) -> dict[str, Any]:
    """scip-java's (scip-kotlinc's) call graph of a Gradle repo: `scip-java index --build-tool=gradle` with
    `build["gradle_args"]` as its build command (kotlinpoet: no daemon, 3 GB heaps, and the tasks scip-java
    runs by default -- a build command replaces them). Only JVM source sets compile, so a Kotlin
    Multiplatform repo's other source sets are out of scope (scope's `indexed`). Needs network the first
    time (Gradle and the repo's dependencies)."""
    build = build or {}
    with tempfile.TemporaryDirectory(prefix="scip-kotlin-") as tmp:
        work = _copy(repo, Path(tmp) / "src")
        index = Path(tmp) / "index.scip"
        _run(
            [
                scip_kotlin_tools(),
                "index",
                "--build-tool=gradle",
                f"--output={index}",
                "--",
                *build.get("gradle_args", ()),
            ],
            work,
            "scip-java index (gradle)",
        )
        return _scoped(index, work, "kotlin")


def _composer() -> list[str] | None:
    exe = shutil.which("composer")
    if exe:
        return [exe]
    phar = os.environ.get("GITGALAXY_COMPOSER_PHAR")
    php = shutil.which("php")
    return [php, phar] if phar and php and os.path.isfile(phar) else None


def scip_php_tools() -> Path:
    """scip-php's entry point, fetched with composer into SCIP_PHP_HOME on first use."""
    entry, done = SCIP_PHP_HOME / "bin" / "scip-php", SCIP_PHP_HOME / ".complete"
    if not done.is_file():
        composer = _composer()
        if composer is None:
            raise SystemExit("scip_lang: composer is required to fetch scip-php")
        shutil.rmtree(SCIP_PHP_HOME, ignore_errors=True)
        SCIP_PHP_HOME.parent.mkdir(parents=True, exist_ok=True)
        _run(
            [*composer, "create-project", "--no-dev", "--no-interaction", "--no-progress",
             f"davidrjenni/scip-php:{SCIP_PHP_VERSION}", str(SCIP_PHP_HOME)],
            SCIP_PHP_HOME.parent,
            "fetching scip-php",
        )  # fmt: skip
        done.write_text(SCIP_PHP_VERSION)
    return entry


def scip_php_version() -> str | None:
    """The pinned scip-php when php and composer are on PATH (it is fetched on first build), or the version
    a GITGALAXY_SCIP_PHP_HOME install records."""
    if not shutil.which("php"):
        return None
    done = SCIP_PHP_HOME / ".complete"
    if done.is_file():
        return done.read_text().strip() or None
    return SCIP_PHP_VERSION if _composer() else None


def scip_php_contract(repo: Path, build: dict[str, Any] | None = None) -> dict[str, Any]:
    """scip-php's call graph of a Composer repo: `composer install --no-scripts --no-plugins` (scip-php reads
    the autoloader), then scip-php in the repo's root, which also wants its `.git` and `tests/`."""
    build = build or {}
    entry = scip_php_tools()
    composer = _composer()
    if composer is None:
        raise SystemExit("scip_lang: composer is required for the php reference")
    php = shutil.which("php") or "php"
    with tempfile.TemporaryDirectory(prefix="scip-php-") as tmp:
        work = _copy(repo, Path(tmp) / "src", keep_git=True)
        _run(
            [*composer, "install", "--no-scripts", "--no-plugins", "--no-interaction", "--no-progress"],
            work,
            "composer install",
        )
        _run([php, str(entry), f"--memory-limit={build.get('memory_limit', '8G')}"], work, "scip-php")
        return _scoped(work / "index.scip", work, "php")
