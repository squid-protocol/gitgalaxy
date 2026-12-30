"""A JCL SORT (DFSORT) step as a COBOL program (#4268): the control statements a step's SYSIN holds, with the
SYMNAMES it names, parsed into a model and lowered onto the COBOL SORT / MERGE statement, which the det port already
translates (cobolrt/Sort) and GnuCOBOL runs. The oracle runs the lowered program; the port is its det translation.

    parse(sysin, symnames) -> Control
    cobol_program(control, reclen, inputs) -> COBOL source (fixed format)

The model (IBM z/OS DFSORT Application Programming Guide, SC23-6878; "SORT / MERGE control statements", "INCLUDE /
OMIT control statements", "OPTION control statement", "Using symbols for fields and constants"):

* SORT FIELDS=(p,m,f,o,...) or FIELDS=(p,m,o,...),FORMAT=f, SORT FIELDS=COPY, MERGE FIELDS=(...). Formats: CH and BI
  (unsigned: byte order), ZD and PD (signed, by value). p is the 1-based byte position.
* EQUALS (OPTION EQUALS, or the EQUALS operand of SORT / MERGE): records with equal keys keep their input order --
  WITH DUPLICATES IN ORDER. Without it (the shipped installation default is EQUALS=NO) their order is undefined: no
  DUPLICATES phrase, so cobolrt/Sort stops the run by name on two such records whose bytes differ. A MERGE without
  EQUALS is refused (COBOL's MERGE always takes the USING order, an order DFSORT does not promise).
* INCLUDE / OMIT COND=(...) [,FORMAT=f]: a field compared (EQ NE GT GE LT LE) with a field of the same format, or with
  a constant -- C'...' (cut or blank-padded to the field), X'...' (cut or X'00'-padded), or a decimal number against a
  ZD / PD field -- joined by AND / OR (& / |) and parentheses, AND binding tighter. Applied to each input record
  before the sort (an INPUT PROCEDURE), or to each merged record (an OUTPUT PROCEDURE).
* SYMNAMES: `name,p,m[,f]` fields and `name,constant` constants; anything after a blank is a remark.
* Several inputs of a SORT are SORTIN's concatenation, in order; a MERGE's are SORTIN01, SORTIN02, ...

* OUTREC FIELDS=(...) (or BUILD=): the output record rebuilt from, in order, input fields (p,m or a SYMNAMES field; CH or
  BI), nX blanks, nZ binary zeros and C'...' / X'...' constants, optionally each after its own `o:` output position,
  which must be the next free byte (a gap or an overlap is refused). Applied after the sort / merge, to the record the
  INCLUDE / OMIT kept; the output record is as long as the items. Sort keys and conditions name INPUT positions.

  An item `p,m,ZD,EDIT=(pattern)` (a ZD symbol field followed by EDIT=) edits the field's value: the pattern holds T
  (significant digit) places and at most one decimal point; the digits of the value's magnitude are mapped to the
  pattern's digit places, padded on the left with zeros or losing the leftmost digits when the pattern holds fewer, and
  with no S in the pattern no sign is shown (SC23-6878, "OUTREC control statement", p,m,f,edit). The output item is as
  long as the pattern. ASSUMED: the ZD data holds valid digits (IBM gives a 0C7 on an invalid one). A symbol field of
  format ZD / PD with no EDIT= is the bytes p,m (the symbol's format types a comparison or conversion only).

* INREC FIELDS=(...) (or BUILD=), a SORT or COPY: the same items as OUTREC, but applied to each record the INCLUDE /
  OMIT kept, BEFORE the sort: the sort keys, SUM FIELDS and OUTREC then name positions of the INREC record, which is as
  long as its items. Order of the statements' effect: INCLUDE / OMIT, INREC, SORT, SUM, OUTREC (SC23-6878, "Processing
  order"). A MERGE takes no INREC here (refused).

* SUM FIELDS=NONE or FIELDS=(p,m,f,...) [,FORMAT=f] with f PD or ZD (a SORT): the records of one key (CH or BI keys;
  equal bytes) become one, with each summary field replaced by the sum of that field over the group (a lone record is
  written as it is). With EQUALS the first record of the group is kept. Without it IBM calls the record kept
  unpredictable (SC23-6878, "SUM control statement"), so the run stops by name when two records of a group differ in a
  byte that reaches the output outside the summary fields. A positive ZD sum has zone F, printable digits (SC23-6878,
  "SUM statement notes", ZDPRINT; that ZDPRINT is the installation default is ASSUMED, register X90); a negative one
  zone D; a record nothing was added to keeps its own sign. FIELDS=NONE keeps one record of each key. Applied after
  the sort and before OUTREC. A sum that does not fit its field stops the run by name (what DFSORT does then is its
  OVFLO option's choice, which the model does not read).

* JOINKEYS F1=ddn,FIELDS=(p,m,A,...), JOINKEYS F2=..., REFORMAT FIELDS=(F1:p,m,...,F2:p,m,...), SORT FIELDS=COPY and
  OUTFIL FNAMES=ddn with INCLUDE=(...) or SAVE ("Joining records"): the two files are sorted by their keys (unsigned
  bytes of equal total length, here compared as CH), only paired records are joined (no JOIN statement), every F1 record
  with every F2 record of its key, into the REFORMAT record. Each OUTFIL with INCLUDE takes the records its condition
  keeps; SAVE takes those no INCLUDE took. As without EQUALS above, two records of one file with equal keys whose bytes
  differ stop the run by name, so a key's records are copies and their pairs' order cannot show. The F2 records are held
  in a table (`join_program`); more than F2_LIMIT stops the run by name.

* INREC IFTHEN=(WHEN=(logexp),OVERLAY=(c:item,...))[,IFTHEN=...] ("INREC control statement", "IFTHEN"): each record
  takes the items of the FIRST clause whose condition it meets, written over it at their positions; a record that meets
  none keeps its bytes. The reformatted record is as long as the input record or the furthest item of any clause, blanks
  filled in. A SORTOUT that states a fixed LRECL under the reformatted length cuts each record on the right (register
  X96, ASSUMED). BUILD / PARSE in a clause, WHEN=INIT / NONE / ANY, HIT=, IFOUTLEN and OUTREC IFTHEN are refused.

* INREC PARSE= / BUILD= with OUTFIL BUILD / OUTREC / OVERLAY is not lowered (`outfil_stop`): only the step IBM ends
  with ICE222A, because an OUTFIL DD states a fixed LRECL that is not the length of its records, is modelled.

* ICETOOL COUNT / SELECT / OCCUR / STATS in one step (#12139): one COBOL program, the operators in order
  (`parse_icetool_report`, `icetool_report_program`; register X98, ASSUMED). A lone COPY is `parse_icetool`'s.

Everything else is refused by name (Refused): JOIN, any other OUTFIL without JOINKEYS, RECORD / ALTSEQ and the other
statements, the other formats (FI, AQ, AC, ...), OPTION operands other than EQUALS / NOEQUALS, a ZD key over 18 digits,
a field outside the record, and comparisons DFSORT pads or converts across formats.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

FORMATS = ("CH", "BI", "ZD", "PD")
OPS = {"EQ": "=", "NE": "NOT =", "GT": ">", "GE": ">=", "LT": "<", "LE": "<="}
# columns 2-71 hold a control statement; column 1 is a label or blank (DFSORT: "Control statement format")
LAST = 71


class Refused(ValueError):
    """A control statement, operand or field the model does not cover, by name."""


@dataclass(frozen=True)
class Field:
    pos: int  # 1-based
    length: int
    fmt: str


@dataclass(frozen=True)
class Key:
    field: Field
    descending: bool


@dataclass(frozen=True)
class Const:
    kind: str  # C, X or N (decimal)
    text: str  # C: the characters; X: the hex digits; N: the signed number


@dataclass(frozen=True)
class Fill:
    length: int
    zero: bool  # nZ binary zeros, else nX blanks


@dataclass(frozen=True)
class Edit:
    """A ZD field edited by a pattern of T digits and one decimal point (`p,m,ZD,EDIT=(TTT.TT)`), the digits of the
    field's magnitude laid into the pattern's digit places (the sign is not shown: the pattern has no S)."""

    pos: int  # 1-based
    length: int  # the ZD field's digits
    pattern: str


@dataclass(frozen=True)
class Cmp:
    left: Field
    op: str
    right: Field | Const


@dataclass(frozen=True)
class Logic:
    op: str  # AND / OR
    left: Cmp | Logic
    right: Cmp | Logic


@dataclass(frozen=True)
class Join:
    """JOINKEYS / REFORMAT / OUTFIL: the two input DD names and their keys, the joined record's fields (file 1 or 2), and
    the output DDs with the records each takes (None: SAVE, those no other output takes)."""

    inputs: tuple[str, str]
    keys: tuple[tuple[Field, ...], tuple[Field, ...]]
    fields: tuple[tuple[int, Field], ...]
    outputs: tuple[tuple[str, Cmp | Logic | None], ...]

    @property
    def length(self) -> int:
        return sum(f.length for _, f in self.fields)


@dataclass(frozen=True)
class Control:
    verb: str  # SORT, MERGE or COPY
    keys: tuple[Key, ...]
    cond: Cmp | Logic | None  # the records kept
    omit: bool  # cond names the records dropped (OMIT), not those kept (INCLUDE)
    equals: bool
    outrec: tuple[Field | Const | Fill | Edit, ...] = ()  # the output record's items; empty: the record as it is
    sum_fields: tuple[Field, ...] | None = None  # SUM FIELDS: None no SUM statement, () FIELDS=NONE
    inrec: tuple[Field | Const | Fill | Edit, ...] = ()  # the record the sort works on, built before it; empty: as read
    join: Join | None = None  # JOINKEYS: the step joins two files (`join_program`), and the fields above are unused
    # INREC IFTHEN=(WHEN=,OVERLAY=): per clause its condition and the (output position, item) pairs it writes
    ifthen: tuple[tuple[Cmp | Logic, tuple[tuple[int, Field | Const | Fill], ...]], ...] = ()

    @property
    def rebuilt(self) -> bool:
        """Whether the output record is not the input record (an INREC or OUTREC builds it)."""
        return bool(self.inrec or self.ifthen or self.outrec or self.join)

    def sorted_len(self, reclen: int) -> int:
        """The length of the record the sort works on, for input records of `reclen` bytes."""
        if self.ifthen:
            return max(reclen, *(at + _out_len(x) - 1 for _, items in self.ifthen for at, x in items))
        return sum(_out_len(x) for x in self.inrec) if self.inrec else reclen

    def built_len(self, reclen: int) -> int:
        """The length of an output record for input records of `reclen` bytes."""
        if self.outrec:
            return sum(_out_len(x) for x in self.outrec)
        return self.sorted_len(reclen)


def _split_top(text: str) -> list[str]:
    """`text` cut at the commas outside quotes and parentheses."""
    out, depth, cur, quote = [], 0, "", False
    for ch in text:
        if ch == "'":
            quote = not quote
        elif not quote and ch == "(":
            depth += 1
        elif not quote and ch == ")":
            depth -= 1
        if ch == "," and depth == 0 and not quote:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [*out, cur]


def _first_word(text: str) -> tuple[str, str]:
    """The text up to the first blank outside quotes, and the rest (a remark, or the next operand group)."""
    quote = False
    for i, ch in enumerate(text):
        if ch == "'":
            quote = not quote
        elif ch == " " and not quote:
            return text[:i], text[i:]
    return text, ""


def _statements(sysin: str) -> list[tuple[str, str]]:
    """(name, operands) per control statement: a statement whose operands end in a comma continues on the next line."""
    out: list[tuple[str, str]] = []
    pending = False
    for raw in sysin.splitlines():
        line = raw[:LAST].rstrip()
        if not line.strip() or line.startswith("*") or line.startswith("/*"):
            continue
        if pending:
            more, _ = _first_word(line.strip())
            name, ops = out[-1]
            out[-1] = (name, ops + more)
            pending = more.endswith(",")
            continue
        if line[0] != " ":
            raise Refused(f"a control statement label ({line.split()[0]})")
        parts = line.strip().split(None, 1)
        name = parts[0].upper()
        ops, _ = _first_word(parts[1].strip()) if len(parts) > 1 else ("", "")
        out.append((name, ops))
        pending = ops.endswith(",")
    return out


def _const(text: str) -> Const | None:
    m = re.fullmatch(r"C'((?:[^']|'')*)'", text)
    if m:
        return Const("C", m.group(1).replace("''", "'"))
    m = re.fullmatch(r"X'([0-9A-Fa-f]*)'", text)
    if m:
        if len(m.group(1)) % 2:
            raise Refused(f"a hexadecimal constant of an odd number of digits ({text})")
        return Const("X", m.group(1).upper())
    if re.fullmatch(r"[+-]?\d+", text):
        return Const("N", text)
    return None


def parse_symnames(symnames: str) -> dict[str, Field | Const]:
    """SYMNAMES records: `name,p,m[,f]` (a field) or `name,constant`; `*` in column 1 a comment."""
    syms: dict[str, Field | Const] = {}
    for raw in symnames.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.startswith("*"):
            continue
        text, _ = _first_word(line.strip())
        parts = _split_top(text)
        name = parts[0].upper()
        if len(parts) == 2:
            c = _const(parts[1])
            if c is None:
                raise Refused(f"SYMNAMES {name}: a symbol of {parts[1]} (only fields and constants)")
            syms[name] = c
        elif len(parts) in (3, 4) and parts[1].isdigit() and parts[2].isdigit():
            fmt = parts[3].upper() if len(parts) == 4 else ""
            syms[name] = Field(int(parts[1]), int(parts[2]), fmt)
        else:
            raise Refused(f"SYMNAMES {name}: {text} (only p,m[,f] fields and constants)")
    return syms


def _check_fmt(fmt: str, where: str) -> None:
    if fmt not in FORMATS:
        raise Refused(f"{where}: format {fmt or '(none)'} (modelled: {', '.join(FORMATS)})")


def _field(
    tokens: list[str], i: int, syms: dict[str, Field | Const], fmt_default: str, with_fmt: bool
) -> tuple[Field, int]:
    """The field at tokens[i] (a symbol or p,m[,f]) and the index after it."""
    sym = syms.get(tokens[i].upper())
    if isinstance(sym, Field):
        fmt = sym.fmt
        i += 1
        if not fmt and with_fmt and i < len(tokens) and tokens[i].upper() in FORMATS:
            fmt, i = tokens[i].upper(), i + 1
        return Field(sym.pos, sym.length, fmt or fmt_default), i
    if not (tokens[i].isdigit() and i + 1 < len(tokens) and tokens[i + 1].isdigit()):
        raise Refused(f"a field of {tokens[i]} (a symbol or p,m)")
    pos, length, i = int(tokens[i]), int(tokens[i + 1]), i + 2
    fmt = fmt_default
    if with_fmt and i < len(tokens) and tokens[i].upper() not in ("A", "D") and tokens[i].upper() not in OPS:
        fmt, i = tokens[i].upper(), i + 1
    return Field(pos, length, fmt), i


def _keys(operand: str, fmt_default: str, syms: dict[str, Field | Const], verb: str) -> tuple[Key, ...]:
    tokens = [t.strip() for t in _split_top(operand.strip()[1:-1])]
    keys, i = [], 0
    while i < len(tokens):
        f, i = _field(tokens, i, syms, fmt_default, True)
        if i >= len(tokens) or tokens[i].upper() not in ("A", "D"):
            raise Refused(f"{verb} FIELDS: a key without A or D ({operand})")
        _check_fmt(f.fmt, f"{verb} FIELDS")
        keys.append(Key(f, tokens[i].upper() == "D"))
        i += 1
    return tuple(keys)


def _cond(operand: str, fmt_default: str, syms: dict[str, Field | Const]) -> Cmp | Logic:
    """COND=(...): relations joined by AND / OR, AND binding tighter; a parenthesised group is a relation."""
    items = [t.strip() for t in _split_top(operand.strip()[1:-1])]
    rels: list[Cmp | Logic] = []
    joins: list[str] = []
    i = 0
    while i < len(items):
        if items[i].startswith("("):
            rels.append(_cond(items[i], fmt_default, syms))
            i += 1
        else:
            left, i = _field(items, i, syms, fmt_default, True)
            if i >= len(items) or items[i].upper() not in OPS:
                raise Refused(f"COND: a relation without EQ / NE / GT / GE / LT / LE ({operand})")
            op = items[i].upper()
            i += 1
            # p,m[,f] is a field: a decimal constant stands alone before AND / OR or the end
            field_next = i + 1 < len(items) and items[i].isdigit() and items[i + 1].isdigit()
            right: Field | Const | None = _const(items[i]) if i < len(items) and not field_next else None
            if right is None and i < len(items) and isinstance(syms.get(items[i].upper()), Const):
                right, i = syms[items[i].upper()], i + 1  # type: ignore[assignment]
            elif right is not None:
                i += 1
            else:
                right, i = _field(items, i, syms, fmt_default, True)
            rels.append(_relation(left, op, right))
        if i < len(items):
            j = {"&": "AND", "|": "OR"}.get(items[i].upper(), items[i].upper())
            if j not in ("AND", "OR"):
                raise Refused(f"COND: {items[i]} between relations (AND / OR)")
            joins.append(j)
            i += 1
            if i == len(items):
                raise Refused(f"COND: ends with {j}")
    # AND first, then OR, each left to right
    terms: list[Cmp | Logic] = [rels[0]]
    for j, r in zip(joins, rels[1:], strict=True):
        if j == "AND":
            terms[-1] = Logic("AND", terms[-1], r)
        else:
            terms.append(r)
    out = terms[0]
    for t in terms[1:]:
        out = Logic("OR", out, t)
    return out


def _relation(left: Field, op: str, right: Field | Const) -> Cmp:
    _check_fmt(left.fmt, "COND")
    if isinstance(right, Field):
        _check_fmt(right.fmt, "COND")
        numeric = {left.fmt, right.fmt} <= {"ZD", "PD"}
        if not numeric and (left.fmt != right.fmt or left.length != right.length):
            raise Refused(f"COND: {left.fmt} {left.length} bytes against {right.fmt} {right.length} bytes "
                          "(fields of one format and length, or two numeric ones)")  # fmt: skip
    elif right.kind == "N" and left.fmt not in ("ZD", "PD"):
        raise Refused(f"COND: a {left.fmt} field against a decimal constant")
    elif right.kind != "N" and left.fmt not in ("CH", "BI"):
        raise Refused(f"COND: a {left.fmt} field against a {right.kind} constant")
    return Cmp(left, op, right)


def _build(stmt: str, operand: str, syms: dict[str, Field | Const]) -> tuple[Field | Const | Fill | Edit, ...]:
    """INREC / OUTREC FIELDS=(...): input fields, nX / nZ fills and constants, laid end to end."""
    if not (operand.startswith("(") and operand.endswith(")")):
        raise Refused(f"{stmt} FIELDS={operand}")
    tokens = [t.strip() for t in _split_top(operand[1:-1])]
    items: list[Field | Const | Fill | Edit] = []
    nxt, i = 1, 0  # the next free output byte
    while i < len(tokens):
        t = tokens[i]
        at = re.match(r"\A(\d+):(.*)", t)
        if at:
            if int(at.group(1)) != nxt:
                raise Refused(f"{stmt} position {at.group(1)}: with the next free byte at {nxt} (gaps and overlaps)")
            t = tokens[i] = at.group(2).strip()
        fill = re.fullmatch(r"\A(\d*)([XZ])", t.upper())  # nX / nZ; a bare X or Z is one byte
        sym = syms.get(t.upper())
        lit = sym if isinstance(sym, Const) else (None if t.isdigit() or sym else _const(t))
        item: Field | Const | Fill | Edit
        if fill:
            count = int(fill.group(1) or 1)
            if count < 1:
                raise Refused(f"{stmt} {t}")
            item = Fill(count, fill.group(2) == "Z")
            i += 1
        elif lit is not None:
            if lit.kind == "N" or not lit.text:
                raise Refused(f"{stmt} constant {t} (only non-empty C'...' and X'...')")
            item = lit
            i += 1
        else:
            f, i = _field(tokens, i, syms, "CH", False)
            explicit = ""
            if i < len(tokens) and tokens[i].upper() in FORMATS:  # p,m,f: a conversion unless CH / BI
                explicit, i = tokens[i].upper(), i + 1
            if i < len(tokens) and tokens[i].upper().startswith("EDIT="):
                item = _edit(stmt, f, explicit, tokens[i])
                i += 1
            elif explicit not in ("", "CH", "BI"):
                raise Refused(f"{stmt} a {explicit} field (a format conversion)")
            else:
                # a symbol's format (ZD, PD) only types the symbol for a comparison or conversion: without one
                # the item is the bytes p,m (SC23-6878, "Using symbols for fields and constants")
                item = Field(f.pos, f.length, "CH")
        items.append(item)
        nxt += _out_len(item)
    if not items:
        raise Refused(f"{stmt} without fields")
    return tuple(items)


def _edit(stmt: str, f: Field, explicit: str, token: str) -> Edit:
    """`p,m,ZD,EDIT=(pattern)` (SC23-6878, "OUTREC control statement", p,m,f,edit): only a ZD field and a pattern of T
    (significant digit) places and at most one decimal point is modelled; I, S / SIGNS, other characters, Mn, EDxy,
    LENGTH and the other formats are refused by name."""
    fmt = explicit or f.fmt
    if fmt != "ZD":
        raise Refused(f"{stmt} EDIT of a {fmt or 'CH'} field (only ZD)")
    m = re.fullmatch(r"EDIT=\(([^()']*)\)", token, re.IGNORECASE)
    if (
        not m
        or not m.group(1).upper().replace(".", "").replace("T", "") == ""
        or not 1 <= m.group(1).upper().count("T") <= 18
    ):
        raise Refused(f"{stmt} {token} (only a pattern of T digit places and one decimal point)")
    pattern = m.group(1).upper()
    if pattern.count(".") > 1 or pattern.startswith(".") or pattern.endswith("."):
        raise Refused(f"{stmt} {token} (only a pattern of T digit places and one decimal point)")
    if not 1 <= f.length <= 18:
        raise Refused(f"{stmt} EDIT of a ZD field of {f.length} digits (1 to 18)")
    return Edit(f.pos, f.length, pattern)


def _sum(ops: dict[str, str], syms: dict[str, Field | Const]) -> tuple[Field, ...]:
    """SUM FIELDS=NONE or FIELDS=(p,m[,f],...) with an optional FORMAT=f: the summary fields, PD or ZD."""
    unknown = set(ops) - {"FIELDS", "FORMAT"}
    fields = ops.get("FIELDS", "")
    if unknown or not fields:
        raise Refused(f"SUM operands {', '.join(sorted(unknown)) or 'without FIELDS'}")
    if fields.upper() == "NONE":
        if "FORMAT" in ops:
            raise Refused("SUM FIELDS=NONE with FORMAT")
        return ()
    if not (fields.startswith("(") and fields.endswith(")")):
        raise Refused(f"SUM FIELDS={fields}")
    default = ops.get("FORMAT", "").upper()
    tokens = [t.strip() for t in _split_top(fields[1:-1])]
    out: list[Field] = []
    i = 0
    while i < len(tokens):
        f, i = _field(tokens, i, syms, default, False)
        if i < len(tokens) and tokens[i].upper() in (*FORMATS, "FI", "FS", "BI"):
            f, i = Field(f.pos, f.length, tokens[i].upper()), i + 1
        if f.fmt not in ("PD", "ZD"):
            raise Refused(f"SUM FIELDS a {f.fmt or '(no format)'} field (only PD and ZD: the sign and overflow text "
                          "of the others is not modelled)")  # fmt: skip
        if (f.length * 2 - 1 if f.fmt == "PD" else f.length) > 18:
            raise Refused(f"SUM FIELDS a {f.fmt} field of {f.length} bytes (at most 18 digits)")
        out.append(f)
    return tuple(out)


def _toolin_statements(toolin: str) -> tuple[list[str], bool]:
    """ICETOOL's operator statements, continuations ("-") joined; True when the last one is left open."""
    statements: list[str] = []
    more = False
    for line in toolin.splitlines():
        text = line[:72].strip()
        if not text or (text.startswith("*") and not more):
            continue
        part = text[:-1].strip() if text.endswith("-") else text
        if more:
            statements[-1] += " " + part
        else:
            statements.append(part)
        more = text.endswith("-")
    return statements, more


