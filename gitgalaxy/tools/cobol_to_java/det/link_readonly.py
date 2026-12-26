"""#10822: which bytes of its COMMAREA a LINKed program may write, so the caller's typed numbers outside them (all of
them, when it only reads it) stay typed.

`commarea_writes` is a proof that refuses whenever in doubt and over-states what is written. The callee's source is
found beside the caller and read by the translator's own parser. Every place its PROCEDURE DIVISION names DFHCOMMAREA
(or an item, a condition-name or a REDEFINES view of it) is either a read or a write of the item's bytes (all its
occurrences under OCCURS); a name another record also has counts as the area's unless OF / IN names that record.
Under OCCURS DEPENDING ON only the bytes ahead of the first such table have a fixed offset: a write reaching the table
or past it counts as writing from there (or from its own earlier start) to the end of the area and past it:

- reads: a MOVE's sender, a DISPLAY operand, an IF / EVALUATE / WHEN / PERFORM UNTIL condition, a COMPUTE's operand right of
  `=`, a qualifier after IN / OF, a host variable an SQL INSERT / UPDATE / DELETE / DECLARE takes, or a SELECT outside
  its INTO list, a STRING / UNSTRING operand left of INTO, an ADD / SUBTRACT / MULTIPLY / DIVIDE operand left of
  GIVING (without one, left of TO / FROM / BY / INTO), or an EXEC CICS `FROM` operand, in a statement naming the area nowhere else;
- a LINK passing DFHCOMMAREA itself to a program whose name is certain writes what that program writes;
- any other EXEC CICS mention writes from the item to the end of the area and past it (a LENGTH may overrun the item);
- a CALL naming it refuses (a callee can overrun a BY REFERENCE argument); every other mention writes the item.

A write leaves a number when it is a MOVE of digits -- a literal of digits only, ZERO, or a WORKING-STORAGE DISPLAY
number that holds one for the whole run: it starts at a numeric VALUE, nothing overlays it, and every statement that
may write it or a group over it is an INITIALIZE, a MOVE of a number or arithmetic -- to an unsigned integer DISPLAY or
PACKED item of the area named with no subscript or reference modification (or that write passed on by such a LINK). A
signed sender's sign is dropped by the MOVE. So is any other MOVE to such an item, or to a constant part of one, that digit_flow proves writes digits alone on
every path reaching it. So is a COMPUTE, ADD, SUBTRACT, MULTIPLY or DIVIDE whose result (or REMAINDER) is stored in
such an item: it stores digits, or with SIZE ERROR nothing. `commarea_numbers` gives the items every write of which is one of those, over exactly their bytes: a number there
is still a number after the LINK, for an item that stores it the same way (number_kind).

Each mention is counted on the source text and on the parsed statements: a mention no statement accounts for refuses.
ENTRY and any ADDRESS refuse too, for storage reached that way is written under another name, but for one form:
`SET p TO ADDRESS OF DFHCOMMAREA` where nothing reads `p` back. `p` is a WORKING-STORAGE item with no REDEFINES on or
over it, and the body names it and the groups over it only as that SET's receiver or an INITIALIZE operand. A
column called ADDRESS in an SQL statement is no storage form."""

from __future__ import annotations

import dataclasses
import functools
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import bll as B
from gitgalaxy.tools.cobol_to_java.det import digit_flow
from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.source import program_lines, program_unit, program_units

AREA = "DFHCOMMAREA"
_PROGRAM_NAME = re.compile(r"[A-Z0-9#@$-]{1,8}")
_LITERAL = re.compile(r"'[^']*'|\"[^\"]*\"")
_WORD = re.compile(r"[A-Z0-9_-]+")
# a verb inside a statement's own text means the text holds more than the condition (or operand list) it is judged as
_VERBS = frozenset(
    _WORD.findall(
        "ACCEPT ADD CALL COMPUTE DELETE DIVIDE EXEC INITIALIZE INSPECT MOVE MULTIPLY PERFORM READ RELEASE RETURN REWRITE "
        "SEARCH SET SORT STRING SUBTRACT UNSTRING WRITE"
    )
)


