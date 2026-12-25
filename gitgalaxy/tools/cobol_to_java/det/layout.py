"""The DATA DIVISION as storage: every item's offset, length, category and initial bytes.

Parsed with tree-sitter's COBOL grammar from the expanded source (det.source), laid out by the IBM Enterprise COBOL
storage rules, and the initial image computed from the VALUE clauses the way GnuCOBOL (-std=ibm -fsign=EBCDIC, the
equivalence harness's oracle) initialises storage. tests/cobol_mainframe/test_det_layout.py checks the image of every
WORKING-STORAGE record against GnuCOBOL's own bytes."""

from __future__ import annotations

import contextvars
import re
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Literal

from gitgalaxy.tools.cobol_to_java.cobol_to_java_common import pic_runs, runs_count, runs_partition
from gitgalaxy.tools.cobol_to_java.det import hfp
from gitgalaxy.tools.cobol_to_java.det.expr import NumLit
from gitgalaxy.tools.cobol_to_java.det.source import (
    Line,
    _outside_literals,
    alphabet_keywords,
    as_fixed_rows,
    ascii_for_grammar,
    cobol_parser,
    comma_literals,
    decimal_comma,
    label_records,
    narrowed,
    refusal,
    unwrap,
)

POSITIVE = "{ABCDEFGHI"  # overpunched +0..+9 (-fsign=EBCDIC, ASCII data)
NEGATIVE = "}JKLMNOPQR"


class LayoutError(Exception):
    pass


@dataclass
class Item:
    level: int
    name: str
    section: str  # FILE | WORKING-STORAGE | LOCAL-STORAGE | LINKAGE
    fd: str | None = None
    pic: str | None = None
    usage: str = "DISPLAY"  # DISPLAY | BINARY | PACKED | COMP-5 | COMP-1 | COMP-2 | POINTER | INDEX | NATIONAL
    occurs: int = 1
    occurs_min: int | None = None
    depending: str | None = None
    keys: list = field(default_factory=list)  # OCCURS ... ASCENDING / DESCENDING KEY: [(ascending, name)] in order
    indexed_by: list = field(default_factory=list)  # OCCURS ... INDEXED BY: the index names
    redefines: str | None = None
    values: list = field(default_factory=list)  # literal values (88: several, ranges as (lo, hi))
    false_values: list = field(default_factory=list)  # 88 WHEN SET TO FALSE: [('lit', text)] or [('other', tail)]
    sign_leading: bool = False
    sign_separate: bool = False
    justified: bool = False
    blank_when_zero: bool = False
    decimal_comma: bool = False  # #4462: the program's DECIMAL-POINT IS COMMA (an edited PICTURE's `,` is its point)
    children: list = field(default_factory=list)
    conditions: list = field(default_factory=list)  # its 88s
    parent: Item | None = None
    line: int = 0
    src_file: str = ""  # #10815: the source file and its 1-based line that declare the item (`line` is the expanded
    src_line: int = 0  # program's line, one numbering over the program and its COPY members)
    storage_alias: str | None = None  # #4767: the storage name of a repeated 01 FILLER (nothing can name it)
    # computed
    offset: int = 0  # within its 01 record
    size: int = 0  # one occurrence
    record: Item | None = None  # its 01 / 77

    # ---- the PICTURE ------------------------------------------------------------------------------------------
    def picture(self) -> str:
        """The PICTURE with repetitions expanded: S9(3)V99 -> S999V99. Only an edited item's mask (the runtime's
        `Field.numericEdited` / `alphanumericEdited` input, as long as the item) needs it; everything else reads
        `runs()` (#7169: `PIC X(1073741824)` is one run, not a 1 GiB string)."""
        return "".join(sym * n for sym, n in self.runs())

    def runs(self) -> list[tuple[str, int]]:
        """The PICTURE as (symbol, count) runs: S9(3)V99 -> [(S, 1), (9, 3), (V, 1), (9, 2)] (#7169)."""
        return pic_runs((self.pic or "").upper())

    def symbols(self) -> set[str]:
        """The symbols the PICTURE uses: `set(picture())` without the expansion (#7169)."""
        return {sym for sym, _ in self.runs()}

    @property
    def category(self) -> str:
        if self.usage in ("COMP-1", "COMP-2"):
            return "FLOAT"
        if self.usage in ("POINTER", "INDEX"):
            return self.usage
        if self.pic is None:
            return "GROUP"
        p = self.symbols()
        if self.usage == "NATIONAL":  # #11114: PIC N, UTF-16BE (_item admits no other)
            return "NATIONAL"
        if p <= set("9SVP"):
            return "NUMERIC"
        if p <= set("A"):
            return "ALPHABETIC"
        if p <= set("XA9"):
            return "ALPHANUMERIC"
        if p & set("Z*+-CRDB.,$") or ("9" in p and p & set("B0/")):
            return "NUMERIC-EDITED" if not p & set("XA") else "ALPHANUMERIC-EDITED"
        return "ALPHANUMERIC-EDITED"

    @property
    def digits(self) -> int:
        """The digits the item stores: a numeric item's 9s (a P is a scaling position, never stored -- #4669 /
        #4670: PIC SVPP99 COMP-3 is two digits in two bytes), a numeric-edited item's 9s and Ps."""
        if self.category == "NUMERIC":
            return runs_count(self.runs(), "9")
        return runs_count(self.runs(), "9P") if self.category == "NUMERIC-EDITED" else 0

    @property
    def p_scaled(self) -> bool:
        """A numeric PICTURE with P scaling positions (PIC 99PP, VPP99, PP99)."""
        return self.category == "NUMERIC" and "P" in self.symbols()

    @property
    def scale(self) -> int:
        runs = self.runs()  # #7169: positions counted from run lengths
        if self.category == "NUMERIC":
            body = [sym for sym, _ in runs if sym not in "SV"]
            if body[:1] == ["P"]:  # left P (VPP99, PP99): every position is a decimal one
                return runs_count(runs, "9P")
            if "P" in body:  # right P (99PP, 99PPV): the value is the stored digits times 10 ** (number of Ps)
                return -runs_count(runs, "P")
            return sum(n for _, n in runs_partition(runs, "V")[2])
        if self.category == "NUMERIC-EDITED":
            point = "," if self.decimal_comma else "."
            sep = point if point in self.symbols() else "V"
            _, between, after = runs_partition(runs, sep)
            return runs_count(after, "9Z*") if between is not None else 0
        return 0

    @property
    def signed(self) -> bool:
        return self.category == "NUMERIC" and "S" in self.symbols()

    def elementary_size(self) -> int:
        cat = self.category
        if cat == "FLOAT":
            return 4 if self.usage == "COMP-1" else 8
        if cat == "POINTER":
            return 8
        if cat == "INDEX":
            return 4
        if cat == "NATIONAL":
            return 2
        if cat == "NUMERIC":
            d = self.digits
            if self.usage == "PACKED":
                return d // 2 + 1
            if self.usage in ("BINARY", "COMP-5"):
                return 2 if d <= 4 else 4 if d <= 9 else 8
            return d + (1 if self.sign_separate and self.signed else 0)
        # edited / alphanumeric: every position except V counts; CR / DB are two
        return sum(n for sym, n in self.runs() if sym != "V")

    @property
    def stride(self) -> int:
        return self.size

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


