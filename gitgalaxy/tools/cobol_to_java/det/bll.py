"""#5119 (register X56): OS/VS COBOL's BLL cells and SERVICE RELOAD, lowered onto the pointer lane (X47).

An OS/VS COBOL CICS program addresses storage outside WORKING-STORAGE through BLL (base locator for linkage) cells: the
first LINKAGE 01 (after DFHCOMMAREA, which must precede it) is a list of fullwords whose first, a FILLER, CICS sets to
address the list itself; each further cell addresses the next LINKAGE 01, one cell per 4096 bytes of it (CICS/MVS 2.1.2
Application Programmer's Reference, SC33-0512-1, "Base locator for linkage (BLL)", pp. 21-23). A command's SET(cell)
puts an address in a cell, and `SERVICE RELOAD record` makes the compiler address the record through its cell again
("must be used following each statement that modifies addressability ... whenever the contents of a BLL cell is changed
in any way", p. 23); a record over 4096 bytes takes its secondary cells too, each the one before plus 4096
(`ADD 4096 FRPTR GIVING FRPTR1`), reset before the SERVICE RELOAD.

IBM's own conversion to VS COBOL II (same book, "Converting to VS COBOL II", p. 29, and Figure 3, p. 26) is the model:
the cells become POINTERs, SET(cell) stays a SET(pointer), `SERVICE RELOAD record` becomes `SET ADDRESS OF record TO
cell`, the `ADD 4096` statements go, and `MOVE cell TO cell` is `SET cell TO cell`. Lowered so, a BLL program is a
pointer-lane program (GETMAIN SET, SET ADDRESS OF; DetCics / CicsTask in the port, the stub and GnuCOBOL's own SET
ADDRESS OF in the oracle), and both sides run the same lowered program. The record is addressed anew only where the
program reloads it, as IBM's compiler does; everything the lowering cannot keep exactly is refused by name, the whole
program (`Refused`, prefixed REFUSED_PREFIX): a cell used as a number, a long record reloaded before its secondary cells
were reset, SERVICE LABEL. What IBM leaves open is in the register entry.

IBM's chained storage areas (same book, "BLL and chained storage areas", p. 22: `MOVE NEXTAREA TO USERPTR. ANYNAME.`) are
kept too: a cell changed with no SERVICE RELOAD of its record later in its paragraph is re-addressed at every paragraph
name ("Insertion of a paragraph name causes the compiler to generate code to reestablish addressability"), so its record
is reloaded at the head of each paragraph (`SET ADDRESS OF` for the oracle; `CALL 'GGCBLLR'` for det, which leaves the
record as it is when the cell is null); an address moved between a cell and a fullword of data is a token both runtimes
number alike (`CALL 'GGCBLLP'` / `'GGCBLLG'`; ggcics.c, CicsTask.bllToken).
"""

from __future__ import annotations

import dataclasses
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det.source import Line, _outside_literals, expand, logical_lines

CELL_SPAN = 4096  # each BLL cell addresses this many bytes of its record (IBM, "Bll and large storage areas")
# #5119: SERVICE LABEL marks an LE recovery point (generated code after CALL 'CEE3SRP', DBB epscsmrd's EPSCSMRO), a
# program with or without BLL cells: its refusal is not a BLL one (refusal_map.json: le-recovery-point, #5106)
LE_REFUSED_PREFIX = "LE recovery point"
REFUSED_PREFIX = "OS/VS COBOL BLL addressing"  # every refusal's first words (refusal_map.json: bll-cells)

# a program the lowering must read: a SERVICE statement, or a SET / DATAPOINTER option naming an item declared as a
# fullword binary integer (a pointer-lane program's SET(pointer) names a USAGE POINTER: never read here)
_SERVICE = re.compile(r"\bSERVICE\s+(?:RELOAD|LABEL)\b", re.I)
_SET_NAME = re.compile(r"\b(?:SET|DATAPOINTER)\s*\(\s*([A-Z0-9][A-Z0-9-]*)\s*\)", re.I)
_FULLWORD = re.compile(
    r"^\s*0?2\s+([A-Z0-9][A-Z0-9-]*)\s+PIC(?:TURE)?\s+(?:IS\s+)?S9\(0?8\)\s+(?:USAGE\s+(?:IS\s+)?)?"
    r"(?:COMP|COMP-4|BINARY|COMPUTATIONAL|COMPUTATIONAL-4)\b",
    re.I,
)
_NAME = r"[A-Z0-9][A-Z0-9-]*"
_WORD = re.compile(_NAME, re.I)
_EXEC = re.compile(r"\bEXEC\s+(?:CICS|DLI|SQL)\b.*?\bEND-EXEC\b", re.I | re.S)
_RELOAD = re.compile(rf"\bSERVICE\s+RELOAD\s+({_NAME})", re.I)
_LABEL = re.compile(r"\bSERVICE\s+LABEL\b", re.I)
# #11114 (register L8): the statements of a CEE3SRP recovery point, matched in the text with its literals
_DATA_REF = rf"{_NAME}(?:\s+(?:OF|IN)\s+{_NAME})*"
_ARG = rf"(?:\s+(?:BY\s+REFERENCE\s+)?(?:OMITTED|{_DATA_REF})(?![A-Z0-9-])\s*,?)"
_SRP_BEFORE = re.compile(rf"\bCALL\s+(['\"])CEE3SRP\1\s+USING\s+({_DATA_REF})\s*,?{_ARG}(?:\s+END-CALL)?\s*$")
_SGL = re.compile(rf"\bCALL\s+(['\"])CEESGL\1\s+USING{_ARG}{{3}}(?:\s*END-CALL)?")
_SRP_NAME = re.compile(r"\bCALL\s+(['\"])CEE3SRP\1")
_SGL_NAME = re.compile(r"\bCALL\s+(['\"])CEESGL\1")
# the words that open, divide and close a statement around SERVICE LABEL (an inline PERFORM alone opens one), and the
# period that ends a sentence (not a decimal point)
_CHARS = "A-Z0-9-"
_NOT_AFTER = f"(?<![{_CHARS}])"
_NOT_BEFORE = f"(?![{_CHARS}])"
_INLINE = f"(?:(?:WITH|TEST|UNTIL|VARYING){_NOT_BEFORE}|[{_CHARS}]+\\s+TIMES{_NOT_BEFORE})"
_SCOPE_WORD = re.compile(
    _NOT_AFTER
    + "(?:END-(?P<close>IF|EVALUATE|SEARCH|PERFORM)"
    + f"|(?P<open>IF|EVALUATE|SEARCH|PERFORM(?=\\s+{_INLINE}))"
    + f"|(?P<arm>WHEN|ELSE)){_NOT_BEFORE}"
    + "|(?P<period>\\.)(?!\\d)"
)
_SENTENCE_END = re.compile(r"\.(?!\d)")
_THRU = re.compile(rf"(?:THRU|THROUGH)\s+({_NAME})")
_CONDITIONAL = re.compile(
    r"(?<![A-Z0-9-])(?:AT\s+END|INVALID|EXCEPTION|OVERFLOW|SIZE\s+ERROR|END-OF-PAGE)(?![A-Z0-9-])"
)
# what may still follow a CALL's arguments: a phrase the inserted statements would split from it
_CALL_TAIL = re.compile(r"(?:RETURNING|GIVING|NOT\s|(?:ON\s+)?(?:EXCEPTION|OVERFLOW))(?![A-Z0-9-])")
# the blanks before either are skipped by finding the next non-blank: a leading `\s*` is quadratic under a search (ReDoS audit)
_NON_BLANK = re.compile(r"\S")
LE_POINT = "GGC-LE-POINT"  # the item a CEESGL's resume point is told in: 0, or the label's number
LE_LABEL = "GGC-LE-LABEL-"  # the paragraph that starts at a SERVICE LABEL
LE_AFTER = "GGC-LE-AFTER-"  # what follows the IF / EVALUATE a SERVICE LABEL stood in
# #11114 (register L8): in a unit that registers an LE handler, LE raises a condition for an invalid NUMVAL argument
_HDLR = re.compile(r"\bCALL\s+(['\"])CEEHDLR\1", re.I)
_NUMVAL = re.compile(r"(?<![A-Z0-9-])FUNCTION\s+(NUMVAL(?:-C)?)(?![A-Z0-9-])", re.I)
# the words that say which statement or phrase a function stands in: the nearest one before it
_STATEMENT = re.compile(
    "(?<![A-Z0-9-])(COMPUTE|MOVE|IF|EVALUATE|WHEN|UNTIL|VARYING|PERFORM|SEARCH|ADD|SUBTRACT|MULTIPLY|DIVIDE|DISPLAY"
    "|CALL|SET|STRING|UNSTRING|INITIALIZE|WRITE|REWRITE|RELEASE|INVOKE)(?![A-Z0-9-])"
)
_GROUP = r"(?:\s*\([^()]*\))?"
_IDENTIFIER = re.compile(rf"(?!FUNCTION(?![A-Z0-9-])){_DATA_REF}{_GROUP}{_GROUP}")
# #5119: a MOVE operand is a name, its OF / IN qualifiers and one parenthesised group (subscripts, or a reference
# modification when it holds a colon)
_OPERAND = rf"{_NAME}(?:\s+(?:OF|IN)\s+{_NAME})*(?:\s*\([^()]*\))?"
_MOVE = re.compile(rf"\bMOVE\s+({_OPERAND})\s+TO\s+({_OPERAND})", re.I)
_SUBSCRIPT = re.compile(rf"^\s*{_NAME}(?:\s*[+-]\s*\d+)?\s*$", re.I)
_EQ = r"(?:IS\s+)?(NOT\s+)?(?:=|EQUALS?(?:\s+TO)?)"
_NIL = r"(?:ZEROS|ZEROES|ZERO|NULLS|NULL|LOW-VALUES|LOW-VALUE)(?![A-Z0-9-])"
# #5197: a cell tested for no address, in either operand order (IBM's conversion makes the cell a POINTER: `= NULL`).
# #5042: LOW-VALUE(S) is the same test: a cell is a fullword, so all-zero bytes are no address

