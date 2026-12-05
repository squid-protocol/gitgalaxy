# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""F# `open` resolution by declared module and type name (#10126).

F# never finds an `open` by file name: `open A.B` names a namespace or a module
that some compiled file declares, whatever that file is called.

* An `open` of a module is an edge to the file declaring it (`module A.B` at the
  top of a file, or a nested `module B =`). The name is tried as written, under
  the enclosing namespaces and modules, and under what was opened earlier in
  scope; `global.` pins it to the name as written.
* An `open` of a namespace (the repo's or an external one) draws no edge: a
  namespace has no file of its own (Import Contract C7).
* `open type N.T` is an edge to the file declaring the type `T` in `N`.
* A signature file and its implementation (`X.fsi`, `X.fs`) are one target, the
  `.fs`. A name that several other files declare draws no edge, and neither does
  one the importing file declares itself.

Nothing here falls back to a search by file name. Comments and string literals
are blanked first, so an `open` written inside one is not read.
"""

from __future__ import annotations

import collections
import os
import re
from typing import Any

from gitgalaxy.core import literal_shields
from gitgalaxy.core.csharp_namespaces import _is_test_path
from gitgalaxy.core.source_text import read_source

_GAP = "[ " + chr(92) + "t]"
_PART = "|".join(["``[^`" + chr(92) + "n]+``", r"[^\W\d][\w']*"])
_NAME = "(?:" + _PART + ")" + r"(?:\." + "(?:" + _PART + ")){0,64}"
# attributes `[<...>]` and access words may stand between a keyword and its name
# an attribute ends at its first `>]`: a body that could run past one backtracks exponentially
_ATTR_BODY = "(?:" + "|".join([r"[^>\n]", r">(?!\])"]) + "){0,400}"
_ATTRS = "(?:" + r"\[<" + _ATTR_BODY + r">\]" + _GAP + "*)*"
_MODS = "(?:(?:" + "|".join(["rec", "private", "internal", "public"]) + ")" + _GAP + "+)*"
_KINDS = "|".join(["namespace", "module", "type", "and", "open"])
_LINE_RE = re.compile(
    "".join(
        [
            "^(?P<indent>" + _GAP + "*)" + _ATTRS,
            "(?P<kind>" + _KINDS + ")" + _GAP + "+",
            "(?P<typed>type" + _GAP + "+)?",
            _ATTRS + _MODS,
            "(?P<name>" + _NAME + ")",
            r"(?P<rest>[^\n]*)",
        ]
    ),
    re.M,
)
# `module A = B.C` abbreviates a module; it declares none.
# matched against the stripped right-hand side
_ABBREVIATION_RE = re.compile(r"(?!(?:begin|struct|sig)\b)" + _NAME)


def parse_fsharp_file(content: str) -> dict[str, Any]:
    """What one file declares and opens.

    Returns `modules`, `types` and `namespaces` (sets of dotted full names) and
    `opens`: `(written_name, is_type, is_global, enclosing_name, earlier_opens)`
    in source order, `earlier_opens` being the indexes of the opens in scope.
    """
    modules: set[str] = set()
    types: set[str] = set()
    namespaces: set[str] = set()
    opens: list[tuple[str, bool, bool, str, tuple[int, ...]]] = []
    top = ""
    stack: list[tuple[int, str]] = []  # the nested modules around the line: (indent, full name)
    in_scope: list[tuple[int, int]] = []  # (indent, index into `opens`)
    for m in _LINE_RE.finditer(literal_shields.shield_literals(content, "fsharp")):
        indent, kind = len(m.group("indent")), m.group("kind")
        name = m.group("name").replace("`", "")
        rest = m.group("rest")
        if kind == "namespace":
            top, stack, in_scope = "" if name == "global" else name, [], []
            namespaces.add(top)
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        in_scope = [item for item in in_scope if item[0] <= indent]
        outer = stack[-1][1] if stack else top
        if kind == "open":
            is_global = name.startswith("global.")
            written = name[len("global.") :] if is_global else name
            earlier = tuple(index for _, index in in_scope)
            in_scope.append((indent, len(opens)))
            opens.append((written, bool(m.group("typed")), is_global, outer, earlier))
            continue
        if kind == "and" and not name[:1].isupper():
            continue
        full = f"{outer}.{name}" if outer else name
        if kind != "module":
            types.add(full)
            continue
        before, equals, after = rest.partition("=")
        if before.strip():
            continue
        if not equals:  # the file's own top-level module
            modules.add(full)
            top, stack, in_scope = full, [], []
        elif not _ABBREVIATION_RE.fullmatch(after.strip(" \t\r")):
            modules.add(full)
            stack.append((indent, full))
    return {"modules": modules, "types": types, "namespaces": namespaces, "opens": opens}


def _prefixes(name: str) -> list[str]:
    parts = name.split(".")
    return [".".join(parts[:i]) for i in range(len(parts), 0, -1)] if name else []


class FSharpModules:
    """Resolves F# `open` declarations over one scan's files."""

    def __init__(self, files: list[dict[str, Any]], root: str | None) -> None:
        self._modules: dict[str, set[str]] = collections.defaultdict(set)
        self._types: dict[str, set[str]] = collections.defaultdict(set)
        self._known: set[str] = set()  # names an `open` can put in scope: modules and namespaces
        self._opens: dict[str, list[tuple[str, bool, bool, str, tuple[int, ...]]]] = {}
        self._targets: dict[str, dict[str, set[str | None]]] = {}
        for f in files:
            path = f.get("path")
            if not path or str(f.get("lang_id", "")).lower() != "fsharp":
                continue
            text = self._read(f, str(path), root)
            if text is None:
                continue
            parsed = parse_fsharp_file(text)
            self._opens[path] = parsed["opens"]
            for name in parsed["modules"]:
                self._modules[name].add(path)
                self._known.update(_prefixes(name))  # `module A.B` puts `A` in reach too
            for name in parsed["types"]:
                self._types[name].add(path)
            for name in parsed["namespaces"]:
                self._known.update(_prefixes(name))

    @staticmethod
    def _read(f: dict[str, Any], path: str, root: str | None) -> str | None:
        inline = f.get("content")
        if isinstance(inline, str):
            return inline
        if root is None:
            return None
        disk = os.path.join(root, path)
        try:
            return read_source(disk).text if os.path.isfile(disk) else None
        except (OSError, UnicodeError, ValueError):
            return None

    def _one_target(self, hits: set[str], curr_path: str) -> str | None:
        """The one file `hits` stand for, or None: nothing, the importer's own, or several."""
        if curr_path in hits:
            return None
        if not _is_test_path(curr_path):
            hits = {h for h in hits if not _is_test_path(h)} or hits
        implemented = {os.path.splitext(h)[0] for h in hits if h.lower().endswith(".fs")}
        left = [h for h in hits if not (h.lower().endswith(".fsi") and os.path.splitext(h)[0] in implemented)]
        return left[0] if len(left) == 1 else None

    def _file_targets(self, curr_path: str) -> dict[str, set[str | None]]:
        """Each `open` of `curr_path`, keyed by its written name, with the file(s) it names."""
        out: dict[str, set[str | None]] = collections.defaultdict(set)
        opened: list[list[str]] = []  # per `open`, the full names it puts in scope
        for written, is_type, is_global, enclosing, earlier in self._opens.get(curr_path, ()):
            candidates = [written]
            if not is_global:
                candidates += [f"{prefix}.{written}" for prefix in _prefixes(enclosing)]
                candidates += [f"{full}.{written}" for i in earlier for full in opened[i]]
            opened.append([] if is_type else [c for c in dict.fromkeys(candidates) if c in self._known])
            index = self._types if is_type else self._modules
            hits = set().union(*(index.get(c, set()) for c in candidates))
            out[written].add(self._one_target(hits, curr_path))
        return out

    def resolve_token(self, token: str, curr_path: str) -> str | None:
        """The file the `open` of `token` in `curr_path` names, or None. An `open` that is
        only text in a comment or string, or two opens of one name that disagree, are None."""
        if curr_path not in self._targets:
            self._targets[curr_path] = self._file_targets(curr_path)
        written = token.removeprefix("global.")
        targets = self._targets[curr_path].get(written, set()) - {None}
        return next(iter(targets)) if len(targets) == 1 else None