# ---- parsing -----------------------------------------------------------------------------------------------------
def _parser():
    return cobol_parser()


def _txt(node, src: bytes) -> str:
    start = _literal_start(node, src) if "string" in node.type else node.start_byte
    return unwrap(src[start : node.end_byte].decode("latin-1"))  # (#4412: a re-wrapped literal joined)


_CONT_LEAD = re.compile(rb" {6}-\s*")


def _literal_start(node, src: bytes) -> int:
    """#4412: a literal continued over re-wrapped rows (det.source.as_fixed_rows) is, to the grammar, only its last
    row's piece; it starts at the quote still open at the end of the first row."""
    start = node.start_byte
    while True:
        row = src.rfind(b"\n", 0, start) + 1
        if not _CONT_LEAD.fullmatch(src[row:start]) or row == 0:
            return start
        prev = src.rfind(b"\n", 0, row - 1) + 1
        quote, at = None, -1
        for i, ch in enumerate(src[prev : row - 1].decode("latin-1")):
            if quote is None and ch in "'\"":
                quote, at = ch, i
            elif ch == quote:
                quote = None
        if quote is None:
            return start
        start = prev + at


_SECTIONS = {"file_section": "FILE", "working_storage_section": "WORKING-STORAGE",
             "local_storage_section": "LOCAL-STORAGE", "linkage_section": "LINKAGE"}  # fmt: skip
_USAGE = {"COMP": "BINARY", "COMP_4": "BINARY", "BINARY": "BINARY", "COMPUTATIONAL": "BINARY",
          "COMPUTATIONAL_4": "BINARY", "COMP_3": "PACKED", "COMPUTATIONAL_3": "PACKED", "PACKED_DECIMAL": "PACKED",
          "COMP_5": "COMP-5", "COMPUTATIONAL_5": "COMP-5", "COMP_1": "COMP-1", "COMPUTATIONAL_1": "COMP-1",
          "COMP_2": "COMP-2", "COMPUTATIONAL_2": "COMP-2", "POINTER": "POINTER", "INDEX": "INDEX",
          "DISPLAY": "DISPLAY", "NATIONAL": "NATIONAL"}  # fmt: skip