_COMPARE = re.compile(rf"\b({_NAME})\s+{_EQ}\s+{_NIL}|\b{_NIL}\s+{_EQ}\s+({_NAME})(?![A-Z0-9-])", re.I)
# #5042: one cell compared with another (two pointers after the lowering: IBM allows = / NOT = between pointers)
_COMPARE_CELLS = re.compile(rf"\b({_NAME})\s+{_EQ}\s+({_NAME})(?![A-Z0-9-])", re.I)
# #5119: the target of a COMPUTE is arithmetic on a cell, never a comparison (`COMPUTE p = p + 1`, `COMPUTE p = ZERO`)
_COMPUTE_TARGET = re.compile(r"\bCOMPUTE\s+$", re.I)
# #5119: the statement a stray mention of a cell sits in, named in its refusal
_USE = re.compile(
    r"\b(CALL|INITIALIZE|ADD|SUBTRACT|MULTIPLY|DIVIDE|COMPUTE|DISPLAY|IF|EVALUATE|WHEN|STRING|UNSTRING|"
    r"INSPECT|ACCEPT|READ|WRITE|SET|MOVE)\b(?!.*\b(?:CALL|INITIALIZE|ADD|SUBTRACT|MULTIPLY|DIVIDE|COMPUTE|"
    r"DISPLAY|IF|EVALUATE|WHEN|STRING|UNSTRING|INSPECT|ACCEPT|READ|WRITE|SET|MOVE)\b)",
    re.I | re.S,
)
_ADD = re.compile(rf"\bADD\s+4096(?:\s*+,)?\s++({_NAME})\s+GIVING\s+({_NAME})", re.I)
_OPTION = re.compile(rf"\b({_NAME})\s*\(\s*({_NAME})\s*\)", re.I)
_PARAGRAPH = re.compile(rf"^ {{0,3}}({_NAME})(\s+SECTION)?\s*\.", re.I)
_PROCEDURE = re.compile(r"^\s*PROCEDURE\s+DIVISION\b", re.I)
_WS = re.compile(r"^\s*WORKING-STORAGE\s+SECTION\s*\.", re.I)
_LINKAGE = re.compile(r"^\s*LINKAGE\s+SECTION\s*\.", re.I)
_ENTRY = re.compile(rf"^\s*(01|77|66)\s+({_NAME})?|^\s*{_NAME}\s+SECTION\s*\.|^\s*PROCEDURE\s+DIVISION\b", re.I)
# options of a command that may name a cell: the pointer it sets (SET, ADDRESS's), the storage FREEMAIN releases
_CELL_OPTIONS = {"SET", "DATAPOINTER", "EIB", "COMMAREA", "CWA", "TWA", "TCTUA", "CSA", "ACEE"}
# figuratives that clear a cell (all-zero bytes: no address), and the other figuratives a cell cannot take
_CLEARS = {"ZERO", "ZEROS", "ZEROES", "LOW-VALUE", "LOW-VALUES", "NULL", "NULLS"}
_FIGURATIVE = _CLEARS | {"SPACE", "SPACES", "HIGH-VALUE", "HIGH-VALUES", "QUOTE", "QUOTES"}
# words after `MOVE a TO b` that end the statement (any other word may be a second receiving item)
_ENDS = {"ADD", "SERVICE", "MOVE", "EXEC", "IF", "ELSE", "END-IF", "GO", "PERFORM", "SET", "COMPUTE", "SUBTRACT",
         "DISPLAY", "CONTINUE", "GOBACK", "STOP", "CALL", "INITIALIZE", "EVALUATE", "WHEN", "END-EVALUATE", "NEXT",
         "EXIT", "STRING", "UNSTRING", "INSPECT", "MULTIPLY", "DIVIDE", "END-PERFORM"}  # fmt: skip


class Refused(L.LayoutError):
    """A BLL program the lowering cannot keep exactly: refused whole, by name (the message starts REFUSED_PREFIX), as
    the translator refuses any program it reads no further (a LayoutError)."""

    def __init__(self, why: str, prefix: str = REFUSED_PREFIX):
        super().__init__(f"{prefix}: {why}: not modelled")


