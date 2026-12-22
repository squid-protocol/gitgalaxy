"""The estate's shared domain plan and naming glossary, seeded from its records (#10923).

A cleanup pass (#10900) reads one program at a time, so on its own an estate ends with several slightly different
`Customer` classes. This reads every program the way the translator does (COPY expanded, records laid out) and
writes down which record groups they share, what each group holds, and one Java name per COBOL name. Nothing here
changes a translation: the two files are input to the cleanup passes, and a person reviews them.

    python -m gitgalaxy.tools.cobol_to_java.shared_domain ESTATE --out DIR [--copy-dir D ...]
        [--project GENERATED] [--glossary EARLIER/glossary.json]

A record is one group of one copybook, identified by where the copybook declares it, so COPY ... REPLACING that
only renames it stays one record. A different layout of it is a separate variant marked `conflict`, never merged.
A name in an earlier glossary (reviewed or not) always wins over the seeded one.

Records of different copybooks become one class (`merged` lists the other declarations) only when all of these hold:
the same bytes and types (nested records included), at least two named items, the same names once each record's
own prefix and the hyphens are gone (a day / month / year triple also matches DD to DAY and so on), and the same 88
values. Two different reviewed class names keep them apart. What is close but fails is listed in `near_matches`.
When several classes compute one name, each one only programs declare is prefixed with the program declaring it
(`Lgicvs01CaArea`); copybook classes and any that still clash are numbered.
A merged date triple is `Date` plus its order (`DateDmy`) whatever an earlier seeded name said.

A group a program declares itself (no COPY inside, not FILLER) is in the plan only when it is, by the same rule, the
same record as a declaration in another file: a level 01 group as another program's or a copybook's record, a nested
group only as a copybook's (a hand copy). The copybook declaration stands for such a class; a class only programs
declare is marked `declared: program` (`copybook` then holds the program) and goes in `domain.common`.

The plan's `adapters` (`shared_adapters`) give each file, CICS file, queue, Db2 table, LINKed program and BMS map
the programs use one interface in `domain.adapter`.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java import shared_adapters as A
from gitgalaxy.tools.cobol_to_java import shared_literals as SL
from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base, java_legal_chars
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import source as S
from gitgalaxy.tools.cobol_to_java.det.gen import camel

_MEMBER_SUFFIXES = (".cpy", ".copy", ".dcl")
_SHIPPED = (Path(S.__file__).parent / "copy").resolve()  # DFHAID, SQLCA ...: the system's members, not the estate's
_JAVA_WORDS_TEXT = (
    "abstract assert boolean break byte case catch char class const continue default do double else enum "
    "extends false final finally float for goto if implements import instanceof int interface long native "
    "new null package private protected public return short static strictfp super switch synchronized "
    "this throw throws transient true try void volatile while var yield record "
)
_JAVA_WORDS = frozenset(_JAVA_WORDS_TEXT.split())
_DATE_PARTS = {"DD": "DAY", "DAY": "DAY", "MM": "MONTH", "MONTH": "MONTH", "YY": "YEAR", "YYYY": "YEAR", "YEAR": "YEAR"}
_SHAPE = ("offset", "size", "pic", "usage", "occurs", "occurs_min", "sign_leading", "sign_separate", "justified",
          "blank_when_zero")  # fmt: skip


def _files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    return sorted(
        p for p in root.rglob("*") if p.suffix.lower() in suffixes and ".git" not in p.parts and p.is_file()
    )  # fmt: skip


def _literal(v: tuple) -> str:
    """A VALUE literal of an 88 as text: `'A'`, `12`, `SPACES`, `X'00'`, `1 THRU 9`."""
    kind = v[0]
    if kind == "range":
        return f"{_literal(v[1])} THRU {_literal(v[2])}"
    if kind == "lit":
        return f"'{v[1]}'"
    if kind == "hex":
        return f"X'{v[1].hex().upper()}'"
    return f"ALL {_literal(v[1])}" if kind == "all" else str(v[1])


_STATUS_WIDTH = 8  # a literal longer than this (or with a blank in it) is message text, not a status


def _table(it: L.Item) -> bool:
    """The item has an OCCURS (the parser gives every other item 1)."""
    return (it.occurs or 1) > 1 or it.occurs_min is not None


class _Reader:
    """One program's records, added to `found`: (copybook, declaring line, level) -> program -> instances; the groups
    it declares itself go to `own_groups`, keyed the same way by the program. `units`: (program, group name) -> the
    keys a group of that name stands for (None: it is no member's record). `keyed`: the keys of the groups some
    program of the estate names as a record key; a member's is a record of its own even when nested."""

    def __init__(
        self,
        root: Path,
        program: str,
        program_file: Path,
        excluded: set[str],
        found: dict,
        own_groups: dict,
        uses: dict[int, dict] | str = "",
        units: dict[tuple[str, str], set[str | None]] | None = None,
        keyed: set[str] | None = None,
    ) -> None:
        self.uses = uses  # shared_literals.literal_uses of the program, or why it could not be read
        self.root, self.program, self.own = root, program, str(program_file)
        self.excluded, self.found, self.own_groups = excluded, found, own_groups
        self.units = {} if units is None else units
        self.keyed = set() if keyed is None else keyed
        self.loose: dict[str, dict[tuple[int, int], L.Item]] = {}
        self.tops: dict[str, dict[tuple[int, int], L.Item]] = {}  # a member's groups directly under the program's

    def rel(self, path: str) -> str:
        return Path(os.path.relpath(Path(path).resolve(), self.root.resolve())).as_posix()

    def member(self, it: L.Item) -> bool:
        """The item is declared by an estate copybook (not the program, a screen map or a system member)."""
        if not it.src_file or it.src_file == self.own:
            return False
        p = Path(it.src_file)
        return p.stem.upper() not in self.excluded and p.resolve().parent != _SHIPPED

    def key(self, it: L.Item) -> str:
        return f"{self.rel(it.src_file)}#{it.src_line}#{it.level}"

    def key_of(self, it: L.Item) -> str | None:
        """The plan key of a group used as a record key: a member's, or one the program's own text declares whole."""
        if it.name == "FILLER":
            return None
        if it.src_file == self.own:
            return (
                None if any(x.src_file != self.own for x in it.walk()) else f"{self.program}#{it.src_line}#{it.level}"
            )
        return self.key(it) if self.member(it) else None

    def key_units(self, groups: dict[str, L.Item]) -> None:
        """A key group is read as a unit: its name stands for its record (a wrapper's copybook record stays)."""
        for name, it in groups.items():
            key = self.key_of(it)
            if key and self.units.get((self.program, name), {None}) == {None}:
                self.units[(self.program, name)] = {key}

    def area_units(self, groups: dict[str, L.Item]) -> set[str]:
        """The keys of the program's own groups that an I/O verb takes as one area and that stand for no member's
        record: each is a record. One declared whole is already noted; a wrapper of several members is noted here,
        referencing their records. Refused: items of its own beside a COPY, an OCCURS member, no named item."""
        out: set[str] = set()
        for name, it in groups.items():
            place = (self.program, name)
            if it.src_file != self.own or it.name == "FILLER" or self.units.get(place, {None}) != {None}:
                continue
            if all(x is it or x.name == "FILLER" for x in it.walk()):  # a line of literals
                continue
            key = self.key_of(it)
            if key is None:
                if not all(c.src_file != self.own and self.member(c) and not _table(c) for c in it.children):
                    continue
                key = f"{self.program}#{it.src_line}#{it.level}"
                fields = self.fields(it, it.children)
                for f in fields:  # a member with no group of its own is named for the member
                    if f.get("record", "").endswith("#0#0"):
                        f["cobol"] = Path(f["record"].rsplit("#", 2)[0]).stem.upper()
                self.own_group(key, it, fields)
            self.units[place] = {key}
            out.add(key)
        return out

    def read(self, records: list[L.Item]) -> None:
        for record in records:
            for it in record.walk():
                if not self.member(it):
                    self.declared(it)
                    self.unit(it)
                    continue
                root = it.parent is None or it.parent.src_file != it.src_file
                if it.children and it.parent is not None and it.parent.src_file == self.own:
                    self.tops.setdefault(it.src_file, {}).setdefault((it.src_line, it.level), it)
                if it.children and (root or it.redefines or self.key(it) in self.keyed):
                    self.add(
                        self.key(it), it.src_file, it.name, self.fields(it, it.children), self.extent(it), it.redefines
                    )
                elif root and not it.children:
                    self.loose.setdefault(it.src_file, {}).setdefault((it.src_line, it.level), it)
        for src in sorted({*self.loose, *self.tops}):
            self.headerless(src)

    def headerless(self, src: str) -> None:
        """A member with no one group of its own, as one record: its loose items and, under a program's group, its
        groups too (each a reference to that group's record)."""
        loose, tops = self.loose.get(src, {}), self.tops.get(src, {})
        if not loose and len(tops) < 2:
            return
        items = {**tops, **loose}
        ordered = [items[k] for k in sorted(items)]
        first = ordered[0]
        fields = []
        for it in ordered:
            base = first.offset if it.record is first.record else None
            if not it.children:
                fields.append(self.field(it, base))
                continue
            ref = {"cobol": it.name, "record": self.key(it), "offset": None if base is None else it.offset - base}
            if _table(it):
                ref["occurs"] = it.occurs
            if it.redefines:
                ref["redefines"] = it.redefines
            fields.append(ref)
        self.add(f"{self.rel(src)}#0#0", src, Path(src).stem.upper(), fields, None, None)

    def unit(self, it: L.Item) -> None:
        """A program's group holding one member's items and nothing else is that member's record, so the group read
        or written is that record. Items of its own, several members or an OCCURS: it is not."""
        if it.src_file != self.own or it.name == "FILLER":
            return
        key = None
        if it.children and not _table(it):
            src = it.children[0].src_file
            whole = all(c.src_file == src and self.member(c) for c in it.children) and not any(
                x.src_file == self.own for c in it.children for x in c.walk()
            )
            only = it.children[0]
            if whole and len(it.children) == 1 and only.children:
                key = None if _table(only) else self.key(only)
            elif whole:
                key = f"{self.rel(src)}#0#0"
        self.units.setdefault((self.program, it.name.upper()), set()).add(key)

    def declared(self, it: L.Item) -> None:
        """A named group the program's own text declares whole (one holding a COPY is left to its member)."""
        if it.src_file != self.own or not it.children or it.name == "FILLER":
            return
        if any(x.src_file != self.own for x in it.walk()):
            return
        self.own_group(f"{self.program}#{it.src_line}#{it.level}", it, self.fields(it, it.children))

    def own_group(self, key: str, it: L.Item, fields: list[dict]) -> None:
        within, up = "", it.parent
        while up is not None:
            within, up = f"{up.name}/{within}", up.parent
        entry = {"copybook": self.program, "cobol": it.name, "fields": fields,
                 "size": self.extent(it), "redefines": it.redefines, "program": True, "within": within}  # fmt: skip
        self.own_groups.setdefault(key, {}).setdefault(self.program, []).append(entry)

    def extent(self, group: L.Item) -> int:
        """The bytes the member itself declares: a program may add its own items under the group."""
        ends = [
            c.offset - group.offset + c.size * (c.occurs or 1)
            for c in group.children
            if c.src_file == group.src_file or self.member(c)
        ]
        return max(ends, default=0)

    def add(self, key: str, src: str, name: str, fields: list, size: int | None, redefines: str | None) -> None:
        entry = {"copybook": self.rel(src), "cobol": name, "fields": fields, "size": size, "redefines": redefines}
        self.found.setdefault(key, {}).setdefault(self.program, []).append(entry)

    def fields(self, group: L.Item, children: list[L.Item]) -> list[dict]:
        """The member's own items under `group`; another member's are a reference, the program's own are not part
        of the record."""
        out: list[dict] = []
        for c in children:
            if c.src_file != group.src_file:
                if self.member(c):
                    ref = self.key(c) if c.children else f"{self.rel(c.src_file)}#0#0"
                    if not any(f.get("record") == ref for f in out):
                        out.append({"cobol": c.name, "record": ref, "offset": c.offset - group.offset})
            elif c.children and c.src_file != self.own and (c.redefines or self.key(c) in self.keyed):
                nested = {"cobol": c.name, "record": self.key(c), "offset": c.offset - group.offset}
                if c.redefines:  # a variant: a record of its own
                    nested["redefines"] = c.redefines
                out.append(nested)
            else:
                out.append(self.field(c, group.offset))
        return out

    def field(self, it: L.Item, base: int | None) -> dict:
        out: dict[str, Any] = {
            "cobol": it.name,
            "offset": None if base is None else it.offset - base,
            "size": it.size,
            "occurs": it.occurs,
        }
        if it.occurs_min is not None:
            out.update({"occurs_min": it.occurs_min, "depending": it.depending})
        if it.children:
            out["fields"] = self.fields(it, it.children)
        else:
            out.update({"category": it.category, "usage": it.usage, "pic": it.picture() if it.pic else None,
                        "digits": it.digits, "scale": it.scale, "signed": it.signed})  # fmt: skip
            for flag in ("sign_leading", "sign_separate", "justified", "blank_when_zero"):
                if getattr(it, flag):
                    out[flag] = True
        if it.redefines:
            out["redefines"] = it.redefines
        if isinstance(self.uses, str):
            if self.uses and not it.children and it.name != "FILLER":
                out["literal_uses"] = {"values": [], "closed": True, "refused": self.uses}
        elif id(it) in self.uses:
            out["literal_uses"] = dict(self.uses[id(it)])
        if it.conditions:
            out["conditions"] = [{"cobol": c.name, "values": [_literal(v) for v in c.values]} for c in it.conditions]
        return out


def _shape(fields: list[dict]) -> list:
    """What makes two layouts the same record: bytes and types, never names (REPLACING renames) or 88s."""
    return [[f.get(k) for k in _SHAPE] + [bool(f.get("record")), _shape(f.get("fields") or [])] for f in fields]


def _merge(into: list[dict], other: list[dict]) -> None:
    """Another instance of the same shape: its names are aliases, its 88s join the field's."""
    for a, b in zip(into, other, strict=True):
        a.setdefault("aliases", set()).add(b["cobol"])
        for cond in b.get("conditions") or []:
            a.setdefault("conditions", []).append(cond)
        if "literal_uses" in a or "literal_uses" in b:
            x = a.setdefault("literal_uses", {"values": [], "closed": True, "refused": None})
            y = b.get("literal_uses") or {"values": [], "closed": True, "refused": "a program that does not read it"}
            x["values"] = sorted({*x["values"], *y["values"]})
            x["closed"] = x["closed"] and y["closed"]
            x["refused"] = x["refused"] or y["refused"]
        _merge(a.get("fields") or [], b.get("fields") or [])


def _variants(by_program: dict[str, list[dict]]) -> list[dict]:
    """The distinct layouts of one record, in the order the programs (sorted) first show them."""
    found: dict[str, dict] = {}
    for program in sorted(by_program):
        for inst in by_program[program]:
            sig = json.dumps([_shape(inst["fields"]), inst["size"]])
            v = found.get(sig)
            if v is None:
                v = found[sig] = {**inst, "programs": set(), "names": Counter()}
            else:
                _merge(v["fields"], inst["fields"])
            v["programs"].add(program)
            v["names"][inst["cobol"]] += 1
    return list(found.values())


def _leaf_names(fields: list[dict]) -> list[str]:
    out: list[str] = []
    for f in fields:
        if f["cobol"] != "FILLER":
            out.append(f["cobol"])
        out += _leaf_names(f.get("fields") or [])
    return out


def _prefix(fields: list[dict]) -> str:
    """The `CA-` every name of the record starts with ("" when they differ, or there is only one)."""
    names = _leaf_names(fields)
    heads = {n.split("-", 1)[0] for n in names}
    return heads.pop() + "-" if len(names) > 1 and len(heads) == 1 and all("-" in n for n in names) else ""


def _strip(name: str, prefix: str) -> str:
    rest = name[len(prefix) :] if prefix and name.startswith(prefix) else ""
    return rest if rest[:1].isalpha() else name


def _field_name(cobol: str, prefix: str) -> str:
    name = java_legal_chars(camel(_strip(cobol, prefix)))
    if name[:1].isdigit():
        name = "n" + name
    return name + "Value" if name in _JAVA_WORDS else name


# words that say what kind of thing a group is, not which one
_GENERIC_WORDS = frozenset({"AREA", "DATA", "KEY", "MSG", "REC", "RECORD"})


def _class_name(cobol: str, prefix: str) -> str:
    words = cobol.split("-")
    if len(words) > 1 and words[-1] in ("RECORD", "REC", "RECD"):
        words = words[:-1]
    rest = _strip("-".join(words), prefix).split("-")
    # ACCOUNT-DATA stays AccountData, not Data; CA-AREA stays CaArea, not Area
    if len(rest) == 1 and (len(prefix) > 3 or rest[0] in _GENERIC_WORDS):
        rest = words
    return java_class_base("_".join(rest), prefix="Record")


def _package(copybook: str) -> str:
    seg = java_legal_chars(Path(copybook).stem.lower())
    if seg[:1].isdigit():
        seg = "m" + seg
    return "domain." + (seg + "_" if seg in _JAVA_WORDS else seg)


# java.lang names a record of this class would hide
_JDK_NAMES = frozenset({"Character", "Error", "Exception", "Integer", "Module", "Object", "Process", "Record",
                        "String", "System", "Thread"})  # fmt: skip


def _unique(name: str, taken: set[str]) -> str:
    out, n = name, 2
    while out in taken:
        out, n = f"{name}{n}", n + 1
    taken.add(out)
    return out


def _expand(fields: list[dict], programs: set[str], by_key: dict[str, list[dict]]) -> list[dict]:
    """The fields with each nested record or REDEFINES variant written out, to compare what it holds."""
    out: list[dict] = []
    for f in fields:
        if f.get("record") in by_key:
            ref = max(by_key[f["record"]], key=lambda v: len(programs & v["programs"]))
            f = {**f, "size": ref["size"], "fields": _expand(ref["fields"], programs, by_key)}
        elif f.get("fields"):
            f = {**f, "fields": _expand(f["fields"], programs, by_key)}
        out.append(f)
    return out


def _value_sets(fields: list[dict]) -> list:
    """The 88 values of each field, in layout order."""
    out: list = []
    for f in fields:
        out.append(sorted({json.dumps(c["values"]) for c in f.get("conditions") or []}))
        out += _value_sets(f.get("fields") or [])
    return out


def _date_order(names: list[str]) -> list[str]:
    """["DAY", "MONTH", "YEAR"] in the record's order when its names are one date's three parts, else []."""
    heads = {n.rpartition("-")[0] for n in names}
    parts = [_DATE_PARTS.get(n.rpartition("-")[2], "") for n in names]
    return parts if len(heads) == 1 and sorted(parts) == ["DAY", "MONTH", "YEAR"] else []


class _Likeness:
    """What decides whether one record is another: layout, names without the record's prefix, 88 values."""

    def __init__(self, v: dict, by_key: dict[str, list[dict]]) -> None:
        fields = _expand(v["fields"], v["programs"], by_key)
        names = _leaf_names(fields)
        prefix = _prefix(fields)
        self.date = _date_order(names)
        self.tails = self.date or [_strip(n, prefix).replace("-", "") for n in names]
        self.layout = json.dumps([_shape(fields), v["size"]])
        self.values = json.dumps(_value_sets(fields))


def _merge_sets(
    pending: list[tuple], likeness: list[_Likeness], keys: dict, gloss: _Glossary, areas: set[str]
) -> list[list[int]]:
    """The indexes of `pending` that are one class each, in the order their first member appears. One named item is
    too little to tell records apart, except for the programs' I/O `areas` of one name (and at most one copybook's)."""
    buckets: dict[tuple, list[int]] = {}
    thin: dict[tuple, list[int]] = {}
    for i, (rid, _, conflict, _, v) in enumerate(pending):
        x = likeness[i]
        if not conflict and len(x.tails) > 1:
            buckets.setdefault((x.layout, tuple(x.tails), x.values), []).append(i)
        elif not conflict and x.tails and (rid in areas or not v.get("program")):
            thin.setdefault((x.layout, tuple(x.tails), x.values, v["cobol"]), []).append(i)
    for key, members in thin.items():
        if sum(not pending[i][4].get("program") for i in members) > 1:  # two copybooks' records stay two
            members = [i for i in members if pending[i][4].get("program")]
        if any(pending[i][0] in areas for i in members):
            buckets[key] = members
    sets: list[list[int]] = []
    for members in buckets.values():
        reviewed = {i: gloss.reviewed(keys[pending[i][0]]) for i in members}
        names = sorted({n for n in reviewed.values() if n})
        # two reviewed names are two classes; with at most one, it names the whole set
        groups = [[i for i in members if reviewed[i] == n] for n in (*names, None)] if len(names) > 1 else [members]
        sets += [g for g in groups if len({pending[i][4]["copybook"] for i in g}) > 1]
    merged = {i for g in sets for i in g}
    sets += [[i] for i in range(len(pending)) if i not in merged]
    return sorted(sets, key=min)


def _planned(sets: list[list[int]], pending: list, keyed: set[str]) -> list[list[int]]:
    """`sets` without program-private storage: a class only programs declare holds their level 01 groups, two
    programs' at least, or a record key or I/O area (`keyed`)."""
    out: list[list[int]] = []
    for members in sets:
        # a variant's id is its key and "/n"
        used = [i for i in members if keyed & {pending[i][0], pending[i][0].rpartition("/")[0]}]
        if all(pending[i][4].get("program") for i in members) and used:
            members = [i for i in members if i in used or not pending[i][4]["within"]]
        elif all(pending[i][4].get("program") for i in members):
            members = [i for i in members if not pending[i][4]["within"]]
            if len({pending[i][4]["copybook"] for i in members}) < 2:
                continue
        out.append(members)
    return sorted(out, key=min)


def _near_reason(a: _Likeness, b: _Likeness) -> str | None:
    """Why two records that look alike are still two classes (None when they do not look alike)."""
    if a.layout != b.layout:
        return "same names, different layout" if a.tails == b.tails and len(a.tails) > 1 else None
    if a.tails != b.tails:
        differ = [f"{x} / {y}" for x, y in zip(a.tails, b.tails, strict=True) if x != y]
        alike = len(a.tails) > 1 and len(differ) * 2 <= len(a.tails)
        return f"same layout, names differ: {', '.join(differ[:3])}" if alike else None
    if len(a.tails) < 2:
        return None
    return "88 values differ" if a.values != b.values else "reviewed names differ"


def _near_matches(sets: list[list[int]], pending: list, likeness: list[_Likeness], javas: list[str]) -> list[dict]:
    out: list[dict] = []
    for n, first in enumerate(sets):
        for m in range(n + 1, len(sets)):
            second = sets[m]
            if len({pending[i][4]["copybook"] for i in (*first, *second)}) < 2:
                continue  # one copybook's own groups are its author's business
            reason = _near_reason(likeness[first[0]], likeness[second[0]])
            if reason:
                out.append({"records": [javas[n], javas[m]], "reason": reason})
    return out


class _Glossary:
    def __init__(self, previous: dict | None) -> None:
        self.previous: dict[str, dict] = dict((previous or {}).get("names") or {})
        self.names: dict[str, dict] = dict(self.previous)  # an entry no program shows this time is kept
        self.classes = {e["java"] for e in self.previous.values() if e.get("kind") in ("class", "enum")}

    def reviewed(self, keys: list[str]) -> str | None:
        hits = (self.previous[k] for k in keys if k in self.previous)
        return next((e["java"] for e in hits if e.get("status", "seeded") != "seeded"), None)

    def earlier(self, keys: list[str]) -> str | None:
        return self.reviewed(keys) or next((self.previous[k]["java"] for k in keys if k in self.previous), None)

    def kept(self, keys: list[str], computed: str | None) -> str | None:
        """The earlier name to use. With `computed`, a seeded name counts only if it is that name (or numbered)."""
        java = self.earlier(keys)
        if computed is None or java is None or java == self.reviewed(keys):
            return java
        return java if java.rstrip("0123456789") == computed else None

    def put(self, key: str, java: str, kind: str) -> str:
        if self.names.get(key, {}).get("status", "seeded") == "seeded":
            self.names[key] = {"java": java, "kind": kind, "status": "seeded"}
        return java


def _field_keys(path: str, f: dict) -> list[str]:
    return [f"{path}/{n}" for n in (f["cobol"], *sorted(f.get("aliases", set()) - {f["cobol"]}))]


def _name_fields(
    fields: list[dict], path: str, prefix: str, owner: str, gloss: _Glossary, mirrors: list, fixed: dict[str, str]
) -> None:
    """Name the fields of one class. `mirrors`: (path, fields) of the other declarations merged into it, same shape;
    each gets the same names. `fixed`: COBOL name -> the Java name a merged value type gives it."""
    mine = [_field_keys(path, f) for f in fields]
    others = [[_field_keys(p, fs[i]) for p, fs in mirrors] for i in range(len(fields))]
    keys = [own + [k for ks in other for k in ks] for own, other in zip(mine, others, strict=True)]
    wanted = [fixed.get(f["cobol"]) for f in fields]
    # a group's class can be filed under the same path as the field holding it: its name is no field's
    named = [[k for k in ks if gloss.previous.get(k, {}).get("kind") != "class"] for ks in keys]
    taken = {java for java in (gloss.kept(k, w) for k, w in zip(named, wanted, strict=True)) if java}
    for i, (f, ks) in enumerate(zip(fields, keys, strict=True)):
        aliases = sorted(f.pop("aliases", set()) - {f["cobol"]})
        if aliases:
            f["aliases"] = aliases
        if f["cobol"] == "FILLER" and not f.get("fields"):
            continue
        # the key each declaration is filed under
        filed = [mine[i][0], *(other[0] for other in others[i])]
        java = ""
        if f["cobol"] != "FILLER":
            java = gloss.kept(named[i], wanted[i]) or _unique(wanted[i] or _field_name(f["cobol"], prefix), taken)
            f["java"] = java
            for k in filed:
                gloss.put(k, java, "field")
        if f.get("conditions") and java:
            enum = gloss.earlier([f"{k}#enum" for k in ks]) or _unique(
                owner + java[:1].upper() + java[1:], gloss.classes
            )  # fmt: skip
            constants: dict[str, dict] = {}
            taken_constants: set[str] = set()
            for c in f.pop("conditions"):
                values = json.dumps(c["values"])
                if values not in constants:
                    name = java_legal_chars(_strip(c["cobol"], prefix).replace("-", "_").upper())
                    name = "V_" + name if name[:1].isdigit() else name
                    constants[values] = {"java": _unique(name, taken_constants), "cobol": [], "values": c["values"]}
                if c["cobol"] not in constants[values]["cobol"]:
                    constants[values]["cobol"].append(c["cobol"])
            for k in filed:
                gloss.put(f"{k}#enum", enum, "enum")
            f["enum"] = {"java": enum, "constants": list(constants.values())}
        literal = f.pop("literal_uses", None)
        if literal and java and not f.get("enum") and not f.get("fields"):
            if literal["refused"] and literal["values"]:
                f["enum_refused"] = literal["refused"]
            elif not literal["refused"] and any(
                len(v) > _STATUS_WIDTH + 2 or " " in v.strip("'") for v in literal["values"]
            ):
                f["enum_refused"] = "a value is text, not a status code"
            elif not literal["refused"] and len(literal["values"]) >= 2:
                enum = gloss.earlier([f"{k}#enum" for k in ks]) or _unique(
                    owner + java[:1].upper() + java[1:], gloss.classes
                )  # fmt: skip
                taken_constants = set()
                constants_list = []
                for v in literal["values"]:
                    name = java_legal_chars(v.strip("'").replace("-", "_").replace(" ", "_").upper())
                    name = "V_" + name if not name or name[:1].isdigit() else name
                    constants_list.append({"java": _unique(name, taken_constants), "cobol": [], "values": [v]})
                for k in filed:
                    gloss.put(f"{k}#enum", enum, "enum")
                f["enum"] = {"java": enum, "constants": constants_list, "source": "literals"}
                if not literal["closed"]:
                    f["enum"]["open"] = True
        if f.get("fields"):
            below = [(other[0], fs[i]["fields"]) for other, (_, fs) in zip(others[i], mirrors, strict=True)]
            _name_fields(f["fields"], mine[i][0], prefix, owner, gloss, below, fixed)


def _unit_classes(
    units: dict[tuple[str, str], set[str | None]], by_key: dict[str, list[dict]], records: list[dict]
) -> dict[tuple[str, str], str]:
    """(program, group name) -> the class of the one record every group of that name in the program is."""
    java = {i: r["java"] for r in records for i in (r["id"], *(m["id"] for m in r.get("merged", [])))}
    out: dict[tuple[str, str], str] = {}
    for (program, area), keys in units.items():
        key = next(iter(keys)) if len(keys) == 1 else None
        rids = [
            key if n == 1 else f"{key}/{n}"
            for n, v in enumerate(by_key.get(key or "", []), 1)
            if program in v["programs"]
        ]
        if len(rids) == 1 and rids[0] in java:  # a program with two layouts of the member names neither
            out[(program, area)] = java[rids[0]]
    return out


def _computed_name(members: list[int], pending: list, likeness: list[_Likeness]) -> tuple[int, str, bool, str]:
    """(lead, prefix, is a date, name) of one class, from its records alone."""
    # a copybook's declaration stands for the class, the one most programs copy
    lead = max(members, key=lambda i: (not pending[i][4].get("program"), len(pending[i][4]["programs"]), -i))
    rid, v = pending[lead][0], pending[lead][4]
    date = likeness[lead].date if len(members) > 1 else []
    # a REDEFINES prefix, or the date's qualifier, is dropped from the names
    own = v["fields"]
    if rid.endswith("#0#0"):  # the groups a whole member also references do not rename its own items
        own = [f for f in own if "record" not in f] or own
    prefix = _prefix(own)
    if date:
        return lead, prefix, True, "Date" + "".join(part[0] for part in date).title()
    java = _class_name(v["cobol"].removeprefix("WS-") if v.get("program") else v["cobol"], prefix)
    return lead, prefix, False, java + "Record" if java in _JDK_NAMES else java


def _plan_records(
    found: dict,
    own_groups: dict,
    previous: dict | None,
    units: dict[tuple[str, str], set[str | None]],
    keyed: set[str],
    areas: set[str],
) -> tuple[list[dict], list[dict], dict, dict[tuple[str, str], str]]:
    gloss = _Glossary(previous)
    records: list[dict] = []
    ids: dict[str, str] = {}  # the record key -> the id of its first variant

    def declared_at(k: str) -> tuple[str, int, str]:
        return k.rsplit("#", 2)[0], int(k.rsplit("#", 2)[1]), k

    # the programs' own groups come after every copybook record, so they never take a copybook class's name
    order = [*sorted(found, key=declared_at), *sorted(own_groups, key=declared_at)]
    pending = []
    by_key: dict[str, list[dict]] = {}
    for key in order:
        variants = by_key[key] = _variants(found[key] if key in found else own_groups[key])
        for n, v in enumerate(variants, 1):
            names = sorted(v.pop("names").items(), key=lambda kv: (-kv[1], kv[0]))
            v["cobol"] = names[0][0]
            aliases = sorted(name for name, _ in names[1:])
            rid = key if n == 1 else f"{key}/{n}"
            ids.setdefault(key, rid)
            pending.append((rid, n, len(variants) > 1, aliases, v))
    keys = {}
    # the paths of the programs' groups that are I/O areas or keys: what they nest is their field too
    units_of = tuple(
        f"{v['copybook']}/{v['within']}{v['cobol']}/"
        for rid, *_, v in pending
        if v.get("program") and (keyed | areas) & {rid, rid.rpartition("/")[0]}
    )
    for rid, _, _, aliases, v in pending:
        # a nested program group's path is also its parent's field: its class is filed apart
        own_ids = {rid, rid.rpartition("/")[0]}
        apart = ""
        if v.get("within"):
            if keyed & own_ids:
                apart = "#key"
            elif areas & own_ids or f"{v['copybook']}/{v['within']}".startswith(units_of):
                apart = "#io"
        keys[rid] = [f"{v['copybook']}/{v.get('within', '')}{name}{apart}" for name in (v["cobol"], *aliases)]
    likeness = [_Likeness(v, by_key) for *_, v in pending]  # before any merge changes the fields
    sets = _planned(_merge_sets(pending, likeness, keys, gloss, areas), pending, keyed | areas)
    computed_names = [_computed_name(members, pending, likeness) for members in sets]
    taken_by = Counter(name for *_, name in computed_names)
    for members, (lead, prefix, is_date, name) in zip(sets, computed_names, strict=True):
        rid, n, conflict, aliases, v = pending[lead]
        rest = [pending[i] for i in members if i != lead]
        every = [k for i in members for k in keys[pending[i][0]]]  # copybook order: the first earlier name wins
        date = likeness[lead].date if is_date else []
        mirrors, fixed = [], {}
        for other_rid, _, _, _, other in rest:
            ids[other_rid] = rid
            mirrors.append((keys[other_rid][0], other["fields"]))
        if date:
            for f in (*v["fields"], *(f for _, fs in mirrors for f in fs)):
                part = _DATE_PARTS.get(f["cobol"].rpartition("-")[2])  # a FILLER separator is no part
                if part:
                    fixed[f["cobol"]] = part.lower()
        for _, fields in mirrors:
            _merge(v["fields"], fields)
        base = gloss.kept(every, name if is_date else None)
        if base is None:
            # programs' own records of one name: a number says nothing, the declaring program says which
            if v.get("program") and not is_date and taken_by[name] > 1:
                name = java_class_base(Path(v["copybook"]).stem.lower()) + name
            java = _unique(name, gloss.classes)
        else:  # the reviewed name is the first variant's; a conflicting layout is told apart by its number
            java = base if n == 1 else _unique(f"{base}{n}", gloss.classes)
        if n == 1:
            for i in members:
                gloss.put(keys[pending[i][0]][0], java, "class")
        _name_fields(v["fields"], keys[rid][0], prefix, java, gloss, mirrors, fixed)
        programs = sorted(set().union(*(pending[i][4]["programs"] for i in members)))
        spelled = {v["cobol"], *aliases, *(name for r in rest for name in (r[4]["cobol"], *r[3]))}
        record = {"id": rid, "copybook": v["copybook"], "cobol": v["cobol"], "aliases": sorted(spelled - {v["cobol"]}),
                  "java": java, "package": "domain.common" if date or v.get("program") else _package(v["copybook"]),
                  "programs": programs,
                  "shared": len(programs) > 1, "conflict": conflict, "redefines": v["redefines"], "size": v["size"],
                  "fields": v["fields"]}  # fmt: skip
        if v.get("program"):
            record["declared"] = "program"
        if rest:
            record["merged"] = [
                {"id": r[0], "copybook": r[4]["copybook"], "cobol": r[4]["cobol"], "programs": sorted(r[4]["programs"])}
                | ({"declared": "program"} if r[4].get("program") else {})
                for r in rest
            ]
        records.append(record)
    _resolve_references(records, ids)
    near = _near_matches(sets, pending, likeness, [r["java"] for r in records])
    return records, near, {"names": dict(sorted(gloss.names.items()))}, _unit_classes(units, by_key, records)


def _resolve_references(records: list[dict], ids: dict[str, str]) -> None:
    by_id = {r["id"]: r for r in records}

    def walk(fields: list[dict], programs: set[str]) -> None:
        for f in fields:
            if f.get("record") in ids:
                first = ids[f["record"]]
                # the variant of the referenced record these programs use
                variants = [r for i, r in by_id.items() if i == first or i.startswith(f"{first}/")]
                best = max(variants, key=lambda r: len(programs & set(r["programs"])))
                f["record"], f["type"] = best["id"], best["java"]
            walk(f.get("fields") or [], programs)

    for r in records:
        walk(r["fields"], set(r["programs"]))


def _plan_adapters(
    scans: dict, records: list[dict], glossary: dict, units: dict[tuple[str, str], str]
) -> tuple[list[dict], dict]:
    """The adapters, named after the records so no record's name moves."""
    gloss = _Glossary(glossary)
    gloss.classes.update(r["java"] for r in records)

    def name_class(key: str, resource: str, suffix: str) -> str:
        base = _class_name(resource.replace(".", "-"), "")
        computed = base if base.endswith(suffix) else base + suffix
        keys = [f"adapter:{key}"]
        return gloss.put(keys[0], gloss.kept(keys, computed) or _unique(computed, gloss.classes), "class")

    adapters = A.plan_adapters(scans, records, name_class, units)
    return adapters, {"names": dict(sorted(gloss.names.items()))}


def seed(
    root: Path, copy_dirs: list[Path] | None = None, project: Path | None = None, previous: dict | None = None
) -> tuple[dict, dict]:
    """(plan, glossary) of the estate at `root`. `project`: a generated project whose port tickets carry the
    engine's COPY resolution. `previous`: an earlier glossary, whose names win."""
    root = root.resolve()
    programs = _files(root, tuple({e.lower() for e in S.PROGRAM_EXTS}))
    members = _files(root, _MEMBER_SUFFIXES)
    dirs = [d.resolve() for d in copy_dirs] if copy_dirs else sorted({p.parent for p in members})
    found: dict[str, dict[str, list[dict]]] = {}
    own_groups: dict[str, dict[str, list[dict]]] = {}
    unreadable: list[dict] = []
    scans: dict[str, dict] = {}
    unscanned: list[dict] = []
    units: dict[tuple[str, str], set[str | None]] = {}
    keyed: set[str] = set()
    areas: set[str] = set()
    parsed: list[tuple[_Reader, list[L.Item], dict, dict]] = []
    with tempfile.TemporaryDirectory(prefix="shared-domain-") as tmp:
        bms = Path(tmp).resolve()
        screens = set(S.bms_copybooks(_files(root, (".bms",)), bms))
        for d in dirs:  # a map the estate ships is read from the estate, not twice
            for p in d.iterdir():
                if p.suffix.lower() in _MEMBER_SUFFIXES and p.stem.upper() in screens:
                    (bms / f"{p.stem.upper()}.cpy").unlink(missing_ok=True)
        search = [*dirs, bms, _SHIPPED]
        for path in programs:
            name = path.relative_to(root).as_posix()
            try:
                engine = S.engine_copies_from_ticket(project, path) if project else None
                lines = S.program_lines(path, search, engine)
                records = L.parse(lines)
            except Exception as e:  # any refusal or parse failure: the program is listed, never silently left out
                why = str(e).replace(str(bms), "<bms>").replace(f"{root}{os.sep}", "")
                unreadable.append({"program": name, "reason": f"{type(e).__name__}: {why}"})
                continue
            try:
                uses: dict[int, dict] | str = SL.literal_uses(lines, records)
            except Exception as e:  # its fields are not candidates; the plan says why
                uses = f"{name} not read ({type(e).__name__})"
            reader = _Reader(root, name, path, screens, found, own_groups, uses, units, keyed)
            groups: dict[str, L.Item] = {}
            io_groups: dict[str, L.Item] = {}
            try:
                scans[name] = A.scan(lines, records)
                groups, io_groups = scans[name]["key_groups"], scans[name]["area_groups"]
                keyed.update(k for k in map(reader.key_of, groups.values()) if k)
            except Exception as e:  # its records stay in the plan; its resources are listed as not read
                unscanned.append({"program": name, "reason": f"{type(e).__name__}: {e}".replace(str(bms), "<bms>")})
            parsed.append((reader, records, groups, io_groups))
        for reader, records, groups, io_groups in parsed:  # every program's keys are known before any record is read
            reader.read(records)
            reader.key_units(groups)
            areas |= reader.area_units(io_groups)
    planned, near, glossary, classes = _plan_records(found, own_groups, previous, units, keyed, areas)
    adapters, glossary = _plan_adapters(scans, planned, glossary, classes)
    packages: dict[str, list[str]] = {}
    for r in (*planned, *adapters):
        packages.setdefault(r["package"], []).append(r["java"])
    plan = {
        "programs": len(programs),
        "unreadable": unreadable,
        "screen_maps": sorted(screens),
        "packages": {k: sorted(v) for k, v in sorted(packages.items())},
        "records": planned,
        "near_matches": near,
        "adapters": adapters,
        "adapters_unnamed": [
            {"program": name, "command": command, "names": what}
            for name, result in sorted(scans.items())
            for command, what in sorted(set(result["unnamed"]))
        ],
        "adapters_unread": unscanned,
    }
    return plan, glossary


_SHOWN = 6  # programs, names or declarations listed per line; the rest are counted


def _listed(names: list[str]) -> str:
    """The first few names, quoted, and a count of the rest."""
    more = f" and {len(names) - _SHOWN} more" if len(names) > _SHOWN else ""
    return ", ".join(f"`{n}`" for n in names[:_SHOWN]) + more


def _field_lines(fields: list[dict], depth: int) -> list[str]:
    """One line per field of the plan (FILLER has no name to reuse; its own children do)."""
    out: list[str] = []
    for f in fields:
        pad = "  " * depth
        if f["cobol"] == "FILLER":
            out += _field_lines(f.get("fields") or [], depth)
            continue
        if "record" in f:  # a group another copybook, or a REDEFINES variant, declares
            kind = f" (redefines `{f['redefines']}`)" if f.get("redefines") else ""
            out.append(f"{pad}- `{f['cobol']}` is record `{f.get('type', f['record'])}`{kind}")
            continue
        notes = [f"PIC {f['pic']}"] if f.get("pic") else []
        if f.get("usage") and f["usage"] != "DISPLAY":
            notes.append(str(f["usage"]))
        if f.get("occurs", 1) > 1 or f.get("depending"):
            notes.append(f"OCCURS {f['occurs']}" + (f" on `{f['depending']}`" if f.get("depending") else ""))
        if f.get("redefines"):
            notes.append(f"redefines `{f['redefines']}`")
        if f.get("aliases"):
            notes.append("also " + _listed(f["aliases"]))
        out.append(f"{pad}- `{f['cobol']}` -> `{f['java']}`" + (f" ({'; '.join(notes)})" if notes else ""))
        enum = f.get("enum")
        if enum:
            constants = ", ".join(f"{c['java']} = {' / '.join(c['values'])}" for c in enum["constants"])
            out.append(f"{pad}  enum `{enum['java']}`: {constants}")
            if enum.get("source") == "literals":
                more = "; a group holding it is also named, so other values may arrive" if enum.get("open") else ""
                out.append(f"{pad}  (no 88: the values are the literals the code moves and tests{more})")
        out += _field_lines(f.get("fields") or [], depth + 1)
    return out


def _areas(found: list[dict]) -> str:
    named = [f"`{x['cobol']}`" + (f" (`{x['record']}`)" if x.get("record") else "") for x in found[:_SHOWN]]
    return ", ".join(named)


def _adapter_lines(plan: dict, wanted: set[str], written: dict[str, list[str]]) -> list[str]:
    """The adapters the case's programs use, and what could not be given one."""
    out: list[str] = []
    for a in plan.get("adapters") or []:
        if not wanted & set(a["programs"]):
            continue
        others = sorted(set(a["programs"]) - wanted)
        out += ["", f"### `{a['java']}` (`{a['package']}`)", "", f"{A.KINDS[a['kind']][1]} `{a['resource']}`."]
        if others:
            out.append(f"Also used by {_listed(others)}.")
        for path in written.get(a["java"], []):
            out.append(f"**Already written:** `{path}`. Reuse or extend it; its name and package win.")
        out.append("")
        for op in a["operations"]:
            more = f" with {_areas(op['areas'])}" if op["areas"] else ""
            more += f", keyed by {_areas(op['keys'])}" if op.get("keys") else ""
            here = "" if wanted & set(op["programs"]) else " (other programs only)"
            out.append(f"- `{op['java']}`: `{op['verb']}`{more}{here}")
    if out:
        out = ["", "## Shared adapter interfaces", "", "One interface per resource, for every program using it.", *out]
    missed = [u for u in plan.get("adapters_unnamed") or [] if u["program"] in wanted]
    out += [""] if missed else []
    out += [f"- **No shared adapter:** `{u['program']}` `{u['command']}` names `{u['names']}`." for u in missed]
    out += [
        f"- **Resources not read:** `{u['program']}` ({u['reason']})."
        for u in plan.get("adapters_unread") or []
        if u["program"] in wanted
    ]
    return out


def prompt_section(plan: dict, programs: list[str], written: dict[str, list[str]] | None = None) -> str:
    """The part of a cleanup prompt that names what `programs` (paths relative to the estate) share with the rest of
    the estate. `written`: class name -> the files an earlier cleanup or target already declares it in."""
    wanted = set(programs)
    records = [r for r in plan["records"] if wanted & set(r["programs"])]
    records.sort(key=lambda r: not r["shared"])  # stable: the plan's order within each half
    unreadable = {u["program"]: u["reason"] for u in plan["unreadable"]}
    out = [
        "## Shared domain classes and names of this estate (#10923)",
        "",
        "Use these class, field, enum and constant names. A shared record is one class for every program that copies it.",
        "",
    ]
    out += [
        f"- **Not in the plan:** `{p}` could not be read ({unreadable[p]})." for p in sorted(wanted & set(unreadable))
    ]
    if not records:
        out.append("No record of an estate copybook was found for this case's programs.")
    for r in records:
        others = sorted(set(r["programs"]) - wanted)
        size = f", {r['size']} bytes" if r["size"] is not None else ""
        out += ["", f"### `{r['java']}` (`{r['package']}`)", ""]
        if r.get("declared"):
            out.append(f"COBOL `{r['cobol']}`, declared in program `{r['copybook']}` itself, not a copybook{size}.")
        else:
            out.append(f"COBOL `{r['cobol']}` of `{r['copybook']}`{size}.")
        if r["aliases"]:
            out.append("Also named " + _listed(r["aliases"]) + ".")
        if r.get("merged"):
            books = sorted({m["copybook"] for m in r["merged"] if not m.get("declared")} - {r["copybook"]})
            by_hand = sorted({m["copybook"] for m in r["merged"] if m.get("declared")})
            if books:
                out.append(f"One class for the same layout in {_listed(books)} too.")
            if by_hand:
                out.append(f"Also declared by hand in {_listed(by_hand)}.")
        if others:
            out.append(f"Also used by {_listed(others)}.")
        elif not r["shared"]:
            out.append("Only this case uses it.")
        if r["conflict"]:
            out.append("**Layout conflict:** another record from the same declaration differs; do not merge them.")
        for near in plan.get("near_matches") or []:
            if r["java"] in near["records"]:
                other = near["records"][1 - near["records"].index(r["java"])]
                out.append(f"Looks like `{other}` but is a separate class: {near['reason']}.")
        for path in (written or {}).get(r["java"], []):
            out.append(
                f"**Already written:** `{path}`. Check it holds this record, then reuse or extend it; its name "
                "and package win."
            )
        out += ["", *_field_lines(r["fields"], 0)]
    out += _adapter_lines(plan, wanted, written or {})
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Seed an estate's shared domain plan and naming glossary (#10923).")
    ap.add_argument("estate", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="directory for domain_plan.json and glossary.json")
    ap.add_argument("--copy-dir", type=Path, action="append", help="a copybook directory (repeatable)")
    ap.add_argument("--project", type=Path, help="a generated project, for the engine's COPY resolution")
    ap.add_argument("--glossary", type=Path, help="an earlier glossary.json: its names win")
    args = ap.parse_args(argv)
    if not args.estate.is_dir():
        ap.error(f"{args.estate} is not a directory")
    previous = json.loads(args.glossary.read_text(encoding="utf-8")) if args.glossary else None
    plan, glossary = seed(args.estate, args.copy_dir, args.project, previous)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, doc in (("domain_plan.json", plan), ("glossary.json", glossary)):
        (args.out / name).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    records = plan["records"]
    print(
        f"{plan['programs']} programs ({len(plan['unreadable'])} unreadable), {len(records)} records, "
        f"{sum(r['shared'] for r in records)} shared, {sum(r['conflict'] for r in records)} in conflict, "
        f"{sum(bool(r.get('merged')) for r in records)} merged, {len(plan['near_matches'])} near matches, "
        f"{len(plan['adapters'])} adapters ({sum(a['shared'] for a in plan['adapters'])} shared), "
        f"{len(glossary['names'])} names -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
