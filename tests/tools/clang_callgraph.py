"""
The C and C++ call-graph reference (#3784, epic #3772): libclang's resolved call
graph as the callgraph_refs.py contract.

    python tests/tools/clang_callgraph.py <repo> [c|cpp]   # the contract JSON on stdout

Each .c file of the repo is parsed as one translation unit (`clang.cindex`, the
pip `libclang` wheel, pinned in callgraph_refs). No compilation database: every
directory holding a header is an -I path, which is all a call graph needs, and
the bundled libclang recovers from the headers it cannot find.

* A def is a function definition with a body, in a .c file or a header; a
  prototype is not one (#3757). A def's line is where its declaration starts.
* A call is a CALL_EXPR whose callee is a named function. A static callee is
  that translation unit's own definition; any other callee is linked by symbol
  name to every external-linkage def of the repo (the link group across
  translation units). A callee with no def in the repo (libc, a system header)
  is `external`. A call through a function pointer names no function and is
  skipped. A macro that expands to a call is a call here, as the compiler sees it.
* A def written as a one-argument macro (`TEST_IMPL(kill) {`, which declares `run_test_kill`) is named
  by the macro's argument, as the engine names it.
* Windows-only sources (a `win` directory, a `*-win.c` / `*_win.c` file, `sockcompat.c`) are a second
  link group, parsed with `-D_WIN32` (#3784): their names collide with the Unix ones, so a Windows caller
  links to the Windows definitions of a name, falling back to the shared ones (not under `unix/`), and a
  Unix caller never links to a Windows definition. A Win32 API call with no declaration (no <windows.h> on the host) is `external`. Where per-platform files in one group define the same external name, an
  edge goes to each definition.
* Any other file naming a platform macro (`_WIN32`, `__APPLE__`, `_AIX`, `__sun`, `__FreeBSD__`, `__QNX__`, `__MVS__`) is parsed once more with it
  defined (PLATFORMS). A def only that parse saw belongs to the platform's group; its callers link the group's
  definitions, then the shared ones. One function written as several `#if` variants in a file is one unit, as
  the engine sees it: an edge to one variant is an edge to all.

* A function defined in a header (typically `static inline`) is walked once per translation unit that includes it
  and its calls are the union: a macro it calls through (`M_ARRAY_MALLOC`) expands differently per includer. The
  compiler's builtin headers (`stddef.h`, `stdarg.h`) are on the path (BUILTIN_INCLUDE): the pip wheel carries none,
  so `size_t` was unknown, the callee's declaration was invalid and the call named no function (#6770).

C++ (`cpp`) differs in four ways:
* Sources are .cc/.cpp/.cxx, parsed as C++; definitions are found in namespaces and
  classes (methods, constructors, destructors, conversion operators, templates).
* A def is named as the engine names it: bare, except that a definition written outside
  its class (`int Foo::bar() {...}`) is `Foo::bar`.
* A call is linked to the exact overload by USR, not by name: the callee's declaration
  and its definition (a header prototype, a .cc body) share one USR. A function or
  method template is its pattern, whatever the instantiation. A callee with no def in
  the repo (std, libc) is `external`, under its bare and its qualified name.
* Internal linkage is `static` or an anonymous namespace: that callee is the
  translation unit's own definition.

A header function's calls are the union over every parse in C++ too (#9328). In a C++20 module unit libclang gives
a declaration `export`ed inside a namespace a USR without that namespace, so a call walked there matches no
definition and reads as `external`; walking only the first includer let that one parse decide for the whole repo.

Every edge also has a KIND, from its call sites' cursors (#8161; report-only, the
gate's per-kind recall): `named` (the source text names the callee), `ctor`,
`dtor`, `conversion` (the callee is a constructor, destructor or conversion
function), `operator` (an overloaded operator, written `a + b`), or `macro` (a call
inside a macro expansion whose invocation text does not name the callee:
`CALL_F(1)` expanding to `f(1)`; `CHECK(f(2))` names `f` and stays `named`). An
edge reached by several sites takes the best of their kinds (CALL_KINDS order).
The contract lists the edges that are not `named` in an optional `edge_kinds`
field ([caller, callee, kind]); `edges` is unchanged.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

SKIP_DIRS = frozenset({".git", "win"})  # C++ mode; the C walk keeps `win` as its own link group
WIN_STEM = re.compile(r"(?:^|[-_])win(?:32)?$")
WIN_FILES = frozenset({"sockcompat.c"})
# the C link groups beyond the base (Linux) one: a file that names the platform's macro is parsed once more with
# them defined (#3784). A Windows-only source is parsed only that way.
BASE, WINDOWS = "base", "win"
PLATFORMS: dict[str, tuple[tuple[str, ...], re.Pattern[str]]] = {
    WINDOWS: (("-D_WIN32", "-DWIN32_LEAN_AND_MEAN"), re.compile(r"\b_WIN32\b")),
    "apple": (("-D__APPLE__", "-D__MACH__"), re.compile(r"\b__APPLE__\b|\b__MACH__\b")),
    "aix": (("-D_AIX",), re.compile(r"\b_AIX\b")),
    "sun": (("-D__sun",), re.compile(r"\b__sun\b")),
    "freebsd": (("-D__FreeBSD__",), re.compile(r"\b__FreeBSD__\b")),
    "qnx": (("-D__QNX__",), re.compile(r"\b__QNX__\b")),
    "mvs": (("-D__MVS__",), re.compile(r"\b__MVS__\b")),
}

CPP_SOURCES = frozenset({".cc", ".cpp", ".cxx"})
CPP_HEADERS = frozenset({".h", ".hh", ".hpp", ".hxx"})  # each header's directory is an -I path
# the gtest macros whose body is `<suite>_<name>_Test::TestBody`; the engine names the unit `<name>`
GTEST_MACRO = re.compile(r"\b(?:TEST|TEST_F|TEST_P|TYPED_TEST|TYPED_TEST_P)\s*\(\s*\w+\s*,\s*(\w+)")
# `TEST_IMPL(name) {` and its siblings define `run_test_name`; the engine names the unit `name` (#3784)
IMPL_MACRO = re.compile(r"^\s*[A-Z][A-Z0-9_]*\(\s*(\w+)\s*\)\s*\{?\s*$")


def builtin_include() -> str | None:
    """The host compiler's builtin header dir (`stddef.h`, `stdarg.h`, `stdint.h`), which the pip libclang wheel lacks;
    None when no host compiler carries one. Only this dir, not libc's: the parse stays as it was otherwise (#6770)."""
    for cc in ("gcc", "cc", "clang"):
        try:
            out = subprocess.run(  # noqa: S603 -- fixed argv
                [cc, "-print-file-name=include"],
                capture_output=True,
                text=True,
                timeout=30,
            ).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out and (Path(out) / "stddef.h").is_file():
            return out
    return None