# #4462: USAGE PROCEDURE-POINTER / FUNCTION-POINTER (DBB MortgageApplication epscsmrd), which the grammar does not read
_CODE_POINTER = re.compile(r"(?<![\w-])(?:PROCEDURE|FUNCTION)-POINTER(?![\w-])", re.I)


def _code_pointers(text: str) -> str:
    """`text` with each PROCEDURE-POINTER / FUNCTION-POINTER usage (outside a literal) handed to the grammar as
    POINTER, padded to its length. Laid out as every pointer is (elementary_size: GnuCOBOL's 8 bytes on x86-64, which
    the port's storage follows; IBM's is 8 for a procedure pointer, 4 for a function pointer -- oracle_assumptions
    C9). What a program sets into one (SET ... TO ENTRY) and calls through it stays unmodelled, a hole by name."""
    bare = _outside_literals(text)
    for m in _CODE_POINTER.finditer(bare):
        text = text[: m.start()] + "POINTER".ljust(m.end() - m.start()) + text[m.end() :]
    return text


def _data_only(lines: list[Line]) -> list[Line]:
    """The lines the record parser needs, others blanked (kept, so each item keeps its line): the IDENTIFICATION
    DIVISION's paragraphs after PROGRAM-ID (REMARKS, DATE-COMPILED ... -- obsolete, free text), EXEC SQL blocks
    left in the DATA DIVISION (DECLARE CURSOR / TABLE: no storage; an INCLUDE was expanded as a COPY), and a
    section header with nothing under it (an empty LINKAGE SECTION). #4462: an OS/VS alphabet clause gets its
    ALPHABET keyword (source.alphabet_keywords) and LABEL RECORD ARE its optional word dropped (source.label_records);
    a PROCEDURE- / FUNCTION-POINTER is read as a POINTER (_code_pointers)."""
    out = [Line(_code_pointers(label_records(ln.text)), ln.file, ln.line) for ln in alphabet_keywords(lines)]
    in_id = False
    want_name = False  # PROGRAM-ID. with its name on a later line
    for ln in out:
        t = ln.text.strip().upper()
        if re.match(r"(IDENTIFICATION|ID)\s+DIVISION\b", t):
            in_id = True
            continue
        if re.match(r"(ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b", t):
            in_id = False
        if re.match(r"PROCEDURE\s+DIVISION\b", t):
            break
        if in_id and re.match(r"PROGRAM-ID\b", t):
            want_name = not re.sub(r"^PROGRAM-ID\.?", "", t).strip()
            continue
        if in_id and want_name and t:
            want_name = False
            continue
        if in_id:
            ln.text = ""
    k = 0
    while k < len(out):
        t = out[k].text.strip().upper()
        if re.match(r"PROCEDURE\s+DIVISION\b", t):
            break
        if re.match(r"EXEC\s+SQL\b", t):
            while k < len(out):
                done = re.search(r"\bEND-EXEC\b", out[k].text, re.I)
                out[k].text = ""
                k += 1
                if done:
                    break
            continue
        hdr = re.match(r"\A(\s*I-O-CONTROL\s*\.)\s+(?=(?:APPLY|RERUN|SAME|MULTIPLE)\b)", out[k].text, re.I)
        if hdr:  # #8412: `I-O-CONTROL. RERUN ...` on one row: blank the header, the clause is read past below
            out[k].text = " " * hdr.end(1) + out[k].text[hdr.end(1) :]
            t = out[k].text.strip().upper()
        if re.match(
            r"(APPLY\s+(WRITE-ONLY|CORE-INDEX|RECORD-OVERFLOW|REORG-CRITERIA)|RERUN|SAME\s+(RECORD\s+|SORT\s+|SORT-MERGE\s+)?AREA|MULTIPLE\s+FILE)\b",
            t,
        ):
            # #4486 (estate-crucible PAYMAIN): an I-O-CONTROL APPLY clause is an IBM buffering / access hint with no
            # storage of its own, which the grammar does not read. So are RERUN (checkpoint request; Batch Badlands
            # BDLDCKP, #8412), SAME [RECORD | SORT | SORT-MERGE] AREA (storage sharing between files) and MULTIPLE
            # FILE TAPE (tape positioning): IBM accepts them with no effect on a record's layout or on a run
            while k < len(out):
                ended = out[k].text.rstrip().endswith(".")
                out[k].text = ""
                k += 1
                if ended:
                    break
            continue
        if re.match(r"\A[A-Z0-9-]+\s+SECTION\s*\.$", t):
            nxt = next((x.text.strip().upper() for x in out[k + 1 :] if x.text.strip()), "")
            if re.match(r"\A([A-Z0-9-]+\s+SECTION|[A-Z]+\s+DIVISION)\b", nxt):
                out[k].text = ""
        k += 1
    return out


