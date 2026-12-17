"""Status fields no 88 names, read from how the program uses them (#10907).

`shared_domain` seeds an enum for every field with 88-levels. A status byte often has none: the program MOVEs
`'00'` / `'04'` into `CA-RETURN-CODE` and tests it against the same literals. This finds those fields. A field is
a literal-only status field of one program when every word that names it in the procedure division is one of

  * `MOVE <literal> TO field`          * `field = <literal>` / `field NOT = <literal>` in an IF
  * `EVALUATE field WHEN <literal>`    * its own VALUE clause

so its value set is the literals written there. Any other use (read into another item, an argument of a CALL or an
EXEC, arithmetic, a subscript or reference modification, a qualified name, a range or condition WHEN) refuses it,
with the reason. The field must also be one name in the program, outside OCCURS and REDEFINES, with no OCCURS
DEPENDING ON it. A group above it that the program names (moved or passed whole) keeps it a candidate but not
`closed`: other values may arrive through the group. What this finds is a seed for a cleanup pass; the proof decides.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import fields as dc_fields
from dataclasses import is_dataclass
from decimal import Decimal
from typing import TypeGuard

from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import stmt as T

_WORD = re.compile(r"[A-Z0-9][A-Z0-9-]*")
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_EQUALITY = ("=", "<>")
_STORAGE = ("WORKING-STORAGE", "LOCAL-STORAGE", "LINKAGE")


def _text(lit: E.Lit | E.Fig) -> str | None:
    """A literal as the plan writes it: `'01'`, `12`, `SPACES`; None for one it does not name (hex, ALL)."""
    if isinstance(lit, E.Fig):
        return None if lit.all_literal is not None or lit.hex else lit.kind.upper()
    v = lit.value
    if isinstance(v, str):
        return f"'{v}'"
    if isinstance(v, Decimal):
        return lit.text or format(v.normalize(), "f")
    return None


def _refs(node: object) -> list[E.Ref]:
    """Every data reference inside an expression, statement part or list of them."""
    if isinstance(node, E.Ref):
        return [node, *(r for s in node.subscripts for r in _refs(s))]
    if is_dataclass(node) and not isinstance(node, type):
        return [r for f in dc_fields(node) for r in _refs(getattr(node, f.name))]
    if isinstance(node, (list, tuple)):
        return [r for x in node for r in _refs(x)]
    if isinstance(node, dict):
        return [r for x in node.values() for r in _refs(x)]
    return []


def _plain(node: object) -> TypeGuard[E.Ref]:
    return isinstance(node, E.Ref) and not (node.qualifiers or node.subscripts or node.refmod)


class _Uses:
    def __init__(self) -> None:
        self.literals: dict[str, set[str]] = {}
        self.other: set[str] = set()
        self.words: set[str] = set()

    def literal(self, ref: E.Ref, lit: E.Lit | E.Fig) -> bool:
        text = _text(lit)
        if text is None or not _plain(ref):
            return False
        self.literals.setdefault(ref.name, set()).add(text)
        return True

    def condition(self, cond: object, counted: Counter) -> None:
        if isinstance(cond, (E.And, E.Or)):
            self.condition(cond.left, counted)
            self.condition(cond.right, counted)
        elif isinstance(cond, E.Not):
            self.condition(cond.cond, counted)
        elif isinstance(cond, E.Rel) and cond.op in _EQUALITY:
            for ref, lit in ((cond.left, cond.right), (cond.right, cond.left)):
                if isinstance(lit, (E.Lit, E.Fig)) and _plain(ref) and self.literal(ref, lit):
                    counted[ref.name] += 1
                    return

    def statement(self, s: T.Stmt) -> None:
        counted: Counter = Counter()
        text = _QUOTED.sub(" ", s.text.upper())
        words = Counter(_WORD.findall(text))
        self.words |= set(words)
        if s.kind == "MOVE":
            src = s.data["from"]
            if isinstance(src, (E.Lit, E.Fig)):
                for ref in s.data["to"]:
                    if self.literal(ref, src):
                        counted[ref.name] += 1
        elif s.kind == "IF":
            self.condition(s.data.get("cond"), counted)
        elif s.kind == "EVALUATE":
            self.evaluate(s, counted)
        else:
            self.other |= {r.name for r in _refs(s.data)}
        if s.kind != "EVALUATE":
            self.other |= {r.name for w in s.whens for r in _refs(w)}
        self.other |= {n for n, k in words.items() if k > counted[n]}
        for body in (s.body, s.orelse, *s.phrases.values()):
            for inner in body or []:
                self.statement(inner)
        for _, body in s.whens:
            for inner in body or []:
                self.statement(inner)

    def evaluate(self, s: T.Stmt, counted: Counter) -> None:
        subjects = s.data.get("subjects") or []
        values: list[E.Lit | E.Fig] = []
        subject = subjects[0] if len(subjects) == 1 and _plain(subjects[0]) else None
        ok = subject is not None
        for conds, _ in s.whens:
            if conds is None:
                continue
            for group in conds:
                for c in group if isinstance(group, list) else [group]:
                    one = isinstance(c, tuple) and c[0] == "VALUE" and not c[2] and not c[3]
                    if ok and one and isinstance(c[1], (E.Lit, E.Fig)) and _text(c[1]):
                        values.append(c[1])
                    else:
                        ok = False
                        self.other |= {r.name for r in _refs(c)}
        if ok and subject is not None:  # the subject's one word in the header is that use
            for v in values:
                self.literal(subject, v)
            counted[subject.name] += 1
        else:
            self.other |= {r.name for r in _refs(subjects)}


def _walk(body: list, uses: _Uses) -> None:
    for s in body:
        uses.statement(s)


def literal_uses(lines: list, records: list[L.Item]) -> dict[int, dict]:
    """{id(item): {"values": [...], "closed": bool, "refused": reason | None}} for the elementary items of the
    program's WORKING-STORAGE / LOCAL-STORAGE / LINKAGE records that a literal-only status field could be.
    Raises what `stmt.parse` raises on a procedure division it cannot read."""
    proc = T.parse(lines)
    uses = _Uses()
    for p in proc.paragraphs:
        _walk(p.body, uses)
    for x in (*proc.using, *proc.division_using, proc.returning):
        if isinstance(x, str):
            uses.other.add(x.upper())
        else:
            uses.other |= {r.name for r in _refs(x)}
    names = Counter(it.name for r in records for it in r.walk())
    out: dict[int, dict] = {}
    for rec in records:
        if rec.section not in _STORAGE:
            continue
        redefined = {it.redefines for it in rec.walk() if it.redefines}
        depending = {it.depending for it in rec.walk() if it.depending}
        for it in rec.walk():
            if it.children or not it.pic or it.name == "FILLER" or it.level == 88:
                continue
            chain, up = [], it
            while up is not None:
                chain.append(up)
                up = up.parent
            values = set(uses.literals.get(it.name, ()))
            if it.values and not it.conditions:
                declared = it.values[0]
                if declared[0] in ("lit", "num", "fig"):
                    values.add(f"'{declared[1]}'" if declared[0] == "lit" else str(declared[1]))
            reason = None
            if names[it.name] > 1:
                reason = "its name is declared more than once"
            elif any(x.redefines or x.occurs != 1 or x.depending for x in chain):
                reason = "under OCCURS or REDEFINES"
            elif it.name in redefined or it.name in depending:
                reason = "redefined, or the object of an OCCURS DEPENDING ON"
            elif it.conditions:
                reason = "has 88-levels"
            elif it.name in uses.other:
                reason = "also used other than as a literal MOVE or comparison"
            closed = not any(x.name in uses.words for x in chain[1:])
            out[id(it)] = {"values": sorted(values), "closed": closed, "refused": reason}
    return out