@dataclass
class Plan:
    """What the lowering changes: line index -> its new text (a list: several lines, or none to drop it), and the
    lines inserted after the WORKING-STORAGE SECTION header."""

    edits: dict[int, list[str]] = field(default_factory=dict)
    ws_at: int | None = None
    inserted: list[str] = field(default_factory=list)
    foreign: bool = False  # (#5119: an edit lands in a COPY member's line: the oracle then writes the expanded program)


@dataclass
class Cells:
    """The program's BLL cell list: its name, the cells after the FILLER in order, each record's base cell and its
    secondary cells (one per 4096 bytes past the first), and each cell's record with its place (0 the base)."""

    name: str
    cells: list[str]
    base: dict[str, str]
    extra: dict[str, list[str]]
    of: dict[str, tuple[str, int]]


def _numval_guarded(texts: list[str]) -> bool:
    """Whether a unit both registers an LE handler and takes FUNCTION NUMVAL / NUMVAL-C (det only: _le_numvals)."""
    joined = "\n".join(texts)
    return bool(_HDLR.search(joined) and _NUMVAL.search(joined))


# #11114 (register L8, ASSUMED): a data item that only ever holds the name of an LE service whose lowering reads the
# literal CALL's text (CEEHDLR, CEESGL, CEE3SRP) is that literal: `01 PGM PIC X(8) VALUE 'CEEHDLR'.` and `CALL PGM`.
_LE_ALIAS_SERVICES = ("CEEHDLR", "CEESGL", "CEE3SRP")
_LE_ALIAS_DECL = re.compile(
    r"(?<![A-Z0-9-])(?:01|77)\s+(" + _NAME + r")\s+(?:PIC|PICTURE)\s+(?:IS\s+)?X\s*\(\s*(\d{1,9})\s*\)"
    r"\s+VALUE\s+(?:IS\s+)?(['\"])(" + "|".join(_LE_ALIAS_SERVICES) + r")\3\s*\.",
    re.I,
)


def alias_calls(lines: list[Line]) -> list[Line]:
    """`CALL id` of a CEEHDLR / CEESGL / CEE3SRP alias item as the literal CALL, so the lowerings that read a literal
    CALL's text (the SERVICE LABEL rewrite, the NUMVAL guard, the token's kind) see it. An item qualifies only when it is
    a 01 / 77 PIC X item with the one VALUE of that name and every other mention of it is `CALL id` on one line: any
    MOVE, REDEFINES, group, table or second value leaves the CALL dynamic, which dyncall refuses by name."""
    texts = [ln.text for ln in lines]
    joined = "\n".join(texts)
    if not any(n in joined.upper() for n in _LE_ALIAS_SERVICES):
        return lines
    masks = [_mask(t) for t in texts]
    whole = "\n".join(masks)
    aliases: dict[str, str] = {}
    for m in _LE_ALIAS_DECL.finditer(joined):
        name, size, service = m.group(1).upper(), int(m.group(2)), m.group(4).upper()
        if size < len(service):
            continue
        mention = re.compile(rf"(?<![A-Z0-9-]){re.escape(name)}(?![A-Z0-9-])")
        call = re.compile(rf"\bCALL\s+({re.escape(name)})(?![A-Z0-9-])")
        calls = sum(len(call.findall(t)) for t in masks)
        if calls and len(mention.findall(whole)) == 1 + calls and name not in aliases:
            aliases[name] = service
    if not aliases:
        return lines
    out: list[Line] = []
    for ln, mask in zip(lines, masks, strict=True):
        text = ln.text
        for name, service in aliases.items():
            for m in reversed(list(re.finditer(rf"\bCALL\s+({re.escape(name)})(?![A-Z0-9-])", mask))):
                text = text[: m.start(1)] + f"'{service}'" + text[m.end(1) :]
        out.append(
            ln
            if text == ln.text
            else dataclasses.replace(ln, text=text, cut="", lost="", lost_after="", lost_joined=False)
        )
    return out


def needed(texts: list[str]) -> bool:
    """Whether the lowering must read the program at all (a cheap test of its text)."""
    if any(_SERVICE.search(t) for t in texts):
        return True
    named = {m.group(1).upper() for t in texts for m in _SET_NAME.finditer(t)}
    return bool(named) and any(m and m.group(1).upper() in named for m in map(_FULLWORD.match, texts))


def _split(op: str) -> tuple[str, list[str], str | None]:
    """A MOVE operand as (name, qualifiers innermost first, the parenthesised group or None)."""
    group = None
    if "(" in op:
        op, group = op[: op.index("(")], op[op.index("(") + 1 : op.rindex(")")]
    words = op.split()
    return words[0], [w for w in words[1:] if w.upper() not in ("OF", "IN")], group


def _holder(records: list, name: str, quals: list[str], subs: int) -> bool:
    """Whether `name` (qualified by `quals`, named with `subs` subscripts) is one plain fullword binary integer, with
    one subscript per OCCURS level above it: what may hold an address in data (#5119: a table of addresses too)."""
    its = []
    for r in records:
        for it in r.walk():
            if it.name.upper() != name.upper():
                continue
            up, want = it.parent, [q.upper() for q in quals]
            while up is not None and want:
                if up.name.upper() == want[0]:
                    want.pop(0)
                up = up.parent
            if not want:
                its.append(it)
    if len(its) != 1:
        return False  # (none, or ambiguous without a qualifier: IBM's compiler refuses that too)
    it, up, levels = its[0], its[0], 0
    while up is not None:
        if up.redefines:
            return False  # (#5119: a token written over bytes that are another item's is not modelled)
        levels += up.occurs != 1
        up = up.parent
    return (levels == subs and not it.children and it.category == "NUMERIC" and it.usage in ("BINARY", "COMP-5")
            and it.size == 4 and it.scale == 0)  # fmt: skip


def _mask(text: str) -> str:
    return _outside_literals(text).upper()


def _cell_list(records: list) -> tuple[object | None, list]:
    """The LINKAGE 01 that can be a BLL cell list (the first, or the second after DFHCOMMAREA) and the LINKAGE 01s
    after it; (None, []) when that record is no list of fullwords led by a FILLER."""
    linkage = [r for r in records if r.section == "LINKAGE" and r.level in (1, 77)]
    at = 1 if linkage and linkage[0].name == "DFHCOMMAREA" else 0
    if len(linkage) <= at:
        return None, []
    cand = linkage[at]
    kids = cand.children
    ok = (
        cand.level == 1
        and cand.pic is None
        and not cand.redefines
        and len(kids) >= 2
        and kids[0].name == "FILLER"
        and all(
            not k.children and k.category == "NUMERIC" and k.usage in ("BINARY", "COMP-5") and k.size == 4
            and k.occurs == 1 and not k.redefines and k.scale == 0
            for k in kids
        )
    )  # fmt: skip
    return (cand, linkage[at + 1 :]) if ok else (None, [])


