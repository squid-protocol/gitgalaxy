"""#3789: a JS/TS package importing ITSELF by its published name (`from "zod/v4"` inside zod).

The import graph treats a bare specifier as an npm package outside the repository, so a
package's own tests, examples and docs, which import it by name, drew no edge to its source.
Node resolves that spelling through the nearest `package.json`: its `name`, then its `exports`
map (the "self-referencing a package using its name" rule). This module reads exactly that and
nothing more: the nearest package.json's `name`, and the file its `exports` (or, with none,
`main` / `module` / the subpath itself) declares for the subpath. It guesses nothing beyond what
the manifest says: a specifier naming another package, a subpath the manifest does not export,
or a target that is not a scanned file resolves to nothing.

The same manifest's `imports` map names a package's private `#alias` specifiers (#10124).

Workspace packages (one package importing a SIBLING by name) are a different lookup and are
not handled here.
"""

import glob
import json
import os
import posixpath
from collections.abc import Iterator
from typing import Any

from gitgalaxy.core.source_text import read_source

_MAX_MANIFEST_BYTES = 1_000_000
_MAX_DEPTH = 6  # nesting of `exports` conditions followed
_MAX_TARGETS = 24  # candidate files tried per specifier


class Package:
    """One package.json: where it lives, its name and the fields that map a subpath to a file."""

    __slots__ = ("dir", "exports", "has_exports", "imports", "main", "name")

    def __init__(self, directory: str, manifest: dict[str, Any]) -> None:
        self.dir = directory
        name = manifest.get("name")
        self.name = name if isinstance(name, str) else ""
        self.has_exports = "exports" in manifest
        self.exports = manifest.get("exports")
        imports = manifest.get("imports")
        self.imports: dict[str, Any] = imports if isinstance(imports, dict) else {}
        self.main = [
            v if v.startswith("./") else "./" + v
            for v in (manifest.get("module"), manifest.get("main"))
            if isinstance(v, str) and v and not v.startswith(("/", ".."))
        ]


def owning_package(root: str, directory: str, cache: dict[str, Package | None]) -> Package | None:
    """The package whose package.json is nearest at or above `directory` (a scan-relative,
    slash-separated path), or None. Parsed once per directory, so the walk is bounded by the
    repository's depth and each manifest is read once."""
    walked: list[str] = []
    found: Package | None = None
    current = directory.strip("/")
    while True:
        if current in cache:
            found = cache[current]
            break
        walked.append(current)
        manifest = os.path.join(root, current, "package.json")
        try:
            if os.path.isfile(manifest) and os.path.getsize(manifest) <= _MAX_MANIFEST_BYTES:
                data = json.loads(read_source(manifest).text)
                if isinstance(data, dict):
                    found = Package(current, data)
                    break
        except (OSError, ValueError):
            # Best-effort lookup: an unreadable or malformed package.json means "no owning package at this level"; keep walking upward.
            pass
        if not current:
            break
        current = posixpath.dirname(current)
    for d in walked:
        cache[d] = found
    return found


def _leaves(value: Any, depth: int = 0) -> Iterator[str]:
    """Every string target of an `exports` value, in declaration order (conditions, arrays)."""
    if isinstance(value, str):
        yield value
    elif depth < _MAX_DEPTH and isinstance(value, list):
        for item in value:
            yield from _leaves(item, depth + 1)
    elif depth < _MAX_DEPTH and isinstance(value, dict):
        for item in value.values():
            yield from _leaves(item, depth + 1)


def export_targets(pkg: Package, subpath: str) -> list[str]:
    """The package-relative targets (`./src/v4/index.ts`) the manifest declares for `subpath`
    (`.` or `./v4`), in declaration order. With no `exports` field the subpath is itself the
    path, and `.` is `module` / `main`."""
    if not pkg.has_exports:
        if subpath == ".":
            return pkg.main or ["./index"]
        return [subpath]
    exports = pkg.exports
    if isinstance(exports, dict) and any(k.startswith(".") for k in exports):
        return _map_targets(exports, subpath) or []
    # a bare string / array / conditions object is the "." export
    return list(_leaves(exports))[:_MAX_TARGETS] if subpath == "." else []