def variable_from(records: list[Item]) -> int | None:
    """Where the first OCCURS DEPENDING ON table of `records` starts, or None without one. An item ending there or
    before has a fixed offset; one past it may move with the table's length."""
    return min((x.offset for r in records for x in r.walk() if x.depending), default=None)


def parse(lines: list[Line]) -> list[Item]:
    """The 01 / 77 records of the DATA DIVISION, each a tree of Items."""
    # #4462: national / DBCS text, IDMS, several programs (each read on its own): refused by name
    why = refusal(lines)  # (a survey's what-if may switch one check off: source.survey_unmask)
    if why:
        raise LayoutError(why)
    comma = decimal_comma(lines)  # #4462: DECIMAL-POINT IS COMMA (a VALUE's `1000,00`, an edited PICTURE's `,`)
    lines = comma_literals(narrowed(lines))  # #4272: a wide character in a `*>` comment / a PROCEDURE DIVISION literal
    data = _data_only(lines)
    text, rows = as_fixed_rows(data)
    # the PROCEDURE DIVISION is not needed (and EXEC blocks there are not this grammar's): stop before it
    m = re.search(r"(?<!^ {7}\n)^ {7}\s*PROCEDURE\s+DIVISION\b", text, re.I | re.M)
    head = text[: m.start()] if m else text
    src = (head + "       PROCEDURE DIVISION.\n           GOBACK.\n").encode("latin-1")
    tree = _parser().parse(ascii_for_grammar(src))
    records: list[Item] = []
    errors = []

    def line_of(node) -> int:  # the expanded line (1-based) of a parser row
        r = node.start_point[0]
        return rows[r] + 1 if r < len(rows) else r + 1

    def visit(node, section: str | None, fd: str | None):
        if node.type == "ERROR":
            errors.append(line_of(node))
            return
        if node.type in _SECTIONS:
            section = _SECTIONS[node.type]
        if node.type == "file_description":
            entry = next((c for c in node.children if c.type == "file_description_entry"), None)
            fd = _txt(entry, src).split()[0].upper().rstrip(".") if entry else None
        if node.type == "data_description":
            if node.has_error:  # #4411: an ERROR / MISSING inside an entry: its clauses are not what was read
                errors.append(line_of(node))
                return
            records_append(node, section, fd)
            return
        for c in node.children:
            visit(c, section, fd)

    stack: list[Item] = []

    def records_append(node, section, fd):
        it = _item(node, src, section or "?", fd)
        it.line = line_of(node)
        r = node.start_point[0]
        if r < len(rows):  # #10815: where the item is written (a member's item: the member and its own line)
            it.src_file, it.src_line = data[rows[r]].file, data[rows[r]].line
        if it.level == 88:
            if stack:
                stack[-1].conditions.append(it)
                it.parent = stack[-1]
            return
        if it.level == 66:
            return  # RENAMES: not laid out (none in the corpora this runs on)
        if it.level in (1, 77):
            stack.clear()
            records.append(it)
            stack.append(it)
            return
        while stack and stack[-1].level >= it.level:
            stack.pop()
        if not stack:
            raise LayoutError(f"line {it.line}: level {it.level} {it.name} has no 01 above it")
        it.parent = stack[-1]
        stack[-1].children.append(it)
        stack.append(it)

    visit(tree.root_node, None, None)
    if errors:
        missing = _missing_period(lines, errors)
        if missing:
            raise LayoutError(missing)
        raise LayoutError(f"DATA DIVISION does not parse near expanded line(s) {errors[:5]}")
    for r in records:
        for it in r.walk():
            it.decimal_comma = comma
        _inherit_usage(r, None)
        layout(r)
    # an 01 REDEFINES another 01 of its section shares that record's storage
    by_name: dict[tuple[str, str], Item] = {}
    for r in records:
        if r.redefines and r.level == 1:
            target = by_name.get((r.section, r.redefines))
            if target is None:
                raise LayoutError(f"line {r.line}: 01 {r.name} REDEFINES {r.redefines}, no 01 of that name before it")
            r.record = target.record or target
        by_name[(r.section, r.name)] = r
    _national_shape(records)
    return records


_LEVEL_ENTRY = re.compile(r"^\s*(\d{1,2})\s+([A-Z0-9][A-Z0-9-]*)", re.I)