# the word an arithmetic verb's receivers follow when it has no GIVING
_ARITH_TARGETS = {"ADD": "TO", "SUBTRACT": "FROM", "MULTIPLY": "BY", "DIVIDE": "INTO"}


def _words(text: str) -> list[str]:
    return _WORD.findall(_LITERAL.sub(" '' ", text).upper())


END = 1 << 31  # past any COMMAREA: a write that may run beyond the item naming it
Ranges = list[tuple[int, int]]
Writes = list[tuple[int, int, str]]  # (start, end, the number_kind certainly left there, or "")
Numbers = list[tuple[int, int, str]]  # (start, end, number_kind)
_DIGITS = re.compile(r"[0-9]{1,31}")


def _area_names(records: list) -> tuple[dict[str, list[Any]], set[str]] | None:
    """Every name that reaches DFHCOMMAREA's bytes and the items it may mean (a condition-name: its item), and the
    names only items outside the area have; None where there is no such record."""
    areas = [r for r in records if r.section == "LINKAGE" and r.level == 1 and r.name.upper() == AREA]
    if len(areas) != 1:
        return None
    views = {AREA}
    mine: list[Any] = list(areas)
    for r in records:  # a later 01 that REDEFINES it (or a view of it)
        if r.redefines and r.redefines.upper() in views:
            views.add(r.name.upper())
            mine.append(r)
    inside = {id(it) for r in mine for it in r.walk()}
    names: dict[str, list[Any]] = {}
    outside: set[str] = set()
    for r in records:
        for it in r.walk():
            if it.level == 66:  # RENAMES: another name for the same bytes, not followed
                return None
            found = {it.name.upper(), *(c.name.upper() for c in it.conditions)} - {"FILLER"}
            if id(it) not in inside:
                outside.update(found)
                continue
            for name in found:
                names.setdefault(name, []).append(it)
    return names, outside - names.keys()


def _extent(item: Any) -> tuple[int, int]:
    """The bytes a write of `item` may change: under OCCURS, every occurrence of the outermost table."""
    top, a = item, item
    while a is not None:
        if a.occurs > 1:
            top = a
        a = a.parent
    return top.offset, top.offset + top.size * top.occurs


def _named(node: Any, done: set[int]) -> Iterator[str]:
    """The data-names in a parsed WHEN condition (a statement's text stops before it; a condition only reads). A node
    the parser repeats (an abbreviated condition's subject) is counted once."""
    if id(node) in done:
        return
    done.add(id(node))
    if isinstance(node, E.Ref):
        yield from (node.name, *node.qualifiers)
    if isinstance(node, (list, tuple)):
        parts = list(node)
    else:
        parts = [getattr(node, f.name) for f in dataclasses.fields(node)] if dataclasses.is_dataclass(node) else []
    for part in parts:
        yield from _named(part, done)


def _only_sends(text: str, words: list[str], names: dict[str, list[Any]]) -> bool:
    """Whether an EXEC CICS statement names the area only inside `FROM(...)`, which the command reads."""
    from gitgalaxy.tools.cobol_to_java.det.cics import CicsError, parse_exec

    try:
        sent = parse_exec(text)[1].get("FROM") or ""
    except CicsError:
        return False
    return sum(w in names for w in words) == sum(w in names for w in _words(sent))


def _written_positions(kind: str, words: list[str], text: str) -> set[int] | None:
    """The positions in `words` a statement may write through, or None for one that cannot be judged."""
    every = {i for i in range(len(words)) if i == 0 or words[i - 1] not in ("IN", "OF")}  # a qualifier names no target
    if kind in ("IF", "EVALUATE", "DISPLAY") or (kind == "PERFORM" and "VARYING" not in words):
        return None if _VERBS - {"PERFORM"} & set(words) or "EXCEPTION" in words else set()
    if kind == "MOVE":
        return {i for i in every if i > words.index("TO")} if "TO" in words else None
    if kind == "COMPUTE":
        left = _LITERAL.sub(" '' ", text).split("=", 1)
        return {i for i in every if i < len(_words(left[0]))} if len(left) == 2 else None
    if kind == "CALL":
        return None
    mark = {"STRING": "INTO", "UNSTRING": "INTO"}.get(kind)  # what stands left of it is sent
    if kind == "ARITH":
        mark = "GIVING" if "GIVING" in words else _ARITH_TARGETS.get(words[0])
    return {i for i in every if i >= words.index(mark)} if mark in words else every


