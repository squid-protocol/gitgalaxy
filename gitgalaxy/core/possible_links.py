# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""Mainframe links a scan can read only across statements or files.

`invocation_resolver` draws a link when a call names its program. CICS applications mostly do not: they move the next
program's name into a field and transfer to the field, or pick it from a menu table. This module adds, as edges of their
own kinds:

  possible  a CALL / LINK / XCTL through a data name -> each program of the repository the name can hold: its VALUE, a
            literal or constant MOVEd into it, or an element of a VALUE-filled table (#3493's rule, which until now only the
            COBOL translator's `GalaxyIR.dynamic_call_targets` applied). Which one runs is decided at run time.
  screen    a program -> the BMS file that defines the mapset it sends or receives
  csd       a CSD deck -> the file of each program it defines or routes a transaction to

Nothing is guessed: a source whose content is unknown (a COMMAREA field holding "the caller") adds no edge, and a name no
file of the repository declares adds none either. `call_site_data` is unchanged: its `target` is the one certain program.
"""

from collections.abc import Iterable, Iterator
from typing import Any

from gitgalaxy.core.cics_resources import _leaf_bytes
from gitgalaxy.core.path_proximity import nearest_path
from gitgalaxy.core.unicode_paths import nfc

_VERBS = frozenset({"CALL", "LINK", "XCTL"})
_BLANK = {"SPACE": " ", "SPACES": " ", "ZERO": "0", "ZEROS": "0", "ZEROES": "0"}


def _plain(operand: Any) -> str:
    """`CDEMO-OPT(WS-I) OF X` -> `CDEMO-OPT`."""
    return str(operand or "").split("(")[0].upper().split(" OF ")[0].split(" IN ")[0].strip()


def _literal(text: Any) -> str:
    return str(text or "").strip().strip("'\"").strip().upper()


class _Storage:
    """The data items of one source file, by name, with the text they hold when the program is loaded."""

    def __init__(self, f: dict[str, Any]) -> None:
        self.items = [r for r in f.get("record_layouts") or [] if r.get("level") not in (66, 88)]
        self.by_name: dict[str, list[dict[str, Any]]] = {}
        self.by_ordinal: dict[Any, dict[str, Any]] = {}
        self.children: dict[Any, list[dict[str, Any]]] = {}
        for r in self.items:
            self.by_name.setdefault(str(r.get("name") or "").upper(), []).append(r)
            self.by_ordinal[r.get("ordinal")] = r
            if r.get("parent_ordinal") is not None and not r.get("redefines"):
                self.children.setdefault(r["parent_ordinal"], []).append(r)

    def width(self, item: dict[str, Any]) -> int | None:
        """The bytes of one occurrence, or None when a PIC cannot be read."""
        kids = self.children.get(item.get("ordinal"))
        if not kids:
            return _leaf_bytes(item.get("pic"), item.get("usage"))
        total = 0
        for kid in kids:
            one = self.width(kid)
            if one is None:
                return None
            total += one * int(kid.get("occurs_max") or 1)
        return total

    def text(self, item: dict[str, Any]) -> str | None:
        """What the item holds at load, `?` for each byte no VALUE fills. None when a width is unknown."""
        kids = self.children.get(item.get("ordinal"))
        if kids:
            parts = [(self.text(kid), int(kid.get("occurs_max") or 1)) for kid in kids]
            return None if any(t is None for t, _ in parts) else "".join((t or "") * n for t, n in parts)
        size, value = self.width(item), item.get("value")
        if size is None:
            return None
        if value is None:
            return "?" * size
        fill = _BLANK.get(str(value).strip().upper())
        return fill * size if fill else str(value).strip("'\"").ljust(size)[:size]

    def constant(self, item: dict[str, Any]) -> str | None:
        text = self.text(item) if item.get("value") is not None or self.children.get(item.get("ordinal")) else None
        return text.strip().upper() if text and text.strip() and "?" not in text else None

    def column(self, item: dict[str, Any]) -> list[str]:
        """The values of `item` down an OCCURS table that REDEFINES a VALUE-filled group, or []."""
        offset, table, top = 0, None, item
        while True:
            if table is None and top.get("occurs_max"):
                table = top
            if top.get("redefines"):
                break
            parent = self.by_ordinal.get(top.get("parent_ordinal"))
            before = self._before(parent, top) if parent else None
            if parent is None or before is None or (table is not None and before):
                return []  # no redefinition, an unreadable PIC, or a table that starts later in the group
            offset += before
            top = parent
        if table is None:
            return []
        size, step = self.width(item), self.width(table)
        bases = [r for r in self.by_name.get(str(top["redefines"]).upper(), []) if r is not top]
        text = self.text(bases[0]) if len(bases) == 1 else None
        if not (text and size and step):
            return []
        found = []
        for i in range(int(table["occurs_max"])):
            cell = text[i * step + offset : i * step + offset + size]
            if cell.strip() and "?" not in cell and len(cell) == size:
                found.append(cell.strip().upper())
        return found

    def _before(self, parent: dict[str, Any], child: dict[str, Any]) -> int | None:
        total = 0
        for kid in self.children.get(parent.get("ordinal"), []):
            if kid is child:
                return total
            one = self.width(kid)
            if one is None:
                return None
            total += one * int(kid.get("occurs_max") or 1)
        return None


def _values(name: str, stores: list[_Storage]) -> set[str]:
    """What data name `name` can hold at load, read from the first file that declares it (the program, then its copybooks)."""
    for store in stores:
        items = store.by_name.get(name)
        if items:
            if len(items) > 1:
                return set()  # the same name twice: which one is meant takes a qualifier
            constant = store.constant(items[0])
            return {constant} if constant else set(store.column(items[0]))
    return set()


def _program_of(f: dict[str, Any], line: Any) -> int:
    """Which program of a member that holds several (#4245) a line belongs to: its index, 0 in a one-program source."""
    starts = sorted(int(c.get("start_line") or 0) for c in f.get("classes") or [])
    return sum(1 for s in starts[1:] if s <= int(line or 0))


def _possible(
    files: dict[str, dict[str, Any]], copies: dict[str, list[str]], programs: dict[str, list[str]]
) -> Iterator[tuple[str, str]]:
    stores: dict[str, _Storage] = {}

    def store(path: str) -> _Storage:
        if path not in stores:
            stores[path] = _Storage(files[path])
        return stores[path]

    includers: dict[str, list[str]] = {}
    for src, members in copies.items():
        for member in members:
            includers.setdefault(member, []).append(src)
    for path, f in files.items():
        if f.get("lang_id") != "cobol":
            continue
        sites = [s for s in f.get("call_sites") or [] if s.get("verb") in _VERBS and s.get("form") == "identifier"]
        if not sites:
            continue
        # a copybook of procedure statements acts on the data of each program that copies it
        homes = [path] if f.get("classes") else includers.get(path, [path])
        for home in homes:
            reach = [home, *copies.get(home, [])]
            moves: dict[str, list[dict[str, Any]]] = {}
            for member in reach:
                for m in files[member].get("data_moves") or []:
                    moves.setdefault(_plain(m.get("target")), []).append({**m, "_at": member})
            for site in sites:
                name = _plain(site.get("operand"))
                mine = _program_of(files[home], site.get("line")) if home == path else None
                data = [store(member) for member in reach]
                names = set(_values(name, data))
                for m in moves.get(name, []):
                    if mine is not None and m["_at"] == home and _program_of(files[home], m.get("line")) != mine:
                        continue  # a sibling program's own field of the same name
                    if m.get("source_kind") == "literal" and str(m.get("source") or "")[:1] in ("'", '"'):
                        names.add(_literal(m["source"]))
                    elif m.get("source_kind") == "item":
                        names |= _values(_plain(m.get("source")), data)
                for target in names:
                    hit = nearest_path(programs.get(nfc(target), []), home)
                    if hit and hit != home:
                        yield home, hit


def _screens(files: dict[str, dict[str, Any]]) -> Iterator[tuple[str, str]]:
    mapsets: dict[str, list[str]] = {}
    for path, f in files.items():
        for row in f.get("screen_fields") or []:
            if row.get("kind") == "mapset" and row.get("name"):
                mapsets.setdefault(nfc(str(row["name"]).upper()), []).append(path)
    for path, f in files.items():
        for row in f.get("cics_resources") or []:
            if row.get("kind") != "MAP":
                continue
            # without MAPSET the map's own name is the mapset's (CICS TS, SEND MAP / RECEIVE MAP)
            name = row.get("qualifier") or (None if row.get("qualifier_operand") else row.get("resource_name"))
            hit = nearest_path(mapsets.get(nfc(_literal(name)), []), path) if name else None
            if hit and hit != path:
                yield path, hit


def _decks(files: dict[str, dict[str, Any]], programs: dict[str, list[str]]) -> Iterator[tuple[str, str]]:
    for path, f in files.items():
        names = {t.get("program") for t in f.get("transaction_defs") or []}
        names |= {r.get("name") for r in f.get("csd_resources") or [] if r.get("resource_type") == "PROGRAM"}
        for name in names - {None, ""}:
            hit = nearest_path(programs.get(nfc(str(name).upper()), []), path)
            if hit and hit != path:
                yield path, hit


def possible_links(
    parsed_files: list[dict[str, Any]],
    programs: dict[str, list[str]],
    import_pairs: Iterable[tuple[str, str]],
    certain: Iterable[tuple[str, str]] = (),
) -> list[dict[str, Any]]:
    """Edges shaped like `resolve_invocations`'s. `programs`: PROGRAM-ID -> files. `import_pairs`: (file, file it copies).
    `certain`: pairs a resolved call already joins, which get no second, weaker edge."""
    files = {f.get("path", ""): f for f in parsed_files}
    if not any(f.get("call_sites") or f.get("cics_resources") or f.get("csd_resources") for f in parsed_files):
        return []
    copies: dict[str, list[str]] = {}
    for src, dst in sorted(import_pairs):
        if src in files and dst in files and files[src].get("lang_id") == "cobol":
            copies.setdefault(src, []).append(dst)
    for members in copies.values():  # a copybook may copy another: the list grows while it is read
        for member in members:
            members.extend(m for m in copies.get(member, []) if m not in members)
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}
    known = set(certain)
    for kind, pairs in (
        ("possible", _possible(files, copies, programs)),
        ("screen", _screens(files)),
        ("csd", _decks(files, programs)),
    ):
        for src, dst in pairs:
            if kind == "possible" and (src, dst) in known:
                continue
            edge = edges.setdefault(
                (src, dst, kind), {"src": src, "dst": dst, "edge_kind": kind, "weight": 0.0, "call_sites": 0}
            )
            edge["weight"] += 1.0
            edge["call_sites"] += 1
    return [edges[key] for key in sorted(edges)]