def _missing_period(lines: list[Line], errors: list[int]) -> str | None:
    """#4462: a parse error at a data entry that ends with no period before the next entry's level number (GenApp
    polloo2.cpy's `03 CA-CUSPOL-REQUEST` -- a source defect the engine reads past): refused by name, as a source
    defect, never laid out as some reading of it."""
    for e in errors:
        for k in range(max(e - 2, 0), min(e + 1, len(lines))):
            m = _LEVEL_ENTRY.match(lines[k].text)
            if not m or "." in _outside_literals(lines[k].text):
                continue
            nxt = next((ln for ln in lines[k + 1 :] if ln.text.strip()), None)
            if nxt is not None and _LEVEL_ENTRY.match(nxt.text):
                where = f"{Path(lines[k].file).name}:{lines[k].line}"
                return (f"source defect: data entry {m.group(1)} {m.group(2).upper()} ({where}) has no period "
                        "before the next level number")  # fmt: skip
    return None


def _item(node, src: bytes, section: str, fd: str | None) -> Item:
    level = name = None
    it = Item(level=0, name="", section=section, fd=fd)
    for c in node.children:
        t = c.type
        if t == "level_number":
            level = int(_txt(c, src))
        elif t == "entry_name":
            name = _txt(c, src).upper()
        elif t == "picture_clause":
            pic = next((g for g in c.children if g.type.startswith("picture")), c)
            it.pic = _txt(pic, src).upper().rstrip(".")
        elif t == "usage_clause":
            kinds = [g.type for g in c.children if g.type.upper() in _USAGE]
            if kinds:
                it.usage = _USAGE[kinds[0].upper()]
        elif t == "occurs_clause":
            ints = [int(_txt(g, src)) for g in c.children if g.type == "integer"]
            it.occurs = ints[-1] if ints else 1
            it.occurs_min = ints[0] if len(ints) > 1 else None
            dep = next((g for g in c.children if g.type == "qualified_word"), None)
            it.depending = _txt(dep, src).upper() if dep else None
            for spec in (g for g in c.children if g.type == "occurs_key_spec"):  # #4462: SEARCH / SEARCH ALL's
                for k in spec.children:
                    if k.type == "occurs_key":
                        asc = not any(w.type == "DESCENDING" for w in k.children)
                        it.keys += [(asc, _txt(w, src).upper()) for w in k.children if w.type == "qualified_word"]
                    elif k.type == "occurs_indexed":
                        it.indexed_by += [_txt(w, src).upper() for w in k.children if w.type == "WORD"]
        elif t == "redefines_clause":
            it.redefines = _txt(c.children[-1], src).upper()
        elif t == "value_clause":
            it.values = [_value(v, src) for v in c.children if v.type == "value_item"]
            # #7524: the grammar drops all but one literal of `WHEN SET TO FALSE [IS] lit`: read it from the text
            m = re.search(r"\bWHEN\s+SET\s+TO\s+FALSE\b(?:\s++IS\b)?\s*+(.*)$", _txt(node, src), re.I | re.S)
            if m:
                tail = m.group(1).strip().rstrip(".")
                one = re.fullmatch(r"(['\"])(.)\1", tail, re.S)
                it.false_values = [("lit", one.group(2))] if one else [("other", tail)]
        elif t == "sign_clause":
            words = {g.type for g in c.children}
            it.sign_leading = "LEADING" in words
            it.sign_separate = "SEPARATE" in words
        elif t == "justified_clause":
            it.justified = True
        elif t == "blank_clause":
            it.blank_when_zero = True
    it.level, it.name = level or 0, name or "FILLER"
    # #4272: defense in depth -- never lay out PIC N / G / U as 1-byte text. #11114: one PIC N USAGE NATIONAL is 2 bytes
    national = it.pic in ("N", "N(1)") and it.usage == "NATIONAL"
    if (it.symbols() & set("NGU") or it.usage == "NATIONAL") and not national:
        raise LayoutError(
            f"the PICTURE {it.pic} (a national / DBCS item) is not modelled (national / DBCS data, #4272): "
            "the translator reads one byte a character"
        )
    return it


def _national_shape(records: list[Item]) -> None:
    """#11114 (register X86): a national item is an elementary 01 / 77 of its own in working or local storage -- no
    VALUE, OCCURS, REDEFINES (either way) or 88 -- so no byte of it is reached under another name."""
    redefined = {(r.section, r.redefines) for r in records if r.redefines}
    for r in records:
        for it in r.walk():
            if it.category != "NATIONAL":
                continue
            why = (
                "in a group" if it is not r
                else f"in the {r.section} SECTION" if r.section not in ("WORKING-STORAGE", "LOCAL-STORAGE")
                else "with a VALUE" if r.values
                else "with OCCURS" if r.occurs > 1 or r.depending
                else "with REDEFINES" if r.redefines or (r.section, r.name) in redefined
                else "with a condition-name (88)" if r.conditions
                else None
            )  # fmt: skip
            if why:
                raise LayoutError(f"line {it.line}: the national item {it.name} {why} is not modelled (#11114)")


