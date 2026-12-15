# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""C# `using` directive masking and namespace / type import resolution.

C# resolves `using` directives by declared namespace and type name across the
compilation's source files, never by file path or directory layout (`.NET`
project directories commonly carry dots such as `Src/Newtonsoft.Json/Schema`,
and a single file may declare multiple types or one `partial` type may span
several files):

* `using A.B;` (and `global using A.B;`) imports a namespace. Under Import
  Contract C7 (`docs/import_rule_contract.md`), a C# namespace has no file of
  its own, so a whole-namespace `using` draws no file edge (never a false edge
  to a file whose stem happens to match the namespace's last segment, such as
  `LinqBridge.cs` declaring `namespace Newtonsoft.Json.Utilities.LinqBridge`).
* `using static A.B.C;` imports the static members and nested types of type `C`
  in namespace `A.B` (or a nested type `A.B.Outer.Inner`, falling back to its
  top-level owner `Outer`), linking every file that declares `(A.B, C)`.
* `using Alias = A.B.C;` (including closed generics `A.B.C<T>` and `global::`
  qualification) links the file(s) declaring type `C` in `A.B` when the target
  is a type, and draws no edge when the target is a namespace (Contract C7) or
  an external/built-in type.
* A `using` directive written inside a `namespace N { ... }` block is tried
  against each enclosing namespace prefix of `N` (innermost first) before the
  global namespace, matching C# name lookup (§14.7), unless anchored with
  `global::`.
* `#if` / `#elif` / `#else` / `#endif` branches are all indexed, preserving
  per-branch file-scoped `namespace N;` declarations (`xunit`'s shared
  `MessagePartials/*.cs`) and conditional type headers without double-counting
  brace depth.