CPP_ARGS = ("-x", "c++", "-std=c++20", "-w", "-ferror-limit=0")

# an edge's kind is its best call site's, in this order (#8161): a site whose text names the callee wins
CALL_KINDS = ("named", "ctor", "conversion", "operator", "dtor", "macro")
_KIND_RANK = {k: i for i, k in enumerate(CALL_KINDS)}
_OPERATOR = re.compile(r"^operator\W")


_LINE_BREAK = re.compile(r"\r\n|\n|\r")


def engine_member_name(spelling: str, member_kind: bool) -> str:
    """The engine's name for a constructor / destructor / conversion operator / member template.

    libclang spells a constructor of a class template with the class's argument list, `S<C, N>`, whether it is a
    plain constructor or a constructor template (kind FUNCTION_TEMPLATE, which the old kind test missed: fmt's
    `format_string_checker<Char, ...>`, `fstring<T...>`, `value<Context>`, #9328). An operator's own `<` stays
    (`operator<`); a conversion operator is spelled `operator char *`, the engine writes `operator char*`.
    """
    if not member_kind:
        return spelling
    if spelling.startswith("operator"):
        if spelling[8:9] not in (" ", "\t"):
            return spelling  # `operator<`, `operator()`: a symbol operator, never cut
        return re.sub(r"\s+(?=[*&])", "", spelling.split("<")[0])
    return spelling.split("<")[0]