def _sql_written(words: list[str]) -> set[int]:
    """The host variables an SQL statement may set: a SELECT's or FETCH's INTO list; none for a statement that only
    sends them; every one for a statement not known."""
    verb = words[2] if len(words) > 2 else ""
    if verb in ("INSERT", "UPDATE", "DELETE", "DECLARE"):
        return set()
    if verb not in ("SELECT", "FETCH") or "INTO" not in words:
        return set(range(len(words)))
    start = words.index("INTO")
    stop = words.index("FROM", start) if verb == "SELECT" and "FROM" in words[start:] else len(words)
    return set(range(start + 1, stop))


def _address_dropped(proc: Any, words: list[str], records: list) -> bool:
    """Whether every ADDRESS in the body `words` is `SET p TO ADDRESS OF DFHCOMMAREA`, where no `p` can be read, or a
    column of that name in an SQL statement (COBOL reserves the word, so it names no data)."""
    statements = [_words(s.text) for p in proc.paragraphs for s in S.walk(p.body)]
    takes = [w for w in statements if len(w) == 6 and w[0] == "SET" and w[2:] == ["TO", "ADDRESS", "OF", AREA]]
    columns = sum(
        w[i] == "ADDRESS" and w[i + 1 : i + 2] != ["OF"]
        for w in statements
        if w[:2] == ["EXEC", "SQL"]
        for i in range(len(w))
    )
    if words.count("ADDRESS") != len(takes) + columns:
        return False
    every = [it for r in records for it in r.walk()]
    for name in {w[1] for w in takes}:
        items = [it for it in every if it.name.upper() == name]
        if len(items) != 1 or items[0].section != "WORKING-STORAGE":
            return False
        held: set[str] = set()
        a = items[0]
        while a is not None:
            if a.redefines:
                return False
            held.add(a.name.upper())
            a = a.parent
        held.discard("FILLER")
        if any(it.redefines and it.redefines.upper() in held for it in every):
            return False
        dropped = sum(w[1] == name for w in takes)
        dropped += sum(n in held for w in statements if w[:1] == ["INITIALIZE"] and "REPLACING" not in w for n in w[1:])
        if sum(w in held for w in words) != dropped:
            return False
    return True


def _digit_item(item: Any) -> bool:
    """An unsigned DISPLAY integer outside any table: digits moved to it leave every byte a digit. BLANK WHEN ZERO
    leaves spaces for a zero, so such an item is not one."""
    if item.category != "NUMERIC" or item.usage != "DISPLAY" or item.signed or item.scale or item.children:
        return False
    if item.blank_when_zero:
        return False
    while item is not None:
        if item.occurs > 1:
            return False
        item = item.parent
    return True


def _digit_value(kind: str, value: Any) -> bool:
    """Whether a VALUE entry or a MOVE's literal is digits alone."""
    if kind == "fig":
        return value == "ZEROS"
    spelling = getattr(value, "spelling", value)  # a numeric literal as written
    return isinstance(spelling, str) and _DIGITS.fullmatch(spelling) is not None


def number_kind(item: Any) -> str:
    """How an unsigned integer outside any table stores its number: DISPLAY, or PACKED with its digit count; "" for
    any other item. Both sides of a LINK must agree on it: digits of one kind are no number of another."""
    if _digit_item(item):
        return "DISPLAY"
    if item.category != "NUMERIC" or item.usage != "PACKED" or item.signed or item.scale or item.children:
        return ""
    digits = item.digits
    while item is not None:
        if item.occurs > 1:
            return ""
        item = item.parent
    return f"PACKED{digits}"


def _number_value(kind: str, value: Any) -> bool:
    """Whether a VALUE entry or a MOVE's literal is a number, signed or not."""
    if kind == "fig":
        return value == "ZEROS"
    spelling = getattr(value, "spelling", value)
    return isinstance(spelling, str) and _DIGITS.fullmatch(spelling.removeprefix("+").removeprefix("-")) is not None