REPORT_OPERATORS = ("COUNT", "SELECT", "OCCUR", "STATS")
LIST_LRECL = 121  # a LIST data set: RECFM=FBA, LRECL=121 (SC23-6878, DISPLAY, "LIST(listdd)")
LIST_LINES = 58  # lines per page (LINES, the default)


@dataclass(frozen=True)
class ToolOp:
    """One ICETOOL operator of a report step: `to` is SELECT's TO or OCCUR's LIST ddname, `on` its ON fields, `rule`
    COUNT's criterion (EMPTY / NOTEMPTY) or SELECT's (ALLDUPS / NODUPS)."""

    verb: str
    to: str = ""
    on: tuple[Field, ...] = ()
    rule: str = ""


def is_icetool_report(toolin: str) -> bool:
    """Whether any operator of the TOOLIN is one `parse_icetool_report` reads (else it is `parse_icetool`'s)."""
    return any(x.split()[0].upper() in REPORT_OPERATORS for x in _toolin_statements(toolin)[0])


def parse_icetool_report(toolin: str) -> tuple[tuple[ToolOp, ...], str]:
    """#12139: ICETOOL's COUNT / SELECT / OCCUR / STATS operators over one input DD, as (operators, indd). The forms
    read are COUNT FROM EMPTY|NOTEMPTY, SELECT FROM TO ON ALLDUPS|NODUPS, OCCUR FROM LIST ON and STATS FROM ON
    (register X98); every other operator, operand or field format is refused by name."""
    statements, more = _toolin_statements(toolin)
    if more:
        raise Refused("an ICETOOL statement left continued")
    ops: list[ToolOp] = []
    sources: set[str] = set()
    for statement in statements:
        words = statement.upper().split()
        verb = words[0]
        if verb not in REPORT_OPERATORS:
            raise Refused(f"the ICETOOL operator {verb} beside {' / '.join(REPORT_OPERATORS)}")
        named: dict[str, str] = {}
        flags: list[str] = []
        on: list[Field] = []
        for word in words[1:]:
            name, opened, value = word.partition("(")
            if not opened:
                flags.append(word)
            elif not value.endswith(")"):
                raise Refused(f"the ICETOOL operand {word}")
            elif name == "ON":
                on.append(_on_field(verb, value[:-1]))
            elif name in named:
                raise Refused(f"ICETOOL {verb} with {name} twice")
            else:
                named[name] = value[:-1]
        wanted = {"SELECT": {"FROM", "TO"}, "OCCUR": {"FROM", "LIST"}}.get(verb, {"FROM"})
        rules = {"COUNT": ("EMPTY", "NOTEMPTY"), "SELECT": ("ALLDUPS", "NODUPS")}.get(verb, ())
        if (
            set(named) != wanted
            or not all(named.values())
            or len(flags) != bool(rules)
            or (flags and flags[0] not in rules)
            or bool(on) == (verb == "COUNT")
            or len(on) > 10
        ):
            raise Refused(f"ICETOOL {' '.join(words)} (an operand outside the modelled form)")
        sources.add(named["FROM"])
        to = next((v for k, v in named.items() if k != "FROM"), "")  # TO or LIST, per `wanted`
        ops.append(ToolOp(verb, to, tuple(on), flags[0] if flags else ""))
    if len(sources) != 1:
        raise Refused(f"ICETOOL operators over {len(sources)} input DDs (one)")
    indd = sources.pop()
    outputs = [o.to for o in ops if o.to]
    if len(set(outputs)) != len(outputs) or indd in outputs:
        raise Refused("ICETOOL operators that write one DD twice, or write their input")
    return tuple(ops), indd