def split_lines(text: str) -> list[str]:
    """Lines as clang numbers them: break on \\n, \\r\\n and \\r only.

    `str.splitlines` also breaks on \\x85, \\x0c, \\x1c-\\x1e and \\u2028, which a latin-1 decode of
    UTF-8 text yields from continuation bytes, shifting every later line number (#9328).
    """
    lines = _LINE_BREAK.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def source_lines_of(name: str) -> list[str]:
    return split_lines(Path(name).read_bytes().decode("latin-1"))


class _CallKinds:
    """Classifies call sites by what libclang's cursors expose: the callee's cursor kind, and whether the call sits
    in a macro expansion (a MACRO_INSTANTIATION cursor of a TU parsed with the detailed processing record) whose
    invocation text does not name the callee."""

    def __init__(self, cindex) -> None:
        self.cindex = cindex
        self.expansions: dict[tuple[str, int], list[tuple[int, int, int]]] = defaultdict(list)
        self.lines: dict[str, list[str]] = {}
        self.kinds: dict[tuple, str] = {}  # (caller, callee) -> the best kind so far

    def read(self, tu) -> None:
        """Record `tu`'s macro expansions: (file, start line) -> (start col, end line, end col)."""
        for c in tu.cursor.get_children():
            if c.kind == self.cindex.CursorKind.MACRO_INSTANTIATION and c.extent.start.file is not None:
                st, en = c.extent.start, c.extent.end
                self.expansions[(st.file.name, st.line)].append((st.column, en.line, en.column))

    def _text(self, name: str, line: int, col: int, end_line: int, end_col: int) -> str:
        lines = self.lines.get(name)
        if lines is None:
            try:
                lines = self.lines[name] = source_lines_of(name)
            except OSError:
                lines = self.lines[name] = []
        chunk = lines[line - 1 : end_line]
        if not chunk:
            return ""
        if len(chunk) == 1:
            return chunk[0][col - 1 : end_col - 1]
        return "\n".join([chunk[0][col - 1 :], *chunk[1:-1], chunk[-1][: end_col - 1]])

    def of(self, node, target) -> str:
        kinds = self.cindex.CursorKind
        if target.kind == kinds.CONSTRUCTOR:
            return "ctor"
        if target.kind == kinds.DESTRUCTOR:
            return "dtor"
        if target.kind == kinds.CONVERSION_FUNCTION:
            return "conversion"
        if _OPERATOR.match(target.spelling or ""):
            return "operator"
        loc = node.location
        if loc.file is not None:
            name = re.escape((target.spelling or "").split("<")[0])
            for col, end_line, end_col in self.expansions.get((loc.file.name, loc.line), ()):
                if col <= loc.column and (end_line > loc.line or loc.column < end_col):
                    text = self._text(loc.file.name, loc.line, col, end_line, end_col)
                    if not re.search(rf"(?<!\w){name}(?!\w)", text):
                        return "macro"
        return "named"

    def note(self, edge: tuple, kind: str) -> None:
        old = self.kinds.get(edge)
        if old is None or _KIND_RANK[kind] < _KIND_RANK[old]:
            self.kinds[edge] = kind

    def best(self, edges) -> list[list]:
        """`edge_kinds` for the contract: every edge whose kind is not `named`."""
        return sorted(
            [list(a), list(b), self.kinds[(a, b)]] for a, b in edges if self.kinds.get((a, b), "named") != "named"
        )


def _install_hint() -> str:
    return 'pip install "libclang==18.1.1"  (the Python clang.cindex bindings with a bundled libclang)'


def _walk(repo: Path, skip: frozenset[str] = SKIP_DIRS):
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        for f in sorted(files):
            yield Path(root) / f


def _is_windows_source(repo: Path, p: Path) -> bool:
    """Whether a C source belongs to the Windows link group (built only for `_WIN32`)."""
    rel = p.relative_to(repo)
    return "win" in rel.parts[:-1] or bool(WIN_STEM.search(p.stem)) or p.name in WIN_FILES


