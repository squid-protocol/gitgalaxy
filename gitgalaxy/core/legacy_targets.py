# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Call targets of Ada, Fortran and PL/I that one file cannot name (#10713, #10711).

The detector's per-file passes (ada_calls.py, fortran_calls.py, pli_calls.py) record what a unit writes; this module
reads it against the import graph and the other files. It answers only what the language's own visibility rules
prove, and says so when a name turns out to be data.
"""

from collections.abc import Callable, Iterable
from typing import Any, NamedTuple

from gitgalaxy.core.ada_calls import ADA_USED
from gitgalaxy.core.pli_calls import PLI_REFERENCES

_HOPS = 4  # `extends`, component and re-export chains are followed this far


class Target(NamedTuple):
    step: str  # a call_resolver step
    definition: Any | None


Lookup = Callable[[str], Iterable[Any]]  # a name -> its definitions, any case


def _stem(path: str) -> str:
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[0].casefold()


def _dir(path: str) -> str:
    return path.rpartition("/")[0]


# ------------------------------------------------------------------------------------------------ Ada


class AdaUnits:
    """Ada library units by file name: the unit `A.B` is `a-b.ads` / `a-b.adb` (GNAT's default naming)."""

    def __init__(self, paths: Iterable[str], imports: dict[str, set[str]]) -> None:
        self.imports = imports
        self.files: dict[str, list[str]] = {}
        for path in paths:
            self.files.setdefault(_stem(path), []).append(path)

    def visible(self, path: str) -> set[str]:
        """The files whose units `path` sees (RM 10.1.2, 10.1.6): what it, its own spec and its parents' specs name in
        a `with`, and the parents themselves."""
        return self.imports.get(path, set()) | self._inherited(path)

    def _inherited(self, path: str) -> set[str]:
        """The part of `visible` that `path` does not write itself."""
        stem = _stem(path)
        seen: set[str] = set()
        for own in self.files.get(stem, ()):
            if own != path and _dir(own) == _dir(path):
                seen |= self.imports.get(own, set())
        parts = stem.split("-")
        for n in range(1, len(parts)):
            for parent in self.files.get("-".join(parts[:n]), ()):
                seen |= {parent} | self.imports.get(parent, set())
        return seen

    def hidden(self, path: str, target: str, name: str, facts: dict[str, str]) -> bool:
        """Whether a bare `name` of `path` cannot be the subprogram of `target` (RM 8.4): the file names that unit in
        its own `with` and in no `use`. A `with` its spec or a parent repeats may have a `use` there, so it proves
        nothing."""
        used = facts.get(ADA_USED)
        unit = _stem(target)
        if used is None or unit == _stem(path) or _stem(path).startswith(unit + "-"):
            return False
        words = used.split()
        if "=" + name.casefold() in words or any((w + ".").replace(".", "-").startswith(unit + "-") for w in words):
            return False
        return unit in {_stem(p) for p in self.imports.get(path, ())} - {_stem(p) for p in self._inherited(path)}

    def call(self, defs: Iterable[Any], path: str, visible: set[str], qualifier: str) -> Target | None:
        """`Pkg.Name (..)`: the subprogram of the unit `Pkg` names; None when no visible unit has that name (the prefix
        is then an object, or a package the scan does not hold)."""
        parts = qualifier.casefold().split(".")
        own = _stem(path).split("-")
        # `B.Name` in a unit of the family of `A` may name the child `A.B`
        for scope in ([], *(own[:n] for n in range(len(own), 0, -1))):
            for n in range(len(parts), 0, -1):
                unit = "-".join([*scope, *parts[:n]])
                specs = [p for p in visible if _stem(p) == unit]
                if not specs and unit != _stem(path):
                    continue
                homes = {_dir(p) for p in specs} or {_dir(path)}
                held = [d for d in defs if d.kind == "function" and _stem(d.path) == unit]
                near = [d for d in held if _dir(d.path) in homes] or held
                files = {d.path for d in near}
                bodies = {p for p in files if not p.casefold().endswith(".ads")} or files
                if not files:
                    return Target("none", None)
                if len(bodies) > 1:
                    return Target("tie", None)
                found = next(d for d in near if d.path in bodies)
                return Target("file" if found.path == path else "import", found)
        return None


# ------------------------------------------------------------------------------------------------ Fortran


class FortranNames:
    """What each module and derived type of the scan holds (`fortran_calls.fortran_type_facts`)."""

    def __init__(self, parsed_files: list[dict[str, Any]], imports: dict[str, set[str]], lookup: Lookup) -> None:
        self.imports, self.lookup = imports, lookup
        self.holders: dict[str, list[tuple[str, dict[str, str]]]] = {}
        for f in parsed_files:
            if str(f.get("lang_id", "")).lower() == "fortran":
                for cls in f.get("classes") or ():
                    row = (str(f.get("path", "")), cls.get("field_types") or {})
                    self.holders.setdefault(str(cls.get("name") or "").casefold(), []).append(row)

    @staticmethod
    def uses(facts: dict[str, str]) -> list[tuple[str, bool, dict[str, str]]]:
        """(module, only the names listed, local name -> the module's name)."""
        out = []
        for item in filter(None, str(facts.get("@use") or "").split(";")):
            module, mode, *names = item.split("|")
            out.append((module, mode == "only", dict(n.split("=", 1) for n in names if "=" in n)))
        return out

    def _holder(self, name: str, path: str, seen: set[str]) -> tuple[str, dict[str, str]] | None:
        rows = self.holders.get(name, [])
        for near in (
            [r for r in rows if r[0] == path],
            [r for r in rows if r[0] in seen],
            rows,
        ):
            if near:
                return near[0] if len({p for p, _ in near}) == 1 else None
        return None

    def _member(self, holder: tuple[str, dict[str, str]] | None, name: str) -> tuple[str, str] | None:
        """(file, value) of a component or `%binding`, on the type or a type it extends."""
        for _ in range(_HOPS):
            if holder is None:
                return None
            path, held = holder
            value = held.get(name)
            if value is not None:
                if value.startswith("%") and value != name:  # a generic with one specific binding
                    name = value
                    continue
                return path, value
            if "<" not in held:
                return None
            holder = self._holder(held["<"], path, self.imports.get(path, set()))
        return None

    def bound(self, path: str, facts: dict[str, str], chains: str, name: str) -> Target | None:
        """`call obj%name`: the procedure the declared type of each `obj` binds `name` to, when they agree."""
        seen = self.imports.get(path, set())
        found: dict[tuple[str, int], Any] = {}
        for chain in chains.split():
            first, *components = chain.split(".")
            if first.startswith("?"):  # an object of a module the unit uses
                kinds = {
                    held[1].get(names.get(first[1:], first[1:]))
                    for module, only, names in self.uses(facts)
                    if not only or first[1:] in names
                    for held in self.holders.get(module, ())
                } - {None, "()"}
                if len(kinds) != 1:
                    return None
                first = str(kinds.pop())
            holder = self._holder(first, path, seen)
            for component in components:
                member = self._member(holder, component)
                if member is None or member[1] == "()":
                    return None
                holder = self._holder(member[1], member[0], self.imports.get(member[0], set()))
            binding = self._member(holder, "%" + name)
            if binding is None:
                return None
            runs = [d for d in self.lookup(binding[1]) if d.path == binding[0] and d.kind == "function"]
            if not runs:
                return None
            found[(runs[0].path, runs[0].line)] = runs[0]
        return Target("typed", next(iter(found.values()))) if len(found) == 1 else None

    def imported(self, facts: dict[str, str], name: str) -> Target | None:
        """A name of a `use`: `Target("data", None)` for an array of the module, the procedure a rename stands for, or
        None when the `use` says nothing of its own about it."""
        for module, only, names in self.uses(facts):
            if only and name not in names:
                continue
            remote = names.get(name, name)
            rows = self.holders.get(module, [])
            if any(held.get(remote) == "()" for _, held in rows):
                return Target("data", None)
            if remote == name:
                continue
            files = {p for p, _ in rows}
            for _ in range(_HOPS):  # the module itself, then the modules it re-exports
                homes = {d.path: d for d in self.lookup(remote) if d.path in files and d.kind == "function"}
                if homes:
                    return Target("import", next(iter(homes.values()))) if len(homes) == 1 else Target("tie", None)
                files = {q for p in files for q in self.imports.get(p, ())}
            return Target("none", None)
        return None


def fortran_targets(func: dict[str, Any], path: str, names: FortranNames) -> dict[str, Target]:
    """callee -> its proven target. Drops the array elements from `calls_out_to` and adds the bound functions."""
    facts = func.get("calls_out_receiver_types") or {}
    if not facts:
        return {}
    calls: list[str] = func.get("calls_out_to") or []
    proven: dict[str, Target] = {}
    kept = []
    for callee in calls:
        name = callee.casefold()
        target = names.imported(facts, name)
        chains = facts.get("@bound:" + name)
        if chains is not None:
            target = names.bound(path, facts, chains, name) or target or Target("none", None)
        if target is not None:
            if target.step == "data":
                continue
            proven[callee] = target
        kept.append(callee)
    for key, chains in facts.items():
        if key.startswith("@boundref:"):
            name = key.partition(":")[2]
            target = names.bound(path, facts, chains, name)
            if target is not None and name not in (c.casefold() for c in kept):
                kept.append(name)
                proven[name] = target
    func["calls_out_to"] = kept
    return proven


# ------------------------------------------------------------------------------------------------ PL/I


class PliCompilations:
    """Which PL/I files are compiled together: `%INCLUDE` pastes a member, so members of one program see each other."""

    def __init__(self, paths: Iterable[str], imports: dict[str, set[str]]) -> None:
        self.imports = imports
        self.includers: dict[str, set[str]] = {}
        members = set(paths)
        for src in members:
            for dst in imports.get(src, ()):
                self.includers.setdefault(dst, set()).add(src)
        self._memo: dict[str, frozenset[str]] = {}

    @staticmethod
    def _reach(start: str, edges: dict[str, set[str]]) -> set[str]:
        seen, todo = {start}, [start]
        while todo:
            for nxt in edges.get(todo.pop(), ()):
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
        return seen

    def together(self, path: str) -> frozenset[str]:
        """Every file some program compiles together with `path`."""
        if path not in self._memo:
            programs = [p for p in self._reach(path, self.includers) if not self.includers.get(p)] or [path]
            self._memo[path] = frozenset(q for p in programs for q in self._reach(p, self.imports))
        return self._memo[path]


def pli_targets(func: dict[str, Any], path: str, units: PliCompilations, lookup: Lookup) -> dict[str, Target]:
    """callee -> the procedure of another member it names. Consumes the unit's `PLI_REFERENCES`."""
    facts = func.get("calls_out_receiver_types") or {}
    names = str(facts.pop(PLI_REFERENCES, "")).split()
    proven: dict[str, Target] = {}
    for name in names:
        defs = [d for d in lookup(name) if d.kind == "function" and d.path != path]
        if not defs:
            continue
        together = units.together(path)
        homes = {d.path: d for d in defs if d.path in together}
        if len(homes) == 1:
            proven[name] = Target("import", next(iter(homes.values())))
            func.setdefault("calls_out_to", []).append(name)
            func.setdefault("calls_out_qualifiers", {})[name] = [""]
    return proven
