# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#5859: the HLASM + EXEC CICS front end, slice 1 (docs/language_status/hlasm_cics_design.md).

`lower_text` lowers a command-level CICS assembler program to a fixed-format COBOL program, which the det translator
(and, from slice 2, the GnuCOBOL oracle) then reads like any other: the BLL precedent (X56, `bll.lower_text`).

Storage (HLASM Language Reference SC26-4940, "DS / DC instructions"): each DSECT is laid out with the assembler's
boundary alignment (H 2, F 4, D 8) and every symbol keeps its offset and length attribute; a `0CLn` symbol is a group
over the fields it covers. DFHEISTG -> WORKING-STORAGE; the DSECT a `USING` binds to the register loaded from DFHEICAP
-> LINKAGE DFHCOMMAREA; the EIB fields are DFHEIBLK's. Registers are fullword binary cells (HL-Rn). Code addresses are
opaque return ids: BAS stores one, BCR dispatches on it.

The condition code (z/Architecture Principles of Operation SA22-7832, chapter 7) is resolved statically: a
conditional BC must follow its CC-setting instruction directly, and a logical compare (CLC, CLI) whose high / low
outcome the mask separates is refused (GnuCOBOL collates ASCII, z/OS EBCDIC); equal / not equal is exact.

Everything outside the subset is refused by name (`Refused`), so a program is translated whole or not at all.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gitgalaxy.core.hlasm_statements import ContinuationError, read_statements
from gitgalaxy.core.source_text import read_source

_EXT_BRANCH: dict[str, int] = {
    "BE": 8, "BZ": 8,
    "BNE": 7, "BNZ": 7,
    "BH": 2, "BP": 2,
    "BL": 4, "BM": 4,
    "BNH": 13, "BNP": 13,
    "BNL": 11, "BNM": 11,
    "BO": 1,
    "BNO": 14,
    "NOP": 0,
}  # fmt: skip
_EXT_BRANCH_REG: dict[str, int] = {"BR": 15, "NOPR": 0}
_COPY_EXTS = ("", ".mac", ".MAC", ".cpy", ".CPY", ".asm", ".ASM", ".hlasm", ".HLASM", ".inc", ".INC")

SUBSET = frozenset({
    "B", "BC", "BCR", "BAS", "BAL", "BALR", "BASR", "L", "LA", "LH", "LR", "LTR", "ST", "STH",
    "A", "AR", "AH", "S", "SR", "SH", "M", "MR", "MH", "D", "DR", "C", "CR", "CH",
    "N", "NR", "O", "OR", "X", "XR",
    "CLC", "CLI", "MVC", "MVI", "OC", "XC", "TM", "OI", "NI", "XI",
    "PACK", "UNPK", "ZAP", "AP", "SP", "CP", "MP", "DP", "CVB", "CVD",
    "ICM", "CLM", "TRT", "MVCL", "CLCL", "EX",
    "BCT", "BCTR", "BXH", "BXLE", "IC", "STCM", "TR",
    "SLL", "SRL", "SLA", "SRA", "SLDL", "SRDL", "SLDA", "SRDA",
    "STM", "LM", "DROP",
    *_EXT_BRANCH, *_EXT_BRANCH_REG,
})  # fmt: skip
_IGNORED = frozenset({"AMODE", "RMODE", "PRINT", "LTORG", "END", "EJECT", "SPACE", "TITLE"})
_RESERVED_REGS = {13}  # the save area, never a work register here
_ALIGN = {"H": 2, "F": 4, "D": 8}
_SIZE = {"H": 2, "F": 4, "D": 8}
_NON_BYTE = frozenset({"H", "F", "D", "P", "Z"})
_PIC = {"H": "S9(4) COMP-5", "F": "S9(9) COMP-5", "D": "S9(15) COMP-3"}
_ARITH_REL: dict[frozenset[int], str] = {
    frozenset({0}): "=", frozenset({1}): "<", frozenset({2}): ">",
    frozenset({0, 1}): "<=", frozenset({0, 2}): ">=", frozenset({1, 2}): "NOT =",
}  # fmt: skip
# DFHEIBLK (CICS Application Programming Reference, "EIB fields"): the ones the subset reads, with their HLASM type
_EIB = {
    "EIBTRNID": ("C", 4), "EIBTRMID": ("C", 4), "EIBCALEN": ("H", 2), "EIBRESP": ("F", 4), "EIBRESP2": ("F", 4),
    "EIBAID": ("C", 1), "EIBCPOSN": ("H", 2), "EIBDS": ("C", 8), "EIBRSRCE": ("C", 8), "EIBREQID": ("C", 8),
}  # fmt: skip
# DCOUNTER options CICS reads or writes as an unsigned doubleword: an XL8 operand there is a number, not bytes
_DOUBLEWORD_OPTIONS = {"VALUE", "MINIMUM", "MAXIMUM", "INCREMENT", "COMPAREMIN", "COMPAREMAX"}
_SYMBOL = re.compile(r"[A-Z][A-Z0-9_]{0,29}$", re.I)
_DYN = re.compile(r"\A([^()]*)\(([^(),]*)(?:,([^(),]*))?\)")  # d(b), d(,b), d(l,b), SYM(x)
_ASRA = "EXEC CICS ABEND ABCODE('ASRA') NODUMP END-EXEC"  # (a program check: the address names no storage of ours)
_BATCH_ABEND = "MOVE 16 TO RETURN-CODE GOBACK"  # batch program check (no CICS region)
_SPAN = 65536  # an address is region * _SPAN + offset: the region is a top-level storage unit (docs, "Address model")
# The scratch cells of the address model, each emitted only when a lowering uses it: name -> PICTURE
_CELLS = {
    "RG": "S9(9) COMP-5 VALUE 0", "OF": "S9(9) COMP-5 VALUE 0", "B": "X", "BUF": "X(4)", "OUT": "X(4)",
    "RG2": "S9(9) COMP-5 VALUE 0", "OF2": "S9(9) COMP-5 VALUE 0", "B2": "X VALUE LOW-VALUE",
    "PAD": "X VALUE LOW-VALUE", "I": "S9(9) COMP-5 VALUE 0", "L1": "S9(9) COMP-5 VALUE 0",
    "L2": "S9(9) COMP-5 VALUE 0", "K": "S9(9) COMP-5 VALUE 0", "CC": "9 VALUE 0",
    "T": "S9(18) COMP-5 VALUE 0", "U": "S9(18) COMP-5 VALUE 0", "X": "S9(18) COMP-5 VALUE 0",
    "Y": "S9(18) COMP-5 VALUE 0",
    "PT": "S9(31) COMP-3 VALUE 0", "PQ": "S9(31) COMP-3 VALUE 0", "PR": "S9(15) COMP-3 VALUE 0",
    "OV": "9 VALUE 0",
}  # fmt: skip
_DC_ITEM = re.compile(r"^(\d*)([CXHFDPZ])(?:L(\d+))?(?:'((?:[^']|'')*)')?$", re.I)
_PACKED_LIT = re.compile(r"^=P(?:L(\d+))?'([+-]?\d+)'$", re.I)


class Refused(ValueError):
    """The program uses something outside the slice-1 subset: named, never translated."""


@dataclass
class Stmt:
    line: int
    label: str
    op: str
    operands: str


@dataclass
class Region:
    """A storage unit a register-held address can name: its id (the address divided by _SPAN), COBOL name, length."""

    id: int
    cobol: str
    length: int
    writable: bool


@dataclass
class Item:
    """One storage symbol (or an unnamed FILLER) of a section: offset, length attribute, type, group members."""

    name: str
    section: str
    off: int
    length: int
    typ: str  # C X H F D, or G for a 0CLn group
    value: str | None = None
    children: list[Item] = field(default_factory=list)
    doubleword: bool = False


def _find_copy_member(name: str, dirs: list[Path]) -> Path | None:
    target = name.strip().strip("'\"")
    low = target.lower()
    for d in dirs:
        if not d.is_dir():
            continue
        for ext in _COPY_EXTS:
            cand = d / f"{target}{ext}"
            if cand.is_file():
                return cand
        for p in sorted(d.iterdir()):
            if p.is_file() and (p.name.lower() == low or p.stem.lower() == low):
                return p
    return None


def statements(text: str, copy_dirs: list[Path] | None = None, _depth: int = 0) -> list[Stmt]:
    """Comment-free statements via the shared HLASM statement reader (#11944).
    When `copy_dirs` is provided, `COPY member` statements expand inline from those directories."""
    if _depth > 16:
        raise Refused("COPY recursion exceeds 16 levels")
    try:
        parsed = read_statements(text, allow_col73_drift=True, col1_15="raise_non_exec")
    except ContinuationError as exc:
        raise Refused(str(exc)) from exc
    out: list[Stmt] = []
    for st in parsed:
        if st.op == "COPY":
            member = st.operands.strip().upper()
            if copy_dirs is None:
                raise Refused(f"COPY {member} at line {st.line} (no copy_dirs)")
            found = _find_copy_member(member, copy_dirs) if member else None
            if found is None:
                raise Refused(f"COPY {member} not found at line {st.line}")
            out.extend(statements(read_source(found).text, copy_dirs, _depth + 1))
        else:
            out.append(Stmt(st.line, st.label, st.op, st.operands))
    return out


def _args(text: str) -> list[str]:
    """The operands of an instruction: split at the commas outside parentheses and quotes."""
    out: list[str] = []
    cur, depth, quoted = "", 0, False
    for ch in text:
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch in "()":
            depth += 1 if ch == "(" else -1
        if ch == "," and depth == 0 and not quoted:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [*out, cur]


# GnuCOBOL / IBM COBOL reserved words an assembler symbol can be spelled like (a DSECT field `PASSWORD`, a label `DATE`):
# cobc stops at one with "syntax error, unexpected PASSWORD" (#5859). The lowering gives such a name a suffix.
_RESERVED_WORDS = frozenset(
    re.findall(
        r"[A-Z0-9-]+",
        "ACCEPT ACCESS ADD ADDRESS ALL ALPHABET ALTER AND ARE AREA AREAS AT AUTHOR BEFORE BLANK BLOCK BY CALL CANCEL CD CF CH"
        " CHARACTER CLASS CLOSE CODE COLLATING COLUMN COMMA COMMON COMPUTE CONFIGURATION CONTAINS CONTENT CONTINUE CONTROL"
        " CONVERTING COPY CORR COUNT CURRENCY DATA DATE DAY DE DEBUGGING DECIMAL-POINT DELETE DELIMITED DELIMITER DEPENDING"
        " DESCENDING DESTINATION DETAIL DISABLE DISPLAY DIVIDE DIVISION DOWN DUPLICATES DYNAMIC EGI ELSE EMI ENABLE END ENTER"
        " ENVIRONMENT EOP EQUAL ERROR ESI EVALUATE EVERY EXCEPTION EXIT EXTEND EXTERNAL FALSE FD FILE FILLER FINAL FIRST FOOTING"
        " FOR FROM FUNCTION GENERATE GIVING GLOBAL GO GOBACK GROUP HEADING I-O ID IDENTIFICATION IF IN INDEX INDEXED INDICATE"
        " INITIAL INITIALIZE INITIATE INPUT INSPECT INSTALLATION INTO INVALID IS JUST JUSTIFIED KEY LABEL LAST LEADING LEFT"
        " LENGTH LIMIT LIMITS LINAGE LINE LINES LINKAGE LOCK MEMORY MERGE MESSAGE MODE MODULES MOVE MULTIPLE NATIVE NEGATIVE"
        " NEXT NO NOT NULL NUMBER NUMERIC OBJECT OCCURS OF OFF OMITTED ON OPEN OPTIONAL OR ORDER ORGANIZATION OTHER OUTPUT"
        " OVERFLOW PACKED-DECIMAL PADDING PAGE PASSWORD PERFORM PIC PICTURE PLUS POINTER POSITION POSITIVE PRINTING PROCEDURE"
        " PROCEED PROGRAM PROGRAM-ID PURGE QUEUE QUOTE QUOTES RANDOM RD READ RECEIVE RECORD RECORDS REDEFINES REEL REFERENCE"
        " REFERENCES RELATIVE RELEASE REMAINDER REMOVAL RENAMES REPLACE REPLACING REPORT REPORTS RERUN RESERVE RESET RETURN"
        " RETURNING REVERSED REWIND REWRITE RF RH RIGHT ROUNDED RUN SAME SD SEARCH SECTION SECURITY SEGMENT SELECT SEND SENTENCE"
        " SEPARATE SEQUENCE SEQUENTIAL SET SIGN SIZE SORT SORT-MERGE SOURCE SOURCES SPACE SPACES SPECIAL-NAMES STANDARD START"
        " STATUS STOP STRING SUB-QUEUE-1 SUBTRACT SUM SUPPRESS SYMBOLIC SYNC SYNCHRONIZED TABLE TALLYING TAPE TERMINAL TERMINATE"
        " TEST TEXT THAN THEN THROUGH THRU TIME TIMES TO TOP TRAILING TRUE TYPE UNIT UNSTRING UNTIL UP UPON USAGE USE USING"
        " VALUE VALUES VARYING WHEN WITH WORDS WORKING-STORAGE WRITE ZERO ZEROES ZEROS",
    )
)
_RESERVED_SUFFIX = "-HL"


def _cobol(name: str) -> str:
    out = name.upper().replace("_", "-")
    return out + _RESERVED_SUFFIX if out in _RESERVED_WORDS else out