def _near_list(records: list) -> tuple[Any, str] | None:
    """The LINKAGE 01 at the list's place that IBM's FILLER-led shape names but `_cell_list` rejects, with the first
    child that is no plain fullword binary cell (#5119); None when there is no such group."""
    linkage = [r for r in records if r.section == "LINKAGE" and r.level in (1, 77)]
    at = 1 if linkage and linkage[0].name == "DFHCOMMAREA" else 0
    if len(linkage) <= at:
        return None
    cand = linkage[at]
    kids = cand.children
    if cand.level != 1 or cand.pic is not None or len(kids) < 2 or kids[0].name != "FILLER":
        return None
    if cand.redefines:
        return cand, f"{cand.name} REDEFINES {cand.redefines}"
    for k in kids:
        bad = (
            "a group" if k.children else
            "a REDEFINES" if k.redefines else
            "an OCCURS table" if k.occurs != 1 else
            "not binary" if k.category != "NUMERIC" or k.usage not in ("BINARY", "COMP-5") else
            "not a fullword" if k.size != 4 or k.scale != 0 else
            ""
        )  # fmt: skip
        if bad:
            return cand, f"{k.name} is {bad}"
    return None


def _map(cand, rest: list) -> Cells:
    cells = [k.name.upper() for k in cand.children[1:]]
    base: dict[str, str] = {}
    extra: dict[str, list[str]] = {}
    of: dict[str, tuple[str, int]] = {}
    i = 0
    for r in rest:
        if r.level != 1:
            raise Refused(f"a level-{r.level} item {r.name} among the records the cells address")
        if r.name == "DFHCOMMAREA":
            raise Refused("DFHCOMMAREA after the BLL cell list (IBM: its definition must precede the list)")
        if r.redefines:
            raise Refused(f"{r.name} REDEFINES {r.redefines} among the records the cells address")
        n = max(1, math.ceil(r.size * r.occurs / CELL_SPAN))
        if i + n > len(cells):
            break  # (the records past the last cell have none: a SERVICE RELOAD of one is refused)
        base[r.name.upper()] = cells[i]
        extra[r.name.upper()] = cells[i + 1 : i + n]
        for k, c in enumerate(cells[i : i + n]):
            of[c] = (r.name.upper(), k)
        i += n
    return Cells(cand.name.upper(), cells, base, extra, of)


def _tail(text: str, end: int, names: set[str]) -> str | None:
    """What follows a lowered statement's last operand and is no part of the statement's end: a subscript or reference
    modification '(', a qualifier OF / IN, or a further data name (the operand is not one plain name); else None."""
    rest = text[end:].lstrip()
    if rest.startswith("("):
        return "("
    nxt = _WORD.match(rest)
    if nxt is None or nxt.group(0).upper() in _ENDS:
        return None
    word = nxt.group(0).upper()
    return word if word in ("OF", "IN") or word in names else None