def _on_field(verb: str, value: str) -> Field:
    """An ON(p,m,f) field: CH for SELECT and OCCUR, ZD or PD for STATS."""
    parts = value.split(",")
    formats = ("ZD", "PD") if verb == "STATS" else ("CH",)
    if len(parts) != 3 or not (parts[0].isdecimal() and parts[1].isdecimal()) or parts[2] not in formats:
        raise Refused(f"ICETOOL {verb} ON({value}) (only p,m,{' or '.join(formats)})")
    return Field(int(parts[0]), int(parts[1]), parts[2])


def icetool_report_program(ops: tuple[ToolOp, ...], reclen: int, indd: str, program_id: str = "DFSORTST") -> str:
    """The report step as one COBOL program, its operators in order over `reclen`-byte fixed records. STOP mode (the
    default) ends the run at a COUNT that sets RC=12. STATS writes only TOOLMSG messages, which are not produced."""
    outputs = [(n, o) for n, o in enumerate(ops, 1) if o.to]
    selects = [f"SELECT I-FILE ASSIGN TO '{indd}'."]  # quoted: a DD name may be a reserved word (IN)
    selects += [f"SELECT O{n}-FILE ASSIGN TO '{o.to}'." for n, o in outputs]
    selects.append("SELECT S-FILE ASSIGN TO SORTWK01.")
    files = ["FD  I-FILE.", f"01  I-REC PIC X({reclen})."]
    for n, o in outputs:
        size = LIST_LRECL if o.verb == "OCCUR" else reclen
        files += [f"FD  O{n}-FILE.", f"01  O{n}-REC PIC X({size})."]
    files += ["SD  S-FILE.", f"01  S-REC PIC X({reclen})."]
    data = ["01  W-EOF PIC X.", f"01  W-REC PIC X({reclen}).", f"01  W-HELD PIC X({reclen}).",
            "01  W-N PIC 9(15).", "01  W-COUNT PIC 9(15).", "01  W-LINES PIC 9(3).",
            f"01  W-LINE PIC X({LIST_LRECL})."]  # fmt: skip
    main = ["MAIN-PARA."]
    for n, _ in outputs:  # the job allocates every output, whether or not its operator runs
        main += [f"    OPEN OUTPUT O{n}-FILE", f"    CLOSE O{n}-FILE"]
    paras: list[str] = []
    key = 0
    for n, o in enumerate(ops, 1):
        if o.verb == "STATS":
            for f in o.on:
                _pic(f)  # the field's length is one the format takes
                if f.pos < 1 or f.pos + f.length - 1 > reclen:
                    raise Refused(f"a field at {f.pos} of {f.length} bytes, outside the {reclen}-byte record")
            continue
        main.append(f"    PERFORM OP-{n}")
        if o.verb == "COUNT":
            met = "=" if o.rule == "EMPTY" else ">"
            main += [f"    IF W-COUNT {met} 0", "        MOVE 12 TO RETURN-CODE", "        GOBACK", "    END-IF"]
            paras += [f"OP-{n}.", "    MOVE 0 TO W-COUNT", "    OPEN INPUT I-FILE", "    MOVE 'N' TO W-EOF",
                      "    PERFORM UNTIL W-EOF = 'Y'", "        READ I-FILE", "            AT END MOVE 'Y' TO W-EOF",
                      "            NOT AT END ADD 1 TO W-COUNT", "        END-READ", "    END-PERFORM",
                      "    CLOSE I-FILE."]  # fmt: skip
            continue
        keys = []
        for f in o.on:
            key += 1
            files += _overlay(f"K{key}", f, reclen, None)
            keys.append(f"ON ASCENDING KEY K{key}")
        same = " AND ".join(f"W-REC({f.pos}:{f.length}) = W-HELD({f.pos}:{f.length})" for f in o.on)
        dups = o.rule == "ALLDUPS"
        lone: list[str] = []  # what the end of a group writes
        grow: list[str] = []  # what a further record of a group writes
        head: list[str] = []
        if o.verb == "OCCUR":
            lone = [f"    IF W-N > 0 PERFORM LINE-{n} END-IF"]
            widths = [max(f.length, 20) for f in o.on]  # a CH column; the value count's is 15
            if 1 + sum(w + 3 for w in widths) + 15 > LIST_LRECL:
                raise Refused(f"an OCCUR line over {LIST_LRECL} bytes (WIDTH / LONGLINE are not modelled)")
            line = ["    MOVE SPACES TO W-LINE"]
            titles = ["    MOVE SPACES TO W-LINE", "    MOVE '1' TO W-LINE(1:1)"]
            at = 2
            for f, w in zip(o.on, widths, strict=True):
                title = f"({f.pos},{f.length},{f.fmt})"
                titles.append(f"    MOVE '{title}' TO W-LINE({at}:{len(title)})")
                line.append(f"    MOVE W-HELD({f.pos}:{f.length}) TO W-LINE({at}:{f.length})")
                at += w + 3
            titles += [f"    MOVE 'VALUE COUNT' TO W-LINE({at}:11)", f"    WRITE O{n}-REC FROM W-LINE",
                       "    MOVE 1 TO W-LINES"]  # fmt: skip
            head = [f"LINE-{n}.", f"    IF W-LINES = 0 OR W-LINES = {LIST_LINES}", f"        PERFORM HEAD-{n}",
                    "    END-IF", *line, f"    MOVE W-N TO W-LINE({at}:15)", f"    WRITE O{n}-REC FROM W-LINE",
                    "    ADD 1 TO W-LINES.", f"HEAD-{n}.", *titles]  # fmt: skip
            head[-1] += "."
        elif dups:
            grow = [f"        IF W-N = 2 WRITE O{n}-REC FROM W-HELD END-IF", f"        WRITE O{n}-REC FROM W-REC"]
        else:
            lone = [f"    IF W-N = 1 WRITE O{n}-REC FROM W-HELD END-IF"]
        paras += [f"OP-{n}.", f"    SORT S-FILE {keys[0]}", *[f"        {k}" for k in keys[1:]],
                  "        WITH DUPLICATES IN ORDER", "        USING I-FILE", f"        OUTPUT PROCEDURE OUT-{n}.",
                  f"OUT-{n}.", f"    OPEN OUTPUT O{n}-FILE", "    MOVE 'N' TO W-EOF", "    MOVE 0 TO W-N",
                  "    MOVE 0 TO W-LINES", "    PERFORM UNTIL W-EOF = 'Y'", "        RETURN S-FILE INTO W-REC",
                  "            AT END MOVE 'Y' TO W-EOF", f"            NOT AT END PERFORM REC-{n}",
                  "        END-RETURN", "    END-PERFORM", *lone, f"    CLOSE O{n}-FILE.",
                  f"REC-{n}.", f"    IF W-N > 0 AND {same}", "        ADD 1 TO W-N", *grow, "    ELSE",
                  *[f"    {x}" for x in lone], "        MOVE W-REC TO W-HELD", "        MOVE 1 TO W-N",
                  "    END-IF.", *head]  # fmt: skip
    main.append("    GOBACK.")
    lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {program_id}.", "ENVIRONMENT DIVISION.",
             "CONFIGURATION SECTION.", "OBJECT-COMPUTER. GG", "    PROGRAM COLLATING SEQUENCE IS EB.",
             "SPECIAL-NAMES.", "    ALPHABET EB IS EBCDIC.",
             "INPUT-OUTPUT SECTION.", "FILE-CONTROL.", *[f"    {x}" for x in selects], "DATA DIVISION.",
             "FILE SECTION.", *files, "WORKING-STORAGE SECTION.", *data, "PROCEDURE DIVISION.", *main, *paras]  # fmt: skip
    return "\n".join(_fixed(x) for x in lines) + "\n"


