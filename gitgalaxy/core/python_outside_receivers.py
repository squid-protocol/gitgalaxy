"""#10711 / #10712 (CALL-PY-099..103): Python receivers that belong to a module outside the repository.

`sys.exit()`, `Image.open()`, `done = threading.Event(); done.set()`: the callee is the library's, so no repo
method or function that merely shares the name is called.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from gitgalaxy.standards.stdlib_modules import is_stdlib_module

# the fact key the detector writes beside a receiver's type: the head of the constructor chain that binds it
ORIGIN_PREFIX = "@from:"


def is_constructor_chain(chain: str) -> bool:
    """`threading.Event`, `Path`, `logging.getLogger`: a call that hands back the library's own object. A lower-case
    function (`copy.copy(jar)`, `typing.cast(Jar, x)`) may hand back a repository object, so it says nothing."""
    leaf = chain.rsplit(".", 1)[-1]
    return leaf[:1].isupper() or leaf == "getLogger"


def repo_module_names(paths: Iterable[str]) -> tuple[frozenset[str], bool]:
    """Every directory and file stem of the scan, and whether the scan root is itself a package (of a name no path
    shows, so only the standard library is then known to be outside)."""
    names: set[str] = set()
    root_package = False
    for path in paths:
        parts = path.replace("\\", "/").split("/")
        names.update(parts[:-1])
        names.add(parts[-1].split(".", 1)[0])
        root_package = root_package or path == "__init__.py"
    return frozenset(names), root_package


def outside_names(file: Mapping[str, Any], repo: tuple[frozenset[str], bool]) -> frozenset[str]:
    """The names this file's imports bind to modules the repository does not hold."""
    names, root_package = repo

    def outside(spec: str) -> bool:
        parts = spec.split(".")
        top = parts[0]
        # any part naming a repo file keeps the guess: `lib.logging` is a device's install path for `logging.py`
        return bool(top) and names.isdisjoint(parts) and (not root_package or is_stdlib_module(top, ".py"))

    found: set[str] = set()
    for token in file.get("raw_imports") or ():
        for spec in str(token[0] if isinstance(token, tuple) else token).split(","):
            if outside(spec.strip()):
                found.add(spec.strip().split(".", 1)[0])
    for alias, spec in (file.get("namespace_imports") or {}).items():
        if " " not in alias and outside(str(spec)):
            found.add(alias)
    return frozenset(found)


def is_outside_receiver(
    used: str,
    own: Mapping[str, Any],
    held: Mapping[str, Any],
    local_heads: frozenset[str],
    outside: frozenset[str],
) -> bool:
    """Whether `used.f()` is a call on a library's module or object. `own`: what the calling unit itself binds;
    `held`: that merged over the module's and the class's bindings; `local_heads`: the names it shadows."""
    head = used.split(".", 1)[0]
    if used in own:
        return own.get(ORIGIN_PREFIX + used) in outside
    if head in local_heads:
        return False
    if head in outside and head not in held:
        return True
    return held.get(ORIGIN_PREFIX + used) in outside
