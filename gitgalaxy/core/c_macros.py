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
import posixpath
import re
from collections.abc import Collection, Iterable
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

# `#define` and `#undef` directives in source order for position-aware scoping within a file.
_C_DEF_UNDEF_RE = re.compile(
    r"^[ \t]*+#[ \t]*+(define|undef)[ \t]++([A-Za-z_][A-Za-z0-9_]*+)(\()?",
    re.M,
)

# `#include "..."` or `#include <...>` directives (strictly linear: possessive blanks + negated class).
_C_INCLUDE_RE = re.compile(
    r'^[ \t]*+#[ \t]*+include[ \t]*+[<"]([^>\n"]+)[>"]',
    re.M,
)

_C_HEADER_SUFFIXES: frozenset[str] = frozenset({".h", ".hh", ".hpp", ".hxx", ".h++", ".inl", ".inc", ".def", ".tpp"})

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


def extract_c_define_events(code: str) -> list[tuple[int, bool, str, bool]]:
    """Extract ordered `(offset, is_define, name, is_obj_macro)` events for `#define`/`#undef` in `code`."""
    if "#" not in code or ("define" not in code and "undef" not in code):
        return []
    events: list[tuple[int, bool, str, bool]] = []
    for m in _C_DEF_UNDEF_RE.finditer(code):
        name = m.group(2)
        if name in _C_KEYWORDS:
            continue
        is_def = m.group(1) == "define"
        is_obj = is_def and m.group(3) is None and _is_object_macro_name(name)
        events.append((m.start(), is_def, name, is_obj))
    return events


def _resolve_include_target(
    src_rel: str,
    raw_inc: str,
    all_paths: set[str],
    by_basename: dict[str, list[str]],
) -> str | None:
    """Resolve a `#include` path to a repo-relative path (POSIX), or None if external."""
    inc = raw_inc.replace("\\", "/").lstrip("/")
    if not inc:
        return None
    src_dir = posixpath.dirname(src_rel)
    if src_dir:
        rel_cand = posixpath.normpath(posixpath.join(src_dir, inc))
        if rel_cand in all_paths:
            return rel_cand
    norm_inc = posixpath.normpath(inc)
    if norm_inc in all_paths:
        return norm_inc
    base = posixpath.basename(norm_inc)
    cands = by_basename.get(base)
    if not cands:
        return None
    suffix = "/" + norm_inc
    matched = [c for c in cands if c == norm_inc or c.endswith(suffix)]
    if not matched:
        return None
    if len(matched) == 1:
        return matched[0]
    # Prefer the candidate sharing the longest directory prefix with src_rel.
    src_parts = src_dir.split("/") if src_dir else []
    best = matched[0]
    best_score = -1
    for c in matched:
        c_parts = posixpath.dirname(c).split("/") if "/" in c else []
        common = 0
        for a, b in zip(src_parts, c_parts, strict=False):
            if a == b:
                common += 1
            else:
                break
        if common > best_score or (common == best_score and c < best):
            best_score = common
            best = c
    return best


