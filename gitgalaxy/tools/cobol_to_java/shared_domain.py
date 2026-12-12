"""The estate's shared domain plan and naming glossary, seeded from its copybooks (#10923).

A cleanup pass (#10900) reads one program at a time, so on its own an estate ends with several slightly different
`Customer` classes. This reads every program the way the translator does (COPY expanded, records laid out) and
writes down which record groups they share, what each group holds, and one Java name per COBOL name. Nothing here
changes a translation: the two files are input to the cleanup passes, and a person reviews them.

    python -m gitgalaxy.tools.cobol_to_java.shared_domain ESTATE --out DIR [--copy-dir D ...]
        [--project GENERATED] [--glossary EARLIER/glossary.json]

A record is one group of one copybook, identified by where the copybook declares it, so COPY ... REPLACING that
only renames it stays one record. A different layout of it is a separate variant marked `conflict`, never merged.
A name in an earlier glossary (reviewed or not) always wins over the seeded one.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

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


class _Reader:
    """One program's records, added to `found`: (copybook, declaring line, level) -> program -> instances."""

    def __init__(self, root: Path, program: str, program_file: Path, excluded: set[str], found: dict) -> None:
        self.root, self.program, self.own = root, program, str(program_file)
        self.excluded, self.found = excluded, found
        self.loose: dict[str, dict[tuple[int, int], L.Item]] = {}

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

    def read(self, records: list[L.Item]) -> None:
        for record in records:
            for it in record.walk():
                if not self.member(it):
                    continue
                root = it.parent is None or it.parent.src_file != it.src_file
                if it.children and (root or it.redefines):
                    self.add(
                        self.key(it), it.src_file, it.name, self.fields(it, it.children), self.extent(it), it.redefines
                    )
                elif root and not it.children:
                    self.loose.setdefault(it.src_file, {}).setdefault((it.src_line, it.level), it)
        for src, items in sorted(self.loose.items()):
            ordered = [items[k] for k in sorted(items)]
            first = ordered[0]
            fields = [self.field(it, first.offset if it.record is first.record else None) for it in ordered]
            self.add(f"{self.rel(src)}#0#0", src, Path(src).stem.upper(), fields, None, None)

    def extent(self, group: L.Item) -> int:
        """The bytes the member itself declares: a program may add its own items under the group."""
        ends = [c.offset - group.offset + c.size * (c.occurs or 1) for c in group.children if self.member(c)]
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
            elif c.children and c.redefines:  # a variant: a record of its own
                out.append({"cobol": c.name, "record": self.key(c), "offset": c.offset - group.offset,
                            "redefines": c.redefines})  # fmt: skip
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


def _class_name(cobol: str, prefix: str) -> str:
    words = cobol.split("-")
    if len(words) > 1 and words[-1] in ("RECORD", "REC", "RECD"):
        words = words[:-1]
    rest = _strip("-".join(words), prefix).split("-")
    if len(prefix) > 3 and len(rest) == 1:  # ACCOUNT-DATA stays AccountData, not Data
        rest = words
    return java_class_base("_".join(rest), prefix="Record")


def _package(copybook: str) -> str:
    seg = java_legal_chars(Path(copybook).stem.lower())
    if seg[:1].isdigit():
        seg = "m" + seg
    return "domain." + (seg + "_" if seg in _JAVA_WORDS else seg)


def _unique(name: str, taken: set[str]) -> str:
    out, n = name, 2
    while out in taken:
        out, n = f"{name}{n}", n + 1
    taken.add(out)
    return out


class _Glossary:
    def __init__(self, previous: dict | None) -> None:
        self.previous: dict[str, dict] = dict((previous or {}).get("names") or {})
        self.names: dict[str, dict] = dict(self.previous)  # an entry no program shows this time is kept
        self.classes = {e["java"] for e in self.previous.values() if e.get("kind") in ("class", "enum")}

    def earlier(self, keys: list[str]) -> str | None:
        return next((self.previous[k]["java"] for k in keys if k in self.previous), None)

    def put(self, key: str, java: str, kind: str) -> str:
        self.names.setdefault(key, {"java": java, "kind": kind, "status": "seeded"})
        return java


def _name_fields(fields: list[dict], path: str, prefix: str, owner: str, gloss: _Glossary) -> None:
    keys = [
        [f"{path}/{n}" for n in (f["cobol"], *sorted(f.get("aliases", set()) - {f["cobol"]}))] for f in fields
    ]  # fmt: skip
    taken = {java for java in (gloss.earlier(k) for k in keys) if java}
    for f, ks in zip(fields, keys, strict=True):
        aliases = sorted(f.pop("aliases", set()) - {f["cobol"]})
        if aliases:
            f["aliases"] = aliases
        if f["cobol"] == "FILLER":
            continue
        java = gloss.earlier(ks) or _unique(_field_name(f["cobol"], prefix), taken)
        f["java"] = gloss.put(ks[0], java, "field")
        if f.get("conditions"):
            enum_key = f"{ks[0]}#enum"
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
            f["enum"] = {"java": gloss.put(enum_key, enum, "enum"), "constants": list(constants.values())}
        if f.get("fields"):
            _name_fields(f["fields"], ks[0], prefix, owner, gloss)