"""

from __future__ import annotations

import collections
import os
import re
from typing import Any

from gitgalaxy.core.source_text import read_source

_CS_PREDEFINED = frozenset(
    {
        "bool",
        "byte",
        "sbyte",
        "char",
        "decimal",
        "double",
        "float",
        "int",
        "uint",
        "nint",
        "nuint",
        "long",
        "ulong",
        "short",
        "ushort",
        "object",
        "string",
        "dynamic",
        "void",
    }
)

_NON_NEWLINE_RE = re.compile(r"[^\n]")
_PREPROC_RE = re.compile(r"^[ \t]*#[ \t]*(if|elif|else|endif)\b")
_IDENT_SIMPLE_RE = re.compile(r"[A-Za-z_]\w*")
# the atomic gap takes every blank before a name, all but one before none (the one the name then is): linear (#3641)
_NS_STMT_RE = re.compile(r"^namespace(?>[ \t\r\n]+(?=[\w.@])|[ \t\r\n]+(?=[ \t\r\n]))([\w.@ \t\r\n]+)$")
_USING_STMT_RE = re.compile(
    r"^(?:global[ \t\r\n]+)?using[ \t\r\n]+"
    r"(?:(static)[ \t\r\n]+|(?:unsafe[ \t\r\n]+)?(@?[A-Za-z_]\w*)[ \t\r\n]*=[ \t\r\n]*)?"
    r"(?:unsafe[ \t\r\n]+)?(global[ \t\r\n]*::[ \t\r\n]*)?([\s\S]+)$"
)
_TYPE_DECL_RE = re.compile(
    r"\b(?:(record)(?:[ \t\r\n]+(?:class|struct))?|(class|struct|interface|enum))[ \t\r\n]+(@?[A-Za-z_]\w*)"
)
_DELEGATE_KW_RE = re.compile(r"\bdelegate\b")


def _is_test_path(path: str) -> bool:
    low = "/" + path.replace("\\", "/").lower()
    return any(x in low for x in ("/test/", "/tests/", "test/", "test_", "_test", ".spec.", ".test.", "tests/"))


def _skip_char_literal(text: str, i: int, n: int) -> int:
    j = i + 1
    while j < n and text[j] != "\n":
        if text[j] == "\\" and j + 1 < n and text[j + 1] != "\n":
            j += 2
            continue
        if text[j] == "'":
            return j + 1
        j += 1
    return j


def _string_prefix(text: str, i: int, n: int) -> tuple[int, int, bool] | None:
    """`(quote_pos, dollars, verbatim)` if a string literal starts at `i`, else None."""
    j, dollars, verbatim = i, 0, False
    while j < n and text[j] in ("$", "@"):
        if text[j] == "$":
            dollars += 1
        else:
            verbatim = True
        j += 1
    if j < n and text[j] == '"':
        return j, dollars, verbatim
    return None


def _skip_hole(text: str, i: int, n: int) -> int:
    """Index just past the closing `}` of an interpolation hole starting at `i`."""
    depth = 0
    while i < n:
        ch = text[i]
        if ch == "/" and i + 1 < n:
            if text[i + 1] == "/":
                nl = text.find("\n", i + 2)
                i = n if nl < 0 else nl + 1
                continue
            if text[i + 1] == "*":
                end = text.find("*/", i + 2)
                i = n if end < 0 else end + 2
                continue
        if ch == "'":
            i = _skip_char_literal(text, i, n)
            continue
        if ch in ('"', "$", "@"):
            pre = _string_prefix(text, i, n)
            if pre is not None:
                i = _skip_string_literal(text, pre[0], pre[1], pre[2], n)
                continue
            while i < n and text[i] in ("$", "@"):
                i += 1
            continue
        if ch in ("(", "[", "{"):
            depth += 1
        elif ch in (")", "]", "}"):
            if depth == 0 and ch == "}":
                return i + 1
            if depth > 0:
                depth -= 1
        i += 1
    return n


def _skip_string_literal(text: str, q: int, dollars: int, verbatim: bool, n: int) -> int:
    """Index just past the string literal whose opening `\"` run starts at `q`."""
    k = q
    while k < n and text[k] == '"':
        k += 1
    q_count = k - q

    # C# 11+ raw string literal (`"""..."""` or `$+"""..."""`)
    if q_count >= 3 and not verbatim:
        i = k
        while i < n:
            ch = text[i]
            if ch == '"':
                r = i
                while r < n and text[r] == '"':
                    r += 1
                if r - i >= q_count:
                    return r
                i = r
                continue
            if dollars > 0 and ch == "{":
                b = i
                while b < n and text[b] == "{":
                    b += 1
                b_count = b - i
                # Excess `{` above `dollars` are literal characters before the hole
                i = _skip_hole(text, i + b_count, n) if b_count >= dollars else b
                continue
            i += 1
        return n

    # Verbatim string literal (`@"..."`, `$@"..."`, `@$"..."`)
    if verbatim:
        i = q + 1
        while i < n:
            ch = text[i]
            if ch == '"':
                if i + 1 < n and text[i + 1] == '"':
                    i += 2
                    continue
                return i + 1
            if dollars > 0 and ch == "{":
                if i + 1 < n and text[i + 1] == "{":
                    i += 2
                    continue
                i = _skip_hole(text, i + 1, n)
                continue
            i += 1
        return n

    # Regular or single-line/C#11 interpolated string (`"..."`, `$"..."`)
    i = q + 1
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] != "\n":
            i += 2
            continue
        if ch == '"':
            return i + 1
        if ch == "\n":
            return i
        if dollars > 0 and ch == "{":
            if i + 1 < n and text[i + 1] == "{":
                i += 2
                continue
            i = _skip_hole(text, i + 1, n)
            continue
        i += 1
    return n


def blank_csharp_for_imports(content: str) -> str:
    """Blank C# comments (`//`, `/* */`), raw string literals (`\"\"\"...\"\"\"`),
    verbatim strings (`@\"...\"`), interpolated strings (including multi-line
    C# 11 `{...}` holes), regular strings, and char literals in a single linear
    O(N) pass, preserving string length and every newline."""
    n = len(content)
    if n == 0:
        return content
    out: list[str] = []
    copied = 0
    i = 0
    while i < n:
        ch = content[i]
        if ch == "/" and i + 1 < n:
            nxt = content[i + 1]
            if nxt == "/":
                out.append(content[copied:i])
                end = content.find("\n", i + 2)
                stop = n if end < 0 else end
                out.append(" " * (stop - i))
                copied = i = stop
                continue
            if nxt == "*":
                out.append(content[copied:i])
                end = content.find("*/", i + 2)
                stop = n if end < 0 else end + 2
                out.append(_NON_NEWLINE_RE.sub(" ", content[i:stop]))
                copied = i = stop
                continue
        if ch == "'":
            out.append(content[copied:i])
            stop = _skip_char_literal(content, i, n)
            out.append(" " * (stop - i))
            copied = i = stop
            continue
        if ch in ('"', "$", "@"):
            pre = _string_prefix(content, i, n)
            if pre is not None:
                out.append(content[copied:i])
                stop = _skip_string_literal(content, pre[0], pre[1], pre[2], n)
                out.append(_NON_NEWLINE_RE.sub(" ", content[i:stop]))
                copied = i = stop
                continue
            while i < n and content[i] in ("$", "@"):
                i += 1
            continue
        i += 1
    if copied == 0:
        return content
    out.append(content[copied:])
    return "".join(out)


def _strip_generics(text: str) -> str:
    """Remove balanced `<...>` generic type-argument lists."""
    if "<" not in text:
        return text
    out: list[str] = []
    depth = 0
    for ch in text:
        if ch == "<":
            depth += 1
        elif ch == ">" and depth > 0:
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _split_dotted(text: str) -> list[str]:
    cleaned = _strip_generics(text)
    return [p.lstrip("@") for p in re.split(r"(?<!\s)\s*+\.\s*|(?<=\s)\.\s*", cleaned.strip()) if p.strip()]


def _strip_leading_attributes(stmt: str) -> str:
    """Strip leading `[...]` attribute lists from a declaration header."""
    i = 0
    n = len(stmt)
    while i < n:
        while i < n and stmt[i] in " \t\r\n":
            i += 1
        if i >= n or stmt[i] != "[":
            break
        depth = 1
        i += 1
        while i < n and depth > 0:
            if stmt[i] == "[":
                depth += 1
            elif stmt[i] == "]":
                depth -= 1
            i += 1
    return stmt[i:]


def _extract_delegate_name(header: str) -> str | None:
    """Extract `Name` from `[modifiers] delegate <return_type> Name[<T>](...)`."""
    m = _DELEGATE_KW_RE.search(header)
    if not m:
        return None
    rest = header[m.end() :]
    angle = 0
    paren = 0
    last_ident: str | None = None
    i = 0
    n = len(rest)
    while i < n:
        ch = rest[i]
        if ch == "<":
            angle += 1
            i += 1
        elif ch == ">" and angle > 0:
            angle -= 1
            i += 1
        elif ch == "(":
            if angle == 0 and paren == 0 and last_ident is not None:
                return last_ident.lstrip("@")
            paren += 1
            i += 1
        elif ch == ")" and paren > 0:
            paren -= 1
            i += 1
        elif angle == 0 and paren == 0 and (ch.isalpha() or ch in ("_", "@")):
            j = i + 1
            while j < n and (rest[j].isalnum() or rest[j] == "_"):
                j += 1
            tok = rest[i:j]
            if tok not in ("ref", "readonly", "unsafe", "scoped"):
                last_ident = tok
            i = j
        else:
            i += 1
    return None


def parse_csharp_file(content: str) -> dict[str, Any]:
    """Extract declared namespaces, namespace-level types, and `using` directives.

    Returns:
      - `namespaces`: `set[str]` of dotted namespaces declared in the file
      - `types`: `set[tuple[str, str]]` of `(namespace, type_name)` pairs
      - `usings`: `list[tuple[str, list[str], list[str], bool]]` of
        `(kind, target_parts, enclosing_ns_parts, is_global_qualified)` where
        `kind` is `"namespace"`, `"static"`, or `"alias"`.
    """
    blank = blank_csharp_for_imports(content)
    namespaces: set[str] = set()
    types: set[tuple[str, str]] = set()
    usings: list[tuple[str, list[str], list[str], bool]] = []

    brace_depth = 0
    ns_stack: list[tuple[int, list[str]]] = []
    file_nss: list[list[str]] = [[]]
    preproc_stack: list[list[Any]] = []
    stmt_buf: list[str] = []

    def active_namespaces() -> list[list[str]]:
        block_parts = [seg for _, segs in ns_stack for seg in segs]
        out: list[list[str]] = []
        for fns in file_nss:
            combined = [*fns, *block_parts]
            if combined not in out:
                out.append(combined)
        return out or [[]]

    def handle_header_before_brace(raw_stmt: str) -> list[str] | None:
        s = _strip_leading_attributes(raw_stmt).strip()
        if not s:
            return None
        m_ns = _NS_STMT_RE.match(s)
        if m_ns and brace_depth == len(ns_stack):
            parts = _split_dotted(m_ns.group(1))
            if parts:
                for cur in active_namespaces():
                    namespaces.add(".".join([*cur, *parts]))
                return parts
        if brace_depth == len(ns_stack):
            m_t = _TYPE_DECL_RE.search(s)
            if m_t:
                tname = (m_t.group(3) or "").lstrip("@")
                if tname:
                    for cur in active_namespaces():
                        types.add((".".join(cur), tname))
        return None

    def handle_semicolon_stmt(raw_stmt: str) -> None:
        if brace_depth != len(ns_stack):
            return
        s = _strip_leading_attributes(raw_stmt).strip()
        if not s:
            return
        m_ns = _NS_STMT_RE.match(s)
        if m_ns:
            parts = _split_dotted(m_ns.group(1))
            if parts:
                file_nss[:] = [parts]
                namespaces.add(".".join(parts))
            return
        m_u = _USING_STMT_RE.match(s)
        if m_u:
            is_static = bool(m_u.group(1))
            alias = m_u.group(2)
            global_qual = bool(m_u.group(3))
            target_raw = m_u.group(4).strip()
            stripped = _strip_generics(target_raw)
            if target_raw.startswith("(") or (not is_static and not alias and " " in stripped):
                return
            if any(c in stripped for c in "()*[]?"):
                return
            parts = _split_dotted(target_raw)
            if not parts or not all(_IDENT_SIMPLE_RE.fullmatch(p) for p in parts):
                return
            if len(parts) == 1 and parts[0] in _CS_PREDEFINED:
                return
            kind = "static" if is_static else ("alias" if alias else "namespace")
            for cur in active_namespaces():
                item = (kind, parts, cur, global_qual)
                if item not in usings:
                    usings.append(item)
            return
        if _DELEGATE_KW_RE.search(s):
            dname = _extract_delegate_name(s)
            if dname:
                for cur in active_namespaces():
                    types.add((".".join(cur), dname))
            return
        m_t = _TYPE_DECL_RE.search(s)
        if m_t:
            tname = (m_t.group(3) or "").lstrip("@")
            if tname:
                for cur in active_namespaces():
                    types.add((".".join(cur), tname))

    for line in blank.splitlines(keepends=True):
        m_pp = _PREPROC_RE.match(line)
        if m_pp:
            kw = m_pp.group(1)
            if kw == "if":
                preproc_stack.append([brace_depth, list(ns_stack), [list(x) for x in file_nss], [], False])
            elif kw in ("elif", "else") and preproc_stack:
                top = preproc_stack[-1]
                top[3].append((brace_depth, list(ns_stack), [list(x) for x in file_nss]))
                if kw == "else":
                    top[4] = True
                brace_depth = top[0]
                ns_stack = list(top[1])
                file_nss = [list(x) for x in top[2]]
            elif kw == "endif" and preproc_stack:
                _entry_d, _entry_ns, entry_fnss, branches, has_else = preproc_stack.pop()
                branches.append((brace_depth, list(ns_stack), [list(x) for x in file_nss]))
                merged_fnss: list[list[str]] = []
                for _, _, fnss in branches:
                    for x in fnss:
                        if x not in merged_fnss:
                            merged_fnss.append(x)
                if not has_else:
                    non_empty = [x for x in merged_fnss if x]
                    if non_empty and entry_fnss == [[]]:
                        merged_fnss = non_empty
                    else:
                        for x in entry_fnss:
                            if x not in merged_fnss:
                                merged_fnss.append(x)
                file_nss = merged_fnss or [[]]
            continue
        if line.lstrip(" \t").startswith("#"):
            continue
        for ch in line:
            if ch == "{":
                raw = "".join(stmt_buf)
                stmt_buf.clear()
                ns_parts = handle_header_before_brace(raw)
                brace_depth += 1
                if ns_parts is not None:
                    ns_stack.append((brace_depth, ns_parts))
            elif ch == "}":
                stmt_buf.clear()
                if brace_depth > 0:
                    brace_depth -= 1
                while ns_stack and ns_stack[-1][0] > brace_depth:
                    ns_stack.pop()
            elif ch == ";":
                raw = "".join(stmt_buf)
                stmt_buf.clear()
                handle_semicolon_stmt(raw)
            else:
                if brace_depth == len(ns_stack):
                    stmt_buf.append(ch)

    return {"namespaces": namespaces, "types": types, "usings": usings}


class CSharpNamespaces:
    """Resolves C# `using` directives over one scan's files."""

    def __init__(self, files: list[dict[str, Any]], root: str | None) -> None:
        self._by_ns: dict[str, set[str]] = collections.defaultdict(set)
        self._by_type: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
        self._by_bare_type: dict[str, list[str]] = collections.defaultdict(list)
        self._usings: dict[str, list[tuple[str, list[str], list[str], bool]]] = {}
        self._sourced: set[str] = set()

        cs_files = [f for f in files if str(f.get("lang_id", "")).lower() == "csharp" and f.get("path")]
        for f in sorted(cs_files, key=lambda item: str(item["path"])):
            orig_path: str = f["path"]
            text = self._read_csharp_text(f, orig_path, root)
            if text is not None:
                self._sourced.add(orig_path)
                parsed = parse_csharp_file(text)
                for ns in parsed["namespaces"]:
                    self._by_ns[ns].add(orig_path)
                for ns, tname in sorted(parsed["types"]):
                    if orig_path not in self._by_type[(ns, tname)]:
                        self._by_type[(ns, tname)].append(orig_path)
                    if orig_path not in self._by_bare_type[tname]:
                        self._by_bare_type[tname].append(orig_path)
                self._usings[orig_path] = parsed["usings"]
            else:
                # In-memory synthetic unit-test fallback when neither `root` nor `"content"` is supplied
                for unit in f.get("classes") or ():
                    name = unit.get("name") if isinstance(unit, dict) else None
                    if isinstance(name, str) and name and orig_path not in self._by_bare_type[name]:
                        self._by_bare_type[name].append(orig_path)

    @staticmethod
    def _read_csharp_text(f: dict[str, Any], orig_path: str, root: str | None) -> str | None:
        inline = f.get("content")
        if isinstance(inline, str):
            return inline
        if root is None:
            return None
        disk = os.path.join(root, orig_path)
        try:
            if os.path.isfile(disk):
                return read_source(disk).text
        except (OSError, UnicodeError, ValueError):
            return None
        return None

    def has_source(self, path: str) -> bool:
        return path in self._sourced

    def _filter_targets(self, targets: list[str], curr_path: str) -> list[str]:
        out = [t for t in targets if t != curr_path]
        if out and not _is_test_path(curr_path):
            non_test = [t for t in out if not _is_test_path(t)]
            if non_test:
                return non_test
        return out

    def _resolve_directive(
        self, kind: str, parts: list[str], enclosing: list[str], global_qual: bool, curr_path: str
    ) -> list[str]:
        if kind == "namespace" or not parts:
            return []
        cuts = [0] if global_qual else list(range(len(enclosing), -1, -1))
        for cut in cuts:
            full = [*enclosing[:cut], *parts]
            if kind == "alias" and self._by_ns.get(".".join(full)):
                return []  # Import Contract C7: a namespace alias names no single file
            for drop in (0, 1, 2):
                head = full[: len(full) - drop]
                if len(head) >= 2 or (len(head) == 1 and head[0]):
                    hit = self._by_type.get((".".join(head[:-1]), head[-1]))
                    if hit:
                        return self._filter_targets(list(hit), curr_path)
        return []

    def resolve_file_imports(self, curr_path: str) -> list[list[str]]:
        """Each resolvable `using static` / type-alias directive's target files in `curr_path`."""
        out: list[list[str]] = []
        for kind, parts, enclosing, global_qual in self._usings.get(curr_path, ()):
            targets = self._resolve_directive(kind, parts, enclosing, global_qual, curr_path)
            if targets:
                out.append(targets)
        return out

    def resolve_token(self, token: str, curr_path: str) -> str | None:
        """Single-target lookup for `token` from `curr_path` (used when source was not parsed)."""
        if curr_path in self._sourced:
            want = _split_dotted(token.split("::", 1)[-1] if "::" in token else token)
            for kind, parts, enclosing, global_qual in self._usings.get(curr_path, ()):
                if parts == want:
                    targets = self._resolve_directive(kind, parts, enclosing, global_qual, curr_path)
                    if len(targets) == 1:
                        return targets[0]
                    if targets:
                        return targets[0]
            return None

        clean = token.split("::", 1)[-1] if "::" in token else token
        parts = _split_dotted(clean)
        if not parts:
            return None
        if self._by_ns.get(".".join(parts)):
            return None
        for drop in (0, 1, 2):
            head = parts[: len(parts) - drop]
            if len(head) >= 2 or (len(head) == 1 and head[0]):
                hit = self._by_type.get((".".join(head[:-1]), head[-1]))
                if hit:
                    filtered = self._filter_targets(list(hit), curr_path)
                    return filtered[0] if len(filtered) == 1 else None
        return None