def _leaves_number(s: Any, name: str, held: set[str]) -> bool:
    """Whether the statement `s`, which may write a word of `held` (the item `name`, its groups and their
    condition-names), certainly leaves `name` a number. A name that only subscripts a target is read."""
    if s.kind == "INITIALIZE":
        return "REPLACING" not in _words(s.text)
    if s.kind == "MOVE":
        refs = [r for r in s.data["to"] if r.name.upper() in held]
        sender = s.data["from"]
        number = isinstance(sender, E.Lit) and _number_value("lit", sender.value)
        number = number or (isinstance(sender, E.Fig) and _number_value("fig", sender.kind))
    elif s.kind in ("COMPUTE", "ARITH"):
        refs = [r for r in digit_flow.receivers(s) if r.name.upper() in held]
        number = True  # it stores a number, or with SIZE ERROR nothing
    else:
        return False
    return not refs or (number and all(r.name.upper() == name and not r.subscripts and r.refmod is None for r in refs))


def _always_number(name: str, proc: Any, body: str, records: list) -> bool:
    """Whether `name` is a WORKING-STORAGE DISPLAY number that holds a number for the program's whole run: it starts
    at its numeric VALUE, nothing overlays it, and every statement that may write it or a group over it leaves one."""
    every = [it for r in records for it in r.walk()]
    items = [it for it in every if it.name.upper() == name]
    if len(items) != 1 or any(it.level == 66 for it in every):
        return False
    item = items[0]
    if item.section != "WORKING-STORAGE" or item.category != "NUMERIC" or item.usage != "DISPLAY":
        return False
    if item.children or item.blank_when_zero or len(item.values) != 1 or not _number_value(*item.values[0][:2]):
        return False
    held: set[str] = set()
    groups: set[str] = set()
    a = item
    while a is not None:
        if a.occurs > 1 or a.redefines:
            return False
        groups.add(a.name.upper())
        held.update((a.name.upper(), *(c.name.upper() for c in a.conditions)))
        a = a.parent
    held.discard("FILLER")
    if any(it.redefines and it.redefines.upper() in groups - {"FILLER"} for it in every):
        return False
    seen = 0
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            done: set[int] = set()
            seen += sum(n.upper() in held for conds, _ in s.whens for n in _named(conds, done))
            words = _words(s.text)
            at = {i for i, w in enumerate(words) if w in held}
            if not at:
                continue
            seen += len(at)
            if words[:2] == ["EXEC", "CICS"]:
                return False
            sql = words[:2] == ["EXEC", "SQL"]
            written = _sql_written(words) if sql else _written_positions(s.kind, words, s.text)
            if written is None or (at & written and not _leaves_number(s, name, held)):
                return False
    return seen == sum(w in held for w in _words(body))


def _number_write(s: Any, name: str, targets: list[Any], proc: Any, body: str, records: list, flowed: set[int]) -> str:
    """The number_kind of the area's `name` (the items `targets`) where the statement `s`, writing it, certainly leaves
    a number there; "" otherwise. `flowed` holds the MOVEs and STRINGs digit_flow proves write digits alone, on part of
    an item or all of it."""
    kind = number_kind(targets[0]) if len(targets) == 1 else ""
    if not kind:
        return ""
    if s.kind in ("COMPUTE", "ARITH"):
        stored = [r for r in digit_flow.receivers(s) if r.name.upper() == name]
        return kind if stored and not any(r.subscripts or r.refmod is not None for r in stored) else ""
    if s.kind == "STRING":  # flowed: no POINTER, so only the INTO item is written
        ref = s.data["into"]
        return kind if id(s) in flowed and ref.name.upper() == name and not ref.subscripts else ""
    if s.kind != "MOVE":
        return ""
    refs = [r for r in s.data["to"] if r.name.upper() == name]
    if not refs or any(r.subscripts for r in refs):
        return ""
    if id(s) in flowed:
        return kind
    if any(r.refmod is not None for r in refs):
        return ""
    sender = s.data["from"]
    if isinstance(sender, E.Lit):
        return kind if _digit_value("lit", sender.value) else ""
    if isinstance(sender, E.Fig):
        return kind if _digit_value("fig", sender.kind) else ""
    if not isinstance(sender, E.Ref) or sender.qualifiers or sender.subscripts or sender.refmod is not None:
        return ""
    return kind if _always_number(sender.name.upper(), proc, body, records) else ""


