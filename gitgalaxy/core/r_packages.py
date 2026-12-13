"""#10126 (import contract, R exception): the files of an R package a `library(pkg)` names.

An R package is its folder: `library(pkg)` of a package held in the repository depends on every `R/*.R` file of
that package, so each is a target (owner decision 2026-12-04, #3799). The package name is the `Package:` field of
its `DESCRIPTION`, which is not a scanned source file, so it is read from disk under the scan root, only for the
directories above a scanned R file, and on the first R import.

Several packages may declare one name (test fixtures): the one holding the importer wins, and with none holding
it the statement picks a package only when the repository has exactly one of that name. Otherwise there is no
edge (never a guess).
"""

from __future__ import annotations

import os
import posixpath
import re

from gitgalaxy.core.source_text import read_source

_PACKAGE = re.compile(r"^Package:[ \t]*(\S+)", re.M)


class RPackages:
    def __init__(self, root: str | None) -> None:
        self._root = root
        self._by_name: dict[str, dict[str, list[str]]] | None = None

    def targets(self, name: str, importer: str, paths: list[str]) -> list[str]:
        """The `R/*.R` files of the package `name` the importer's statement names; [] when none is chosen."""
        if self._by_name is None:
            self._by_name = self._read(paths)
        dirs = self._by_name.get(name, {})
        here = importer.replace("\\", "/")
        own = [d for d in dirs if not d or here.startswith(d + "/")]
        if own:
            return dirs[max(own, key=len)]
        return next(iter(dirs.values())) if len(dirs) == 1 else []

    def _read(self, paths: list[str]) -> dict[str, dict[str, list[str]]]:
        if self._root is None:
            return {}
        # every directory above a scanned R file may be a package root; its `R/*.R` files (possibly none) are targets
        files: dict[str, list[str]] = {}
        for p in sorted(paths):
            norm = p.replace("\\", "/")
            if not norm.lower().endswith(".r") or "/vendor/" in f"/{norm}":
                continue
            head = posixpath.dirname(norm)
            while True:
                files.setdefault(head, [])
                if not head:
                    break
                head = posixpath.dirname(head)
            parent, leaf = posixpath.split(posixpath.dirname(norm))
            if leaf == "R":
                files[parent].append(p)
        found: dict[str, dict[str, list[str]]] = {}
        for pdir, members in sorted(files.items()):
            try:
                text = read_source(os.path.join(self._root, pdir, "DESCRIPTION")).text
            except OSError:
                continue
            m = _PACKAGE.search(text)
            if m:
                found.setdefault(m.group(1), {})[pdir] = members
        return found
