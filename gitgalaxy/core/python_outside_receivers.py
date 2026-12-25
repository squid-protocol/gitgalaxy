"""#10711 / #10712 (CALL-PY-099..103): Python receivers that belong to a module outside the repository.

`sys.exit()`, `Image.open()`, `done = threading.Event(); done.set()`: the callee is the library's, so no repo
method or function that merely shares the name is called.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START
from gitgalaxy.standards.stdlib_modules import is_stdlib_module

# the fact key the detector writes beside a receiver's type: the head of the constructor chain that binds it
ORIGIN_PREFIX = "@from:"
# written for a `self.x` this unit only binds to `None`: a placeholder that says nothing about the object
NONE_PREFIX = "@none:"
# the head a class's `self.x` origin is held under once the binding file's imports have judged it
OUTSIDE_ORIGIN = "@outside"

# the module unit's fact for a class-body binding: `@class:<Class>:<fact about self.attr>`
CLASS_PREFIX = "@class:"

_NAME = "[" + ID_START + "][" + ID_CONTINUE + "]{0,63}"
_TARGET = r"(?:self\.)?" + _NAME
# `a, self.b = ...` / `(a, b) = ...`
_TUPLE_ASSIGN = re.compile(
    r"(?m)^[ \t]*(?:\([ \t]*)?("
    + _TARGET
    + r"(?:[ \t]*,[ \t]*"
    + _TARGET
    + r"){1,20})(?:[ \t]*,)?(?:[ \t]*\))?[ \t]*=(?!=)([^\n]{0,300})"
)
# the second and later targets of `a = self.b = ...`
_CHAIN_TARGET = re.compile(r"\A[ \t]*(" + _TARGET + r")[ \t]*=(?!=)[ \t]*")
_CHAIN_HEAD = re.compile(r"(?m)^[ \t]*" + _TARGET + r"[ \t]*=(?!=)")
_CLASS_HEADER = re.compile(r"\A[ \t]*class[ \t]+(" + _NAME + ")")
_BLOCK_HEADER = re.compile(r"(?:class|def|async[ \t]+def)\b")
# the targets a class-body statement binds, before `=`
_BODY_TARGETS = re.compile(
    r"\A([ \t]*)(" + _NAME + r"(?:[ \t]*,[ \t]*" + _NAME + r"){0,20})(?=[ \t]*(?::[^=\n]{1,200})?=(?!=))"
)
# `field(default_factory=threading.Lock)`: the attribute holds what the factory builds
_DEFAULT_FACTORY = re.compile(
    r"\A(?:dataclasses\.)?field[ \t]*\((?:[^()\n]{0,200},)?[ \t]*default_factory[ \t]*=[ \t]*(["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r".]{0,120})[ \t]*[,)]"
)
# fields whose instance attribute is an object of the class they name, not the field's (Django relations)
_RELATION_FIELDS = frozenset({"ForeignKey", "OneToOneField", "ForeignObject", "ParentalKey"})

# Lower-case standard-library factories whose result is always the library's object. Not a general rule: `copy.copy`
# or `typing.cast` hand back what they are given.
_LIBRARY_FACTORIES = frozenset(
    """collections.defaultdict collections.deque array.array re.compile socket.socket threading.local
    itertools.count itertools.cycle hashlib.md5 hashlib.sha1 hashlib.sha256 hashlib.sha512 Path.cwd Path.home
    datetime.now datetime.utcnow datetime.today datetime.fromtimestamp datetime.fromisoformat datetime.strptime
    datetime.combine date.today date.fromisoformat date.fromtimestamp itertools.chain hashlib.sha224
    hashlib.sha384 hashlib.blake2b hashlib.blake2s hashlib.new io.open codecs.open gzip.open bz2.open lzma.open
    asyncio.get_event_loop asyncio.get_running_loop asyncio.new_event_loop multiprocessing.get_context""".split()  # noqa: SIM905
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


def default_factory(rhs: str) -> str:
    """The library class or factory a dataclass `field(default_factory=...)` builds from; else ""."""
    m = _DEFAULT_FACTORY.match(rhs)
    return m.group(1) if m and is_constructor_chain(m.group(1)) else ""


def chain_targets(rhs: str) -> tuple[list[str], str]:
    """(the further targets, the value) of what follows the first `=` of `a = self.b = value`."""
    more: list[str] = []
    while m := _CHAIN_TARGET.match(rhs):
        more.append(m.group(1))
        rhs = rhs[m.end() :]
    return more, rhs


def _split_items(value: str) -> list[str] | None:
    """The top-level comma items of a one-line tuple value; None when the line does not hold the whole of it."""
    items: list[str] = []
    depth = start = 0
    for i, ch in enumerate(value):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and not depth:
            items.append(value[start:i])
            start = i + 1
    items.append(value[start:])
    if depth:
        return None
    return [item.strip() for item in items if item.strip()]


def _net_brackets(text: str) -> int:
    return sum(text.count(c) for c in "([{") - sum(text.count(c) for c in ")]}")


def _statement_matches(pattern: re.Pattern[str], text: str) -> Iterator[re.Match[str]]:
    """The matches that start a statement: a line inside an open bracket (`a, b=1,` of a call) is not one."""
    depth = last = 0
    for m in pattern.finditer(text):
        pos = m.start()
        if pos > last:
            depth = max(
                0,
                depth
                + text.count("(", last, pos)
                + text.count("[", last, pos)
                + text.count("{", last, pos)
                - text.count(")", last, pos)
                - text.count("]", last, pos)
                - text.count("}", last, pos),
            )
            last = pos
        if not depth:
            yield m


def _whole_value(text: str, m: re.Match[str]) -> str:
    """A tuple's value with the lines its open brackets continue over."""
    value = m.group(2).partition("#")[0]
    depth = _net_brackets(value)
    if depth > 0:
        for line in text[m.end() : m.end() + 1000].split("\n")[1:]:
            line = line.partition("#")[0]
            value += " " + line.strip()
            depth += _net_brackets(line)
            if depth <= 0:
                break
    return value.strip()


