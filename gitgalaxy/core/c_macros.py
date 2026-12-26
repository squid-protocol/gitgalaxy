# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""C and C++ macro definition, usage, and conditional-guard extraction (#11876).

Tracks:
- Repo-wide `#define` names (both function-like `SQ(x)` and object-like `MAX_SIZE`).
- Per-file / per-function macro uses (call-form and object-like) on literal- and
  directive-shielded source without blanking unset-toggle branches.
- Per-function preprocessor conditional guards (`#if`, `#ifdef`, `#ifndef`, `#elif`,
  `#elifdef`, `#elifndef`, `#else`), captured BEFORE any dead branches are blanked.

Stdlib only; strictly linear regexes (possessive / disjoint classes, ReDoS-safe).
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Iterable
from dataclasses import dataclass

C_MACRO_LANGS: frozenset[str] = frozenset({"c", "cpp"})

# C / C++ keywords that repos sometimes wrap with portability `#define`s (e.g. `#define inline __inline`,
# `#define restrict`, `#define bool int`). Never treat these as macro uses in code.
_C_KEYWORDS: frozenset[str] = frozenset(
    {
        "alignas",
        "alignof",
        "and",
        "and_eq",
        "asm",
        "auto",
        "bitand",
        "bitor",
        "bool",
        "break",
        "case",
        "catch",
        "char",
        "char8_t",
        "char16_t",
        "char32_t",
        "class",
        "co_await",
        "co_return",
        "co_yield",
        "compl",
        "concept",
        "const",
        "consteval",
        "constexpr",
        "constinit",
        "const_cast",
        "continue",
        "decltype",
        "default",
        "delete",
        "do",
        "double",
        "dynamic_cast",
        "else",
        "enum",
        "explicit",
        "export",
        "extern",
        "false",
        "float",
        "for",
        "friend",
        "goto",
        "if",
        "inline",
        "int",
        "long",
        "mutable",
        "namespace",
        "new",
        "noexcept",
        "not",
        "not_eq",
        "nullptr",
        "operator",
        "or",
        "or_eq",
        "private",
        "protected",
        "public",
        "register",
        "reinterpret_cast",
        "requires",
        "restrict",
        "return",
        "short",
        "signed",
        "sizeof",
        "static",
        "static_assert",
        "static_cast",
        "struct",
        "switch",
        "template",
        "this",
        "thread_local",
        "throw",
        "true",
        "try",
        "typedef",
        "typeid",
        "typename",
        "typeof",
        "union",
        "unsigned",
        "using",
        "virtual",
        "void",
        "volatile",
        "wchar_t",
        "while",
        "xor",
        "xor_eq",
    }
)

# Preprocessor condition pseudo-operators / literals that are never macro guard names.
_GUARD_IGNORE: frozenset[str] = frozenset(
    {
        "defined",
        "true",
        "false",
        "__has_include",
        "__has_include_next",
        "__has_builtin",
        "__has_attribute",
        "__has_c_attribute",
        "__has_cpp_attribute",
        "__has_feature",
        "__has_extension",
        "__has_declspec_attribute",
        "__has_warning",
    }
)

# `#define NAME(` (function-like, no whitespace before `(`) vs `#define NAME ...` (object-like).
# Disjoint classes and possessive blanks: strictly linear.
_C_DEFINE_RE = re.compile(
    r"^[ \t]*+#[ \t]*+define[ \t]++([A-Za-z_][A-Za-z0-9_]*+)(\()?",
    re.M,
)

# Single-pass identifier scanner on literal-shielded + directive-blanked code.
# Skips member accesses (`.NAME`, `->NAME`) and notes whether `(` follows (call-form).
# Possessive quantifiers: strictly linear, zero backtracking.
_IDENT_CALL_RE = re.compile(r"(?<![.\w])(?<!->)([A-Za-z_][A-Za-z0-9_]*+)(?:[ \t]*+(\())?")

# Preprocessor directive line (matched one line at a time).
_DIRECTIVE_RE = re.compile(r"[ \t\f\v]*+#[ \t\f\v]*+(\w*)(.*)")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*+")
# Strip `<header.h>` and `"header.h"` inside `#if __has_include(...)` so path tokens aren't treated as guards.
_HAS_INCLUDE_ARG_RE = re.compile(r"__has_include(?:_next)?[ \t]*+\([^)\n]{0,200}\)")

_IF_OPENERS = frozenset({"if", "ifdef", "ifndef"})
_ELIF_KEYWORDS = frozenset({"elif", "elifdef", "elifndef"})