def _value(node, src: bytes):
    """A VALUE item: ('lit', text) | ('num', Decimal) | ('fig', SPACES|ZEROS|LOW|HIGH|QUOTES) | ('all', text) |
    ('hex', bytes) | ('range', lo, hi)."""
    parts = list(node.children)
    if any(c.type == "THRU" or c.type == "THROUGH" for c in parts):
        vals = [c for c in parts if c.type not in ("THRU", "THROUGH")]
        return ("range", _one(vals[0], src), _one(vals[-1], src))
    if parts and parts[0].type == "ALL":
        return ("all", _one(parts[1], src))
    return _one(parts[0], src) if parts else ("lit", _txt(node, src))


def _one(node, src: bytes):
    t, text = node.type, _txt(node, src)
    if text[:1] not in "'\"":
        text = text.rstrip(",;")  # `VALUES 0, 1`: the grammar hands the separator over with the value
    up = text.upper()
    if t == "x_string" or (t == "string" and re.match(r"X['\"]", text, re.I)):  # (#4462: a re-wrapped hex literal)
        return ("hex", bytes.fromhex(re.sub(r"^X['\"]|['\"]$", "", text, flags=re.I)))
    if t in ("string",):
        q = text[0]
        return ("lit", text[1:-1].replace(q * 2, q))
    if t == "number":
        try:
            return ("num", NumLit(text))
        except ArithmeticError as e:  # #4462: never an InvalidOperation out of the translator
            raise LayoutError(f"line {node.start_point[0] + 1}: VALUE {text} not modelled") from e
    if up.startswith(("SPACE",)):
        return ("fig", "SPACES")
    if up.startswith(("ZERO",)):
        return ("fig", "ZEROS")
    if up.startswith("LOW-VALUE"):
        return ("fig", "LOW")
    if up.startswith("HIGH-VALUE"):
        return ("fig", "HIGH")
    if up.startswith("QUOTE"):
        return ("fig", "QUOTES")
    if t == "string" or text[:1] in "'\"":
        return ("lit", text[1:-1])
    try:
        return ("num", Decimal(text))
    except ArithmeticError as e:  # #4411: an unquoted word is no literal (VALUE NULL ...): refused, never its text
        raise LayoutError(f"line {node.start_point[0] + 1}: VALUE {text} not modelled") from e


def _inherit_usage(it: Item, usage: str | None) -> None:
    if it.usage == "DISPLAY" and usage and usage != "DISPLAY":
        it.usage = usage
    for c in it.children:
        _inherit_usage(c, it.usage if it.pic is None else None)


def layout(rec: Item) -> None:
    """Offsets and sizes within the record, REDEFINES sharing their target's offset."""

    def size_of(it: Item, at: int) -> int:
        it.offset = at
        it.record = rec
        if it.pic is not None or it.usage in ("COMP-1", "COMP-2", "POINTER", "INDEX") or not it.children:
            it.size = it.elementary_size() if (it.pic or it.usage != "DISPLAY") else 0
            return it.size * it.occurs
        cur = at
        by_name: dict[str, Item] = {}
        for c in it.children:
            if c.redefines:
                target = by_name.get(c.redefines)
                if target is None:
                    raise LayoutError(f"line {c.line}: {c.name} REDEFINES {c.redefines}, not a sibling before it")
                size_of(c, target.offset)
            else:
                cur += size_of(c, cur)
            by_name[c.name] = c
        it.size = max([cur - at] + [c.offset - at + c.size * c.occurs for c in it.children])
        return it.size * it.occurs

    size_of(rec, 0)


# ---- the initial image -----------------------------------------------------------------------------------------
def image(rec: Item) -> bytes:
    if rec.level == 1 and rec.redefines and rec.record is not None and rec.record is not rec:
        return image(rec.record)[: rec.size * rec.occurs].ljust(rec.size * rec.occurs, b"\x00")
    return _image(rec)


def _image(rec: Item) -> bytes:
    """The record's bytes before the PROCEDURE DIVISION runs (GnuCOBOL's initialisation): VALUE clauses applied,
    the rest initialised by category (alphanumeric spaces, numeric zero), REDEFINES leaving their target's bytes."""
    # GnuCOBOL starts a record from zero bytes and initialises each item that is not a REDEFINES by its category:
    # a byte no such item covers (a REDEFINES longer than what it redefines) stays x'00'
    buf = bytearray(b"\x00" * (rec.size * rec.occurs))
    _fill(rec, buf, 0, False)
    return bytes(buf)