def parse_icetool(toolin: str, decks: dict[str, str]) -> tuple[Control, str, str]:
    """ICETOOL's `COPY FROM(indd) TO(outdd) [USING(xxxx)]` (SC23-6878, "COPY operator"): the DFSORT copy it runs, as
    (control, indd, outdd). USING's statements are those of the DD `xxxxCNTL` (`decks`: that DD's in-stream text by name);
    only INCLUDE / OMIT are taken. One operator statement, one output: everything else is refused by name."""
    statements, more = _toolin_statements(toolin)
    if len(statements) != 1 or more:
        raise Refused(f"{len(statements)} ICETOOL operators (only one COPY)")
    verb, _, operands = statements[0].partition(" ")
    operand = re.compile(r"([A-Z]{1,8})\(([A-Z0-9@#$]{1,8})\)")  # bounded: keywords and DD names
    pairs = operand.findall(operands.upper())
    ops = dict(pairs)
    distinct = len(ops) == len(pairs)
    indd, outdd, using = (ops.pop(key, "") for key in ("FROM", "TO", "USING"))
    left = operand.sub("", operands.upper()).strip()
    if verb.upper() != "COPY":
        raise Refused(f"the ICETOOL operator {verb.upper()} (only COPY)")
    if left or ops or not (distinct and indd and outdd):
        raise Refused(f"ICETOOL COPY {operands.strip()} (only FROM(dd) TO(dd) USING(xxxx), one output)")
    cards = ""
    if using:
        cards = decks.get(f"{using}CNTL", "")
        if not cards.strip():
            raise Refused(f"ICETOOL USING({using}) without in-stream {using}CNTL statements")
    ctl = parse(" SORT FIELDS=COPY\n" + cards)
    if ctl.rebuilt or ctl.sum_fields is not None:
        raise Refused("ICETOOL USING statements other than INCLUDE / OMIT")
    return ctl, indd, outdd


def _out_len(item: Field | Const | Fill | Edit) -> int:
    if isinstance(item, Edit):
        return len(item.pattern)
    if isinstance(item, Field):
        return item.length
    if isinstance(item, Fill):
        return item.length
    return len(item.text) if item.kind == "C" else len(item.text) // 2


def _placed(
    stmt: str, operand: str, syms: dict[str, Field | Const], parsed: dict[str, int] | None = None
) -> list[tuple[int, Field | Const | Fill]]:
    """The items of an OVERLAY / BUILD list as (output position, item): `c:` places an item, else it follows the one
    before (the first at 1). A PARSE field `%nn` (`parsed`: its FIXLEN) stands for its length only, as a Fill."""
    tokens = _inner(operand, stmt)
    out: list[tuple[int, Field | Const | Fill]] = []
    nxt, i = 1, 0
    while i < len(tokens):
        t = tokens[i]
        at = re.match(r"\A([1-9]\d*):(.*)", t)
        if at:
            nxt, t = int(at.group(1)), at.group(2).strip()
            tokens[i] = t
        fill = re.fullmatch(r"([1-9]\d{0,4})?([XZ])", t.upper())
        sym = syms.get(t.upper())
        lit = sym if isinstance(sym, Const) else (None if t.isdigit() or sym else _const(t))
        item: Field | Const | Fill
        if parsed and t in parsed:
            item, i = Fill(parsed[t], False), i + 1
        elif fill:
            item, i = Fill(int(fill.group(1) or 1), fill.group(2) == "Z"), i + 1
        elif lit is not None:
            if lit.kind == "N" or not lit.text:
                raise Refused(f"{stmt} constant {t} (only non-empty C'...' and X'...')")
            item, i = lit, i + 1
        else:
            f, i = _field(tokens, i, syms, "CH", False)
            if i < len(tokens) and tokens[i].upper() in ("CH", "BI"):
                i += 1
            elif i < len(tokens) and (tokens[i].upper() in FORMATS or tokens[i].upper().startswith("EDIT=")):
                raise Refused(f"{stmt} {tokens[i]} (a conversion or edit)")
            item = Field(f.pos, f.length, "CH")
        out.append((nxt, item))
        nxt += _out_len(item)
    if not out:
        raise Refused(f"{stmt} without fields")
    return out


def _ifthen(
    value: str, syms: dict[str, Field | Const]
) -> tuple[Cmp | Logic, tuple[tuple[int, Field | Const | Fill], ...]]:
    """One INREC IFTHEN=(WHEN=(logexp),OVERLAY=(...)) clause."""
    parts = [p.partition("=") for p in _inner(value, "INREC IFTHEN")]
    if [p[0].upper() for p in parts] != ["WHEN", "OVERLAY"] or not parts[0][2].startswith("("):
        raise Refused(f"INREC operands IFTHEN={value} (only WHEN=(condition),OVERLAY=(items))")
    items = _placed("INREC IFTHEN OVERLAY", parts[1][2], syms)
    written: list[tuple[int, int]] = []
    for at, x in items:
        if isinstance(x, Field) and any(lo < x.pos + x.length and x.pos < hi for lo, hi in written):
            raise Refused(f"INREC IFTHEN OVERLAY a field at {x.pos} that an earlier item of the clause writes over")
        written.append((at, at + _out_len(x)))
    return _cond(parts[0][2], "", syms), tuple(items)


