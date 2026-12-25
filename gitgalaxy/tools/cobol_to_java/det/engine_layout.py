"""#5649: the record layouts the translator takes from the engine (GalaxyIR.record_layout), at its own POINTER width.

The engine computes every record's storage once (offsets, lengths, OCCURS widths, REDEFINES overlays, the stand-in
copybooks of core/copy_libraries); the translator lays the record out at its storage's POINTER width
(det.cics.POINTER_BYTES: GnuCOBOL x86-64, oracle_assumptions.md C9) and takes the engine's numbers for every record the
engine reads at the same file / line / level. A record outside the estate (a BMS
symbolic map the translator generates, a stand-in rooted record, the special registers it adds) keeps the
translator's own layout: the engine has no entry for it.

The one mode (`EngineLayouts.mode`, "engine"): the elementary items take the engine's offsets and widths; each group,
REDEFINES overlay and the record follow from them. The check mode that ran the translator's own computation beside the
engine's, and refused on any difference, is gone (#5649): one release of agreement on the burned estates was the bar.
SYNCHRONIZED (#5694): the translator's own layout models no SYNC slack; the engine does (#4266), so the engine's slack
offsets are taken, a POINTER SYNC at the width in use. A level-01 SYNC item starts its record and has no slack.
A record whose items do not pair one to one with the engine's fields (a name or count that differs), or whose width
the engine does not know (an unexpanded COPY), refuses: there is nothing to consume."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java.det.layout import Item, LayoutError

MODES = ("engine",)
_IRS: dict[Path, Any] = {}  # one load of each scan DB per process
_IRS_LOCK = threading.Lock()


class LayoutDisagrees(LayoutError):
    """The engine's layout of a record cannot be consumed: its width is unknown or its fields do not pair with the record."""


def elementary(rec: Item) -> list[Item]:
    """The elementary storage items of a record in storage order, REDEFINES subtrees (below the root) left out: the
    items GalaxyIR.record_layout lists as its `fields`."""
    out: list[Item] = []

    def walk(it: Item) -> None:
        if it.level in (66, 88) or (it is not rec and it.redefines):
            return
        if it.children and it.pic is None:
            for c in it.children:
                walk(c)
            return
        if it.pic is None and it.usage == "DISPLAY":
            return  # an empty group: no storage of its own
        out.append(it)

    walk(rec)
    return out


def _closure(ir: Any, ef: Any) -> list[Any]:
    """Every copybook file the program's COPYs reach, transitively."""
    seen: dict[str, Any] = {}
    todo = [ef]
    while todo:
        f = todo.pop()
        for c in ir._copy_files(f):
            if c.file_path not in seen:
                seen[c.file_path] = c
                todo.append(c)
    return list(seen.values())


@dataclass
class EngineRecords:
    """The engine's records of one program, found by where the translator read them: (file, line, level), or by
    (name, level) for a record a section-level COPY ... REPLACING built (#4472: GalaxyIR places those at the COPY
    statement's line, under their replaced names)."""

    ir: Any
    ef: Any
    by_loc: dict[tuple[str, int, int], tuple[Any, Any]] = field(default_factory=dict)
    replaced_roots: dict[tuple[str, int], Any] = field(default_factory=dict)

    @classmethod
    def of(cls, ir: Any, ef: Any) -> EngineRecords:
        out = cls(ir, ef)
        closure = [ef, *_closure(ir, ef)]
        for f in [
            *closure,
            *(s for g in closure for s in getattr(g, "stand_in_copies", [])),
        ]:  # + the shipped stand-ins (#5649)
            for it in f.data_items:
                out.by_loc.setdefault((f.file_path, it.line, it.level), (f, it))
        copied = {id(it) for it in ef.copied_items}
        for r in ef.records:
            if id(r) in copied:
                out.replaced_roots.setdefault(((r.name or "").upper(), r.level), r)
        return out

    def find(self, name: str | None, file: str, line: int, level: int) -> tuple[Any, Any, list | None] | None:
        """(owner file, engine item, the copy extension) of the record the translator read at `file` (repo-relative)
        / `line`, or None when the engine reads none there."""
        hit = self.by_loc.get((file, line, level))
        root = self.replaced_roots.get(((name or "").upper(), level))
        if root is not None:
            hit = (self.ef, root)
        if hit is None:
            return None
        owner, item = hit
        ext = None
        if owner is not self.ef:  # a copied record continued in the program (GalaxyIR._copy_extension)
            roots = [r for r in owner.records if r.level not in (66, 88)]
            if roots and roots[-1] is item:
                ext = self.ir._copy_extension(self.ef, owner) or None
        return owner, item, ext

    def layout(self, name: str | None, file: str, line: int, level: int, pointer_bytes: int) -> dict | None:
        """GalaxyIR.record_layout of the record at `file` / `line` / `level` at `pointer_bytes`; None: not read."""
        hit = self.find(name, file, line, level)
        if hit is None:
            return None
        owner, item, ext = hit
        return self.ir.record_layout(owner, item, ext, pointer_bytes=pointer_bytes)