def _rel(repo: Path, name: str | None) -> str | None:
    if not name:
        return None
    rel = os.path.relpath(os.path.abspath(name), repo).replace(os.sep, "/")
    return None if rel.startswith("..") else rel


def build(repo: Path, lang: str = "c") -> dict[str, Any]:
    if lang == "cpp":
        return _build_cpp(repo)
    try:
        from clang import cindex
    except ImportError as exc:
        raise SystemExit(f"clang_callgraph: libclang is not installed ({exc}) -- {_install_hint()}") from exc

    repo = repo.resolve()
    sources, include_dirs = [], set()
    for p in _walk(repo, frozenset({".git"})):
        if p.suffix == ".c":
            sources.append(p)
        elif p.suffix == ".h":
            include_dirs.add(str(p.parent))
    builtin = builtin_include()
    args = [
        "-x",
        "c",
        "-w",
        "-ferror-limit=0",
        f"-I{repo}",
        *(f"-I{d}" for d in sorted(include_dirs)),
        *([f"-idirafter{builtin}"] if builtin else []),
    ]
    kinds = cindex.CursorKind
    index = cindex.Index.create()
    call_kinds = _CallKinds(cindex)
    site_kind: dict[tuple, str] = {}  # (caller, callee name) -> the best kind of its sites

    defs: dict[tuple[str, str, int], set[str]] = defaultdict(set)  # key -> the groups whose parse defined it
    calls: list[tuple[tuple[str, str, int], str, int, str]] = []  # caller, external callee name, line, group
    static_edges: dict[tuple[tuple, tuple], int] = {}
    linkage: dict[tuple[str, str, int], bool] = {}  # key -> has external linkage
    seen_calls: set[tuple[tuple[str, str, int], str, int, str]] = set()  # a header function's call met again
    fatal: set[str] = (
        set()
    )  # sources whose parse hit a fatal error (a missing generated header): types after it are guesses

    source_lines: dict[str, list[str]] = {}

    def macro_name(cursor) -> str:
        """The engine's name for a def written `MACRO(name) {`: `name`, not the macro's `run_test_name`."""
        loc = cursor.extent.start
        lines = source_lines.get(loc.file.name)
        if lines is None:
            lines = source_lines[loc.file.name] = source_lines_of(loc.file.name)
        hit = IMPL_MACRO.match(lines[loc.line - 1]) if 0 < loc.line <= len(lines) else None
        return hit.group(1) if hit and cursor.spelling.endswith(hit.group(1)) else cursor.spelling

    symbol: dict[tuple[str, str, int], str] = {}  # def key -> the symbol the compiler names it (not the macro's arg)
    first_start: dict[tuple[str, str, int], int] = {}  # (file, name, the name's line) -> the start line first seen

    def key_of(cursor) -> tuple[str, str, int] | None:
        loc = cursor.extent.start
        rel = _rel(repo, loc.file.name if loc.file else None)
        if not rel:
            return None
        name = macro_name(cursor)
        # A leading `__attribute__((destructor))` under `#if defined(__GNUC__) && !defined(_WIN32)` starts the
        # extent two lines early in the Linux parse and not in the Windows one: one function, two start lines, two
        # keys, and every edge scored twice (libuv's `uv_library_shutdown`, 465 phantom misses, #9327). The
        # name's own line is the same in every parse, so the first parse's start stands for all of them.
        name_line = cursor.location.line if cursor.location.file else loc.line
        return (rel, name, first_start.setdefault((rel, name, name_line), loc.line))

    for src in sources:
        text = src.read_bytes().decode("latin-1")
        windows_only = _is_windows_source(repo, src)
        # the base (Linux) parse, then one more per other platform the file names a macro of
        parses = [] if windows_only else [(BASE, args)]
        for group, (macros, trigger) in PLATFORMS.items():
            if (windows_only and group == WINDOWS) or (not windows_only and trigger.search(text)):
                # the Windows-only sources are built by MSVC, whose `_MSC_VER` selects their old-compiler fallbacks
                msvc = ["-D_MSC_VER=1800"] if windows_only and group == WINDOWS else []
                parses.append((group, [*args, *macros, *msvc]))
        for group, parse_args in parses:
            tu = index.parse(str(src), args=parse_args, options=cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD)
            if any(d.severity >= cindex.Diagnostic.Fatal for d in tu.diagnostics) and (rel := _rel(repo, str(src))):
                fatal.add(rel)
            call_kinds.read(tu)
            for top in tu.cursor.get_children():
                if top.kind != kinds.FUNCTION_DECL or not top.is_definition():
                    continue
                caller = key_of(top)
                if caller is None:
                    continue
                defs[caller].add(group)
                symbol[caller] = top.spelling
                linkage[caller] = top.storage_class != cindex.StorageClass.STATIC
                # a header function met again through another .c file is walked again: its macros and types
                # can differ per includer, so its calls are the union over every parse
                for node in top.walk_preorder():
                    if node.kind != kinds.CALL_EXPR:
                        continue
                    target = node.referenced
                    if target is None or target.kind != kinds.FUNCTION_DECL:
                        continue
                    kind = call_kinds.of(node, target)
                    if target.storage_class == cindex.StorageClass.STATIC:
                        body = target.get_definition()
                        callee = key_of(body) if body is not None else None
                        if callee and callee != caller:
                            static_edges.setdefault((caller, callee), node.location.line)
                            call_kinds.note((caller, callee), kind)
                        continue
                    old_kind = site_kind.get((caller, target.spelling))
                    if old_kind is None or _KIND_RANK[kind] < _KIND_RANK[old_kind]:
                        site_kind[(caller, target.spelling)] = kind
                    if (call := (caller, target.spelling, node.location.line, group)) not in seen_calls:
                        seen_calls.add(call)
                        calls.append(call)

    # link groups: a def the base parse saw is shared; one only a platform parse saw belongs to that platform
    by_group: dict[str, dict[str, list[tuple[str, str, int]]]] = {g: defaultdict(list) for g in (BASE, *PLATFORMS)}
    shared_by_name: dict[str, list[tuple[str, str, int]]] = defaultdict(list)  # a Windows build links these too
    for k, groups in defs.items():
        if not linkage[k]:
            continue
        # a def the engine names for its macro (`TEST_IMPL(clock_gettime) {` defines `run_test_clock_gettime`) is no
        # by-name call target: libc's `clock_gettime` is not a call to it, and the macro's own `run_test_*` wrappers
        # are expansion, not source calls (#9327)
        if symbol[k] != k[1]:
            continue
        for g in (BASE,) if BASE in groups else groups:
            by_group[g][k[1]].append(k)
        if BASE in groups and "unix" not in k[0].split("/")[:-1]:
            shared_by_name[k[1]].append(k)
    variants: dict[tuple[str, str], list[tuple[str, str, int]]] = defaultdict(list)
    for k in defs:
        if linkage[k]:
            variants[k[:2]].append(k)
    named = {n for g in by_group.values() for n in g}
    edges: dict[tuple, int] = dict(static_edges)
    external: set[tuple] = set()
    for caller, name, line, group in calls:
        if group == BASE:
            found = by_group[BASE].get(name, ())
        elif group == WINDOWS:
            found = by_group[WINDOWS].get(name) or shared_by_name.get(name, ())
        else:  # another Unix flavour links its own definitions, falling back to the shared ones
            found = by_group[group].get(name) or by_group[BASE].get(name, ())
        # a translation unit's own external definition is the one its call links to: another platform's copy of the
        # name (libuv's `uv_get_free_memory` in `linux.c`, `darwin.c`, ...) is a different build, never this caller's
        # (#9327: 132 edges from a `linux.c` caller to the other platforms' copies)
        found = [t for t in found if t[0] == caller[0]] or found
        # one function written as several `#if` variants in a file is one unit to the engine: link them all
        targets = [v for t in found if t != caller for v in variants[t[:2]]]
        if not targets and name not in named:
            external.add((caller, name))
        for t in targets:
            edges.setdefault((caller, t), line)
            call_kinds.note((caller, t), site_kind.get((caller, name), "named"))
    out: dict[str, Any] = {
        "defs": sorted([list(k) for k in defs]),
        "edges": sorted([list(a), list(b), line] for (a, b), line in edges.items()),
        "external": sorted([list(c), n] for c, n in external),
        "files": len(sources),
    }
    if fatal:  # only when non-empty: the contract's other readers compare it exactly
        out["fatal"] = sorted(fatal)
    if edge_kinds := call_kinds.best(edges):  # likewise
        out["edge_kinds"] = edge_kinds
    return out