def outfil_stop(sysin: str, symnames: str, stated: dict[str, int]) -> str:
    """#12139: the words of the ICE222A that ends a copy step with OUTFIL before it reads a record, else "". IBM does not
    use a fixed OUTFIL DD's LRECL to pad or cut the records BUILD / OUTREC / OVERLAY make: a different one terminates
    the step (SC23-6879, ICE222A; SC23-6878, "OUTFIL control statements"). `stated`: the fixed LRECL per DD name. Only
    SORT FIELDS=COPY, one INREC BUILD (with or without PARSE, FIXLEN fields) and OUTFIL FNAMES= with one of those three
    are read; anything else is "" (nothing is claimed: `parse` then refuses the step by name)."""
    try:
        syms = parse_symnames(symnames)
        length = 0  # INREC's record
        outs: dict[str, tuple[str, str]] = {}
        copy = False
        for name, operands in _statements(sysin):
            pairs = [p.partition("=") for p in _split_top(operands)] if operands else []
            ops = {k.strip().upper(): v.strip() for k, _, v in pairs}
            if len(ops) != len(pairs):
                return ""
            if name == "SORT" and ops == {"FIELDS": "COPY"}:
                copy = True
            elif name == "INREC" and not length and set(ops) - {"PARSE"} in ({"BUILD"}, {"FIELDS"}):
                parsed: dict[str, int] = {}
                parse_texts = [v for k, v in ops.items() if k == "PARSE"]
                for entry in (e for text in parse_texts for e in _inner(text, "INREC PARSE")):
                    m = re.fullmatch(r"(%\d{1,4})=\(ENDBEFR=C'[^']+',FIXLEN=([1-9]\d{0,4})\)", entry)
                    if not m:
                        return ""
                    parsed[m.group(1)] = int(m.group(2))
                items = _placed("INREC BUILD", ops.get("BUILD") or ops["FIELDS"], syms, parsed)
                length = max(at + _out_len(x) - 1 for at, x in items)
            elif name == "OUTFIL" and len(ops) == 2 and "FNAMES" in ops:
                (verb,) = set(ops) - {"FNAMES"}
                dd = next(v.upper() for k, v in ops.items() if k == "FNAMES")
                if verb not in ("BUILD", "OUTREC", "OVERLAY") or dd in outs:
                    return ""
                outs[dd] = (verb, ops[verb])
            elif name == "END":
                break
            else:
                return ""
        if not (copy and length and outs):
            return ""
        found = []
        for dd, (verb, value) in outs.items():
            ends = [at + _out_len(x) - 1 for at, x in _placed(f"OUTFIL {verb}", value, syms)]
            found.append((dd, max(length, *ends) if verb == "OVERLAY" else max(ends)))
    except Refused:
        return ""
    for dd, size in found:
        if dd in stated and stated[dd] != size:
            return (
                f"ICE222A {size} byte fixed record length is not equal to {stated[dd]} byte LRECL for {dd} "
                "(SC23-6879; IBM ends the step, RC=16)"
            )
    return ""


def parse(sysin: str, symnames: str = "") -> Control:
    """The step's control statements as a model, or Refused naming what is not modelled."""
    syms = parse_symnames(symnames)
    verb: str | None = None
    keys: tuple[Key, ...] = ()
    cond: Cmp | Logic | None = None
    omit = False
    equals: bool | None = None
    outrec: tuple[Field | Const | Fill | Edit, ...] = ()
    sum_fields: tuple[Field, ...] | None = None
    inrec: tuple[Field | Const | Fill | Edit, ...] = ()
    ifthen: tuple[tuple[Cmp | Logic, tuple[tuple[int, Field | Const | Fill], ...]], ...] = ()
    statements = _statements(sysin)
    if any(name == "JOINKEYS" for name, _ in statements):
        return _parse_join(statements)
    for name, operands in statements:
        ops = {}
        for op in _split_top(operands):
            k, eq, v = op.partition("=")
            ops[k.strip().upper()] = v.strip() if eq else ""
        if name in ("SORT", "MERGE"):
            if verb is not None:
                raise Refused("a second SORT / MERGE statement")
            unknown = set(ops) - {"FIELDS", "FORMAT", "EQUALS", "NOEQUALS"}
            if unknown:
                raise Refused(f"{name} operands {', '.join(sorted(unknown))}")
            if "EQUALS" in ops or "NOEQUALS" in ops:
                equals = "EQUALS" in ops
            fields = ops.get("FIELDS", "")
            if fields.upper() == "COPY":
                verb = "COPY"
            elif fields.startswith("(") and fields.endswith(")"):
                verb = name
                keys = _keys(fields, ops.get("FORMAT", "").upper(), syms, name)
            else:
                raise Refused(f"{name} FIELDS={fields}")
        elif name in ("INCLUDE", "OMIT"):
            if cond is not None:
                raise Refused("a second INCLUDE / OMIT statement")
            unknown = set(ops) - {"COND", "FORMAT"}
            if unknown or not ops.get("COND", "").startswith("("):
                raise Refused(f"{name} operands {', '.join(sorted(unknown)) or ops.get('COND')}")
            cond, omit = _cond(ops["COND"], ops.get("FORMAT", "").upper(), syms), name == "OMIT"
        elif name in ("INREC", "OUTREC"):
            if (inrec or ifthen) if name == "INREC" else outrec:
                raise Refused(f"a second {name} statement")
            if name == "INREC" and set(ops) == {"IFTHEN"}:  # one or more clauses, in order
                ifthen = tuple(_ifthen(c.partition("=")[2].strip(), syms) for c in _split_top(operands))
                continue
            unknown = set(ops) - {"FIELDS", "BUILD"}
            if unknown or len({"FIELDS", "BUILD"} & set(ops)) != 1:
                raise Refused(f"{name} operands {', '.join(sorted(unknown)) or 'without FIELDS'}")
            built = _build(name, ops.get("FIELDS") or ops["BUILD"], syms)
            if name == "INREC":
                inrec = built
            else:
                outrec = built
        elif name == "SUM":
            if sum_fields is not None:
                raise Refused("a second SUM statement")
            sum_fields = _sum(ops, syms)
        elif name == "OPTION":
            unknown = set(ops) - {"EQUALS", "NOEQUALS"}
            if unknown:
                raise Refused(f"OPTION {', '.join(sorted(unknown))}")
            if ops:
                equals = "EQUALS" in ops
        elif name == "END":
            break
        else:
            raise Refused(f"the {name} statement")
    if verb is None:
        raise Refused("no SORT or MERGE statement")
    return Control(verb, keys, cond, omit, bool(equals), outrec, sum_fields, inrec, ifthen=ifthen)


def _positions(items: list[str], where: str) -> Field:
    """A `p,m` pair as a CH field."""
    if len(items) != 2 or not all(i.isdigit() and int(i) > 0 for i in items):
        raise Refused(f"{where} {','.join(items)} (positions p,m)")
    return Field(int(items[0]), int(items[1]), "CH")


def _inner(value: str, where: str) -> list[str]:
    if not (value.startswith("(") and value.endswith(")")):
        raise Refused(f"{where}={value}")
    return [t.strip() for t in _split_top(value[1:-1])]


def _parse_join(statements: list[tuple[str, str]]) -> Control:
    """The statements of a JOINKEYS step (the module docstring's model)."""
    keys: dict[str, tuple[str, tuple[Field, ...]]] = {}
    fields: list[tuple[int, Field]] = []
    outputs: list[tuple[str, Cmp | Logic | None]] = []
    copy = False
    for name, operands in statements:
        ops = {}
        for op in _split_top(operands):
            k, eq, v = op.partition("=")
            ops[k.strip().upper()] = v.strip() if eq else ""
        if name == "JOINKEYS":
            side = [k for k in ("F1", "F2") if k in ops]
            if len(side) != 1 or set(ops) != {side[0], "FIELDS"} or side[0] in keys:
                raise Refused(f"JOINKEYS {operands}")
            items = _inner(ops["FIELDS"], "JOINKEYS FIELDS")
            if len(items) % 3 or not items or any(o.upper() != "A" for o in items[2::3]):
                raise Refused(f"JOINKEYS FIELDS={ops['FIELDS']} (ascending p,m,A)")
            found = tuple(_positions(items[i : i + 2], "JOINKEYS FIELDS") for i in range(0, len(items), 3))
            keys[side[0]] = (ops[side[0]].upper(), found)
        elif name == "REFORMAT":
            if set(ops) != {"FIELDS"} or fields:
                raise Refused(f"REFORMAT {operands}")
            items, i, side_n = _inner(ops["FIELDS"], "REFORMAT FIELDS"), 0, 0
            while i < len(items):
                head, colon, rest = items[i].partition(":")
                if colon:
                    if head.upper() not in ("F1", "F2"):
                        raise Refused(f"REFORMAT {items[i]}")
                    side_n, items[i] = int(head[1]), rest
                if not side_n:
                    raise Refused("REFORMAT a field with no F1: or F2:")
                fields.append((side_n, _positions(items[i : i + 2], "REFORMAT FIELDS")))
                i += 2
        elif (
            name in ("SORT", "OPTION")
            and ops.get("FIELDS", "").upper() in ("COPY", "")
            and set(ops)
            <= {
                "FIELDS",
                "COPY",
            }
        ):
            copy = copy or "COPY" in ops or ops.get("FIELDS", "").upper() == "COPY"
        elif name == "OUTFIL":
            kind = set(ops) - {"FNAMES"}
            dd = next((v.upper() for k, v in ops.items() if k == "FNAMES"), "")
            if not re.fullmatch(r"[A-Z$#@][A-Z0-9$#@]{0,7}", dd) or kind not in ({"INCLUDE"}, {"SAVE"}):
                raise Refused(f"OUTFIL {operands} (FNAMES= one DD with INCLUDE= or SAVE)")
            include = next((v for k, v in ops.items() if k == "INCLUDE"), None)
            outputs.append((dd, None if include is None else _cond(include, "", {})))
        elif name == "END":
            break
        else:
            raise Refused(f"the {name} statement {operands}" if name in ("SORT", "OPTION") else f"the {name} statement")
    if set(keys) != {"F1", "F2"} or not fields or not outputs or not copy:
        raise Refused("JOINKEYS without its F1 and F2, a REFORMAT, SORT FIELDS=COPY and an OUTFIL")
    one, two = (keys[side] for side in ("F1", "F2"))
    if [k.length for k in one[1]] != [k.length for k in two[1]]:
        raise Refused("JOINKEYS keys of different lengths")
    if len({dd for dd, _ in outputs} | {one[0], two[0]}) != len(outputs) + 2:
        raise Refused("JOINKEYS / OUTFIL with a DD name used twice")
    join = Join((one[0], two[0]), (one[1], two[1]), tuple(fields), tuple(outputs))
    return Control("COPY", (), None, False, False, join=join)