class _Callee:
    """One program's writes to its DFHCOMMAREA; `path` holds the programs whose LINKs led here."""

    def __init__(self, program: Path, copy_dirs: list[Path], path: frozenset[str]) -> None:
        self.program, self.copy_dirs, self.path = program, copy_dirs, path

    def writes(self, name: str) -> Writes | None:
        from gitgalaxy.tools.cobol_to_java.det.cics import COPY

        name = name.strip().upper()
        if not _PROGRAM_NAME.fullmatch(name):
            return None
        if name in self.path:  # a LINK cycle: that program's writes are already being collected
            return []
        beside = self.program.parent.iterdir()
        found = [p for p in beside if p.stem.upper() == name and p.suffix.lower() in (".cbl", ".cob")]
        if len(found) != 1:
            return None
        try:
            source = program_lines(found[0], [*self.copy_dirs, COPY])
            units = program_units(source)
            if len(units) != 1 or units[0].name.upper() != name:
                return None
            lines = B.lower(program_unit(source, None), str(found[0]))
            records = L.parse(lines)
            proc = S.parse(lines)
        except Exception:  # anything the translator cannot read is not proven
            return None
        text = " ".join(ln.text for ln in lines)
        header = re.search(r"\bPROCEDURE\s{1,80}DIVISION\b([^.]{0,2000})\.", text, re.I)
        found_names = _area_names(records)
        if header is None or found_names is None or not {u.upper() for u in proc.using} <= {"DFHEIBLK", AREA, "BY"}:
            return None
        body = text[header.end() :]
        said = _words(body)
        if "ENTRY" in said or ("ADDRESS" in said and not _address_dropped(proc, said, records)):
            return None
        if "ADDRESS" in said and "EXTERNAL" in _words(text[: header.start()]):  # another program reads that storage
            return None
        names, elsewhere = found_names
        inner = _Callee(self.program, self.copy_dirs, self.path | {name})
        ranges = inner.statements(proc, body, records, names, elsewhere)
        if ranges is None:
            return None
        roots = {id(r): r for items in names.values() for it in items for r in (it.record or it,)}
        table = L.variable_from(list(roots.values()))
        if table is None:
            return ranges
        # offsets past a variable table move: a write reaching it may change any byte from there on
        return sorted({(a, b, n) if b <= table else (min(a, table), END, "") for a, b, n in ranges})

    def statements(
        self, proc: Any, body: str, records: list, names: dict[str, list[Any]], elsewhere: set[str]
    ) -> Writes | None:
        total = sum(w in names for w in _words(body))
        flowed = digit_flow.digit_moves(proc, records)
        seen = 0
        out: set[tuple[int, int, str]] = set()
        for p in proc.paragraphs:
            for s in S.walk(p.body):
                if s.kind == "HOLE":
                    return None
                done: set[int] = set()
                seen += sum(n.upper() in names for conds, _ in s.whens for n in _named(conds, done))
                words = _words(s.text)
                at = [i for i, w in enumerate(words) if w in names]
                if not at:
                    continue
                seen += len(at)
                # a namesake qualified by a record outside the area is that record's; any other may be the area's
                at = [i for i in at if words[i + 1 : i + 2] not in (["OF"], ["IN"]) or words[i + 2] not in elsewhere]
                if not at:
                    continue
                cics = words[:2] == ["EXEC", "CICS"]
                if cics:
                    linked = self.linked(s.text, body, records, names)
                    if linked is not None:
                        out.update(linked)
                        continue
                    written: set[int] | None = set() if _only_sends(s.text, words, names) else set(at)
                elif words[:2] == ["EXEC", "SQL"]:
                    written = _sql_written(words)
                else:
                    written = _written_positions(s.kind, words, s.text)
                if written is None:
                    return None
                for i in at:
                    if i in written:
                        for item in names[words[i]]:
                            start, end = _extent(item)
                            number = ""
                            if not cics:
                                number = _number_write(s, words[i], names[words[i]], proc, body, records, flowed)
                            out.add((start, END if cics else end, number))
        return sorted(out) if seen == total else None

    def linked(self, text: str, body: str, records: list, names: dict[str, list[Any]]) -> Writes | None:
        """The writes of the program an `EXEC CICS LINK ... COMMAREA(DFHCOMMAREA)` calls, or None where this is no
        such LINK, the program is not certain or its own writes are not proven."""
        from gitgalaxy.tools.cobol_to_java.det.cics import CicsError, parse_exec

        try:
            verb, opts = parse_exec(text)
        except CicsError:
            return None
        area = (opts.get("COMMAREA") or "").upper()
        if verb != ["LINK"] or area != AREA or opts.keys() - {"PROGRAM", "COMMAREA", "LENGTH", "RESP", "RESP2"}:
            return None
        if any(w in names for k, v in opts.items() if k in ("PROGRAM", "RESP", "RESP2") for w in _words(v or "")):
            return None
        program = (opts.get("PROGRAM") or "").strip()
        if program[:1] in ("'", '"'):
            return self.writes(program[1:-1])
        items = [it for r in records for it in r.walk() if it.name.upper() == program.upper()]
        if len(items) != 1:
            return None
        item = items[0]
        value = item.values[0] if len(item.values) == 1 else None
        if item.section != "WORKING-STORAGE" or item.children or value is None or value[0] != "lit":
            return None
        held: set[str] = set()
        a = item
        while a is not None:
            if a.redefines:
                return None
            held.add(a.name.upper())
            a = a.parent
        if any(r.redefines and r.redefines.upper() in held for root in records for r in root.walk()):
            return None
        # certain: the body names the item (and no group over it) only as a LINK's or XCTL's program
        used = len(re.findall(rf"(?i)\bPROGRAM\s{{0,9}}\(\s{{0,9}}{re.escape(program)}\s{{0,9}}\)", body))
        if sum(w in held for w in _words(body)) != used:
            return None
        return self.writes(value[1])