def _shift(it: Item, by: int) -> None:
    for x in it.walk():
        x.offset += by


def adopt(rec: Item, lay: dict, where: str) -> None:
    """`rec` laid out by the engine's `lay` (GalaxyIR.record_layout): each elementary item takes the engine's offset
    and width, a REDEFINES overlay moves with its target, and each group spans its children. LayoutDisagrees where
    the two cannot be paired."""
    if lay.get("bytes") is None:
        raise LayoutDisagrees(f"{where}: the engine does not know the record's width "
                              f"(unexpanded: {', '.join(map(str, lay.get('unexpanded') or [])) or '?'})")  # fmt: skip
    mine, theirs = elementary(rec), lay["fields"]
    if len(mine) != len(theirs) or any((it.name or "FILLER").upper() != (f.get("name") or "FILLER").upper()
                                       for it, f in zip(mine, theirs, strict=True)):  # fmt: skip
        raise LayoutDisagrees(f"{where}: the engine's fields ({len(theirs)}) do not pair with the record's "
                              f"elementary items ({len(mine)})")  # fmt: skip
    before = {id(x): x.offset for x in rec.walk()}
    for it, f in zip(mine, theirs, strict=True):
        it.offset = f["offset"]
        it.size = f["bytes"] // max(it.occurs, 1)

    def span(it: Item) -> None:
        """Each group's offset and width from its children; a REDEFINES overlay keeps its place on its target."""
        if not it.children or it.pic is not None:
            return
        by_name: dict[str, Item] = {}
        ends: list[tuple[int, int]] = []
        for c in it.children:
            if c.level in (66, 88):
                continue
            if not c.children and c.pic is None and c.usage == "DISPLAY":
                c.offset = ends[-1][1] if ends else it.offset  # an empty group sits where the storage before it ends
            elif c.redefines and c.redefines in by_name:
                target = by_name[c.redefines]
                _shift(c, target.offset - before[id(target)] - (c.offset - before[id(c)]))
            span(c)
            by_name[c.name] = c
            ends.append((c.offset, c.offset + c.size * c.occurs))
        if ends:
            it.offset = min(s for s, _ in ends)
            it.size = max(e for _, e in ends) - it.offset

    span(rec)
    rec.offset = 0
    rec.size = lay["bytes"] // max(rec.occurs, 1)