def iebgener(sysin: str = "") -> Control:
    """An IEBGENER step (IBM z/OS DFSMSdfp Utilities, SC23-6864, "IEBGENER"; ICEGENER takes the same job) as the model of
    a plain record copy, SYSUT1 to SYSUT2. Its SYSIN is DUMMY or empty (a blank or comment line is ignored); a control
    statement (GENERATE, RECORD, MEMBER, EXITS, LABELS) reformats or edits the records and is refused by name."""
    for name, _ in _statements(sysin):
        raise Refused(f"the IEBGENER {name} statement")
    return Control("COPY", (), None, False, False)


# ----- lowering --------------------------------------------------------------------------------------------------


def _pic(f: Field) -> str:
    if f.fmt in ("CH", "BI"):
        return f"PIC X({f.length})"
    if f.fmt == "ZD":
        if f.length > 18:
            raise Refused(f"a ZD field of {f.length} digits (at most 18)")
        return f"PIC S9({f.length})"
    digits = 2 * f.length - 1
    if digits > 18:
        raise Refused(f"a PD field of {f.length} bytes ({digits} digits; at most 18)")
    return f"PIC S9({digits}) COMP-3"


def _overlay(name: str, f: Field, reclen: int, redefines: str | None) -> list[str]:
    """An 01 laying `f` at its position in a record of `reclen` bytes (a REDEFINES of `redefines`, or an SD record)."""
    if f.pos < 1 or f.pos + f.length - 1 > reclen:
        raise Refused(f"a field at {f.pos} of {f.length} bytes, outside the {reclen}-byte record")
    head = f"01  {name}-R" + (f" REDEFINES {redefines}" if redefines else "") + "."
    out = [head]
    if f.pos > 1:
        out.append(f"    05 FILLER PIC X({f.pos - 1}).")
    out.append(f"    05 {name} {_pic(f)}.")
    rest = reclen - (f.pos + f.length - 1)
    if rest and not redefines:  # every record of an SD is the record's length
        out.append(f"    05 FILLER PIC X({rest}).")
    return out


def _literal(c: Const, f: Field) -> str:
    if c.kind == "N":
        return c.text
    if c.kind == "C":
        text = c.text[: f.length].ljust(f.length)
        return "'" + text.replace("'", "''") + "'"
    return "X'" + c.text[: 2 * f.length].ljust(2 * f.length, "0") + "'"


def _formats(ctl: Control) -> set[str]:
    """The formats of every field the step compares: its keys and the operands of its INCLUDE / OMIT condition."""
    out = {k.field.fmt for k in ctl.keys}

    def walk(c: Cmp | Logic) -> None:
        if isinstance(c, Logic):
            walk(c.left)
            walk(c.right)
            return
        out.add(c.left.fmt)
        if isinstance(c.right, Field):
            out.add(c.right.fmt)

    for cond in (ctl.cond, *(c for c, _ in ctl.ifthen)):
        if cond is not None:
            walk(cond)
    return out


def _check_sum(ctl: Control, reclen: int) -> None:
    """What the SUM lowering needs and the model states: a SORT, CH / BI keys (equal bytes are equal keys), summary
    fields inside the record and apart from the keys and from each other. Without EQUALS see `_kept_spans`."""
    if ctl.verb != "SORT":
        raise Refused(f"SUM with {'FIELDS=COPY' if ctl.verb == 'COPY' else ctl.verb} (a SORT only)")
    if any(k.field.fmt not in ("CH", "BI") for k in ctl.keys):
        raise Refused("SUM on a ZD or PD key (whether keys of different sign bytes are equal is not modelled)")
    spans = [(k.field.pos, k.field.pos + k.field.length - 1, "a key") for k in ctl.keys]
    for f in ctl.sum_fields or ():
        if f.pos < 1 or f.pos + f.length - 1 > reclen:
            raise Refused(f"a field at {f.pos} of {f.length} bytes, outside the {reclen}-byte record")
        for lo, hi, what in spans:
            if f.pos <= hi and lo <= f.pos + f.length - 1:
                raise Refused(f"SUM FIELDS at {f.pos} of {f.length} bytes overlap {what}")
        spans.append((f.pos, f.pos + f.length - 1, "a summary field"))


def _kept_spans(ctl: Control, reclen: int) -> list[tuple[int, int]]:
    """The (position, length) runs of a record's bytes that reach the output and are neither a key nor a summary field:
    where the records of one group must agree for the output not to depend on which of them DFSORT keeps."""
    shown = set(range(1, reclen + 1))
    if ctl.outrec:
        shown = {p for x in ctl.outrec if isinstance(x, (Field, Edit)) for p in range(x.pos, x.pos + x.length)}
    for f in (*(k.field for k in ctl.keys), *(ctl.sum_fields or ())):
        shown -= set(range(f.pos, f.pos + f.length))
    out: list[tuple[int, int]] = []
    for p in sorted(shown):
        if out and sum(out[-1]) == p:
            out[-1] = (out[-1][0], out[-1][1] + 1)
        else:
            out.append((p, 1))
    return out


def _move_source(item: Const | Fill) -> str:
    """The COBOL source of a fill or constant item."""
    if isinstance(item, Fill):
        return "LOW-VALUES" if item.zero else "SPACES"
    return "'" + item.text.replace("'", "''") + "'" if item.kind == "C" else "X'" + item.text + "'"


