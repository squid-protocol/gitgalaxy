"""#10715: the file a Dart `package:` URI names, by the `name:` of each `pubspec.yaml`.

`package:<name>/<path>` is `<root of package name>/lib/<path>`, and the package's root is the
directory whose `pubspec.yaml` declares that name, whatever the directory is called. Matching
`<name>/lib/<path>` as a path tail missed a file importing its own package (the scan root is the
package) and every package in a directory not named after it.

* A name a scanned pubspec declares is that one file or no file.
* Two packages of one name (example apps): only the one holding the importer is known to be
  meant; an importer outside all of them draws no edge.
* A name no scanned pubspec declares is left to the caller's path-tail lookup.

`pubspec.yaml` is not a scanned source file, so it is read from disk, only in directories that
hold a scanned `.dart` file or sit above one, and only its top-level `name:` line.
"""

from __future__ import annotations

import os
import posixpath
import re
from typing import Any

from gitgalaxy.core.source_text import read_source

_MAX_MANIFEST_BYTES = 1_000_000
_NAME_LINE = re.compile(r"^name:[ \t]{1,16}([\"']?)([A-Za-z_]\w{0,127})\1[ \t]{0,16}(?:#[^\n]{0,400})?\r?$", re.M)


def parse_pubspec_name(text: str) -> str | None:
    """The package name a pubspec.yaml declares, or None."""
    m = _NAME_LINE.search(text)
    return m.group(2) if m else None


class DartPackages:
    """Resolves `package:` URIs over one scan's files (see the module docstring)."""

    def __init__(self, files: list[dict[str, Any]], by_norm_path: dict[str, str], root: str | None) -> None:
        self._by_norm_path = by_norm_path
        dirs: set[str] = set()
        for f in files:
            if str(f.get("lang_id", "")).lower() != "dart" or not f.get("path"):
                continue
            d = posixpath.dirname(f["path"].replace("\\", "/"))
            while d not in dirs:
                dirs.add(d)
                d = posixpath.dirname(d)
        # package name -> the scan-relative directories declaring it
        self._roots: dict[str, list[str]] = {}
        if root is None:
            return
        for d in sorted(dirs):
            name = self._read_name(os.path.join(root, d, "pubspec.yaml"))
            if name:
                self._roots.setdefault(name, []).append(d)

    @staticmethod
    def _read_name(path: str) -> str | None:
        try:
            if not os.path.isfile(path) or os.path.getsize(path) > _MAX_MANIFEST_BYTES:
                return None
            return parse_pubspec_name(read_source(path).text)
        except (OSError, UnicodeError, ValueError):
            return None

    def declares(self, name: str) -> bool:
        """Whether a scanned pubspec declares package `name`."""
        return name in self._roots

    def resolve(self, name: str, rest: str, curr_path: str) -> str | None:
        """The file `package:<name>/<rest>` names for the importer `curr_path`, or None."""
        roots = self._roots.get(name, [])
        if len(roots) > 1:
            here = curr_path.replace("\\", "/")
            holding = [d for d in roots if not d or here.startswith(d + "/")]
            roots = [max(holding, key=len)] if holding else []
        if not roots:
            return None
        lib = posixpath.join(roots[0], "lib")
        target = posixpath.normpath(posixpath.join(lib, rest))
        return self._by_norm_path.get(target) if target.startswith(lib + "/") else None
