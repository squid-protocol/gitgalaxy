"""#10124: the files a JS/TS bare specifier names through `tsconfig.json` / `jsconfig.json`.

`import x from "@lib/helpers"` with `"paths": {"@lib/*": ["src/lib/*"]}` names `src/lib/helpers`; with only
`"baseUrl": "src"`, `"lib/helpers"` names `src/lib/helpers`. This module reads exactly those two settings from the
nearest config at or above the importer (and the relative `extends` chain behind it) and returns the scan-relative
paths the specifier may name; the import resolver decides which of them is a scanned file.

It also reads `outDir` / `rootDir` of a package's own tsconfig.json, so a package.json target that names build output
(`./dist/x.js`) can be read as the source it is emitted from. Only a declared pair: neither directory is inferred.

Not read: `extends` of a package, project `references`, `include` / `exclude`, `rootDirs`, `${configDir}`.
"""

import json
import logging
import os
import posixpath
import re
from typing import Any

from gitgalaxy.core.source_text import read_source

_MAX_CONFIG_BYTES = 1_000_000
_MAX_EXTENDS = 8  # configs read per `extends` chain, which also ends a cycle
_MAX_TARGETS = 24  # substitutions tried per specifier
# The keys of the compiler's own file format.
_EXTENDS, _OPTIONS, _BASE_URL, _PATHS = "extends", "compilerOptions", "baseUrl", "paths"
_OUT_DIR, _ROOT_DIR = "outDir", "rootDir"
_BUILD_CONFIG = "tsconfig.json"

# A config is JSON with comments and trailing commas. A string is matched first and kept, so `"@lib/*"` opens no
# comment; an unterminated comment or string runs to the end, so no position is rescanned.
_STRING = r'"(?:[^"\\\n]|\\.)*+"?'
_COMMENT = re.compile("(" + _STRING + r")|//[^\n]*+|/\*(?:[^*]|\*(?!/))*+(?:\*/)?")
_TRAILING_COMMA = re.compile("(" + _STRING + r")|,(?=\s*+[}\]])")


def parse_jsonc(text: str) -> Any:
    """`json.loads` of a JSON-with-comments document. Raises ValueError when it is still not JSON."""
    bare = _COMMENT.sub(lambda m: m.group(1) or " ", text.lstrip(chr(0xFEFF)))
    return json.loads(_TRAILING_COMMA.sub(lambda m: m.group(1) or "", bare))


class _Mapping:
    """The effective `baseUrl`, `paths`, `outDir` and `rootDir` of one config, as scan-relative directories."""

    __slots__ = ("base_url", "out_dir", "paths", "paths_dir", "root_dir")

    def __init__(self) -> None:
        self.base_url: str | None = None
        self.paths: dict[str, Any] | None = None
        self.paths_dir = ""
        self.out_dir: str | None = None
        self.root_dir: str | None = None


def _inside(directory: str, target: str) -> str | None:
    """`directory/target` as a scan-relative path (`""` is the root), or None when it leaves the repository."""
    if target.startswith("/") or "$" in target:
        return None
    joined = posixpath.normpath(posixpath.join(directory, target))
    if joined == ".." or joined.startswith(("../", "/")):
        return None
    return "" if joined == "." else joined


def _load(root: str, config: str, seen: set[str]) -> _Mapping:
    """`config` over everything it `extends`: a later parent beats an earlier one, the config beats them all."""
    mapping = _Mapping()
    if config in seen or len(seen) >= _MAX_EXTENDS:
        return mapping
    seen.add(config)
    full = os.path.join(root, config)
    try:
        if not os.path.isfile(full) or os.path.getsize(full) > _MAX_CONFIG_BYTES:
            return mapping
        data = parse_jsonc(read_source(full).text)
    except (OSError, ValueError, RecursionError):
        logging.debug("Unreadable config '%s': no path mapping read.", config, exc_info=True)
        return mapping
    if not isinstance(data, dict):
        return mapping
    here = posixpath.dirname(config)
    parents = data.get(_EXTENDS)
    for parent in parents if isinstance(parents, list) else [parents]:
        if not isinstance(parent, str) or not parent.startswith(("./", "../")):
            continue
        target = _inside(here, parent)
        if target is None:
            continue
        if not os.path.isfile(os.path.join(root, target)):
            target += ".json"
        inherited = _load(root, target, set(seen))
        if inherited.base_url is not None:
            mapping.base_url = inherited.base_url
        if inherited.paths is not None:
            mapping.paths, mapping.paths_dir = inherited.paths, inherited.paths_dir
        if inherited.out_dir is not None:
            mapping.out_dir = inherited.out_dir
        if inherited.root_dir is not None:
            mapping.root_dir = inherited.root_dir
    options = data.get(_OPTIONS)
    if isinstance(options, dict):
        base_url = options.get(_BASE_URL)
        if isinstance(base_url, str):
            mapping.base_url = _inside(here, base_url)
        paths = options.get(_PATHS)
        if isinstance(paths, dict):
            mapping.paths, mapping.paths_dir = paths, here
        out_dir, root_dir = options.get(_OUT_DIR), options.get(_ROOT_DIR)
        if isinstance(out_dir, str):
            mapping.out_dir = _inside(here, out_dir)
        if isinstance(root_dir, str):
            mapping.root_dir = _inside(here, root_dir)
    return mapping