def plan(lines: list[Line], records: list, own: str, oracle: bool = False) -> Plan | None:
    """The lowering of a program (its logical lines, its records as det.layout parses them; `own` the program's file:
    only its own lines are changed), or None when it needs none; `oracle`: written for GnuCOBOL and the stub, not det.
    Raises Refused."""
    proc_at = next((i for i, ln in enumerate(lines) if _PROCEDURE.match(ln.text)), None)
    if proc_at is None:
        return None
    proc = list(range(proc_at, len(lines)))
    masked = {i: _mask(lines[i].text) for i in proc}
    cand, rest = _cell_list(records)
    cells = _map(cand, rest) if cand is not None else None
    text = "\n".join(masked[i] for i in proc)
    starts = []
    pos = 0
    for i in proc:
        starts.append(pos)
        pos += len(masked[i]) + 1

    def line_of(at: int) -> int:
        lo, hi = 0, len(starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if starts[mid] <= at:
                lo = mid
            else:
                hi = mid - 1
        return proc[lo]

    execs = [(m.start(), m.end()) for m in _EXEC.finditer(text)]

    def in_exec(at: int) -> bool:
        return any(a <= at < b for a, b in execs)

    if cells is not None and not (
        _RELOAD.search(text)
        or any(
            o.group(1) in ("SET", "DATAPOINTER") and o.group(2) in cells.cells
            for a, b in execs
            for o in _OPTION.finditer(text, a, b)
        )
    ):
        cells = None  # a list of fullwords and no evidence of BLL addressing: ordinary data, as in VS COBOL II
    near = _near_list(records) if cells is None else None
    if near is not None:
        named = [
            o.group(2)
            for a, b in execs
            for o in _OPTION.finditer(text, a, b)
            if o.group(1) in ("SET", "DATAPOINTER") and o.group(2) in {k.name.upper() for k in near[0].children[1:]}
        ]
        reloads = [m for m in _RELOAD.finditer(text) if not in_exec(m.start()) and m.group(1) != "DFHCOMMAREA"]
        if named or reloads:
            raise Refused(
                f"the BLL cell list {near[0].name} is not a list of plain fullword binary cells ({near[1]}), but "
                + (
                    "a SET / DATAPOINTER option names one of its items"
                    if named
                    else "SERVICE RELOAD addresses a record"
                )
            )
    linkage = {r.name.upper() for r in records if r.section == "LINKAGE" and r.level == 1}
    names = {it.name.upper() for r in records for it in r.walk()}
    out = Plan()
    through: set[str] = set()
    # ---- the statements: (start, end, replacement, event) in text order ----------------------------------------
    found: list[tuple[int, int, str, tuple]] = []
    resumes = _le_resumes(lines, proc, starts, text, line_of, in_exec, oracle, cells is not None)
    resumes += _le_numvals(lines, proc, text, line_of, in_exec, oracle)
    for m in _RELOAD.finditer(text):
        if in_exec(m.start()):
            continue
        rec = m.group(1)
        where = f"line {lines[line_of(m.start())].line}"
        extra = _tail(text, m.end(), names | (set(cells.cells) if cells is not None else set()))
        if extra is not None:
            raise Refused(f"SERVICE RELOAD {rec} {extra} ({where}): the operand is not one plain record name")
        if cells is not None and rec == cells.name:
            found.append((m.start(), m.end(), "CONTINUE", ("none",)))  # (the list is always addressed)
        elif cells is not None and rec in cells.base:
            found.append((m.start(), m.end(), f"SET ADDRESS OF {rec} TO {cells.base[rec]}", ("reload", rec)))
        elif rec not in linkage:
            raise Refused(f"SERVICE RELOAD {rec} ({where}): not a LINKAGE SECTION 01 record")
        elif cells is not None and rec != "DFHCOMMAREA":
            raise Refused(f"SERVICE RELOAD {rec} ({where}): no BLL cell addresses it")
        else:  # DFHCOMMAREA, or a program with no BLL cells (VS COBOL II ignores SERVICE RELOAD, IBM p. 24)
            found.append((m.start(), m.end(), "CONTINUE", ("none",)))
    if cells is not None:
        cellset = set(cells.cells)
        for m in _ADD.finditer(text):
            a, b = m.group(1), m.group(2)
            if in_exec(m.start()) or (a not in cellset and b not in cellset):
                continue
            ra, rb = cells.of.get(a), cells.of.get(b)
            if ra is None or rb is None or ra[0] != rb[0] or rb[1] != ra[1] + 1:
                raise Refused(f"ADD 4096 {a} GIVING {b} (line {lines[line_of(m.start())].line}): {b} is not the "
                              f"secondary cell after {a} of one record")  # fmt: skip
            found.append((m.start(), m.end(), "CONTINUE", ("extra", rb[0], b)))
        for m in _MOVE.finditer(text):
            (a, qa, ga), (b, qb, gb) = _split(m.group(1)), _split(m.group(2))
            if in_exec(m.start()) or (a not in cellset and b not in cellset):
                continue
            where = f"line {lines[line_of(m.start())].line}"
            shown = f"MOVE {m.group(1)} TO {m.group(2)}"
            if cells.of.get(b, ("", 0))[1] or cells.of.get(a, ("", 0))[1]:
                raise Refused(f"MOVE {a} TO {b} ({where}): a secondary cell of a long record (only ADD 4096 sets one)")
            for n, q, g in ((a, qa, ga), (b, qb, gb)):
                if g is not None and ":" in g:
                    raise Refused(f"{shown.split('(')[0].strip()} ( ({where}): the operand is subscripted, "
                                  "reference-modified or qualified, not one plain item")  # fmt: skip
                if n in cellset and (q or g is not None):
                    raise Refused(f"{shown} ({where}): the operand is subscripted, reference-modified or qualified, "
                                  "not one plain item")  # fmt: skip
                for sub in (g or "").split(",") if g is not None else []:
                    if not _SUBSCRIPT.match(sub) or any(w.upper() in cellset for w in _WORD.findall(sub)):
                        raise Refused(f"{shown} ({where}): a subscript that is no plain name or number, or a BLL "
                                      "cell used as a number")  # fmt: skip
            clear = a.upper() in _CLEARS and b in cellset
            data = None if clear else b if a in cellset and b not in cellset else a if a not in cellset else None
            if data is not None and data.upper() in _FIGURATIVE:
                raise Refused(f"MOVE {a} TO {b} ({where}): only ZERO or LOW-VALUES clears a cell")
            if data is not None:
                dq, dg = (qb, gb) if data == b else (qa, ga)
                nsubs = len(dg.split(",")) if dg is not None else 0
                if data == cells.name or not _holder(records, data, dq, nsubs):
                    raise Refused(f"{shown} ({where}): an address moved to or from {data}, no plain "
                                  "fullword (or a qualifier / subscript that does not name exactly one)")  # fmt: skip
            extra = _tail(text, m.end(), set())
            if extra in ("(", "OF", "IN"):
                raise Refused(f"MOVE {a} TO {b} {extra} ({where}): the operand is subscripted, reference-modified or "
                              "qualified, not one plain item")  # fmt: skip
            nxt = _WORD.match(text, len(text) - len(text[m.end() :].lstrip()))
            if nxt is not None and nxt.group(0) not in _ENDS and (nxt.group(0) in names or nxt.group(0) in cellset):
                raise Refused(f"MOVE {a} TO {b} {nxt.group(0)} ({where}): an address moved to several items")
            ca, cb = m.group(1), m.group(2)  # (the operands as written: the calls keep the qualifier / subscript)
            if clear:  # (#5119: a cell cleared; IBM's conversion makes it a POINTER, NULL = all-zero bytes, X47)
                found.append((m.start(), m.end(), f"SET {b} TO NULL", ("change", b)))
            elif data is None:
                found.append((m.start(), m.end(), f"SET {b} TO {a}", ("change", b)))
            elif data == b:  # (an address into data: the token for it, IBM's chained area's "pointer to the next area")
                found.append((m.start(), m.end(), f"CALL 'GGCBLLP' USING {ca} {cb}", ("none",)))
            else:
                found.append((m.start(), m.end(), f"CALL 'GGCBLLG' USING {ca} {cb}", ("change", b)))
        for m in _COMPARE.finditer(text):
            cell, neg = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
            if in_exec(m.start()) or cell.upper() not in cellset or _COMPUTE_TARGET.search(text, 0, m.start()):
                continue
            if cells.of.get(cell.upper(), ("", 0))[1]:
                raise Refused(f"{cell} (line {lines[line_of(m.start())].line}): a secondary cell of a long record "
                              "compared (only its base cell holds an address)")  # fmt: skip
            found.append((m.start(), m.end(), f"{cell} {'NOT ' if neg else ''}= NULL", ("none",)))
        for m in _COMPARE_CELLS.finditer(text):
            left, neg, right = m.group(1), m.group(2), m.group(3)
            if in_exec(m.start()) or left.upper() not in cellset or right.upper() not in cellset:
                continue
            if _COMPUTE_TARGET.search(text, 0, m.start()):
                continue  # (COMPUTE cell = cell ...: arithmetic, refused below as a number)
            if cells.of.get(left.upper(), ("", 0))[1] or cells.of.get(right.upper(), ("", 0))[1]:
                raise Refused(f"{left} (line {lines[line_of(m.start())].line}): a secondary cell of a long record "
                              "compared (only its base cell holds an address)")  # fmt: skip
            found.append((m.start(), m.end(), f"{left} {'NOT ' if neg else ''}= {right}", ("none",)))
        for a, b in execs:
            for o in _OPTION.finditer(text, a, b):
                if o.group(2) not in cellset:
                    continue
                if o.group(1) not in _CELL_OPTIONS:
                    raise Refused(f"{o.group(1)}({o.group(2)}) (line {lines[line_of(o.start())].line}): a BLL cell "
                                  "as a command's data")  # fmt: skip
                if o.group(1) != "DATAPOINTER":
                    found.append((o.start(), o.start(), "", ("change", o.group(2))))
                elif cells.of.get(o.group(2), ("", 0))[1]:  # (#5119: FREEMAIN reads the cell; a secondary one is gone)
                    raise Refused(f"DATAPOINTER({o.group(2)}) (line {lines[line_of(o.start())].line}): a secondary "
                                  "cell of a long record holds no address (only its base cell does)")  # fmt: skip
        # every other mention of a cell (or of the list) uses an address as a number
        spans = [(s, e) for s, e, _, ev in found if e > s] + execs
        for name in [*cellset, cells.name]:
            for m in re.finditer(rf"(?<![A-Z0-9-]){re.escape(name)}(?![A-Z0-9-])", text):
                if not any(s <= m.start() < e for s, e in spans):
                    verb = _USE.search(text[max(0, m.start() - 160) : m.start()])
                    raise Refused(f"{name} (line {lines[line_of(m.start())].line}): a BLL cell used as a number"
                                  + (f" (in {verb.group(1).upper()})" if verb else ""))  # fmt: skip
        through = _paragraph_rule(lines, proc, starts, found, cells, line_of)
    if not found and not resumes:
        return None
    # ---- the edits --------------------------------------------------------------------------------------------
    pieces: dict[int, list[tuple[int, int, str]]] = {}
    for s, e, rep in resumes:
        i = line_of(s)
        if line_of(max(s, e - 1)) != i and e > s:
            raise Refused(f"SERVICE LABEL (line {lines[i].line}): written over two lines", LE_REFUSED_PREFIX)
        out.foreign = out.foreign or lines[i].file != own
        k = proc.index(i)
        pieces.setdefault(i, []).append((s - starts[k], e - starts[k], rep))
    for s, e, rep, _ev in found:
        if e == s:
            continue
        first, last = line_of(s), line_of(e - 1)
        for i in range(first, last + 1):
            out.foreign = out.foreign or lines[i].file != own
            k = proc.index(i)
            a = max(s, starts[k]) - starts[k]
            b = min(e, starts[k] + len(masked[i])) - starts[k]
            pieces.setdefault(i, []).append(
                (a, b, rep if i == first else " " * (b - a))
            )  # (the rest keeps its columns)
    for i, cuts in pieces.items():
        t = lines[i].text
        for a, b, rep in sorted(cuts, reverse=True):
            t = t[:a] + rep + t[b:]
        out.edits[i] = [row for row in t.split("\n") if row.strip()]
    if cells is not None:
        if through:
            _paragraph_reloads(lines, proc, starts, text, cells, through, own, oracle, out)
        _data_edits(lines, cells, own, proc_at, out)
    if any(LE_POINT in row[2] for row in resumes):
        ws = next((i for i in range(proc_at) if _WS.match(lines[i].text)), None)
        if ws is None:
            raise Refused("SERVICE LABEL in a program with no WORKING-STORAGE SECTION", LE_REFUSED_PREFIX)
        out.ws_at = ws
        out.inserted = [*out.inserted, f"01  {LE_POINT} PIC S9(9) COMP."]
    return out


def _past_blanks(text: str, at: int) -> int:
    """The first non-blank at or after `at`, else the end of `text`."""
    m = _NON_BLANK.search(text, at)
    return m.start() if m else len(text)


def _open_scopes(sentence: str) -> list[str]:
    """The statements still open at the end of `sentence`, outermost first."""
    stack: list[str] = []
    for m in _SCOPE_WORD.finditer(sentence):
        if m.group("open"):
            stack.append(m.group("open"))
        elif m.group("close") in stack:
            del stack[len(stack) - 1 - stack[::-1].index(m.group("close")) :]
    return stack


def _arm_end(text: str, at: int, kind: str) -> tuple[int, int] | None:
    """Where the WHEN arm or IF branch that holds `at` ends, and where its statement's END-`kind` ends; None when a
    period or another statement's end comes first."""
    stack: list[str] = []
    arm = None
    for m in _SCOPE_WORD.finditer(text, at):
        if m.group("period"):
            return None
        if m.group("open"):
            stack.append(m.group("open"))
        elif m.group("close"):
            if not stack:
                return (m.start() if arm is None else arm, m.end()) if m.group("close") == kind else None
            if stack.pop() != m.group("close"):
                return None
        elif not stack and arm is None:
            arm = m.start()
    return None


def _rows(lines, proc, starts, line_of, a: int, b: int) -> str:
    """The source between two places of the procedure text, line by line, as written (its literals keep their case)."""
    rows = []
    for k in range(proc.index(line_of(a)), proc.index(line_of(b)) + 1):
        t = lines[proc[k]].text
        lo, hi = max(a - starts[k], 0), min(b - starts[k], len(t))
        if t[lo:hi].strip():
            rows.append(t[:hi].rstrip() if lo == 0 else "    " + t[lo:hi].strip())
    return "".join(row + "\n" for row in rows)


def _le_resumes(lines, proc, starts, text, line_of, in_exec, oracle: bool, bll: bool) -> list[tuple[int, int, str]]:
    """#11114 (register L8, ASSUMED): each `CALL 'CEE3SRP' ... SERVICE LABEL` as (start, end, replacement). The label
    becomes a paragraph of its own, after a CALL that notes the point's token; after each CEESGL a GO TO DEPENDING takes
    the control there when a handler resumed at it (IBM, CEE3SRP / CEEMRCE; SERVICE LABEL). A label one level inside an
    IF or EVALUATE stays put, and its paragraph follows the statement: a copy of the rest of the arm, so a resume runs
    that and then what follows the statement."""
    labels = [m for m in _LABEL.finditer(text) if not in_exec(m.start())]
    if not labels:
        return []
    raw = "\n".join(lines[i].text.upper() for i in proc)
    heads = _heads(lines, proc)

    def refuse(at: int, why: str) -> Refused:
        return Refused(f"SERVICE LABEL (line {lines[line_of(at)].line}): {why}", LE_REFUSED_PREFIX)

    def statements(rx) -> list:  # (matches outside literals)
        return [m for m in rx.finditer(raw) if text.startswith("CALL", m.start())]

    def one_level(m, sentence: str) -> str | None:
        """The IF / EVALUATE the label stands one level inside, None for a top-level statement; else refused."""
        scopes = _open_scopes(sentence)
        if _CONDITIONAL.search(sentence) or len(scopes) > 1 or (scopes and scopes[0] not in ("IF", "EVALUATE")):
            raise refuse(m.start(), "the recovery point stands inside a conditional or iterated statement")
        return scopes[0] if scopes else None

    out: list[tuple[int, int, str]] = []
    closed: set[int] = set()
    for n, m in enumerate(labels, 1):
        before = _SRP_BEFORE.search(raw, 0, m.start())
        if oracle or before is None or not text.startswith("CALL", before.start()):
            raise refuse(m.start(), "the resume point after CEE3SRP, not BLL addressing")
        head = max((starts[k] for k in heads if starts[k] <= m.start()), default=0)
        tail_of_head = min((starts[k] for k in heads if starts[k] > m.start()), default=len(text))
        ends = [p.end() for p in _SENTENCE_END.finditer(text, head, m.start())]
        scope = one_level(m, text[ends[-1] if ends else head : m.start()])
        par = _PARAGRAPH.match(text[head:]) if head else None
        if par is not None and not par.group(2) and not _range_runs_on(text, par.group(1), m.start(), heads, starts):
            raise refuse(m.start(), f"its paragraph {par.group(1)} is named by a PERFORM, whose range would end here")
        if re.search(r"(?<![A-Z0-9-])EXIT\s+PARAGRAPH(?![A-Z0-9-])", text[head:tail_of_head]):
            raise refuse(m.start(), "its paragraph holds EXIT PARAGRAPH, which the new paragraph would cut short")
        if re.search(rf"(?<![A-Z0-9-])(?:{LE_POINT}|(?:{LE_LABEL}|{LE_AFTER})\d+)(?![A-Z0-9-])", text):
            raise refuse(m.start(), "the program declares the names the lowering uses")
        dot = _past_blanks(text, m.end())
        item = before.group(2)
        if item == "OMITTED":
            raise refuse(m.start(), "CEE3SRP with an omitted resume_token, so no handler could name the point")
        note = f"CALL 'GGCLESRP{n}' USING {item}"
        if scope is None:
            end = dot + 1 if text.startswith(".", dot) else m.end()
            out.append((m.start(), end, f"{note}.\n{LE_LABEL}{n}.\n    "))
            continue
        found = _arm_end(text, m.end(), scope)
        if found is None:
            raise refuse(m.start(), f"its {scope} is not closed by END-{scope} in one sentence")
        arm, close = found
        if close in closed:
            raise refuse(m.start(), f"a second recovery point in one {scope}")
        closed.add(close)
        if bll:
            raise refuse(m.start(), "a recovery point inside a statement of a program with BLL cells")
        if re.search(r"(?<![A-Z0-9-])NEXT\s+SENTENCE(?![A-Z0-9-])", text[head:tail_of_head]):
            raise refuse(m.start(), "its paragraph holds NEXT SENTENCE, whose sentence the lowering would end early")
        if re.search("CEE3SRP|CEESGL", raw[m.end() : arm]) or "SERVICE" in _WORD.findall(text[m.end() : arm]):
            raise refuse(m.start(), "the rest of its arm, run again on a resume, calls an LE recovery service")
        if _HDLR.search(raw) and _NUMVAL.search(text, m.end(), arm):
            raise refuse(
                m.start(), "the rest of its arm, run again on a resume, takes NUMVAL, whose condition it would miss"
            )
        out.append((m.start(), m.end(), note))
        dot = _past_blanks(text, close)
        period = text.startswith(".", dot)
        same = period and line_of(dot) == line_of(close - 1)
        rest = "CONTINUE" if period and not same else ""  # (a period left on its own line closes this)
        block = (f"\n    GO TO {LE_AFTER}{n}.\n{LE_LABEL}{n}.\n{_rows(lines, proc, starts, line_of, m.end(), arm)}"
                 f"    CONTINUE.\n{LE_AFTER}{n}.\n    {rest}")  # fmt: skip
        out.append((close, dot + 1 if same else close, block))
    if len(statements(_SRP_NAME)) != len(labels):
        raise refuse(labels[0].start(), "a CALL 'CEE3SRP' without its own SERVICE LABEL")
    signals = statements(_SGL)
    if len(signals) != len(statements(_SGL_NAME)) or any(
        _CALL_TAIL.match(text, _past_blanks(text, m.end())) for m in signals
    ):
        raise refuse(labels[0].start(), "a CALL 'CEESGL' of another form, which a resume could not be taken after")
    jump = f"\n    {_le_jump(len(labels))}\n    "
    out += [(m.end(), m.end(), jump) for m in signals]
    return out


def _le_jump(labels: int) -> str:
    """What takes the control to the SERVICE LABEL a handler resumed at."""
    targets = " ".join(f"{LE_LABEL}{n}" for n in range(1, labels + 1))
    return f"CALL 'GGCLERES' USING {LE_POINT}\n    GO TO {targets}\n      DEPENDING ON {LE_POINT}"


def _argument(text: str, at: int) -> str | None:
    """The one identifier inside the parentheses that open at or after `at`, else None."""
    a = _past_blanks(text, at)
    if not text.startswith("(", a):
        return None
    depth = 0
    for k in range(a, len(text)):
        depth += {"(": 1, ")": -1}.get(text[k], 0)
        if depth == 0:
            inner = " ".join(text[a + 1 : k].split())
            return inner if _IDENTIFIER.fullmatch(inner) else None
    return None


def _le_numvals(lines, proc, text, line_of, in_exec, oracle: bool) -> list[tuple[int, int, str]]:
    """#11114 (register L8, ASSUMED): in a unit that calls CEEHDLR, each COMPUTE / MOVE holding FUNCTION NUMVAL or
    NUMVAL-C gets, before it, a CALL that raises LE's condition for an invalid argument, then the SERVICE LABEL jump.
    Any other place for the function is refused. GnuCOBOL raises no such condition: the oracle's text is unchanged."""
    raw = "\n".join(lines[i].text.upper() for i in proc)
    if oracle or not any(text.startswith("CALL", m.start()) for m in _HDLR.finditer(raw)):
        return []
    labels = sum(not in_exec(m.start()) for m in _LABEL.finditer(text))
    calls: dict[int, list[str]] = {}
    for m in _NUMVAL.finditer(text):
        name = m.group(1).upper()

        def refuse(why: str, at: int = m.start(), name: str = name) -> Refused:
            return Refused(f"FUNCTION {name} under CEEHDLR (line {lines[line_of(at)].line}): {why}", LE_REFUSED_PREFIX)

        verb = None
        for found in _STATEMENT.finditer(text, 0, m.start()):
            verb = found
        if verb is None or verb.group(1) not in ("COMPUTE", "MOVE"):
            raise refuse("only a COMPUTE or MOVE is guarded for LE's condition on an invalid argument")
        arg = _argument(text, m.end())
        if arg is None:
            raise refuse("its argument is not one data item, so LE's condition cannot be raised")
        service = "GGCLENVC" if name == "NUMVAL-C" else "GGCLENV"
        rows = calls.setdefault(verb.start(), [])
        rows.append(f"CALL '{service}' USING {arg}")
        if labels:
            rows.append(_le_jump(labels))
    return [(at, at, "".join(f"{row}\n    " for row in rows)) for at, rows in calls.items()]


def _range_runs_on(text: str, name: str, at: int, heads: list[int], starts: list[int]) -> bool:
    """Whether every PERFORM (or PROCEDURE) naming paragraph `name` starts a THRU range that ends at a later paragraph,
    so the paragraphs the lowering makes inside `name` stay in the range."""
    word = r"(?<![A-Z0-9-]){}(?![A-Z0-9-])"
    for m in re.finditer(
        rf"(?<![A-Z0-9-])(PERFORM|THRU|THROUGH|PROCEDURE(?:\s+IS)?)\s+{word.format(re.escape(name))}", text
    ):
        last = _THRU.match(text, _past_blanks(text, m.end()))
        if m.group(1) in ("THRU", "THROUGH") or last is None or last.group(1) == name:
            return False
        heading = re.compile(word.format(re.escape(last.group(1))))
        if not any(starts[k] > at and heading.match(text, _past_blanks(text, starts[k])) for k in heads):
            return False
    return True


def _heads(lines, proc) -> list[int]:
    """The places in `proc` (its indexes past the PROCEDURE DIVISION header) where a paragraph or section name starts."""
    return [k for k, i in enumerate(proc) if k and (m := _PARAGRAPH.match(lines[i].text))
            and m.group(1).upper() not in _ENDS]  # fmt: skip


def _paragraph_rule(lines, proc, starts, found, cells: Cells, line_of) -> set[str]:
    """IBM: SERVICE RELOAD must follow every statement that changes a cell, and a long record's secondary cells are
    reset before it (refused when too early). A change with no SERVICE RELOAD of its record later in the same paragraph
    is addressed again at the next paragraph name (IBM's chained storage areas): the records so changed are returned,
    to be reloaded at every paragraph name; a long record's secondary cells must be reset before that name too."""
    heads = [starts[k] for k in _heads(lines, proc)]
    events = sorted(found, key=lambda f: f[0])
    pending: dict[str, tuple[set[str], int]] = {}
    through: set[str] = set()

    def close() -> None:
        for rec, (left, at) in pending.items():
            if left:
                raise Refused(f"{cells.base[rec]} changed (line {lines[line_of(at)].line}) and a paragraph name reached "
                              f"before its secondary cells {', '.join(sorted(left))} were reset")  # fmt: skip
            through.add(rec)

    h = 0
    for s, _e, _rep, ev in events:
        while h < len(heads) and heads[h] <= s:
            close()
            pending.clear()
            h += 1
        if ev[0] == "change":
            rec, k = cells.of.get(ev[1], (None, 0))
            if rec is None:
                continue  # (a cell no record has: only its value changes)
            if k:
                raise Refused(f"{ev[1]} (line {lines[line_of(s)].line}): a secondary cell of a long record set by a "
                              "command (only ADD 4096 sets one)")  # fmt: skip
            pending[rec] = (set(cells.extra[rec]), s)
        elif ev[0] == "extra" and ev[1] in pending:
            pending[ev[1]][0].discard(ev[2])
        elif ev[0] == "reload":
            left = pending.pop(ev[1], (set(), s))[0]
            if left:
                raise Refused(f"SERVICE RELOAD {ev[1]} (line {lines[line_of(s)].line}) before its secondary cells "
                              f"{', '.join(sorted(left))} were reset")  # fmt: skip
    close()
    return through


def _paragraph_reloads(lines, proc, starts, text, cells: Cells, through: set[str], own: str, oracle: bool,
                       out: Plan) -> None:  # fmt: skip
    """Each record in `through` reloaded from its base cell at the head of every paragraph and section (IBM's compiler
    re-addresses at each procedure name, however it is reached: falling into it, GO TO, PERFORM, a HANDLE exit). A
    paragraph that is only EXIT reads no record, so it is left alone."""
    recs = [r for r in cells.base if r in through]  # (in the cells' order: the same text every time)
    stmts = [f"    SET ADDRESS OF {r} TO {cells.base[r]}." if oracle else f"    CALL 'GGCBLLR' USING {r} {cells.base[r]}."
             for r in recs]  # fmt: skip
    heads = _heads(lines, proc)
    if re.search(r"(?<![A-Z0-9-])DECLARATIVES\s*\.", text):
        raise Refused("DECLARATIVES in a program whose records are addressed again at paragraph names")
    for n, k in enumerate(heads):
        i = proc[k]
        m = _PARAGRAPH.match(lines[i].text)
        if m is None:  # (_heads matched it)
            continue
        end = starts[heads[n + 1]] if n + 1 < len(heads) else len(text)
        if text[starts[k] + m.end() : end].strip() == "EXIT.":
            continue
        out.foreign = out.foreign or lines[i].file != own
        base, *more = out.edits.get(i) or [lines[i].text]
        rest = base[m.end() :]
        out.edits[i] = [base[: m.end()], *stmts, *([rest] if rest.strip() else []), *more]


def _data_edits(lines: list[Line], cells: Cells, own: str, proc_at: int, out: Plan) -> None:
    """The cell list leaves LINKAGE and is written in WORKING-STORAGE as POINTERs (a record's base cells; secondary
    cells and the FILLER are dropped: the pointer addresses the whole record)."""
    link = next((i for i in range(proc_at) if _LINKAGE.match(lines[i].text)), None)
    at = next((i for i in range(link or 0, proc_at)
               if link is not None and re.match(rf"^\s*01\s+{re.escape(cells.name)}\s*\.", lines[i].text, re.I)), None)  # fmt: skip
    ws = next((i for i in range(proc_at) if _WS.match(lines[i].text)), None)
    if at is None or ws is None:
        raise Refused("the BLL cell list or the WORKING-STORAGE SECTION is not in the program's own text")
    end = next((i for i in range(at + 1, proc_at + 1) if i == proc_at or _ENTRY.match(lines[i].text)), proc_at)
    out.foreign = out.foreign or any(lines[i].file != own for i in [at, *range(at + 1, end), ws])
    for i in range(at, end):
        out.edits[i] = []
    secondary = {c for v in cells.extra.values() for c in v}
    out.ws_at = ws
    out.inserted = [f"01  {cells.name}."] + [f"    05  {c} USAGE POINTER." for c in cells.cells if c not in secondary]


def _records(lines: list[Line]) -> list:
    return L.parse(lines)


def lower(lines: list[Line], own: str | None = None) -> list[Line]:
    """The det translator's lowering of its logical lines (COPY members expanded): unchanged when the program needs none.
    Raises Refused."""
    lines = alias_calls(lines)  # #11114: before any test of the text, which reads a literal CALL
    texts = [ln.text for ln in lines]
    if not lines or not (needed(texts) or _numval_guarded(texts)):
        return lines
    own = own or lines[0].file
    p = plan(lines, _records(lines), own)
    if p is None:
        return lines
    out: list[Line] = []
    for i, ln in enumerate(lines):
        if i in p.edits:
            out += [
                dataclasses.replace(ln, text=t, cut="", lost="", lost_after="", lost_joined=False) for t in p.edits[i]
            ]
        else:
            out.append(ln)
        if i == p.ws_at:
            out += [Line(t, ln.file, ln.line) for t in p.inserted]
    return out


def _fixed(text: str) -> list[str]:
    """Columns 8-72 of one line of fixed form, wrapped at a space outside literals when longer than 65."""
    rows = []
    while len(text) > 65:
        bare = _outside_literals(text)
        cut = bare.rfind(" ", 5, 65)
        if cut <= 4:
            raise Refused("a lowered statement too long for fixed form")
        rows.append(text[:cut].rstrip())
        text = "    " + text[cut:].lstrip()
    rows.append(text)
    return rows


def lower_text(source: str, dirs: list[Path]) -> str:
    """The equivalence oracle's lowering of a fixed-form program's text (COPY members found in `dirs`), so GnuCOBOL runs
    the program the det port was translated from: unchanged when it needs none. Raises Refused."""
    raw = source.splitlines()
    if not needed([r[7:72] if len(r) > 6 and r[6] not in "*/" else "" for r in raw]):
        return source
    own = "<program>"
    lines = expand(logical_lines(raw, own), list(dirs))
    p = plan(lines, _records(lines), own, oracle=True)
    if p is None:
        return source
    if (
        p.foreign
    ):  # (#5119: a COPY member holds a changed line, which has no line of the raw text: write the whole program)
        rows: list[str] = []
        for i, ln in enumerate(lines):
            rows += ["       " + r for t in p.edits.get(i, [ln.text]) for r in _fixed(t)]
            if i == p.ws_at:
                rows += ["       " + r for t in p.inserted for r in _fixed(t)]
        return "\n".join(rows) + "\n"
    edits: dict[int, list[str]] = {}
    for i, texts in p.edits.items():
        n = lines[i].line - 1
        edits[n] = [r for t in texts for r in _fixed(t)]
        k = n + 1
        while k < len(raw) and len(raw[k]) > 6 and raw[k][6] == "-":  # (a continuation of the line: part of it)
            edits[k] = []
            k += 1
    out: list[str] = []
    for n, row in enumerate(raw):
        if n in edits:
            texts = edits[n]
            out += [row[:6].ljust(6) + " " + texts[0]] + ["       " + t for t in texts[1:]] if texts else [
                row[:6].ljust(6) + "*"]  # fmt: skip
        else:
            out.append(row)
        if p.ws_at is not None and n == lines[p.ws_at].line - 1:
            out += ["       " + t for t in p.inserted]
    return "\n".join(out) + ("\n" if source.endswith("\n") else "")