def _is_object_macro_name(name: str) -> bool:
    """True for ALL_CAPS macro names of length >= 2 (e.g. `MAX_SIZE`, `FOO`, `_DEBUG`).

    Restricting bare (non-call) object-like macro matching to ALL_CAPS names avoids false
    positives when a single file defines a short lowercase shorthand (`#define n ...`) that
    collides with local variables across the repository.
    """
    return len(name) >= 2 and name.isupper()


def extract_c_defines(code: str) -> tuple[frozenset[str], frozenset[str], dict[str, int]]:
    """Extract `#define` names from one C/C++ source text.

    Returns `(call_macros, obj_macros, def_lines)`:
    - `call_macros`: every non-keyword `#define` name (function-like and object-like, since an
      object-like alias `#define failf Curl_failf` can be invoked as `failf(...)`).
    - `obj_macros`: object-like `#define` names matching `_is_object_macro_name` (ALL_CAPS, len >= 2).
    - `def_lines`: `{name: first_1_indexed_line}` for every non-keyword `#define` in `code`.
    """
    if "#" not in code or "define" not in code:
        return frozenset(), frozenset(), {}
    call_macros: set[str] = set()
    obj_macros: set[str] = set()
    def_lines: dict[str, int] = {}
    line = 1
    last_pos = 0
    for m in _C_DEFINE_RE.finditer(code):
        name = m.group(1)
        if name in _C_KEYWORDS:
            continue
        start = m.start(1)
        line += code.count("\n", last_pos, start)
        last_pos = start
        call_macros.add(name)
        def_lines.setdefault(name, line)
        if m.group(2) is None and _is_object_macro_name(name):
            obj_macros.add(name)
    return frozenset(call_macros), frozenset(obj_macros), def_lines


def c_repo_defines(texts: Iterable[str]) -> tuple[frozenset[str], frozenset[str]]:
    """Collect repo-wide `(call_macros, obj_macros)` across all C/C++ sources and headers."""
    call_macros: set[str] = set()
    obj_macros: set[str] = set()
    for text in texts:
        if "#" not in text or "define" not in text:
            continue
        for m in _C_DEFINE_RE.finditer(text):
            name = m.group(1)
            if name in _C_KEYWORDS:
                continue
            call_macros.add(name)
            if m.group(2) is None and _is_object_macro_name(name):
                obj_macros.add(name)
    return frozenset(call_macros), frozenset(obj_macros)


def find_c_macro_uses(
    safe_code: str,
    call_macros: frozenset[str],
    obj_macros: frozenset[str],
) -> list[tuple[int, str]]:
    """Find `(offset, macro_name)` for every macro use in literal- and directive-shielded C/C++ code.

    - Call-form `NAME(` matches against `call_macros` (any repo/file `#define`).
    - Bare `NAME` (not followed by `(`) matches against `obj_macros` (ALL_CAPS object-like `#define`).
    """
    if not call_macros and not obj_macros:
        return []
    uses: list[tuple[int, str]] = []
    for m in _IDENT_CALL_RE.finditer(safe_code):
        name = m.group(1)
        if m.group(2) is not None:
            if name in call_macros:
                uses.append((m.start(1), name))
        elif name in obj_macros:
            uses.append((m.start(1), name))
    return uses


def _strip_line_comments(text: str) -> str:
    """Strip `//...` and inline `/*...*/` comments from a single preprocessor condition string."""
    cut = text.find("//")
    if cut != -1:
        text = text[:cut]
    if "/*" not in text:
        return text
    parts: list[str] = []
    pos = 0
    while True:
        open_idx = text.find("/*", pos)
        if open_idx == -1:
            parts.append(text[pos:])
            break
        parts.append(text[pos:open_idx])
        close_idx = text.find("*/", open_idx + 2)
        if close_idx == -1:
            break
        parts.append(" ")
        pos = close_idx + 2
    return "".join(parts)


def _condition_guards(keyword: str, rest: str) -> tuple[str, ...]:
    """Extract distinct macro guard identifiers from a conditional directive's condition."""
    cleaned = _strip_line_comments(rest)
    if keyword in ("ifdef", "ifndef", "elifdef", "elifndef"):
        m = _IDENT_RE.search(cleaned)
        if m is None:
            return ()
        name = m.group(0)
        return () if name in _GUARD_IGNORE else (name,)
    # `#if` / `#elif`: drop `__has_include(<...>)` payloads, then collect non-keyword identifiers.
    if "__has_include" in cleaned:
        cleaned = _HAS_INCLUDE_ARG_RE.sub(" ", cleaned)
    seen: list[str] = []
    for ident in _IDENT_RE.findall(cleaned):
        if ident not in _GUARD_IGNORE and ident not in seen:
            seen.append(ident)
    return tuple(seen)