def _system_includes() -> list[str]:
    """The C++ standard-library and compiler-builtin header dirs of the host g++ (the pip libclang
    wheel carries neither); an empty list means no host compiler, and the parse cannot start."""
    try:
        out = subprocess.run(  # noqa: S603 -- fixed argv
            ["g++", "-E", "-x", "c++", "-v", os.devnull],  # noqa: S607
            capture_output=True,
            text=True,
            env={**os.environ, "LC_ALL": "C"},
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    dirs, inside = [], False
    for line in out.stderr.splitlines():
        if line.startswith("#include <...>"):
            inside = True
        elif line.startswith("End of search"):
            break
        elif inside and line.startswith(" "):
            dirs.append(line.strip())
    return dirs


def _build_cpp(repo: Path) -> dict[str, Any]:
    try:
        from clang import cindex
    except ImportError as exc:
        raise SystemExit(f"clang_callgraph: libclang is not installed ({exc}) -- {_install_hint()}") from exc

    repo = repo.resolve()
    sources, include_dirs = [], set()
    for p in _walk(repo):
        if p.suffix in CPP_SOURCES:
            sources.append(p)
        elif p.suffix in CPP_HEADERS:
            # the header's directory and each ancestor: `#include "fmt/format.h"` lives under include/
            include_dirs.update(str(d) for d in (p.parent, *p.parent.parents) if d == repo or repo in d.parents)
    system = _system_includes()
    if not system:
        raise SystemExit("clang_callgraph: no host g++ to read the C++ system header dirs from -- install g++")
    # the repo's header dirs go AFTER the system ones: a repo header named like a system one
    # (`<format.h>` vs `<format>`'s includes) must not shadow it
    args = [
        *CPP_ARGS,
        f"-I{repo}",
        *(f"-isystem{d}" for d in system),
        *(f"-idirafter{d}" for d in sorted(include_dirs)),
    ]
    kinds = cindex.CursorKind
    func_kinds = {
        kinds.FUNCTION_DECL,
        kinds.CXX_METHOD,
        kinds.CONSTRUCTOR,
        kinds.DESTRUCTOR,
        kinds.CONVERSION_FUNCTION,
        kinds.FUNCTION_TEMPLATE,
    }
    scope_kinds = {
        kinds.NAMESPACE,
        kinds.CLASS_DECL,
        kinds.STRUCT_DECL,
        kinds.UNION_DECL,
        kinds.CLASS_TEMPLATE,
        kinds.CLASS_TEMPLATE_PARTIAL_SPECIALIZATION,
        kinds.LINKAGE_SPEC,
    }
    type_scopes = scope_kinds - {kinds.NAMESPACE, kinds.LINKAGE_SPEC}
    index = cindex.Index.create()
    call_kinds = _CallKinds(cindex)

    def key_of(cursor, name: str) -> tuple[str, str, int] | None:
        loc = cursor.extent.start
        rel = _rel(repo, loc.file.name if loc.file else None)
        return (rel, name, loc.line) if rel else None

    source_lines: dict[str, list[str]] = {}

    def gtest_name(cursor) -> str | None:
        """#3784: a `TEST(suite, name) {...}` body is the method `suite_name_Test::TestBody`; the engine
        names it `name`. The macro's own line holds the pair, so read it (`suite_name` alone is ambiguous)."""
        loc = cursor.extent.start
        if loc.file is None or cursor.spelling != "TestBody":
            return None
        lines = source_lines.get(loc.file.name)
        if lines is None:
            lines = source_lines[loc.file.name] = source_lines_of(loc.file.name)
        hit = GTEST_MACRO.search(lines[loc.line - 1]) if 0 < loc.line <= len(lines) else None
        return hit.group(1) if hit else None

    def name_of(cursor) -> str:
        """The engine's name: bare, `Class::name` when the body is written outside the class."""
        test = gtest_name(cursor)
        if test:
            return test
        # a partial specialization's constructor is spelled with its arguments: `buffer<T *, U>`
        name = engine_member_name(
            cursor.spelling,
            cursor.kind in (kinds.CONSTRUCTOR, kinds.DESTRUCTOR, kinds.CONVERSION_FUNCTION, kinds.FUNCTION_TEMPLATE),
        )
        owner, written_in = cursor.semantic_parent, cursor.lexical_parent
        if (
            owner is not None
            and owner.kind in type_scopes
            and (written_in is None or written_in.kind not in type_scopes)
        ):
            return f"{owner.spelling.split('<')[0]}::{name}"
        return name

    def internal(cursor) -> bool:
        return cursor.linkage in (cindex.LinkageKind.INTERNAL, cindex.LinkageKind.NO_LINKAGE)

    def pattern(cursor):
        """A template instantiation -> the template it came from."""
        template = cindex.conf.lib.clang_getSpecializedCursorTemplate(cursor)
        return template if template is not None and not template.kind.is_invalid() else cursor

    defs: set[tuple[str, str, int]] = set()
    by_usr: dict[str, tuple[str, str, int]] = {}
    # (caller, usr, names, line, kind), ordered and de-duplicated: a header function is met once per includer
    calls: dict[tuple[tuple[str, str, int], str, tuple[str, ...], int, str], None] = {}
    static_edges: dict[tuple[tuple, tuple], int] = {}

    def visit(top) -> None:
        if top.kind in scope_kinds:
            for child in top.get_children():
                visit(child)
            return
        if top.kind not in func_kinds or not top.is_definition():
            return
        caller = key_of(top, name_of(top))
        if caller is None:
            return
        defs.add(caller)
        usr = top.get_usr()
        if usr and not internal(top):
            by_usr.setdefault(usr, caller)
        for node in top.walk_preorder():
            if node.kind != kinds.CALL_EXPR:
                continue
            target = node.referenced
            if target is None or target.kind not in func_kinds:
                continue
            target = pattern(target)
            kind = call_kinds.of(node, target)
            if internal(target):
                body = target.get_definition()
                callee = key_of(body, name_of(body)) if body is not None else None
                if callee and callee != caller:
                    static_edges.setdefault((caller, callee), node.location.line)
                    call_kinds.note((caller, callee), kind)
            else:
                names = (target.spelling, name_of(target))
                calls[(caller, target.get_usr(), names, node.location.line, kind)] = None

    for src in sources:
        tu = index.parse(str(src), args=args, options=cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD)
        call_kinds.read(tu)
        for top in tu.cursor.get_children():
            visit(top)

    edges: dict[tuple, int] = dict(static_edges)
    external: set[tuple] = set()
    for caller, usr, names, line, kind in calls:
        target = by_usr.get(usr)
        if target is None:
            external.update((caller, n) for n in names)
        elif target != caller:
            edges.setdefault((caller, target), line)
            call_kinds.note((caller, target), kind)
    out: dict[str, Any] = {
        "defs": sorted([list(k) for k in defs]),
        "edges": sorted([list(a), list(b), line] for (a, b), line in edges.items()),
        "external": sorted([list(c), n] for c, n in external),
        "files": len(sources),
    }
    if edge_kinds := call_kinds.best(edges):  # only when non-empty, like the C contract's `fatal`
        out["edge_kinds"] = edge_kinds
    return out


def libclang_version() -> str | None:
    """The installed libclang wheel's version, or None when clang.cindex cannot load its library."""
    import importlib.metadata

    try:
        from clang import cindex
    except ImportError:
        return None
    try:
        version = importlib.metadata.version("libclang")
        cindex.Index.create()
    except (importlib.metadata.PackageNotFoundError, cindex.LibclangError):
        return None
    return version


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) not in (1, 2) or (len(args) == 2 and args[1] not in ("c", "cpp")):
        raise SystemExit(__doc__)
    print(json.dumps(build(Path(args[0]), args[1] if len(args) == 2 else "c")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