def import_targets(pkg: Package, specifier: str) -> list[str] | None:
    """#10124: the targets the manifest's `imports` map declares for a `#alias` specifier (a file in the
    package, `./src/x.js`, or another package's name), or None when no key declares it."""
    return _map_targets(pkg.imports, specifier)


def _map_targets(table: dict[str, Any], subpath: str) -> list[str] | None:
    """The targets an `exports` / `imports` table declares for `subpath`: its exact key, else the
    longest `prefix*` pattern that matches. None when no key matches."""
    if subpath in table and "*" not in subpath:
        return list(_leaves(table[subpath]))[:_MAX_TARGETS]
    best: tuple[str, str] | None = None
    for key in table:
        head, star, tail = key.partition("*")
        if (
            star
            and "*" not in tail
            and subpath.startswith(head)
            and subpath.endswith(tail)
            and len(subpath) >= len(head) + len(tail)
            and (best is None or len(head) > len(best[0]))
        ):
            best = (head, key)
    if best is None:
        return None
    head, key = best
    tail = key.partition("*")[2]
    matched = subpath[len(head) : len(subpath) - len(tail)]
    return [leaf.replace("*", matched) for leaf in _leaves(table[key])][:_MAX_TARGETS]


def split_specifier(specifier: str) -> tuple[str, str]:
    """`zod/v4/core` -> (`zod`, `./v4/core`); `@scope/pkg/x` -> (`@scope/pkg`, `./x`)."""
    parts = specifier.split("/")
    cut = 2 if specifier.startswith("@") else 1
    name = "/".join(parts[:cut])
    rest = "/".join(parts[cut:])
    return name, "./" + rest if rest else "."


_MAX_WORKSPACE_PACKAGES = 500


def workspace_packages(root: str) -> dict[str, Package]:
    """#4254: Map each workspace package's `name` to its `Package` from `<root>/package.json`'s `workspaces`."""
    manifest_path = os.path.join(root, "package.json")
    try:
        if not os.path.isfile(manifest_path) or os.path.getsize(manifest_path) > _MAX_MANIFEST_BYTES:
            return {}
        data = json.loads(read_source(manifest_path).text)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    raw_ws = data.get("workspaces")
    if isinstance(raw_ws, dict):
        raw_ws = raw_ws.get("packages")
    if not isinstance(raw_ws, list):
        return {}
    positives = [
        p.strip().rstrip("/") for p in raw_ws if isinstance(p, str) and p.strip() and not p.strip().startswith("!")
    ]
    negatives = [
        p.strip()[1:].strip().rstrip("/")
        for p in raw_ws
        if isinstance(p, str) and p.strip().startswith("!") and len(p.strip()) > 1
    ]
    if not positives:
        return {}

    excluded_dirs: set[str] = set()
    for neg in negatives:
        for hit in glob.iglob(os.path.join(root, neg), recursive=True):
            excluded_dirs.add(os.path.normpath(hit))

    seen_dirs: set[str] = set()
    by_name: dict[str, Package | None] = {}
    for pat in positives:
        for hit in sorted(glob.iglob(os.path.join(root, pat), recursive=True)):
            norm_hit = os.path.normpath(hit)
            if norm_hit in excluded_dirs or norm_hit in seen_dirs or not os.path.isdir(norm_hit):
                continue
            rel = os.path.relpath(norm_hit, root).replace(os.sep, "/")
            if rel == "." or any(seg in ("node_modules", ".git") or seg.startswith(".") for seg in rel.split("/")):
                continue
            seen_dirs.add(norm_hit)
            pkg_json = os.path.join(norm_hit, "package.json")
            try:
                if not os.path.isfile(pkg_json) or os.path.getsize(pkg_json) > _MAX_MANIFEST_BYTES:
                    continue
                pkg_data = json.loads(read_source(pkg_json).text)
            except (OSError, ValueError):
                continue
            if not isinstance(pkg_data, dict):
                continue
            pkg = Package(rel, pkg_data)
            if not pkg.name:
                continue
            if pkg.name in by_name:
                by_name[pkg.name] = None  # ambiguous duplicate workspace package name
            else:
                by_name[pkg.name] = pkg
            if len(seen_dirs) >= _MAX_WORKSPACE_PACKAGES:
                break
        if len(seen_dirs) >= _MAX_WORKSPACE_PACKAGES:
            break
    return {name: pkg for name, pkg in by_name.items() if pkg is not None}