def _substitutions(paths: dict[str, Any], specifier: str) -> list[str] | None:
    """The targets of the pattern `specifier` matches (an exact key, else the `*` key with the longest prefix),
    with the matched text put for their `*`; None when no pattern matches."""
    if specifier in paths and "*" not in specifier:
        best, matched = specifier, ""
    else:
        best, matched, longest = "", "", -1
        for pattern in paths:
            prefix, star, suffix = pattern.partition("*")
            if (
                star
                and "*" not in suffix
                and len(prefix) > longest
                and len(specifier) >= len(prefix) + len(suffix)
                and specifier.startswith(prefix)
                and specifier.endswith(suffix)
            ):
                best, longest = pattern, len(prefix)
                matched = specifier[len(prefix) : len(specifier) - len(suffix)]
        if longest < 0:
            return None
    targets = paths[best]
    if not isinstance(targets, list):
        return []
    return [t.replace("*", matched, 1) for t in targets[:_MAX_TARGETS] if isinstance(t, str)]


class TsConfigPaths:
    """The path mappings of one repository, each config read once."""

    def __init__(self, root: str) -> None:
        self.root = root
        self._nearest: dict[tuple[str, tuple[str, ...]], _Mapping | None] = {}
        self._builds: dict[str, _Mapping] = {}

    def _mapping(self, directory: str, names: tuple[str, ...]) -> _Mapping | None:
        walked: list[str] = []
        found: _Mapping | None = None
        current = directory.strip("/")
        while True:
            if (current, names) in self._nearest:
                found = self._nearest[(current, names)]
                break
            walked.append(current)
            config = next(
                (posixpath.join(current, n) for n in names if os.path.isfile(os.path.join(self.root, current, n))),
                None,
            )
            if config is not None:
                found = _load(self.root, config, set())
                break
            if not current:
                break
            current = posixpath.dirname(current)
        for d in walked:
            self._nearest[(d, names)] = found
        return found

    def candidates(self, specifier: str, curr_path: str, javascript: bool) -> list[str]:
        """The scan-relative paths `specifier`, imported by `curr_path`, may name, in the compiler's order."""
        names = ("jsconfig.json", "tsconfig.json") if javascript else ("tsconfig.json", "jsconfig.json")
        mapping = self._mapping(posixpath.dirname(curr_path.replace("\\", "/")), names)
        if mapping is None:
            return []
        targets = _substitutions(mapping.paths, specifier) if mapping.paths else None
        if targets is not None:
            # A matched pattern replaces the baseUrl lookup, as it does in the compiler.
            directory = mapping.base_url if mapping.base_url is not None else mapping.paths_dir
        elif mapping.base_url is not None:
            directory, targets = mapping.base_url, [specifier]
        else:
            return []
        return [path for target in targets if (path := _inside(directory, target))]

    def source_path(self, package_dir: str, built: str) -> str | None:
        """The path under `rootDir` that `<package_dir>/tsconfig.json` emits to `built`, a path under its `outDir`;
        None when the config declares no such pair or `built` is not build output."""
        if package_dir not in self._builds:
            self._builds[package_dir] = _load(self.root, posixpath.join(package_dir, _BUILD_CONFIG), set())
        build = self._builds[package_dir]
        if not build.out_dir or build.root_dir is None or not built.startswith(build.out_dir + "/"):
            return None
        return posixpath.join(build.root_dir, built[len(build.out_dir) + 1 :])