@dataclass(frozen=True)
class PreprocGuardIndex:
    """Compact per-file index of enclosing and in-body preprocessor conditional guards."""

    # Sorted 1-indexed line numbers where the active enclosing guard tuple changes, and the tuple active from that line.
    event_lines: list[int]
    event_guards: list[tuple[str, ...]]
    # Sorted 1-indexed line numbers of conditional directives with guards, and each directive's guard tuple.
    directive_lines: list[int]
    directive_guards: list[tuple[str, ...]]

    def guards_for_span(self, start_line: int, end_line: int) -> list[str]:
        """Return distinct guard names enclosing `start_line` or appearing within `[start_line, end_line]`."""
        out: list[str] = []
        seen: set[str] = set()
        if self.event_lines:
            idx = bisect.bisect_right(self.event_lines, start_line) - 1
            if idx >= 0:
                for g in self.event_guards[idx]:
                    if g not in seen:
                        seen.add(g)
                        out.append(g)
        if self.directive_lines:
            lo = bisect.bisect_left(self.directive_lines, start_line)
            hi = bisect.bisect_right(self.directive_lines, end_line)
            for i in range(lo, hi):
                for g in self.directive_guards[i]:
                    if g not in seen:
                        seen.add(g)
                        out.append(g)
        return out


_EMPTY_GUARD_INDEX = PreprocGuardIndex([], [], [], [])


def _flatten_stack(stack: list[list[str]]) -> tuple[str, ...]:
    out: list[str] = []
    seen: set[str] = set()
    for frame in stack:
        for g in frame:
            if g not in seen:
                seen.add(g)
                out.append(g)
    return tuple(out)


def extract_c_preproc_guards(code: str) -> PreprocGuardIndex:
    """Build a `PreprocGuardIndex` from raw (un-blanked) C/C++ code_stream.

    Must run BEFORE dead preprocessor branches are blanked so guards like `#ifdef FOO`
    (even when `FOO` is an unset toggle) are preserved.
    """
    if "#" not in code:
        return _EMPTY_GUARD_INDEX

    lines = code.splitlines()
    n = len(lines)
    stack: list[list[str]] = []
    event_lines: list[int] = []
    event_guards: list[tuple[str, ...]] = []
    directive_lines: list[int] = []
    directive_guards: list[tuple[str, ...]] = []
    saw_code = False

    i = 0
    while i < n:
        line_no = i + 1
        raw = lines[i]
        i += 1
        if "#" not in raw:
            if raw.strip():
                saw_code = True
            continue
        m = _DIRECTIVE_RE.match(raw)
        if not m:
            if raw.strip():
                saw_code = True
            continue
        keyword = m.group(1)
        rest = m.group(2)
        # Join backslash-continued directive lines.
        while rest.rstrip(" \t").endswith("\\") and i < n:
            rest = rest.rstrip(" \t")[:-1] + " " + lines[i]
            i += 1

        if keyword in _IF_OPENERS:
            guards = _condition_guards(keyword, rest)
            # Detect classic header include guard (`#ifndef FOO_H` followed immediately by `#define FOO_H`).
            is_include_guard = False
            if keyword == "ifndef" and not saw_code and not stack and len(guards) == 1:
                j = i
                while j < n and not lines[j].strip():
                    j += 1
                if j < n:
                    dm = _DIRECTIVE_RE.match(lines[j])
                    if dm and dm.group(1) == "define":
                        def_ident = _IDENT_RE.match(dm.group(2).lstrip(" \t"))
                        if def_ident and def_ident.group(0) == guards[0]:
                            is_include_guard = True
            frame = [] if is_include_guard else list(guards)
            stack.append(frame)
            if frame:
                directive_lines.append(line_no)
                directive_guards.append(tuple(frame))
                event_lines.append(line_no)
                event_guards.append(_flatten_stack(stack))
        elif keyword in _ELIF_KEYWORDS:
            guards = _condition_guards(keyword, rest)
            if stack:
                frame = stack[-1]
                for g in guards:
                    if g not in frame:
                        frame.append(g)
                if guards:
                    directive_lines.append(line_no)
                    directive_guards.append(guards)
                    event_lines.append(line_no)
                    event_guards.append(_flatten_stack(stack))
            elif guards:
                directive_lines.append(line_no)
                directive_guards.append(guards)
        elif keyword == "endif" and stack:
            popped = stack.pop()
            if popped:
                event_lines.append(line_no + 1)
                event_guards.append(_flatten_stack(stack))

    return PreprocGuardIndex(event_lines, event_guards, directive_lines, directive_guards)
