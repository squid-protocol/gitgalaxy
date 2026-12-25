"""#10718: the files a non-relative Solidity import (`@acme/lib/Helper.sol`, `forge-std/Test.sol`) can name.

solc reads such a path as written, after the project's remappings, never by file name. A package
specifier whose package is not in the repository must therefore draw no edge, although a file of
the same name exists. This module reads the remappings a project declares (`remappings.txt`,
`foundry.toml`); the importer of the file (core/network_risk_sensor.py) matches the paths.
"""

import os
import posixpath
import tomllib

from gitgalaxy.core.source_text import read_source

_MAX_MANIFEST_BYTES = 1_000_000

# (context, prefix, target): `context:prefix=target`
Remapping = tuple[str, str, str]


def _manifest_text(path: str) -> str:
    """The manifest's text; empty when there is none, or it is oversized or unreadable."""
    try:
        if os.path.isfile(path) and os.path.getsize(path) <= _MAX_MANIFEST_BYTES:
            return read_source(path).text
    except OSError:
        pass
    return ""


def declared_remappings(root: str, directory: str) -> list[Remapping]:
    """The remappings `<directory>/foundry.toml` (default profile) and `<directory>/remappings.txt` declare."""
    base = os.path.join(root, directory)
    entries: list[str] = []
    try:
        config = tomllib.loads(_manifest_text(os.path.join(base, "foundry.toml")))
    except tomllib.TOMLDecodeError:
        config = {}
    profiles = config.get("profile")
    default = profiles.get("default") if isinstance(profiles, dict) else None
    listed = default.get("remappings") if isinstance(default, dict) else None
    if isinstance(listed, list):
        entries.extend(item for item in listed if isinstance(item, str))
    entries.extend(_manifest_text(os.path.join(base, "remappings.txt")).splitlines())

    found: list[Remapping] = []
    for entry in entries:
        left, equals, target = entry.strip().partition("=")
        context, colon, prefix = left.rpartition(":")
        if equals and prefix and target and not left.startswith("#"):
            found.append((context if colon else "", prefix, target))
    return found


def remapped_path(remappings: list[Remapping], specifier: str, importer: str) -> str | None:
    """The path `specifier` becomes under `remappings`, for `importer` (both relative to the
    declaring directory), or None when none applies. The longest context, then the longest
    prefix, wins; a later line wins a tie."""
    best: tuple[int, int, str] | None = None
    for context, prefix, target in remappings:
        if not (specifier.startswith(prefix) and importer.startswith(context)):
            continue
        if best is None or (len(context), len(prefix)) >= (best[0], best[1]):
            best = (len(context), len(prefix), target)
    return None if best is None else best[2] + specifier[best[1] :]


def ancestors(path: str) -> list[str]:
    """The directories at and above `path`'s own, nearest first, ending with the scan root ("")."""
    directory = posixpath.dirname(path.replace("\\", "/")).strip("/")
    found = [directory]
    while directory:
        directory = posixpath.dirname(directory)
        found.append(directory)
    return found
