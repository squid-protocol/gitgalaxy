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
    "B", "BC", "BCR", "BAS", "BAL", "BALR", "BASR", "CALL", "L", "LA", "LH", "LR", "LTR", "ST", "STH",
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
# `ARR(R4)` / `ARR+4(R4)`. The `^` states the fullmatch anchor in the pattern itself, so a scan is linear.
_INDEXED = re.compile(r"^([A-Z][A-Z0-9_]*)(?:\+(\d+))?\(([^(),]+)\)$", re.I)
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
    typ: str  # C X H F D P Z, or G for a 0CLn/ORG group
    value: str | None = None
    children: list[Item] = field(default_factory=list)
    doubleword: bool = False
    occurs: int = 1
    values: list[str] | None = None
    overlays: list[Item] = field(default_factory=list)
    redefines: str | None = None
    cobol_name: str | None = None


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
        self.commarea_regs: set[int] = set()
        self.addr_sym_of_reg: dict[int, tuple[Item, int]] = {}
        self.vcon_regs: dict[int, str] = {}
        self.active_using: dict[int, str] = {}  # reg -> currently active DSECT name
        self.active_dsect_prefix: dict[str, str] = {}  # active DSECT -> COBOL name prefix (for multi-buffer rebind)
        self.active_dsect_target: dict[str, tuple[Item, int]] = {}  # buffer-bound DSECT -> (target item, disp)
        self.params: list[tuple[int, str]] = []
        self.param_dsects: set[str] = set()
        self.slot_primary_dsect: dict[int, str] = {}
        self.slot_redef_dsects: dict[int, list[str]] = {}
        self.commarea_redef_dsects: list[str] = []
        self.buffer_dsect_bindings: dict[tuple[str, int, int], str] = {}
        self.used_dsects: set[str] = set()
        self.adcons: dict[str, list[str]] = {}  # DC A(p1,p2,...) -> parameter symbol names
        self.vcons: dict[str, str] = {}  # DC V(sub) -> external entry name
        self.r1_state: str = "entry"  # "entry" | "plist" | "other"
        self.call_plist: list[str] = []
        self.org_count: int = 0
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
        self.item_parent_target: dict[int, tuple[Item, int]] = {}  # id(overlay item) -> (root base item, offset)

    def refuse(self, s: Stmt | None, what: str) -> Refused:
        return Refused(f"{what} at line {s.line}" if s else what)

    def _abend(self) -> str:
        return _BATCH_ABEND if self.batch else _ASRA

    @staticmethod
    def _leaves(items: list[Item]) -> list[Item]:
        """Return all elementary leaf items under `items` (including nested groups and overlays)."""
        out: list[Item] = []
        todo = list(items)
        while todo:
            it = todo.pop()
            if it.typ == "G":
                todo.extend(it.children)
            else:
                out.append(it)
            todo.extend(it.overlays)
        return out

    def _check_overlay_compat(
        self,
        s: Stmt | None,
        base_items: list[Item],
        ov_items: list[Item],
        what: str,
        base_off: int = 0,
        ov_off: int = 0,
    ) -> None:
        base_leaves = self._leaves(base_items)
        ov_leaves = self._leaves(ov_items)
        byte_t = {"C", "X"}
        packed_t = {"P", "D"}
        for o in ov_leaves:
            o_lo, o_hi = o.off - ov_off, o.off - ov_off + o.length
            for b in base_leaves:
                b_lo, b_hi = b.off - base_off, b.off - base_off + b.length
                if b_lo >= o_hi or o_lo >= b_hi:
                    continue
                if b.typ in byte_t and o.typ in byte_t:
                    if b.typ == "C" and b.value is not None and o.typ == "X":
                        raise self.refuse(s, f"{what} overlays a C constant with raw X bytes")
                    continue
                if b.typ in packed_t and o.typ in packed_t:
                    continue
                if b.typ == o.typ and b.typ in ("F", "H") and b_lo == o_lo and b_hi == o_hi:
                    continue
                raise self.refuse(s, f"{what} mixes incompatible field types ({b.typ} vs {o.typ})")

    def _section_length(self, section: str) -> int:
        tops = self.sections.get(section, [])
        return max((t.off + t.length for t in tops), default=0)

    def _clobber_reg(self, rn: int) -> None:
        """Clear static register-tracking metadata when register `rn` is overwritten."""
        self.param_regs.pop(rn, None)
        self.commarea_regs.discard(rn)
        self.addr_sym_of_reg.pop(rn, None)
        self.vcon_regs.pop(rn, None)
        if rn == 1:
            self.r1_state = "other"
            self.call_plist = []

    def _flush_org(self, s: Stmt | None, org_ctx: tuple[Item, int, int, list[Item], list[Item]] | None) -> None:
        if org_ctx is None:
            return
        target, base_off, org_disp, container, org_groups = org_ctx
        if org_groups:
            g = org_groups[-1]
            raise self.refuse(s, f"{g.name} 0CL{g.length} not covered exactly by its fields inside ORG")
        if not container:
            return
        ov_end = max(it.off + it.length for it in container)
        if ov_end > target.off + target.length:
            raise self.refuse(s, f"ORG overlay extends past {target.name} ({ov_end - target.off} > {target.length})")
        self._check_overlay_compat(s, [target], container, f"ORG {target.name}", base_off=target.off, ov_off=target.off)
        target_cob = _cobol(target.name)
        if org_disp == 0 and len(container) == 1 and container[0].name:
            ov = container[0]
            ov.redefines = target_cob
            target.overlays.append(ov)
            self.item_parent_target[id(ov)] = (target, 0)
        else:
            self.org_count += 1
            children: list[Item] = []
            if org_disp > 0:
                children.append(Item("", target.section, base_off, org_disp, "C"))
            children.extend(container)
            grp = Item(
                f"HL_ORG_{self.org_count}",
                target.section,
                base_off,
                ov_end - base_off,
                "G",
                children=children,
                redefines=target_cob,
            )
            target.overlays.append(grp)
            for ch in container:
                self.item_parent_target[id(ch)] = (target, ch.off - target.off)

    # ---- pass 1: storage ---------------------------------------------------------------------------------------
    def layout(self) -> None:
        section: str | None = None
        loc = 0
        max_loc = 0
        groups: list[Item] = []  # open 0CLn groups
        org_ctx: tuple[Item, int, int, list[Item], list[Item]] | None = None
        entry: list[tuple[Stmt, str]] = []
        ext: Item | None = None  # the named X constant the next unnamed X rows of its width continue (a table)
        ext_adcon: str | None = None  # named DC A(...) continued by unnamed DC A(...) rows
        row = 0
        for s in self.stmts:
            if s.op in ("DSECT", "DFHEIENT", "CSECT", "START"):
                self._flush_org(s, org_ctx)
                org_ctx = None
                ext = None
                ext_adcon = None
            if s.op == "DSECT":
                section, loc, max_loc, groups = s.label.upper(), 0, 0, []
                self.sections[section] = []
                continue
            if s.op == "DFHEIENT":
                section, loc, max_loc, groups = "*CSECT", 0, 0, []
                self.sections[section] = []
                self.program = s.label.upper()
                for reg in re.findall(r"(?:CODEREG|DATAREG|EIBREG)=(\([^)]*\)|[^,]+)", s.operands, re.I):
                    entry += [(s, r) for r in reg.strip("()").split(",")]
                continue
            if s.op in ("CSECT", "START") and not self.program:
                if not s.label:
                    raise self.refuse(s, f"unnamed {s.op}")
                section, loc, max_loc, groups = "*CSECT", 0, 0, []
                self.sections[section] = []
                self.program = s.label.upper()
                self.batch = True
                continue
            if s.op == "ORG" and section is not None:
                ext = None
                ext_adcon = None
                self._flush_org(s, org_ctx)
                org_ctx = None
                op_t = s.operands.strip()
                if not op_t:
                    loc = max_loc
                    continue
                om = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+(\d+))?", op_t, re.I)
                if not om:
                    raise self.refuse(s, f"ORG {s.operands}")
                tname = om.group(1).upper()
                disp = int(om.group(2) or 0)
                target = self.items.get(tname)
                if target is None or target.section != section:
                    raise self.refuse(s, f"ORG {s.operands}")
                if target.occurs > 1:
                    raise self.refuse(s, f"ORG {s.operands} over OCCURS array")
                # Resolve chained ORG (e.g. ORG B where B already overlays A) back to root non-REDEFINES item
                if id(target) in self.item_parent_target:
                    root_t, extra_d = self.item_parent_target[id(target)]
                    disp += extra_d
                    target = root_t
                if disp >= target.length:
                    raise self.refuse(s, f"ORG {s.operands} past {target.name}")
                loc = target.off + disp
                org_ctx = (target, target.off, disp, [], [])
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
            # Address / V-con constants in *CSECT for CALL parameter lists (`DC A(P1,P2)`) and external entries (`DC V(SUB)`)
            if section == "*CSECT" and s.op == "DC":
                am = re.fullmatch(r"([AV])\(([^()]+)\)", s.operands.strip(), re.I)
                if am:
                    if org_ctx is not None:
                        raise self.refuse(s, f"DC {s.operands} inside ORG")
                    atyp = am.group(1).upper()
                    syms = [x.strip().upper() for x in am.group(2).split(",")]
                    if not syms or not all(_SYMBOL.match(x) for x in syms):
                        raise self.refuse(s, f"DC {s.operands}")
                    ext = None
                    if atyp == "V":
                        if len(syms) != 1 or not s.label:
                            raise self.refuse(s, f"DC {s.operands}")
                        self.vcons[s.label.upper()] = syms[0]
                        ext_adcon = None
                    else:
                        if s.label:
                            self.adcons[s.label.upper()] = syms
                            ext_adcon = s.label.upper()
                        elif ext_adcon is not None:
                            self.adcons[ext_adcon].extend(syms)
                        else:
                            raise self.refuse(s, f"unnamed DC {s.operands}")
                    continue
            ext_adcon = None
            m = _DC_ITEM.match(s.operands)
            if not m:
                raise self.refuse(s, f"{s.op} {s.operands}")
            dup, typ, ln, val = m.group(1), m.group(2).upper(), m.group(3), m.group(4)
            dup = str(int(dup)) if dup else ""
            if dup == "1":
                dup = ""
            if (
                (dup not in ("", "0") and typ not in ("C", "X", "H", "F"))  # D / P / Z copies still refused
                or (ln and typ in _SIZE)
                or (s.op == "DC" and val is None and dup != "0")
                or (dup == "0" and typ in ("P", "Z") and (not ln or not s.label))
            ):
                raise self.refuse(s, f"{s.op} {s.operands}")
            active_groups = org_ctx[4] if org_ctx is not None else groups
            active_dest = org_ctx[3] if org_ctx is not None else None
            if org_ctx is not None and s.op == "DC" and val is not None:
                raise self.refuse(s, f"DC with VALUE inside ORG ({s.operands})")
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
                    self._place(s, Item("", section, loc, aligned - loc, "C"), active_groups, active_dest)
                loc = aligned
            if dup == "0":
                if typ in _ALIGN and not s.label:
                    continue  # DS 0F / 0H: alignment only
                if typ in _ALIGN:  # `LABEL DS 0H`: a code label
                    if section == "*CSECT":
                        continue
                    raise self.refuse(s, f"{s.op} {s.operands}")
                item = Item(s.label.upper(), section, loc, length, "G")
                self._place(s, item, active_groups, active_dest)
                active_groups.append(item)
                continue
            if s.op == "DC" and section != "*CSECT":
                raise self.refuse(s, "DC in a DSECT")
            if section == "*CSECT" and not s.label and not active_groups and org_ctx is None:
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
                    max_loc = max(max_loc, loc)
                    continue
                ext = None
                continue  # an unnamed constant (the eyecatcher a `B` jumps around): nothing names or reads it
            if s.op == "DS" and section == "*CSECT" and not self.batch:
                raise self.refuse(s, "DS storage in the program CSECT")
            # Aligned H / F arrays (`DS nF`, `DS nH`, `DC nF'v'`, `DC F'v1,v2,...'`)
            if typ in ("H", "F") and (copies > 1 or (val is not None and "," in val)):
                arr_vals: list[str] | None = None
                single_val: str | None = None
                if val is not None:
                    raw_parts = [p.strip() for p in val.split(",")]
                    lo_b, hi_b = (-32768, 32767) if typ == "H" else (-2147483648, 2147483647)
                    parsed_vals: list[str] = []
                    for p in raw_parts:
                        if not re.fullmatch(r"[+-]?\d+", p) or not lo_b <= int(p) <= hi_b:
                            raise self.refuse(s, f"{s.op} {s.operands}")
                        parsed_vals.append(str(int(p)))
                    full_vals = parsed_vals * copies
                    occurs = len(full_vals)
                    if len(set(full_vals)) == 1:
                        single_val = full_vals[0]
                    else:
                        arr_vals = full_vals
                else:
                    occurs = copies
                total_len = _SIZE[typ] * occurs
                item = Item(
                    s.label.upper() if s.label else "",
                    section,
                    loc,
                    total_len,
                    typ,
                    single_val,
                    occurs=occurs,
                    values=arr_vals,
                )
                self._place(s, item, active_groups, active_dest)
                ext = None
                loc += total_len
                if org_ctx is None:
                    max_loc = max(max_loc, loc)
                while active_groups and loc >= active_groups[-1].off + active_groups[-1].length:
                    g = active_groups.pop()
                    if loc != g.off + g.length:
                        raise self.refuse(s, f"{g.name} 0CL{g.length} not covered exactly by its fields")
                continue
            value = self._value(s, typ, length, val)
            row = length
            if copies > 1:  # `n C/X` copies of one element: one field of n elements
                length *= copies
                value = value * copies if value is not None else None
            item = Item(s.label.upper() if s.label else "", section, loc, length, typ, value)
            self._place(s, item, active_groups, active_dest)
            ext = (
                item
                if item.name
                and typ == "X"
                and section == "*CSECT"
                and not active_groups
                and org_ctx is None
                and copies == 1
                else None
            )
            loc += length
            if org_ctx is None:
                max_loc = max(max_loc, loc)
            while active_groups and loc >= active_groups[-1].off + active_groups[-1].length:
                g = active_groups.pop()
                if loc != g.off + g.length:
                    raise self.refuse(s, f"{g.name} 0CL{g.length} not covered exactly by its fields")
        self._flush_org(None, org_ctx)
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
                    todo += it.overlays

    def _place(self, s: Stmt, item: Item, groups: list[Item], dest: list[Item] | None = None) -> None:
        if item.name:
            if not _SYMBOL.match(item.name) or item.name in self.items:
                raise self.refuse(s, f"symbol {item.name}")
            if _cobol(item.name).endswith(_RESERVED_SUFFIX) and _cobol(item.name) in {_cobol(n) for n in self.items}:
                raise self.refuse(s, f"symbol {item.name} collides with its reserved-word rename")
            self.items[item.name] = item
        (groups[-1].children if groups else (dest if dest is not None else self.sections[item.section])).append(item)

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
    def _item_cobol(self, item: Item) -> str:
        if item.cobol_name is not None:
            return item.cobol_name
        prefix = self.active_dsect_prefix.get(item.section, "")
        return f"{prefix}{_cobol(item.name)}"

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
        if item.section not in ("DFHEISTG", "*CSECT", "*EIB") and item.section not in self.active_using.values():
            raise self.refuse(s, f"operand {text}: DSECT {item.section} not addressed")
        disp = int(m.group(2) or 0)
        length = int(m.group(3)) if m.group(3) else item.length - disp
        if disp + length > item.length or length <= 0:
            raise self.refuse(s, f"operand {text} past its symbol")
        return item, disp, length

    def ref(self, item: Item, disp: int, length: int) -> str:
        cname = self._item_cobol(item)
        if disp == 0 and length == item.length:
            return cname
        return f"{cname}({disp + 1}:{length})"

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

        def _is_using_la(pos: int) -> bool:
            if pos + 1 >= len(code) or code[pos].op != "LA" or code[pos + 1].op != "USING" or code[pos + 1].label:
                return False
            la_ops, u_ops = _args(code[pos].operands), _args(code[pos + 1].operands)
            if len(la_ops) != 2 or len(u_ops) != 2:
                return False
            d_nm = self.dsect_aliases.get(u_ops[0].strip().upper(), u_ops[0].strip().upper())
            return d_nm in self.sections and self._reg(code[pos], la_ops[0]) == self._reg(code[pos + 1], u_ops[1])

        for i_s, s in enumerate(
            code
        ):  # the units an `LA Rn,SYM` or `TRT SYM,...` puts in a register, before any code dereferences one
            if s.op == "LA" and not _is_using_la(i_s):
                arg = _args(s.operands)[-1].strip()
                m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+\d+)?", arg, re.I)
                if (
                    m
                    and self._number(arg) is None
                    and m.group(1).upper() in self.items
                    and self.items[m.group(1).upper()].section in ("DFHEISTG", "*CSECT")
                ):
                    self.region(s, self.items[m.group(1).upper()])
            elif s.op == "TRT":
                arg = _args(s.operands)[0].strip()
                m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+\d+)?(?:\(\d+\))?", arg, re.I)
                if (
                    m
                    and m.group(1).upper() in self.items
                    and self.items[m.group(1).upper()].section in ("DFHEISTG", "*CSECT")
                ):
                    self.region(s, self.items[m.group(1).upper()])
        # Pre-register LINKAGE DSECTs (COMMAREA / batch param DSECTs) that are LA/TRT-addressed
        linkage_dsects: set[str] = set()
        link_regs: set[int] = set()
        for s in code:
            if s.op == "L":
                ops_l = _args(s.operands)
                if len(ops_l) == 2 and (
                    ops_l[1].strip().upper() == "DFHEICAP" or self._r1_param_slot(s, ops_l[1]) is not None
                ):
                    link_regs.add(self._reg(s, ops_l[0]))
            elif s.op == "USING":
                ops_u = _args(s.operands)
                if len(ops_u) == 2:
                    d_nm = self.dsect_aliases.get(ops_u[0].strip().upper(), ops_u[0].strip().upper())
                    if d_nm in self.sections and self._reg(s, ops_u[1]) in link_regs:
                        linkage_dsects.add(d_nm)
        for i_s, s in enumerate(code):
            if (s.op == "LA" and not _is_using_la(i_s)) or s.op == "TRT":
                arg = (_args(s.operands)[-1] if s.op == "LA" else _args(s.operands)[0]).strip()
                m = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:\+\d+)?(?:\(\d+\))?", arg, re.I)
                if m and self._number(arg) is None and m.group(1).upper() in self.items:
                    it = self.items[m.group(1).upper()]
                    if it.section in linkage_dsects:
                        self.region(s, it)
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
                if s.op in ("DSECT", "DS", "DC", "ORG", "EQU", "PRINT", "AMODE", "RMODE", "EJECT", "SPACE", "TITLE"):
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
            if s.op in ("DS", "DC", "ORG") and self.batch and self._after_unconditional(out, ex_lbls):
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

    def _is_keep_r15_restore(self, s: Stmt, ops: list[str]) -> bool:
        """`LM 0,12,20(13)` or `L 14,12(,13)`: the two halves of the OS/360 return that leaves R15, the code, alone."""
        if not self.batch or len(ops) != (3 if s.op == "LM" else 2):
            return False
        m = _DYN.fullmatch(ops[-1].strip())
        if not m:
            return False
        base, index = m.group(3), m.group(2).strip()
        if base is not None and index:
            return False
        regs = [self._reg(s, o) for o in ops[:-1]]
        want = ([0, 12], 20) if s.op == "LM" else ([14], 12)
        return (regs, self._number(m.group(1))) == want and self._reg(s, base.strip() if base else index) == 13

    def _sets_return_code(self, s: Stmt, ops: list[str]) -> bool:
        """`SR 15,15`, `XR 15,15` or `LA 15,n`: R15 set again from no register an `LM` has just restored."""
        if len(ops) != 2 or s.op not in ("SR", "XR", "LA") or self._reg(s, ops[0]) != 15:
            return False
        return self._number(ops[1]) is not None if s.op == "LA" else self._reg(s, ops[1]) == 15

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
            return self._item_cobol(item), item, disp, length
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

    def _clone_dsect_items(self, items: list[Item], section: str, base_off: int, prefix: str) -> list[Item]:
        out: list[Item] = []
        for it in items:
            cname = f"{prefix}{_cobol(it.name)}" if it.name else None
            cloned = Item(
                it.name,
                section,
                base_off + it.off,
                it.length,
                it.typ,
                it.value,
                children=self._clone_dsect_items(it.children, section, base_off, prefix),
                doubleword=it.doubleword,
                occurs=it.occurs,
                values=list(it.values) if it.values is not None else None,
                overlays=self._clone_dsect_items(it.overlays, section, base_off, prefix),
                redefines=f"{prefix}{it.redefines}" if it.redefines else None,
                cobol_name=cname,
            )
            out.append(cloned)
        return out

    def _call_arg(self, s: Stmt, text: str) -> str:
        """Resolve one CALL USING argument (symbol, bound DSECT name, or `(Rn)` register) -> COBOL item name."""
        t = text.strip()
        if not t:
            raise self.refuse(s, f"empty CALL argument in {s.operands}")
        if t.startswith("(") and t.endswith(")"):
            rn = self._reg(s, t[1:-1])
            if rn in self.active_using:
                dsect = self.active_using[rn]
                if dsect in self.active_dsect_target:
                    t_item, t_disp = self.active_dsect_target[dsect]
                    if t_disp != 0:
                        raise self.refuse(s, f"CALL argument {t} at non-zero offset")
                    prefix = self.active_dsect_prefix.get(dsect, "")
                    return f"{prefix}{_cobol(dsect)}"
                return "DFHCOMMAREA" if dsect == self.commarea else _cobol(dsect)
            if rn in self.addr_sym_of_reg:
                t_item, t_disp = self.addr_sym_of_reg[rn]
                if t_disp != 0:
                    raise self.refuse(s, f"CALL argument {t} at non-zero offset")
                return self._call_item_name(t_item)
            raise self.refuse(s, f"CALL register argument {t} is not a bound DSECT or symbol address")
        up = t.upper()
        dsect_alias = self.dsect_aliases.get(up, up)
        if dsect_alias in self.active_using.values():
            if dsect_alias in self.active_dsect_target:
                prefix = self.active_dsect_prefix.get(dsect_alias, "")
                return f"{prefix}{_cobol(dsect_alias)}"
            return "DFHCOMMAREA" if dsect_alias == self.commarea else _cobol(dsect_alias)
        item, disp, length = self.storage(s, t)
        if disp != 0 or length != item.length:
            raise self.refuse(s, f"CALL argument {t} must be a whole item (no offset/length slice)")
        return self._call_item_name(item)

    def _call_item_name(self, item: Item) -> str:
        cname = self._item_cobol(item)
        if item.occurs > 1 and item.section in ("DFHEISTG", "*CSECT") and self.unit.get(id(item)) is item:
            return f"{cname}-TBL"
        return cname

    def _emit_call(self, s: Stmt, sub: str, args: list[str]) -> list[str]:
        """Emit COBOL `CALL 'SUB' [USING ...]` + `MOVE RETURN-CODE TO HL-R15`."""
        if not _SYMBOL.match(sub):
            raise self.refuse(s, f"CALL target {sub}")
        cob_args = [self._call_arg(s, a) for a in args]
        self.used_regs.add(15)
        self._clobber_reg(15)
        self.addr_regs.discard(15)
        self.r1_state = "other"
        self.call_plist = []
        if not cob_args:
            return [f"           CALL '{sub}'", "           MOVE RETURN-CODE TO HL-R15"]
        lines = [f"           CALL '{sub}'", f"               USING {cob_args[0]}"]
        lines += [f"                     {a}" for a in cob_args[1:]]
        lines.append("           MOVE RETURN-CODE TO HL-R15")
        return lines

    def _handle_using(self, s: Stmt, ops: list[str]) -> None:
        if len(ops) != 2:
            raise self.refuse(s, f"USING {s.operands}")
        target_name, reg = ops[0].strip().upper(), ops[1].strip()
        if not target_name or not reg:
            raise self.refuse(s, f"USING {s.operands}")
        rn = self._reg(s, reg)
        if self.batch and target_name in (self.program, "*"):
            self.code_base_regs.add(rn)
            self.entry_regs.add(rn)
            return
        dsect = self.dsect_aliases.get(target_name, target_name)
        if dsect not in self.sections or dsect in ("DFHEISTG", "*CSECT"):
            raise self.refuse(s, f"USING {s.operands}")
        old = self.active_using.pop(rn, None)
        if old is not None and old not in self.active_using.values():
            self.active_dsect_prefix.pop(old, None)
            self.active_dsect_target.pop(old, None)
        if self.batch and rn in self.param_regs:
            slot = self.param_regs[rn]
            if slot not in self.slot_primary_dsect:
                self.slot_primary_dsect[slot] = dsect
                self.params.append((slot, dsect))
                self.param_dsects.add(dsect)
            elif self.slot_primary_dsect[slot] != dsect and dsect not in self.slot_redef_dsects.get(slot, []):
                prim = self.slot_primary_dsect[slot]
                d_len, p_len = self._section_length(dsect), self._section_length(prim)
                if d_len > p_len:
                    raise self.refuse(s, f"USING {s.operands}: {dsect} ({d_len}B) exceeds {prim} ({p_len}B)")
                self._check_overlay_compat(s, self.sections[prim], self.sections[dsect], f"USING {dsect}")
                self.slot_redef_dsects.setdefault(slot, []).append(dsect)
                self.param_dsects.add(dsect)
            self.active_using[rn] = dsect
            self.active_dsect_prefix[dsect] = ""
            self.active_dsect_target.pop(dsect, None)
            self.used_dsects.add(dsect)
            self.entry_regs.add(rn)
            return
        if not self.batch and rn in self.commarea_regs:
            if not self.commarea:
                self.commarea = dsect
            elif self.commarea != dsect and dsect not in self.commarea_redef_dsects:
                d_len, c_len = self._section_length(dsect), self._section_length(self.commarea)
                if d_len > c_len:
                    raise self.refuse(s, f"USING {s.operands}: {dsect} ({d_len}B) exceeds {self.commarea} ({c_len}B)")
                self._check_overlay_compat(s, self.sections[self.commarea], self.sections[dsect], f"USING {dsect}")
                self.commarea_redef_dsects.append(dsect)
            self.active_using[rn] = dsect
            self.active_dsect_prefix[dsect] = ""
            self.active_dsect_target.pop(dsect, None)
            self.used_dsects.add(dsect)
            self.entry_regs.add(rn)
            return
        if rn in self.addr_sym_of_reg:
            t_item, t_disp = self.addr_sym_of_reg[rn]
            d_len = self._section_length(dsect)
            if d_len == 0 or t_disp + d_len > t_item.length:
                raise self.refuse(s, f"USING {s.operands}: {dsect} ({d_len}B) does not fit in {t_item.name}+{t_disp}")
            self._check_overlay_compat(
                s, [t_item], self.sections[dsect], f"USING {dsect}", base_off=t_item.off + t_disp, ov_off=0
            )
            if id(t_item) in self.item_parent_target:
                root_t, extra_d = self.item_parent_target[id(t_item)]
                t_item, t_disp = root_t, t_disp + extra_d
            key = (dsect, id(t_item), t_disp)
            if key in self.buffer_dsect_bindings:
                prefix = self.buffer_dsect_bindings[key]
            else:
                already_used = dsect in self.used_dsects
                prefix = f"HL-D{len(self.buffer_dsect_bindings) + 1}-" if already_used else ""
                children: list[Item] = []
                if t_disp > 0:
                    children.append(Item("", t_item.section, t_item.off, t_disp, "C"))
                children.extend(
                    self._clone_dsect_items(self.sections[dsect], t_item.section, t_item.off + t_disp, prefix)
                )
                ov = Item(
                    dsect,
                    t_item.section,
                    t_item.off,
                    t_disp + d_len,
                    "G",
                    children=children,
                    redefines=_cobol(t_item.name),
                    cobol_name=f"{prefix}{_cobol(dsect)}",
                )
                t_item.overlays.append(ov)
                self.buffer_dsect_bindings[key] = prefix
            self.active_using[rn] = dsect
            self.active_dsect_prefix[dsect] = prefix
            self.active_dsect_target[dsect] = (t_item, t_disp)
            self.used_dsects.add(dsect)
            self.entry_regs.add(rn)
            return
        raise self.refuse(s, f"USING {s.operands}")

    def _procedure(self, code: list[Stmt]) -> list[str]:
        body: list[str] = []
        prev: Stmt | None = None
        k = 0
        save_reg: int | None = None
        in_epilogue = False
        r15_lost = False  # `LM 14,12` reloads R15 too: the caller's entry address, not the code set before it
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
            if r15_lost and self._sets_return_code(s, ops):
                r15_lost = False
            if s.op == "UNPK" and idx < len(code):
                fused = self._unpk_oi_fused(s, code[idx], ops)
                if fused is not None:
                    body += fused
                    idx += 1
                    prev = None
                    continue
            if s.op == "USING":
                self._handle_using(s, ops)
            elif s.op == "DROP":
                if not ops:
                    raise self.refuse(s, f"DROP {s.operands}")
                for reg in ops:
                    rn = self._reg(s, reg)
                    self.code_base_regs.discard(rn)
                    old = self.active_using.pop(rn, None)
                    if old is not None and old not in self.active_using.values():
                        self.active_dsect_prefix.pop(old, None)
                        self.active_dsect_target.pop(old, None)
                    if rn != 13:
                        self.entry_regs.discard(rn)
            elif s.op == "STM":
                if not self._is_std_save_op(s, ops):
                    raise self.refuse(s, f"STM {s.operands}")
            elif s.op == "LM":
                if self._is_std_save_op(s, ops):
                    r15_lost = True
                elif not self._is_keep_r15_restore(s, ops):
                    raise self.refuse(s, f"LM {s.operands}")
                in_epilogue = True
            elif s.op == "L" and self._is_keep_r15_restore(s, ops):
                pass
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
            elif s.op == "LA" and len(ops) == 2 and ops[1].strip().upper() in self.adcons:
                rn = self._reg(s, ops[0])
                if rn != 1:
                    raise self.refuse(s, f"LA {s.operands}: parameter list must load into R1")
                self._clobber_reg(1)
                self.r1_state = "plist"
                self.call_plist = list(self.adcons[ops[1].strip().upper()])
            elif (
                s.op == "LA"
                and len(ops) == 2
                and idx < len(code)
                and code[idx].op == "USING"
                and not code[idx].label
                and self._number(ops[1]) is None
                and self.operand(s, ops[1]) is None
            ):
                u_ops = _args(code[idx].operands)
                d_nm = (
                    self.dsect_aliases.get(u_ops[0].strip().upper(), u_ops[0].strip().upper())
                    if len(u_ops) == 2
                    else ""
                )
                rn = self._reg(s, ops[0])
                if len(u_ops) == 2 and d_nm in self.sections and self._reg(code[idx], u_ops[1]) == rn:
                    if rn in self.entry_regs:
                        raise self.refuse(s, f"LA on reserved register {rn}")
                    item, disp, _ = self.storage(s, ops[1])
                    self._clobber_reg(rn)
                    self.addr_regs.add(rn)
                    self.addr_sym_of_reg[rn] = (item, disp)
                else:
                    body += self._simple(s, ops)
            elif (
                s.op == "L"
                and len(ops) == 2
                and (
                    (vm := re.fullmatch(r"=V\(([A-Z][A-Z0-9_]*)\)", ops[1].strip(), re.I)) is not None
                    or ops[1].strip().upper() in self.vcons
                )
            ):
                rn = self._reg(s, ops[0])
                if rn in self.entry_regs:
                    raise self.refuse(s, f"L on reserved register {rn}")
                sub = vm.group(1).upper() if vm is not None else self.vcons[ops[1].strip().upper()]
                self._clobber_reg(rn)
                self.addr_regs.discard(rn)
                self.vcon_regs[rn] = sub
            elif s.op == "LR" and len(ops) == 2 and self._reg(s, ops[1]) in self.code_base_regs and self.batch:
                dst_r = self._reg(s, ops[0])
                if dst_r == 13:
                    raise self.refuse(s, f"LR {s.operands}")
                self.code_base_regs.add(dst_r)
                self.entry_regs.add(dst_r)
            elif s.op == "LR" and len(ops) == 2 and self._reg(s, ops[1]) in self.param_regs and self.batch:
                dst_r, src_r = self._reg(s, ops[0]), self._reg(s, ops[1])
                if dst_r == 13 or dst_r in self.code_base_regs:
                    raise self.refuse(s, f"LR {s.operands}")
                self._clobber_reg(dst_r)
                self.param_regs[dst_r] = self.param_regs[src_r]
                self.entry_regs.add(dst_r)
            elif s.op == "LR" and len(ops) == 2 and self._reg(s, ops[1]) in self.commarea_regs and not self.batch:
                dst_r = self._reg(s, ops[0])
                if dst_r in self.entry_regs:
                    raise self.refuse(s, f"LR {s.operands}")
                self._clobber_reg(dst_r)
                self.commarea_regs.add(dst_r)
                self.entry_regs.add(dst_r)
            elif s.op == "LR" and len(ops) == 2 and self._reg(s, ops[1]) in self.vcon_regs:
                dst_r, src_r = self._reg(s, ops[0]), self._reg(s, ops[1])
                if dst_r in self.entry_regs:
                    raise self.refuse(s, f"LR {s.operands}")
                self._clobber_reg(dst_r)
                self.addr_regs.discard(dst_r)
                self.vcon_regs[dst_r] = self.vcon_regs[src_r]
            elif s.op == "L" and len(ops) == 2 and ops[1].strip().upper() == "DFHEICAP":
                n = self._reg(s, ops[0])
                self._clobber_reg(n)
                self.commarea_regs.add(n)
                self.entry_regs.add(n)  # the COMMAREA base: no work register from here on
            elif (
                s.op == "L"
                and len(ops) == 2
                and self.r1_state == "entry"
                and (pslot := self._r1_param_slot(s, ops[1])) is not None
            ):
                n = self._reg(s, ops[0])
                self._clobber_reg(n)
                self.param_regs[n] = pslot
                self.entry_regs.add(n)
            elif s.op == "CALL":
                if not ops:
                    raise self.refuse(s, f"CALL {s.operands}")
                sub_t = ops[0].strip().upper()
                if not _SYMBOL.match(sub_t):
                    raise self.refuse(s, f"CALL {s.operands} (only static subprogram names supported)")
                call_args: list[str] = []
                rest = [o.strip() for o in ops[1:] if o.strip()]
                if rest and rest[0].startswith("(") and rest[0].endswith(")"):
                    inner = rest.pop(0)[1:-1].strip()
                    if inner:
                        call_args = [a.strip() for a in _args(inner)]
                if rest and rest[0].upper() == "VL":
                    rest.pop(0)
                if rest:
                    raise self.refuse(s, f"CALL {s.operands} (unsupported option {rest[0]})")
                body += self._emit_call(s, sub_t, call_args)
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
                self._clobber_reg(rn)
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
                if r2n != 0 and r2n in self.vcon_regs:
                    sub_name = self.vcon_regs[r2n]
                    if r1n != 14:
                        raise self.refuse(s, f"{s.op} external call to {sub_name} requires R14 link register")
                    if self.r1_state == "plist":
                        c_args = list(self.call_plist)
                    elif self.r1_state == "entry":
                        c_args = [d for _, d in sorted(self.params)]
                    else:
                        raise self.refuse(s, f"{s.op} external call to {sub_name} with untracked R1 parameter list")
                    body += self._emit_call(s, sub_name, c_args)
                    prev = s
                    continue
                r1 = self.work_reg(s, ops[0])
                if r2n == 0:
                    self._clobber_reg(r1n)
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
                    self._clobber_reg(r1n)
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
                if r1n in self.addr_regs or r1n in self.vcon_regs:
                    raise self.refuse(s, f"BCTR on address register {r1n}")
                r1 = self.work_reg(s, ops[0])
                self._clobber_reg(r1n)
                body += self._wrap32(r1, f"{r1} - 1")
                if r2n != 0:
                    if r2n in self.addr_regs or r2n in self.vcon_regs:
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
                    if r15_lost:
                        raise self.refuse(s, f"{s.op} {s.operands}: R15 is not set again after `LM 14,12` restored it")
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
        mid = f"               FUNCTION MOD({expr} + 2147483648, 4294967296)"
        if len(mid) <= 72:
            return [f"           COMPUTE {dst} =", mid, "               - 2147483648"]
        return [
            f"           COMPUTE {dst} =",
            f"               FUNCTION MOD({expr}",
            "                   + 2147483648, 4294967296)",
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

    def _binary_ref(
        self, s: Stmt, text: str, want: str, *, writable: bool = False, allow_lit: bool = True
    ) -> tuple[list[str], str]:
        """Resolve a fullword (`F`) or halfword (`H`) RX operand: scalar, `=F`/`=H` literal, constant-offset
        element of an `OCCURS` array (`ARR+4`), or indexed `OCCURS` element (`ARR(R4)` / `ARR+4(R4)`)."""
        t = text.strip()
        if allow_lit and not writable and t.startswith("="):
            m = re.fullmatch(rf"={want}'([+-]?\d+)'", t, re.I)
            if not m:
                raise self.refuse(s, f"{s.op} literal {text}")
            val = int(m.group(1))
            lo, hi = (-32768, 32767) if want == "H" else (-2147483648, 2147483647)
            if not lo <= val <= hi:
                raise self.refuse(s, f"{s.op} literal {text} out of range")
            return [], str(val)
        elem_len = _SIZE[want]
        im = _INDEXED.fullmatch(t)
        if im:
            sym_name = im.group(1).upper()
            disp = int(im.group(2) or 0)
            idx_txt = im.group(3).strip()
            item, _, _ = self.storage(s, sym_name)
            if item.typ != want or item.occurs <= 1:
                raise self.refuse(s, f"{s.op} indexed operand {text} (requires {want} array)")
            if writable:
                self._writable(s, item)
            rx_n = self._reg(s, idx_txt)
            cname = self._item_cobol(item)
            if rx_n == 0:
                if disp % elem_len != 0 or disp >= item.length:
                    raise self.refuse(s, f"{s.op} {text} (misaligned or out of bounds)")
                return [], f"{cname}({disp // elem_len + 1})"
            if rx_n in self.addr_regs or rx_n in self.vcon_regs:
                raise self.refuse(s, f"{s.op} index uses address register {rx_n}")
            rx = self.work_reg(s, idx_txt)
            self.cells |= {"OF", "I"}
            max_off = item.length - elem_len
            plus = f"{disp} + {rx}" if disp else rx
            setup = [
                f"           COMPUTE HL-OF = {plus}",
                f"           IF HL-OF < 0 OR HL-OF > {max_off}",
                f"              OR FUNCTION MOD(HL-OF, {elem_len}) NOT = 0",
                f"               {self._abend()}",
                "           END-IF",
                f"           DIVIDE HL-OF BY {elem_len} GIVING HL-I",
                "           ADD 1 TO HL-I",
            ]
            return setup, f"{cname}(HL-I)"
        item, disp, length = self.storage(s, t)
        if item.typ != want:
            raise self.refuse(s, f"{s.op} on {item.name} ({item.typ})")
        if writable:
            self._writable(s, item)
        cname = self._item_cobol(item)
        if item.occurs > 1:
            if disp % elem_len != 0 or disp >= item.length:
                raise self.refuse(s, f"{s.op} {text} (misaligned offset in {want} array)")
            return [], f"{cname}({disp // elem_len + 1})"
        if disp or length != item.length:
            raise self.refuse(s, f"{s.op} on {item.name} ({item.typ})")
        return [], cname

    def _simple(self, s: Stmt, ops: list[str]) -> list[str]:
        op = s.op
        if op in ("L", "LH", "ST", "STH", "CH", "C", "A", "AH", "S", "SH"):
            if len(ops) != 2:
                raise self.refuse(s, f"{op} {s.operands}")
            rn = self._reg(s, ops[0])
            reg = self.work_reg(s, ops[0])
            if op in ("A", "AH", "S", "SH") and (rn in self.addr_regs or rn in self.vcon_regs):
                raise self.refuse(s, f"arithmetic {op} on address register {rn}")
            if op in ("ST", "STH", "C", "CH") and rn in self.vcon_regs:
                raise self.refuse(s, f"{op} on external address register {rn}")
            want = "H" if op in ("LH", "STH", "CH", "AH", "SH") else "F"
            setup, name = self._binary_ref(s, ops[1], want, writable=op in ("ST", "STH"))
            if op in ("L", "LH"):
                self._clobber_reg(rn)
                self.addr_regs.discard(rn)
                return [*setup, f"           MOVE {name} TO {reg}"]
            if op == "ST":
                return [*setup, f"           MOVE {reg} TO {name}"]
            if op == "STH":  # the low halfword, as a signed halfword (POPS: STH stores bits 48-63)
                return [
                    *setup,
                    f"           COMPUTE {name} =",
                    f"               FUNCTION MOD({reg} + 32768, 65536) - 32768",
                ]
            if op in ("A", "AH"):
                self._clobber_reg(rn)
                rhs_e = f"({name})" if name.startswith("-") else name
                return [*setup, *self._wrap32(reg, f"{reg} + {rhs_e}")]
            if op in ("S", "SH"):
                self._clobber_reg(rn)
                rhs_e = f"({name})" if name.startswith("-") else name
                return [*setup, *self._wrap32(reg, f"{reg} - {rhs_e}")]
            if setup:  # CH / C on indexed array element: snapshot element in HL-T for the next BC
                self.cells.add("T")
                return [*setup, f"           MOVE {name} TO HL-T"]
            return []  # CH / C: only sets the condition code, read by the next BC
        if op in ("LR", "LTR", "AR", "CR"):
            if len(ops) != 2:
                raise self.refuse(s, f"{op} {s.operands}")
            rn1, rn2 = self._reg(s, ops[0]), self._reg(s, ops[1])
            r1, r2 = self.work_reg(s, ops[0]), self.work_reg(s, ops[1])
            if op == "AR" and (
                rn1 in self.addr_regs or rn2 in self.addr_regs or rn1 in self.vcon_regs or rn2 in self.vcon_regs
            ):
                raise self.refuse(s, f"arithmetic AR on address register ({s.operands})")
            if op in ("LR", "LTR"):
                sym_src = self.addr_sym_of_reg.get(rn2)
                self._clobber_reg(rn1)
                if sym_src is not None:
                    self.addr_sym_of_reg[rn1] = sym_src
                if rn2 in self.addr_regs:
                    self.addr_regs.add(rn1)
                else:
                    self.addr_regs.discard(rn1)
                return [f"           MOVE {r2} TO {r1}"]
            if op == "AR":
                self._clobber_reg(rn1)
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
                self._clobber_reg(rn)
                if rn == 1 and n == 0:
                    self.r1_state = "plist"
                    self.call_plist = []
                self.addr_regs.discard(rn)
                return [f"           MOVE {n} TO {reg}"]
            dyn = self.operand(s, v)
            if dyn is not None:  # LA Rn,d(,Rm): the address plus d, in 31 bits (POPS, LOAD ADDRESS)
                if dyn[0] != "dyn" or dyn[3] is not None:
                    raise self.refuse(s, f"LA {s.operands} (an index register)")
                base_n = int(dyn[1].removeprefix("HL-R"))
                self._clobber_reg(rn)
                if base_n in self.addr_regs:
                    self.addr_regs.add(rn)
                else:
                    self.addr_regs.discard(rn)
                plus = f" + {dyn[2]}" if dyn[2] else ""
                return [f"           COMPUTE {reg} =", f"               FUNCTION MOD({dyn[1]}{plus}, 2147483648)"]
            item, disp, _ = self.storage(s, v)
            region, off = self.region(s, item)
            self._clobber_reg(rn)
            self.addr_regs.add(rn)
            self.addr_sym_of_reg[rn] = (item, disp)
            return [f"           MOVE {region.id * _SPAN + off + disp} TO {reg}"]
        if op == "IC":
            if len(ops) != 2:
                raise self.refuse(s, f"IC {s.operands}")
            rn = self._reg(s, ops[0])
            reg = self.work_reg(s, ops[0])
            self._clobber_reg(rn)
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
                self._clobber_reg(rn1)
                if rn1 == 1:
                    self.r1_state = "plist"
                    self.call_plist = []
                self.addr_regs.discard(rn1)
                return [f"           MOVE 0 TO {self.work_reg(s, ops[0])}"]
            if rn1 in self.addr_regs or rn2 in self.addr_regs or rn1 in self.vcon_regs or rn2 in self.vcon_regs:
                raise self.refuse(s, f"arithmetic SR on address register ({s.operands})")
            r1, r2 = self.work_reg(s, ops[0]), self.work_reg(s, ops[1])
            self._clobber_reg(rn1)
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
        if item.section in self.active_dsect_target:
            t_item, t_disp = self.active_dsect_target[item.section]
            key, cob, t_off, length, writable = self._unit(s, t_item)
            return key, cob, t_off + t_disp + item.off, length, writable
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
            todo += it.overlays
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
            if rn in self.addr_regs or rn in self.vcon_regs:
                raise self.refuse(s, f"arithmetic MH on address register {rn}")
            reg = self.work_reg(s, ops[0])
            setup, rhs = self._binary_ref(s, ops[1], "H")
            rhs_expr = f"({rhs})" if rhs.startswith("-") else rhs
            self._clobber_reg(rn)
            self.cells.add("T")
            return [*setup, f"           COMPUTE HL-T = {reg} * {rhs_expr}", *self._wrap32(reg, "HL-T")]
        if rn % 2 or rn + 1 in self.entry_regs:
            raise self.refuse(s, f"{op} on {ops[0]}: not an even register with a free odd partner")
        even = self.work_reg(s, ops[0])
        odd = self.work_reg(s, str(rn + 1))
        if op in ("M", "MR"):
            if rn + 1 in self.addr_regs or rn + 1 in self.vcon_regs:
                raise self.refuse(s, f"arithmetic {op} on address register {rn + 1}")
            if op == "MR":
                rn2 = self._reg(s, ops[1])
                if rn2 in self.addr_regs or rn2 in self.vcon_regs:
                    raise self.refuse(s, f"arithmetic MR on address register {rn2}")
                setup, rhs = [], self.work_reg(s, ops[1])
            else:
                setup, rhs = self._binary_ref(s, ops[1], "F")
            rhs_expr = f"({rhs})" if rhs.startswith("-") else rhs
            self._clobber_reg(rn)
            self._clobber_reg(rn + 1)
            self.addr_regs.discard(rn)
            self.addr_regs.discard(rn + 1)
            self.cells.add("PT")
            return [*setup, f"           COMPUTE HL-PT = {odd} * {rhs_expr}", *self._unpack64_signed(even, odd)]
        # D / DR: 64-bit signed (even, odd) / 32-bit signed divisor -> even=remainder, odd=quotient
        if rn in self.addr_regs or rn + 1 in self.addr_regs or rn in self.vcon_regs or rn + 1 in self.vcon_regs:
            raise self.refuse(s, f"arithmetic {op} on address register")
        if op == "DR":
            rn2 = self._reg(s, ops[1])
            if rn2 in self.addr_regs or rn2 in self.vcon_regs:
                raise self.refuse(s, f"arithmetic DR on address register {rn2}")
            setup, rhs = [], self.work_reg(s, ops[1])
        else:
            setup, rhs = self._binary_ref(s, ops[1], "F")
        self._clobber_reg(rn)
        self._clobber_reg(rn + 1)
        self.addr_regs.discard(rn)
        self.addr_regs.discard(rn + 1)
        self.cells |= {"PT", "PQ", "PR", "T", "U"}
        abend = self._abend()
        return [
            *setup,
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
            self._clobber_reg(rn1)
            if rn1 == 1:
                self.r1_state = "plist"
                self.call_plist = []
            self.addr_regs.discard(rn1)
            return [f"           MOVE 0 TO {r1}"]
        if rn1 in self.addr_regs or rn1 in self.vcon_regs:
            raise self.refuse(s, f"bitwise {op} on address register {rn1}")
        load_u: list[str]
        if op in ("NR", "OR", "XR"):
            rn2 = self._reg(s, ops[1])
            if rn2 in self.addr_regs or rn2 in self.vcon_regs:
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
            elif _INDEXED.fullmatch(t):
                setup, name = self._binary_ref(s, t, "F", allow_lit=False)
                load_u = [*setup, f"           COMPUTE HL-U = FUNCTION MOD({name}, 4294967296)"]
            else:
                item, _, length = self.storage(s, t)
                if item.typ == "F":
                    setup, name = self._binary_ref(s, t, "F", allow_lit=False)
                    load_u = [*setup, f"           COMPUTE HL-U = FUNCTION MOD({name}, 4294967296)"]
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
        self._clobber_reg(rn1)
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
            return f"{self._item_cobol(item)} {rel} 0"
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
                want = "H" if setter.op == "CH" else "F"
                setup, name = self._binary_ref(setter, ops[1], want)
                rhs = "HL-T" if setup else name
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
                return self._item_cobol(item), str(int(val))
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
            item, _, _ = self.storage(s, arg)  # addressed?
            return self._item_cobol(item)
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
            if (
                sec not in ("DFHEISTG", "*CSECT")
                and sec != self.commarea
                and sec not in self.param_dsects
                and sec not in self.used_dsects
            ):
                raise Refused(f"DSECT {sec}, which no USING addresses")
        if self.commarea:
            out += ["       LINKAGE SECTION.", "       01  DFHCOMMAREA."]
            for it in self.sections[self.commarea]:
                out += self._item(it, 5)
            for alt in self.commarea_redef_dsects:
                out.append(f"       01  {_cobol(alt)} REDEFINES DFHCOMMAREA.")
                for it in self.sections[alt]:
                    out += self._item(it, 5)
        elif self.batch and self.params:
            out.append("       LINKAGE SECTION.")
            for slot, dsect in sorted(self.params):
                prim_cob = _cobol(dsect)
                out.append(f"       01  {prim_cob}.")
                for it in self.sections[dsect]:
                    out += self._item(it, 5)
                for alt in self.slot_redef_dsects.get(slot, []):
                    out.append(f"       01  {_cobol(alt)} REDEFINES {prim_cob}.")
                    for it in self.sections[alt]:
                        out += self._item(it, 5)
        return out

    def _item(self, it: Item, level: int) -> list[str]:
        name = it.cobol_name if it.cobol_name is not None else (_cobol(it.name) if it.name else "FILLER")
        lvl = f"{level:02d}"
        ind = "       " if level == 1 else "           " + "   " * ((level - 5) // 5)
        redef = f" REDEFINES {it.redefines}" if it.redefines else ""
        sub_lvl = level + 5 if level > 1 else 5
        sub = f"{sub_lvl:02d}"
        sub_ind = "           " + "   " * ((sub_lvl - 5) // 5)

        def header(decl_tail: str = ".") -> list[str]:
            line = f"{ind}{lvl}  {name}{redef}{decl_tail}"
            if len(line) <= 72:
                return [line]
            return [f"{ind}{lvl}  {name}", f"{ind}        {redef.lstrip()}{decl_tail}"]

        def with_overlays(lines: list[str]) -> list[str]:
            for ov in it.overlays:
                lines += self._item(ov, level)
            return lines

        if it.typ == "G":
            if not it.name and level == 1:
                raise Refused("an unnamed 0CL group")
            out = header(".")
            for c in it.children:
                out += self._item(c, sub_lvl)
            out += self._decimal_redefs(it, name, level, ind, lvl)
            return with_overlays(out)
        if not it.name and level == 1 and it.value is None and not it.values:
            return []  # unnamed top-level storage: nothing names it
        if it.occurs > 1 and it.typ in ("H", "F"):
            pic = _PIC[it.typ]
            if it.values is not None:
                vals_name = f"{name}-VALS"
                tbl_name = f"{name}-TBL"
                out = [f"{ind}{lvl}  {vals_name}."]
                out += [f"{sub_ind}{sub}  FILLER PIC {pic} VALUE {v}." for v in it.values]
                out += [
                    f"{ind}{lvl}  {tbl_name} REDEFINES {vals_name}.",
                    f"{sub_ind}{sub}  {name} OCCURS {it.occurs} TIMES",
                    f"{sub_ind}        PIC {pic}.",
                ]
                return with_overlays(out)
            value = f" VALUE {it.value}" if it.value is not None else ""
            if level == 1:
                out = [
                    f"{ind}{lvl}  {name}-TBL{redef}.",
                    f"{sub_ind}{sub}  {name} OCCURS {it.occurs} TIMES",
                    f"{sub_ind}        PIC {pic}{value}.",
                ]
                return with_overlays(out)
            out = [
                f"{ind}{lvl}  {name}{redef} OCCURS {it.occurs} TIMES",
                f"{ind}        PIC {pic}{value}.",
            ]
            return with_overlays(out)
        if it.typ in ("H", "F", "D"):
            pic = _PIC[it.typ]
            value = f" VALUE {it.value}" if it.value is not None else ""
            line = f"{ind}{lvl}  {name}{redef} PIC {pic}{value}."
            out = [line] if len(line) <= 72 else [f"{ind}{lvl}  {name}{redef}", f"{ind}        PIC {pic}{value}."]
            if it.typ == "D":
                out += self._decimal_redefs(it, name, level, ind, lvl)
            return with_overlays(out)
        if it.typ in ("P", "Z"):
            pic = f"S9({2 * it.length - 1}) COMP-3" if it.typ == "P" else f"S9({it.length})"
            value = f" VALUE {it.value}" if it.value is not None else ""
            line = f"{ind}{lvl}  {name}{redef} PIC {pic}{value}."
            out = [line] if len(line) <= 72 else [f"{ind}{lvl}  {name}{redef}", f"{ind}        PIC {pic}{value}."]
            if it.typ == "P":
                out += self._decimal_redefs(it, name, level, ind, lvl)
            return with_overlays(out)
        if it.doubleword:
            v = int(it.value, 16) if it.value is not None else None
            if v is not None and v >= 10**18:
                raise Refused(f"{it.name} past PIC 9(18)")
            return with_overlays(
                [f"{ind}{lvl}  {name}{redef} PIC 9(18) COMP-5" + (f" VALUE {v}." if v is not None else ".")]
            )
        if it.value is None:
            line = f"{ind}{lvl}  {name}{redef} PIC X({it.length})."
            out = [line] if len(line) <= 72 else [f"{ind}{lvl}  {name}{redef}", f"{ind}        PIC X({it.length})."]
            return with_overlays(out)
        if it.typ == "X" and len(it.value) <= 40:
            return with_overlays(
                [f"{ind}{lvl}  {name}{redef} PIC X({it.length})", f"{ind}        VALUE X'{it.value}'."]
            )
        if it.typ == "X":  # a table: one FILLER per 16 bytes, as a long C value is split
            out = header(".")
            for i in range(0, len(it.value), 32):
                part = it.value[i : i + 32]
                out += [f"{ind}    {sub}  FILLER PIC X({len(part) // 2})", f"{ind}        VALUE X'{part}'."]
            return with_overlays(out)
        chunks = [it.value[i : i + 40] for i in range(0, len(it.value), 40)]
        if len(chunks) == 1:
            return with_overlays(
                [f"{ind}{lvl}  {name}{redef} PIC X({it.length})", f"{ind}        VALUE {_quote(it.value)}."]
            )
        out = header(".")
        for chunk in chunks:
            out += [f"{ind}    {sub}  FILLER PIC X({len(chunk)})", f"{ind}        VALUE {_quote(chunk)}."]
        return with_overlays(out)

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


def call_service_stub(program: str, package: str, params: list[str]) -> str:
    """The generated service stub for a batch CALLable HLASM program (`handleCall(CobolRef<String>, ...)`)."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    cls = java_class_base(program) + "Service"
    args = ", ".join(f"CobolRef<String> {p.lower().replace('-', '_')}" for p in params)
    return "\n".join([
        f"package {package}.service;",
        "",
        f"import {package}.call.CobolRef;",
        "import org.springframework.stereotype.Service;",
        "",
        "@Service",
        f"public class {cls} {{",
        f"    public int handleCall({args}) {{",
        "        return 0;",
        "    }",
        "}",
        "",
    ])  # fmt: skip
