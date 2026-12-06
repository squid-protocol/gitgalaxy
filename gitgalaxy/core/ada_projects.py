"""#10126: which of several files declaring one Ada unit a GNAT project compiles with the importer.

A repository may hold one unit many times (a `STM32.Device` per MCU, a `Last_Chance_Handler` per runtime). The
`.gpr` project files choose, by `Source_Dirs`. `pick` answers only when:

* at least one project's source closure (its own `Source_Dirs` plus those of every project it `with`s or
  `extends`) holds the importer's directory, and
* each such project is readable and holds exactly ONE of the candidates, the same one for all of them.

Everything else is no answer, so no edge (contract C8, never a guess). The closure over-approximates: every
`for Source_Dirs` statement counts, whatever `case` scenario it sits in, which can only add refusals. A project
is unreadable when its sources cannot be told from its text: a computed, `external` or absolute directory,
`package Naming`, excluded or listed source files, a missing `extends` or path-qualified `with`. A bare `with`
naming no file in the repo is an installed library.

Limit: only builds the repo's `.gpr` files describe are seen. A build defined elsewhere, or a project whose
unreadable directories would have held the importer, may compile another candidate.

`.gpr` files are not scanned source files, so they are read from disk under the scan root, all of them (a project
left out could be the one that disagrees), on the first unit the path leaves ambiguous.
"""

from __future__ import annotations

import os
import posixpath
import re
from typing import Any

from gitgalaxy.core.source_text import read_source

_MAX_MANIFEST_BYTES = 1_000_000
_MAX_PROJECTS = 2000
_MAX_DEPTH = 16
_COMMENT = re.compile(r'("[^"\n]*")|--[^\n]*')
_TOKEN = re.compile(r"\"[^\"\n]*\"|[A-Za-z_][\w.']*|:=|=>|\S")
# Attributes (and the package) that change which files are sources in ways `Source_Dirs` does not show.
_OPAQUE_ATTRIBUTES = frozenset(
    {
        "excluded_source_dirs",
        "excluded_source_files",
        "excluded_source_list_file",
        "locally_removed_files",
        "source_files",
        "source_list_file",
    }
)


class _Project:
    def __init__(self) -> None:
        self.dirs: set[tuple[str, bool]] = set()  # (scan-relative directory, recursive)
        self.refs: list[str] = []
        self.opaque = False


def _value(tokens: list[str], pos: int, variables: dict[str, list[list[str]]], depth: int) -> tuple[Any, int]:
    """The string or list of strings the GPR expression at `pos` gives, and where it ends. ValueError if unknown."""
    if depth > _MAX_DEPTH:
        raise ValueError("too deep")
    result: Any = None
    while True:
        token = tokens[pos] if pos < len(tokens) else ""
        term: Any
        if token.startswith('"'):
            term = token[1:-1]
        elif token == "(":
            term, pos = [], pos + 1
            while pos < len(tokens) and tokens[pos] != ")":
                item, pos = _value(tokens, pos, variables, depth + 1)
                term += item if isinstance(item, list) else [item]
                if pos < len(tokens) and tokens[pos] == ",":
                    pos += 1
            if pos >= len(tokens):
                raise ValueError("unclosed list")
        elif token.lower().endswith("'source_dirs"):
            term = []  # its directories are already in the closure (or in the union, for `Project'`)
        elif token.lower() == "project'project_dir":
            term = "./"
        else:
            assigned = variables.get(token.lower(), [])
            if not assigned or any(a != assigned[0] for a in assigned):
                raise ValueError(token)
            term, _ = _value(assigned[0], 0, variables, depth + 1)
        pos += 1
        if result is None:
            result = term
        elif isinstance(result, list):
            result = result + (term if isinstance(term, list) else [term])
        elif isinstance(term, str):
            result += term
        else:
            raise ValueError("string & list")
        if pos >= len(tokens) or tokens[pos] != "&":
            return result, pos
        pos += 1


