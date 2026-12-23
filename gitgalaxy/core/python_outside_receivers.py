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
# written for a `self.x` this unit only binds to `None`: a placeholder that says nothing about the object
NONE_PREFIX = "@none:"
# the head a class's `self.x` origin is held under once the binding file's imports have judged it
OUTSIDE_ORIGIN = "@outside"

# Lower-case standard-library factories whose result is always the library's object. Not a general rule: `copy.copy`
# or `typing.cast` hand back what they are given.
_LIBRARY_FACTORIES = frozenset(
    """collections.defaultdict collections.deque array.array re.compile socket.socket threading.local
    itertools.count itertools.cycle hashlib.md5 hashlib.sha1 hashlib.sha256 hashlib.sha512 Path.cwd Path.home
    datetime.now datetime.utcnow datetime.today datetime.fromtimestamp datetime.fromisoformat datetime.strptime
    date.today date.fromisoformat""".split()  # noqa: SIM905
)
# the ones code imports by name (`from collections import deque`)
_BARE_FACTORIES = frozenset({"defaultdict", "deque"})


def is_constructor_chain(chain: str) -> bool:
    """`threading.Event`, `Path`, `logging.getLogger`: a call that hands back the library's own object. A lower-case
    function (`copy.copy(jar)`, `typing.cast(Jar, x)`) may hand back a repository object, so it says nothing."""
    parts = chain.split(".")
    leaf = parts[-1]
    if leaf[:1].isupper() or leaf == "getLogger" or chain in _BARE_FACTORIES:
        return True
    return ".".join(parts[-2:]) in _LIBRARY_FACTORIES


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


def class_self_origins(
    units: Iterable[tuple[tuple[str, str], Mapping[str, Any], frozenset[str]]],
) -> dict[tuple[str, str], dict[str, str]]:
    """(class key) -> the `@from:self.x` facts that hold in every method of the class. `units`: each method's class key,
    receiver facts and its file's outside names. Every binding must be a library's object (`None` aside)."""
    seen: dict[tuple[str, str], dict[str, bool]] = {}
    for key, facts, outside in units:
        attrs = seen.setdefault(key, {})
        for q in facts:
            if q.startswith("self.") and NONE_PREFIX + q not in facts:
                attrs[q] = attrs.get(q, True) and facts.get(ORIGIN_PREFIX + q) in outside
    return {key: {ORIGIN_PREFIX + q: OUTSIDE_ORIGIN for q, ok in attrs.items() if ok} for key, attrs in seen.items()}


def inherit_self_facts(held: dict[str, str], facts: Mapping[str, str]) -> None:
    """Lay a subclass's `self.x` facts over its bases': a rebinding also replaces the base's origin."""
    for q in facts:
        held.pop(ORIGIN_PREFIX + q, None)
    held.update(facts)


def drop_rebound_origins(held: dict[str, str], own: Mapping[str, Any]) -> None:
    """A unit that binds `self.x` itself answers for where it comes from."""
    for q in own:
        if q.startswith("self.") and NONE_PREFIX + q not in own and ORIGIN_PREFIX + q not in own:
            held.pop(ORIGIN_PREFIX + q, None)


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
    if used in own and NONE_PREFIX + used not in own:
        return own.get(ORIGIN_PREFIX + used) in outside
    if head in local_heads:
        return False
    if head in outside and head not in held:
        return True
    return held.get(ORIGIN_PREFIX + used) in outside