def _fill(it: Item, buf: bytearray, shift: int, under_redefines: bool) -> None:
    for k in range(it.occurs):
        base = it.offset + shift + k * it.size
        here_redef = under_redefines or bool(it.redefines)
        if it.children and it.pic is None:
            if it.values and not here_redef:
                _put_value(it, buf, base, it.values[0], group=True)
                continue
            for c in it.children:
                _fill(c, buf, shift + k * it.size, here_redef)
            continue
        if here_redef and it is not it.record:
            continue  # a REDEFINES leaves the bytes of what it redefines
        if it.values:
            _put_value(it, buf, base, it.values[0], group=False)
        else:
            _put_default(it, buf, base)


def _put_default(it: Item, buf: bytearray, at: int) -> None:
    cat = it.category
    n = it.size
    if cat == "NUMERIC-EDITED":
        buf[at : at + n] = b" " * n  # set at run time: MOVE ZERO through the runtime's editing (runtime_init)
    elif cat == "NUMERIC" and it.usage == "DISPLAY":
        # GnuCOBOL initialises a DISPLAY numeric item without VALUE to zero digits, the sign not overpunched (a
        # separate sign is '+')
        digits = b"0" * (n - (1 if it.sign_separate and it.signed else 0))
        if it.sign_separate and it.signed:
            digits = b"+" + digits if it.sign_leading else digits + b"+"
        buf[at : at + n] = digits
    elif cat == "NUMERIC":
        buf[at : at + n] = encode_number(it, Decimal(0))
    elif cat in ("FLOAT", "POINTER", "INDEX"):
        buf[at : at + n] = b"\x00" * n
    elif cat == "NATIONAL":  # #11114: national spaces, U+0020 in UTF-16BE
        buf[at : at + n] = b"\x00 "
    else:
        buf[at : at + n] = b" " * n


