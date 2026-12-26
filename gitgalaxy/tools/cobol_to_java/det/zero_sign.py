"""#10822: the signed numeric items whose zero's sign the program never observes.

A MOVE keeps the sending sign, so a signed receiver can hold negative zero (`00}`), which a BigDecimal cannot. A
sender that is input data (a record, a COMMAREA, a REDEFINES view) cannot be proven free of it, so the proof is on the
receiver: every mention of it in the PROCEDURE DIVISION is one where +0 and -0 give the same result.

- the receiver of a MOVE;
- an operand or receiver of COMPUTE, ADD, SUBTRACT, MULTIPLY or DIVIDE;
- an IF's numeric relation or sign condition;
- a host variable of an EXEC SQL statement, named itself (DetSql binds a number: no negative zero);
- INITIALIZE of it, or of a group over it.

The list is closed: the mentions so accounted for must equal the mentions in the source text, so anything else
(DISPLAY, a MOVE from it, CALL, EXEC CICS, a class test, reference modification, a statement left as a hole) refuses.
So does storage reached without the name: REDEFINES, RENAMES, EXTERNAL, GLOBAL, a condition-name, a group over the
item named in any statement but INITIALIZE, and a SEND MAP with no FROM."""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import expr as E

_WORD = re.compile(r"[A-Z0-9_-]+")
_PROCEDURE = re.compile(r"PROCEDURE\s+DIVISION\b", re.I)
_SHARED = re.compile(r"(?<![\w-])(?:EXTERNAL|GLOBAL)(?![\w-])", re.I)
_SEND_MAP = re.compile(r"(?<![\w-])SEND\s+MAP(?![\w-])", re.I)
_FROM = re.compile(r"(?<![\w-])FROM\s*\(", re.I)
_SIGN = frozenset({"POSITIVE", "NEGATIVE", "ZERO"})


def _words(text: str) -> Counter:
    """Literals are counted too: a name in one only adds a mention nothing accounts for."""
    return Counter(_WORD.findall(text.upper()))


def _candidates(records: list) -> tuple[dict[str, Any], set[str]]:
    """(name -> item that may qualify, the names of the groups over them)."""
    items = [it for r in records for it in r.walk()]
    if any(it.level == 66 for it in items):
        return {}, set()
    names = Counter(it.name.upper() for it in items)
    names.update(c.name.upper() for it in items for c in it.conditions)
    redefined = {it.redefines.upper() for it in items if it.redefines}
    found: dict[str, Any] = {}
    groups: set[str] = set()
    for it in items:
        name = it.name.upper()
        if it.section != "WORKING-STORAGE" or it.category != "NUMERIC" or not it.signed or it.children:
            continue
        if name == "FILLER" or names[name] != 1 or it.conditions:
            continue
        chain = []
        x = it
        while x is not None:
            chain.append(x)
            x = x.parent
        above = [g.name.upper() for g in chain[1:] if g.name.upper() != "FILLER"]
        if any(g.occurs > 1 or g.redefines or g.name.upper() in redefined for g in chain):
            continue
        if any(names[g] != 1 for g in above) or not all(map(_WORD.fullmatch, (name, *above))):
            continue  # (a name _words would split is never counted)
        found[name] = it
        groups.update(above)
    return found, groups


def _refs(e: Any) -> set[str]:
    """Every name a parsed condition or expression mentions."""
    if isinstance(e, E.Ref):
        out = {e.name.upper(), *(q.upper() for q in e.qualifiers)}
        for part in (*e.subscripts, *(e.refmod or ())):
            out |= _refs(part)
        return out
    if isinstance(e, (list, tuple)):
        return set().union(*map(_refs, e)) if e else set()
    if hasattr(e, "__dataclass_fields__"):
        return _refs([getattr(e, f) for f in e.__dataclass_fields__])
    return set()