def _ranges(writes: Writes | None) -> Ranges | None:
    return None if writes is None else sorted({(start, end) for start, end, _ in writes})


def _numbers(writes: Writes | None) -> Numbers:
    """The (start, end, number_kind) extents every write of which leaves a number of that kind over exactly them."""
    found = writes or []
    return sorted(
        {
            (start, end, kind)
            for start, end, kind in found
            if kind and all((a, b, k) == (start, end, kind) for a, b, k in found if a < end and start < b)
        }
    )


def commarea_writes(name: str, program: Path, copy_dirs: list[Path]) -> Ranges | None:
    """The (start, end) byte ranges of its COMMAREA that program `name`, LINKed to by `program`, may write; [] when
    it provably leaves every byte as it was; None when nothing is proven."""
    return _ranges(_Callee(program, copy_dirs, frozenset()).writes(name))


def commarea_numbers(name: str, program: Path, copy_dirs: list[Path], kind: str = "DISPLAY") -> Ranges:
    """The (start, end) extents program `name` writes only numbers of `kind` (number_kind) to, each write over exactly
    those bytes."""
    return [(a, b) for a, b, k in _numbers(_Callee(program, copy_dirs, frozenset()).writes(name)) if k == kind]


def reads_commarea_only(name: str, program: Path, copy_dirs: list[Path]) -> bool:
    """Whether program `name`, LINKed to by `program`, provably leaves every byte of its COMMAREA as it was."""
    return commarea_writes(name, program, copy_dirs) == []


def reader(program: Path, copy_dirs: list[Path]) -> tuple[Callable[[str], Ranges | None], Callable[[str], Numbers]]:
    """`commarea_writes` and `commarea_numbers` for the programs `program` LINKs to, each callee read once."""
    read = functools.cache(lambda name: _Callee(program, copy_dirs, frozenset()).writes(name))
    return (lambda name: _ranges(read(name))), (lambda name: _numbers(read(name)))