def _parse(text: str, directory: str) -> _Project:
    tokens = _TOKEN.findall(_COMMENT.sub(lambda m: m.group(1) or " ", text))
    low = [t.lower() for t in tokens]
    project = _Project()
    variables: dict[str, list[list[str]]] = {}
    statements: list[int] = []  # where each `for Source_Dirs use` expression starts
    cases, unconditional, sourceless = 0, False, False

    def until_semicolon(start: int) -> list[str]:
        end = start
        while end < len(tokens) and tokens[end] != ";":
            end += 1
        return tokens[start:end]

    for i, word in enumerate(low):
        ahead = low[i + 1] if i + 1 < len(low) else ""
        if word == "case":
            cases += -1 if i and low[i - 1] == "end" else 1
        elif word in ("abstract", "aggregate") and ahead in ("project", "library"):
            sourceless = True
        elif word == "package" and ahead == "naming":
            project.opaque = True
        elif word == "for" and ahead in _OPAQUE_ATTRIBUTES:
            project.opaque = True
        elif word == "for" and ahead == "source_dirs":
            statements.append(i + 3)
            unconditional = unconditional or cases == 0
        elif word == ":=" and i:
            at = i - 3 if i >= 3 and tokens[i - 2] == ":" else i - 1
            variables.setdefault(low[at], []).append(until_semicolon(i + 1))
        elif word in ("with", "extends"):
            j = i + 2 if ahead == "all" else i + 1
            while j < len(tokens) and tokens[j].startswith('"'):
                name = tokens[j][1:-1].replace("\\", "/")
                name = name if name.lower().endswith(".gpr") else name + ".gpr"
                project.refs.append(f"{word}:{name}")
                j += 2 if j + 1 < len(tokens) and tokens[j + 1] == "," else 1

    written: list[str] = []
    for start in statements:
        try:
            value, _ = _value(until_semicolon(start), 0, variables, 0)
        except ValueError:
            project.opaque = True
            continue
        written += value if isinstance(value, list) else [value]
    # No statement outside a `case` leaves the default: the project's own directory.
    if not unconditional and not sourceless:
        written.append(".")
    for item in written:
        item = item.replace("\\", "/")
        recursive = item == "**" or item.endswith("/**")
        item = item[:-2] if recursive else item
        if item.startswith("/") or ":" in item or "*" in item:
            project.opaque = True
            continue
        path = posixpath.normpath(posixpath.join(directory, item or "."))
        project.dirs.add(("" if path == "." else path, recursive))
    return project


def _holds(dirs: set[tuple[str, bool]], path: str) -> bool:
    here = posixpath.dirname(path.replace("\\", "/"))
    return any(here == d or (recursive and (not d or here.startswith(d + "/"))) for d, recursive in dirs)


class AdaProjects:
    """The GNAT project files of one scan root (see the module docstring)."""

    def __init__(self, root: str | None) -> None:
        self._root = root
        self._closures: list[tuple[set[tuple[str, bool]], bool]] | None = None

    def pick(self, importer: str, candidates: list[str]) -> str | None:
        """The one candidate every project holding `importer` compiles, or None."""
        if self._closures is None:
            self._closures = self._read()
        picked: set[str] = set()
        for dirs, opaque in self._closures:
            if not _holds(dirs, importer):
                continue
            held = [c for c in candidates if _holds(dirs, c)]
            if opaque or len(held) != 1:
                return None
            picked.add(held[0])
        return picked.pop() if len(picked) == 1 else None

    def _read(self) -> list[tuple[set[tuple[str, bool]], bool]]:
        """(source directories, unreadable) of each project's closure; none at all if one file cannot be read."""
        if self._root is None:
            return []
        found: list[str] = []
        for here, subdirs, names in os.walk(self._root):
            subdirs[:] = sorted(d for d in subdirs if d != ".git")
            rel = os.path.relpath(here, self._root).replace(os.sep, "/")
            found += [
                posixpath.normpath(posixpath.join(rel, n)) for n in sorted(names) if n.lower().endswith(".gpr")
            ]
            if len(found) > _MAX_PROJECTS:
                return []
        projects: dict[str, _Project] = {}
        for path in found:
            disk = os.path.join(self._root, path)
            try:
                if os.path.getsize(disk) > _MAX_MANIFEST_BYTES:
                    return []
                projects[path] = _parse(read_source(disk).text, posixpath.dirname(path))
            except (OSError, UnicodeError, ValueError):
                return []

        basenames = {posixpath.basename(p).lower() for p in projects}
        edges: dict[str, list[str]] = {}
        for path, project in projects.items():
            edges[path] = []
            for ref in project.refs:
                kind, _, name = ref.partition(":")
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
                if target in projects:
                    edges[path].append(target)
                elif kind == "extends" or "/" in name or name.lower() in basenames:
                    project.opaque = True

        closures = []
        for path in projects:
            seen, queue = {path}, [path]
            while queue:
                for target in edges[queue.pop()]:
                    if target not in seen:
                        seen.add(target)
                        queue.append(target)
            dirs: set[tuple[str, bool]] = set().union(*(projects[p].dirs for p in seen))
            closures.append((dirs, any(projects[p].opaque for p in seen)))
        return closures