class _Program:
    def __init__(self, records: list) -> None:
        self.items = {it.name.upper(): it for r in records for it in r.walk()}

    def numeric(self, e: Any) -> bool:
        """An operand a relation compares by value."""
        if isinstance(e, E.Lit):
            return isinstance(e.value, Decimal)
        if isinstance(e, E.Fig):
            return e.kind == "ZEROS"
        if isinstance(e, E.Ref):
            it = self.items.get(e.name.upper())
            return it is not None and it.category == "NUMERIC" and not it.children and e.refmod is None
        if isinstance(e, E.Neg):
            return self.numeric(e.operand)
        return isinstance(e, E.Bin) and self.numeric(e.left) and self.numeric(e.right)

    def observed(self, c: Any) -> set[str]:
        """The names a condition reads otherwise than by value."""
        if isinstance(c, (E.And, E.Or)):
            return self.observed(c.left) | self.observed(c.right)
        if isinstance(c, E.Not):
            return self.observed(c.cond)
        if isinstance(c, E.Rel) and self.numeric(c.left) and self.numeric(c.right):
            return set()
        if isinstance(c, E.ClassCond) and c.kind in _SIGN and self.numeric(c.operand):
            return set()
        return _refs(c)

    def accounted(self, s: Any, names: set[str]) -> Counter:
        """The mentions of `names` in one statement that cannot see the sign of zero."""
        out: Counter = Counter()
        if s.kind == "MOVE":
            for t in s.data["to"]:
                if isinstance(t, E.Ref) and t.refmod is None and not t.subscripts:
                    out[t.name.upper()] += 1
            return out
        words = _words(s.text)
        if s.kind == "EXEC":
            if re.match(r"EXEC(?:UTE)?\s+SQL\b", s.text.lstrip(), re.I):
                out.update(h.upper() for h in re.findall(r":\s*([\w-]+)", s.text))
        elif s.kind in ("COMPUTE", "ARITH", "INITIALIZE"):
            if "FUNCTION" not in words:  # a function may read the characters
                out.update({n: words[n] for n in names if not re.search(rf"(?<![\w-]){n}\s*\(", s.text, re.I)})
        elif s.kind == "IF":
            cond = s.data["cond"]
            if not (isinstance(cond, tuple) and cond and cond[0] == "UNPARSED") and "FUNCTION" not in words:
                seen = self.observed(cond)
                out.update({n: words[n] for n in names - seen})
        return Counter({n: c for n, c in out.items() if n in names})


def _statements(body: list):
    for s in body:
        yield s
        yield from _statements(s.body)
        yield from _statements(s.orelse)
        for _cond, inner in s.whens:
            yield from _statements(inner)
        for inner in s.phrases.values():
            yield from _statements(inner)


def unobserved(lines: list, proc: Any, records: list) -> set[int]:
    """id() of each signed numeric WORKING-STORAGE item whose zero's sign nothing in the program observes."""
    found, groups = _candidates(records)
    if not found:
        return set()
    start = next((k for k, ln in enumerate(lines) if _PROCEDURE.match(ln.text.lstrip())), None)
    if start is None or any(_SHARED.search(ln.text) for ln in lines[:start]):
        return set()
    total = _words("\n".join(ln.text for ln in lines[start:]))
    declared = _words("\n".join(ln.text for ln in lines[:start]))
    names = set(found) | groups
    program = _Program(records)
    accounted: Counter = Counter()
    for paragraph in proc.paragraphs:
        for s in _statements(paragraph.body):
            if s.kind == "EXEC" and _SEND_MAP.search(s.text) and not _FROM.search(s.text):
                return set()  # the map's record is sent without being named
            here = program.accounted(s, names)
            if s.kind != "INITIALIZE":  # a group over an item: only INITIALIZE leaves the item's sign unseen
                here = Counter({n: c for n, c in here.items() if n in found})
            accounted.update(here)

    def seen(it: Any) -> bool:
        x = it
        while x is not None:
            name = x.name.upper()
            # named twice in the DATA DIVISION: something there reads it (a cursor, SCREEN SECTION, DEPENDING)
            if name != "FILLER" and (declared[name] != 1 or total[name] != accounted[name]):
                return True
            x = x.parent
        return False

    return {id(it) for it in found.values() if not seen(it)}