def _put_value(it: Item, buf: bytearray, at: int, v, group: bool) -> None:
    n = it.size
    kind = v[0]
    if not group and it.category == "FLOAT":  # #4271: the value's HFP bytes (det.hfp), ZERO all zero bytes
        if kind == "num":
            short = it.usage == "COMP-1"
            buf[at : at + n] = hfp.encode(hfp.for_item(Fraction(v[1]), short), short)
        elif kind == "fig" and v[1] == "ZEROS":
            buf[at : at + n] = bytes(n)
        else:
            raise LayoutError(f"line {it.line}: {it.name} {it.usage} VALUE {kind}: not a number")
        return
    if group or it.category not in ("NUMERIC",):
        if kind == "lit":
            data = v[1].encode("latin-1")
        elif kind == "hex":
            data = v[1]
        elif kind == "all":
            lit = v[1][1].encode("latin-1") if isinstance(v[1], tuple) else b" "
            data = (lit * (n // max(1, len(lit)) + 1))[:n]
        elif kind == "fig":
            data = {"SPACES": b" ", "ZEROS": b"0", "LOW": b"\x00", "HIGH": b"\xff", "QUOTES": b'"'}[v[1]] * n
        elif kind == "num":
            data = str(v[1]).encode("latin-1")
        else:
            data = b""
        data = data[:n]
        if it.justified and not group:
            buf[at : at + n] = data.rjust(n, b" ")
        else:
            buf[at : at + n] = data.ljust(n, b" ")
        return
    if kind == "fig" and v[1] == "ZEROS":
        # GnuCOBOL: VALUE ZERO (the figurative) is written as the default zero, the sign not overpunched -- while
        # VALUE 0 (a numeric literal) is a positive zero, overpunched (CBTRN03C's WS-PAGE-TOTAL vs COTRN02C's
        # WS-TRAN-AMT-N, both checked against GnuCOBOL's bytes)
        _put_default(it, buf, at)
    elif kind == "num":
        buf[at : at + n] = encode_number(it, v[1])
    elif kind == "fig":
        buf[at : at + n] = {"SPACES": b" ", "LOW": b"\x00", "HIGH": b"\xff", "QUOTES": b'"'}[v[1]] * n
    elif kind == "lit":
        buf[at : at + n] = v[1].encode("latin-1")[:n].ljust(n, b" ")
    elif kind == "hex":
        buf[at : at + n] = v[1][:n].ljust(n, b"\x00")


# #7646 (register C7): COMP-5 items laid out big-endian, as z/OS does, instead of the oracle's little-endian. Set by
# program.translate(zos_comp5=True) together with Cobol.swapZosComp5 in the generated entries; off by default.
COMP5_BIG = contextvars.ContextVar("comp5_big", default=False)


def comp5_order() -> Literal["little", "big"]:
    """The byte order the VALUE image and the translator hold a COMP-5 item in."""
    return "big" if COMP5_BIG.get() else "little"


def encode_number(it: Item, value: Decimal) -> bytes:
    """A numeric item's bytes for `value` (truncated to its PICTURE)."""
    digits, scale, signed = it.digits, it.scale, it.signed
    unscaled = int((value.copy_abs() * (Decimal(10) ** scale)).to_integral_value(rounding="ROUND_DOWN"))
    negative = signed and value < 0 and unscaled != 0
    s = str(unscaled)[-digits:].rjust(digits, "0") if digits else ""
    if it.usage == "PACKED":
        nib = s.rjust(it.size * 2 - 1, "0") + ("D" if negative else ("C" if signed else "F"))
        return bytes.fromhex(nib)
    if it.usage == "COMP-5":
        # #4501: COMP-5 is not limited by its PICTURE (IBM, USAGE clause: values up to the capacity of the native
        # binary representation, 2, 4 or 8 bytes, not the value its 9s imply), and the runtime holds it
        # little-endian, as GnuCOBOL does (register C7): S9(4) COMP-5 VALUE 32767 is x'FF7F', never the
        # PICTURE-truncated 2767 written big-endian (which the runtime read back as -12534)
        v = -unscaled if negative else unscaled
        bits = 8 * it.size
        v &= (1 << bits) - 1
        if signed and v >= 1 << (bits - 1):
            v -= 1 << bits
        return v.to_bytes(it.size, comp5_order(), signed=signed or v < 0)
    if it.usage == "BINARY":
        v = -int(s) if negative else int(s)
        return v.to_bytes(it.size, "big", signed=signed or v < 0)
    if not signed:
        return s.encode("latin-1")
    if it.sign_separate:
        sign = b"-" if negative else b"+"
        return sign + s.encode("latin-1") if it.sign_leading else s.encode("latin-1") + sign
    over = NEGATIVE if negative else POSITIVE
    if it.sign_leading:
        return (over[int(s[0])] + s[1:]).encode("latin-1")
    return (s[:-1] + over[int(s[-1])]).encode("latin-1")


def decode_number(it: Item, data: bytes) -> Decimal | None:
    """A zoned (overpunched or sign-separate), packed, or binary item's value from its bytes; None when they are not
    a valid number of the item (VALUE SPACES on a numeric item, low-values)."""
    scale = Decimal(10) ** it.scale
    if it.usage == "PACKED":
        h = data.hex().upper()
        digits, sign = h[:-1], h[-1:]
        if not digits.isdigit() or sign not in "CDF":
            return None
        v = Decimal(int(digits)) / scale
        return -v if sign == "D" else v
    if it.usage in ("BINARY", "COMP-5"):
        if not data:
            return None
        order = comp5_order() if it.usage == "COMP-5" else "big"
        return Decimal(int.from_bytes(data, order, signed=it.signed)) / scale
    if it.usage != "DISPLAY":
        return None
    s = data.decode("latin-1")
    if not s:
        return None
    if it.sign_separate:
        if len(s) < 2:
            return None
        sign_ch, digits_s = (s[0], s[1:]) if it.sign_leading else (s[-1], s[:-1])
        if sign_ch not in ("+", "-") or not digits_s.isdigit():
            return None
        v = Decimal(int(digits_s)) / scale
        return -v if sign_ch == "-" else v
    negative = False
    at = 0 if it.sign_leading else len(s) - 1
    ch = s[at]
    if it.signed and not ch.isdigit():
        if ch in POSITIVE:
            s = s[:at] + str(POSITIVE.index(ch)) + s[at + 1 :]
        elif ch in NEGATIVE:
            s = s[:at] + str(NEGATIVE.index(ch)) + s[at + 1 :]
            negative = True
        else:
            return None
    if not s.isdigit():
        return None
    v = Decimal(int(s)) / scale
    return -v if negative else v


def records(program: Path, dirs: list[Path]) -> list[Item]:
    from gitgalaxy.tools.cobol_to_java.det.source import program_lines

    return parse(program_lines(program, dirs))


def runtime_init(rec: Item) -> list[Item]:
    """The items the image cannot hold: numeric-edited items without a VALUE, which GnuCOBOL initialises as MOVE ZERO
    (edited). The generated storage applies that move when it is created."""
    out = []

    def walk(it: Item, redef: bool) -> None:
        redef = redef or bool(it.redefines)
        if it.children and it.pic is None:
            if not it.values:
                for c in it.children:
                    walk(c, redef)
            return
        if not redef and not it.values and it.category == "NUMERIC-EDITED":
            out.append(it)

    walk(rec, False)
    return out