def c_repo_macro_scopes(
    files: Iterable[tuple[str, str]],
    used_only: bool = False,
    partial: Collection[str] = (),
) -> dict[str, tuple[frozenset[str], frozenset[str]]]:
    """Build per-file include-scoped `(call_macros, obj_macros)` across C/C++ repo files.

    Each file receives the `#define`s from headers transitively reachable via `#include`.
    Header files also inherit `#define`s from headers included *before* them in an includer
    and from the includer's own `#define`s (handling pre-included config headers and X-macro
    tables without leaking unrelated macros across the repository).

    `used_only` keeps, per file, only the names its own text contains. A use is always an identifier of that text, so
    `find_c_macro_uses` answers the same, and the table stays small: in full it is files x macros, over 24 GB on
    freebsd-src. `partial` names the files whose text is cut short (read after `files` is consumed); they keep every name.

    Reachable files are held as int bitmasks over the file list, never as one name set per file.
    """
    file_list: list[tuple[str, str]] = [(p.replace("\\", "/"), txt) for p, txt in files]
    if not file_list:
        return {}
    keep_all = {p.replace("\\", "/") for p in partial}

    all_paths: set[str] = {p for p, _ in file_list}
    by_basename: dict[str, list[str]] = {}
    for p in sorted(all_paths):
        by_basename.setdefault(posixpath.basename(p), []).append(p)

    own_call: dict[str, frozenset[str]] = {}
    own_obj: dict[str, frozenset[str]] = {}
    direct_includes: dict[str, list[str]] = {}

    for rel, text in file_list:
        c_set, o_set, _ = extract_c_defines(text)
        own_call[rel] = c_set
        own_obj[rel] = o_set
        if "#" in text and "include" in text:
            incs: list[str] = []
            seen_inc: set[str] = set()
            for m in _C_INCLUDE_RE.finditer(text):
                target = _resolve_include_target(rel, m.group(1), all_paths, by_basename)
                if target and target != rel and target not in seen_inc:
                    seen_inc.add(target)
                    incs.append(target)
            direct_includes[rel] = incs
        else:
            direct_includes[rel] = []

    index = {rel: i for i, rel in enumerate(direct_includes)}
    names = list(index)
    inc_ids = [[index[t] for t in direct_includes[rel]] for rel in names]

    # For headers included after other headers (or after includer `#define`s, e.g. X-macro tables),
    # record those pre-included siblings/includers as additional context edges for header files only.
    is_header = [posixpath.splitext(rel)[1].lower() in _C_HEADER_SUFFIXES for rel in names]
    context = [0] * len(names)
    for i, incs_i in enumerate(inc_ids):
        prev = (1 << i) if own_call[names[i]] or own_obj[names[i]] else 0
        for t in incs_i:
            if is_header[t]:
                context[t] |= prev
            prev |= 1 << t

    # Transitive closure of `#include`s (memoized per file; handles include cycles safely). `start` is not its own member.
    reach_cache: dict[int, int] = {}

    def _reachable_from(start: int) -> int:
        cached = reach_cache.get(start)
        if cached is not None:
            return cached
        seen = {start}
        stack = list(inc_ids[start])
        while stack:
            cur = stack.pop()
            if cur not in seen:
                seen.add(cur)
                stack.extend(inc_ids[cur])
        seen.discard(start)
        mask = _bitmask(seen, len(names))
        reach_cache[start] = mask
        return mask

    def _in_scope(i: int) -> int:
        mask = _reachable_from(i)
        for h in _bits(context[i]):
            mask |= (1 << h) | _reachable_from(h)
        return mask

    definers_call = _definers(names, own_call)
    definers_obj = _definers(names, own_obj)
    scopes: dict[str, tuple[frozenset[str], frozenset[str]]] = {}
    for rel, text in file_list:
        mask = _in_scope(index[rel])
        if not mask:
            scopes[rel] = (frozenset(), frozenset())
        elif used_only and rel not in keep_all:
            tokens = set(_IDENT_RE.findall(text))
            if "\\\n" in text:  # a name split by a line continuation
                tokens.update(_IDENT_RE.findall(text.replace("\\\n", "")))
            bits = mask.to_bytes(len(names) // 8 + 1, "little")
            scopes[rel] = (
                frozenset(t for t in tokens if any(bits[i >> 3] >> (i & 7) & 1 for i in definers_call.get(t, ()))),
                frozenset(t for t in tokens if any(bits[i >> 3] >> (i & 7) & 1 for i in definers_obj.get(t, ()))),
            )
        else:
            members = [names[i] for i in _bits(mask)]
            scopes[rel] = (
                frozenset().union(*(own_call[m] for m in members)),
                frozenset().union(*(own_obj[m] for m in members)),
            )
    return scopes


def _bitmask(ids: Iterable[int], size: int) -> int:
    """The int with the bits `ids` (each under `size`) set."""
    buf = bytearray(size // 8 + 1)
    for i in ids:
        buf[i >> 3] |= 1 << (i & 7)
    return int.from_bytes(buf, "little")


def _bits(mask: int) -> list[int]:
    """The positions of the set bits of `mask`, ascending."""
    return [m.start() for m in re.finditer("1", bin(mask)[:1:-1])]


def _definers(names: list[str], own: dict[str, frozenset[str]]) -> dict[str, list[int]]:
    """`{macro name: the indexes of the files that define it}`."""
    out: dict[str, list[int]] = {}
    for i, rel in enumerate(names):
        for name in own[rel]:
            out.setdefault(name, []).append(i)
    return out


def find_c_macro_uses(
    safe_code: str,
    call_macros: frozenset[str],
    obj_macros: frozenset[str],
    file_events: list[tuple[int, bool, str, bool]] | None = None,
) -> list[tuple[int, str]]:
    """Find `(offset, macro_name)` for every macro use in literal- and directive-shielded C/C++ code.

    - Call-form `NAME(` matches against active `call_macros`.
    - Bare `NAME` (not followed by `(`) matches against active `obj_macros` (ALL_CAPS object-like).
    - When `file_events` (from `extract_c_define_events`) is provided, file-local `#define` and
      `#undef` directives are applied in source-offset order on top of the included sets.
    """
    if not call_macros and not obj_macros and not file_events:
        return []
    uses: list[tuple[int, str]] = []
    if not file_events:
        for m in _IDENT_CALL_RE.finditer(safe_code):
            name = m.group(1)
            if m.group(2) is not None:
                if name in call_macros:
                    uses.append((m.start(1), name))
            elif name in obj_macros:
                uses.append((m.start(1), name))
        return uses

    active_call: set[str] = set(call_macros)
    active_obj: set[str] = set(obj_macros)
    ev_idx = 0
    ev_len = len(file_events)
    for m in _IDENT_CALL_RE.finditer(safe_code):
        pos = m.start(1)
        while ev_idx < ev_len and file_events[ev_idx][0] < pos:
            _, is_def, ev_name, is_obj = file_events[ev_idx]
            if is_def:
                active_call.add(ev_name)
                if is_obj:
                    active_obj.add(ev_name)
            else:
                active_call.discard(ev_name)
                active_obj.discard(ev_name)
            ev_idx += 1
        name = m.group(1)
        if m.group(2) is not None:
            if name in active_call:
                uses.append((pos, name))
        elif name in active_obj:
            uses.append((pos, name))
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