def cobol_program(ctl: Control, reclen: int, inputs: list[str], output: str = "SORTOUT",
                  program_id: str = "DFSORTST", lrecl: int | None = None) -> str:  # fmt: skip
    """The step as a COBOL program: `inputs` are the input DD names (SORTIN's concatenation for a SORT or COPY; the
    SORTINnn files of a MERGE), each and the output fixed-length records of `reclen` bytes. `lrecl`: the output DD's
    fixed LRECL; under the built length it cuts each record on the right (register X96, ASSUMED)."""
    if ctl.join:
        raise Refused("JOINKEYS as one record stream (`join_program` lowers it)")
    if not inputs:
        raise Refused("a step without input")
    if ctl.verb == "MERGE" and not ctl.equals:
        raise Refused("MERGE without EQUALS (DFSORT leaves the order of equal keys open; COBOL's MERGE does not)")
    if (ctl.inrec or ctl.ifthen) and ctl.verb == "MERGE":
        raise Refused("INREC with MERGE (the merged records are not reformatted before the merge here)")
    reformats = bool(ctl.inrec or ctl.ifthen)
    slen = ctl.sorted_len(reclen)  # the record the sort works on
    sr = "W-IN" if reformats else "W-REC"  # ... and where the program holds it
    for _, clause in ctl.ifthen:
        for _, src_item in clause:
            if isinstance(src_item, Field) and (src_item.pos < 1 or src_item.pos + src_item.length - 1 > reclen):
                raise Refused(
                    f"INREC IFTHEN a field at {src_item.pos} of {src_item.length} bytes, outside the {reclen}-byte record"
                )
    for items, size, what in ((ctl.inrec, reclen, "INREC"), (ctl.outrec, slen, "OUTREC")):
        for it in items:
            if isinstance(it, (Field, Edit)) and (it.pos < 1 or it.pos + it.length - 1 > size):
                raise Refused(f"{what} a field at {it.pos} of {it.length} bytes, outside the {size}-byte record")
    if ctl.sum_fields is not None:
        _check_sum(ctl, slen)
    # The oracle's SORT rewrites a signed DISPLAY key's sign in the records it sorts (an unsigned '1' comes out
    # the overpunch 'A' under -fsign=EBCDIC); DFSORT orders by the value and never changes a byte. A numeric key
    # is therefore sorted as a copy carried ahead of the record, and only the record is written.
    carried = any(k.field.fmt in ("ZD", "PD") for k in ctl.keys)
    if carried and ctl.verb == "MERGE":
        raise Refused("MERGE on a ZD or PD key (the oracle rewrites the key's sign in the merged records)")
    # DFSORT orders CH fields by their EBCDIC bytes (SC23-6878, "FORMAT"); the oracle's data is ASCII. CH is compared
    # under an EBCDIC PROGRAM COLLATING SEQUENCE, so the port stops by name where IBM's order and the oracle's differ
    # (D1, #4035). BI is a byte-value compare the alphabet would wrongly reorder: a step with both is refused.
    formats = _formats(ctl)
    if "CH" in formats and "BI" in formats:
        raise Refused("CH and BI fields compared in one step (CH takes the EBCDIC collating sequence, BI does not)")
    ebcdic = "CH" in formats
    ins = [f"I{n}" for n in range(1, len(inputs) + 1)]
    selects = [f"SELECT {i}-FILE ASSIGN TO {dd}." for i, dd in zip(ins, inputs, strict=True)]
    selects += [f"SELECT O-FILE ASSIGN TO {output}.", "SELECT S-FILE ASSIGN TO SORTWK01."]
    built = ctl.built_len(reclen)
    cut = lrecl is not None and lrecl < built
    outlen = lrecl if cut else built
    files = [x for i in ins for x in (f"FD  {i}-FILE.", f"01  {i}-REC PIC X({reclen}).")]
    files += ["FD  O-FILE.", f"01  O-REC PIC X({outlen}).", "SD  S-FILE."]
    keys, carry = [], []
    if carried:
        files.append("01  S-REC.")
        for n, k in enumerate(ctl.keys, 1):
            _overlay(f"K{n}", k.field, slen, None)  # the field's bounds and picture
            files += [f"    05 K{n}-X PIC X({k.field.length}).", f"    05 K{n} REDEFINES K{n}-X {_pic(k.field)}."]
            carry.append(f"MOVE {sr}({k.field.pos}:{k.field.length}) TO K{n}-X")
        files.append(f"    05 S-DATA PIC X({slen}).")
    else:
        files.append(f"01  S-REC PIC X({slen}).")
        for n, k in enumerate(ctl.keys, 1):
            files += _overlay(f"K{n}", k.field, slen, None)
    keys = [f"ON {'DESCENDING' if k.descending else 'ASCENDING'} KEY K{n}" for n, k in enumerate(ctl.keys, 1)]
    data = ["01  W-EOF PIC X.", f"01  W-REC PIC X({reclen})."]
    names: dict[Field, str] = {}

    def operand(f: Field) -> str:
        if f not in names:
            names[f] = f"C{len(names) + 1}"
            data.extend(_overlay(names[f], f, reclen, "W-REC"))
        return names[f]

    def text(c: Cmp | Logic) -> str:
        if isinstance(c, Logic):
            return f"({text(c.left)} {c.op} {text(c.right)})"
        right = operand(c.right) if isinstance(c.right, Field) else _literal(c.right, c.left)
        return f"({operand(c.left)} {OPS[c.op]} {right})"

    keep = None
    if ctl.cond is not None:
        keep = text(ctl.cond)
        keep = f"NOT {keep}" if ctl.omit else keep
    whens = [text(c) for c, _ in ctl.ifthen]
    summing = ctl.sum_fields is not None
    if reformats:  # after the comparison overlays, which REDEFINES W-REC and must follow it
        data.append(f"01  W-IN PIC X({slen}).")
    if summing:  # the summary fields of the record read and of the group's first record, after the record's overlays
        for n, f in enumerate(ctl.sum_fields or (), 1):
            data.extend(_overlay(f"SUM{n}", f, slen, sr))
        data.append(f"01  W-ACC PIC X({slen}).")
        for n, f in enumerate(ctl.sum_fields or (), 1):
            data.extend(_overlay(f"ACC{n}", f, slen, "W-ACC"))
        data.append("01  W-HAVE PIC X.")
        data.append("01  W-MANY PIC X.")
        for n, f in enumerate(ctl.sum_fields or (), 1):
            if f.fmt == "ZD":
                data.extend([f"01  U{n}-N PIC 9({f.length}).", f"01  U{n}-X REDEFINES U{n}-N PIC X({f.length})."])
    if ctl.outrec:  # after the comparison overlays, which REDEFINES W-REC and must follow it
        data.append(f"01  W-OUT PIC X({built}).")
    build = ["PERFORM BUILD-OUT"] if ctl.outrec else []
    shown = "W-OUT" if ctl.outrec else sr
    build_in = ["PERFORM BUILD-IN"] if reformats else []
    proc = ["MAIN-PARA."]
    # a SUM without EQUALS sorts in order too: WRITE-ALL stops where the order would show (`_kept_spans`)
    dup = " WITH DUPLICATES IN ORDER" if ctl.equals or summing else ""
    using = f"        USING {' '.join(f'{i}-FILE' for i in ins)}"
    if ctl.verb == "COPY":
        proc += ["    OPEN OUTPUT O-FILE", "    PERFORM READ-ALL", "    CLOSE O-FILE", "    GOBACK."]
    elif ctl.verb == "SORT":
        proc += [f"    SORT S-FILE {keys[0]}", *[f"        {k}" for k in keys[1:]]]
        proc[-1] += dup
        proc.append(using if keep is None and not carried and not reformats else "        INPUT PROCEDURE READ-ALL")
        write_all = carried or bool(ctl.outrec) or summing or cut
        proc += ["        OUTPUT PROCEDURE WRITE-ALL" if write_all else "        GIVING O-FILE", "    GOBACK."]
    else:
        proc += [f"    MERGE S-FILE {keys[0]}", *[f"        {k}" for k in keys[1:]], using]
        proc += ["        GIVING O-FILE" if keep is None and not ctl.outrec else "        OUTPUT PROCEDURE WRITE-ALL",
                 "    GOBACK."]  # fmt: skip
    if summing:
        same = " AND ".join(f"{sr}({k.field.pos}:{k.field.length}) = W-ACC({k.field.pos}:{k.field.length})"
                            for k in ctl.keys)  # fmt: skip
        adds = [
            f"            ADD SUM{n} TO ACC{n} ON SIZE ERROR PERFORM SUM-OVERFLOW END-ADD"
            for n in range(1, len(ctl.sum_fields or ()) + 1)
        ]
        differ = [] if ctl.equals else [
            f"        IF {sr}({p}:{n}) NOT = W-ACC({p}:{n}) PERFORM SUM-UNDEFINED END-IF"
            for p, n in _kept_spans(ctl, slen)
        ]  # fmt: skip
        printable = []  # ZDPRINT: a positive ZD sum is written as unsigned digits (zone F); a lone record is untouched
        for n, f in enumerate(ctl.sum_fields or (), 1):
            if f.fmt == "ZD":
                printable += [f"    IF W-MANY = 'Y' AND ACC{n} NOT < 0", f"        MOVE ACC{n} TO U{n}-N",
                              f"        MOVE U{n}-X TO W-ACC({f.pos}:{f.length})", "    END-IF"]  # fmt: skip
        undefined = [] if not differ else [
            "SUM-UNDEFINED.",
            "    DISPLAY 'DFSORT SUM: record kept unpredictable (no EQUALS)' UPON SYSERR",
            "    MOVE 16 TO RETURN-CODE", "    STOP RUN."
        ]  # fmt: skip
        proc += ["WRITE-ALL.", "    OPEN OUTPUT O-FILE", "    MOVE 'N' TO W-EOF", "    MOVE 'N' TO W-HAVE",
                 "    PERFORM UNTIL W-EOF = 'Y'", f"        RETURN S-FILE INTO {sr}", "            AT END MOVE 'Y' TO W-EOF",
                 "            NOT AT END PERFORM SUM-REC", "        END-RETURN", "    END-PERFORM",
                 "    IF W-HAVE = 'Y' PERFORM SUM-EMIT END-IF", "    CLOSE O-FILE.",
                 "SUM-REC.", f"    IF W-HAVE = 'Y' AND {same}", *differ, "        MOVE 'Y' TO W-MANY", *adds, "    ELSE",
                 "        IF W-HAVE = 'Y' PERFORM SUM-EMIT END-IF", f"        MOVE {sr} TO W-ACC",
                 "        MOVE 'Y' TO W-HAVE", "        MOVE 'N' TO W-MANY", "    END-IF.",
                 "SUM-EMIT.", *printable, *(["    PERFORM BUILD-OUT"] if ctl.outrec else []),
                 f"    WRITE O-REC FROM {'W-OUT' if ctl.outrec else 'W-ACC'}.",
                 "SUM-OVERFLOW.", "    DISPLAY 'DFSORT SUM: a sum does not fit its field' UPON SYSERR",
                 "    MOVE 16 TO RETURN-CODE", "    STOP RUN.", *undefined]  # fmt: skip
    elif carried or ctl.outrec or cut or (ctl.verb == "MERGE" and keep is not None):
        into = "" if carried else f" INTO {sr}"
        pre = [f"MOVE S-DATA TO {sr}"] if carried and ctl.outrec else []
        write = f"WRITE O-REC FROM {shown if ctl.outrec else 'S-DATA' if carried else sr}"
        body = [*pre, *build, write]
        if carried or keep is None:
            step = ["NOT AT END", *[f"    {x}" for x in body]]
        else:
            step = [f"NOT AT END IF {keep}", *[f"    {x}" for x in body], "END-IF"]
        proc += ["WRITE-ALL.", "    OPEN OUTPUT O-FILE", "    MOVE 'N' TO W-EOF", "    PERFORM UNTIL W-EOF = 'Y'",
                 f"        RETURN S-FILE{into}", "            AT END MOVE 'Y' TO W-EOF",
                 *[f"            {x}" for x in step], "        END-RETURN", "    END-PERFORM", "    CLOSE O-FILE."]  # fmt: skip
    if ctl.verb == "COPY" or (ctl.verb == "SORT" and (keep is not None or carried or reformats)):
        put: list[str]
        if ctl.verb == "COPY":
            put = [*build_in, *build, f"WRITE O-REC FROM {shown}"]
        elif carried:
            put = [*build_in, f"MOVE {sr} TO S-DATA", *carry, "RELEASE S-REC"]
        else:
            put = [*build_in, f"RELEASE S-REC FROM {sr}"]
        proc += ["READ-ALL."]
        for i in ins:
            proc += [f"    OPEN INPUT {i}-FILE", "    MOVE 'N' TO W-EOF", "    PERFORM UNTIL W-EOF = 'Y'",
                     f"        READ {i}-FILE INTO W-REC", "            AT END MOVE 'Y' TO W-EOF"]  # fmt: skip
            if keep:
                proc += [
                    f"            NOT AT END IF {keep}",
                    *[f"                {x}" for x in put],
                    "            END-IF",
                ]
            else:
                proc += ["            NOT AT END", *[f"                {x}" for x in put]]
            proc += ["        END-READ", "    END-PERFORM", f"    CLOSE {i}-FILE"]
        proc[-1] += "."
    if ctl.ifthen:  # the record as read, padded with blanks, then the items of the first clause it meets
        proc += ["BUILD-IN.", "    MOVE SPACES TO W-IN", f"    MOVE W-REC TO W-IN(1:{reclen})"]
        for when, (_, clause) in zip(whens, ctl.ifthen, strict=True):
            proc.append(f"    IF {when}")
            for at, part in clause:
                src = f"W-REC({part.pos}:{part.length})" if isinstance(part, Field) else _move_source(part)
                proc.append(f"        MOVE {src} TO W-IN({at}:{_out_len(part)})")
            proc.append("    ELSE")
        proc += ["        CONTINUE", *["    END-IF"] * len(whens)]
        proc[-1] += "."
    en = 0  # the edited fields' working-storage names
    for para, items, src, dst in (("BUILD-IN", ctl.inrec, "W-REC", "W-IN"),
                                  ("BUILD-OUT", ctl.outrec, "W-ACC" if summing else sr, "W-OUT")):  # fmt: skip
        if not items:
            continue
        proc += [f"{para}."]
        at = 1
        for item in items:
            n = _out_len(item)
            if isinstance(item, Edit):  # the ZD field's magnitude (an unsigned move), its digits laid into the pattern
                en += 1
                digits = item.pattern.count("T")
                data += [f"01  E{en}-X PIC X({item.length}).", f"01  E{en}-N REDEFINES E{en}-X PIC S9({item.length}).",
                         f"01  E{en}-U PIC 9({digits})."]  # fmt: skip
                proc += [f"    MOVE {src}({item.pos}:{item.length}) TO E{en}-X", f"    MOVE E{en}-N TO E{en}-U"]
                # one MOVE per run of pattern characters
                o = 0  # pattern characters placed so far
                d = 0
                for part in re.findall(r"T+|\.", item.pattern):
                    w = len(part)
                    if part == ".":
                        proc.append(f"    MOVE '.' TO {dst}({at + o}:1)")
                    else:
                        proc.append(f"    MOVE E{en}-U({d + 1}:{w}) TO {dst}({at + o}:{w})")
                        d += w
                    o += w
            elif isinstance(item, Field):
                proc.append(f"    MOVE {src}({item.pos}:{item.length}) TO {dst}({at}:{n})")
            else:
                proc.append(f"    MOVE {_move_source(item)} TO {dst}({at}:{n})")
            at += n
        proc[-1] += "."
    lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {program_id}.", "ENVIRONMENT DIVISION.",
             *(["CONFIGURATION SECTION.", "OBJECT-COMPUTER. GG", "    PROGRAM COLLATING SEQUENCE IS EB.",
                "SPECIAL-NAMES.", "    ALPHABET EB IS EBCDIC."] if ebcdic else []),
             "INPUT-OUTPUT SECTION.", "FILE-CONTROL.", *[f"    {s}" for s in selects], "DATA DIVISION.",
             "FILE SECTION.", *files, "WORKING-STORAGE SECTION.", *data, "PROCEDURE DIVISION.", *proc]  # fmt: skip
    return "\n".join(_fixed(x) for x in lines) + "\n"