@dataclass
class EngineLayouts:
    """The engine's layouts for one program's records (GalaxyIR, program `rel` of the estate at `root`), at the
    translator's POINTER width. `consumed` / `own`: the records laid out by the engine / by the translator alone."""

    records: EngineRecords
    root: Path
    mode: str = "engine"
    pointer_bytes: int = 8
    consumed: list[str] = field(default_factory=list)
    own: list[str] = field(default_factory=list)

    @classmethod
    def from_ir(cls, ir: Any, rel: str, root: Path, mode: str = "engine", pointer_bytes: int | None = None):
        """None when the engine holds no file `rel`."""
        if mode not in MODES:
            raise ValueError(f"layout mode {mode!r}: one of {', '.join(MODES)}")
        ef = ir.files.get(rel)
        if ef is None:
            return None
        if pointer_bytes is None:
            from gitgalaxy.tools.cobol_to_java.det.cics import POINTER_BYTES

            pointer_bytes = POINTER_BYTES
        return cls(EngineRecords.of(ir, ef), root, mode, pointer_bytes)

    @classmethod
    def for_project(cls, project: Path, corpus: Path, rel: str, mode: str = "engine"):
        """The layouts of program `rel` (relative to the scanned `corpus`) from the estate scan beside the generated
        `project` (the clean room's galaxy DB); None without a scan or a file the scan does not hold."""
        from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

        db = next(iter(sorted(project.parent.glob("*_gitgalaxy_clean_*/04_ir_state_dumps/*_galaxy_master.db"))), None)
        if db is None:
            return None
        with _IRS_LOCK:
            if db not in _IRS:
                _IRS[db] = load_galaxy_ir(db)
            ir = _IRS[db]
        return cls.from_ir(ir, rel, corpus, mode)

    def rel(self, file: str) -> str | None:
        """`file` as the engine names it: repo-relative, or `stand-in#MEMBER` for a copybook of the shipped directory
        (core/copy_libraries.STAND_IN_DIR: the stand-ins and the system members, one text for both sides)."""
        from gitgalaxy.core.copy_libraries import STAND_IN_DIR
        from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import STAND_IN_PREFIX

        shipped = Path(file).resolve()
        if shipped.parent == STAND_IN_DIR.resolve():
            return f"{STAND_IN_PREFIX}{shipped.stem.upper()}"
        try:
            return Path(file).resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return None

    def outside(self, rec: Item, lines: list, unexpanded: list) -> bool:
        """Did the translator expand every COPY member the engine left `unexpanded` in `rec` from a library outside
        the estate (a case's `copy_dirs` into another corpus, #9631) or from a body-judged fallback / IEBUPDTE unload
        file not in the engine's scan (#11988)? Then there is no engine layout to hold it to."""
        from gitgalaxy.core.copy_libraries import copy_member_stem

        ir = getattr(self.records, "ir", None)
        ir_files = getattr(ir, "files", None)
        outside: set[str] = set()
        for x in rec.walk():
            if 0 < x.line <= len(lines):
                ln = lines[x.line - 1]
                rel = self.rel(ln.file)
                if rel is None or (ir_files is not None and rel not in ir_files):
                    outside.add((getattr(ln, "member", "") or copy_member_stem(ln.file)).upper())
        return bool(unexpanded) and all(str(m).upper() in outside for m in unexpanded)

    def replaced(self, rec: Item, lines: list) -> bool:
        """#11412: does `rec` hold text from the repo's own overlays (a case's `@repo/tests/equivalence/...` copy_dirs)? The
        engine scanned the estate's member of that name, so its layout is not this record's."""
        from gitgalaxy.tools.cobol_to_java.det.source import _OVERLAYS

        return any(
            Path(lines[x.line - 1].file).resolve().is_relative_to(_OVERLAYS)
            for x in rec.walk()
            if 0 < x.line <= len(lines)
        )

    def apply(self, records: list[Item], lines: list) -> list[Item]:
        """`records` (layout.parse of `lines`) with the engine's layouts taken; LayoutDisagrees where one cannot be
        consumed. `consumed` / `own` are this call's."""
        self.consumed, self.own = [], []
        for rec in records:
            src = lines[rec.line - 1] if 0 < rec.line <= len(lines) else None
            rel = self.rel(src.file) if src is not None else None
            lay = None
            if src is not None and rel is not None:
                lay = self.records.layout(rec.name, rel, src.line, rec.level, self.pointer_bytes)
            if src is None or lay is None:
                self.own.append(rec.name)
                continue
            where = f"{rel}:{src.line}: {rec.level:02d} {rec.name}"
            if self.replaced(rec, lines):
                self.own.append(
                    rec.name
                )  # #11412: a member a case's copy_dirs lays over the estate's own: the scan read the other
                continue
            if lay.get("bytes") is None and self.outside(rec, lines, lay.get("unexpanded") or []):
                self.own.append(rec.name)  # #9631: a member the scan of the estate never saw
                continue
            adopt(rec, lay, where)
            self.consumed.append(rec.name)
        return records