class _Lowering:
    def __init__(self, text: str, file: str, copy_dirs: list[Path] | None = None):
        self.file = file
        self.stmts = statements(text, copy_dirs=copy_dirs)
        self.items: dict[str, Item] = {}
        self.sections: dict[str, list[Item]] = {}
        self.equ: dict[str, int] = {}
        self.dsect_aliases: dict[str, str] = {}
        self.program = ""
        self.batch = False
        self.save_area: str | None = None
        self.code_base_regs: set[int] = set()
        self.addr_regs: set[int] = set()
        self.param_regs: dict[int, int] = {}
        self.params: list[tuple[int, str]] = []
        self.param_dsects: set[str] = set()
        self.entry_regs: set[int] = set(_RESERVED_REGS)
        self.commarea: str | None = None
        self.labels: list[str] = []
        self.used_regs: set[int] = set()
        self.returns: list[str] = []
        self.regions: dict[str, Region] = {}  # the units an `LA Rn,SYM` can put in a register
        self.cells: set[str] = set()  # the scratch cells (_CELLS, "N") the lowering uses
        self.zoned_cells: set[int] = set()  # HL-Z<n> PIC 9(<n>) cells for PACK/UNPK with C fields
        self.packed_group_redefs: dict[str, str] = {}  # 0PLn/0CLn group name -> HL-P<k> REDEFINES
        self.dp_overlays: dict[str, dict[int, str]] = {}  # packed item name -> {l2: HL-DP<k>}
        self.ex_targets: dict[str, Stmt] = {}  # label -> target Stmt invoked by `EX Rn,label`
        self.unit: dict[int, Item] = {}  # id(item) -> the top-level item holding it

    def refuse(self, s: Stmt | None, what: str) -> Refused:
        return Refused(f"{what} at line {s.line}" if s else what)

    def _abend(self) -> str:
        return _BATCH_ABEND if self.batch else _ASRA

    # ---- pass 1: storage ---------------------------------------------------------------------------------------
    def layout(self) -> None:
        section: str | None = None
        loc = 0
        groups: list[Item] = []  # open 0CLn groups
        entry: list[tuple[Stmt, str]] = []
        ext: Item | None = None  # the named X constant the next unnamed X rows of its width continue (a table)
        row = 0
        for s in self.stmts:
            if s.op in ("DSECT", "DFHEIENT", "CSECT", "START"):
                ext = None
            if s.op == "DSECT":
                section, loc, groups = s.label.upper(), 0, []
                self.sections[section] = []
                continue
            if s.op == "DFHEIENT":
                section, loc, groups = "*CSECT", 0, []
                self.sections[section] = []
                self.program = s.label.upper()
                for reg in re.findall(r"(?:CODEREG|DATAREG|EIBREG)=(\([^)]*\)|[^,]+)", s.operands, re.I):
                    entry += [(s, r) for r in reg.strip("()").split(",")]
                continue
            if s.op in ("CSECT", "START") and not self.program:
                if not s.label:
                    raise self.refuse(s, f"unnamed {s.op}")
                section, loc, groups = "*CSECT", 0, []
                self.sections[section] = []
                self.program = s.label.upper()
                self.batch = True
                continue
            if s.op == "EQU":
                m = re.fullmatch(r"\*-([A-Z0-9_]+)", s.operands, re.I)
                if re.fullmatch(r"\d+", s.operands):
                    self.equ[s.label.upper()] = int(s.operands)
                elif s.operands.strip() == "*":
                    if section == "*CSECT":
                        continue  # code label (`LABEL EQU *`), handled in _code_stmts
                    if section is not None and loc == 0 and s.label:
                        self.dsect_aliases[s.label.upper()] = section
                    else:
                        raise self.refuse(s, f"EQU {s.operands}")
                elif m and m.group(1).upper() in self.items and self.items[m.group(1).upper()].section == section:
                    self.equ[s.label.upper()] = loc - self.items[m.group(1).upper()].off
                else:
                    raise self.refuse(s, f"EQU {s.operands}")
                continue
            if s.op not in ("DS", "DC") or section is None:
                continue
            if (
                self.batch
                and section == "*CSECT"
                and s.op == "DS"
                and re.fullmatch(r"18F", s.operands, re.I)
                and s.label
            ):
                self.save_area = s.label.upper()
                continue
            m = _DC_ITEM.match(s.operands)
            if not m:
                raise self.refuse(s, f"{s.op} {s.operands}")
            dup, typ, ln, val = m.group(1), m.group(2).upper(), m.group(3), m.group(4)
            dup = str(int(dup)) if dup else ""
            if dup == "1":
                dup = ""
            if (
                (dup not in ("", "0") and typ not in ("C", "X"))  # H / F / D / P / Z copies need an array
                or (ln and typ in _SIZE)
                or (s.op == "DC" and val is None and dup != "0")
                or (dup == "0" and typ in ("P", "Z") and (not ln or not s.label))
            ):
                raise self.refuse(s, f"{s.op} {s.operands}")
            if typ in ("P", "Z"):
                if ln:
                    length = int(ln)
                elif val is not None:
                    if not re.fullmatch(r"[+-]?\d+", val):
                        raise self.refuse(s, f"{s.op} {s.operands}")
                    digits = len(val.lstrip("+-"))
                    length = (digits + 2) // 2 if typ == "P" else digits
                else:
                    length = 1
                if not 1 <= length <= 16:
                    raise self.refuse(s, f"{s.op} {s.operands} (length {length} outside 1..16)")
            else:
                length = (
                    int(ln) if ln else _SIZE.get(typ, 1) if typ != "C" or val is None else len(val.replace("''", "'"))
                )
                if not ln and typ == "X" and val is not None:
                    length = (len(val) + 1) // 2
            copies = int(dup) if dup not in ("", "0") else 1
            if typ in _ALIGN:
                aligned = -(-loc // _ALIGN[typ]) * _ALIGN[typ]
                if aligned > loc:  # the boundary's skipped bytes keep every later offset in a group or the COMMAREA
                    self._place(s, Item("", section, loc, aligned - loc, "C"), groups)
                loc = aligned
            if dup == "0":
                if typ in _ALIGN and not s.label:
                    continue  # DS 0F / 0H: alignment only
                if typ in _ALIGN:  # `LABEL DS 0H`: a code label
                    if section == "*CSECT":
                        continue
                    raise self.refuse(s, f"{s.op} {s.operands}")
                item = Item(s.label.upper(), section, loc, length, "G")
                self._place(s, item, groups)
                groups.append(item)
                continue
            if s.op == "DC" and section != "*CSECT":
                raise self.refuse(s, "DC in a DSECT")
            if section == "*CSECT" and not s.label and not groups:
                # the next row of a table: `T DC XL16'..'` then `DC XL16'..'`
                if (
                    ext is not None
                    and typ == "X"
                    and val is not None
                    and dup == ""
                    and length == row
                    and loc == ext.off + ext.length
                ):
                    ext.value = (ext.value or "") + (self._value(s, typ, length, val) or "")
                    ext.length += length
                    loc += length
                    continue
                ext = None
                continue  # an unnamed constant (the eyecatcher a `B` jumps around): nothing names or reads it
            if s.op == "DS" and section == "*CSECT" and not self.batch:
                raise self.refuse(s, "DS storage in the program CSECT")
            value = self._value(s, typ, length, val)
            row = length
            if copies > 1:  # `n C/X` copies of one element: one field of n elements
                length *= copies
                value = value * copies if value is not None else None
            item = Item(s.label.upper() if s.label else "", section, loc, length, typ, value)
            self._place(s, item, groups)
            ext = item if item.name and typ == "X" and section == "*CSECT" and not groups and copies == 1 else None
            loc += length
            while groups and loc >= groups[-1].off + groups[-1].length:
                g = groups.pop()
                if loc != g.off + g.length:
                    raise self.refuse(s, f"{g.name} 0CL{g.length} not covered exactly by its fields")
        if not self.program:
            raise self.refuse(None, "no DFHEIENT or CSECT entry")
        for s, r in entry:  # (the register EQUs follow the code)
            self.entry_regs.add(self._reg(s, r))
        for tops in self.sections.values():
            for top in tops:
                todo = [top]
                while todo:
                    it = todo.pop()
                    self.unit[id(it)] = top
                    todo += it.children

    def _place(self, s: Stmt, item: Item, groups: list[Item]) -> None:
        if item.name:
            if not _SYMBOL.match(item.name) or item.name in self.items:
                raise self.refuse(s, f"symbol {item.name}")
            if _cobol(item.name).endswith(_RESERVED_SUFFIX) and _cobol(item.name) in {_cobol(n) for n in self.items}:
                raise self.refuse(s, f"symbol {item.name} collides with its reserved-word rename")
            self.items[item.name] = item
        (groups[-1].children if groups else self.sections[item.section]).append(item)

    def _value(self, s: Stmt, typ: str, length: int, val: str | None) -> str | None:
        if val is None:
            return None
        if typ == "C":
            text = val.replace("''", "'")
            if "&" in text.replace("&&", ""):
                raise self.refuse(s, f"variable symbol in {s.operands}")
            return text.replace("&&", "&")[:length].ljust(length)
        if typ == "X":
            if not re.fullmatch(r"[0-9A-F]+", val, re.I):
                raise self.refuse(s, f"{s.op} {s.operands}")
            return val.upper().rjust(2 * length, "0")[-2 * length :]
        if typ in ("H", "F") and re.fullmatch(r"[+-]?\d+", val):
            return str(int(val))
        if typ == "P" and re.fullmatch(r"[+-]?\d+", val):
            num = int(val)
            if abs(num) >= 10 ** (2 * length - 1):
                raise self.refuse(s, f"{s.op} {s.operands} (does not fit in PL{length})")
            return str(num)
        if typ == "Z" and re.fullmatch(r"[+-]?\d+", val):
            num = int(val)
            if abs(num) >= 10**length:
                raise self.refuse(s, f"{s.op} {s.operands} (does not fit in ZL{length})")
            return str(num)
        raise self.refuse(s, f"{s.op} {s.operands}")

    def _reg(self, s: Stmt, text: str) -> int:
        t = text.strip().upper()
        n = int(t) if t.isdigit() else self.equ.get(t)
        if n is None or not 0 <= n <= 15:
            raise self.refuse(s, f"register {text}")
        return n

    # ---- operands ----------------------------------------------------------------------------------------------
    def storage(self, s: Stmt, text: str) -> tuple[Item, int, int]:
        """`SYM`, `SYM+n`, `SYM+n(len)` -> (item, displacement, length)."""
        m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+(\d+))?(?:\((\d+)\))?", text.strip(), re.I)
        if not m:
            raise self.refuse(s, f"operand {text}")
        name = m.group(1).upper()
        if name in _EIB:
            item = Item(name, "*EIB", 0, _EIB[name][1], _EIB[name][0])
        elif name in self.items:
            item = self.items[name]
        else:
            raise self.refuse(s, f"operand {text}")
        if (
            item.section not in ("DFHEISTG", "*CSECT", "*EIB")
            and item.section != self.commarea
            and item.section not in self.param_dsects
        ):
            raise self.refuse(s, f"operand {text}: DSECT {item.section} not addressed")
        disp = int(m.group(2) or 0)
        length = int(m.group(3)) if m.group(3) else item.length - disp
        if disp + length > item.length or length <= 0:
            raise self.refuse(s, f"operand {text} past its symbol")
        return item, disp, length

    @staticmethod
    def ref(item: Item, disp: int, length: int) -> str:
        if disp == 0 and length == item.length:
            return _cobol(item.name)
        return f"{_cobol(item.name)}({disp + 1}:{length})"

    def work_reg(self, s: Stmt, text: str) -> str:
        n = self._reg(s, text)
        if n in self.entry_regs:
            raise self.refuse(s, f"{s.op} on reserved register {n}")
        self.used_regs.add(n)
        return f"HL-R{n}"

    def target(self, s: Stmt, text: str) -> str:
        name = text.strip().upper()
        if name not in self.labels or name in self.ex_targets:
            raise self.refuse(s, f"branch target {text}")
        return _cobol(name)

    # ---- pass 2: code ------------------------------------------------------------------------------------------
    def lower(self) -> str:
        self.layout()
        code = self._code_stmts()
        self.labels = [s.label.upper() for s in code if s.label]
        cics = [s for s in code if s.op == "EXEC"]
        for s in cics:  # an XL8 a DCOUNTER option names is an unsigned doubleword number
            if re.search(r"\bDCOUNTER\b", s.operands, re.I):
                for opt, arg in re.findall(r"(?<![A-Z])([A-Z]++)\s*+\(([^()]*+)\)", s.operands, re.I):
                    it = self.items.get(arg.strip().upper())
                    if opt.upper() in _DOUBLEWORD_OPTIONS and it and it.typ == "X" and it.length == 8:
                        it.doubleword = True
        for s in code:  # the units an `LA Rn,SYM` or `TRT SYM,...` puts in a register, before any code dereferences one
            if s.op == "LA":
                arg = _args(s.operands)[-1].strip()
                m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+\d+)?", arg, re.I)
                if m and self._number(arg) is None and m.group(1).upper() in self.items:
                    self.region(s, self.items[m.group(1).upper()])
            elif s.op == "TRT":
                arg = _args(s.operands)[0].strip()
                m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+\d+)?(?:\(\d+\))?", arg, re.I)
                if m and m.group(1).upper() in self.items:
                    self.region(s, self.items[m.group(1).upper()])
        self._prescan_ex(code)
        self._prescan_decimal(code)
        proc = self._procedure(code)
        lines = self._data() + proc
        for line in lines:  # fixed format ends at column 72: a longer line would lose its tail silently
            if len(line) > 72:
                raise Refused(f"generated line past column 72: {line.strip()[:40]}")
        return "\n".join(lines) + "\n"

    def _code_stmts(self) -> list[Stmt]:
        """The executable statements of the CSECT: from DFHEIENT / CSECT / START to LTORG / END / trailing DSECT."""
        ex_lbls = {
            _args(st.operands)[1].strip().upper() for st in self.stmts if st.op == "EX" and len(_args(st.operands)) == 2
        }
        out: list[Stmt] = []
        inside = False
        for s in self.stmts:
            if s.op == "DFHEIENT" or (self.batch and s.op in ("CSECT", "START") and s.label.upper() == self.program):
                inside = True
                continue
            if not inside:
                if s.op in ("DSECT", "DS", "DC", "EQU", "PRINT", "AMODE", "RMODE", "EJECT", "SPACE", "TITLE"):
                    continue
                raise self.refuse(s, f"{s.op} before {self.program or 'entry'}")
            if s.op in ("LTORG", "END", "DSECT"):
                break
            if s.op in ("AMODE", "RMODE", "PRINT", "EJECT", "SPACE", "TITLE"):
                continue
            if s.op == "EQU":
                if s.label and s.operands.strip() == "*":
                    out.append(Stmt(s.line, s.label, "", ""))
                continue
            if s.op == "DC" and not s.label:
                if not self._after_unconditional(out, ex_lbls):
                    raise self.refuse(s, "constant reached by fall-through")
                continue
            if s.op in ("DS", "DC") and self.batch and self._after_unconditional(out, ex_lbls):
                if s.op == "DS" and s.label and re.fullmatch(r"0H", s.operands, re.I):
                    out.append(Stmt(s.line, s.label, "", ""))
                continue
            if s.op == "DS" and s.label and re.fullmatch(r"0H", s.operands, re.I):
                out.append(Stmt(s.line, s.label, "", ""))
                continue
            if s.op == "USING" or s.op == "EXEC" or s.op in SUBSET:
                out.append(s)
                continue
            raise self.refuse(s, f"instruction {s.op}")
        return out

    @staticmethod
    def _after_unconditional(out: list[Stmt], skip_labels: set[str] | None = None) -> bool:
        skip = skip_labels or set()
        last = next((s for s in reversed(out) if s.op and s.label.upper() not in skip), None)
        if last is None:
            return False
        if last.op in ("B", "BR"):
            return True
        if last.op == "EXEC" and re.match(r"CICS\s+(?:RETURN|ABEND)\b", last.operands.strip(), re.I):
            return True
        if last.op == "BC" and _mask(last.operands) == 15:
            return True
        return last.op == "BCR" and _mask(_args(last.operands)[0]) == 15

    def _is_std_save_op(self, s: Stmt, ops: list[str]) -> bool:
        """True for standard OS/360 `STM 14,12,12(13)` or `LM 14,12,12(13)`."""
        if not self.batch or len(ops) != 3:
            return False
        m = _DYN.fullmatch(ops[2].strip())
        if not m or m.group(3) is not None:
            return False
        disp = self._number(m.group(1))
        return (
            self._reg(s, ops[0]) == 14 and self._reg(s, ops[1]) == 12 and disp == 12 and self._reg(s, m.group(2)) == 13
        )

    def _r1_param_slot(self, s: Stmt, op_text: str) -> int | None:
        """In batch mode, `disp(R1)` or `disp(,R1)` (disp multiple of 4) -> 0-based parameter index, else None."""
        if not self.batch:
            return None
        m = _DYN.fullmatch(op_text.strip())
        if not m:
            return None
        d, x, b = m.group(1).strip(), m.group(2).strip(), m.group(3)
        base_txt = b.strip() if b is not None else x
        if b is not None and x:
            return None
        disp = 0 if not d else self._number(d)
        if disp is None or disp < 0 or disp > 60 or disp % 4 != 0:
            return None
        try:
            base = self._reg(s, base_txt)
        except Refused:
            return None
        return disp // 4 if base == 1 else None

    def _is_save_chain(self, s: Stmt, ops: list[str], save_reg: int | None) -> bool:
        """Recognize standard OS/360 save-area chaining (`ST 13,SAVE+4`, `ST Rm,8(,13)`, `L 13,SAVE+4`, `LR 13,Rm`)."""
        op = s.op
        if not self.batch or op not in ("LR", "ST", "L") or len(ops) != 2:
            return False
        r0 = self._reg(s, ops[0])
        rhs = ops[1].strip().upper()
        if op == "LR":
            return r0 == 13 and save_reg is not None and self._reg(s, ops[1]) == save_reg
        if op in ("ST", "L") and r0 == 13:
            if self.save_area and rhs == f"{self.save_area}+4":
                return True
            m = _DYN.fullmatch(rhs)
            if m and self._number(m.group(1)) == 4:
                base_txt = m.group(3) if m.group(3) is not None else m.group(2)
                if m.group(3) is None or not m.group(2).strip():
                    base = self._reg(s, base_txt)
                    return base == (13 if op == "L" else save_reg)
        if op == "ST" and save_reg is not None and r0 == save_reg:
            m = _DYN.fullmatch(rhs)
            if m and self._number(m.group(1)) == 8:
                base_txt = m.group(3) if m.group(3) is not None else m.group(2)
                if m.group(3) is None or not m.group(2).strip():
                    return self._reg(s, base_txt) == 13
        return False

    def _prescan_ex(self, code: list[Stmt]) -> None:
        """Collect all `EX Rn,TARGET` targets, verifying they exist, are non-EX, and are not reached by fall-through."""
        by_label: dict[str, int] = {}
        for i, s in enumerate(code):
            if s.label:
                by_label[s.label.upper()] = i
        wanted: set[str] = set()
        for s in code:
            if s.op != "EX":
                continue
            ops = _args(s.operands)
            if len(ops) != 2:
                raise self.refuse(s, f"EX {s.operands}")
            tname = ops[1].strip().upper()
            if tname not in by_label:
                raise self.refuse(s, f"EX target {ops[1]}")
            tgt = code[by_label[tname]]
            if not tgt.op or tgt.op == "EX":
                raise self.refuse(s, f"EX target {tname} ({tgt.op or 'empty'})")
            wanted.add(tname)
            self.ex_targets[tname] = tgt
        for tname in wanted:
            pos = by_label[tname]
            # Walk back past adjacent EX target statements to verify the block is preceded by an unconditional transfer
            j = pos - 1
            while j >= 0 and code[j].label.upper() in wanted:
                j -= 1
            if j < 0 or not self._after_unconditional(code[: j + 1]):
                raise self.refuse(code[pos], f"EX target {tname} reachable by fall-through")

    def _prescan_decimal(self, code: list[Stmt]) -> None:
        """Discover 0PLn/0CLn groups used as packed operands and DP targets needing quotient/remainder REDEFINES."""
        dp_count = 0

        def raw_sym(text: str) -> tuple[Item, int, int] | None:
            m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+(\d+))?(?:\((\d+)\))?", text.strip(), re.I)
            if not m:
                return None
            it = self.items.get(m.group(1).upper())
            if it is None:
                return None
            disp = int(m.group(2) or 0)
            length = int(m.group(3)) if m.group(3) else it.length - disp
            return it, disp, length

        def mark_group(text: str) -> None:
            r = raw_sym(text)
            if r is None:
                return
            it, disp, length = r
            if (
                it.typ == "G"
                and disp == 0
                and length == it.length
                and 1 <= it.length <= 16
                and it.name
                and it.name not in self.packed_group_redefs
            ):
                self.packed_group_redefs[it.name] = f"HL-P{len(self.packed_group_redefs) + 1}"

        for s in code:
            if s.op not in ("ZAP", "AP", "SP", "CP", "MP", "DP", "PACK", "UNPK", "CVB", "CVD"):
                continue
            ops = _args(s.operands)
            if len(ops) != 2:
                continue
            if s.op in ("ZAP", "AP", "SP", "CP", "MP", "DP"):
                mark_group(ops[0])
                if not ops[1].strip().startswith("="):
                    mark_group(ops[1])
            elif s.op == "PACK":
                mark_group(ops[0])
            else:  # UNPK, CVB, CVD
                mark_group(ops[1])
            if s.op == "DP":
                lhs = raw_sym(ops[0])
                if lhs is None:
                    continue
                it, disp, l1 = lhs
                if disp != 0 or l1 != it.length or it.typ not in ("P", "D", "G") or not it.name:
                    continue
                lit = self._parse_packed_lit(s, ops[1])
                if lit is not None:
                    l2 = lit[1]
                else:
                    rhs = raw_sym(ops[1])
                    if rhs is None:
                        continue
                    l2 = rhs[2]
                if 1 <= l2 <= 8 and l2 < l1:
                    by_l2 = self.dp_overlays.setdefault(it.name, {})
                    if l2 not in by_l2:
                        dp_count += 1
                        by_l2[l2] = f"HL-DP{dp_count}"

    def _parse_packed_lit(self, s: Stmt, text: str) -> tuple[str, int] | None:
        t = text.strip()
        if not t.startswith("="):
            return None
        m = _PACKED_LIT.fullmatch(t)
        if not m:
            raise self.refuse(s, f"{s.op} literal {text}")
        ln, val = m.group(1), m.group(2)
        digits = val.lstrip("+-")
        n = int(ln) if ln else (len(digits) + 2) // 2
        if not 1 <= n <= 16:
            raise self.refuse(s, f"{s.op} literal {text} (length {n} outside 1..16)")
        num = int(val)
        if abs(num) >= 10 ** (2 * n - 1):
            raise self.refuse(s, f"{s.op} literal {text} (does not fit in PL{n})")
        return str(num), n

    def _packed_ref(self, s: Stmt, text: str, *, writable: bool) -> tuple[str, Item, int, int]:
        item, disp, length = self.storage(s, text)
        if not 1 <= length <= 16:
            raise self.refuse(s, f"{s.op} packed operand {text} (length {length} outside 1..16)")
        if writable:
            self._writable(s, item)
        if item.typ in ("P", "D") and disp == 0 and length == item.length:
            return _cobol(item.name), item, disp, length
        if item.typ == "G" and disp == 0 and length == item.length and item.name in self.packed_group_redefs:
            return self.packed_group_redefs[item.name], item, disp, length
        for l2, dp_id in sorted(self.dp_overlays.get(item.name, {}).items()):
            q_len = item.length - l2
            if disp == 0 and length == q_len:
                return f"{dp_id}-Q", item, disp, length
            if disp == q_len and length == l2:
                return f"{dp_id}-R", item, disp, length
        raise self.refuse(s, f"{s.op} packed operand {text}")

    def _packed_rhs(self, s: Stmt, text: str) -> tuple[str, Item | None, int, int]:
        lit = self._parse_packed_lit(s, text)
        if lit is not None:
            return lit[0], None, 0, lit[1]
        return self._packed_ref(s, text, writable=False)

    def _dec_store(self, dst_cobol: str, dst_len: int, expr: str, fallback: list[str]) -> list[str]:
        """Store a packed decimal result into `dst_cobol`, setting `HL-OV` = 1 iff high-order digits overflowed."""
        self.cells |= {"PT", "OV"}
        if dst_len <= 15:
            lim = 10 ** (2 * dst_len - 1) - 1
            return [
                "           MOVE 0 TO HL-OV",
                f"           COMPUTE HL-PT = {expr}",
                f"           IF HL-PT > {lim}",
                f"              OR HL-PT < -{lim}",
                "               MOVE 1 TO HL-OV",
                "           END-IF",
                f"           MOVE HL-PT TO {dst_cobol}",
            ]
        return [
            "           MOVE 0 TO HL-OV",
            f"           COMPUTE HL-PT = {expr}",
            "               ON SIZE ERROR",
            "                   MOVE 1 TO HL-OV",
            "           END-COMPUTE",
            "           IF HL-OV = 1",
            *(f"               {line}" for line in fallback),
            "           ELSE",
            f"               MOVE HL-PT TO {dst_cobol}",
            "           END-IF",
        ]

    @staticmethod
    def _range_overlap(a: Item, ad: int, al: int, b: Item, bd: int, bl: int) -> bool:
        if a.section != b.section:
            return False
        return a.off + ad < b.off + bd + bl and b.off + bd < a.off + ad + al

    def _unpk_oi_fused(self, s: Stmt, nxt: Stmt, ops: list[str]) -> list[str] | None:
        """If `UNPK C_dst, P_src` is immediately followed by `OI C_dst+(L1-1),X'F0'`, lower as unsigned digits."""
        if len(ops) != 2 or nxt.label or nxt.op != "OI":
            return None
        dst_item, dd, dl = self.storage(s, ops[0])
        if dst_item.typ != "C" or not 1 <= dl <= 16:
            return None
        nxt_ops = _args(nxt.operands)
        if len(nxt_ops) != 2:
            return None
        try:
            mask = self._byte_mask(nxt, nxt_ops[1])
            ni, nd, _ = self.storage(nxt, nxt_ops[0])
        except Refused:
            return None
        if mask != 0xF0 or ni is not dst_item or nd != dd + dl - 1:
            return None
        self._writable(s, dst_item)
        src_cobol, src_item, sd, sl = self._packed_ref(s, ops[1], writable=False)
        if self._range_overlap(dst_item, dd, dl, src_item, sd, sl):
            raise self.refuse(s, "overlapping UNPK")
        self.zoned_cells.add(dl)
        zcell = f"HL-Z{dl}"
        return [
            f"      *    {self.file.rsplit('/', 1)[-1]}:{nxt.line}: {nxt.op} {nxt.operands}"[:72].rstrip(),
            f"           IF {src_cobol} < 0",
            f"               COMPUTE {zcell} = 0 - {src_cobol}",
            "           ELSE",
            f"               MOVE {src_cobol} TO {zcell}",
            "           END-IF",
            f"           MOVE {zcell} TO {self.ref(dst_item, dd, dl)}",
        ]

    def _procedure(self, code: list[Stmt]) -> list[str]:
        body: list[str] = []
        prev: Stmt | None = None
        k = 0
        loaded: dict[int, int] = {}  # register -> line of `L Rn,DFHEICAP`
        save_reg: int | None = None
        in_epilogue = False
        dispatches: list[tuple[int, Stmt, str, int]] = []  # (body idx, stmt, reg cell, indent)
        idx = 0
        while idx < len(code):
            s = code[idx]
            idx += 1
            if s.label and s.label.upper() in self.ex_targets:
                prev = None
                continue
            if s.label:
                _close(body)
                body.append(f"       {_cobol(s.label)}.")
            if not s.op:
                prev = None
                continue
            body.append(f"      *    {self.file.rsplit('/', 1)[-1]}:{s.line}: {s.op} {s.operands}"[:72].rstrip())
            ops = _args(s.operands) if s.op != "EXEC" else []
            if s.op == "UNPK" and idx < len(code):
                fused = self._unpk_oi_fused(s, code[idx], ops)
                if fused is not None:
                    body += fused
                    idx += 1
                    prev = None
                    continue
            if s.op == "USING":
                target_name, reg = (o.strip().upper() for o in ops) if len(ops) == 2 else ("", "")
                if not target_name or not reg:
                    raise self.refuse(s, f"USING {s.operands}")
                rn = self._reg(s, reg)
                if self.batch and target_name in (self.program, "*"):
                    self.code_base_regs.add(rn)
                    self.entry_regs.add(rn)
                else:
                    dsect = self.dsect_aliases.get(target_name, target_name)
                    if self.batch and dsect in self.sections and rn in self.param_regs:
                        slot = self.param_regs[rn]
                        if any(p_slot == slot for p_slot, _ in self.params):
                            raise self.refuse(s, f"USING {s.operands}: parameter slot {slot} already bound")
                        self.params.append((slot, dsect))
                        self.param_dsects.add(dsect)
                        self.entry_regs.add(rn)
                    elif not self.batch and dsect in self.sections and rn in loaded and not self.commarea:
                        self.commarea = dsect
                    else:
                        raise self.refuse(s, f"USING {s.operands}")
            elif s.op == "DROP":
                if not self.batch or not ops:
                    raise self.refuse(s, f"DROP {s.operands}")
                for reg in ops:
                    rn = self._reg(s, reg)
                    self.code_base_regs.discard(rn)
                    self.param_regs.pop(rn, None)
                    if rn != 13:
                        self.entry_regs.discard(rn)
            elif s.op == "STM":
                if not self._is_std_save_op(s, ops):
                    raise self.refuse(s, f"STM {s.operands}")
            elif s.op == "LM":
                if not self._is_std_save_op(s, ops):
                    raise self.refuse(s, f"LM {s.operands}")
                in_epilogue = True
            elif (
                self.batch
                and s.op == "LA"
                and len(ops) == 2
                and self.save_area
                and ops[1].strip().upper() == self.save_area
            ):
                save_reg = self._reg(s, ops[0])
            elif self._is_save_chain(s, ops, save_reg):
                pass
            elif self.batch and s.op == "LR" and len(ops) == 2 and self._reg(s, ops[1]) in self.code_base_regs:
                dst_r = self._reg(s, ops[0])
                if dst_r == 13:
                    raise self.refuse(s, f"LR {s.operands}")
                self.code_base_regs.add(dst_r)
                self.entry_regs.add(dst_r)
            elif s.op == "L" and len(ops) == 2 and ops[1].strip().upper() == "DFHEICAP":
                n = self._reg(s, ops[0])
                loaded[n] = s.line
                self.entry_regs.add(n)  # the COMMAREA base: no work register from here on
            elif s.op == "L" and len(ops) == 2 and (pslot := self._r1_param_slot(s, ops[1])) is not None:
                n = self._reg(s, ops[0])
                self.param_regs[n] = pslot
                self.entry_regs.add(n)
            elif s.op == "EXEC":
                body += self._exec(s)
            elif s.op in ("B", "BC") or s.op in _EXT_BRANCH:
                mask: int | None
                if s.op == "B":
                    mask, tgt = 15, ops[0] if ops else ""
                elif s.op in _EXT_BRANCH:
                    mask, tgt = _EXT_BRANCH[s.op], ops[0] if ops else ""
                else:
                    mask, tgt = _mask(ops[0]), ops[1] if len(ops) == 2 else ""
                if mask is None:
                    raise self.refuse(s, f"{s.op} mask {ops[0]}")
                if mask == 0:
                    body.append("           CONTINUE")
                elif mask == 15:
                    body.append(f"           GO TO {self.target(s, tgt)}")
                else:
                    cond = self._condition(s, prev, mask)
                    body += [
                        f"           IF {cond}",
                        f"               GO TO {self.target(s, tgt)}",
                        "           END-IF",
                    ]
                    continue  # conditional branch leaves CC unchanged: chained BZ/BM/BP reads the same setter
            elif s.op in ("BAS", "BAL"):
                rn = self._reg(s, ops[0])
                reg, tgt = self.work_reg(s, ops[0]), self.target(s, ops[1])
                self.addr_regs.discard(rn)
                k += 1
                self.returns.append(f"HL-RET-{k}")
                body += [f"           MOVE {k} TO {reg}", f"           GO TO {tgt}"]
                _close(body)
                body.append(f"       HL-RET-{k}.")
            elif s.op in ("BALR", "BASR"):
                if len(ops) != 2:
                    raise self.refuse(s, f"{s.op} {s.operands}")
                r1n, r2n = self._reg(s, ops[0]), self._reg(s, ops[1])
                if self.batch and r2n == 0 and idx < len(code) and code[idx].op == "USING" and not code[idx].label:
                    u_ops = _args(code[idx].operands)
                    if len(u_ops) == 2 and u_ops[0].strip() == "*" and self._reg(code[idx], u_ops[1]) == r1n:
                        prev = s
                        continue
                r1 = self.work_reg(s, ops[0])
                if r2n == 0:
                    self.addr_regs.discard(r1n)
                    k += 1
                    self.returns.append(f"HL-RET-{k}")
                    body.append(f"           MOVE {k} TO {r1}")
                    _close(body)
                    body.append(f"       HL-RET-{k}.")
                else:
                    if r2n in self.addr_regs:
                        raise self.refuse(s, f"{s.op} on address register {r2n}")
                    r2 = self.work_reg(s, ops[1])
                    self.addr_regs.discard(r1n)
                    k += 1
                    self.returns.append(f"HL-RET-{k}")
                    if r1n == r2n:
                        self.cells.add("K")
                        body.append(f"           MOVE {r2} TO HL-K")
                        disp_reg = "HL-K"
                    else:
                        disp_reg = r2
                    body.append(f"           MOVE {k} TO {r1}")
                    dispatches.append((len(body), s, disp_reg, 11))
                    body.append("")
                    _close(body)
                    body.append(f"       HL-RET-{k}.")
            elif s.op == "BCTR":
                if len(ops) != 2:
                    raise self.refuse(s, f"BCTR {s.operands}")
                r1n, r2n = self._reg(s, ops[0]), self._reg(s, ops[1])
                if r1n in self.addr_regs:
                    raise self.refuse(s, f"BCTR on address register {r1n}")
                r1 = self.work_reg(s, ops[0])
                body += self._wrap32(r1, f"{r1} - 1")
                if r2n != 0:
                    if r2n in self.addr_regs:
                        raise self.refuse(s, f"BCTR on address register {r2n}")
                    r2 = self.work_reg(s, ops[1])
                    body.append(f"           IF {r1} NOT = 0")
                    dispatches.append((len(body), s, r2, 15))
                    body.append("")
                    body.append("           END-IF")
            elif s.op == "BCR" or s.op in _EXT_BRANCH_REG:
                rmask: int | None
                if s.op in _EXT_BRANCH_REG:
                    rmask, reg_arg = _EXT_BRANCH_REG[s.op], ops[0] if ops else ""
                else:
                    rmask, reg_arg = _mask(ops[0]), ops[1] if len(ops) == 2 else ""
                if rmask == 0:
                    body.append("           CONTINUE")
                elif rmask != 15:
                    raise self.refuse(s, f"conditional {s.op}")
                elif self.batch and self._reg(s, reg_arg) == 14 and (in_epilogue or not self.returns):
                    if 15 in self.used_regs:
                        body.append("           MOVE HL-R15 TO RETURN-CODE")
                    body.append("           GOBACK")
                else:
                    dispatches.append((len(body), s, self.work_reg(s, reg_arg), 11))
                    body.append("")
            else:
                body += self._simple(s, ops)
            prev = s
        for pos, ds, dreg, ind in reversed(dispatches):
            dlines = self._dispatch(ds, dreg, ind)
            if body[pos] == ".":
                dlines[-1] += "."
            body[pos : pos + 1] = dlines
        _close(body)
        if self.batch and self.params:
            ordered = sorted(self.params)
            if [slot for slot, _ in ordered] != list(range(len(ordered))):
                raise Refused(f"batch USING parameter slots are not contiguous 0..N-1: {ordered}")
            using_names = " ".join(_cobol(d) for _, d in ordered)
            head = f"       PROCEDURE DIVISION USING {using_names}."
        else:
            head = "       PROCEDURE DIVISION."
        return [head, *body]

    def _dispatch(self, s: Stmt, reg: str, indent: int = 11) -> list[str]:
        if not self.returns:
            raise self.refuse(s, f"{s.op} with no BAS return point")
        p = " " * indent
        out = [f"{p}GO TO"] + [f"{p}    {r}" for r in self.returns] + [f"{p}    DEPENDING ON {reg}"]
        # A return id no BAS stored: a branch to an address the program never took, a program check (ASRA)
        return [*out, f"{p}{self._abend()}"]

    @staticmethod
    def _wrap32(dst: str, expr: str) -> list[str]:
        return [
            f"           COMPUTE {dst} =",
            f"               FUNCTION MOD({expr} + 2147483648, 4294967296)",
            "               - 2147483648",
        ]

    def _byte_mask(self, s: Stmt, text: str) -> int:
        t = text.strip()
        if m := re.fullmatch(r"X'([0-9A-F]{2})'", t, re.I):
            return int(m.group(1), 16)
        if m := re.fullmatch(r"B'([01]{8})'", t, re.I):
            return int(m.group(1), 2)
        n = self._number(t)
        if n is not None and 0 <= n <= 255:
            return n
        raise self.refuse(s, f"{s.op} mask {text}")

    def _simple(self, s: Stmt, ops: list[str]) -> list[str]:
        op = s.op
        if op in ("L", "LH", "ST", "STH", "CH", "C", "A", "AH", "S", "SH"):
            if len(ops) != 2:
                raise self.refuse(s, f"{op} {s.operands}")
            rn = self._reg(s, ops[0])
            reg = self.work_reg(s, ops[0])
            if op in ("A", "AH", "S", "SH") and rn in self.addr_regs:
                raise self.refuse(s, f"arithmetic {op} on address register {rn}")
            item, disp, length = self.storage(s, ops[1])
            want = "H" if op in ("LH", "STH", "CH", "AH", "SH") else "F"
            if item.typ != want or disp or length != item.length:
                raise self.refuse(s, f"{op} on {item.name} ({item.typ})")
            name = _cobol(item.name)
            if op in ("ST", "STH"):
                self._writable(s, item)
            if op in ("L", "LH"):
                self.addr_regs.discard(rn)
                return [f"           MOVE {name} TO {reg}"]
            if op == "ST":
                return [f"           MOVE {reg} TO {name}"]
            if op == "STH":  # the low halfword, as a signed halfword (POPS: STH stores bits 48-63)
                return [f"           COMPUTE {name} =", f"               FUNCTION MOD({reg} + 32768, 65536) - 32768"]
            if op in ("A", "AH"):
                return self._wrap32(reg, f"{reg} + {name}")
            if op in ("S", "SH"):
                return self._wrap32(reg, f"{reg} - {name}")
            return []  # CH / C: only sets the condition code, read by the next BC
        if op in ("LR", "LTR", "AR", "CR"):
            if len(ops) != 2:
                raise self.refuse(s, f"{op} {s.operands}")
            rn1, rn2 = self._reg(s, ops[0]), self._reg(s, ops[1])
            r1, r2 = self.work_reg(s, ops[0]), self.work_reg(s, ops[1])
            if op == "AR" and (rn1 in self.addr_regs or rn2 in self.addr_regs):
                raise self.refuse(s, f"arithmetic AR on address register ({s.operands})")
            if op in ("LR", "LTR"):
                if rn2 in self.addr_regs:
                    self.addr_regs.add(rn1)
                else:
                    self.addr_regs.discard(rn1)
                return [f"           MOVE {r2} TO {r1}"]
            if op == "AR":
                return self._wrap32(r1, f"{r1} + {r2}")
            return []  # CR: sets CC only
        if op == "LA":
            rn = self._reg(s, ops[0])
            reg = self.work_reg(s, ops[0])
            v = ops[1].strip() if len(ops) == 2 else ""
            n = self._number(v)
            if n is not None:
                if not 0 <= n <= 4095:
                    raise self.refuse(s, f"LA of an address ({s.operands})")
                self.addr_regs.discard(rn)
                return [f"           MOVE {n} TO {reg}"]
            dyn = self.operand(s, v)
            if dyn is not None:  # LA Rn,d(,Rm): the address plus d, in 31 bits (POPS, LOAD ADDRESS)
                if dyn[0] != "dyn" or dyn[3] is not None:
                    raise self.refuse(s, f"LA {s.operands} (an index register)")
                base_n = int(dyn[1].removeprefix("HL-R"))
                if base_n in self.addr_regs:
                    self.addr_regs.add(rn)
                else:
                    self.addr_regs.discard(rn)
                plus = f" + {dyn[2]}" if dyn[2] else ""
                return [f"           COMPUTE {reg} =", f"               FUNCTION MOD({dyn[1]}{plus}, 2147483648)"]
            item, disp, _ = self.storage(s, v)
            region, off = self.region(s, item)
            self.addr_regs.add(rn)
            return [f"           MOVE {region.id * _SPAN + off + disp} TO {reg}"]
        if op == "IC":
            if len(ops) != 2:
                raise self.refuse(s, f"IC {s.operands}")
            reg = self.work_reg(s, ops[0])
            self.cells.add("N")
            return [  # POPS: the byte replaces bits 24-31 of the register, its other bits stay
                *self._fetch(s, ops[1]),
                "           MOVE HL-B TO HL-LO",
                f"           COMPUTE {reg} = {reg} - FUNCTION MOD({reg}, 256) + HL-N",
            ]
        if op in ("SLL", "SRL", "SLA", "SRA", "SLDL", "SRDL", "SLDA", "SRDA"):
            return self._shift(s, ops)
        if op in ("M", "MR", "MH", "D", "DR"):
            return self._mul_div(s, ops)
        if op in ("N", "NR", "O", "OR", "X", "XR"):
            return self._bitwise_reg(s, ops)
        if op in ("BXH", "BXLE"):
            return self._bxh_bxle(s, ops)
        if op == "STCM":
            return self._stcm(s, ops)
        if op == "ICM":
            return self._icm(s, ops)
        if op == "CLM":
            return self._clm(s, ops)
        if op == "TR":
            return self._tr(s, ops)
        if op == "TRT":
            return self._trt(s, ops)
        if op == "MVCL":
            return self._mvcl(s, ops)
        if op == "CLCL":
            return self._clcl(s, ops)
        if op == "EX":
            return self._ex(s, ops)
        if op == "SR":
            if len(ops) != 2:
                raise self.refuse(s, f"SR {s.operands}")
            rn1, rn2 = self._reg(s, ops[0]), self._reg(s, ops[1])
            if rn1 == rn2:
                self.addr_regs.discard(rn1)
                return [f"           MOVE 0 TO {self.work_reg(s, ops[0])}"]
            if rn1 in self.addr_regs or rn2 in self.addr_regs:
                raise self.refuse(s, f"arithmetic SR on address register ({s.operands})")
            r1, r2 = self.work_reg(s, ops[0]), self.work_reg(s, ops[1])
            return self._wrap32(r1, f"{r1} - {r2}")
        if op == "MVI":
            if len(ops) != 2:
                raise self.refuse(s, f"MVI {s.operands}")
            lit = re.fullmatch(r"([CX])'((?:[^']|'')*)'", ops[1].strip(), re.I)
            if not lit:
                raise self.refuse(s, f"MVI {s.operands}")
            typ_l, val_l = lit.group(1).upper(), lit.group(2)
            if typ_l == "X":
                if not re.fullmatch(r"[0-9A-F]{2}", val_l, re.I):
                    raise self.refuse(s, f"MVI {s.operands}")
                mvi_src = f"X'{val_l.upper()}'"
            else:
                ch = val_l.replace("''", "'")
                if len(ch) != 1:
                    raise self.refuse(s, f"MVI {s.operands}")
                mvi_src = (
                    _quote(ch) if self.operand(s, ops[0], True) is None else f"X'{ch.encode('cp037').hex().upper()}'"
                )
            return self._store(s, ops[0], 1, mvi_src)
        if op == "TM":
            if len(ops) != 2:
                raise self.refuse(s, f"TM {s.operands}")
            mask = self._byte_mask(s, ops[1])
            self.cells |= {"N", "T"}
            out = [*self._fetch(s, ops[0]), "           MOVE HL-B TO HL-LO", "           MOVE 0 TO HL-T"]
            for b in (1, 2, 4, 8, 16, 32, 64, 128):
                if mask & b:
                    out += [
                        f"           IF FUNCTION MOD(FUNCTION INTEGER(HL-N / {b}), 2) = 1",
                        f"               ADD {b} TO HL-T",
                        "           END-IF",
                    ]
            return out
        if op in ("OI", "NI", "XI"):
            if len(ops) != 2:
                raise self.refuse(s, f"{op} {s.operands}")
            mask = self._byte_mask(s, ops[1])
            self.cells.add("N")
            out = [*self._fetch(s, ops[0]), "           MOVE HL-B TO HL-LO"]
            for b in (1, 2, 4, 8, 16, 32, 64, 128):
                if op == "OI" and (mask & b):
                    out += [
                        f"           IF FUNCTION MOD(FUNCTION INTEGER(HL-N / {b}), 2) = 0",
                        f"               ADD {b} TO HL-N",
                        "           END-IF",
                    ]
                elif op == "NI" and not (mask & b):
                    out += [
                        f"           IF FUNCTION MOD(FUNCTION INTEGER(HL-N / {b}), 2) = 1",
                        f"               SUBTRACT {b} FROM HL-N",
                        "           END-IF",
                    ]
                elif op == "XI" and (mask & b):
                    out += [
                        f"           IF FUNCTION MOD(FUNCTION INTEGER(HL-N / {b}), 2) = 0",
                        f"               ADD {b} TO HL-N",
                        "           ELSE",
                        f"               SUBTRACT {b} FROM HL-N",
                        "           END-IF",
                    ]
            return [*out, *self._store(s, ops[0], 1, "HL-LO")]
        if op == "XC":
            if len(ops) != 2:
                raise self.refuse(s, f"XC {s.operands}")
            item, disp, length = self.storage(s, ops[0])
            other, odisp, olen = self.storage(s, ops[1])
            if (other, odisp) != (item, disp) or olen < length:  # `XC X(n),X` is the same field, as for OC X,X
                raise self.refuse(s, f"XC {s.operands} (only XC X,X, a field clear)")
            if item.typ in _NON_BYTE or item.doubleword:
                kind = "decimal" if item.typ in ("P", "Z") else "binary"
                raise self.refuse(s, f"XC on {kind} fields")
            self._writable(s, item)
            return [f"           MOVE LOW-VALUES TO {self.ref(item, disp, length)}"]
        if op == "BCT":
            if len(ops) != 2:
                raise self.refuse(s, f"BCT {s.operands}")
            reg, tgt = self.work_reg(s, ops[0]), self.target(s, ops[1])
            return [  # POPS: subtract 1 from the fullword (wrapping), branch while the result is not zero; CC unchanged
                *self._wrap32(reg, f"{reg} - 1"),
                f"           IF {reg} NOT = 0",
                f"               GO TO {tgt}",
                "           END-IF",
            ]
        if op in ("ZAP", "AP", "SP"):
            if len(ops) != 2:
                raise self.refuse(s, f"{op} {s.operands}")
            dst_cobol, dst_item, dd, dl = self._packed_ref(s, ops[0], writable=True)
            src_cobol, src_item, sd, sl = self._packed_rhs(s, ops[1])
            if (
                src_item is not None
                and (dst_item, dd, dl) != (src_item, sd, sl)
                and self._range_overlap(dst_item, dd, dl, src_item, sd, sl)
            ):
                raise self.refuse(s, f"overlapping {op}")
            rhs_expr = f"({src_cobol})" if src_cobol.startswith("-") else src_cobol
            if op == "ZAP":
                return self._dec_store(dst_cobol, dl, src_cobol, [f"MOVE {src_cobol} TO {dst_cobol}"])
            if op == "AP":
                return self._dec_store(dst_cobol, dl, f"{dst_cobol} + {rhs_expr}", [f"ADD {src_cobol} TO {dst_cobol}"])
            return self._dec_store(
                dst_cobol, dl, f"{dst_cobol} - {rhs_expr}", [f"SUBTRACT {src_cobol} FROM {dst_cobol}"]
            )
        if op == "CP":
            if len(ops) != 2:
                raise self.refuse(s, f"CP {s.operands}")
            self._packed_ref(s, ops[0], writable=False)
            self._packed_rhs(s, ops[1])
            return []  # sets CC only, read by the next BC
        if op == "MP":
            if len(ops) != 2:
                raise self.refuse(s, f"MP {s.operands}")
            dst_cobol, dst_item, dd, l1 = self._packed_ref(s, ops[0], writable=True)
            src_cobol, src_item, sd, l2 = self._packed_rhs(s, ops[1])
            if l2 < 1 or l2 > 8 or l2 >= l1:
                raise self.refuse(s, f"MP {s.operands} (requires 1 <= L2 <= 8 and L2 < L1)")
            if src_item is not None and self._range_overlap(dst_item, dd, l1, src_item, sd, l2):
                raise self.refuse(s, "overlapping MP")
            rhs_expr = f"({src_cobol})" if src_cobol.startswith("-") else src_cobol
            lim = 10 ** (2 * (l1 - l2) - 1) - 1
            return [
                f"           IF {dst_cobol} > {lim}",
                f"              OR {dst_cobol} < -{lim}",
                f"               {self._abend()}",
                "           END-IF",
                f"           COMPUTE {dst_cobol} = {dst_cobol} * {rhs_expr}",
            ]
        if op == "DP":
            if len(ops) != 2:
                raise self.refuse(s, f"DP {s.operands}")
            dst_cobol, dst_item, dd, l1 = self._packed_ref(s, ops[0], writable=True)
            src_cobol, src_item, sd, l2 = self._packed_rhs(s, ops[1])
            if dd != 0 or l1 != dst_item.length or l2 < 1 or l2 > 8 or l2 >= l1:
                raise self.refuse(s, f"DP {s.operands} (requires 1 <= L2 <= 8 and L2 < L1)")
            if src_item is not None and self._range_overlap(dst_item, dd, l1, src_item, sd, l2):
                raise self.refuse(s, "overlapping DP")
            dp_id = self.dp_overlays.get(dst_item.name, {}).get(l2)
            if dp_id is None:
                raise self.refuse(s, f"DP {s.operands} (no quotient/remainder overlay)")
            self.cells |= {"PQ", "PR"}
            qlim = 10 ** (2 * (l1 - l2) - 1) - 1
            return [
                f"           IF {src_cobol} = 0",
                f"               {self._abend()}",
                "           END-IF",
                f"           DIVIDE {dst_cobol} BY {src_cobol}",
                "               GIVING HL-PQ REMAINDER HL-PR",
                f"           IF HL-PQ > {qlim}",
                f"              OR HL-PQ < -{qlim}",
                f"               {self._abend()}",
                "           END-IF",
                f"           MOVE HL-PQ TO {dp_id}-Q",
                f"           MOVE HL-PR TO {dp_id}-R",
            ]
        if op == "CVB":
            if len(ops) != 2:
                raise self.refuse(s, f"CVB {s.operands}")
            rn = self._reg(s, ops[0])
            reg = self.work_reg(s, ops[0])
            d2_cobol, _, _, d2_len = self._packed_ref(s, ops[1], writable=False)
            if d2_len != 8:
                raise self.refuse(s, f"CVB {s.operands} (requires 8-byte doubleword packed field)")
            self.addr_regs.discard(rn)
            return [
                f"           IF {d2_cobol} < -2147483648",
                f"              OR {d2_cobol} > 2147483647",
                f"               {self._abend()}",
                "           END-IF",
                f"           MOVE {d2_cobol} TO {reg}",
            ]
        if op == "CVD":
            if len(ops) != 2:
                raise self.refuse(s, f"CVD {s.operands}")
            rn = self._reg(s, ops[0])
            reg = self.work_reg(s, ops[0])
            if rn in self.addr_regs:
                raise self.refuse(s, f"CVD on address register {rn}")
            d2_cobol, _, _, d2_len = self._packed_ref(s, ops[1], writable=True)
            if d2_len != 8:
                raise self.refuse(s, f"CVD {s.operands} (requires 8-byte doubleword packed field)")
            return [f"           MOVE {reg} TO {d2_cobol}"]
        if op == "PACK":
            if len(ops) != 2:
                raise self.refuse(s, f"PACK {s.operands}")
            dst_cobol, dst_item, dd, dl = self._packed_ref(s, ops[0], writable=True)
            src_item, sd, sl = self.storage(s, ops[1])
            if not 1 <= sl <= 16:
                raise self.refuse(s, f"PACK {s.operands} (source length {sl} outside 1..16)")
            if self._range_overlap(dst_item, dd, dl, src_item, sd, sl):
                raise self.refuse(s, "overlapping PACK")
            if src_item.typ == "Z" and sd == 0 and sl == src_item.length:
                return [f"           MOVE {_cobol(src_item.name)} TO {dst_cobol}"]
            if src_item.typ == "C":
                self.zoned_cells.add(sl)
                zcell = f"HL-Z{sl}"
                return [
                    f"           MOVE {self.ref(src_item, sd, sl)} TO {zcell}",
                    f"           MOVE {zcell} TO {dst_cobol}",
                ]
            raise self.refuse(s, f"PACK from {src_item.name} ({src_item.typ})")
        if op == "UNPK":
            if len(ops) != 2:
                raise self.refuse(s, f"UNPK {s.operands}")
            dst_item, dd, dl = self.storage(s, ops[0])
            if not 1 <= dl <= 16:
                raise self.refuse(s, f"UNPK {s.operands} (destination length {dl} outside 1..16)")
            src_cobol, src_item, sd, sl = self._packed_ref(s, ops[1], writable=False)
            if self._range_overlap(dst_item, dd, dl, src_item, sd, sl):
                raise self.refuse(s, "overlapping UNPK")
            self._writable(s, dst_item)
            if dst_item.typ == "Z" and dd == 0 and dl == dst_item.length:
                return [f"           MOVE {src_cobol} TO {_cobol(dst_item.name)}"]
            if dst_item.typ == "C":
                raise self.refuse(s, "UNPK into C field without sign-normalizing OI X'F0' (EBCDIC overpunch)")
            raise self.refuse(s, f"UNPK into {dst_item.name} ({dst_item.typ})")
        if op == "MVC":
            dst_op = self.operand(s, ops[0], True)
            if dst_op is not None or (len(ops) == 2 and self.operand(s, ops[1], True) is not None):
                n = self.storage(s, ops[0])[2] if dst_op is None else (dst_op[3] or 1) if dst_op[0] == "dyn" else 0
                if n != 1:  # (a longer copy through a register may overlap itself, byte by byte: not modelled)
                    raise self.refuse(s, f"MVC {s.operands} (only one byte through a register)")
                return [*self._fetch(s, ops[1], True), *self._store(s, ops[0], 1, "HL-B")]
            lit = re.fullmatch(r"=([CX])'((?:[^'&]|'')*)'", ops[1].strip(), re.I) if len(ops) == 2 else None
            if lit:  # a literal-pool constant: the destination must be exactly its length
                ltyp, lval = lit.group(1).upper(), lit.group(2)
                dst, dd, dl = self.storage(s, ops[0])
                if dst.typ in _NON_BYTE or dst.doubleword:
                    raise self.refuse(s, f"MVC {s.operands}")
                if ltyp == "C":
                    text = lval.replace("''", "'")
                    if dl != len(text):
                        raise self.refuse(s, f"MVC {s.operands}")
                    lit_cobol = _quote(text)
                else:
                    if not re.fullmatch(r"[0-9A-F]+", lval, re.I) or len(lval) != 2 * dl:
                        raise self.refuse(s, f"MVC {s.operands}")
                    lit_cobol = f"X'{lval.upper()}'"
                self._writable(s, dst)
                return [f"           MOVE {lit_cobol}", f"             TO {self.ref(dst, dd, dl)}"]
            dst, dd, dl = self.storage(s, ops[0])
            m = re.fullmatch(r"([A-Z][A-Z0-9_]*(?:\+\d+)?)", ops[1].strip(), re.I) if len(ops) == 2 else None
            if not m:
                raise self.refuse(s, f"MVC {s.operands}")
            src, sd, sl = self.storage(s, ops[1])
            if sl < dl:
                raise self.refuse(s, "MVC reading past its source symbol")
            if dst.typ in _NON_BYTE or src.typ in _NON_BYTE or dst.doubleword or src.doubleword:
                kind = "decimal" if (dst.typ in ("P", "Z") or src.typ in ("P", "Z")) else "binary"
                raise self.refuse(s, f"MVC on {kind} fields")
            self._writable(s, dst)
            if self._overlap(dst, dd, src, sd, dl):
                raise self.refuse(s, "overlapping MVC")
            return [f"           MOVE {self.ref(src, sd, dl)}", f"             TO {self.ref(dst, dd, dl)}"]
        if op == "CLI" and self.operand(s, ops[0]) is not None:
            return self._fetch(s, ops[0])  # the byte is compared by the BC that follows (_compare_operands)
        if op in ("CLC", "CLI", "OC"):
            return []  # set the condition code only (OC X,X leaves X as it is): read by the next BC
        raise self.refuse(s, f"instruction {op}")

    # ---- the address model (slice 3b) ----------------------------------------------------------------------------
    def _number(self, text: str) -> int | None:
        t = text.strip().upper()
        return int(t) if t.isdigit() else self.equ.get(t)

    def operand(self, s: Stmt, text: str, ss: bool = False) -> tuple | None:
        """`d(b)`, `d(,b)`, `d(l,b)` (ss: an SS-format operand, where the first field is a length) ->
        ("dyn", base cell, d, length | None); `SYM(x)`, a symbol indexed by a register -> ("idx", item, d, cell);
        None for a plain symbol (storage())."""
        m = _DYN.fullmatch(text.strip())
        if not m:
            return None
        d, x, b = m.group(1).strip(), m.group(2).strip(), m.group(3)
        disp = 0 if not d else self._number(d)
        if disp is not None:
            if not 0 <= disp <= 4095:
                raise self.refuse(s, f"displacement {text}")
            if b is None:
                return ("dyn", self.work_reg(s, x), disp, None)
            length = self._number(x) if x else None
            if x and (length is None or not ss):
                raise self.refuse(s, f"index register in {text}")
            return ("dyn", self.work_reg(s, b), disp, length)
        if b is None and x and not x.isdigit():
            item, sdisp, _ = self.storage(s, d)
            return ("idx", item, sdisp, self.work_reg(s, x))
        return None

    def _unit(self, s: Stmt, item: Item) -> tuple[str, str, int, int, bool]:
        """(key, COBOL name, offset of `item` in the unit, unit length, writable) of the storage an address into `item`
        reaches: the top-level 01 of DFHEISTG or the program CSECT, or the whole COMMAREA."""
        if item.section == "*EIB":
            raise self.refuse(s, f"address of the EIB field {item.name}")
        if item.section in ("DFHEISTG", "*CSECT"):
            top = self.unit[id(item)]
            if not top.name:
                raise self.refuse(s, f"address into unnamed storage ({item.name or 'FILLER'})")
            tops, key, cob, base, length = [top], top.name, _cobol(top.name), top.off, top.length
        else:
            tops = self.sections[item.section]
            key, cob, base = item.section, (_cobol(item.section) if self.batch else "DFHCOMMAREA"), 0
            length = max(t.off + t.length for t in tops)
        todo = list(tops)
        while todo:
            it = todo.pop()
            if it.typ in _NON_BYTE or it.doubleword:  # (binary/decimal bytes differ or must not be byte-addressed)
                raise self.refuse(s, f"address into {cob}, which holds the binary field {it.name or 'FILLER'}")
            if it.typ == "C" and it.value is not None:  # (a C constant is ASCII here and EBCDIC on z/OS)
                raise self.refuse(s, f"address into {cob}, which holds the character constant {it.name or 'FILLER'}")
            todo += it.children
        writable = item.section != "*CSECT" or (self.batch and item.value is None)
        return key, cob, item.off - base, length, writable

    def region(self, s: Stmt, item: Item) -> tuple[Region, int]:
        """The Region an address of `item` lies in (registered on first use) and the offset of `item` in it."""
        key, cob, off, length, writable = self._unit(s, item)
        region = self.regions.get(key)
        if region is None:
            region = self.regions[key] = Region(len(self.regions) + 1, cob, length, writable)
        return region, off

    def _locate(self, cell: str, disp: int) -> list[str]:
        """HL-RG, HL-OF := the region and offset of the address in `cell`, plus `disp`."""
        self.cells |= {"RG", "OF"}
        out = [f"           DIVIDE {cell} BY {_SPAN} GIVING HL-RG REMAINDER HL-OF"]
        return [*out, f"           ADD {disp} TO HL-OF"] if disp else out

    def _switch(self, n: int, write: bool, action: Callable[[str], list[str]]) -> list[str]:
        """`action(region name)` for the `n` bytes at HL-OF of the region HL-RG names; an address outside every region
        that can hold one (or past its end, or a store into a constant) is a program check: ASRA."""
        abend = self._abend()
        out = ["           EVALUATE HL-RG"]
        for r in self.regions.values():
            if r.length < n or (write and not r.writable):
                continue
            out += [
                f"               WHEN {r.id}",
                f"                   IF HL-OF < 0 OR HL-OF > {r.length - n}",
                f"                       {abend}",
                "                   ELSE",
                *(f"                       {line}" for line in action(r.cobol)),
                "                   END-IF",
            ]
        return [*out, "               WHEN OTHER", f"                   {abend}", "           END-EVALUATE"]

    def _plain(self, s: Stmt, item: Item) -> None:
        if item.typ in _NON_BYTE or item.doubleword or (item.typ == "C" and item.value is not None):
            raise self.refuse(s, f"byte of {item.name} ({item.typ})")

    def _fetch(self, s: Stmt, text: str, ss: bool = False) -> list[str]:
        """Lines leaving the first byte of the operand in HL-B."""
        self.cells.add("B")
        op = self.operand(s, text, ss)
        if op is None:
            item, disp, _ = self.storage(s, text)
            self._plain(s, item)
            return [f"           MOVE {self.ref(item, disp, 1)} TO HL-B"]
        if op[0] == "idx":  # IC R5,TABLE(R5): the register is the byte offset into the table
            _, item, disp, cell = op
            _, cob, off, length, _w = self._unit(s, item)
            self.cells.add("OF")
            return [
                f"           COMPUTE HL-OF = {off + disp} + {cell}",
                f"           IF HL-OF < 0 OR HL-OF > {length - 1}",
                f"               {self._abend()}",
                "           ELSE",
                f"               MOVE {cob}(HL-OF + 1:1) TO HL-B",
                "           END-IF",
            ]
        return [*self._locate(op[1], op[2]), *self._switch(1, False, lambda r: [f"MOVE {r}(HL-OF + 1:1) TO HL-B"])]

    def _store(self, s: Stmt, text: str, n: int, src: str) -> list[str]:
        """Lines storing the `n` bytes `src` (a COBOL operand) at the operand."""
        op = self.operand(s, text, True)
        if op is None:
            item, disp, length = self.storage(s, text)
            if length < n:
                raise self.refuse(s, f"store of {n} bytes into {text}")
            self._plain(s, item)
            self._writable(s, item)
            return [f"           MOVE {src}", f"             TO {self.ref(item, disp, n)}"]
        if op[0] == "idx" or (op[3] is not None and op[3] != n):
            raise self.refuse(s, f"store through {text}")
        return [
            *self._locate(op[1], op[2]),
            *self._switch(n, True, lambda r: [f"MOVE {src}", f"  TO {r}(HL-OF + 1:{n})"]),
        ]

    def _byte_literal(self, s: Stmt, text: str) -> str:
        """The byte of `C'x'` (EBCDIC cp037, as z/OS compares it) or `X'hh'`, as a COBOL hex literal."""
        lit = re.fullmatch(r"([CX])'([^']*)'", text.strip(), re.I)
        if not lit:
            raise self.refuse(s, f"CLI {s.operands}")
        if lit.group(1).upper() == "X":
            if not re.fullmatch(r"[0-9A-F]{2}", lit.group(2), re.I):
                raise self.refuse(s, f"CLI {s.operands}")
            return f"X'{lit.group(2).upper()}'"
        if len(lit.group(2)) != 1:
            raise self.refuse(s, f"CLI {s.operands}")
        return f"X'{lit.group(2).encode('cp037').hex().upper()}'"

    def _int_rhs(self, s: Stmt, text: str, want: str) -> str:
        """Fullword (`F`) or halfword (`H`) storage symbol or `=F'...'`/`=H'...'` literal -> COBOL operand."""
        t = text.strip()
        if t.startswith("="):
            m = re.fullmatch(rf"={want}'([+-]?\d+)'", t, re.I)
            if not m:
                raise self.refuse(s, f"{s.op} literal {text}")
            val = int(m.group(1))
            lo, hi = (-32768, 32767) if want == "H" else (-2147483648, 2147483647)
            if not lo <= val <= hi:
                raise self.refuse(s, f"{s.op} literal {text} out of range")
            return str(val)
        item, disp, length = self.storage(s, t)
        if item.typ != want or disp or length != item.length:
            raise self.refuse(s, f"{s.op} on {item.name} ({item.typ})")
        return _cobol(item.name)

    def _pack64_signed(self, even: str, odd: str) -> list[str]:
        """Reconstruct 64-bit signed `(even, odd)` into `HL-PT` (`PIC S9(31) COMP-3`)."""
        self.cells |= {"PT", "T"}
        return [
            f"           IF {odd} < 0",
            f"               COMPUTE HL-T = {odd} + 4294967296",
            "           ELSE",
            f"               MOVE {odd} TO HL-T",
            "           END-IF",
            f"           COMPUTE HL-PT = {even} * 4294967296 + HL-T",
        ]

    def _unpack64_signed(self, even: str, odd: str) -> list[str]:
        """Split 64-bit signed `HL-PT` into signed 32-bit `even` and `odd`."""
        self.cells |= {"PT", "PQ", "PR"}
        return [
            "           DIVIDE HL-PT BY 4294967296",
            "               GIVING HL-PQ REMAINDER HL-PR",
            "           IF HL-PR < 0",
            "               SUBTRACT 1 FROM HL-PQ",
            "               ADD 4294967296 TO HL-PR",
            "           END-IF",
            f"           MOVE HL-PQ TO {even}",
            "           IF HL-PR >= 2147483648",
            f"               COMPUTE {odd} = HL-PR - 4294967296",
            "           ELSE",
            f"               MOVE HL-PR TO {odd}",
            "           END-IF",
        ]

    def _mul_div(self, s: Stmt, ops: list[str]) -> list[str]:
        """M/MR/MH (signed binary multiply) and D/DR (signed 64/32 divide with S0C9 guards): POPS Chapter 7."""
        op = s.op
        if len(ops) != 2:
            raise self.refuse(s, f"{op} {s.operands}")
        rn = self._reg(s, ops[0])
        if op == "MH":
            if rn in self.addr_regs:
                raise self.refuse(s, f"arithmetic MH on address register {rn}")
            reg = self.work_reg(s, ops[0])
            rhs = self._int_rhs(s, ops[1], "H")
            rhs_expr = f"({rhs})" if rhs.startswith("-") else rhs
            self.cells.add("T")
            return [f"           COMPUTE HL-T = {reg} * {rhs_expr}", *self._wrap32(reg, "HL-T")]
        if rn % 2 or rn + 1 in self.entry_regs:
            raise self.refuse(s, f"{op} on {ops[0]}: not an even register with a free odd partner")
        even = self.work_reg(s, ops[0])
        odd = self.work_reg(s, str(rn + 1))
        if op in ("M", "MR"):
            if rn + 1 in self.addr_regs:
                raise self.refuse(s, f"arithmetic {op} on address register {rn + 1}")
            if op == "MR":
                rn2 = self._reg(s, ops[1])
                if rn2 in self.addr_regs:
                    raise self.refuse(s, f"arithmetic MR on address register {rn2}")
                rhs = self.work_reg(s, ops[1])
            else:
                rhs = self._int_rhs(s, ops[1], "F")
            rhs_expr = f"({rhs})" if rhs.startswith("-") else rhs
            self.addr_regs.discard(rn)
            self.addr_regs.discard(rn + 1)
            self.cells.add("PT")
            return [f"           COMPUTE HL-PT = {odd} * {rhs_expr}", *self._unpack64_signed(even, odd)]
        # D / DR: 64-bit signed (even, odd) / 32-bit signed divisor -> even=remainder, odd=quotient
        if rn in self.addr_regs or rn + 1 in self.addr_regs:
            raise self.refuse(s, f"arithmetic {op} on address register")
        if op == "DR":
            rn2 = self._reg(s, ops[1])
            if rn2 in self.addr_regs:
                raise self.refuse(s, f"arithmetic DR on address register {rn2}")
            rhs = self.work_reg(s, ops[1])
        else:
            rhs = self._int_rhs(s, ops[1], "F")
        self.addr_regs.discard(rn)
        self.addr_regs.discard(rn + 1)
        self.cells |= {"PT", "PQ", "PR", "T", "U"}
        abend = self._abend()
        return [
            *self._pack64_signed(even, odd),
            f"           MOVE {rhs} TO HL-U",
            "           IF HL-U = 0",
            f"               {abend}",
            "           END-IF",
            "           DIVIDE HL-PT BY HL-U",
            "               GIVING HL-PQ REMAINDER HL-PR",
            "           IF HL-PQ < -2147483648",
            "              OR HL-PQ > 2147483647",
            f"               {abend}",
            "           END-IF",
            f"           MOVE HL-PR TO {even}",
            f"           MOVE HL-PQ TO {odd}",
        ]

    def _bitwise_reg(self, s: Stmt, ops: list[str]) -> list[str]:
        """N/NR, O/OR, X/XR: 32-bit bitwise AND/OR/XOR on registers, setting CC 0 (zero) or 1 (nonzero)."""
        op = s.op
        if len(ops) != 2:
            raise self.refuse(s, f"{op} {s.operands}")
        rn1 = self._reg(s, ops[0])
        r1 = self.work_reg(s, ops[0])
        if op == "XR" and self._reg(s, ops[1]) == rn1:
            self.addr_regs.discard(rn1)
            return [f"           MOVE 0 TO {r1}"]
        if rn1 in self.addr_regs:
            raise self.refuse(s, f"bitwise {op} on address register {rn1}")
        load_u: list[str]
        if op in ("NR", "OR", "XR"):
            rn2 = self._reg(s, ops[1])
            if rn2 in self.addr_regs:
                raise self.refuse(s, f"bitwise {op} on address register {rn2}")
            r2 = self.work_reg(s, ops[1])
            load_u = [f"           COMPUTE HL-U = FUNCTION MOD({r2}, 4294967296)"]
        else:
            t = ops[1].strip()
            if m := re.fullmatch(r"=F'([+-]?\d+)'", t, re.I):
                val = int(m.group(1))
                if not -2147483648 <= val <= 2147483647:
                    raise self.refuse(s, f"{op} literal {ops[1]} out of range")
                load_u = [f"           MOVE {val & 0xFFFFFFFF} TO HL-U"]
            elif m := re.fullmatch(r"=X'([0-9A-F]{8})'", t, re.I):
                load_u = [f"           MOVE {int(m.group(1), 16)} TO HL-U"]
            else:
                item, disp, length = self.storage(s, t)
                if item.typ == "F" and disp == 0 and length == 4:
                    load_u = [f"           COMPUTE HL-U = FUNCTION MOD({_cobol(item.name)}, 4294967296)"]
                elif item.typ == "X" and not item.doubleword and length >= 4:
                    self.cells |= {"BUF", "N"}
                    load_u = [
                        *self._fetch_n(s, t, 4, "HL-BUF"),
                        "           MOVE HL-BUF(1:1) TO HL-LO",
                        "           COMPUTE HL-U = HL-N * 16777216",
                        "           MOVE HL-BUF(2:1) TO HL-LO",
                        "           COMPUTE HL-U = HL-U + HL-N * 65536",
                        "           MOVE HL-BUF(3:1) TO HL-LO",
                        "           COMPUTE HL-U = HL-U + HL-N * 256",
                        "           MOVE HL-BUF(4:1) TO HL-LO",
                        "           COMPUTE HL-U = HL-U + HL-N",
                    ]
                else:
                    raise self.refuse(s, f"{op} on {item.name} ({item.typ})")
        self.cells |= {"T", "U", "X", "Y", "I", "L1", "L2"}
        if op in ("N", "NR"):
            cond = "HL-L1 = 1 AND HL-L2 = 1"
        elif op in ("O", "OR"):
            cond = "HL-L1 = 1 OR HL-L2 = 1"
        else:
            cond = "HL-L1 NOT = HL-L2"
        return [
            f"           COMPUTE HL-T = FUNCTION MOD({r1}, 4294967296)",
            *load_u,
            "           MOVE 0 TO HL-X",
            "           MOVE 1 TO HL-Y",
            "           PERFORM VARYING HL-I FROM 1 BY 1 UNTIL HL-I > 32",
            "               DIVIDE HL-T BY 2 GIVING HL-T REMAINDER HL-L1",
            "               DIVIDE HL-U BY 2 GIVING HL-U REMAINDER HL-L2",
            f"               IF {cond}",
            "                   ADD HL-Y TO HL-X",
            "               END-IF",
            "               MULTIPLY 2 BY HL-Y",
            "           END-PERFORM",
            *self._wrap32(r1, "HL-X"),
        ]

    def _bxh_bxle(self, s: Stmt, ops: list[str]) -> list[str]:
        """BXH/BXLE R1,R3,target: R1 += R3 (32-bit wrap), branch if R1 > or <= original R[R3|1]; CC unchanged."""
        if len(ops) != 3:
            raise self.refuse(s, f"{s.op} {s.operands}")
        r1n, r3n = self._reg(s, ops[0]), self._reg(s, ops[1])
        cmp_n = r3n | 1
        if r1n in self.addr_regs or r3n in self.addr_regs or cmp_n in self.addr_regs:
            raise self.refuse(s, f"{s.op} on address register ({s.operands})")
        r1 = self.work_reg(s, ops[0])
        r3 = self.work_reg(s, ops[1])
        rc = self.work_reg(s, str(cmp_n))
        tgt = self.target(s, ops[2])
        self.cells.add("T")
        rel = ">" if s.op == "BXH" else "<="
        return [
            f"           MOVE {rc} TO HL-T",
            *self._wrap32(r1, f"{r1} + {r3}"),
            f"           IF {r1} {rel} HL-T",
            f"               GO TO {tgt}",
            "           END-IF",
        ]

    def _shift_count(self, s: Stmt, text: str) -> tuple[int | None, list[str]]:
        """Parse RS shift count `k` or `d(Rb)` -> `(imm, [])` or `(None, lines setting HL-K in 0..63)`."""
        t = text.strip()
        n = self._number(t)
        if n is not None:
            if not 0 <= n <= 4095:
                raise self.refuse(s, f"{s.op} shift count {text}")
            return n & 63, []
        m = _DYN.fullmatch(t)
        if m and m.group(3) is None:
            d_txt, b_txt = m.group(1).strip(), m.group(2).strip()
            disp = 0 if not d_txt else self._number(d_txt)
            if disp is not None and 0 <= disp <= 4095:
                bn = self._reg(s, b_txt)
                if bn == 0:
                    return disp & 63, []
                if bn in self.addr_regs:
                    raise self.refuse(s, f"{s.op} shift count uses address register {bn}")
                breg = self.work_reg(s, b_txt)
                self.cells.add("K")
                plus = f" + {disp}" if disp else ""
                return None, [f"           COMPUTE HL-K = FUNCTION MOD({breg}{plus}, 64)"]
        raise self.refuse(s, f"{s.op} {s.operands} (unsupported shift count)")

    def _shift(self, s: Stmt, ops: list[str]) -> list[str]:
        """SLL/SRL/SLA/SRA (32-bit) and SLDL/SRDL/SLDA/SRDA (64-bit even/odd pair): POPS Chapter 7."""
        op = s.op
        if len(ops) != 2:
            raise self.refuse(s, f"{op} {s.operands}")
        rn = self._reg(s, ops[0])
        if rn in self.addr_regs:
            raise self.refuse(s, f"shift {op} on address register {rn}")
        reg = self.work_reg(s, ops[0])
        k, k_lines = self._shift_count(s, ops[1])
        wrap = self._wrap32

        if op == "SLL":
            if k is not None:
                if k == 0:
                    return []
                if k >= 32:
                    return [f"           MOVE 0 TO {reg}"]
                self.cells.add("T")
                return [
                    f"           COMPUTE HL-T = FUNCTION MOD({reg}, {2 ** (32 - k)}) * {2**k}",
                    *wrap(reg, "HL-T"),
                ]
            self.cells |= {"K", "I", "T"}
            return [
                *k_lines,
                "           IF HL-K >= 32",
                f"               MOVE 0 TO {reg}",
                "           ELSE",
                f"               COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)",
                "               PERFORM VARYING HL-I FROM 1 BY 1",
                "                 UNTIL HL-I > HL-K",
                "                   COMPUTE HL-T =",
                "                       FUNCTION MOD(HL-T * 2, 4294967296)",
                "               END-PERFORM",
                *wrap(reg, "HL-T"),
                "           END-IF",
            ]

        if op == "SRL":
            if k is not None:
                if k == 0:
                    return []
                if k >= 32:
                    return [f"           MOVE 0 TO {reg}"]
                self.cells |= {"T", "U"}
                return [
                    f"           COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)",
                    f"           DIVIDE HL-T BY {2**k} GIVING HL-U",
                    f"           MOVE HL-U TO {reg}",
                ]
            self.cells |= {"K", "I", "T"}
            return [
                *k_lines,
                "           IF HL-K >= 32",
                f"               MOVE 0 TO {reg}",
                "           ELSE",
                "               IF HL-K > 0",
                f"                   COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)",
                "                   PERFORM VARYING HL-I FROM 1 BY 1",
                "                     UNTIL HL-I > HL-K",
                "                       DIVIDE HL-T BY 2 GIVING HL-T",
                "                   END-PERFORM",
                f"                   MOVE HL-T TO {reg}",
                "               END-IF",
                "           END-IF",
            ]

        if op == "SRA":
            if k is not None:
                if k == 0:
                    return []
                if k >= 31:
                    return [
                        f"           IF {reg} < 0",
                        f"               MOVE -1 TO {reg}",
                        "           ELSE",
                        f"               MOVE 0 TO {reg}",
                        "           END-IF",
                    ]
                self.cells |= {"T", "U"}
                return [
                    f"           DIVIDE {reg} BY {2**k} GIVING HL-T REMAINDER HL-U",
                    "           IF HL-U < 0",
                    "               SUBTRACT 1 FROM HL-T",
                    "           END-IF",
                    f"           MOVE HL-T TO {reg}",
                ]
            self.cells |= {"K", "I", "T", "U"}
            return [
                *k_lines,
                "           IF HL-K >= 31",
                f"               IF {reg} < 0",
                f"                   MOVE -1 TO {reg}",
                "               ELSE",
                f"                   MOVE 0 TO {reg}",
                "               END-IF",
                "           ELSE",
                f"               MOVE {reg} TO HL-T",
                "               PERFORM VARYING HL-I FROM 1 BY 1",
                "                 UNTIL HL-I > HL-K",
                "                   DIVIDE HL-T BY 2",
                "                       GIVING HL-T REMAINDER HL-U",
                "                   IF HL-U < 0",
                "                       SUBTRACT 1 FROM HL-T",
                "                   END-IF",
                "               END-PERFORM",
                f"               MOVE HL-T TO {reg}",
                "           END-IF",
            ]

        if op == "SLA":
            self.cells |= {"K", "I", "T", "L1", "L2", "OV", "CC"}
            k_setup = (
                [f"           MOVE {min(k, 32)} TO HL-K"]
                if k is not None
                else [*k_lines, "           IF HL-K > 32", "               MOVE 32 TO HL-K", "           END-IF"]
            )
            return [
                *k_setup,
                "           MOVE 0 TO HL-OV",
                f"           IF {reg} < 0",
                "               MOVE 1 TO HL-L1",
                f"               COMPUTE HL-T = {reg} + 2147483648",
                "           ELSE",
                "               MOVE 0 TO HL-L1",
                f"               MOVE {reg} TO HL-T",
                "           END-IF",
                "           PERFORM VARYING HL-I FROM 1 BY 1 UNTIL HL-I > HL-K",
                "               IF HL-T >= 1073741824",
                "                   MOVE 1 TO HL-L2",
                "                   SUBTRACT 1073741824 FROM HL-T",
                "               ELSE",
                "                   MOVE 0 TO HL-L2",
                "               END-IF",
                "               IF HL-L2 NOT = HL-L1",
                "                   MOVE 1 TO HL-OV",
                "               END-IF",
                "               MULTIPLY 2 BY HL-T",
                "           END-PERFORM",
                "           IF HL-L1 = 1",
                f"               COMPUTE {reg} = HL-T - 2147483648",
                "           ELSE",
                f"               MOVE HL-T TO {reg}",
                "           END-IF",
                "           IF HL-OV = 1",
                "               MOVE 3 TO HL-CC",
                "           ELSE",
                f"               IF {reg} = 0",
                "                   MOVE 0 TO HL-CC",
                "               ELSE",
                f"                   IF {reg} < 0",
                "                       MOVE 1 TO HL-CC",
                "                   ELSE",
                "                       MOVE 2 TO HL-CC",
                "                   END-IF",
                "               END-IF",
                "           END-IF",
            ]

        # Double shifts: SLDL, SRDL, SRDA, SLDA require an even/odd register pair
        if rn % 2 or rn + 1 in self.entry_regs:
            raise self.refuse(s, f"{op} on {ops[0]}: not an even register with a free odd partner")
        if rn + 1 in self.addr_regs:
            raise self.refuse(s, f"shift {op} on address register {rn + 1}")
        odd = self.work_reg(s, str(rn + 1))

        if op == "SLDL":
            if k is not None and 0 < k < 32:
                self.cells |= {"T", "U", "X", "Y"}
                m, f = 2 ** (32 - k), 2**k
                return [
                    f"           COMPUTE HL-U = FUNCTION MOD({reg}, 4294967296)",
                    f"           COMPUTE HL-T = FUNCTION MOD({odd}, 4294967296)",
                    f"           DIVIDE HL-T BY {m} GIVING HL-X REMAINDER HL-Y",
                    f"           COMPUTE HL-U = FUNCTION MOD(HL-U, {m}) * {f} + HL-X",
                    f"           COMPUTE HL-T = HL-Y * {f}",
                    *wrap(reg, "HL-U"),
                    *wrap(odd, "HL-T"),
                ]
            if k == 0:
                return []
            if k is not None and 32 <= k <= 63:
                sub_k = k - 32
                if sub_k == 0:
                    return [f"           MOVE {odd} TO {reg}", f"           MOVE 0 TO {odd}"]
                self.cells.add("T")
                return [
                    f"           COMPUTE HL-T = FUNCTION MOD({odd}, {2 ** (32 - sub_k)}) * {2**sub_k}",
                    *wrap(reg, "HL-T"),
                    f"           MOVE 0 TO {odd}",
                ]
            self.cells |= {"K", "I", "T", "U", "PT", "PQ", "PR"}
            return [
                *k_lines,
                f"           COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)",
                f"           COMPUTE HL-U = FUNCTION MOD({odd}, 4294967296)",
                "           COMPUTE HL-PT = HL-T * 4294967296 + HL-U",
                "           MOVE 2147483648 TO HL-PQ",
                "           MULTIPLY 2147483648 BY HL-PQ",
                "           MULTIPLY 2 BY HL-PQ",
                "           PERFORM VARYING HL-I FROM 1 BY 1 UNTIL HL-I > HL-K",
                "               IF HL-PT >= HL-PQ",
                "                   SUBTRACT HL-PQ FROM HL-PT",
                "               END-IF",
                "               MULTIPLY 2 BY HL-PT",
                "           END-PERFORM",
                "           DIVIDE HL-PT BY 4294967296",
                "               GIVING HL-PQ REMAINDER HL-PR",
                "           IF HL-PQ >= 2147483648",
                f"               COMPUTE {reg} = HL-PQ - 4294967296",
                "           ELSE",
                f"               MOVE HL-PQ TO {reg}",
                "           END-IF",
                "           IF HL-PR >= 2147483648",
                f"               COMPUTE {odd} = HL-PR - 4294967296",
                "           ELSE",
                f"               MOVE HL-PR TO {odd}",
                "           END-IF",
            ]

        if op == "SRDL":
            if k == 0:
                return []
            if k is not None and k >= 32:
                sub_k = k - 32
                if sub_k == 0:
                    return [f"           MOVE {reg} TO {odd}", f"           MOVE 0 TO {reg}"]
                self.cells |= {"T", "U"}
                return [
                    f"           COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)",
                    f"           DIVIDE HL-T BY {2**sub_k} GIVING HL-U",
                    f"           MOVE 0 TO {reg}",
                    f"           MOVE HL-U TO {odd}",
                ]
            self.cells |= {"T", "U", "PT", "PQ", "PR"}
            shift_lines: list[str]
            if k is not None:
                shift_lines = [f"           DIVIDE HL-PT BY {2**k} GIVING HL-PT"]
            else:
                self.cells |= {"K", "I"}
                shift_lines = [
                    *k_lines,
                    "           PERFORM VARYING HL-I FROM 1 BY 1 UNTIL HL-I > HL-K",
                    "               DIVIDE HL-PT BY 2 GIVING HL-PT",
                    "           END-PERFORM",
                ]
            return [
                f"           COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)",
                f"           COMPUTE HL-U = FUNCTION MOD({odd}, 4294967296)",
                "           COMPUTE HL-PT = HL-T * 4294967296 + HL-U",
                *shift_lines,
                "           DIVIDE HL-PT BY 4294967296",
                "               GIVING HL-PQ REMAINDER HL-PR",
                "           IF HL-PQ >= 2147483648",
                f"               COMPUTE {reg} = HL-PQ - 4294967296",
                "           ELSE",
                f"               MOVE HL-PQ TO {reg}",
                "           END-IF",
                "           IF HL-PR >= 2147483648",
                f"               COMPUTE {odd} = HL-PR - 4294967296",
                "           ELSE",
                f"               MOVE HL-PR TO {odd}",
                "           END-IF",
            ]

        if op == "SRDA":
            self.cells |= {"PT", "PQ", "PR", "T", "CC"}
            body: list[str] = self._pack64_signed(reg, odd)
            if k is not None:
                if k == 63:
                    body += [
                        "           IF HL-PT < 0",
                        "               MOVE -1 TO HL-PT",
                        "           ELSE",
                        "               MOVE 0 TO HL-PT",
                        "           END-IF",
                    ]
                elif k == 32:
                    body += [f"           MOVE {reg} TO HL-PT"]
                elif 1 <= k <= 31:
                    body += [
                        f"           DIVIDE HL-PT BY {2**k}",
                        "               GIVING HL-PQ REMAINDER HL-PR",
                        "           IF HL-PR < 0",
                        "               SUBTRACT 1 FROM HL-PQ",
                        "           END-IF",
                        "           MOVE HL-PQ TO HL-PT",
                    ]
                elif 33 <= k <= 62:
                    body += [
                        f"           MOVE {reg} TO HL-PT",
                        f"           DIVIDE HL-PT BY {2 ** (k - 32)}",
                        "               GIVING HL-PQ REMAINDER HL-PR",
                        "           IF HL-PR < 0",
                        "               SUBTRACT 1 FROM HL-PQ",
                        "           END-IF",
                        "           MOVE HL-PQ TO HL-PT",
                    ]
            else:
                self.cells |= {"K", "I"}
                body += [
                    *k_lines,
                    "           IF HL-K >= 63",
                    "               IF HL-PT < 0",
                    "                   MOVE -1 TO HL-PT",
                    "               ELSE",
                    "                   MOVE 0 TO HL-PT",
                    "               END-IF",
                    "           ELSE",
                    "               PERFORM VARYING HL-I FROM 1 BY 1",
                    "                 UNTIL HL-I > HL-K",
                    "                   DIVIDE HL-PT BY 2",
                    "                       GIVING HL-PQ REMAINDER HL-PR",
                    "                   IF HL-PR < 0",
                    "                       SUBTRACT 1 FROM HL-PQ",
                    "                   END-IF",
                    "                   MOVE HL-PQ TO HL-PT",
                    "               END-PERFORM",
                    "           END-IF",
                ]
            return [
                *body,
                "           IF HL-PT = 0",
                "               MOVE 0 TO HL-CC",
                "           ELSE",
                "               IF HL-PT < 0",
                "                   MOVE 1 TO HL-CC",
                "               ELSE",
                "                   MOVE 2 TO HL-CC",
                "               END-IF",
                "           END-IF",
                *self._unpack64_signed(reg, odd),
            ]

        # SLDA: 64-bit signed arithmetic left shift with overflow CC 3
        self.cells |= {"K", "I", "T", "U", "L1", "L2", "OV", "CC", "PT", "PQ", "PR"}
        k_setup = [f"           MOVE {k} TO HL-K"] if k is not None else k_lines
        return [
            *k_setup,
            "           MOVE 0 TO HL-OV",
            f"           IF {reg} < 0",
            "               MOVE 1 TO HL-L1",
            f"               COMPUTE HL-T = {reg} + 2147483648",
            "           ELSE",
            "               MOVE 0 TO HL-L1",
            f"               MOVE {reg} TO HL-T",
            "           END-IF",
            f"           IF {odd} < 0",
            f"               COMPUTE HL-U = {odd} + 4294967296",
            "           ELSE",
            f"               MOVE {odd} TO HL-U",
            "           END-IF",
            "           COMPUTE HL-PT = HL-T * 4294967296 + HL-U",
            "           MOVE 2147483648 TO HL-PQ",
            "           MULTIPLY 2147483648 BY HL-PQ",
            "           PERFORM VARYING HL-I FROM 1 BY 1 UNTIL HL-I > HL-K",
            "               IF HL-PT >= HL-PQ",
            "                   MOVE 1 TO HL-L2",
            "                   SUBTRACT HL-PQ FROM HL-PT",
            "               ELSE",
            "                   MOVE 0 TO HL-L2",
            "               END-IF",
            "               IF HL-L2 NOT = HL-L1",
            "                   MOVE 1 TO HL-OV",
            "               END-IF",
            "               MULTIPLY 2 BY HL-PT",
            "           END-PERFORM",
            "           IF HL-L1 = 1",
            "               COMPUTE HL-PT = HL-PT - HL-PQ - HL-PQ",
            "           END-IF",
            "           IF HL-OV = 1",
            "               MOVE 3 TO HL-CC",
            "           ELSE",
            "               IF HL-PT = 0",
            "                   MOVE 0 TO HL-CC",
            "               ELSE",
            "                   IF HL-PT < 0",
            "                       MOVE 1 TO HL-CC",
            "                   ELSE",
            "                       MOVE 2 TO HL-CC",
            "                   END-IF",
            "               END-IF",
            "           END-IF",
            *self._unpack64_signed(reg, odd),
        ]

    def _reg_to_buf(self, reg: str) -> list[str]:
        """Unpack 32-bit register `reg` into big-endian bytes HL-BUF(1:4)."""
        self.cells |= {"T", "U", "X", "BUF", "N"}
        lines = [f"           COMPUTE HL-T = FUNCTION MOD({reg}, 4294967296)"]
        for pos, (src, dst) in zip((4, 3, 2), (("T", "U"), ("U", "T"), ("T", "U")), strict=True):
            lines += [
                f"           DIVIDE HL-{src} BY 256 GIVING HL-{dst} REMAINDER HL-X",
                "           MOVE HL-X TO HL-N",
                f"           MOVE HL-LO TO HL-BUF({pos}:1)",
            ]
        return [*lines, "           MOVE HL-U TO HL-N", "           MOVE HL-LO TO HL-BUF(1:1)"]

    def _buf_to_reg(self, reg: str) -> list[str]:
        """Pack big-endian bytes HL-BUF(1:4) into signed 32-bit register `reg`."""
        self.cells |= {"T", "BUF", "N"}
        return [
            "           MOVE HL-BUF(1:1) TO HL-LO",
            "           COMPUTE HL-T = HL-N * 16777216",
            "           MOVE HL-BUF(2:1) TO HL-LO",
            "           COMPUTE HL-T = HL-T + HL-N * 65536",
            "           MOVE HL-BUF(3:1) TO HL-LO",
            "           COMPUTE HL-T = HL-T + HL-N * 256",
            "           MOVE HL-BUF(4:1) TO HL-LO",
            "           COMPUTE HL-T = HL-T + HL-N",
            *self._wrap32(reg, "HL-T"),
        ]

    def _fetch_n(self, s: Stmt, text: str, n: int, dst: str) -> list[str]:
        """Fetch `n` consecutive bytes (1..4) from `text` into `dst(1:n)`."""
        op = self.operand(s, text, False)
        if op is None:
            item, disp, length = self.storage(s, text)
            if length < n:
                raise self.refuse(s, f"fetch of {n} bytes from {text}")
            self._plain(s, item)
            return [f"           MOVE {self.ref(item, disp, n)}", f"             TO {dst}(1:{n})"]
        if op[0] == "idx":
            raise self.refuse(s, f"indexed fetch in {s.op} {s.operands}")
        return [
            *self._locate(op[1], op[2]),
            *self._switch(n, False, lambda r: [f"MOVE {r}(HL-OF + 1:{n})", f"  TO {dst}(1:{n})"]),
        ]

    def _fetch_dyn_byte(self, rg_cell: str, of_cell: str, dst_byte: str, indent: int = 11) -> list[str]:
        """Emit EVALUATE `rg_cell` reading 1 byte at `of_cell` into `dst_byte` (abend if OOB)."""
        p = " " * indent
        abend = self._abend()
        out = [f"{p}EVALUATE {rg_cell}"]
        for r in self.regions.values():
            if r.length < 1:
                continue
            out += [
                f"{p}  WHEN {r.id}",
                f"{p}    IF {of_cell} < 0 OR {of_cell} >= {r.length}",
                f"{p}      {abend}",
                f"{p}    ELSE",
                f"{p}      MOVE {r.cobol}({of_cell} + 1:1)",
                f"{p}        TO {dst_byte}",
                f"{p}    END-IF",
            ]
        return [*out, f"{p}  WHEN OTHER", f"{p}    {abend}", f"{p}END-EVALUATE"]

    def _store_dyn_byte(self, rg_cell: str, of_cell: str, src_byte: str, indent: int = 11) -> list[str]:
        """Emit EVALUATE `rg_cell` storing `src_byte` at `of_cell` (abend if OOB or read-only)."""
        p = " " * indent
        abend = self._abend()
        out = [f"{p}EVALUATE {rg_cell}"]
        for r in self.regions.values():
            if r.length < 1 or not r.writable:
                continue
            out += [
                f"{p}  WHEN {r.id}",
                f"{p}    IF {of_cell} < 0 OR {of_cell} >= {r.length}",
                f"{p}      {abend}",
                f"{p}    ELSE",
                f"{p}      MOVE {src_byte}",
                f"{p}        TO {r.cobol}({of_cell} + 1:1)",
                f"{p}    END-IF",
            ]
        return [*out, f"{p}  WHEN OTHER", f"{p}    {abend}", f"{p}END-EVALUATE"]

    def _stcm(self, s: Stmt, ops: list[str]) -> list[str]:
        """STCM Rn,mask,d(b): the bytes of the register the mask picks (bit 8 the high byte), stored side by side."""
        if len(ops) != 3:
            raise self.refuse(s, f"STCM {s.operands}")
        reg, mask = self.work_reg(s, ops[0]), self._mask(ops[1])
        if mask is None or mask == 0:
            raise self.refuse(s, f"STCM mask {ops[1]}")
        picked = [i for i in range(4) if mask & (8 >> i)]
        self.cells.add("OUT")
        lines = self._reg_to_buf(reg)
        lines += [f"           MOVE HL-BUF({i + 1}:1) TO HL-OUT({j + 1}:1)" for j, i in enumerate(picked)]
        return [*lines, *self._store(s, ops[2], len(picked), f"HL-OUT(1:{len(picked)})")]

    def _icm(self, s: Stmt, ops: list[str]) -> list[str]:
        """ICM Rn,mask,op2: insert masked bytes into Rn and set CC (0=all zero/mask 0, 1=first bit 1, 2=first bit 0)."""
        if len(ops) != 3:
            raise self.refuse(s, f"ICM {s.operands}")
        rn = self._reg(s, ops[0])
        reg = self.work_reg(s, ops[0])
        mask = self._mask(ops[1])
        if mask is None:
            raise self.refuse(s, f"ICM mask {ops[1]}")
        self.cells.add("CC")
        if mask == 0:
            if self.operand(s, ops[2], False) is None:
                item, _, _ = self.storage(s, ops[2])
                self._plain(s, item)
            return ["           MOVE 0 TO HL-CC"]
        picked = [i for i in range(4) if mask & (8 >> i)]
        k = len(picked)
        self.addr_regs.discard(rn)
        self.cells |= {"BUF", "OUT", "T", "U", "X", "N", "CC"}
        lines = self._fetch_n(s, ops[2], k, "HL-OUT")
        lines += [
            "           MOVE HL-OUT(1:1) TO HL-LO",
            f"           IF HL-OUT(1:{k}) = LOW-VALUES",
            "               MOVE 0 TO HL-CC",
            "           ELSE",
            "               IF HL-N >= 128",
            "                   MOVE 1 TO HL-CC",
            "               ELSE",
            "                   MOVE 2 TO HL-CC",
            "               END-IF",
            "           END-IF",
        ]
        if mask != 15:
            lines += self._reg_to_buf(reg)
        lines += [f"           MOVE HL-OUT({j + 1}:1) TO HL-BUF({i + 1}:1)" for j, i in enumerate(picked)]
        return [*lines, *self._buf_to_reg(reg)]

    def _clm(self, s: Stmt, ops: list[str]) -> list[str]:
        """CLM Rn,mask,op2: unsigned byte comparison of masked register bytes against storage -> HL-CC (0, 1, 2)."""
        if len(ops) != 3:
            raise self.refuse(s, f"CLM {s.operands}")
        reg = self.work_reg(s, ops[0])
        mask = self._mask(ops[1])
        if mask is None:
            raise self.refuse(s, f"CLM mask {ops[1]}")
        self.cells.add("CC")
        if mask == 0:
            if self.operand(s, ops[2], False) is None:
                item, _, _ = self.storage(s, ops[2])
                self._plain(s, item)
            return ["           MOVE 0 TO HL-CC"]
        picked = [i for i in range(4) if mask & (8 >> i)]
        k = len(picked)
        self.cells |= {"BUF", "OUT", "T", "U", "X", "N", "CC"}
        lines = self._reg_to_buf(reg)
        lines += [f"           MOVE HL-BUF({i + 1}:1) TO HL-BUF({j + 1}:1)" for j, i in enumerate(picked)]
        lines += self._fetch_n(s, ops[2], k, "HL-OUT")
        lines += [
            f"           IF HL-BUF(1:{k}) = HL-OUT(1:{k})",
            "               MOVE 0 TO HL-CC",
            "           ELSE",
            f"               IF HL-BUF(1:{k}) < HL-OUT(1:{k})",
            "                   MOVE 1 TO HL-CC",
            "               ELSE",
            "                   MOVE 2 TO HL-CC",
            "               END-IF",
            "           END-IF",
        ]
        return lines

    def _trt(
        self,
        s: Stmt,
        ops: list[str],
        len_lines: list[str] | None = None,
        static_override: tuple[Item, int] | None = None,
    ) -> list[str]:
        """TRT op1,table: scan bytes left to right via 256-byte table; first nonzero -> R1=addr, R2[lo]=fn, CC=1/2."""
        if len(ops) != 2:
            raise self.refuse(s, f"TRT {s.operands}")
        self.work_reg(s, "1")
        self.work_reg(s, "2")
        self.addr_regs.add(1)
        table, tdisp, _ = self.storage(s, ops[1])
        _, tcob, toff, tlen, _w = self._unit(s, table)
        if tlen < toff + tdisp + 256:
            raise self.refuse(s, f"TRT table {table.name} shorter than 256 bytes")
        self.cells |= {"I", "L1", "CC", "B", "N"}
        pick = f"MOVE {tcob}(HL-N + {toff + tdisp + 1}:1)"

        def scan_body(cob: str, base_expr: str, addr_base: str, indent: int) -> list[str]:
            p = " " * indent
            return [
                f"{p}PERFORM VARYING HL-I FROM 0 BY 1",
                f"{p}  UNTIL HL-I >= HL-L1 OR HL-CC NOT = 0",
                f"{p}  MOVE {cob}({base_expr} + HL-I:1)",
                f"{p}    TO HL-LO",
                f"{p}  {pick}",
                f"{p}    TO HL-B",
                f"{p}  IF HL-B NOT = LOW-VALUE",
                f"{p}    MOVE HL-B TO HL-LO",
                f"{p}    COMPUTE HL-R2 = HL-R2",
                f"{p}      - FUNCTION MOD(HL-R2, 256) + HL-N",
                f"{p}    COMPUTE HL-R1 =",
                f"{p}      {addr_base} + HL-I",
                f"{p}    IF HL-I = HL-L1 - 1",
                f"{p}      MOVE 2 TO HL-CC",
                f"{p}    ELSE",
                f"{p}      MOVE 1 TO HL-CC",
                f"{p}    END-IF",
                f"{p}  END-IF",
                f"{p}END-PERFORM",
            ]

        if static_override is not None:
            item, disp = static_override
            self._plain(s, item)
            region, roff = self.region(s, item)
            avail = item.length - disp
            if len_lines is None:
                raise self.refuse(s, f"TRT {s.operands}")
            return [
                "           MOVE 0 TO HL-CC",
                *len_lines,
                f"           IF HL-L1 > {avail}",
                f"               {self._abend()}",
                "           END-IF",
                *scan_body(region.cobol, str(roff + disp + 1), str(region.id * _SPAN + roff + disp), 11),
            ]
        dst = self.operand(s, ops[0], True)
        if dst is None:
            item, disp, n = self.storage(s, ops[0])
            self._plain(s, item)
            if not 1 <= n <= 256:
                raise self.refuse(s, f"TRT length {n}")
            region, roff = self.region(s, item)
            return [
                "           MOVE 0 TO HL-CC",
                f"           MOVE {n} TO HL-L1",
                *scan_body(region.cobol, str(roff + disp + 1), str(region.id * _SPAN + roff + disp), 11),
            ]
        if dst[0] == "idx":
            raise self.refuse(s, f"TRT {s.operands}")
        if len_lines is None:
            n = dst[3] or 1
            if not 1 <= n <= 256:
                raise self.refuse(s, f"TRT length {n}")
            len_setup = [f"           MOVE {n} TO HL-L1"]
        else:
            len_setup = len_lines
        abend = self._abend()
        out = ["           MOVE 0 TO HL-CC", *len_setup, *self._locate(dst[1], dst[2]), "           EVALUATE HL-RG"]
        for r in self.regions.values():
            if r.length < 1:
                continue
            out += [
                f"             WHEN {r.id}",
                f"               IF HL-OF < 0 OR HL-OF + HL-L1 > {r.length}",
                f"                 {abend}",
                "               ELSE",
                *scan_body(r.cobol, "HL-OF + 1", f"{r.id * _SPAN} + HL-OF", 17),
                "               END-IF",
            ]
        return [*out, "             WHEN OTHER", f"               {abend}", "           END-EVALUATE"]

    def _mvcl(self, s: Stmt, ops: list[str]) -> list[str]:
        """MVCL Re1,Re2: move long with pad byte and destructive-overlap CC 3 check (POPS Chapter 7)."""
        if len(ops) != 2:
            raise self.refuse(s, f"MVCL {s.operands}")
        e1, e2 = self._reg(s, ops[0]), self._reg(s, ops[1])
        if e1 % 2 or e2 % 2:
            raise self.refuse(s, f"MVCL {s.operands} (requires even registers)")
        r1a, r1l = self.work_reg(s, str(e1)), self.work_reg(s, str(e1 + 1))
        r2a, r2l = self.work_reg(s, str(e2)), self.work_reg(s, str(e2 + 1))
        self.cells |= {"RG", "OF", "RG2", "OF2", "L1", "L2", "K", "I", "B", "PAD", "CC", "T", "N"}
        lines = [
            f"           DIVIDE {r1a} BY {_SPAN} GIVING HL-RG REMAINDER HL-OF",
            f"           COMPUTE HL-L1 = FUNCTION MOD({r1l}, 16777216)",
            f"           DIVIDE {r2a} BY {_SPAN} GIVING HL-RG2 REMAINDER HL-OF2",
            f"           COMPUTE HL-L2 = FUNCTION MOD({r2l}, 16777216)",
            f"           COMPUTE HL-T = FUNCTION MOD({r2l}, 4294967296)",
            "           DIVIDE HL-T BY 16777216 GIVING HL-N",
            "           MOVE HL-LO TO HL-PAD",
            "           IF HL-L1 < HL-L2",
            "               MOVE HL-L1 TO HL-K",
            "           ELSE",
            "               MOVE HL-L2 TO HL-K",
            "           END-IF",
            "           IF HL-RG = HL-RG2 AND HL-K > 0",
            "              AND HL-OF > HL-OF2 AND HL-OF < HL-OF2 + HL-K",
            "               MOVE 3 TO HL-CC",
            "           ELSE",
            "               IF HL-L1 = HL-L2",
            "                   MOVE 0 TO HL-CC",
            "               ELSE",
            "                   IF HL-L1 < HL-L2",
            "                       MOVE 1 TO HL-CC",
            "                   ELSE",
            "                       MOVE 2 TO HL-CC",
            "                   END-IF",
            "               END-IF",
            "               PERFORM VARYING HL-I FROM 0 BY 1",
            "                 UNTIL HL-I >= HL-L1",
            "                 IF HL-I < HL-L2",
            *self._fetch_dyn_byte("HL-RG2", "HL-OF2", "HL-B", 19),
            "                   ADD 1 TO HL-OF2",
            "                 ELSE",
            "                   MOVE HL-PAD TO HL-B",
            "                 END-IF",
            *self._store_dyn_byte("HL-RG", "HL-OF", "HL-B", 17),
            "                 ADD 1 TO HL-OF",
            "               END-PERFORM",
            "               IF HL-L1 > 0",
            f"                   COMPUTE {r1a} = {r1a} + HL-L1",
            "               END-IF",
            f"               MOVE 0 TO {r1l}",
        ]
        if e2 != e1:
            lines += [
                "               IF HL-K > 0",
                f"                   COMPUTE {r2a} = {r2a} + HL-K",
                f"                   COMPUTE {r2l} = {r2l} - HL-K",
                "               END-IF",
            ]
        return [*lines, "           END-IF"]

    def _clcl(self, s: Stmt, ops: list[str]) -> list[str]:
        """CLCL Re1,Re2: compare logical long with pad byte -> HL-CC (0, 1, 2) and register advance (POPS Ch. 7)."""
        if len(ops) != 2:
            raise self.refuse(s, f"CLCL {s.operands}")
        e1, e2 = self._reg(s, ops[0]), self._reg(s, ops[1])
        if e1 % 2 or e2 % 2:
            raise self.refuse(s, f"CLCL {s.operands} (requires even registers)")
        r1a, r1l = self.work_reg(s, str(e1)), self.work_reg(s, str(e1 + 1))
        r2a, r2l = self.work_reg(s, str(e2)), self.work_reg(s, str(e2 + 1))
        self.cells |= {"RG", "OF", "RG2", "OF2", "L1", "L2", "K", "I", "B", "B2", "PAD", "CC", "T", "N"}
        lines = [
            f"           DIVIDE {r1a} BY {_SPAN} GIVING HL-RG REMAINDER HL-OF",
            f"           COMPUTE HL-L1 = FUNCTION MOD({r1l}, 16777216)",
            f"           DIVIDE {r2a} BY {_SPAN} GIVING HL-RG2 REMAINDER HL-OF2",
            f"           COMPUTE HL-L2 = FUNCTION MOD({r2l}, 16777216)",
            f"           COMPUTE HL-T = FUNCTION MOD({r2l}, 4294967296)",
            "           DIVIDE HL-T BY 16777216 GIVING HL-N",
            "           MOVE HL-LO TO HL-PAD",
            "           IF HL-L1 > HL-L2",
            "               MOVE HL-L1 TO HL-K",
            "           ELSE",
            "               MOVE HL-L2 TO HL-K",
            "           END-IF",
            "           MOVE 0 TO HL-CC",
            "           PERFORM VARYING HL-I FROM 0 BY 1",
            "             UNTIL HL-I >= HL-K OR HL-CC NOT = 0",
            "             IF HL-I < HL-L1",
            *self._fetch_dyn_byte("HL-RG", "HL-OF", "HL-B", 15),
            "             ELSE",
            "               MOVE HL-PAD TO HL-B",
            "             END-IF",
            "             IF HL-I < HL-L2",
            *self._fetch_dyn_byte("HL-RG2", "HL-OF2", "HL-B2", 15),
            "             ELSE",
            "               MOVE HL-PAD TO HL-B2",
            "             END-IF",
            "             IF HL-B NOT = HL-B2",
            "               IF HL-B < HL-B2",
            "                 MOVE 1 TO HL-CC",
            "               ELSE",
            "                 MOVE 2 TO HL-CC",
            "               END-IF",
            "             ELSE",
            "               IF HL-I < HL-L1",
            "                 ADD 1 TO HL-OF",
            "               END-IF",
            "               IF HL-I < HL-L2",
            "                 ADD 1 TO HL-OF2",
            "               END-IF",
            "             END-IF",
            "           END-PERFORM",
            "           IF HL-CC = 0",
            "               MOVE HL-L1 TO HL-T",
            "               MOVE HL-L2 TO HL-U",
            "           ELSE",
            "               COMPUTE HL-K = HL-I - 1",
            "               IF HL-K < HL-L1",
            "                   MOVE HL-K TO HL-T",
            "               ELSE",
            "                   MOVE HL-L1 TO HL-T",
            "               END-IF",
            "               IF HL-K < HL-L2",
            "                   MOVE HL-K TO HL-U",
            "               ELSE",
            "                   MOVE HL-L2 TO HL-U",
            "               END-IF",
            "           END-IF",
            "           IF HL-T > 0",
            f"               COMPUTE {r1a} = {r1a} + HL-T",
            f"               COMPUTE {r1l} = {r1l} - HL-T",
            "           END-IF",
        ]
        self.cells.add("U")
        if e2 != e1:
            lines += [
                "           IF HL-U > 0",
                f"               COMPUTE {r2a} = {r2a} + HL-U",
                f"               COMPUTE {r2l} = {r2l} - HL-U",
                "           END-IF",
            ]
        return lines

    def _parse_ex_ss_op(self, s: Stmt, text: str, r_num: int) -> tuple[str, Any]:
        """Parse an SS operand for EX: returns ('static', (item, disp, explicit_len)) or ('dyn', (cell, disp, len))."""
        dyn = self.operand(s, text, True)
        if dyn is not None:
            if dyn[0] == "idx":
                raise self.refuse(s, f"EX target indexed operand {text}")
            expl = dyn[3]
            if r_num != 0 and expl not in (None, 0, 1):
                raise self.refuse(s, f"EX target {text} (length {expl} must be 0 or 1 for EX)")
            return "dyn", (dyn[1], dyn[2], expl if expl is not None else 1)
        m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+(\d+))?(?:\((\d+)\))?", text.strip(), re.I)
        if not m:
            raise self.refuse(s, f"EX target operand {text}")
        name = m.group(1).upper()
        disp = int(m.group(2) or 0)
        expl = int(m.group(3)) if m.group(3) is not None else None
        base_str = f"{name}+{disp}" if disp else name
        item, _, _ = self.storage(s, base_str)
        if r_num != 0 and expl not in (0, 1):
            raise self.refuse(s, f"EX target {text} (explicit length must be 0 or 1 for EX)")
        return "static", (item, disp, expl if expl is not None else item.length - disp)

    def _ex(self, s: Stmt, ops: list[str]) -> list[str]:
        """EX Rn,TARGET: execute standard variable-length SS idioms (MVC, CLC, TRT, TR, OC, XC, PACK)."""
        if len(ops) != 2:
            raise self.refuse(s, f"EX {s.operands}")
        r_num = self._reg(s, ops[0])
        tname = ops[1].strip().upper()
        tgt = self.ex_targets[tname]
        tops = _args(tgt.operands)
        if len(tops) != 2:
            raise self.refuse(s, f"EX target {tgt.op} {tgt.operands}")
        r_cell = None if r_num == 0 else self.work_reg(s, ops[0])

        def len_lines(default_len: int) -> list[str]:
            self.cells.add("L1")
            if r_cell is None:
                return [f"           MOVE {max(default_len, 1)} TO HL-L1"]
            return [f"           COMPUTE HL-L1 = FUNCTION MOD({r_cell}, 256) + 1"]

        if tgt.op == "TRT":
            kind, info = self._parse_ex_ss_op(tgt, tops[0], r_num)
            if kind == "static":
                item, disp, expl = info
                return self._trt(tgt, tops, len_lines=len_lines(expl), static_override=(item, disp))
            _, _, expl = info
            return self._trt(tgt, tops, len_lines=len_lines(expl))

        if tgt.op == "PACK":
            dst_cobol, dst_item, dd, dl = self._packed_ref(tgt, tops[0], writable=True)
            skind, sinfo = self._parse_ex_ss_op(tgt, tops[1], r_num)
            self.zoned_cells.add(16)
            self.cells |= {"L1", "I"}
            abend = self._abend()
            if r_cell is None:
                _, _, expl = sinfo
                l2 = max(expl, 1)
                if l2 > 16:
                    raise self.refuse(s, f"EX PACK length {l2} > 16")
                setup = [f"           MOVE {l2} TO HL-L1"]
            else:
                setup = [
                    f"           COMPUTE HL-L1 = FUNCTION MOD({r_cell}, 256)",
                    "           IF HL-L1 > 15",
                    f"               {abend}",
                    "           END-IF",
                    "           ADD 1 TO HL-L1",
                ]
            if skind == "static":
                sitem, sdisp, _ = sinfo
                if sitem.typ != "C":
                    raise self.refuse(s, f"EX PACK from {sitem.name} ({sitem.typ})")
                if self._range_overlap(dst_item, dd, dl, sitem, sdisp, sitem.length - sdisp):
                    raise self.refuse(s, "overlapping EX PACK")
                avail = sitem.length - sdisp
                return [
                    *setup,
                    f"           IF HL-L1 > {avail}",
                    f"               {abend}",
                    "           END-IF",
                    "           MOVE ZEROS TO HL-Z16",
                    f"           MOVE {_cobol(sitem.name)}({sdisp + 1}:HL-L1)",
                    "             TO HL-Z16(17 - HL-L1:HL-L1)",
                    f"           MOVE HL-Z16 TO {dst_cobol}",
                ]
            scell, sdisp, _ = sinfo
            self.cells |= {"RG", "OF", "B"}
            return [
                *setup,
                *self._locate(scell, sdisp),
                "           MOVE ZEROS TO HL-Z16",
                "           PERFORM VARYING HL-I FROM 0 BY 1",
                "             UNTIL HL-I >= HL-L1",
                *self._fetch_dyn_byte("HL-RG", "HL-OF", "HL-B", 13),
                "             MOVE HL-B TO HL-Z16(17 - HL-L1 + HL-I:1)",
                "             ADD 1 TO HL-OF",
                "           END-PERFORM",
                f"           MOVE HL-Z16 TO {dst_cobol}",
            ]

        if tgt.op == "TR":
            kind, info = self._parse_ex_ss_op(tgt, tops[0], r_num)
            table, tdisp, _ = self.storage(tgt, tops[1])
            _, tcob, toff, tlen, _w = self._unit(tgt, table)
            if tlen < toff + tdisp + 256:
                raise self.refuse(tgt, f"TR table {table.name} shorter than 256 bytes")
            self.cells |= {"I", "L1", "N", "B"}
            pick = f"MOVE {tcob}(HL-N + {toff + tdisp + 1}:1)"
            if kind == "static":
                item, disp, expl = info
                self._plain(tgt, item)
                self._writable(tgt, item)
                if self._unit(tgt, item)[1] == tcob:
                    raise self.refuse(tgt, "TR over its own table")
                return [
                    *len_lines(expl),
                    f"           IF HL-L1 > {item.length - disp}",
                    f"               {self._abend()}",
                    "           END-IF",
                    "           PERFORM VARYING HL-I FROM 0 BY 1",
                    "             UNTIL HL-I >= HL-L1",
                    f"             MOVE {_cobol(item.name)}({disp + 1} + HL-I:1)",
                    "               TO HL-LO",
                    f"             {pick}",
                    f"               TO {_cobol(item.name)}({disp + 1} + HL-I:1)",
                    "           END-PERFORM",
                ]
            cell, disp, expl = info
            self.cells |= {"RG", "OF"}
            return [
                *len_lines(expl),
                *self._locate(cell, disp),
                "           PERFORM VARYING HL-I FROM 0 BY 1",
                "             UNTIL HL-I >= HL-L1",
                *self._fetch_dyn_byte("HL-RG", "HL-OF", "HL-LO", 13),
                f"             {pick}",
                "               TO HL-B",
                *self._store_dyn_byte("HL-RG", "HL-OF", "HL-B", 13),
                "             ADD 1 TO HL-OF",
                "           END-PERFORM",
            ]

        if tgt.op in ("MVC", "CLC", "OC", "XC"):
            k1, i1 = self._parse_ex_ss_op(tgt, tops[0], r_num)
            d2 = self.operand(tgt, tops[1], True)
            if d2 is not None:
                if d2[0] == "idx":
                    raise self.refuse(tgt, f"EX {tgt.op} indexed operand {tops[1]}")
                k2, i2 = "dyn", (d2[1], d2[2])
            else:
                s2, sd2, _ = self.storage(tgt, tops[1])
                self._plain(tgt, s2)
                k2, i2 = "static", (s2, sd2)

            if k1 == "static":
                it1, d1_off, expl = i1
                self._plain(tgt, it1)
                if tgt.op != "CLC":
                    self._writable(tgt, it1)
                if (
                    k2 == "static"
                    and tgt.op == "MVC"
                    and self._range_overlap(it1, d1_off, it1.length - d1_off, i2[0], i2[1], i2[0].length - i2[1])
                ):
                    raise self.refuse(tgt, "overlapping EX MVC")
                if k2 == "static" and tgt.op == "XC" and (it1, d1_off) == i2:
                    self.cells |= {"I", "L1", "CC"}
                    return [
                        *len_lines(expl),
                        f"           IF HL-L1 > {it1.length - d1_off}",
                        f"               {self._abend()}",
                        "           END-IF",
                        "           MOVE 0 TO HL-CC",
                        "           PERFORM VARYING HL-I FROM 0 BY 1",
                        "             UNTIL HL-I >= HL-L1",
                        "             MOVE LOW-VALUE",
                        f"               TO {_cobol(it1.name)}({d1_off + 1} + HL-I:1)",
                        "           END-PERFORM",
                    ]
            else:
                expl = i1[2]

            self.cells |= {"I", "L1", "B"}
            lines = len_lines(expl)
            if k1 == "static":
                it1, d1_off, _ = i1
                lines += [
                    f"           IF HL-L1 > {it1.length - d1_off}",
                    f"               {self._abend()}",
                    "           END-IF",
                ]
            else:
                lines += self._locate(i1[0], i1[1])
            if k2 == "static":
                it2, d2_off = i2
                lines += [
                    f"           IF HL-L1 > {it2.length - d2_off}",
                    f"               {self._abend()}",
                    "           END-IF",
                ]
            else:
                self.cells |= {"RG2", "OF2"}
                lines += [f"           DIVIDE {i2[0]} BY {_SPAN} GIVING HL-RG2 REMAINDER HL-OF2"]
                if i2[1]:
                    lines += [f"           ADD {i2[1]} TO HL-OF2"]

            def fetch1(dst_b: str, ind: int) -> list[str]:
                p = " " * ind
                if k1 == "static":
                    it1, d1_off, _ = i1
                    return [f"{p}MOVE {_cobol(it1.name)}({d1_off + 1} + HL-I:1)", f"{p}  TO {dst_b}"]
                return self._fetch_dyn_byte("HL-RG", "HL-OF", dst_b, ind)

            def fetch2(dst_b: str, ind: int) -> list[str]:
                p = " " * ind
                if k2 == "static":
                    it2, d2_off = i2
                    return [f"{p}MOVE {_cobol(it2.name)}({d2_off + 1} + HL-I:1)", f"{p}  TO {dst_b}"]
                return self._fetch_dyn_byte("HL-RG2", "HL-OF2", dst_b, ind)

            def store1(src_b: str, ind: int) -> list[str]:
                p = " " * ind
                if k1 == "static":
                    it1, d1_off, _ = i1
                    return [f"{p}MOVE {src_b}", f"{p}  TO {_cobol(it1.name)}({d1_off + 1} + HL-I:1)"]
                return self._store_dyn_byte("HL-RG", "HL-OF", src_b, ind)

            adv = [
                *(["             ADD 1 TO HL-OF"] if k1 == "dyn" else []),
                *(["             ADD 1 TO HL-OF2"] if k2 == "dyn" else []),
            ]

            if tgt.op == "MVC":
                return [
                    *lines,
                    "           PERFORM VARYING HL-I FROM 0 BY 1",
                    "             UNTIL HL-I >= HL-L1",
                    *fetch2("HL-B", 13),
                    *store1("HL-B", 13),
                    *adv,
                    "           END-PERFORM",
                ]
            if tgt.op == "CLC":
                self.cells |= {"B2", "CC"}
                return [
                    *lines,
                    "           MOVE 0 TO HL-CC",
                    "           PERFORM VARYING HL-I FROM 0 BY 1",
                    "             UNTIL HL-I >= HL-L1 OR HL-CC NOT = 0",
                    *fetch1("HL-B", 13),
                    *fetch2("HL-B2", 13),
                    "             IF HL-B NOT = HL-B2",
                    "               IF HL-B < HL-B2",
                    "                 MOVE 1 TO HL-CC",
                    "               ELSE",
                    "                 MOVE 2 TO HL-CC",
                    "               END-IF",
                    "             END-IF",
                    *adv,
                    "           END-PERFORM",
                ]
            # OC / XC byte-by-byte bitwise OR / XOR + HL-CC (0 if all zero else 1)
            self.cells |= {"B2", "CC", "N", "T", "U"}
            bit_lines: list[str] = []
            for b in (1, 2, 4, 8, 16, 32, 64, 128):
                if tgt.op == "OC":
                    bit_lines += [
                        f"             IF FUNCTION MOD(FUNCTION INTEGER(HL-T / {b}), 2) = 1",
                        f"                OR FUNCTION MOD(FUNCTION INTEGER(HL-N / {b}), 2) = 1",
                        f"               ADD {b} TO HL-U",
                        "             END-IF",
                    ]
                else:
                    bit_lines += [
                        f"             IF FUNCTION MOD(FUNCTION INTEGER(HL-T / {b}), 2)",
                        f"                NOT = FUNCTION MOD(FUNCTION INTEGER(HL-N / {b}), 2)",
                        f"               ADD {b} TO HL-U",
                        "             END-IF",
                    ]
            return [
                *lines,
                "           MOVE 0 TO HL-CC",
                "           PERFORM VARYING HL-I FROM 0 BY 1",
                "             UNTIL HL-I >= HL-L1",
                *fetch1("HL-B", 13),
                *fetch2("HL-B2", 13),
                "             MOVE HL-B TO HL-LO",
                "             MOVE HL-N TO HL-T",
                "             MOVE HL-B2 TO HL-LO",
                "             MOVE 0 TO HL-U",
                *bit_lines,
                "             MOVE HL-U TO HL-N",
                "             MOVE HL-LO TO HL-B",
                "             IF HL-U NOT = 0",
                "               MOVE 1 TO HL-CC",
                "             END-IF",
                *store1("HL-B", 13),
                *adv,
                "           END-PERFORM",
            ]
        raise self.refuse(s, f"EX target instruction {tgt.op}")

    def _mask(self, text: str) -> int | None:
        return _mask(text) if _mask(text) is not None else self._number(text)

    def _tr(self, s: Stmt, ops: list[str]) -> list[str]:
        """TR d(l,b),TABLE: each of the l bytes is replaced by the table byte its value indexes (POPS: TRANSLATE)."""
        if len(ops) != 2:
            raise self.refuse(s, f"TR {s.operands}")
        table, tdisp, _ = self.storage(s, ops[1])
        _, tcob, toff, tlen, _w = self._unit(s, table)
        if tlen < toff + tdisp + 256:
            raise self.refuse(s, f"TR table {table.name} shorter than 256 bytes")
        dst = self.operand(s, ops[0], True)
        self.cells |= {"N"}
        pick = f"MOVE {tcob}(HL-N + {toff + tdisp + 1}:1)"
        if dst is None:
            item, disp, n = self.storage(s, ops[0])
            self._plain(s, item)
            self._writable(s, item)
            if self._unit(s, item)[1] == tcob:
                raise self.refuse(s, "TR over its own table")
            if n > 16:
                raise self.refuse(s, f"TR of {n} bytes (only up to 16)")
            out: list[str] = []
            for i in range(n):
                at = self.ref(item, disp + i, 1)
                out += [f"           MOVE {at} TO HL-LO", f"           {pick}", f"             TO {at}"]
            return out
        if dst[0] == "idx" or not 1 <= (dst[3] or 1) <= 16:
            raise self.refuse(s, f"TR {s.operands}")
        n = dst[3] or 1

        def action(r: str) -> list[str]:
            out = []
            for i in range(1, n + 1):
                at = f"{r}(HL-OF + {i}:1)"
                out += [f"MOVE {at} TO HL-LO", pick, f"  TO {at}"]
            return out

        return [*self._locate(dst[1], dst[2]), *self._switch(n, True, action)]

    def _writable(self, s: Stmt, item: Item) -> None:
        if item.section == "*EIB" or (item.section == "*CSECT" and not (self.batch and item.value is None)):
            raise self.refuse(s, f"store into {item.name} (program constant or EIB)")

    def _overlap(self, a: Item, ad: int, b: Item, bd: int, n: int) -> bool:
        if a.section != b.section:
            return False
        lo, hi = a.off + ad, b.off + bd
        return lo < hi + n and hi < lo + n

    @staticmethod
    def _hl_cc_cond(taken: set[int], allow_cc3: bool = False) -> str | None:
        """Map a BC taken-CC set onto a COBOL condition over `HL-CC` (0..2, or 0..3 when `allow_cc3`)."""
        if not allow_cc3:
            bits = frozenset(taken & {0, 1, 2})
            return {
                frozenset({0}): "HL-CC = 0",
                frozenset({1}): "HL-CC = 1",
                frozenset({2}): "HL-CC = 2",
                frozenset({0, 1}): "HL-CC <= 1",
                frozenset({0, 2}): "HL-CC NOT = 1",
                frozenset({1, 2}): "HL-CC NOT = 0",
            }.get(bits)
        bits = frozenset(taken & {0, 1, 2, 3})
        return {
            frozenset({0}): "HL-CC = 0",
            frozenset({1}): "HL-CC = 1",
            frozenset({2}): "HL-CC = 2",
            frozenset({3}): "HL-CC = 3",
            frozenset({0, 1}): "HL-CC <= 1",
            frozenset({0, 2}): "(HL-CC = 0 OR HL-CC = 2)",
            frozenset({0, 3}): "(HL-CC = 0 OR HL-CC = 3)",
            frozenset({1, 2}): "(HL-CC = 1 OR HL-CC = 2)",
            frozenset({1, 3}): "(HL-CC = 1 OR HL-CC = 3)",
            frozenset({2, 3}): "HL-CC >= 2",
            frozenset({0, 1, 2}): "HL-CC NOT = 3",
            frozenset({0, 1, 3}): "HL-CC NOT = 2",
            frozenset({0, 2, 3}): "HL-CC NOT = 1",
            frozenset({1, 2, 3}): "HL-CC NOT = 0",
        }.get(bits)

    def _condition(self, s: Stmt, setter: Stmt | None, mask: int) -> str:
        """The branch condition of `BC mask` after `setter` (POPS: CC 0 equal / zero, 1 low / nonzero, 2 high, 3 ones)."""
        cc_ops = (
            "CLC", "CLI", "CH", "C", "CR", "OC", "LTR", "A", "AR", "AH", "S", "SR", "SH",
            "N", "NR", "O", "OR", "X", "XR", "SRA", "SLA", "SRDA", "SLDA",
            "TM", "OI", "NI", "XI", "ZAP", "AP", "SP", "CP",
            "ICM", "CLM", "TRT", "MVCL", "CLCL", "EX",
        )  # fmt: skip
        if setter is None or s.label or setter.op not in cc_ops:
            raise self.refuse(s, "conditional BC not directly after its CC-setting instruction")
        taken = {cc for cc, bit in enumerate((8, 4, 2, 1)) if mask & bit}
        ops = [o.strip() for o in _args(setter.operands)]
        if setter.op in ("ICM", "TRT", "CLCL", "SRDA"):
            cond = self._hl_cc_cond(taken, allow_cc3=False)
            if cond is None:
                raise self.refuse(s, f"BC {mask} after {setter.op}")
            return cond
        if setter.op in ("MVCL", "SLA", "SLDA"):
            cond = self._hl_cc_cond(taken, allow_cc3=True)
            if cond is None:
                raise self.refuse(s, f"BC {mask} after {setter.op}")
            return cond
        if setter.op == "CLM":
            is_char = False
            if self.operand(setter, ops[2], False) is None:
                it, _, _ = self.storage(setter, ops[2])
                is_char = it.typ == "C"
            if is_char and frozenset(taken & {0, 1, 2}) not in (frozenset({0}), frozenset({1, 2})):
                raise self.refuse(s, f"BC {mask} after CLM: a high / low outcome (EBCDIC collating)")
            cond = self._hl_cc_cond(taken, allow_cc3=False)
            if cond is None:
                raise self.refuse(s, f"BC {mask} after CLM")
            return cond
        if setter.op == "EX":
            tgt = self.ex_targets[ops[1].strip().upper()]
            if tgt.op == "TRT":
                cond = self._hl_cc_cond(taken, allow_cc3=False)
                if cond is None:
                    raise self.refuse(s, f"BC {mask} after EX TRT")
                return cond
            if tgt.op in ("OC", "XC"):
                rel = {frozenset({0}): "=", frozenset({1}): "NOT ="}.get(frozenset(taken & {0, 1}))
                if rel is None:
                    raise self.refuse(s, f"BC {mask} after EX {tgt.op}")
                return f"HL-CC {rel} 0"
            if tgt.op == "CLC":
                tops = [o.strip() for o in _args(tgt.operands)]
                is_char = False
                for top in tops:
                    if self.operand(tgt, top, True) is None:
                        m_sym = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+(\d+))?(?:\(\d+\))?", top, re.I)
                        if m_sym and m_sym.group(1).upper() in self.items:
                            is_char = is_char or self.items[m_sym.group(1).upper()].typ == "C"
                if is_char and frozenset(taken & {0, 1, 2}) not in (frozenset({0}), frozenset({1, 2})):
                    raise self.refuse(s, f"BC {mask} after EX CLC: a high / low outcome (EBCDIC collating)")
                cond = self._hl_cc_cond(taken, allow_cc3=False)
                if cond is None:
                    raise self.refuse(s, f"BC {mask} after EX CLC")
                return cond
            raise self.refuse(s, f"conditional BC after EX {tgt.op} (does not set CC)")
        if setter.op == "CP":
            left, _, _, _ = self._packed_ref(setter, ops[0], writable=False)
            right, _, _, _ = self._packed_rhs(setter, ops[1])
            rel = _ARITH_REL.get(frozenset(taken & {0, 1, 2}))
            if rel is None:
                raise self.refuse(s, f"BC {mask} after CP")
            return f"{left} {rel} {right}"
        if setter.op in ("ZAP", "AP", "SP"):
            dst, _, _, _ = self._packed_ref(setter, ops[0], writable=False)
            has_ov = 3 in taken
            non_ov = frozenset(taken & {0, 1, 2})
            if not has_ov:
                if non_ov == frozenset({0, 1, 2}):
                    return "HL-OV = 0"
                return f"HL-OV = 0 AND {dst} {_ARITH_REL[non_ov]} 0"
            if not non_ov:
                return "HL-OV = 1"
            return f"HL-OV = 1 OR {dst} {_ARITH_REL[non_ov]} 0"
        if setter.op == "TM":
            tmask = self._byte_mask(setter, ops[1])
            if tmask == 0:
                return "1 = 1" if 0 in taken else "1 = 0"
            if tmask & (tmask - 1) == 0:  # single bit: only CC 0 (0) and CC 3 (ones) possible
                bits = frozenset(taken & {0, 3})
                if bits == {0}:
                    return "HL-T = 0"
                if bits == {3}:
                    return f"HL-T = {tmask}"
                return "1 = 1" if bits == {0, 3} else "1 = 0"
            bits = frozenset(taken & {0, 1, 3})
            tm_map = {
                frozenset({0}): "HL-T = 0",
                frozenset({3}): f"HL-T = {tmask}",
                frozenset({1}): f"(HL-T > 0 AND HL-T < {tmask})",
                frozenset({0, 1}): f"HL-T < {tmask}",
                frozenset({1, 3}): "HL-T NOT = 0",
                frozenset({0, 3}): f"(HL-T = 0 OR HL-T = {tmask})",
                frozenset({0, 1, 3}): "1 = 1",
                frozenset(): "1 = 0",
            }
            return tm_map[bits]
        if setter.op in ("OI", "NI", "XI"):
            rel = {frozenset({0}): "=", frozenset({1}): "NOT ="}.get(frozenset(taken & {0, 1}))
            if rel is None:
                raise self.refuse(s, f"BC {mask} after {setter.op}")
            return f"HL-N {rel} 0"
        if setter.op in ("N", "NR", "O", "OR", "X", "XR"):
            reg = self.work_reg(setter, ops[0])
            rel = {frozenset({0}): "=", frozenset({1}): "NOT ="}.get(frozenset(taken & {0, 1}))
            if rel is None:
                raise self.refuse(s, f"BC {mask} after {setter.op}")
            return f"{reg} {rel} 0"
        if setter.op == "OC":
            if len(ops) != 2 or ops[0].upper() != ops[1].upper():
                raise self.refuse(setter, "OC other than OC X,X")
            item, disp, length = self.storage(setter, ops[0])
            if item.typ not in ("H", "F") or disp or length != item.length:
                raise self.refuse(setter, f"OC on {item.name} ({item.typ})")
            rel = {frozenset({0}): "=", frozenset({1}): "NOT ="}.get(frozenset(taken & {0, 1}))
            if rel is None:
                raise self.refuse(s, f"BC {mask} after OC")
            return f"{_cobol(item.name)} {rel} 0"
        if setter.op in ("LTR", "SRA", "A", "AR", "AH", "S", "SR", "SH"):
            if setter.op not in ("LTR", "SRA") and taken in (frozenset({3}), frozenset({0, 1, 2})):
                raise self.refuse(s, f"BC {mask} after {setter.op}: overflow CC 3 not modelled")
            reg = self.work_reg(setter, ops[0])
            rel = {
                frozenset({0}): "=", frozenset({1}): "<", frozenset({2}): ">",
                frozenset({0, 1}): "<=", frozenset({0, 2}): ">=", frozenset({1, 2}): "NOT =",
            }.get(frozenset(taken & {0, 1, 2}))  # fmt: skip
            if rel is None:
                raise self.refuse(s, f"BC {mask} after {setter.op}")
            return f"{reg} {rel} 0"
        if setter.op in ("CH", "C", "CR"):
            reg = self.work_reg(setter, ops[0])
            if setter.op == "CR":
                rhs = self.work_reg(setter, ops[1])
            else:
                item, disp, length = self.storage(setter, ops[1])
                want = "H" if setter.op == "CH" else "F"
                if item.typ != want or disp or length != item.length:
                    raise self.refuse(setter, f"{setter.op} on {item.name}")
                rhs = _cobol(item.name)
            rel = {
                frozenset({0}): "=", frozenset({1}): "<", frozenset({2}): ">",
                frozenset({0, 1}): "<=", frozenset({0, 2}): ">=", frozenset({1, 2}): "NOT =",
            }.get(frozenset(taken & {0, 1, 2}))  # fmt: skip
            if rel is None:
                raise self.refuse(s, f"BC {mask} after {setter.op}")
            return f"{reg} {rel} {rhs}"
        rel = {frozenset({0}): "=", frozenset({1, 2}): "NOT ="}.get(frozenset(taken & {0, 1, 2}))
        if rel is None:
            raise self.refuse(s, f"BC {mask} after {setter.op}: a high / low outcome (EBCDIC collating)")
        left, right = self._compare_operands(setter, ops)
        return f"{left} {rel} {right}"

    def _compare_operands(self, s: Stmt, ops: list[str]) -> tuple[str, str]:
        if len(ops) != 2:
            raise self.refuse(s, f"{s.op} {s.operands}")
        if s.op == "CLI" and self.operand(s, ops[0]) is not None:
            return "HL-B", self._byte_literal(s, ops[1])
        item, disp, length = self.storage(s, ops[0])
        lit = re.fullmatch(r"(=)?([CXHF])'((?:[^']|'')*)'", ops[1], re.I)
        if s.op == "CLI":
            if not lit or lit.group(1) or lit.group(2).upper() not in "CX" or item.typ in _NON_BYTE:
                raise self.refuse(s, f"CLI {s.operands}")
            val = lit.group(3)
            if lit.group(2).upper() == "C":
                ch = val.replace("''", "'")
                if len(ch) != 1:
                    raise self.refuse(s, f"CLI {s.operands}")
                byte = _quote(ch)
            else:
                if not re.fullmatch(r"[0-9A-F]{2}", val, re.I):
                    raise self.refuse(s, f"CLI {s.operands}")
                byte = f"X'{val.upper()}'"
            return self.ref(item, disp, 1), byte
        if lit:
            typ = lit.group(2).upper()
            val = lit.group(3)
            if not lit.group(1):
                raise self.refuse(s, f"CLC {s.operands}")
            if typ in ("H", "F"):
                if item.typ != typ or disp or length != item.length:
                    raise self.refuse(s, f"CLC {s.operands}")
                return _cobol(item.name), str(int(val))
            if item.typ in _NON_BYTE or item.doubleword:
                raise self.refuse(s, f"CLC {s.operands}")
            if typ == "C":
                text = val.replace("''", "'")
                if len(text) != length:
                    raise self.refuse(s, f"CLC {s.operands} (length {length} != literal {len(text)})")
                return self.ref(item, disp, length), _quote(text)
            if not re.fullmatch(r"[0-9A-F]+", val, re.I) or len(val) != 2 * length:
                raise self.refuse(s, f"CLC {s.operands}")
            return self.ref(item, disp, length), f"X'{val.upper()}'"
        other, od, ol = self.storage(s, ops[1])
        binary = _NON_BYTE
        if (
            ol < length
            or ((item.typ in binary) != (other.typ in binary))
            or item.typ in ("D", "P", "Z")
            or other.typ in ("D", "P", "Z")
        ):
            raise self.refuse(s, f"CLC {s.operands}")
        if item.typ in binary and (item.typ != other.typ or disp or od):
            raise self.refuse(s, f"CLC {s.operands}")
        return self.ref(item, disp, length), self.ref(other, od, length)

    def _exec(self, s: Stmt) -> list[str]:
        text = re.sub(r"(?<!\s)\s++\(", "(", s.operands.strip())
        if not re.match(r"CICS\b", text, re.I):
            raise self.refuse(s, f"EXEC {text.split()[0] if text else ''}")
        tok = re.compile(r"([A-Z0-9]+)(?:\(((?:'[^']*'|[^()'])*)\))?", re.I)
        rest = text[4:]
        words = [
            f"{m.group(1).upper()}({self._cics_arg(s, m.group(2).strip())})"
            if m.group(2) is not None
            else m.group(1).upper()
            for m in tok.finditer(rest)
        ]
        if tok.sub("", rest).strip():
            raise self.refuse(s, f"EXEC CICS operand syntax {text}")
        out = ["           EXEC CICS", *(f"               {w}" for w in words)]
        out[-1] += " END-EXEC"
        return out

    def _cics_arg(self, s: Stmt, arg: str) -> str:
        if re.fullmatch(r"'[^']*'", arg) or re.fullmatch(r"\d+", arg):
            return arg
        name = arg.upper()
        if name in _EIB or name in self.items:
            self.storage(s, arg)  # addressed?
            return _cobol(name)
        raise self.refuse(s, f"EXEC CICS operand {arg}")

    # ---- data division ------------------------------------------------------------------------------------------
    def _data(self) -> list[str]:
        out = [
            "       IDENTIFICATION DIVISION.",
            f"       PROGRAM-ID. {self.program}.",
            f"      * Lowered from {self.file.rsplit('/', 1)[-1]} by det/hlasm.py (#5859).",
            "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION.",
        ]
        if self.used_regs:
            out.append("       01  HL-REGISTERS.")
            out += [f"           05  HL-R{n} PIC S9(9) COMP-5 VALUE 0." for n in sorted(self.used_regs)]
        if self.cells or self.zoned_cells:
            out.append("       01  HL-WORK.")
            out += [f"           05  HL-{n} PIC {pic}." for n, pic in _CELLS.items() if n in self.cells]
            out += [f"           05  HL-Z{n} PIC 9({n}) VALUE 0." for n in sorted(self.zoned_cells)]
        if "N" in self.cells:  # a byte as a number and back: the low byte of a 2-byte binary (big endian)
            out += [
                "       01  HL-W2.",
                "           05  HL-HI PIC X VALUE LOW-VALUE.",
                "           05  HL-LO PIC X VALUE LOW-VALUE.",
                "       01  HL-N REDEFINES HL-W2 PIC 9(4) COMP.",
            ]
        for sec in ("DFHEISTG", "*CSECT"):
            for it in self.sections.get(sec, []):
                out += self._item(it, 1)
        for sec in self.sections:
            if sec not in ("DFHEISTG", "*CSECT") and sec != self.commarea and sec not in self.param_dsects:
                raise Refused(f"DSECT {sec}, which no USING addresses")
        if self.commarea:
            out += ["       LINKAGE SECTION.", "       01  DFHCOMMAREA."]
            for it in self.sections[self.commarea]:
                out += self._item(it, 5)
        elif self.batch and self.params:
            out.append("       LINKAGE SECTION.")
            for _, dsect in sorted(self.params):
                out.append(f"       01  {_cobol(dsect)}.")
                for it in self.sections[dsect]:
                    out += self._item(it, 5)
        return out

    def _item(self, it: Item, level: int) -> list[str]:
        name = _cobol(it.name) if it.name else "FILLER"
        lvl = f"{level:02d}"
        ind = "       " if level == 1 else "           " + "   " * ((level - 5) // 5)
        if it.typ == "G":
            if not it.name and level == 1:
                raise Refused("an unnamed 0CL group")
            out = [f"{ind}{lvl}  {name}."]
            for c in it.children:
                out += self._item(c, level + 5 if level > 1 else 5)
            out += self._decimal_redefs(it, name, level, ind, lvl)
            return out
        if not it.name and level == 1 and it.value is None:
            return []  # unnamed top-level storage: nothing names it
        if it.typ in ("H", "F", "D"):
            pic = _PIC[it.typ]
            value = f" VALUE {it.value}" if it.value is not None else ""
            out = [f"{ind}{lvl}  {name} PIC {pic}{value}."]
            if it.typ == "D":
                out += self._decimal_redefs(it, name, level, ind, lvl)
            return out
        if it.typ in ("P", "Z"):
            pic = f"S9({2 * it.length - 1}) COMP-3" if it.typ == "P" else f"S9({it.length})"
            value = f" VALUE {it.value}" if it.value is not None else ""
            out = [f"{ind}{lvl}  {name} PIC {pic}{value}."]
            if it.typ == "P":
                out += self._decimal_redefs(it, name, level, ind, lvl)
            return out
        if it.doubleword:
            v = int(it.value, 16) if it.value is not None else None
            if v is not None and v >= 10**18:
                raise Refused(f"{it.name} past PIC 9(18)")
            return [f"{ind}{lvl}  {name} PIC 9(18) COMP-5" + (f" VALUE {v}." if v is not None else ".")]
        if it.value is None:
            return [f"{ind}{lvl}  {name} PIC X({it.length})."]
        if it.typ == "X" and len(it.value) <= 40:
            return [f"{ind}{lvl}  {name} PIC X({it.length})", f"{ind}        VALUE X'{it.value}'."]
        if it.typ == "X":  # a table: one FILLER per 16 bytes, as a long C value is split
            out = [f"{ind}{lvl}  {name}."]
            sub = f"{level + 5 if level > 1 else 5:02d}"
            for i in range(0, len(it.value), 32):
                part = it.value[i : i + 32]
                out += [f"{ind}    {sub}  FILLER PIC X({len(part) // 2})", f"{ind}        VALUE X'{part}'."]
            return out
        chunks = [it.value[i : i + 40] for i in range(0, len(it.value), 40)]
        if len(chunks) == 1:
            return [f"{ind}{lvl}  {name} PIC X({it.length})", f"{ind}        VALUE {_quote(it.value)}."]
        out = [f"{ind}{lvl}  {name}."]
        sub = f"{level + 5 if level > 1 else 5:02d}"
        for chunk in chunks:
            out += [f"{ind}    {sub}  FILLER PIC X({len(chunk)})", f"{ind}        VALUE {_quote(chunk)}."]
        return out

    def _decimal_redefs(self, it: Item, name: str, level: int, ind: str, lvl: str) -> list[str]:
        """Emit REDEFINES aliases for a packed group (0PLn/0CLn) or DP quotient/remainder split."""
        out: list[str] = []
        if it.name in self.packed_group_redefs:
            pid = self.packed_group_redefs[it.name]
            out += [
                f"{ind}{lvl}  {pid} REDEFINES {name}",
                f"{ind}        PIC S9({2 * it.length - 1}) COMP-3.",
            ]
        for l2, dp_id in sorted(self.dp_overlays.get(it.name, {}).items()):
            sub = f"{level + 5 if level > 1 else 5:02d}"
            q_dig = 2 * (it.length - l2) - 1
            r_dig = 2 * l2 - 1
            out += [
                f"{ind}{lvl}  {dp_id} REDEFINES {name}.",
                f"{ind}    {sub}  {dp_id}-Q PIC S9({q_dig}) COMP-3.",
                f"{ind}    {sub}  {dp_id}-R PIC S9({r_dig}) COMP-3.",
            ]
        return out


def _close(body: list[str]) -> None:
    """Ends the sentence before a paragraph header: each paragraph is one sentence, closed by a period."""
    last = next((i for i in range(len(body) - 1, -1, -1) if not body[i].startswith("      *")), None)
    if last is not None and not body[last].endswith("."):
        body[last] += "."


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _mask(text: str) -> int | None:
    t = text.strip().upper()
    m = re.fullmatch(r"B'([01]{4})'", t)
    if m:
        return int(m.group(1), 2)
    return int(t) if t.isdigit() and int(t) < 16 else None


def lower_text(text: str, file: str, copy_dirs: list[Path] | None = None) -> str:
    """The fixed-format COBOL program `text` (an HLASM CICS or batch CALL CSECT program) lowers to. Raises Refused,
    naming what is outside the subset."""
    return _Lowering(text, file, copy_dirs=copy_dirs).lower()


def service_stub(program: str, package: str) -> str:
    """The generated service an HLASM CICS program has none of (the forge reads COBOL only): `<Name>Service` with the
    region facade the forge gives a CICS program (handleTransaction, the COMMAREA untyped) and the runTask the port
    fills -- as det makes the stub of a sibling unit the forge never saw (#5106)."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    cls = java_class_base(program) + "Service"
    return "\n".join([
        f"package {package}.service;",
        "",
        f"import {package}.cics.CicsTask;",
        "",
        f"public class {cls} {{",
        "    public Object handleTransaction(String transid, Object request) {",
        "        CicsTask.Region region = CicsTask.region();",
        "        CicsTask task = region.transaction(transid, request);",
        f'        region.run(task, "{program.upper()}", this::runTask);',
        "        return task.returned(Object.class);",
        "    }",
        "",
        "    public void runTask(CicsTask task) {",
        "    }",
        "}",
        "",
    ])  # fmt: skip