F2_LIMIT = 50000  # the F2 records `join_program` holds; past it the run stops by name


def join_program(ctl: Control, reclens: tuple[int, int], program_id: str = "DFSORTST") -> str:
    """A JOINKEYS step as a COBOL program: F2 sorted into a table, F1 sorted and each of its records paired with the
    table's records of its key, each pair built (REFORMAT) and written to the OUTFIL datasets that take it."""
    join = ctl.join
    if join is None:
        raise Refused("a step without JOINKEYS")
    for n, (keys, size) in enumerate(zip(join.keys, reclens, strict=True), 1):
        for f in (*keys, *(f for s, f in join.fields if s == n)):
            if f.pos + f.length - 1 > size:
                raise Refused(f"a field at {f.pos} of {f.length} bytes, outside the {size}-byte F{n} record")
    length, klen = join.length, sum(k.length for k in join.keys[0])
    outs = [(f"O{n}", dd, cond) for n, (dd, cond) in enumerate(join.outputs, 1)]
    selects = [f"SELECT I{n}-FILE ASSIGN TO {dd}." for n, dd in enumerate(join.inputs, 1)]
    selects += [f"SELECT {o}-FILE ASSIGN TO {dd}." for o, dd, _ in outs]
    selects += [f"SELECT S{n}-FILE ASSIGN TO SORTWK0{n}." for n in (1, 2)]
    files = [x for n, size in enumerate(reclens, 1) for x in (f"FD  I{n}-FILE.", f"01  I{n}-REC PIC X({size}).")]
    files += [x for o, _, _ in outs for x in (f"FD  {o}-FILE.", f"01  {o}-REC PIC X({length}).")]
    for n, (keys, size) in enumerate(zip(join.keys, reclens, strict=True), 1):
        files += [f"SD  S{n}-FILE.", f"01  S{n}-REC PIC X({size})."]
        for k, f in enumerate(keys, 1):
            files += _overlay(f"K{n}-{k}", f, size, None)
    data = [
        "01  W-EOF PIC X.", "01  W-DONE PIC X.", "01  W-ANY PIC X.",
        "01  N2 PIC 9(7).", "01  P2 PIC 9(7).", "01  J2 PIC 9(7).",
        f"01  W-A PIC X({reclens[0]}).", f"01  W-B PIC X({reclens[1]}).",
        f"01  W-KEY1 PIC X({klen}).", f"01  W-KEY2 PIC X({klen}).",
        "01  W-TAB.", f"    05 T-REC PIC X({reclens[1]}) OCCURS {F2_LIMIT} TIMES.",
        f"01  W-J PIC X({length}).",  # last: the conditions' REDEFINES follow it
    ]  # fmt: skip
    names: dict[Field, str] = {}

    def operand(f: Field) -> str:
        if f not in names:
            names[f] = f"C{len(names) + 1}"
            data.extend(_overlay(names[f], f, length, "W-J"))
        return names[f]

    def text(c: Cmp | Logic) -> str:
        if isinstance(c, Logic):
            return f"({text(c.left)} {c.op} {text(c.right)})"
        if "BI" in (c.left.fmt, c.right.fmt if isinstance(c.right, Field) else ""):
            raise Refused("a BI field compared beside the CH join keys")
        right = operand(c.right) if isinstance(c.right, Field) else _literal(c.right, c.left)
        return f"({operand(c.left)} {OPS[c.op]} {right})"

    def key_of(n: int) -> list[str]:
        out, at = [], 1
        for f in join.keys[n - 1]:
            out.append(f"MOVE W-{'AB'[n - 1]}({f.pos}:{f.length}) TO W-KEY{n}({at}:{f.length})")
            at += f.length
        return out

    build, at = [], 1
    for side, f in join.fields:
        build.append(f"    MOVE W-{'AB'[side - 1]}({f.pos}:{f.length}) TO W-J({at}:{f.length})")
        at += f.length
    emit = ["EMIT-PAIR.", *build, "    MOVE 'N' TO W-ANY"]
    for o, _, cond in outs:
        if cond is not None:
            emit += [
                f"    IF {text(cond)}",
                f"        WRITE {o}-REC FROM W-J",
                "        MOVE 'Y' TO W-ANY",
                "    END-IF",
            ]
    for o, _, cond in outs:
        if cond is None:
            emit += ["    IF W-ANY = 'N'", f"        WRITE {o}-REC FROM W-J", "    END-IF"]
    emit[-1] += "."

    def sort(n: int, procedure: str) -> list[str]:
        keys = [f"    ON ASCENDING KEY K{n}-{k}" for k in range(1, len(join.keys[n - 1]) + 1)]
        return [f"    SORT S{n}-FILE", *[f"    {k}" for k in keys], f"        USING I{n}-FILE",
                f"        OUTPUT PROCEDURE {procedure}"]  # fmt: skip

    def drain(n: int, para: str) -> list[str]:
        return ["    MOVE 'N' TO W-EOF", "    PERFORM UNTIL W-EOF = 'Y'", f"        RETURN S{n}-FILE INTO W-{'AB'[n - 1]}",
                "            AT END MOVE 'Y' TO W-EOF", f"            NOT AT END PERFORM {para}", "        END-RETURN",
                "    END-PERFORM."]  # fmt: skip

    load_b = ["MOVE T-REC({i}) TO W-B", *key_of(2)]
    proc = [
        "MAIN-PARA.", "    MOVE 0 TO N2", *sort(2, "LOAD-F2"),
        *[f"    OPEN OUTPUT {o}-FILE" for o, _, _ in outs], "    MOVE 1 TO P2", *sort(1, "JOIN-F1"),
        *[f"    CLOSE {o}-FILE" for o, _, _ in outs], "    GOBACK.",
        "LOAD-F2.", *drain(2, "KEEP-F2"),
        "KEEP-F2.", f"    IF N2 = {F2_LIMIT}", "        DISPLAY 'DFSORT JOINKEYS: F2 is over the model''s table'",
        "            UPON SYSERR", "        MOVE 16 TO RETURN-CODE", "        STOP RUN", "    END-IF",
        "    ADD 1 TO N2", "    MOVE W-B TO T-REC(N2).",
        "JOIN-F1.", *drain(1, "JOIN-REC"),
        "JOIN-REC.", *[f"    {x}" for x in key_of(1)], "    MOVE 'N' TO W-DONE", "    PERFORM UNTIL W-DONE = 'Y'",
        "        IF P2 > N2", "            MOVE 'Y' TO W-DONE", "        ELSE",
        *[f"            {x.format(i='P2')}" for x in load_b],
        "            IF W-KEY2 < W-KEY1", "                ADD 1 TO P2", "            ELSE",
        "                MOVE 'Y' TO W-DONE", "            END-IF", "        END-IF", "    END-PERFORM",
        "    MOVE P2 TO J2", "    MOVE 'N' TO W-DONE", "    PERFORM UNTIL W-DONE = 'Y'",
        "        IF J2 > N2", "            MOVE 'Y' TO W-DONE", "        ELSE",
        *[f"            {x.format(i='J2')}" for x in load_b],
        "            IF W-KEY2 = W-KEY1", "                PERFORM EMIT-PAIR", "                ADD 1 TO J2",
        "            ELSE", "                MOVE 'Y' TO W-DONE", "            END-IF", "        END-IF",
        "    END-PERFORM.",
        *emit,
    ]  # fmt: skip
    lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {program_id}.", "ENVIRONMENT DIVISION.",
             "CONFIGURATION SECTION.", "OBJECT-COMPUTER. GG", "    PROGRAM COLLATING SEQUENCE IS EB.",
             "SPECIAL-NAMES.", "    ALPHABET EB IS EBCDIC.",
             "INPUT-OUTPUT SECTION.", "FILE-CONTROL.", *[f"    {s}" for s in selects], "DATA DIVISION.",
             "FILE SECTION.", *files, "WORKING-STORAGE SECTION.", *data, "PROCEDURE DIVISION.", *proc]  # fmt: skip
    return "\n".join(_fixed(x) for x in lines) + "\n"


def _fixed(line: str) -> str:
    """A line in fixed format: area A from column 8, cut at blanks to end by column 72 (a statement continues)."""
    out, line = [], "       " + line
    while len(line) > 72:
        cut = line.rfind(" ", 12, 72)
        if cut < 0 or line[:cut].count("'") % 2:
            raise Refused("a constant too long for one source line")
        out.append(line[:cut].rstrip())
        line = " " * 15 + line[cut:].lstrip()
    return "\n".join([*out, line])