def tuple_bindings(text: str) -> Iterator[tuple[str, str]]:
    """(target, value) for each target of a tuple assignment; the value is "" when the text does not pair them."""
    for m in _statement_matches(_TUPLE_ASSIGN, text):
        targets = [t.strip() for t in m.group(1).split(",")]
        value = _whole_value(text, m)
        items = _split_items(value)
        if items is not None and len(items) == 1 and value.startswith("(") and value.endswith(")"):
            items = _split_items(value[1:-1])
        if items is None or len(items) != len(targets):
            items = [""] * len(targets)
        yield from zip(targets, items, strict=True)


def multi_target_names(text: str) -> set[str]:
    """Every name a tuple or chained assignment binds: `_RECV_SELF_ASSIGN` and its kin see single targets only."""
    names = {name for name, _ in tuple_bindings(text)}
    for m in _statement_matches(_CHAIN_HEAD, text):
        more, _ = chain_targets(text[m.end() : m.end() + 300].partition("\n")[0])
        if more:
            names.update(more)
            names.add(m.group(0).partition("=")[0].strip())
    return names


def _is_relation_field(statement: str) -> bool:
    called = statement.partition("=")[2].partition("(")[0].partition("[")[0]
    return called.strip().rpartition(".")[2] in _RELATION_FIELDS


def _as_attributes(statement: str) -> str:
    """A class-body statement with every name it binds written `self.name`."""
    m = _BODY_TARGETS.match(statement)
    if not m:
        return statement
    names = ", ".join("self." + n.strip() for n in m.group(2).split(","))
    annotation, equals, rhs = statement[m.end() :].partition("=")
    more, value = chain_targets(rhs)  # `a = b = X()`
    if more:
        rhs = "".join(f" self.{n} =" for n in more) + " " + value
    return m.group(1) + names + annotation + equals + rhs


def class_bodies(code: str, module_text: str) -> Iterator[tuple[str, str]]:
    """(class name, its own statements) with each bound name written `self.name`.

    `module_text` is `code` with every function's span and every literal blanked, line for line. A statement's
    continuation lines and nested `class` / `def` blocks are left out."""
    lines = module_text.split("\n")
    for i, line in enumerate(code.split("\n")[: len(lines)]):
        header = _CLASS_HEADER.match(line)
        if not header or not lines[i].lstrip().startswith("class"):
            continue
        indent = len(lines[i]) - len(lines[i].lstrip())
        depth = lines[i].count("(") - lines[i].count(")")
        nested: int | None = None
        body: list[str] = []
        for j in range(i + 1, len(lines)):
            statement = lines[j]
            stripped = statement.lstrip()
            if depth <= 0 and stripped:
                own = len(statement) - len(stripped)
                if own <= indent:
                    break
                if nested is not None and own <= nested:
                    nested = None
                if nested is None and _BLOCK_HEADER.match(stripped):
                    nested = own
                elif nested is None and not _is_relation_field(statement):
                    # its continuation lines are left out, so the brackets it opens are closed here
                    closers = ")" * max(0, _net_brackets(statement))
                    body.append(_as_attributes(statement) + closers)
            depth += _net_brackets(statement)
        if body:
            yield header.group(1), "\n".join(body)


def class_body_facts(facts: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """Class name -> the `self.x` facts its body records, out of a module unit's receiver facts."""
    found: dict[str, dict[str, str]] = {}
    for key, value in facts.items():
        if key.startswith(CLASS_PREFIX):
            cls, _, fact = key[len(CLASS_PREFIX) :].partition(":")
            found.setdefault(cls, {})[fact] = value
    return found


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
        if q.startswith("self."):
            held.pop(ORIGIN_PREFIX + "cls." + q[5:], None)
    held.update(facts)


def drop_rebound_origins(held: dict[str, str], own: Mapping[str, Any]) -> None:
    """A unit that binds `self.x` itself answers for where it comes from."""
    for q in own:
        if q.startswith("self.") and NONE_PREFIX + q not in own and ORIGIN_PREFIX + q not in own:
            held.pop(ORIGIN_PREFIX + q, None)


def is_outside_class_attribute(
    used: str,
    lineage: Sequence[str],
    group: str,
    class_facts: Mapping[tuple[str, str], Mapping[str, str]],
    local_heads: frozenset[str],
) -> bool:
    """`ClassName.x.f()` where `x` is a class-body attribute that only ever holds a library's object. `lineage`: the
    keys of `ClassName` and its bases."""
    head, _, attr = used.partition(".")
    if not attr or "." in attr or head in ("self", "cls") or head in local_heads:
        return False
    held: dict[str, str] = {}
    for key in reversed(lineage):
        inherit_self_facts(held, class_facts.get((group, key), {}))
    return held.get(ORIGIN_PREFIX + "cls." + attr) == OUTSIDE_ORIGIN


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