def _plan_records(found: dict, previous: dict | None) -> tuple[list[dict], dict]:
    gloss = _Glossary(previous)
    records: list[dict] = []
    ids: dict[str, str] = {}  # the record key -> the id of its first variant
    order = sorted(found, key=lambda k: (k.rsplit("#", 2)[0], int(k.rsplit("#", 2)[1]), k))
    pending = []
    for key in order:
        variants = _variants(found[key])
        for n, v in enumerate(variants, 1):
            names = sorted(v.pop("names").items(), key=lambda kv: (-kv[1], kv[0]))
            v["cobol"] = names[0][0]
            aliases = sorted(name for name, _ in names[1:])
            rid = key if n == 1 else f"{key}/{n}"
            ids.setdefault(key, rid)
            pending.append((rid, n, len(variants) > 1, aliases, v))
    keys = {rid: [f"{v['copybook']}/{name}" for name in (v["cobol"], *aliases)] for rid, _, _, aliases, v in pending}
    for rid, n, conflict, aliases, v in pending:
        prefix = _prefix(v["fields"])
        base = gloss.earlier(keys[rid])
        if base is None:
            java = _unique(_class_name(v["cobol"], prefix), gloss.classes)
        else:  # the reviewed name is the first variant's; a conflicting layout is told apart by its number
            java = base if n == 1 else _unique(f"{base}{n}", gloss.classes)
        if n == 1:
            gloss.put(keys[rid][0], java, "class")
        _name_fields(v["fields"], keys[rid][0], prefix, java, gloss)
        programs = sorted(v["programs"])
        records.append(
            {"id": rid, "copybook": v["copybook"], "cobol": v["cobol"], "aliases": aliases, "java": java,
             "package": _package(v["copybook"]), "programs": programs, "shared": len(programs) > 1,
             "conflict": conflict, "redefines": v["redefines"], "size": v["size"], "fields": v["fields"]}
        )  # fmt: skip
    _resolve_references(records, ids)
    return records, {"names": dict(sorted(gloss.names.items()))}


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
    unreadable: list[dict] = []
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
                records = L.parse(S.program_lines(path, search, engine))
            except Exception as e:  # any refusal or parse failure: the program is listed, never silently left out
                why = str(e).replace(str(bms), "<bms>").replace(f"{root}{os.sep}", "")
                unreadable.append({"program": name, "reason": f"{type(e).__name__}: {why}"})
                continue
            _Reader(root, name, path, screens, found).read(records)
    planned, glossary = _plan_records(found, previous)
    packages: dict[str, list[str]] = {}
    for r in planned:
        packages.setdefault(r["package"], []).append(r["java"])
    plan = {
        "programs": len(programs),
        "unreadable": unreadable,
        "screen_maps": sorted(screens),
        "packages": {k: sorted(v) for k, v in sorted(packages.items())},
        "records": planned,
    }
    return plan, glossary


_SHOWN_PROGRAMS = 6  # sharing programs named per record; the rest are counted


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
            notes.append("also " + ", ".join(f"`{a}`" for a in f["aliases"]))
        out.append(f"{pad}- `{f['cobol']}` -> `{f['java']}`" + (f" ({'; '.join(notes)})" if notes else ""))
        enum = f.get("enum")
        if enum:
            constants = ", ".join(f"{c['java']} = {' / '.join(c['values'])}" for c in enum["constants"])
            out.append(f"{pad}  enum `{enum['java']}`: {constants}")
        out += _field_lines(f.get("fields") or [], depth + 1)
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
        out.append(f"COBOL `{r['cobol']}` of `{r['copybook']}`{size}.")
        if r["aliases"]:
            out.append("Also named " + ", ".join(f"`{a}`" for a in r["aliases"]) + ".")
        if others:
            more = f" and {len(others) - _SHOWN_PROGRAMS} more" if len(others) > _SHOWN_PROGRAMS else ""
            out.append("Also used by " + ", ".join(f"`{p}`" for p in others[:_SHOWN_PROGRAMS]) + more + ".")
        elif not r["shared"]:
            out.append("Only this case uses it.")
        if r["conflict"]:
            out.append("**Layout conflict:** another record from the same declaration differs; do not merge them.")
        for path in (written or {}).get(r["java"], []):
            out.append(
                f"**Already written:** `{path}`. Check it holds this record, then reuse or extend it; its name "
                "and package win."
            )
        out += ["", *_field_lines(r["fields"], 0)]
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
        f"{len(glossary['names'])} names -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
