"""MATLAB `import` stream masking and `+pkg` / `@Class` resolution.

MATLAB resolves `import` statements by package and class/function name on the
MATLAB path, never by arbitrary relative file paths:

* `+a/+b/C.m` defines `a.b.C` (a package function or `classdef`).
* `@C/C.m` (or `+a/@C/C.m`) defines class `C` (`a.C`); any other `@C/m.m` is an
  external method body of `C` and is not an importable unit of its own.
* `private/helper.m` is scoped to its parent directory and cannot be imported.
* `import a.b.C` resolves to `+a/+b/C.m`; `import C.member` (or `a.b.C.member`)
  imports a static method, constant property, or enumeration member of `C` and
  resolves to `C`'s class file (MATLAB has no nested `classdef` declarations, so
  the owning class is at most one segment up).
* `import a.b.*` names a package (Import Contract C7: a MATLAB `+pkg` folder has
  no package-object file of its own, so it draws no edge) UNLESS `a.b` is itself
  a class file (`ETS2.m`, `@Old/Old.m`, `+a/B.m`), whose static members it
  imports.
* Built-in external namespaces (`matlab.*`, `java.*`, `javax.*`, when the repo
  defines no `+matlab` / `+java` / `+javax` package) resolve to nothing.
"""

from __future__ import annotations

import collections
import posixpath
from typing import Any

_EXTERNAL_ROOTS = frozenset({"matlab", "java", "javax"})
_SOURCE_EXTS = frozenset({".m", ".mlx"})


def _is_test_path(path: str) -> bool:
    low = "/" + path.replace("\\", "/").lower()
    return any(x in low for x in ("/test/", "/tests/", "test/", "test_", "_test", ".spec.", ".test.", "tests/"))


def _nearest_tree(candidates: list[str], curr_path: str) -> str | None:
    here = curr_path.replace("\\", "/").split("/")[:-1]

    def shared(path: str) -> int:
        n = 0
        for a, b in zip(here, path.replace("\\", "/").split("/")[:-1], strict=False):
            if a != b:
                break
            n += 1
        return n

    ranked = sorted(((shared(c), c) for c in dict.fromkeys(candidates)), reverse=True)
    if ranked[0][0] == 0 or (len(ranked) > 1 and ranked[0][0] == ranked[1][0]):
        return None
    return ranked[0][1]


def blank_matlab_for_imports(content: str) -> str:
    """Blank MATLAB `%{ ... %}` block comments (with nesting), `%` line comments,
    and single-line `'...'` / `\"...\"` string literals, preserving byte/char
    offsets on every line and all newlines.

    In MATLAB, `%{` and `%}` only open/close a block comment when they appear
    alone on their line (optional spaces/tabs); `%{ text` is a single-line `%`
    comment. A `'` immediately after an identifier, digit, closing bracket/paren/
    brace, `.` (`.'`), or `'` (`A''`) is the transpose operator, not a string.
    """
    out: list[str] = []
    block_depth = 0
    for line in content.splitlines(keepends=True):
        if line.endswith("\r\n"):
            body, eol = line[:-2], "\r\n"
        elif line.endswith("\n"):
            body, eol = line[:-1], "\n"
        else:
            body, eol = line, ""

        stripped = body.strip(" \t")
        if block_depth > 0:
            if stripped == "%{":
                block_depth += 1
            elif stripped == "%}":
                block_depth -= 1
            out.append(" " * len(body) + eol)
            continue

        if stripped == "%{":
            block_depth = 1
            out.append(" " * len(body) + eol)
            continue

        if "%" not in body and "'" not in body and '"' not in body:
            out.append(line)
            continue

        chars: list[str] = []
        i = 0
        n = len(body)
        while i < n:
            ch = body[i]
            if ch == "%":
                chars.append(" " * (n - i))
                break
            if ch == '"':
                chars.append(" ")
                i += 1
                while i < n:
                    if body[i] == '"':
                        if i + 1 < n and body[i + 1] == '"':
                            chars.append("  ")
                            i += 2
                            continue
                        chars.append(" ")
                        i += 1
                        break
                    chars.append(" ")
                    i += 1
                continue
            if ch == "'":
                prev = body[i - 1] if i > 0 else ""
                if prev and (prev.isalnum() or prev in "_)]}.'"):
                    chars.append("'")
                    i += 1
                    continue
                chars.append(" ")
                i += 1
                while i < n:
                    if body[i] == "'":
                        if i + 1 < n and body[i + 1] == "'":
                            chars.append("  ")
                            i += 2
                            continue
                        chars.append(" ")
                        i += 1
                        break
                    chars.append(" ")
                    i += 1
                continue
            chars.append(ch)
            i += 1
        out.append("".join(chars) + eol)
    return "".join(out)


class MatlabPackages:
    """Resolves MATLAB `import` tokens over one scan's files."""

    def __init__(self, files: list[dict[str, Any]]) -> None:
        self._index: dict[tuple[str, ...], list[str]] = collections.defaultdict(list)
        self._pkg_roots: set[str] = set()
        for f in files:
            if str(f.get("lang_id", "")).lower() != "matlab" or not f.get("path"):
                continue
            orig_path = f["path"]
            norm = orig_path.replace("\\", "/")
            stem, ext = posixpath.splitext(posixpath.basename(norm))
            if ext.lower() not in _SOURCE_EXTS or not stem:
                continue
            dirs = norm.split("/")[:-1]
            if dirs and dirs[-1] == "private":
                continue
            if dirs and dirs[-1].startswith("@"):
                if dirs[-1][1:] != stem:
                    continue
                dirs = dirs[:-1]
            if any(d == "private" or d.startswith("@") for d in dirs):
                continue
            pkg: list[str] = []
            for d in reversed(dirs):
                if not (d.startswith("+") and len(d) > 1):
                    break
                pkg.insert(0, d[1:])
            if pkg:
                self._pkg_roots.add(pkg[0])
            bucket = self._index[(*pkg, stem)]
            if orig_path not in bucket:
                bucket.append(orig_path)

    def resolve(self, token: str, curr_path: str) -> str | None:
        """The one MATLAB file `token` imports from `curr_path`, or None."""
        parts = token.strip().split(".")
        wildcard = len(parts) >= 2 and parts[-1] == "*"
        if wildcard:
            parts = parts[:-1]
        if not parts or not all(p.isidentifier() for p in parts):
            return None
        if (wildcard or len(parts) >= 2) and parts[0] in _EXTERNAL_ROOTS and parts[0] not in self._pkg_roots:
            return None

        if wildcard:
            cands = list(self._index.get(tuple(parts), ()))
        else:
            cands = list(self._index.get(tuple(parts), ()))
            if not cands and len(parts) >= 2:
                cands = list(self._index.get(tuple(parts[:-1]), ()))

        cands = [c for c in cands if c != curr_path]
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        if not _is_test_path(curr_path):
            non_test = [c for c in cands if not _is_test_path(c)]
            if non_test:
                cands = non_test
                if len(cands) == 1:
                    return cands[0]
        return _nearest_tree(cands, curr_path)
