"""Java for one COBOL program over byte storage (docs/language_status/det_port_design.md).

`translate(...)` returns the service's source and the statement counts: every statement either translated or a
`throw new Hole(...)` naming its line. This first version covers batch programs (runBatch); a CICS program's
EXEC CICS commands are holes until the CICS boundary is written."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gitgalaxy.tools.cobol_to_java.det import dli
from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import osvs as O
from gitgalaxy.tools.cobol_to_java.det import ports as ports_mod
from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.cics_common import (
    LIBRARY,
    LIBRARY_CHARSET,
    LIBRARY_CLOCK,
    LIBRARY_FLOATS,
    LIBRARY_INPUTS,
    LIBRARY_RC,
    Untranslatable,
    _extents,
    _occurs_chain,
    jstr,
)
from gitgalaxy.tools.cobol_to_java.det.link_readonly import number_kind
from gitgalaxy.tools.cobol_to_java.det.source import WIDE

if TYPE_CHECKING:
    from gitgalaxy.tools.cobol_to_java.det.cics import Cics
    from gitgalaxy.tools.cobol_to_java.det.source import EngineCopies


def p_unmodelled(it: L.Item) -> str | None:
    """#4669: why a P-scaled numeric item is refused, or None (PIC 99PP / VPP99 zoned, and left-P binary, are
    modelled: the item stores its 9s, its scale counts the Ps). The oracle has no answer for the others -- GnuCOBOL
    3.1.2 (-std=ibm) stores a P-scaled packed item's digits shifted into its sign nibble (MOVE 5600 TO PIC S99PP
    COMP-3 reads back as `<600`), and loops forever on MOVE 0 into a right-P binary item (PIC 99PP COMP)."""
    if not it.p_scaled:
        return None
    if it.usage == "PACKED":
        return f"{it.name}: PIC {it.pic} COMP-3, a P-scaled packed item (GnuCOBOL 3.1.2 mis-stores it: no oracle)"
    if it.usage == "COMP-5" or (it.usage == "BINARY" and it.scale < 0):
        return (f"{it.name}: PIC {it.pic} {it.usage}, a right-P / native binary item (GnuCOBOL 3.1.2 loops on a "
                "MOVE into it: no oracle)")  # fmt: skip
    return None


def _reads(method):
    """The operands a method names are only read (gen.reading)."""

    def wrapper(self, *args, **kwargs):
        with self.reading():
            return method(self, *args, **kwargs)

    wrapper.__name__ = method.__name__
    wrapper.__doc__ = method.__doc__
    return wrapper


def _all_digits(text) -> bool:
    return isinstance(text, str) and bool(text) and set(text) <= set("0123456789")


class LiftViolation(Exception):
    """Lifted items (det-port B3: typed Java fields instead of byte storage) used where only their bytes will do:
    the caller lifts them no more and translates again."""

    def __init__(self, names):
        super().__init__(", ".join(sorted(names)))
        self.names = set(names)


# #5119 (X56): the CALLs det/bll.py lowers OS/VS COBOL's chained storage areas to (`MOVE cell TO fullword`, `MOVE fullword TO
# cell`, a record re-addressed at a paragraph name); the oracle's stub (ggcics.c) has the first two, and sees SET ADDRESS OF
BLL_CALLS = ("GGCBLLP", "GGCBLLG", "GGCBLLR")
# where an I/O statement's own lines end and its phrases begin (io_phrases; after_statement removes it)
IO_DONE = "\x00IO-DONE\x00"
# Java that leaves the method or the loop around it
_TRANSFER = re.compile(r"\b(?:return|throw|break|continue)\b|\bjump\(")


def jname(cobol: str) -> str:
    return cobol.replace("-", "_")


@dataclass
class FileDef:
    select: str
    dd: str
    organization: str
    access: str
    status: list | None  # the FILE STATUS item: [name, qualifiers...]
    record_key: str | None
    fd: str | None = None  # the FD name
    record: L.Item | None = None  # the FD's (first) record
    key_item: L.Item | None = None  # the RECORD KEY's item
    entity: str | None = None  # indexed: the generated entity class (simple name)
    repository: str | None = None  # its repository field
    handle: str | None = None  # the Java expression creating the DetFile; None: a hole
    why: str = ""
    varying: dict | None = None  # RECORD VARYING ... DEPENDING ON: {min, max, depending} (program.fd_entries)
    sort: bool = False  # an SD (sort-merge) file: SORT / MERGE / RELEASE / RETURN only
    sort_length: int | None = None  # its records' length: the longest record's, when they differ (sort_min_length)
    relative_key: list | None = None  # ORGANIZATION RELATIVE: the RELATIVE KEY item [name, qualifiers...]
    sort_min_length: int | None = None  # the shortest record's length (the keys lie within it)


@dataclass
class Program:
    name: str
    service: str
    package: str
    records: list
    proc: S.Procedure
    files: dict = field(default_factory=dict)  # FD / SELECT name -> FileDef


# #4735: names a program uses that the translator, not the source, would have to supply (the CICS / DL/I interface
# blocks): their absence is a translator gap (`no such item`). Any other name no data entry, COPY or INCLUDE
# declares is the SOURCE's defect: named `undeclared item`, never a guess at what the author meant.
_SUPPLIED = re.compile(r"(?:DFH|EIB|DIB)[A-Z0-9-]*")
# #7709: an IBM copybook's constant (DFHPF3 of DFHAID, DFHRED of DFHBMSCA) is the program's own COPY, never something the
# translator supplies: used with no COPY of its member, the source is defective (IBM's translator adds no AID constants).
_COPYBOOK_CONSTANT = re.compile(r"^\s*\d+\s+(DFH[A-Z0-9-]+)\s+PIC\b", re.M)
_copybook_names: frozenset[str] | None = None


def _copybook_constants() -> frozenset[str]:
    global _copybook_names
    if _copybook_names is None:
        copy = Path(__file__).parent / "copy"
        _copybook_names = frozenset(
            m
            for member in ("DFHAID.cpy", "DFHBMSCA.cpy")
            for m in _COPYBOOK_CONSTANT.findall((copy / member).read_text(encoding="latin-1"))
        )
    return _copybook_names


def _missing_item(name: str) -> str:
    if name in _copybook_constants():
        return "undeclared item"
    return "no such item" if _SUPPLIED.fullmatch(name) else "undeclared item"


_RANGE_LIMIT = 4096  # occurrences enumerated for an exact byte comparison; more keeps the coarse whole-table answer


def _byte_ranges(it: L.Item) -> list[tuple[int, int]] | None:
    """Every byte range `it` covers within its record, one per occurrence of it and of the OCCURS items it lies in
    (sorted); None when there are more than _RANGE_LIMIT of them. Subscripts are in range by IBM's rule (an
    out-of-range one is undefined there, register X8)."""
    starts = [it.offset]
    a: L.Item | None = it
    while a is not None:
        if a.occurs > 1:
            if len(starts) * a.occurs > _RANGE_LIMIT:
                return None
            starts = [s + k * a.size for s in starts for k in range(a.occurs)]
        a = a.parent
    return sorted((s, s + it.size) for s in starts)


def _ranges_meet(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> bool:
    """Whether two sorted lists of byte ranges share a byte."""
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i][0] < b[j][1] and b[j][0] < a[i][1]:
            return True
        if a[i][1] <= b[j][1]:
            i += 1
        else:
            j += 1
    return False


class Gen:
    def __init__(self, prog: Program, structured: bool = False):
        self.comments: Any = None  # #10815: comments.SourceComments of the main program (None: none carried)
        self.write_only_pointers: set[str] = set()  # program.write_only_pointers
        self.link_writes: Callable[[str], list[tuple[int, int]] | None] | None = None  # #10822: link_readonly.reader
        self.link_numbers: Callable[[str], list[tuple[int, int, str]]] | None = None  # #10822: its number-only extents
        self.link_written: tuple | None = None  # this EXEC CICS LINK's
        self.entry_address_pointers: set[str] = set()  # program.entry_address_pointers (#11509)
        self.overlaid_pointers: set[str] = set()  # program.overlaid_pointers (#4771)
        self.pointer_views: set[str] = set()  # program.pointer_views (#4771)
        self.pointer_byte_view_of: dict[
            str, str
        ] = {}  # program.pointer_byte_view_of (#6876): PIC X(4) view -> its pointer
        self.pointer_view_of: dict[str, str] = {}  # program.pointer_view_of (#4771): pure numeric view -> its pointer
        self.p = prog
        # structured: a program with no GO TO / HANDLE -- paragraphs are void methods called in order, no dispatcher
        self.structured = structured
        self.pruned_paras: set[int] = set()
        self.exit_gotos: set[tuple[int, int]] = set()  # proto jumps: GO TOs that are a return (program.exit_gotos)
        self.handle_exits: dict[int, int] = {}  # proto jumps: HANDLE label -> last paragraph before the task ends
        self.skips: set[tuple[int, int]] = set()  # proto jumps: forward GO TOs past running paragraphs (skip_gotos)
        self.leaves: set[tuple[int, int]] = set()  # GO TOs out of a nested PERFORM, thrown as Leave (det/leaves.py)
        self.leave_ranges: dict[tuple[int, int], set[int]] = {}  # PERFORM range -> the Leave targets its sites catch
        self.guarded = False  # structured with a recursive PERFORM: each PERFORM is counted (C20)
        self.ending_paths: dict[int, int] = {}  # proto jumps: GO TO target -> last paragraph before the task ends
        self.lines: list[str] = []
        self.stats: dict[str, Any] = {"statements": 0, "translated": 0, "holes": []}
        self.sentence: str | None = None  # the label of the NEXT SENTENCE block being generated
        # ARITHMETIC-OSVS (#4287, det/osvs.py): the plan of the expression being generated (id(node) -> ALIGN / FOLD)
        # and, inside a condition, the plans of its relations still to generate, in order
        self.osvs: dict = {}
        self.rel_plans: list | None = None
        # inside an intrinsic function's arguments (cob_intr_binop: a zero divisor gives 0, never NaN, #4655)
        self.intr = 0
        # what the last decimal build of the sentence left: (dmax, expr_decp stack), None when nothing (an EVALUATE's
        # condition leaves its state to the next statements of the sentence; a period, a COMPUTE or an IF resets it)
        self.leak: tuple | None = None
        self.items: dict[str, list[L.Item]] = {}
        self.ids: dict[int, str] = {}
        self.storage_of: dict[int, str] = {}
        n = 0
        taken: set[str] = set()
        for rec in prog.records:
            for it in rec.walk():
                self.items.setdefault(it.name, []).append(it)
                n += 1  # FILLER too: an 88 may be on one
                if structured:
                    # the COBOL name in camelCase (acctId); a second item of the name: acctId2, ...
                    base = legal_ident(camel(it.name), "f") if it.name != "FILLER" else f"filler{n}"
                    name, k = base, 1
                    while name in taken or name in JAVA_RESERVED:
                        k += 1
                        name = f"{base}{k}"
                    taken.add(name)
                    self.ids[id(it)] = name
                else:
                    self.ids[id(it)] = f"f{n}_{jname(it.name)}"
        self.taken_names = set(self.ids.values())
        # #4271 COMP-1 / COMP-2 (det.hfp, cobolrt/Hfp): a float is read and written only as a number. field_expr
        # serves a float item only to value_field; any other use -- its bytes, or those of an item that overlaps
        # it (a group holding it, a REDEFINES) -- is refused by name: HFP on z/OS, IEEE on the oracle (register C6)
        self._value_use = 0  # > 0 while value_field asks
        self._init_bytes = 0  # > 0 inside INITIALIZE: a group is walked to its elementary items, never copied
        self._group_copy = 0  # > 0 inside a group MOVE whose two groups lay their float / COMP-5 items alike (#7646)
        self.float_top: int = 0  # id of the COMPUTE expression whose own division may be libcob's NaN (#4675)
        self.numval_store = (
            False  # the statement is float only through FUNCTION NUMVAL: its fixed-point stores are checked (#4741)
        )
        self.fmode: str | None = (
            None  # "LONG" / "SHORT" / "IEEE" (binary64, #5867) while num() generates a floating-point expression
        )
        # ARITH(EXTEND) in effect (program.arith_extend): extended-precision floating point, not modelled
        self.arith_extend = False
        self.float_extents: dict[int, list] = {}  # storage root id -> [(item, first extent, full extent, tables)]
        self.zos_comp5 = False  # #7646: COMP-5 big-endian as z/OS does (declared difference)
        # #11114 (register L8, ASSUMED): LE condition handlers. program.py fills le_entries (SET TO ENTRY target -> the
        # sibling service field of a handler-shaped program of this source) and the refusals; le_slots / le_frame are
        # what the statements used (a procedure-pointer slot per item, an LE frame per activation of this program)
        self.le_entries: dict[str, str] = {}
        self.le_entry_why: dict[str, str] = {}
        self.le_entry_big: set[str] = set()  # handlers whose result_code is big-endian (BINARY, or zos_comp5)
        self.le_ptr_why: dict[str, str] = {}
        self.le_slots: dict[str, str] = {}
        self.le_proc_ptrs: set[str] = set()
        self.le_frame = False
        self.le_labelled = 0  # #11114: the program's SERVICE LABELs (det/bll.py)
        # #11114: the handler programs whose token is a POINTER, and whether this unit registers one (CALL 'CEEHDLR')
        self.le_entry_pointer: set[str] = set()
        self.le_registers = False
        self.le_token_ptrs: dict[str, str | None] = {}  # CEEHDLR token -> why a POINTER one is refused
        self.le_setentry: dict[str, set[str]] = {}  # PROCEDURE-POINTER -> the programs SET TO ENTRY it
        self.le_handlers: dict[int, tuple[str, str]] = {}  # SETENTRY statement -> (target, pointer item)
        self.comp_sqlca = False  # #8121: the SQLCA is declared COMP (IBM copybook): DetSql writes it big-endian
        self.comp5_extents: dict[int, list] = {}  # the same for COMP-5 items of 2+ bytes (#4271, register C7)
        self.comp5_held: dict[
            int, list
        ] = {}  # #7646: the same under zos_comp5 (held big-endian), for the byte-crossing refusals
        self.sqlca_extents: dict[int, list] = {}  # #7646: the SQLCA's COMP-5 items
        self.sql_handoff = False  # the SQL lane is naming the SQLCA group for DetSql (sql.py)
        self.sqlca_bytes = False  # a statement read the SQLCA's COMP-5 bytes (as a group or a REDEFINES)
        self.root_of: dict[int, int] = {}  # id(record) -> id(its storage root)
        # condition-name methods: id(88 item) -> (Java method name, the test's body); in order of first use
        self.cond_methods: dict[int, tuple[str, str, L.Item]] = {}
        self.conds: dict[str, list[L.Item]] = {}
        for rec in prog.records:
            for it in rec.walk():
                for c in it.conditions:
                    self.conds.setdefault(c.name, []).append(c)
        self.paragraphs = prog.proc.paragraphs
        self.para_index = {p.name: i for i, p in enumerate(prog.proc.paragraphs)}
        # #5560 ALTER: paragraph index -> its GO TO's target slot (a Java int field), for each paragraph an ALTER names
        # whose only statement is a GO TO without DEPENDING (IBM, ALTER: a paragraph of one sentence, one GO TO)
        self.alter_slots: dict[int, str] = {}
        # det/loops.py (program.JumpPlan): the loop head, its arms that return, the paragraphs that loop, each altered GO TO's targets
        self.head: int | None = None
        self.arms: set[int] = set()
        self.again: set[int] = set()
        self.alter_targets: dict[int, list[str]] = {}
        self.alter_fields: list[str] = []
        for para in prog.proc.paragraphs:
            for st in S.walk(para.body):
                for name, _ in st.data.get("pairs", []) if st.kind == "ALTER" else []:
                    i = self.para_index.get(name)
                    if i is not None and i not in self.alter_slots and self._alterable(prog.proc.paragraphs[i]):
                        self.alter_slots[i] = f"alt{i}"
                        t = prog.proc.paragraphs[i].body[0].data["targets"]
                        first = self.para_index.get(t[0], -1) if t else -1
                        self.alter_fields.append(f"    private int alt{i} = {first};")
        self.consts: dict[str, str] = {}
        self.dcs: dict[
            tuple, tuple
        ] = {}  # ARITHMETIC-OSVS: libcob's decimal constants (Cobol.Dc): key -> (name, value)
        self.tmp = 0
        self.cur = 0
        self.cics: Cics | None = None
        self.copy_dirs: list = []
        self.engine: EngineCopies | None = None  # #4528: the estate's declared code pages
        self.lifted: dict[int, str] = {}  # id(item) -> "X" (a String of its length) | "BIN" (a long) -- B3
        self.dto_classes = False  # proto `classes`: a DTO converts by its own readRecord / toRecord
        self.records: list[L.Item] = []  # the program's 01 / 77 levels
        self.trunc_opt = False  # TRUNC(OPT): a binary item stops on a value past its PICTURE
        self.typed_initialize = False  # proto `carry`: INITIALIZE sets typed items by assignment
        self.init_call = False  # proto `initcall`: a long INITIALIZE of a record is one call
        self.init_methods: dict[tuple, str] = {}  # (the record's method name, its statements) -> the name given
        self.area: L.Item | None = None  # proto `linkage`: DFHCOMMAREA, when its text items are typed fields
        self.violations: set[str] = set()  # lifted items used through their bytes: this translation is discarded
        # typed groups: a group holding lifted items keeps its bytes for whole-group uses -- packed from the typed
        # fields before one, unpacked into them after a write (gen.statement) -- instead of being a violation
        self.sync_groups = False
        self.synced: dict[int, L.Item] = {}  # every group so used: its pack_ / unpack_ methods are emitted
        # #10822: a plain item redefining a group with typed items (or redefined by it): a use of it is a use of the
        # group's bytes, synced as one (program.redefines_aliases); alias Java name -> group id, and the aliases read
        # in a condition (their packed_<alias>() helper is emitted)
        self.alias_of: dict[int, L.Item] = {}
        # #10822: what the statement's FORMATTIME writes, (operand, (length, digit offsets) or None): digit_written
        self.digit_targets: list = []
        self.screen_digits: set[int] = set()  # #10822: MOVEs into a PIC 9 item whose sender a class test proved digits
        self.zero_unseen: set[int] = set()  # #10822: signed items whose zero's sign nothing observes (det/zero_sign.py)
        self.screened = False  # the statement being written is one of them
        self.alias_group: dict[str, int] = {}
        self.alias_helpers: dict[str, str] = {}
        self.initialized: set[int] = set()  # #10822: synced numbers to unpack (INITIALIZE, a counter)
        # proto `variants` (program.record_variants): id(01 view) -> (id(family target), view index); family -> {k: view}
        self.variant: dict[int, tuple[int, int]] = {}
        self.variant_views: dict[int, dict[int, L.Item]] = {}
        self.variant_target: dict[int, L.Item] = {}
        self.view_need: dict[int, dict[int, list[L.Item]]] = {}  # this statement's typed uses: family -> view -> items
        self.view_release: dict[int, list[L.Item]] = {}  # this statement's byte uses of a variant family
        self.variant_bytes: dict[int, str] = {}  # a variant view's typed item -> a Field over its bytes
        self._live: dict[int, bool] = {}
        self.views_used: set[int] = set()  # families some statement switched or released (their methods are emitted)
        self.view_named: set[int] = set()  # variant-view items some statement reads or sets by name (#10905)
        self.view_shown: set[int] = set()  # variant-view numbers DISPLAY reads through the view (#10905)
        self.cond_views: dict[int, tuple[list, dict]] = {}  # an 88 method's own view needs, re-registered at each use
        self.touched: dict[int, bool] = {}  # this statement's synced groups -> written (else only read)
        self.io_typed: set[int] = set()  # #10822: group members this statement assigns from the runtime
        self._reading = 0  # > 0 while an operand is only read
        self.java_root: Path | None = None  # the generated project's src/main/java
        self.id_methods: dict = {}  # entity -> its id_<entity> method lines (det.entity)  # where the program's copybooks are (a DTO field's declaration is read there)  # det.cics.Cics for a CICS program
        self.sql: Any = None  # det.sql.Sql for a program with EXEC SQL
        self.dli_pcbs: list[str] | None = None  # #4893: the PCBs IMS passes at ENTRY 'DLITCBL' (det/dli.py)
        self.clock = "clock.currentDate()"  # FUNCTION CURRENT-DATE outside CICS
        self.uses_set_address = False  # #4767: a CICS SET ADDRESS OF aliases a storage; initialState() undoes it
        self.uses_mvs = False  # #5856: a batch pointer addresses a z/OS control block (DetMvs, register A2)
        self.uses_random = False  # FUNCTION RANDOM: the program keeps a run unit's sequence (Funcs.Random)
        self.ports: Any = None  # #10906 (proto `ports`): det/ports.Ports, set by program.py before translation
        self.callees: dict[str, str] = {}  # CALLed program -> the ObjectProvider field of its service
        self.entry_tested = False  # #5106: a condition read the `present` flags
        self.entry_items: dict[str, int] = {}  # #5106: a sibling's USING item -> its position (ADDRESS OF = NULL)
        self.sibling_why: dict[str, str] = {}  # #5106: a sibling whose own translation is refused -> why
        self.siblings: set[str] = set()  # #5106: the other programs of this program's source (no service of their own)
        # CALLed program -> its handleCall parameter types (CobolRef<String>, or a contract DTO for a group item)
        self.callee_types: dict[str, list[str]] = {}
        self.callee_returns: dict[
            str, bool
        ] = {}  # #5106: a sibling whose entry returns its RETURNING item (not RETURN-CODE)
        self.callee_sizes: dict[str, list[int]] = {}  # #5106: a sibling's USING item lengths
        self.callee_modes: dict[str, list[str]] = {}  # #11114: each of them "REFERENCE" or "VALUE"
        self.sibling_counts: dict[str, int] = {}  # #11114: how many USING items a sibling takes
        self.callee_pointers: dict[str, list[list[int]]] = {}  # #11114: the POINTER offsets of a sibling's items
        self.anchor_records: frozenset[str] = frozenset()  # #11114: the records SET ADDRESS OF re-addresses
        # the COMMAREA codec (det.cics.Cics) a DTO crosses storage with: the CICS one, or made on first use for a batch
        # program
        self.dto_codecs: Cics | None = None
        self.dto_codecs_factory: Callable[[], Cics] | None = None
        self.entities: set = set()
        # SPECIAL-NAMES alphabets (name -> the definition's tokens, program.alphabets) and PROGRAM COLLATING
        # SEQUENCE: a SORT / MERGE's collating sequence
        self.alphabets: dict[str, list[str]] = {}
        self.program_collating: str | None = None
        # the PROGRAM COLLATING SEQUENCE's Sort.Collating once a relation condition compares under it (#4539): the
        # service's COLLATING constant
        self.pcs_used: str | None = None
        self.sorts_table = False  # a SORT of a table (format 2): the runtime's Sort is imported without an SD file
        self._national_use = False  # #11114: inside one of the statements a national item is read by (resolve)

    # ---- references ---------------------------------------------------------------------------------------------
    def resolve(self, ref: E.Ref) -> L.Item:
        if ref.name == "RETURN-CODE" and not self.items.get(ref.name):
            ref = E.Ref("GG-RETURN-CODE")
        if ref.name == "JSON-CODE" and not self.items.get(ref.name):
            ref = E.Ref("GG-JSON-CODE")
        if ref.name == "XML-CODE" and not self.items.get(ref.name):
            ref = E.Ref("GG-XML-CODE")
        if ref.name == "XML-EVENT" and not self.items.get(ref.name):
            ref = E.Ref("GG-XML-EVENT")
        if ref.name == "XML-TEXT" and not self.items.get(ref.name):
            ref = E.Ref("GG-XML-TEXT")
        if ref.name == "JSON-STATUS" and not self.items.get(ref.name):
            ref = E.Ref("GG-JSON-STATUS")
        if ref.name == "SORT-RETURN" and not self.items.get(ref.name):
            ref = E.Ref("GG-SORT-RETURN")
        cands = self.items.get(ref.name, [])
        if ref.qualifiers:

            def ok(it: L.Item) -> bool:
                names = []
                a = it.parent
                while a is not None:
                    names.append(a.name)
                    a = a.parent
                if it.section == "FILE" and it.fd:
                    names.append(it.fd)
                return all(q in names for q in ref.qualifiers)

            cands = [c for c in cands if ok(c)]
        if len(cands) != 1:
            raise Untranslatable(f"{ref.name}: {_missing_item(ref.name) if not cands else 'ambiguous'}")
        why = p_unmodelled(cands[0])
        if why:
            raise Untranslatable(why)
        if cands[0].category == "NATIONAL" and not self._national_use:  # #11114 (register X86): a closed list
            raise Untranslatable(
                f"{ref.name}: a national item is read by MOVE SPACE, MOVE XML-NTEXT and FUNCTION DISPLAY-OF only "
                "(national / DBCS data, #4272)"
            )
        return cands[0]

    def national_field(self, e) -> str | None:
        """#11114: the Field of `e` where it names a whole national item (PIC N USAGE NATIONAL), else None."""
        if not isinstance(e, E.Ref) or e.qualifiers or e.subscripts or e.refmod is not None:
            return None
        cands = self.items.get(e.name, [])
        if len(cands) != 1 or cands[0].category != "NATIONAL":
            return None
        self._national_use = True
        try:
            return self.field_expr(e)
        finally:
            self._national_use = False

    def is_xml_ntext(self, e) -> bool:
        """#11114: the XML-NTEXT special register. It is zero-length here: an XML PARSE of an alphanumeric document
        raises a national event only for a character reference outside ASCII, and XmlParse stops on one."""
        return isinstance(e, E.Ref) and e.name == "XML-NTEXT" and not self.items.get(e.name) and e.refmod is None

    def resolve_cond(self, ref: E.Ref) -> L.Item | None:
        cands = self.conds.get(ref.name, [])
        if ref.qualifiers:
            cands = [c for c in cands if c.parent and (c.parent.name in ref.qualifiers or any(
                q in _ancestors(c.parent) for q in ref.qualifiers))]  # fmt: skip
        return cands[0] if len(cands) == 1 else None

    def pointer_item(self, name: str, ref: E.Ref | None = None) -> str:
        """#4771 (X47): the Field of a plain USAGE POINTER item the pointer lane works on. A pointer a REDEFINES overlays
        (ZECS001's CACHE-ADDRESS-X: ADD n TO the address) is refused: a handle is no number to do arithmetic on.
        #5079: `ref` is an element of a pointer table (`TBL(I)`, one subscript per OCCURS level): its own 8-byte Field,
        a handle like any other. A table named without subscripts is refused (it would silently be its first element)."""
        it = self.resolve(E.Ref(name.upper()))
        levels = len(_occurs_chain(it))
        subscripts = len(ref.subscripts) if ref is not None else 0
        if it.usage != "POINTER" or subscripts != levels:
            why = " (a pointer table named without its subscripts)" if levels and not subscripts else ""
            raise Untranslatable(f"{name}: not a plain USAGE POINTER item{why}")
        if name.upper() in self.overlaid_pointers:
            raise Untranslatable(f"{name}: a pointer a REDEFINES overlays (pointer arithmetic is not modelled)")
        return self.field_expr(ref if ref is not None else E.Ref(name.upper()))

    def view_pointer(self, e) -> str | None:
        """#4771 (X47): the pointer a plain reference to a pure numeric view of one (program.pointer_view_of) names."""
        if isinstance(e, E.Ref) and not e.subscripts and e.refmod is None and not e.qualifiers:
            return self.pointer_view_of.get(e.name.upper())
        return None

    def pointer_lane(self) -> tuple[str, str]:
        """The runtime a pointer's handle lives in, and its task argument: a CICS task's storage (X47), or in batch the
        z/OS control blocks the run's stated job step lays (#5856, register A2: DetMvs)."""
        if self.cics is not None:
            return "DetCics", "task, "
        self.uses_mvs = True
        return "DetMvs", ""

    def pointer_view_statement(self, s: S.Stmt, ind: str) -> list[str] | None:
        """#4771 (X47): the idioms a numeric view of a POINTER is modelled for -- `ADD|SUBTRACT n TO|FROM view` and
        `COMPUTE view = view + n` / `view - n` (#5856: CBSTM03A's `COMPUTE BUMP-TIOT = BUMP-TIOT + LENGTH OF TIOT-SEG`)
        move the pointer along its block by n bytes (ZECS001's `ADD ZF-LENGTH TO CACHE-ADDRESS-X`) and `MOVE view TO
        view` copies the address (`MOVE CACHE-ADDRESS-X TO SAVE-ADDRESS-X`). The view's bytes are never read as a number
        (a handle is no number): any other use still falls to field_expr's refusal. None: not one of these."""
        d = s.data
        if s.kind == "MOVE":
            src = self.view_pointer(d["from"])
            dst = [self.view_pointer(t) for t in d["to"]]
            if src is None or not dst or None in dst:
                return None
            lane, _ = self.pointer_lane()
            return [f"{ind}{lane}.copyPointer({self.pointer_item(p)}, {self.pointer_item(src)});" for p in dst if p]
        if s.kind == "COMPUTE" and not s.phrases:
            targets = d["targets"]
            e = d["expr"]
            if len(targets) != 1 or targets[0][1] or not isinstance(e, E.Bin) or e.op not in ("+", "-"):
                return None
            ptr = self.view_pointer(targets[0][0])
            left = e.left
            if ptr is None or not isinstance(left, E.Ref) or self.view_pointer(left) != ptr:
                return None
            if targets[0][0].name.upper() != left.name.upper():
                return None
            op, operand = ("+=" if e.op == "+" else "-="), e.right
        elif s.kind == "ARITH" and d["op"] in ("+=", "-=") and not s.phrases:
            targets = d.get("targets") or []
            if len(targets) > 1 or len(d["operands"]) > 1:
                return self.pointer_view_receivers(s, ind)
            if len(targets) != 1 or targets[0][1]:
                return None
            ptr = self.view_pointer(targets[0][0])
            if ptr is None:
                return None
            op, operand = d["op"], d["operands"][0]
        else:
            return None
        lane, task = self.pointer_lane()
        n = self.num(operand)
        sign = "" if op == "+=" else "-"
        cs = "" if lane == "DetCics" else ", CS"
        return [f"{ind}{lane}.advancePointer({task}{self.pointer_item(ptr)}, {sign}({n}).longValueExact(){cs});"]

    def pointer_view_receivers(self, s: S.Stmt, ind: str) -> list[str] | None:
        """#11114 (X47): `ADD a [b ...] TO r1 r2 ...` / `SUBTRACT ... FROM r1 r2 ...` where some receivers are numeric views of a
        POINTER (DBB EPSCSMRI's `ADD CMP-TMPA TO XML2LS-LANG-BUFFER-ADDRESS XML2LS-CONVERTED-LENGTH`). IBM adds the sum of the
        operands to each receiver in turn, so each view receiver advances its pointer by that sum and the rest are added as
        the statement would be without them. The sum is taken once, before any receiver changes, so a receiver that is also
        an operand is refused (its value would depend on the order), as is ROUNDED on a view, a phrase, or GIVING.
        None: no receiver is a view (the statement is not this one's)."""
        d = s.data
        if d.get("giving") is not None or d.get("remainder") is not None or s.phrases:
            return None
        targets = d.get("targets") or []
        views = [t for t in targets if self.view_pointer(t[0])]
        if not views:
            return None
        if any(t[1] for t in views):
            raise Untranslatable("ROUNDED on a numeric view of a POINTER (pointer arithmetic is not modelled)")
        names = {t[0].name.upper() for t in targets}
        for o in d["operands"]:
            if not isinstance(o, (E.Ref, E.Lit)) or (isinstance(o, E.Ref) and o.name.upper() in names):
                raise Untranslatable("an operand that is also a receiver of a POINTER view's ADD (order-dependent)")
        total = d["operands"][0]
        for o in d["operands"][1:]:
            total = E.Bin("+", total, o)
        lane, task = self.pointer_lane()
        sign = "" if d["op"] == "+=" else "-"
        cs = "" if lane == "DetCics" else ", CS"
        n = self.num(total)
        out = []
        for t in views:
            ptr = self.view_pointer(t[0])
            if ptr is None:
                continue
            out.append(f"{ind}{lane}.advancePointer({task}{self.pointer_item(ptr)}, {sign}({n}).longValueExact(){cs});")
        rest = [t for t in targets if t not in views]
        if rest:
            out += self._statement(replace(s, data={**d, "targets": rest}), ind)[1:]
        return out

    def address_record(self, name: str) -> str:
        """#4771 (X47): the Field of a LINKAGE 01 record whose storage a pointer can address (it has storage of its own)."""
        it = self.resolve(E.Ref(name.upper()))
        if getattr(it, "level", None) not in (None, 1):
            raise Untranslatable(
                f"ADDRESS OF {name}: a subordinate item is an offset into its record, not a LINKAGE 01 record "
                "(address it with SET ADDRESS OF / SET pointer TO ADDRESS OF)"
            )
        if getattr(it, "section", None) != "LINKAGE" or getattr(it, "level", None) != 1:
            raise Untranslatable(f"ADDRESS OF {name}: not a LINKAGE 01 record (not modelled)")
        return self.field_expr(E.Ref(name.upper()))

    def address_item(self, of: str | E.Ref, le_token: bool = False) -> tuple[str, bool]:
        """#4771 (X47): `ADDRESS OF name` as a source of SET: (the Field, whether it is a windowed item). A LINKAGE 01
        record is its own storage (address_record); any other single item of WORKING-STORAGE or LINKAGE (ZECS001's
        ZF-DATA, or a WORKING-STORAGE record) is an offset into its section's or record's storage, which a record set
        onto it views through a Storage window (Storage.base). Refused: a table element, another section's item."""
        ref = of if isinstance(of, E.Ref) else E.Ref(of.upper())  # a Ref: a qualified name (#11114)
        name = ref.name
        it = self.resolve(ref)
        if getattr(it, "section", None) == "LINKAGE" and getattr(it, "level", None) == 1:
            return self.address_record(name), False
        sections: tuple[str, ...] = ("WORKING-STORAGE", "LINKAGE")
        # #11114: an LE token may point at the caller's LOCAL-STORAGE; a batch program's own is a storage like any other
        if le_token or self.cics is None:
            sections += ("LOCAL-STORAGE",)
        if getattr(it, "section", None) not in sections:
            raise Untranslatable(f"ADDRESS OF {name}: not an item of WORKING-STORAGE or LINKAGE (not modelled)")
        in_table = it.occurs > 1
        walker = it.parent
        while walker is not None and not in_table:
            in_table = walker.occurs > 1
            walker = walker.parent
        if in_table:
            raise Untranslatable(f"ADDRESS OF {name}: a table element (not modelled)")
        return self.field_expr(ref), True

    def batch_set_address(self, record: str, of: str | E.Ref) -> list[str]:
        """#11114: `SET ADDRESS OF record TO ADDRESS OF item` in a batch program: the LINKAGE record views the item's
        storage (DetMvs.setAddressOfItem) until initialState() undoes it. An item of LINKAGE is at the address its 01
        record has: a USING / RETURNING record's own bytes (an OMITTED one stops by name), else the one a SET ADDRESS
        OF gave it (a record with none stops by name). Refused: a USING / RETURNING record as the target (the CALL
        entry writes its own bytes)."""
        ref = of if isinstance(of, E.Ref) else E.Ref(of.upper())
        it = self.resolve(ref)
        if record in self.p.proc.using or record == self.p.proc.returning:
            raise Untranslatable(f"SET ADDRESS OF {record}: a USING or RETURNING item (not modelled)")
        rec = self.address_record(record)
        source, _ = self.address_item(ref)
        root = it
        while root.parent is not None:
            root = root.parent
        for x in root.walk():  # the record views the storage after the item too: none of it can be a typed field
            if id(x) in self.lifted:
                self.violate(x)
        self.uses_mvs = self.uses_set_address = True
        guard: list[str] = []
        if root.section == "LINKAGE":
            missing = None
            if root.name in self.entry_items:  # a sibling's USING item: the caller may have passed OMITTED
                self.entry_tested = True
                k = self.entry_items[root.name]
                missing = f"present.length > {k} && !present[{k}]"
            elif root.name not in self.p.proc.using and root.name != self.p.proc.returning:
                missing = f"!{source}.storage().aliased()"
            if missing:
                why = f"SET ADDRESS OF an item of LINKAGE record {root.name}, which has no address here: not modelled"
                guard = [f"if ({missing}) {{", f'    throw new UnsupportedOperationException("{why}");', "}"]
        return [*guard, f"DetMvs.setAddressOfItem({rec}, {source});"]

    def field_expr(self, ref: E.Ref) -> str:
        it = self.resolve(ref)
        if it.category == "FLOAT":  # #4271: a float's value only (value_field), never its bytes (register C6)
            if not self._value_use or ref.refmod is not None:
                raise Untranslatable(f"{ref.name}: the bytes of a {it.usage} item ({FLOAT_BYTES})")
        elif not self._init_bytes:
            if it.name.upper() in self.pointer_views:
                raise Untranslatable(
                    f"{ref.name}: a REDEFINES overlays a POINTER with it (pointer arithmetic is not modelled)"
                )
            over = None if self._group_copy else self.overlaps_float(it)
            if over is not None:
                raise Untranslatable(
                    f"{ref.name}: its bytes hold {over.name} {over.usage}, {self.overlap_how(it, over)} ({FLOAT_BYTES})"
                )
            if self._group_copy:
                pass  # the copy keeps each number's bytes where they were: no byte order or format is read (#7646)
            elif it.usage == "COMP-5":  # #4271 (C7): a reference modification names the bytes of a number
                if ref.refmod is not None and not self.zos_comp5:
                    raise Untranslatable(f"{ref.name}: the bytes of a COMP-5 item ({COMP5_BYTES})")
            else:
                over = self.overlaps_float(it, self.comp5_extents)
                if over is not None:
                    raise Untranslatable(
                        f"{ref.name}: its bytes hold {over.name} COMP-5, {self.overlap_how(it, over)} ({COMP5_BYTES})"
                    )
                if (
                    self.sqlca_extents
                    and not self.sql_handoff
                    and self.overlaps_float(it, self.sqlca_extents) is not None
                ):
                    self.sqlca_bytes = True  # #7646: the bytes are read: translate() holds the program big-endian
        packed = self.check_lift(it)
        base = self.variant_bytes.get(id(it)) if id(it) in self.lifted else self.ids.get(id(it))
        if base is None:
            raise Untranslatable(f"{ref.name}: FILLER")
        out = f"\x00PACK:{base}\x00" if packed else base  # resolved by after_statement
        if ref.subscripts:
            levels = list(_occurs_chain(it))
            if len(levels) != len(ref.subscripts):
                raise Untranslatable(f"{ref.name}: {len(ref.subscripts)} subscripts for {len(levels)} OCCURS levels")
            for lvl, sub in zip(levels, ref.subscripts, strict=True):
                out += f".at({self.int_expr(sub)}, {lvl.size})"
        elif _occurs_chain(it):
            pass  # an unsubscripted table reference: the first occurrence (a group / whole-table move uses the group)
        if ref.refmod is not None:
            start, length = ref.refmod
            out += f".ref({self.int_expr(start)}, {('Integer.valueOf(' + self.int_expr(length) + ')') if length is not None else 'null'})"
        return out

    def value_field(self, ref: E.Ref) -> str:
        """field_expr for a use of the item's value (a number read, stored, compared or displayed): the one way a
        COMP-1 / COMP-2 item is named (#4271)."""
        self._value_use += 1
        try:
            return self.field_expr(ref)
        finally:
            self._value_use -= 1

    def check_record_bytes(self, record: L.Item | None, what: str) -> None:
        """A file or sort record read or written as bytes (#4271, C6 / C7): a COMP-1 / COMP-2 or COMP-5 item in it has
        the oracle's bytes in the file, not z/OS's. Never reached through field_expr (the record is named by its FD)."""
        if record is None:
            return
        over = self.overlaps_float(record)
        if over is not None:
            raise Untranslatable(f"{what}: the record holds {over.name} {over.usage} ({FLOAT_BYTES})")
        over = self.overlaps_float(record, self.comp5_extents)
        if over is not None:
            raise Untranslatable(f"{what}: the record holds {over.name} COMP-5 ({COMP5_BYTES})")

    @staticmethod
    def overlap_how(it: L.Item, over: L.Item) -> str:
        """How `it` covers the float / COMP-5 item `over`: a group holding it, or a REDEFINES overlay (#7646)."""
        walker = over.parent
        while walker is not None:
            if walker is it:
                return "as a group holding it"
            walker = walker.parent
        return "as a REDEFINES overlay of the same storage"

    def overlaps_float(self, it: L.Item, extents: dict[int, list] | None = None) -> L.Item | None:
        """The float item whose bytes `it` (not a float) covers -- as a group holding it, or a REDEFINES over it -- or
        None. Items in the same table compare one occurrence; otherwise whole tables. `extents` names another set of
        items (the COMP-5 ones, #4271 C7)."""
        extents = self.float_extents if extents is None else extents
        if not extents or it.record is None:
            return None
        floats = extents.get(self.root_of.get(id(it.record), id(it.record)), [])
        if not floats:
            return None
        first, full, tables = _extents(it)
        mine = None  # its exact byte ranges, computed once, only when some float lies outside its tables
        for f, ffirst, ffull, ftables in floats:
            if set(tables) & set(ftables):
                a, b = first, ffirst
            else:
                a, b = full, ffull
                if a[0] < b[1] and b[0] < a[1]:
                    # the whole tables meet: a REDEFINES of a record by a table is judged by the bytes each
                    # occurrence really covers (#11114: a PIC X name at 0-39 of each 49-byte entry meets no COMP-5
                    # item at 40-47 of the redefined view)
                    mine = _byte_ranges(it) if mine is None else mine
                    theirs = _byte_ranges(f)
                    if mine is not None and theirs is not None:
                        if _ranges_meet(mine, theirs):
                            return f
                        continue
            if a[0] < b[1] and b[0] < a[1]:
                return f
        return None

    def float_item(self, e) -> L.Item | None:
        """The COMP-1 / COMP-2 item `e` names as a number (a reference modification names bytes: None)."""
        if isinstance(e, E.Ref) and e.refmod is None:
            try:
                it = self.resolve(e)
            except Untranslatable:
                return None
            return it if it.category == "FLOAT" else None
        return None

    def has_float(self, e) -> bool:
        if isinstance(e, E.Ref):
            return self.float_item(e) is not None
        if isinstance(e, E.Bin):
            return self.has_float(e.left) or self.has_float(e.right)
        if isinstance(e, E.Neg):
            return self.has_float(e.operand)
        return False

    def float_mode(self, exprs: list, receivers: list, multiply: bool = False) -> str | None:
        """IBM's evaluation mode of an arithmetic statement (6.4 Programming Guide, SC27-8714-03, Appendix A,
        "Floating-point data and intermediate results"): None (fixed point) unless a receiver or operand is COMP-1 /
        COMP-2; then "SHORT" if every receiver and operand is COMP-1 and there is no multiplication or
        exponentiation, else "LONG" (ARITH(COMPAT))."""
        refs: list = list(receivers)
        other = False  # an operand that is no data item (a literal, a function, a figurative)
        numval = False  # an operand that is FUNCTION NUMVAL / NUMVAL-C: a long floating-point value (#4741)

        def walk(e) -> None:
            nonlocal other, multiply, numval
            if self.is_numval(e):
                numval = True
                other = True
            elif isinstance(e, E.Ref):
                refs.append(e)
            elif isinstance(e, E.Bin):
                multiply = multiply or e.op in ("*", "**")
                walk(e.left)
                walk(e.right)
            elif isinstance(e, E.Neg):
                walk(e.operand)
            else:
                other = True

        for e in exprs:
            walk(e)
        items = [self.float_item(r) for r in refs]
        # IBM: an operand that is "a reference to a numeric intrinsic function results in floating-point arithmetic
        # when ... the function is a floating-point function" (Programming Guide, "Floating-point evaluations");
        # NUMVAL and NUMVAL-C return long floating point (register C6, #4741)
        self.numval_store = numval and not any(items)
        if not any(items) and not numval:
            return None
        return (
            "SHORT"
            if not other and not multiply and all(x is not None and x.usage == "COMP-1" for x in items)
            else "LONG"
        )

    @staticmethod
    def is_numval(e) -> bool:
        """FUNCTION NUMVAL / NUMVAL-C of one argument (a long HFP operand, Hfp.numval)."""
        return (
            isinstance(e, E.Func)
            and e.name in ("NUMVAL", "NUMVAL-C")
            and len(e.args) == 1
            and not isinstance(e.args[0], tuple)
        )

    # ---- ARITHMETIC-OSVS (#4287) ------------------------------------------------------------------------------
    def osvs_leaf(self, e) -> O.Leaf:
        """What cobc's decimal_expand does with a data item or a FUNCTION (det/osvs.py)."""
        if isinstance(e, E.Func):
            return O.Leaf("FUNC", 0, True)
        it = self.resolve(e)
        if it.level == 88:
            return O.Leaf("COND", 0, False)
        scale = it.scale if it.category in ("NUMERIC", "NUMERIC-EDITED") else 0
        # a binary item of scale 0 is loaded as an integer (cob_decimal_set_llint): no places pushed
        binary = it.usage in ("BINARY", "COMP-5", "INDEX") and scale == 0 and e.refmod is None
        return O.Leaf("ITEM", scale, not binary)

    def odo_tables(self, it) -> list:
        """The OCCURS DEPENDING ON tables inside a group item (not the item itself), outermost first."""
        return [d for d in it.walk() if d is not it and d.depending]

    def length_of(self, e: E.LengthOf) -> str:
        """LENGTH OF as a BigDecimal expression. IBM (Enterprise COBOL 6.4 Language Reference, LENGTH OF special
        register): the length of a group holding an OCCURS DEPENDING ON table is that of the occurrences the ODO
        object holds when the register is read, not the table's maximum. A table's own element (subscripted) and a
        group without one stay the declared size (#5076)."""
        it = self.resolve(e.ref)
        if e.ref.subscripts:
            return f"BigDecimal.valueOf({it.size})"  # #5076: an element
        static = it.size * it.occurs
        tables = self.odo_tables(it) if it.occurs == 1 and not it.depending else []
        if not tables:
            return f"BigDecimal.valueOf({static})"
        if len(tables) > 1:
            raise Untranslatable(f"LENGTH OF {it.name}: more than one OCCURS DEPENDING ON inside it (not modelled)")
        t = tables[0]
        cnt = self.num(E.Parser(E.tokenize(t.depending)).ref())
        return (
            f"BigDecimal.valueOf({static}).subtract(BigDecimal.valueOf({t.size})"
            f".multiply(BigDecimal.valueOf({t.occurs}).subtract({cnt})))"
        )

    def osvs_length(self, e: E.LengthOf) -> int:
        it = self.resolve(e.ref)
        # #5076: TERM-LINES(1) is one element, not the table
        return it.size if e.ref.subscripts else it.size * it.occurs

    @contextlib.contextmanager
    def osvs_plan(self, plan: dict):
        outer, self.osvs = self.osvs, plan
        try:
            yield
        finally:
            self.osvs = outer

    def plan_arith(self, expr, receivers: list, operands_first: bool = False) -> dict:
        """The plan of an arithmetic statement's expression, its receivers' places counted (build_decimal_assign)."""
        scales = []
        for t in receivers:
            it = self.resolve(t) if isinstance(t, E.Ref) else None
            if it is not None and it.category in ("NUMERIC", "NUMERIC-EDITED"):
                scales.append(it.scale)
            elif it is not None:
                scales.append(0)
        dmax_in = self.leak[0] if self.leak is not None else -1
        self.leak = None
        try:
            return O.plan_compute(expr, scales, self.osvs_leaf, self.osvs_length, operands_first, dmax_in)
        except O.OsvsError as e:
            raise Untranslatable(f"ARITHMETIC-OSVS: {e} (#4287)") from e

    def cond_relations(self, c, out: list) -> None:
        """The relations of a condition in the order cond() generates them, each with its operands in cobc's order."""
        if isinstance(c, (E.And, E.Or)):
            self.cond_relations(c.left, out)
            self.cond_relations(c.right, out)
        elif isinstance(c, E.Not):
            self.cond_relations(c.cond, out)
        elif isinstance(c, E.CondName):
            if c.abbrev is not None and self.resolve_cond(c.ref) is None:
                rel = E.Rel(c.abbrev[0], c.abbrev[1], c.ref)
                if not (
                    self.null_relation(rel)
                    or self.pointer_relation(rel)
                    or self.byte_view_relation(rel) is not None
                    or self.view_zero_relation(rel) is not None
                ):
                    out.append(self._relation(c.abbrev[1], c.ref, c.abbrev[0] == "="))
        elif isinstance(c, E.ClassCond):
            if c.kind in ("POSITIVE", "NEGATIVE", "ZERO"):
                out.append(self._relation(c.operand, E.Fig("ZEROS")))  # cobc: x > ZERO, a constant
        elif (
            isinstance(c, E.Rel)
            and not self.null_relation(c)
            and not self.pointer_relation(c)
            and self.byte_view_relation(c) is None
            and self.view_zero_relation(c) is None
        ):
            out.append(self._relation(c.left, c.right, c.op == "="))

    @staticmethod
    def _relation(x, y, equality: bool = False) -> O.Relation:
        return O.Relation(x, y, equality)

    def field_constant(self, ref: E.Ref, lit, equality: bool) -> bool:
        """Whether cobc decides a relation of a USAGE DISPLAY item with a literal at compile time (cobc/tree.c
        compare_field_literal): a literal longer than an alphanumeric item, or with more decimals or more integer
        digits than a numeric one, makes = / NOT = constant -- and, for more integer digits, < > <= >= on a numeric
        item too. Such a relation is neither walked nor built (#4287)."""
        try:
            it = self.resolve(ref)
        except Untranslatable:
            return False
        if it.usage != "DISPLAY" or it.level == 88:
            return False
        if isinstance(lit, O.Num):
            data, lscale = lit.digits, lit.scale
        elif isinstance(lit, E.Fig):  # ZERO: cb_zero_lit
            data, lscale = "0", 0
        elif isinstance(lit, E.Lit) and isinstance(lit.value, str):
            data, lscale = lit.value, 0
        else:
            return False
        refmod_length = 0
        if ref.refmod is not None:
            start, length = ref.refmod
            if length is not None and isinstance(length, E.Lit) and isinstance(length.value, Decimal):
                refmod_length = int(length.value)
            elif isinstance(start, E.Lit) and isinstance(start.value, Decimal) and length is None:
                refmod_length = it.size - int(start.value) + 1
            else:
                return False
        lit_length = len(data.rstrip(" "))
        numeric = it.category in ("NUMERIC", "NUMERIC-EDITED")
        if not numeric or refmod_length:
            return equality and lit_length > (refmod_length or it.size)
        fscale = it.scale
        if fscale < 0 or not data.isdigit():
            return False
        if set(data) == {"0"}:
            i, scale = 0, 0
        else:
            lit_start = len(data) - len(data.lstrip("0"))
            lit_length -= lit_start
            scale, i, j = lscale, lit_length, len(data)
            while scale > 0 and j > 0 and data[j - 1] == "0":
                scale, i, j = scale - 1, i - 1, j - 1
        if scale > 0 and fscale < scale:
            return equality
        if i - scale > 0 and it.size - fscale >= 0 and i - scale > it.size - fscale:
            return equality or it.category == "NUMERIC"
        return False

    def plan_relations(self, groups: list[list[O.Relation]], evaluate: bool = False) -> list[dict]:
        state_in, self.leak = (None if evaluate else self.leak), None
        try:
            out = O.plan_condition(groups, self.osvs_leaf, self.osvs_length, evaluate, state_in, self.field_constant)
        except O.OsvsError as e:
            raise Untranslatable(f"ARITHMETIC-OSVS: {e} (#4287)") from e
        self.leak = out if evaluate else None
        return [r.plan for g in groups for r in g]

    @contextlib.contextmanager
    def relations_planned(self, plans: list[dict]):
        outer, self.rel_plans = self.rel_plans, list(plans)
        try:
            yield
            if self.rel_plans:
                raise Untranslatable("ARITHMETIC-OSVS: a condition's relations out of step with their plan (#4287)")
        finally:
            self.rel_plans = outer

    @contextlib.contextmanager
    def relation(self):
        """One relation being generated: its plan, the next of the condition's (none outside a planned one)."""
        if self.rel_plans is None:
            plan: dict = {}
        elif not self.rel_plans:
            raise Untranslatable("ARITHMETIC-OSVS: a condition's relations out of step with their plan (#4287)")
        else:
            plan = self.rel_plans.pop(0)
        with self.osvs_plan(plan):
            yield

    def cond_top(self, c) -> str:
        """A condition as cobc builds one (cb_build_cond then cb_end_cond: IF, PERFORM UNTIL, SEARCH WHEN)."""
        if isinstance(c, tuple):
            self.leak = None
            return self.cond(c)
        rels: list = []
        self.cond_relations(c, rels)
        with self.relations_planned(self.plan_relations([rels])):
            return self.cond(c)

    @contextlib.contextmanager
    def floating(self, mode: str | None):
        outer, self.fmode = self.fmode, mode
        try:
            yield
        finally:
            self.fmode = outer

    def ieee_statement(self, e) -> bool:
        """A COMPUTE expression of an IEEE_BINARY64_PROGRAMS program that holds `**` or FUNCTION ANNUITY."""
        if self.p.name not in IEEE_BINARY64_PROGRAMS:
            return False

        def walk(x) -> bool:
            if isinstance(x, E.Bin):
                return x.op == "**" or walk(x.left) or walk(x.right)
            if isinstance(x, E.Neg):
                return walk(x.operand)
            if isinstance(x, E.Func):
                return x.name == "ANNUITY" or any(not isinstance(a, tuple) and walk(a) for a in x.args)
            return False

        return walk(e)

    def ieee_targets(self, targets: list) -> None:
        """The ruling covers a binary64 value stored in a fixed-point receiver (truncated, or ROUNDED, as any
        arithmetic result): a floating-point receiver would need the double -> HFP conversion nobody ruled on."""
        for t, _ in targets:
            if self.float_item(t) is not None:
                raise Untranslatable(f"a binary64 COMPUTE (owner decision, #5867, register C6) into {t.name}, a "
                                     f"floating-point item ({FLOAT_BYTES})")  # fmt: skip

    def ieee_num(self, e) -> str:
        """An IEEE_BINARY64_PROGRAMS expression in Java double (IEEE 754 binary64, round to nearest even): each operand
        converted to the nearest double, each operation one double operation, `**` StrictMath.pow (fdlibm, the same
        bits on every JVM). The value is the double as an exact BigDecimal; a NaN or an infinity fails at run time
        (new BigDecimal refuses it)."""
        if isinstance(e, E.Lit) and isinstance(e.value, Decimal):
            return f"{self.const(e.value)}.doubleValue()"
        if isinstance(e, E.Fig) and e.kind == "ZEROS":
            return "0.0"
        if isinstance(e, E.Ref):
            if self.float_item(e) is not None:
                return f"Cobol.num({self.value_field(e)}, CS).doubleValue()"
            with self.floating(None):
                return f"{self.num(e)}.doubleValue()"
        if isinstance(e, E.Neg):
            return f"(-{self.ieee_num(e.operand)})"
        if isinstance(e, E.Bin):
            left, right = self.ieee_num(e.left), self.ieee_num(e.right)
            if e.op == "**":
                return f"StrictMath.pow({left}, {right})"
            return f"({left} {e.op} {right})"
        if (
            isinstance(e, E.Func)
            and e.name == "ANNUITY"
            and len(e.args) == 2
            and not any(isinstance(a, tuple) for a in e.args)
        ):
            # IBM (6.4 Language Reference, ANNUITY): arg-1 / (1 - (1 + arg-1) ** -arg-2), or 1 / arg-2 when arg-1 is 0
            rate, periods = (self.ieee_num(a) for a in e.args)
            return (f"((java.util.function.DoubleBinaryOperator) (r, n) -> r == 0 ? 1 / n "
                    f": r / (1 - StrictMath.pow(1 + r, -n))).applyAsDouble({rate}, {periods})")  # fmt: skip
        raise Untranslatable(f"{type(e).__name__} in a binary64 COMPUTE (owner decision, #5867: `**`, ANNUITY and the "
                             "four operations only)")  # fmt: skip

    def fnum(self, e) -> str:
        """A floating-point expression (self.fmode): HFP values as exact BigDecimals (cobolrt/Hfp) -- a float item
        as it is, any other operand converted to long, each operation HFP's own (truncating, one guard digit)."""
        if self.fmode == "IEEE":
            return f"new BigDecimal({self.ieee_num(e)})"
        sole_numval = self.arith_extend and id(e) == self.float_top and self.numval_store and self.is_numval(e)
        if self.arith_extend and not sole_numval:
            # IBM: under ARITH(EXTEND) a floating-point expression with a multiplication, an exponentiation or any
            # operand but a COMP-1 / COMP-2 item is computed in extended precision, and NUMVAL returns a 128-bit
            # value (6.4 Programming Guide, Appendix A, "Floating-point data and intermediate results"): the det
            # runtime models long and short HFP only (registers C5, C6). The one shape modelled (#11114, ASSUMED): a
            # statement whose whole expression is one NUMVAL / NUMVAL-C, stored in fixed-point receivers
            raise Untranslatable("ARITH(EXTEND): a floating-point expression (extended-precision HFP is not modelled; "
                                 "oracle_assumptions.md C5, C6)")  # fmt: skip
        lng = _b(self.fmode == "LONG")
        if isinstance(e, E.Lit) and isinstance(e.value, Decimal):
            return f"Hfp.of({self.const(e.value)})"
        if isinstance(e, E.Fig) and e.kind == "ZEROS":
            return "BigDecimal.ZERO"
        if isinstance(e, E.Ref):
            if self.float_item(e) is not None:
                return f"Cobol.num({self.value_field(e)}, CS)"
            with self.floating(None):
                return f"Hfp.of({self.num(e)})"
        if isinstance(e, E.Neg):
            return f"{self.fnum(e.operand)}.negate()"
        if isinstance(e, E.Bin):
            if e.op == "**":
                # ASSUMED (C6): IBM's run-time routine is not documented bit for bit; Hfp.power is the capture kit's
                # reference (hfp_capture_kit.power), long HFP whatever the statement's size (a `**` forces LONG)
                return f"Hfp.power({self.fnum(e.left)}, {self.fnum(e.right)})"
            fn = {"+": "add", "-": "subtract", "*": "multiply", "/": "divide"}[e.op]
            literal = isinstance(e.right, E.Lit) and isinstance(e.right.value, Decimal) and e.right.value != 0
            if fn == "divide" and id(e) != self.float_top and not literal:
                fn = "divideNested"  # a zero divisor inside a larger expression: refused at run time (#4675)
            return f"Hfp.{fn}({self.fnum(e.left)}, {self.fnum(e.right)}, {lng})"
        if isinstance(e, E.LengthOf):
            with self.floating(None):
                return f"Hfp.of({self.num(e)})"
        if (
            isinstance(e, E.Func)
            and e.name in ("NUMVAL", "NUMVAL-C")
            and len(e.args) == 1
            and not isinstance(e.args[0], tuple)
        ):
            # IBM: "The returned value is a floating-point approximation of the numeric value represented by
            # argument-1" (6.4 Language Reference, NUMVAL); "NUMVAL, NUMVAL-C and NUMVAL-F return long (64-bit)
            # floating-point values in compatibility mode" (6.4 Programming Guide, "Converting to numbers"): a long
            # HFP operand, whatever the statement's mode (Hfp.numval; register C6)
            with self.floating(None):
                self.intr += 1
                try:
                    arg = self.numval_arg(e.args[0])
                finally:
                    self.intr -= 1
            fn = "numvalExtended" if sole_numval else "numval"
            return f"Hfp.{fn}({arg}, {_b(e.name == 'NUMVAL-C')})"
        if isinstance(e, E.Func) and e.name == "ANNUITY":
            self._func(e)  # raises its named refusal (the formula and why no result is modelled)
        if isinstance(e, E.Func):
            raise Untranslatable(f"FUNCTION {e.name} in a floating-point expression (oracle_assumptions.md C6)")
        raise Untranslatable(f"floating-point expression {type(e).__name__}")

    def int_expr(self, e) -> str:
        if isinstance(e, E.Lit) and isinstance(e.value, Decimal):
            return str(int(e.value))
        lo = self.lift(e)
        if lo and lo[0] == "BIN":
            return f"(int) {lo[1]}"
        return f"{self.num(e)}.intValue()"

    def never_written(self, it: L.Item) -> bool:
        """Whether no statement can change the item: none names it, or a group holding it, as a receiver."""
        if not hasattr(self, "_written"):
            self._written = set()
            for p in self.p.proc.paragraphs:
                for s in S.walk(p.body):
                    d = s.data
                    refs = list(d.get("to") or []) + list(d.get("refs") or []) + list(d.get("targets") or [])
                    refs += list(d.get("giving") or []) + [d.get(k) for k in ("into", "target", "remainder")]
                    for r in refs:
                        r = r[0] if isinstance(r, tuple) else r
                        if isinstance(r, E.Ref):
                            self._written.add(r.name)
                    if s.kind == "EXEC" and re.match(r"(?is)\A\s*EXEC\s+CICS\b", s.text):
                        from gitgalaxy.tools.cobol_to_java.det.cics import CicsError, parse_exec

                        try:
                            _, opts = parse_exec(s.text)
                        except CicsError:
                            opts = {"?": s.text}
                        # what CICS only reads: names, the data sent; any other option may be set by the command
                        read_only = {"MAP", "MAPSET", "FROM", "DATASET", "FILE", "PROGRAM", "TRANSID", "QUEUE",
                                     "ABCODE", "KEYLENGTH", "LABEL", "DATESEP", "TIMESEP", "CURSOR"}  # fmt: skip
                        for k, v in opts.items():
                            if v and k not in read_only:
                                self._written.update(w.upper() for w in re.findall(r"[A-Za-z0-9-]+", v))
                    elif s.kind in ("EXEC", "HOLE", "CALL"):
                        self._written.update(w.upper() for w in re.findall(r"[A-Za-z0-9-]+", s.text))
        a: L.Item | None = it
        while a is not None:
            if a.name in self._written:
                return False
            a = a.parent
        return True

    def find_by_id(self, entity: str, repo: str) -> str:
        """`.withFindById(...)` for a store of the entity's primary key, or "" when its id is not the key's."""
        if self.java_root is None:
            return ""
        from gitgalaxy.tools.cobol_to_java.det.entity import id_method

        if entity not in self.id_methods:
            m = id_method(self.java_root, entity, self.factory)
            self.id_methods[entity] = m.code if m else None
        if self.id_methods[entity] is None:
            return ""
        return f".withFindById(rec -> {repo}.findById(id_{entity}(rec)))"

    @staticmethod
    def _alterable(p: S.Paragraph) -> bool:
        """IBM (ALTER): the altered paragraph holds one sentence, a GO TO without DEPENDING."""
        return (
            p.section != p.name
            and len(p.body) == 1
            and p.body[0].kind == "GOTO"
            and p.body[0].data["depending"] is None
            and len(p.body[0].data["targets"]) <= 1
        )

    def alter(self, s: S.Stmt, ind: str) -> list[str]:
        """ALTER p TO [PROCEED TO] q: write q into p's GO TO slot (the last ALTER of p wins)."""
        out = []
        for name, target in s.data["pairs"]:
            if name not in self.para_index:
                raise Untranslatable(f"ALTER {name}: undeclared paragraph")
            if target not in self.para_index:
                raise Untranslatable(f"ALTER {name} TO {target}: undeclared paragraph")
            slot = self.alter_slots.get(self.para_index[name])
            if slot is None:
                raise Untranslatable(f"ALTER {name}: the paragraph is not a lone GO TO without DEPENDING (IBM, ALTER)")
            out.append(f"{ind}{slot} = {self.para_index[target]};")
        return out

    def goto_one(self, name: str, ind: str) -> list[str]:
        """The statements of one GO TO target (no DEPENDING), without the source comment; a DEPENDING case reuses it (#10904)."""
        if self.structured and self.cur == self.para_index[name] and self.cur in self.again:  # det/loops.py
            return [f"{ind}if (true) continue again;"]
        if self.structured and self.para_index[name] == self.head:  # an arm comes back to the loop head
            return [f"{ind}if (true) return;"]
        if self.structured and (self.cur, self.para_index[name]) in self.exit_gotos:
            return [f"{ind}if (true) return;"]
        if self.structured and (self.cur, self.para_index[name]) in self.leaves:
            return [f"{ind}if (true) throw new Leave({self.para_index[name]});"]
        if self.structured and (self.cur, self.para_index[name]) in self.skips:
            return [f"{ind}if (true) {{ goTo = {self.para_index[name]}; return; }}"]
        j = self.para_index[name]
        if self.structured and j in self.ending_paths:  # proto jumps: the path ends the task; no way back
            calls = self.sequence(j, self.ending_paths[j], ind + "    ")
            after = "continue again;" if self.cur == self.head and j in self.arms else "return;"
            if len(calls) == 1:
                return [f"{ind}if (true) {{ {calls[0].strip()} {after} }}"]
            return [f"{ind}if (true) {{", *calls, f"{ind}    {after}", f"{ind}}}"]
        if self.structured:
            while (
                not self.paragraphs[j].body
                and self.paragraphs[j].section == self.paragraphs[j].name
                and j + 1 < len(self.paragraphs)
            ):
                j += 1  # a SECTION's name: its empty header runs nothing, the first paragraph is the tail call (#10902)
            return [f"{ind}if (true) {{ {self.method(j)}(); return; }}"]
        return [f"{ind}if (true) return GOTO | {self.para_index[name]};"]

    def method(self, i: int) -> str:
        """The Java method of paragraph i: p{i} (dispatcher), else the paragraph's name in camelCase."""
        if not self.structured:
            return f"p{i}"
        if not hasattr(self, "_methods"):
            self._methods: list[str] = []
            taken: set[str] = set()
            for p in self.p.proc.paragraphs:
                base = legal_ident(camel(p.name), "p")
                name, k = base, 1
                while name in taken or name in JAVA_RESERVED or name in METHODS_TAKEN:
                    k += 1
                    name = f"{base}{k}"
                taken.add(name)
                self._methods.append(name)
        return self._methods[i]

    def perform_call(self, a: int, b: int, ind: str) -> list[str]:
        """PERFORM a THRU b: the dispatcher, or (structured) each non-empty paragraph of the range called in order (#8488: the
        skipped ones keep their methods)."""
        if not self.structured:
            return [f"{ind}perform({a}, {b});"]
        if self.guarded:  # C20: no try/finally -- a guarded program catches nothing that resumes (no GO TO / HANDLE)
            return [f"{ind}enterPerform();", *self.sequence(a, b, ind), f"{ind}exitPerform();"]
        tos = self.leave_ranges.get((a, b))
        if not tos:
            return self.sequence(a, b, ind)
        # #10902: a GO TO out of a nested PERFORM ends this range (to its last paragraph) or restarts it (its first)
        inner = self.sequence(a, b, ind + "        ")
        catch = [f"{ind}    if (e.to != {a}) {{", f"{ind}        throw e;", f"{ind}    }}"]
        if b in tos and a not in tos:
            return [f"{ind}try {{", *[x[4:] for x in inner], f"{ind}}} catch (Leave e) {{",
                    f"{ind}    if (e.to != {b}) {{", f"{ind}        throw e;", f"{ind}    }}", f"{ind}}}"]  # fmt: skip
        if a in tos and b not in tos:
            return [f"{ind}while (true) {{", f"{ind}    try {{", *inner, f"{ind}        break;",
                    f"{ind}    }} catch (Leave e) {{", *catch, f"{ind}    }}", f"{ind}}}"]  # fmt: skip
        return [f"{ind}while (true) {{", f"{ind}    try {{", *inner, f"{ind}        break;",
                f"{ind}    }} catch (Leave e) {{", f"{ind}        if (e.to == {b}) {{", f"{ind}            break;",
                f"{ind}        }}", *catch, f"{ind}    }}", f"{ind}}}"]  # fmt: skip

    def sequence(self, a: int, b: int, ind: str) -> list[str]:
        """Paragraphs a..b called in order (the empty ones not); proto jumps: a paragraph's GO TO past the ones after it
        (skips) leaves it with `goTo` set, and the sequence breaks out of a block that ends before the target."""
        calls = [i for i in range(a, b + 1) if i not in self.pruned_paras]
        mine = sorted((s, t) for s, t in self.skips if a <= s <= b)
        if not mine:
            return [f"{ind}{self.method(i)}();" for i in calls]
        firsts: dict[int, int] = {}
        for s, t in mine:
            firsts[t] = min(firsts.get(t, s), s)
        out: list[str] = []
        depth = 0
        for i in range(a, b + 1):
            if i in firsts:  # a block closes before its target
                depth -= 1
                out.append(f"{ind}{'    ' * depth}}}")
            for t in sorted((t for t, s in firsts.items() if s == i), reverse=True):  # the outer (later) one first
                out.append(f"{ind}{'    ' * depth}{self.skip_label(t)}: {{")
                depth += 1
            if i in calls:
                out.append(f"{ind}{'    ' * depth}{self.method(i)}();")
            for s, t in mine:
                if s == i:
                    out.append(f"{ind}{'    ' * depth}if (goTo == {t}) {{ goTo = -1; break {self.skip_label(t)}; }}")
        return out

    def skip_label(self, t: int) -> str:
        m = self.method(t)
        return "to" + m[:1].upper() + m[1:]

    def jump(self, target: str) -> str:
        """A transfer to a paragraph (a HANDLE exit): the dispatcher's GOTO; a structured program has no HANDLE."""
        if not self.structured:
            return f"return GOTO | {target};"
        if self.handle_exits:  # proto jumps: to the top, which runs the exit (runFrom)
            return f"throw new Jump({target});"
        return 'throw new IllegalStateException("a HANDLE exit in a program without HANDLE");'

    # ---- B3: lifted (typed) items -------------------------------------------------------------------------------
    def check_lift(self, it: L.Item) -> bool:
        """An item used through its bytes: a lifted item is a violation. A group holding lifted items is one too,
        unless groups are synced: then True -- its expression packs them into its bytes first, and the statement
        unpacks them after a write."""
        if not self.lifted:
            return False
        fk = self._family_of(it)
        if fk is not None:  # proto `variants`: bytes of a family whose views are typed -- the bytes made current first
            self.view_release.setdefault(fk[0], []).append(it)  # (a typed item's own bytes too: field_expr's Field)
            return False
        if id(it) in self.lifted:
            self.violate(it)
            return False
        grp = self.alias_of.get(id(it))
        if grp is not None and self.ids.get(id(it)) is not None:  # #10822: the alias's bytes are the group's
            if not (self.sync_group(grp) if id(grp) in self.lifted else self.check_lift(grp)):
                return False
            self.alias_group[self.ids[id(it)]] = id(grp)
            return True
        return self.sync_group(it)

    def sync_group(self, it: L.Item) -> bool:
        """Sync `it` (a group holding typed items, or a typed elementary view of a REDEFINES pair, #10822): its bytes are
        packed first and unpacked after a write -- or the typed items stay bytes (a lift violation) when groups are not synced."""
        inside = [x for x in it.walk() if id(x) in self.lifted]
        if not inside:
            return False
        if not self.sync_groups:
            for x in inside:
                self.violate(x)
            return False
        self.synced[id(it)] = it
        self.touched[id(it)] = self.touched.get(id(it), False) or self._reading == 0
        return True

    def record_bytes(self, ref: E.Ref) -> str | None:
        """The 01 record holding `ref`, for a command that reads bytes past the item (SEND TEXT / CONVERSE LENGTH past
        FROM): its typed items must be in the bytes first. The record's expression (pack_ token) when groups are
        synced; None when nothing in it is typed, or when the typed items stay byte storage (a lift violation)."""
        it = self.resolve(ref)
        rec = it.record or it
        base = self.ids.get(id(rec))
        if base is None:
            return None
        with self.reading():
            packed = self.check_lift(rec)
        return f"\x00PACK:{base}\x00" if packed else None

    @contextlib.contextmanager
    def reading(self):
        """Operands named inside are only read (a group so named needs no unpack after the statement)."""
        self._reading += 1
        try:
            yield
        finally:
            self._reading -= 1

    COMPOUND = frozenset({"IF", "EVALUATE", "PERFORM", "SEARCH"})

    def after_statement(self, s: S.Stmt, lines: list[str], ind: str) -> list[str]:
        """A synced group's bytes around this statement's own uses of it (nested statements did theirs):
        - a simple statement: its typed fields packed into them ONCE, before it -- a second pack inside it would
          overwrite what it had just written (INITIALIZE's elements) -- and unpacked after it when it may write;
        - a condition (IF, EVALUATE, PERFORM UNTIL, SEARCH): packed where it is evaluated, every time (a loop body
          may change the typed fields between evaluations); a condition only reads.
        A written group's typed number is unpacked exactly only where the write provably leaves a number
        (digit_written): elsewhere the bytes may be no number (MOVE SPACES), and a statement with phrases of its own
        runs them before the unpack: both are violations -- those items stay byte storage. A write that can transfer control (return, throw, jump, break, continue) is wrapped in try / finally
        so every exit leaves the typed fields as the bytes are (#10822).
        An I/O statement's own transfers (status, record, INTO) are done before its phrases, where io_phrases leaves
        IO_DONE: the unpack goes there, so its phrases read and write typed fields like any later statement."""
        link, self.link_written = self.link_written, None
        if self.view_need or self.view_release:
            lines = self.view_switches(s, lines, ind)
        head = None  # the lines of an I/O statement that run before its phrases
        if IO_DONE in lines:  # (a nested statement's own marker is gone: it was emitted through here)
            done = lines.index(IO_DONE)
            head, lines = lines[:done], [*lines[:done], *lines[done + 1 :]]
        if not self.touched:
            return lines
        compound = s.kind in self.COMPOUND
        out, before, moved = [], [], []
        for ln in lines:
            if self.ports is not None and (call := ports_mod.CALL_MARK.search(ln)):  # #10906: a port's adapter body
                tokens, body = self.ports.packs[call.group(1)]
                ln = ln[: call.start()] + "\x00END\x00" + tokens
                moved += body
            for g in self.touched:
                fid = self.ids[g]
                token = f"\x00PACK:{fid}\x00"
                if token in ln:
                    ln = ln.replace(token, f"pack_{fid}()" if compound else fid)
                    if not compound and fid not in before:
                        before.append(fid)
            for alias, g in self.alias_group.items():  # #10822: an alias of a synced group's bytes
                token = f"\x00PACK:{alias}\x00"
                if token in ln and g in self.touched:
                    fid = self.ids[g]
                    if compound:
                        self.alias_helpers[alias] = fid
                    ln = ln.replace(token, f"packed_{alias}()" if compound else alias)
                    if not compound and fid not in before:
                        before.append(fid)
            out.append(ln.split("\x00END\x00")[0])
        at = 1 if out and out[0].lstrip().startswith("//") else 0  # after the statement's own COBOL comment
        out[at:at] = [f"{ind}pack_{fid}();" for fid in before]
        written = [self.synced[t] for t, w in self.touched.items() if w and not compound]
        if not written:
            return out

        def leaves(part: list[str]) -> bool:  # (the COBOL comments say RETURN)
            return any(_TRANSFER.search(ln) for ln in part if not ln.lstrip().startswith("//"))

        # An abend the statement raises itself (no FILE STATUS) keeps the unpack at the end, as before.
        split = None
        if head is not None and not leaves([*head, *moved]):
            split = len(head) + len(before)  # (the packs went in ahead of the head's lines)
        transfers = split is None and leaves([*lines, *moved])
        # A statement with phrases of its own (READ ... INVALID KEY / AT END, ON SIZE ERROR, ON OVERFLOW ...) runs
        # them before its end -- before the unpack: they would read stale typed fields, and the unpack would undo
        # their own typed writes. Its written groups keep byte storage. (An I/O statement split at IO_DONE is not one.)
        nested = split is None and bool(s.body or s.orelse or any(s.phrases.values()))
        unpacks = []
        for grp in written:
            exact = set() if nested else self.digit_written(s, grp) | self.link_kept(grp, link)
            if exact:
                self.initialized.add(id(grp))  # (its numbers left lifted are exact: unpack_ reads them back)
            for x in grp.walk():
                if id(x) in self.lifted and (
                    nested or id(x) in self.io_typed or (self.lifted[id(x)] == "NUM" and id(x) not in exact)
                ):
                    self.violate(x)
            unpacks.append(f"unpack_{self.ids[id(grp)]}();")
        if split is not None:
            return [*out[:split], *(f"{ind}{u}" for u in unpacks), *out[split:]]
        if not transfers or nested:
            return [*out, *(f"{ind}{u}" for u in unpacks)]
        start = at + len(before)  # (the comment and the packs stay before the try)
        return [
            *out[:start],
            f"{ind}try {{",
            *(f"    {ln}" for ln in out[start:]),
            f"{ind}}} finally {{",
            *(f"{ind}    {u}" for u in unpacks),
            f"{ind}}}",
        ]

    def link_kept(self, grp: L.Item, link: tuple | None) -> set[int]:
        """#10822: the items of the synced group `grp` a LINK leaves as they were packed: those of the COMMAREA's
        record lying wholly outside what the callee may write (link_readonly), or an unsigned DISPLAY or PACKED integer
        whose own bytes it only ever writes numbers to, and outside RESP / RESP2. An item under
        OCCURS is not judged; in a record with an OCCURS DEPENDING ON table only the items ahead of it are (their
        offsets are fixed), and only for an area that starts ahead of it. The number must be stored the same way on both
        sides (link_readonly.number_kind)."""
        if link is None:
            return set()
        area, writes, sets, numbers = link
        record = area.record or area
        table = L.variable_from([record])
        if table is not None and area.offset >= table:  # the area itself may move
            return set()
        written = [(area.offset + a, area.offset + b) for a, b in writes]
        kept = {(area.offset + a, area.offset + b, kind) for a, b, kind in numbers}
        answers = [(x.offset, x.offset + x.size * x.occurs) for x in record.walk() if x.name.upper() in sets]

        def clear(x: L.Item, ranges: list[tuple[int, int]]) -> bool:
            return all(x.offset + x.size <= a or b <= x.offset for a, b in ranges)

        return {
            id(x)
            for x in grp.walk()
            if (x.record or x) is record
            and x.occurs == 1
            and not _occurs_chain(x)
            and (table is None or x.offset + x.size <= table)
            and clear(x, answers)
            and (clear(x, written) or (x.offset, x.offset + x.size, number_kind(x)) in kept)
        }

    def digit_written(self, s: S.Stmt, grp: L.Item) -> set[int]:
        """#10822: the items of the synced group `grp` that hold a number after this statement wrote the group, so a
        typed number there reads back exactly. INITIALIZE: every one (its initial value, or the typed value packed
        into it just before, for an item INITIALIZE skips). A group receiver of bytes that are digits at known
        offsets (digit_offsets): the unsigned DISPLAY items lying wholly on them, inside the receiver. CEELOCT's
        output_Gregorian is such a receiver. An INSPECT that can never replace a digit (inspect_keeps_digits) leaves
        every unsigned DISPLAY item's digits, whichever part of the group it names. EXEC CICS FORMATTIME's texts
        (format_spans): the digits of each, its separators aside."""
        if s.kind == "INITIALIZE":
            return {id(x) for x in grp.walk()}
        if s.kind == "INSPECT":
            if not self.inspect_keeps_digits(s):
                return set()
            return {id(x) for x in grp.walk() if x.category == "NUMERIC" and x.usage == "DISPLAY" and not x.signed}
        refs = []
        if s.kind == "EXEC":
            spans = self.format_spans(grp)
        elif s.kind == "MOVE":
            refs = s.data["to"]
        elif s.kind == "ACCEPT":
            refs = [s.data["target"]]
        elif s.kind == "CALL" and s.data.get("dynamic") is None and s.data["program"] == "CEELOCT":
            # output_Gregorian, the third argument; the CALL's other outputs must be outside the group's record
            refs = [s.data["args"][2][1]]
            record = grp.record or grp
            for k in (0, 1, 3):
                other = self.resolve(s.data["args"][k][1])
                if (other.record or other) is record:
                    return set()
        else:
            return set()
        if s.kind != "EXEC":
            spans = []  # (size, digit offsets) of each receiver sharing the group's storage
        for ref in refs:
            rec = self.resolve(ref)
            if rec is not grp and self.alias_of.get(id(rec)) is not grp:
                continue
            if ref.subscripts or ref.refmod is not None or rec.pic is not None:
                return set()
            spans.append((rec.size, self.digit_offsets(s, rec.size)))
        out = set()
        for x in grp.walk():
            if x.category != "NUMERIC" or x.usage != "DISPLAY" or x.signed or x.occurs > 1 or _occurs_chain(x):
                continue
            own = set(range(x.offset - grp.offset, x.offset - grp.offset + x.size))
            over = [(size, digits) for size, digits in spans if own & set(range(size))]
            if over and all(own <= digits for _, digits in over):
                out.add(id(x))
        return out

    @staticmethod
    def digit_item(it: L.Item) -> bool:
        """An unsigned DISPLAY integer: text of digits alone moved to it leaves every byte a digit. Not one with BLANK
        WHEN ZERO, where a zero leaves spaces."""
        plain = it.category == "NUMERIC" and it.usage == "DISPLAY" and not it.signed and it.scale == 0
        return plain and not it.blank_when_zero

    def digit_receiver(self, ref) -> bool:
        """`ref` is such an item named itself, not a part of one by reference modification."""
        return ref.refmod is None and self.digit_item(self.resolve(ref))

    @staticmethod
    def base_record(it: L.Item) -> L.Item:
        """The 01 / 77 whose storage holds `it`: an item of a REDEFINES record names that record, not its target."""
        top = it.record or it
        return top.record or top

    def format_spans(self, grp: L.Item) -> list[tuple[int, set[int]]]:
        """#10822: (size, digit offsets) of each FORMATTIME text written to `grp` or a plain alias of it
        (digit_targets). None at all when the command also writes storage inside the group by another name, or one
        of these operands takes something else (a number, part of the area, a separator of unknown bytes)."""
        spans: list[tuple[int, set[int]]] = []
        for ref, text in self.digit_targets:
            to = self.resolve(ref)
            if to is not grp and self.alias_of.get(id(to)) is not grp:
                end = to.offset + to.size * to.occurs
                if (
                    self.base_record(to) is self.base_record(grp)
                    and to.offset < grp.offset + grp.size
                    and grp.offset < end
                ):
                    return []
                continue
            if text is None or ref.subscripts or ref.refmod is not None:
                return []
            length, digits = text
            if self.digit_item(to):  # a numeric move: digits alone fill the item (zeros to their left)
                got = set(range(to.size)) if len(digits) == length else set()
            elif to.pic is None or (to.category == "ALPHANUMERIC" and not to.justified):  # left-justified
                got = {i for i in digits if i < to.size}
            else:
                got = set()
            spans.append((to.size, got))
        return spans

    def inspect_keeps_digits(self, s: S.Stmt) -> bool:
        """#10822: no REPLACING / CONVERTING clause of this INSPECT can replace a digit byte: every searched pattern,
        and every CONVERTING "from" character, is a literal or figurative holding no digit. CHARACTERS replaces any
        byte; a data item's content is unknown. BEFORE / AFTER only narrow the range, and what is written never lands
        on a digit."""

        def digit_free(e) -> bool:
            if isinstance(e, E.Fig):  # (IBM refuses ALL literal here: it stays unproven)
                text = None if e.kind == "ALL" else self.fig_char(e.kind)
            else:
                value = e.value if isinstance(e, E.Lit) else None
                if isinstance(value, bytes):
                    value = value.decode("latin-1")
                text = value if isinstance(value, str) else None
            # ("0"-"9" as ASCII, or as EBCDIC X'F0'-X'F9' in a hex literal)
            return isinstance(text, str) and not any("0" <= c <= "9" or 0xF0 <= ord(c) <= 0xF9 for c in text)

        for c in s.data["clauses"]:
            if c[0] == "replace" and (c[2] is None or not digit_free(c[2])):
                return False
            if c[0] not in ("tally", "replace") and not digit_free(c[1]):
                return False
        return True

    def digit_offsets(self, s: S.Stmt, size: int) -> set[int]:
        """The offsets of a `size`-byte group receiver where this MOVE / ACCEPT / CEELOCT provably leaves a digit."""
        if s.kind == "CALL":  # IBM: the 17 characters YYYYMMDDHHMISS999; a failed CALL leaves the bytes as packed
            return set(range(min(size, 17)))
        if s.kind == "ACCEPT":  # the unsigned integer item IBM names, moved left-justified (Accept.from)
            widths = {"DATE": 6, "DATE YYYYMMDD": 8, "DAY": 5, "DAY YYYYDDD": 7, "TIME": 8}
            return set(range(min(size, widths.get(s.data["from"], 0))))
        src = s.data["from"]
        if isinstance(src, E.Fig):
            digits = src.kind == "ZEROS" or (src.kind == "ALL" and _all_digits(src.all_literal))
            return set(range(size)) if digits else set()
        if isinstance(src, E.Lit):
            # IBM: to a group the move copies the literal's characters as written, left-justified, then spaces
            text = src.value if isinstance(src.value, str) else src.text
            # a signed literal's sign is not moved, so its digits do not sit where it spells them: refused
            if not isinstance(src.value, str) and not _all_digits(text):
                return set()
            return {i for i, c in enumerate((text or "")[:size]) if _all_digits(c)}
        if not isinstance(src, E.Func) or src.name != "CURRENT-DATE":
            return set()
        # IBM's 21 characters: 16 of date and time, the sign of the zone's difference from GMT, its hours and minutes
        start, length = 1, None
        refmod = next((a[1] for a in src.args if isinstance(a, tuple) and a[0] == "REFMOD"), None)
        if refmod is not None:
            if not all(e is None or (isinstance(e, E.Lit) and isinstance(e.value, Decimal)) for e in refmod):
                return set()
            first, length = (None if e is None else int(e.value) for e in refmod)
            start = first or 1
        chars = range(start - 1, 21 if length is None else min(21, start - 1 + length))
        return {i for i, c in enumerate(chars[:size]) if c != 16}

    LOOPS = frozenset({"PERFORM", "SEARCH"})

    def view_switches(self, s: S.Stmt, lines: list[str], ind: str) -> list[str]:
        """proto `variants`: before this statement, the one view of each variant family its own uses need made current
        (as<View>()), or the family's bytes (release<Family>()) for a use of its bytes. Placed before the statement, the
        switch holds whatever the statement does (a transfer included). A use these cannot serve keeps its items byte
        storage (a lift violation): two views in one statement, a view and the bytes, or any in a loop's condition
        (evaluated again after a body that may switch)."""
        pre = []
        for fam in sorted(set(self.view_need) | set(self.view_release), key=self.release_method):
            ks = self.view_need.get(fam, {})
            if s.kind in self.LOOPS:
                # a loop's condition is evaluated again after a body that may switch views: the bytes it reads (or a
                # typed item's) stay byte storage in every view -- no typed field shadows them, so no switch is due
                used = [*self.view_release.get(fam, []), *(x for xs in ks.values() for x in xs)]
                for x in self.typed_overlapping(fam, used):
                    self.violate(x)
                continue
            bytes_used = self.view_release.get(fam, [])
            if len(ks) > 1:
                conflict = True
            elif ks:  # a view and the bytes: no conflict unless the bytes overlap a typed item (or a use of the view)
                view_used = [x for xs in ks.values() for x in xs]
                conflict = bool(bytes_used) and (
                    bool(self.typed_overlapping(fam, bytes_used)) or self.spans_overlap(bytes_used, view_used)
                )
            else:
                conflict = False
            if conflict:
                viewed = [x for xs in ks.values() for x in xs]
                # #10905: a typed number goes back to its bytes first -- the text items may then stay typed
                numbers = [x for x in [*viewed, *bytes_used] if self.lifted.get(id(x)) == "NUM"]
                for x in numbers or viewed:
                    self.violate(x)
                continue
            if ks:
                (k,) = ks
                self.views_used.add(fam)
                pre.append(f"{ind}{self.view_method(fam, k)}();")
            elif self.typed_overlapping(fam, bytes_used):
                # (bytes overlapping no typed item of any view are shadowed by nothing: no release is due)
                self.views_used.add(fam)
                pre.append(f"{ind}{self.release_method(fam)}();")
        if not pre:
            return lines
        out = list(lines)
        at = 1 if out and out[0].lstrip().startswith("//") else 0
        out[at:at] = pre
        return out

    @staticmethod
    def use_spans(used: list[L.Item]) -> list[tuple[int, int]]:
        """Offset spans of items used; a subscripted or reference-modified use counts as the whole item (OCCURS too)."""
        return [(x.offset, x.offset + x.size * max(x.occurs, 1)) for x in used]

    def spans_overlap(self, a: list[L.Item], b: list[L.Item]) -> bool:
        sb = self.use_spans(b)
        return any(lo < d and c < hi for lo, hi in self.use_spans(a) for c, d in sb)

    def typed_overlapping(self, fam: int, used: list[L.Item]) -> list[L.Item]:
        """The typed (lifted) items, in any view of the family, whose bytes overlap those of the items used."""
        spans = self.use_spans(used)
        out = []
        for v in self.variant_views.get(fam, {}).values():
            for x in v.walk():
                lo, hi = x.offset, x.offset + x.size * max(x.occurs, 1)
                if id(x) in self.lifted and any(a < hi and lo < b for a, b in spans):
                    out.append(x)
        return out

    def view_method(self, fam: int, k: int) -> str:
        v = self.variant_views[fam][k]
        n = self.ids[id(v)]
        return "as" + n[:1].upper() + n[1:]

    def release_method(self, fam: int) -> str:
        n = self.ids.get(fam) or jname(self.variant_target[fam].name)
        return "release" + n[:1].upper() + n[1:]

    def violate(self, it: L.Item) -> str:
        """Record a lifted item used through its bytes (the translation is repeated without lifting it)."""
        self.violations.add(it.name)
        return "/* lift violation */"

    def lift(self, e):
        """(kind, Java name, item) of a lifted item named plainly (no subscript, no reference modification)."""
        if isinstance(e, E.Ref) and not e.subscripts and e.refmod is None:
            try:
                it = self.resolve(e)
            except Untranslatable:
                return None
            k = self.lifted.get(id(it))
            if k:
                self.need_view(it)
                return k, self.ids[id(it)], it
        return None

    def _family_of(self, it: L.Item) -> tuple[int, int] | None:
        """(family, view) of an item of a variant view whose family still holds a typed item, else None."""
        fk = self.variant.get(id(it.record or it)) if self.variant else None
        if fk is None:
            return None
        live = self._live.get(fk[0])
        if live is None:
            live = self._live[fk[0]] = any(
                id(x) in self.lifted for v in self.variant_views.get(fk[0], {}).values() for x in v.walk()
            )
        return fk if live else None

    def need_view(self, it: L.Item) -> None:
        """proto `variants`: a typed item of a variant view used by this statement -- the view must be current."""
        fk = self._family_of(it)
        if fk is not None:
            self.view_named.add(id(it))
            self.view_need.setdefault(fk[0], {}).setdefault(fk[1], []).append(it)

    def lift_text(self, e, n: int) -> str | None:
        """A literal / figurative as the n bytes an alphanumeric MOVE leaves (computed now), as a Java literal."""
        if isinstance(e, E.Lit) and isinstance(e.value, str):
            return jstr(e.value[:n].ljust(n))
        if isinstance(e, E.Lit) and isinstance(e.value, bytes):
            return self.hex_text(e.value[:n], n - len(e.value[:n]))
        if isinstance(e, E.Fig):
            if e.kind == "ALL":
                pat = e.all_literal or " "
                return jstr((pat * (n // len(pat) + 1))[:n])
            return jstr(str(self.fig_char(e.kind)) * n)
        return None

    @staticmethod
    def bin_limit(it: L.Item) -> int:
        """The largest magnitude a binary item keeps under every TRUNC mode (#4749): its bytes' range for COMP-5
        (no TRUNC truncates it), else also its PICTURE's digits (TRUNC(STD) truncates to them, TRUNC(OPT) stops past
        them, TRUNC(BIN) keeps the bytes)."""
        bits = 8 * it.size - (1 if it.signed else 0)
        top = (1 << bits) - 1
        return top if it.usage == "COMP-5" else min(top, 10**it.digits - 1)

    def bin_value(self, it: L.Item, v: Decimal) -> int | None:
        """A numeric literal MOVEd to a binary item, as the item then holds it under every TRUNC mode: the integer
        part, the sign dropped for an unsigned item, wrapped to a COMP-5 item's 2 / 4 / 8 bytes. None where the
        mode decides (#4749): a COMP / COMP-4 / BINARY receiver the literal does not fit -- its PICTURE's digits
        under TRUNC(STD), its bytes under TRUNC(BIN), the named stop under TRUNC(OPT)."""
        n = int(v)  # toward zero
        if not it.signed:
            n = abs(n)
        if it.usage != "COMP-5" and abs(n) > self.bin_limit(it):
            return None
        bits = 8 * it.size
        n &= (1 << bits) - 1
        if it.signed and n >= 1 << (bits - 1):
            n -= 1 << bits
        return n

    def store_bin(self, lt, src) -> str | None:
        """The one store into a typed (lifted) binary item from a MOVE (#4749): what its byte storage would keep under
        the TRUNC mode the run is in -- folded at translation time only where every mode keeps the same value, else
        through the runtime's store (Cobol.binary: TRUNC(STD) / (BIN) / (OPT)'s stop, COMP-5's bytes; register
        C1). None: not a sender a typed binary item takes (the item stays byte storage)."""
        _kind, name, it = lt
        if isinstance(src, E.Lit) and isinstance(src.value, Decimal):
            n = self.bin_value(it, src.value)
            return f"{name} = {n}L;" if n is not None else self.store_into(E.Ref(it.name), self.const(src.value), False)
        if isinstance(src, E.Fig) and src.kind == "ZEROS":
            return f"{name} = 0L;"
        ls = self.lift(src)
        if ls and ls[0] == "BIN":
            s = ls[2]
            # a sender's long holds whatever its bytes hold (past its PICTURE after a group write, a COMP-5, under
            # TRUNC(BIN)): copied as is only when the receiver keeps every such value under every mode
            most = 1 << (8 * s.size - 1) if s.signed else (1 << (8 * s.size)) - 1  # -32768: a magnitude of 2 ** 15
            if (it.signed or not s.signed) and most <= self.bin_limit(it):
                return f"{name} = {ls[1]};"
            return self.store_into(E.Ref(it.name), f"BigDecimal.valueOf({ls[1]})", False)
        return None if it.p_scaled else self.move_into_bin(name, it, src, ls)

    def move_into_bin(self, name: str, it: L.Item, src, ls) -> str | None:
        """#10822: a MOVE of any other elementary sender into a typed binary item. A typed number's value, or a LENGTH
        OF, is stored as that value (binary has no negative zero). An item that is bytes is read by the runtime's own
        MOVE (Cobol.moveBinary), so a sign, a non-digit (#4652) and TRUNC are what the byte item would get. None: a
        typed String or a group sender, which stays as it was."""
        if (ls and ls[0] == "NUM") or isinstance(src, E.LengthOf):
            return self.store_into(E.Ref(it.name), self.num(src), False)
        if ls or not isinstance(src, E.Ref):
            return None
        try:
            s = self.resolve(src)
        except Untranslatable:
            return None
        if s.children or not s.pic or id(s) in self.lifted:  # (reading a typed sender's bytes would demote it)
            return None
        with self.reading():
            comp5 = _b(it.usage == "COMP-5")
            return f"{name} = Cobol.moveBinary({self.field_expr(src)}, {it.digits}, {_b(it.signed)}, {comp5}, CS);"

    @staticmethod
    def digit_bytes(it: L.Item) -> bool:
        """An unsigned USAGE DISPLAY number's bytes are exactly its digit characters."""
        return it.usage == "DISPLAY" and not it.signed

    def typed_text(self, e) -> tuple[str, L.Item, str] | None:
        """#10822: (Java String, item, kind) of the characters a typed item sends where it is read as text, made from
        its value, so it stays typed: a String item itself; an integer number as its PICTURE's digits, without the
        sign (IBM, MOVE: a signed numeric sender to an alphanumeric receiver does not move the operational sign). None:
        not such an item (a scale, a P, a separate sign, or a view's item) -- its bytes are read."""
        lo = self.lift(e)
        if not lo or self._family_of(lo[2]) is not None:
            return None
        kind, name, it = lo
        if kind == "X":
            return name, it, kind
        if kind not in ("NUM", "BIN") or it.scale or it.p_scaled or it.sign_separate:
            return None
        value = name if kind == "NUM" else f"BigDecimal.valueOf({name})"
        return f"Cobol.displayNumber({value}, {it.digits}, 0, false, CS)", it, kind

    def typed_part(self, e: E.Ref) -> tuple[str, L.Item, str] | None:
        """typed_text of a reference modification: a constant one inside the item's characters, short of a signed
        number's sign byte (an overpunch, not the digit), or a variable one of an item with no sign to reach
        (Cobol.partText; one outside the item is undefined by IBM and stops). Any other reads the item's bytes."""
        if e.refmod is None or e.subscripts:
            return None
        text = self.typed_text(E.Ref(e.name, e.qualifiers))
        if text is None:
            return None
        start, length = e.refmod
        it, size = text[1], (text[1].size if text[2] == "X" else text[1].digits)
        if not all(x is None or (isinstance(x, E.Lit) and isinstance(x.value, Decimal)) for x in (start, length)):
            if text[2] != "X" and it.signed:
                return None
            with self.reading():
                span = f"{self.int_expr(start)}, {'null' if length is None else self.int_expr(length)}"
            return f"Cobol.partText({text[0]}, {span})", it, text[2]
        first = int(start.value)
        last = size if length is None else first - 1 + int(length.value)
        if not 1 <= first <= last <= size:
            return None
        if text[2] != "X" and it.signed and (first == 1 if it.sign_leading else last == size):
            return None
        return f"{text[0]}.substring({first - 1}, {last})", it, text[2]

    @staticmethod
    def digit_text(src, it: L.Item) -> str | None:
        """#10822: the digits an unsigned integer item keeps of a MOVEd nonnumeric literal of digits, or of ALL
        'one digit' (IBM, MOVE: such a sender is an unsigned integer, aligned at the decimal point, so the low-order
        digits stay). None: another sender or receiver."""
        if it.signed or it.scale or it.p_scaled:
            return None
        if isinstance(src, E.Lit) and isinstance(src.value, str):
            text = src.value
        elif isinstance(src, E.Fig) and src.kind == "ALL" and len(src.all_literal or "") == 1:
            text = str(src.all_literal) * it.digits
        else:
            return None
        return text[-it.digits :] if text and set(text) <= set("0123456789") else None

    def move_lifted(self, src, lt) -> str:
        kind, name, it = lt
        part = self.typed_part(src) if isinstance(src, E.Ref) and src.refmod is not None else None
        # #10822: part of an unsigned integer is proven digits, so a number takes it from the sender's value
        if kind != "X" and part and part[2] != "X" and not part[1].signed and not it.p_scaled:
            return self.store_into(E.Ref(it.name), f"new BigDecimal({part[0]})", False)
        if kind == "X":
            t = self.lift_text(src, it.size)
            if t is not None:
                return f"{name} = {t};"
            ls = self.lift(src)
            if ls and ls[0] == "X":
                return f"{name} = {ls[1]};" if ls[2].size == it.size else f"{name} = Cobol.fit({ls[1]}, {it.size});"
            text = self.typed_text(src) or part
            if text is not None:
                return f"{name} = Cobol.fit({text[0]}, {it.size});"
            if isinstance(src, E.Func) and not self.is_numeric(src):
                with self.reading():
                    return f"{name} = Cobol.fit({self.text(src)}, {it.size});"
            if isinstance(src, E.Ref):
                with self.reading():
                    return f"{name} = Cobol.moveText({self.field_expr(src)}, {it.size}, CS);"
            return self.violate(it)
        if kind == "NUM":  # a numeric sender's value, stored as the item stores it; any other sender: its bytes
            if isinstance(src, E.Fig) and src.kind == "ZEROS":
                return f"{name} = BigDecimal.ZERO;"
            digits = self.digit_text(src, it)
            if digits is not None:
                return f"{name} = {self.const(Decimal(digits))};"
            # A MOVE keeps the sending sign through truncation, so a signed item can receive negative zero --
            # -0.05 or -1000 into S9(3) is 00} -- which a BigDecimal cannot hold (an arithmetic store gives +0:
            # NEGZERO in test_det_programs). Typed only when no negative zero can arrive: a literal that does not
            # truncate to one, an unsigned number (the sign it leaves is positive, truncated or not), a typed sender
            # whose digits all fit (it is never -0 itself); or any, where nothing observes the sign of the item's zero.
            if (
                it.signed
                and id(it) not in self.zero_unseen
                and not (self.unsigned_number(src) or self.fits_without_negative_zero(src, it))
            ):
                return self.violate(it)
            if self.is_numeric(src) and not (isinstance(src, E.Ref) and self.resolve(src).category != "NUMERIC"):
                return self.store_into(E.Ref(it.name), self.num(src), False)
            if self.screened and isinstance(src, E.Ref):  # #10822: proven digits (det/screen_digits.py)
                text = self.lift(src)
                if text and text[0] == "X":
                    return f"{name} = new BigDecimal({text[1]});"
                with self.reading():
                    return f"{name} = Cobol.num({self.field_expr(src)}, CS);"
            return self.violate(it)
        stored = self.store_bin(lt, src)
        return stored if stored is not None else self.violate(it)

    def literal_moved(self, v: Decimal, target: E.Ref) -> Decimal:
        """The literal a MOVE stores. GnuCOBOL (-std=ibm) folds an integer literal MOVEd to a zoned item of scale 0
        at compile time: truncated to zero, it is +0 (MOVE -1000 TO S9(3) is 00{), where every other MOVE keeps
        the sign (-1000.0, -0.05, a scaled or COMP-3 target, a field sender: 00}). The probe:
        test_det_programs.py NEGZERO; a declared difference -- IBM's behaviour is not measured."""
        exponent = v.as_tuple().exponent
        if not v.is_signed() or not isinstance(exponent, int) or exponent < 0:
            return v
        try:
            it = self.resolve(target)
        except Untranslatable:
            return v
        if target.refmod is not None or it.category != "NUMERIC" or it.usage != "DISPLAY" or it.scale != 0:
            return v
        if it.sign_separate:
            return v
        return v if abs(v) % (Decimal(10) ** it.digits) else Decimal(0)

    def fits_without_negative_zero(self, src, it: L.Item) -> bool:
        """Whether a MOVE of `src` into the signed numeric item `it` cannot leave negative zero there."""
        whole, scale = it.digits - it.scale, it.scale
        if isinstance(src, E.Lit) and isinstance(src.value, Decimal):
            v = src.value
            kept = abs(v) % (Decimal(10) ** whole)  # high-order digits beyond the PICTURE go
            kept = kept.quantize(Decimal(1).scaleb(-scale), rounding="ROUND_DOWN")  # so do low-order ones
            return not (v.is_signed() and kept == 0)
        if isinstance(src, E.Ref) and self.eib_number(src):
            return True  # CICS's EIB numbers are never negative, whether lifted or byte-backed
        ls = self.lift(src)
        if ls is None:  # an item's bytes may be negative zero, or truncate to it
            return False
        _kind, _name, s = ls
        if ls[0] == "BIN":  # a long holds what its bytes hold, past its PICTURE's digits
            return {2: 5, 4: 10, 8: 19}[s.size] <= whole and scale >= 0
        return s.digits - s.scale <= whole and s.scale <= scale

    def unsigned_number(self, e) -> bool:
        """An unsigned elementary number, whole: a MOVE of it into a signed item leaves a positive sign (IBM, MOVE:
        "a positive operational sign is generated"), so never negative zero. A group is copied byte for byte."""
        if not isinstance(e, E.Ref) or e.refmod is not None:
            return False
        try:
            s = self.resolve(e)
        except Untranslatable:
            return False
        if s.children or s.category != "NUMERIC" or s.signed:
            return False
        return not (s.usage in ("BINARY", "COMP-5") and s.size == 8)  # its long can read negative

    def eib_number(self, e: E.Ref) -> bool:
        """A numeric DFHEIBLK field (EIBRESP, EIBRESP2, EIBCALEN, ...) no statement writes: CICS sets no negative
        value in one, so a MOVE of it cannot leave negative zero."""
        try:
            it = self.resolve(e)
        except Untranslatable:
            return False
        top = it
        while top.parent is not None:
            top = top.parent
        return e.refmod is None and top.name == "DFHEIBLK" and it.category == "NUMERIC" and self.never_written(it)

    def rel_part(self, jop: str, a: Any, b: Any) -> str | None:
        """#10822: a relation with a reference modification of a typed item on either side, made from its value
        (typed_part) so the item stays typed, or None (not one, or a comparand that needs the item's bytes). The part
        is alphanumeric, so the comparison is nonnumeric: the shorter operand is padded with spaces."""
        part = self.typed_part(a) if isinstance(a, E.Ref) else None
        if part is None:
            part = self.typed_part(b) if isinstance(b, E.Ref) else None
            if part is None:
                return None
            a, b, jop = b, a, {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
        text = part[0]
        length = a.refmod[1]
        if all(isinstance(x, E.Lit) for x in a.refmod if x is not None):
            size = part[1].size if part[2] == "X" else part[1].digits
            n = int(length.value) if length is not None else size - int(a.refmod[0].value) + 1
        else:
            n = None  # known only at run time
        if isinstance(b, E.Lit) and isinstance(b.value, Decimal) and part[2] == "X":
            b = E.Lit(self.literal_text(b.value, a, jop))  # #4665: compared as its digits as written
        if isinstance(b, (E.Lit, E.Fig)):
            if (isinstance(b, E.Lit) and isinstance(b.value, Decimal)) or (isinstance(b, E.Fig) and b.hex):
                return None
            c = self.coll(jop, a)
            if isinstance(b, E.Lit):
                if n is not None and isinstance(b.value, (str, bytes)) and len(b.value) <= n:
                    other = self.lift_text(b, n)
                elif isinstance(b.value, str):
                    other = jstr(b.value)
                else:
                    return None
            elif n is not None:
                other = self.lift_text(b, n)
            elif b.kind == "ALL" and len(b.all_literal or " ") != 1:
                return None
            else:
                ch = (b.all_literal or " ") if b.kind == "ALL" else str(self.fig_char(b.kind))
                other = jstr(ch) if ch == " " else f"{jstr(ch)}.repeat({text}.length())"
            fits = isinstance(b, E.Fig) or (n is not None and isinstance(b.value, (str, bytes)) and len(b.value) <= n)
            if jop == "==" and not c and n is not None and fits:
                return f"{text}.equals({other})"
            return f"Cobol.compareText({text}, {other}, CS{c}) {jop} 0"
        lb, pb = self.lift(b), self.typed_part(b) if isinstance(b, E.Ref) else None
        if pb is not None or (lb and lb[0] == "X"):
            c = self.coll(jop, a, b)
            return f"Cobol.compareText({text}, {pb[0] if pb is not None else lb[1]}, CS{c}) {jop} 0"
        if lb:
            return None
        if isinstance(b, E.Ref):
            c = self.coll(jop, a, b)
            self.digits_as_text(a, b)
            if self.is_numeric(b) and b.refmod is None and not _unsigned_zoned(self.resolve(b)):
                return None
            flipped = {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
            return f"Cobol.compare({self.field_expr(b)}, {text}, CS{c}) {flipped} 0"
        if isinstance(b, E.Func):
            c = self.coll(jop, a)
            return f"Cobol.compareText({text}, {self.text(b)}, CS{c}) {jop} 0"
        return None

    def typed_class(self, c: E.ClassCond) -> str | None:
        """#10822: a NUMERIC / ALPHABETIC test of a typed text item, or of a part of a typed item, on the characters
        its value holds (what Cobol.isNumeric / letters read of the same bytes), or None (not one)."""
        e = c.operand
        if not isinstance(e, E.Ref) or e.subscripts:
            return None
        text = self.typed_part(e) if e.refmod is not None else self.typed_text(e)
        if text is None or (e.refmod is None and text[2] != "X"):
            return None
        chars = {"NUMERIC": "0-9", "ALPHABETIC": " A-Za-z", "ALPHABETIC-UPPER": " A-Z",
                 "ALPHABETIC-LOWER": " a-z"}[c.kind]  # fmt: skip
        return f"{text[0]}.matches({jstr(f'[{chars}]+')})"

    def rel_lifted(self, jop: str, a, b) -> str | None:
        """A relation with a lifted item on either side, or None (not one)."""
        la, lb = self.lift(a), self.lift(b)
        if not la and not lb:
            return None
        if not la:
            flipped = {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
            return self.rel_lifted(flipped, b, a)
        kind, name, it = la
        if kind == "NUM":
            if isinstance(b, E.Fig) and b.kind == "ZEROS":
                return f"{name}.signum() {jop} 0"
            if self.is_numeric(b):
                return f"{name}.compareTo({self.num(b)}) {jop} 0"
            return self.rel_number_text(jop, a, b) or self.violate(it)
        if kind == "BIN":
            if isinstance(b, E.Lit) and isinstance(b.value, Decimal):
                if b.value == b.value.to_integral_value():
                    return f"{name} {jop} {int(b.value)}L"
                return f"BigDecimal.valueOf({name}).compareTo({self.const(b.value)}) {jop} 0"
            if isinstance(b, E.Fig) and b.kind == "ZEROS":
                return f"{name} {jop} 0L"
            if lb and lb[0] == "BIN":
                return f"{name} {jop} {lb[1]}"
            if self.is_numeric(b):
                return f"BigDecimal.valueOf({name}).compareTo({self.num(b)}) {jop} 0"
            return self.rel_number_text(jop, a, b) or self.violate(it)
        # an alphanumeric item: COBOL's comparison of nonnumeric operands
        if isinstance(b, E.Lit) and isinstance(b.value, Decimal):
            b = E.Lit(self.literal_text(b.value, a, jop))  # #4665: compared as its digits as written
        elif lb and lb[0] != "X":  # a typed number: its digits, so it stays typed too
            flipped = {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
            text = self.rel_number_text(flipped, b, a)
            if text is not None:
                return text
        c = self.coll(jop, b)
        t = self.lift_text(b, it.size)
        if (
            t is not None
            and isinstance(b, (E.Lit, E.Fig))
            and (not isinstance(b, E.Lit) or len(str(b.value)) <= it.size)
        ):
            if jop == "==" and not c:
                return f"{name}.equals({t})"
            return f"Cobol.compareText({name}, {t}, CS{c}) {jop} 0"
        if lb and lb[0] == "X":
            return f"Cobol.compareText({name}, {lb[1]}, CS{c}) {jop} 0"
        if isinstance(b, E.Ref):
            self.digits_as_text(a, b)
            if self.is_numeric(b) and b.refmod is None and not _unsigned_zoned(self.resolve(b)):
                return self.violate(it)  # compared as its digits, not its bytes (#4665): through the runtime
            flipped = {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
            return f"Cobol.compare({self.field_expr(b)}, {name}, CS{c}) {flipped} 0"
        if isinstance(b, E.Lit) and isinstance(b.value, str):  # a literal longer than the item
            return f"Cobol.compareText({name}, {jstr(b.value)}, CS{c}) {jop} 0"
        if isinstance(b, E.Func):
            return f"Cobol.compareText({name}, {self.text(b)}, CS{c}) {jop} 0"
        return self.violate(it)

    def rel_number_text(self, jop: str, a: E.Ref, b) -> str | None:
        """#10822: a typed integer number `a` compared with an alphanumeric, edited or group operand `b`, as characters
        (IBM, "Comparison of numeric and alphanumeric operands": the number's digits, unsigned), made from its value so
        it stays typed; None for any other pair. The operands GnuCOBOL and IBM differ on are refused (digits_as_text)."""
        number = self.typed_text(a)
        if number is None or number[2] == "X" or not isinstance(b, E.Ref):
            return None
        if b.refmod is None and self.resolve(b).category not in (
            "ALPHANUMERIC", "ALPHABETIC", "NUMERIC-EDITED", "ALPHANUMERIC-EDITED", "GROUP"):  # fmt: skip
            return None
        c = self.coll(jop, a, b)
        self.digits_as_text(a, b)
        lb, part = self.lift(b), self.typed_part(b)
        if part is not None or (lb and lb[0] == "X"):
            return f"Cobol.compareText({number[0]}, {part[0] if part is not None else lb[1]}, CS{c}) {jop} 0"
        flipped = {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
        return f"Cobol.compare({self.field_expr(b)}, {number[0]}, CS{c}) {flipped} 0"

    def eib(self, name: str) -> str:
        return self.field_expr(E.Ref(name, ["DFHEIBLK"]))

    def eib_set_num(self, name: str, expr: str, *, trunc: bool = False) -> str:
        """Write a numeric DFHEIBLK field: plain assignment when lifted (#12842), else Cobol.store."""
        lt = self.lift(E.Ref(name, ["DFHEIBLK"]))
        if lt and lt[0] == "BIN":
            if trunc:
                it = lt[2]
                return f"{lt[1]} = Cobol.binary(BigDecimal.valueOf({expr}), {it.digits}, {_b(it.signed)}, false, CS);"
            return f"{lt[1]} = {expr};"
        if lt and lt[0] == "NUM":
            return f"{lt[1]} = BigDecimal.valueOf({expr});"
        return f"Cobol.store({self.eib(name)}, BigDecimal.valueOf({expr}), false, CS);"

    def eib_set_text(self, name: str, expr: str) -> str:
        """Write an alphanumeric DFHEIBLK field from a Java String: Cobol.fit when lifted (#12842), else Cobol.move."""
        lt = self.lift(E.Ref(name, ["DFHEIBLK"]))
        if lt and lt[0] == "X":
            return f"{lt[1]} = Cobol.fit({expr}, {lt[2].size});"
        return f"Cobol.move({expr}, {self.eib(name)}, CS);"

    def eib_set_aid(self, src: str) -> str:
        """Write EIBAID from a DFHAID constant Field: Cobol.text when lifted (#12842), else Cobol.move."""
        lt = self.lift(E.Ref("EIBAID", ["DFHEIBLK"]))
        if lt and lt[0] == "X":
            return f"{lt[1]} = Cobol.text({src}, CS);"
        return f"Cobol.move({src}, {self.eib('EIBAID')}, CS);"

    # ---- values -----------------------------------------------------------------------------------------------------
    def const(self, v: Decimal) -> str:
        key = str(v)
        if key not in self.consts:
            # named by its value: D16, D0_05 (0.05), DM1 (-1); the literal's scale is kept (16 and 16.0 differ)
            name = "D" + re.sub(r"[^A-Za-z0-9]", "_", key.replace("-", "M"))
            while name in self.consts.values():
                name += "_"
            self.consts[key] = name
        return self.consts[key]

    @_reads
    def num(self, e) -> str:
        """A Java BigDecimal expression for an arithmetic expression."""
        if self.fmode is not None:
            return self.fnum(e)
        if self.has_float(e):  # an expression with a float operand outside a statement's own mode: a comparand
            with self.floating("LONG"):
                return self.fnum(e)
        if isinstance(e, E.Lit):
            if isinstance(e.value, Decimal):
                return self.const(e.value)
            raise Untranslatable("a nonnumeric literal in arithmetic")
        lo = self.lift(e)
        if lo and lo[0] == "BIN":
            return f"BigDecimal.valueOf({lo[1]})"
        if lo and lo[0] == "NUM":
            return lo[1]
        if isinstance(e, E.Ref):
            it = self.resolve(e)
            if it.category not in ("NUMERIC", "NUMERIC-EDITED"):
                # an alphanumeric used as a number (e.g. a PIC X subscript): its digits
                return f"Cobol.num({self.field_expr(e)}, CS)"
            return f"Cobol.num({self.field_expr(e)}, CS)"
        if isinstance(e, E.Fig) and e.kind == "ZEROS":
            return "BigDecimal.ZERO"
        if isinstance(e, (E.Bin, E.Neg)):
            p = self.osvs.get(id(e))
            if p is not None and p[0] == "FOLD":  # cobc folded the two literals at compile time (det/osvs.py)
                return self.const(p[1].value)
            v = self.num_op(e)
            # ARITHMETIC-OSVS: cobc truncates this intermediate (cob_decimal_align, det/osvs.py)
            return f"Cobol.align({v}, {p[1]})" if p is not None else v
        if isinstance(e, E.LengthOf):
            return self.length_of(e)
        if isinstance(e, E.Func):
            return self.func(e)
        raise Untranslatable(f"expression {type(e).__name__}")

    def dc(self, n: O.Num) -> str:
        """libcob's decimal constant of a literal (Cobol.Dc): one per literal as cobc keys it (its digits as written,
        scale and sign), its scale changed by use."""
        if n.key not in self.dcs:
            name = "DC_" + re.sub(r"[^A-Za-z0-9]", "_", str(n.value).replace("-", "M"))
            while name in (x for x, _ in self.dcs.values()):
                name += "_"
            self.dcs[n.key] = (name, str(n.value))
        return self.dcs[n.key][0]

    def dc_literal(self, e) -> O.Num | None:
        """The literal on the right of an operation that cobc makes a decimal constant (planned expressions only)."""
        if O.PLANNED not in self.osvs:
            return None
        p = self.osvs.get(id(e))
        if p is not None and p[0] == "FOLD":
            return p[1]
        if isinstance(e, E.Lit) and isinstance(e.value, Decimal):
            return O.Num.written(e.text) if e.text else O.Num.of(e.value)
        if isinstance(e, E.LengthOf):
            return O.Num.of(Decimal(self.osvs_length(e)))
        return None

    def wide_op(self, fn: str, a: str, b: str) -> str:
        """`a fn b` on BigDecimals; under ARITH(EXTEND) through Cobol, whose result past 30 digits stops by name (#4706)."""
        return f"Cobol.{fn}({a}, {b})" if self.arith_extend else f"{a}.{fn}({b})"

    def num_op(self, e) -> str:
        # an operand that may be libcob's NaN (a zero divisor, #4655): the operation through Cobol, NaN in, NaN out
        nan = not self.intr and self.fmode is None
        if isinstance(e, E.Neg):
            nan = nan and _may_nan(e.operand)
            if O.PLANNED in self.osvs:  # cobc: 0 - x (its scale: x's, at least 0; a literal x a decimal constant)
                lit = self.dc_literal(e.operand)
                if lit is not None:
                    return f"Cobol.subtract(BigDecimal.ZERO, {self.dc(lit)})"
                if nan:
                    return f"Cobol.subtract(BigDecimal.ZERO, {self.num(e.operand)})"
                return f"BigDecimal.ZERO.subtract({self.num(e.operand)})"
            if nan:
                return f"Cobol.negate({self.num(e.operand)})"
            return f"{self.num(e.operand)}.negate()"
        # ARITH(EXTEND): every + - * through Cobol, whose result stops by name past 30 digits (#4706)
        nan = nan and (_may_nan(e.left) or _may_nan(e.right) or self.arith_extend)
        lit = self.dc_literal(e.right)
        if lit is not None:
            a = self.num(e.left)
            if e.op == "**" and lit.sign < 0:
                raise Untranslatable(
                    "ARITHMETIC-OSVS: a negative literal exponent (libcob overwrites the constant, #4287)"
                )
            fn = {"+": "add", "-": "subtract", "*": "multiply", "/": "divide", "**": "power"}[e.op]
            return f"Cobol.{fn}({a}, {self.dc(lit)})"
        a, b = self.num(e.left), self.num(e.right)
        if nan and e.op in ("+", "-", "*"):
            return f"Cobol.{ {'+': 'add', '-': 'subtract', '*': 'multiply'}[e.op] }({a}, {b})"
        if e.op == "+":
            return f"{a}.add({b})"
        if e.op == "-":
            return f"{a}.subtract({b})"
        if e.op == "*":
            return f"{a}.multiply({b})"
        if e.op == "/":
            return f"Cobol.divideIntr({a}, {b})" if self.intr else f"Cobol.divide({a}, {b})"
        if e.op == "**":
            return f"Cobol.power({a}, {b})"
        raise Untranslatable(f"operator {e.op}")

    def func(self, f: E.Func) -> str:
        refmod = next((a[1] for a in f.args if isinstance(a, tuple) and a[0] == "REFMOD"), None)
        if refmod is None:
            return self.intr_func(f)
        # #4462: FUNCTION CURRENT-DATE (1:4): the characters of the function's text (an alphanumeric function only)
        if f.name not in ("UPPER-CASE", "LOWER-CASE", "TRIM", "REVERSE", "CURRENT-DATE"):
            raise Untranslatable(f"FUNCTION {f.name} with a reference modification")
        start, length = refmod
        at = f"{self.int_expr(start)} - 1"
        end = f", {at} + {self.int_expr(length)}" if length is not None else ""
        return f"{self.intr_func(f)}.substring({at}{end})"

    def intr_func(self, f: E.Func) -> str:
        self.intr += 1
        try:
            return self._func(f)
        finally:
            self.intr -= 1

    def current_date_expr(self) -> str:
        """The run's clock as FUNCTION CURRENT-DATE's text (the CICS task's, or the batch clock)."""
        return "DetCics.currentDate(task.now())" if self.cics is not None else self.clock

    def _func(self, f: E.Func) -> str:
        name = f.name
        args = [a for a in f.args if not (isinstance(a, tuple) and a[0] == "REFMOD")]
        if name == "TRIM" and len(args) == 2 and isinstance(args[1], E.Ref) and args[1].name in ("LEADING", "TRAILING"):
            return f"Funcs.trim{args[1].name.title()}({self.text(args[0])})"
        if name in ("UPPER-CASE", "LOWER-CASE", "TRIM", "REVERSE") and len(args) == 1:
            return f"Funcs.{_camel(name)}({self.text(args[0])})"
        if name == "CURRENT-DATE":
            return self.current_date_expr()
        if name in ("NUMVAL", "NUMVAL-C", "TEST-NUMVAL", "TEST-NUMVAL-C") and len(args) == 1:
            return f"Funcs.{_camel(name)}({self.numval_arg(args[0])})"
        if name in ("INTEGER-OF-DATE", "DATE-OF-INTEGER", "INTEGER", "INTEGER-PART", "ABS") and len(args) == 1:
            return f"Funcs.{_camel(name)}({self.num(args[0])})"
        if name in ("MOD", "REM", "MIN", "MAX") and len(args) >= 2:
            return f"Funcs.{_camel(name)}({', '.join(self.num(a) for a in args)})"
        if name == "DISPLAY-OF" and len(args) == 1:  # #11114: no code page argument (the record charset)
            national = self.national_field(args[0])
            if national is not None:
                return f"Funcs.displayOf({national}.raw(), CS)"
        if name == "LENGTH" and len(args) == 1:
            if self.is_xml_ntext(args[0]):
                return "BigDecimal.ZERO"
            return f"BigDecimal.valueOf({self.text(args[0])}.length())"
        if name == "RANDOM" and len(args) <= 1:
            # the run unit's sequence (Funcs.Random): the oracle's generator, not z/OS's (oracle_assumptions C12)
            self.uses_random = True
            return f"funcRandom.next({self.num(args[0])})" if args else "funcRandom.next()"
        if name == "ANNUITY":
            # IBM (6.4 Language Reference, ANNUITY): arg-1 / (1 - (1 + arg-1) ** -arg-2), or 1 / arg-2 when arg-1 is 0,
            # a floating-point approximation; the power with a variable exponent is the run-time routine whose bits
            # IBM does not document, so no result is modelled (the same hole as `**`, oracle_assumptions.md C6)
            raise Untranslatable(
                "FUNCTION ANNUITY (IBM defines arg-1 / (1 - (1 + arg-1) ** -arg-2) but not the bits of the power "
                "or of the floating-point result; oracle_assumptions.md C6)"
            )
        raise Untranslatable(f"FUNCTION {name}")

    def numval_arg(self, a) -> str:
        """The text NUMVAL / NUMVAL-C (and their TEST- functions) read from argument-1."""
        arg = self.text(a)
        if any(r.decimal_comma for r in self.p.records):
            # #4462: DECIMAL-POINT IS COMMA -- the argument's `,` is its decimal point and `.` its separator:
            # swapped, it is the text the functions read with the standard ones (a position for a position)
            arg = f"{arg}.replace('.', '\\u0000').replace(',', '.').replace('\\u0000', ',')"
        return arg

    @staticmethod
    def hex_text(b: bytes, pad: int = 0) -> str:
        """A hexadecimal literal X'hh..' as Java text (#4698). IBM (Enterprise COBOL Language Reference, "Hexadecimal
        notation for alphanumeric literals"): exactly those bytes, no code-page translation -- so not the record
        charset's encoding of a latin-1 view of them. Cobol.hex gives the text that charset encodes back to the
        bytes; `pad` trailing blanks (an ordinary character, so the charset's own blank) fill a MOVE's receiver."""
        out = f"Cobol.hex({jstr(b.decode('latin-1'))}, CS)"
        return f"({out} + {jstr(' ' * pad)})" if pad else out

    @_reads
    def text(self, e) -> str:
        """A Java String for an operand's text."""
        if isinstance(e, E.Lit):
            if isinstance(e.value, Decimal):
                return jstr(str(e.value))
            if isinstance(e.value, bytes):
                return self.hex_text(e.value)
            return jstr(e.value)
        lo = self.lift(e)
        if lo and lo[0] == "X":
            return lo[1]
        if isinstance(e, E.Ref):
            part = self.typed_part(e)  # #10822: a reference modification of a typed item, read from its value
            if part is not None:
                return part[0]
            return f"Cobol.text({self.field_expr(e)}, CS)"
        if isinstance(e, E.Func):
            return self.func(e)
        raise Untranslatable(f"text of {type(e).__name__}")

    def is_numeric(self, e) -> bool:
        if isinstance(e, E.Lit):
            return isinstance(e.value, Decimal)
        if isinstance(e, E.Ref):
            try:
                return self.resolve(e).category in ("NUMERIC", "FLOAT")
            except Untranslatable:
                return False
        if isinstance(e, (E.Bin, E.Neg, E.LengthOf)):
            return True
        if isinstance(e, E.Func):
            return e.name in ("NUMVAL", "NUMVAL-C", "TEST-NUMVAL", "TEST-NUMVAL-C", "INTEGER-OF-DATE", "DATE-OF-INTEGER", "INTEGER", "MOD",
                              "REM", "ABS", "LENGTH", "MIN", "MAX", "INTEGER-PART", "RANDOM")  # fmt: skip
        return False

    # ---- conditions ---------------------------------------------------------------------------------------------
    @_reads
    def cond(self, c) -> str:
        if isinstance(c, tuple) and c and c[0] == "UNPARSED":
            raise Untranslatable(f"condition: {c[2]}")
        if isinstance(c, E.And):
            return f"({self.cond(c.left)} && {self.cond(c.right)})"
        if isinstance(c, E.Or):
            return f"({self.cond(c.left)} || {self.cond(c.right)})"
        if isinstance(c, E.Not):
            return f"!({self.cond(c.cond)})"
        if isinstance(c, E.CondName):
            cn = self.resolve_cond(c.ref)
            if cn is None and c.abbrev is not None:
                op, subject, negated = c.abbrev  # an abbreviated relation's object
                t = self.cond(E.Rel(op, subject, c.ref))  # (#5042: a pointer subject takes the pointer tests)
                return f"!({t})" if negated else t
            if cn is None:
                raise Untranslatable(f"condition-name {c.ref.name}")
            return self.cond_test(cn, c.ref.subscripts)
        if isinstance(c, E.ClassCond):
            if c.kind in ("POSITIVE", "NEGATIVE", "ZERO"):
                sig = {"POSITIVE": "> 0", "NEGATIVE": "< 0", "ZERO": "== 0"}[c.kind]
                with self.relation():
                    t = f"{self.cmp_num(c.operand)}.signum() {sig}"
            else:
                if not isinstance(c.operand, E.Ref):
                    raise Untranslatable("class condition on an expression")
                fn = {"NUMERIC": "isNumeric", "ALPHABETIC": "isAlphabetic", "ALPHABETIC-UPPER": "isAlphabeticUpper",
                      "ALPHABETIC-LOWER": "isAlphabeticLower"}[c.kind]  # fmt: skip
                t = self.typed_class(c) or f"Cobol.{fn}({self.field_expr(c.operand)}, CS)"
            return f"!({t})" if c.negated else t
        if isinstance(c, E.Rel):
            if isinstance(c.left, E.AddrOf):
                return self.rel_address_null(c, c.left)
            if self.null_relation(c):
                return self.rel_null(c)
            if self.byte_view_relation(c) is not None:
                return self.rel_pointer_bytes(c)
            if self.view_zero_relation(c) is not None:
                return self.rel_view_zero(c)
            if self.pointer_operand(c.left) and self.pointer_operand(c.right):
                return self.rel_pointers(c)
            with self.relation():
                return self.rel(c.op, c.left, c.right)
        raise Untranslatable(f"condition {type(c).__name__}")

    def rel_address_null(self, c: E.Rel, addr: E.AddrOf) -> str:
        """#5106: `ADDRESS OF item = NULL` / `NOT =`, on a USING item of a sibling's CALL entry: IBM sets the address of an
        OMITTED item to NULL, so the test is whether the caller passed a reference (`present`, set at the entry).
        Any other ADDRESS OF relation stays refused by name."""
        r = addr.ref
        k = self.entry_items.get(r.name.upper())
        if c.op not in ("=", "<>") or k is None or r.subscripts or r.qualifiers or r.refmod:
            raise Untranslatable("condition: ADDRESS OF")
        self.entry_tested = True
        return f"present[{k}]" if c.op == "<>" else f"!present[{k}]"

    @staticmethod
    def null_relation(c: E.Rel) -> bool:
        """#5197 (X56): whether a relation has NULL for an operand (no arithmetic plan: it compares no number)."""
        return any(isinstance(x, E.Fig) and x.kind == E.NULL_POINTER for x in (c.left, c.right))

    def rel_null(self, c: E.Rel) -> str:
        """#5197 (X56): `pointer = NULL` / `NULL = pointer` (and NOT =, which the parser wraps in Not). IBM allows only = and
        NOT = between a pointer and NULL (or another pointer); a pointer holds a handle whose zero is NULL (X47), so the
        test is all-zero bytes, the figurative's own comparison. Everything else is refused by name."""
        if c.op != "=":
            raise Untranslatable(
                f"pointer {c.op} NULL: only = and NOT = compare a pointer (IBM Enterprise COBOL relation conditions, X56)"
            )
        sides = [x for x in (c.left, c.right) if not (isinstance(x, E.Fig) and x.kind == E.NULL_POINTER)]
        if len(sides) != 1:
            raise Untranslatable("NULL compared with NULL (not a pointer comparison, X56)")
        if not isinstance(sides[0], E.Ref) or sides[0].subscripts or sides[0].qualifiers or sides[0].refmod:
            raise Untranslatable("NULL compared with something that is not a plain pointer item (X56)")
        return f"Cobol.compareFigurative({self.pointer_item(sides[0].name)}, Figurative.LOW_VALUES, CS) == 0"

    def byte_view_relation(self, c) -> str | None:
        """#6876 (X59): the pointer whose `PIC X(4)` byte view a relation tests against X'FF000000' (IBM's ADDRESS COMMAREA
        result for a task with no COMMAREA), either side; None for anything else (it stays refused by field_expr)."""
        for view, lit in ((c.left, c.right), (c.right, c.left)):
            if (
                isinstance(view, E.Ref) and not (view.subscripts or view.qualifiers or view.refmod)
                and isinstance(lit, E.Lit) and lit.value == b"\xff\x00\x00\x00"
            ):  # fmt: skip
                return self.pointer_byte_view_of.get(view.name.upper())
        return None

    def view_zero_relation(self, c) -> str | None:
        """#6876 (X47): the pointer whose pure numeric view (program.pointer_view_of) a relation compares with zero (`0`, ZERO,
        ZEROS, ZEROES), either side; None for anything else (it stays refused by field_expr), and in batch, where a pointer's
        zero is not stated (the z/OS control blocks of #5856: BUMP-TIOT = 0 stays a hole)."""
        if self.cics is None:
            return None
        for view, zero in ((c.left, c.right), (c.right, c.left)):
            is_zero = (isinstance(zero, E.Fig) and zero.kind == "ZEROS" and zero.all_literal is None) or (
                isinstance(zero, E.Lit) and isinstance(zero.value, Decimal) and zero.value == 0
            )
            ptr = self.view_pointer(view)
            if is_zero and ptr is not None:
                return ptr
        return None

    def rel_view_zero(self, c: E.Rel) -> str:
        """#6876 (X47): `view = 0` (and NOT =, which the parser wraps in Not) over a numeric view of a pointer (CAGMZ's
        `IF WS-PTR2-N = 0`). A handle's zero is NULL, so the test is the pointer's NULL test (rel_null); the view's bytes are
        never read as a number. Only = is a test of it; an ordering operator is refused by name."""
        if c.op != "=":
            raise Untranslatable(f"pointer numeric view {c.op} zero: only = and NOT = test a pointer for NULL (X47)")
        ptr = self.view_zero_relation(c)
        if ptr is None:
            raise Untranslatable("pointer numeric view compared with something other than zero (X47)")
        return f"Cobol.compareFigurative({self.pointer_item(ptr)}, Figurative.LOW_VALUES, CS) == 0"

    def rel_pointer_bytes(self, c: E.Rel) -> str:
        """#6876 (X59): `byte-view = X'FF000000'` (and NOT =, which the parser wraps in Not). A handle is not an address, so
        the view is not compared as bytes: the runtime says whether the pointer is the no-COMMAREA address
        (DetCics.isNoCommareaAddress). Only = is a test of it; any other operator is refused by name."""
        if c.op != "=":
            raise Untranslatable(
                f"pointer byte view {c.op} X'FF000000': only = and NOT = test the no-COMMAREA address (X59)"
            )
        if self.cics is None:
            raise Untranslatable("a pointer's byte view compared with X'FF000000' (CICS pointers)")
        ptr = self.byte_view_relation(c)
        if ptr is None:
            raise Untranslatable("a pointer byte view compared with a literal other than X'FF000000' (X59)")
        return f"DetCics.isNoCommareaAddress({self.pointer_item(ptr)})"

    def rel_pointers(self, c: E.Rel) -> str:
        """#5042 (X56): `pointer = pointer` (and NOT =, which the parser wraps in Not). IBM allows only = and NOT = between
        two pointers; they are equal when they address the same storage, which is the runtime's handle equality (two
        handles for one block, as a record's ADDRESS OF beside the pointer it was set to, are equal). Anything else is
        refused by name."""
        if c.op != "=":
            raise Untranslatable(
                f"pointer {c.op} pointer: only = and NOT = compare a pointer (IBM Enterprise COBOL relation conditions, X56)"
            )
        if self.cics is None:
            raise Untranslatable("a pointer compared with a pointer (CICS pointers)")
        left, right = c.left, c.right
        if not (isinstance(left, E.Ref) and isinstance(right, E.Ref)):
            raise Untranslatable("a pointer compared with a pointer that is not a plain pointer item (X56)")
        if any(x.subscripts or x.qualifiers or x.refmod for x in (left, right)):
            raise Untranslatable("a pointer compared with a pointer that is not a plain pointer item (X56)")
        a, b = self.pointer_item(left.name), self.pointer_item(right.name)
        return f"DetCics.samePointer(task, {a}, {b})"

    def cmp_num(self, e) -> str:
        """A comparison operand's value: a plain numeric zoned item is read as libcob compares it (Cobol.cmpNum,
        #4662: a non-digit, and no PUT_SIGN rewrite of the sign), anything else as an arithmetic operand."""
        if isinstance(e, E.Ref) and self.lift(e) is None:
            it = self.resolve(e)
            if it.category == "NUMERIC" and it.usage == "DISPLAY":
                return f"Cobol.cmpNum({self.field_expr(e)}, CS)"
        return self.num(e)

    def pointer_relation(self, c) -> bool:
        """A relation of two pointer items: no arithmetic plan (rel_pointers), like a NULL one."""
        return self.pointer_operand(c.left) and self.pointer_operand(c.right)

    def pointer_operand(self, e) -> bool:
        try:
            return isinstance(e, E.Ref) and self.resolve(e).usage == "POINTER"
        except Untranslatable:
            return False

    def rel(self, op: str, a, b) -> str:
        # #5197 (X56): a pointer is compared only with NULL (rel_null) or another pointer (rel_pointers); against a
        # number or with an ordering operator it is refused by name
        if self.pointer_operand(a) or self.pointer_operand(b):
            other = "another pointer" if self.pointer_operand(a) and self.pointer_operand(b) else "a non-pointer"
            raise Untranslatable(
                f"a pointer compared with {other if op == '=' else op}: only = / NOT = with NULL is modelled (X56)"
            )
        jop = {"=": "==", ">": ">", "<": "<", ">=": ">=", "<=": "<="}[op]
        if self.has_float(a) or self.has_float(b):
            return self.rel_float(jop, a, b)
        lifted = self.rel_part(jop, a, b)
        if lifted is None:
            lifted = self.rel_lifted(jop, a, b)
        if lifted is not None:
            return lifted
        # numeric comparison when both sides are numeric (or one is ZERO against a number)
        if (self.is_numeric(a) and self.is_numeric(b)) or (
            self.is_numeric(a) and isinstance(b, E.Fig) and b.kind == "ZEROS") or (
            self.is_numeric(b) and isinstance(a, E.Fig) and a.kind == "ZEROS"):  # fmt: skip
            self.p_scaled_expr(a, True)
            self.p_scaled_expr(b, True)
            return f"{self.cmp_num(a)}.compareTo({self.cmp_num(b)}) {jop} 0"
        if isinstance(a, E.Ref):
            return f"{self.cmp(a, b, jop)} {jop} 0"
        if isinstance(b, E.Ref):
            flipped = {"==": "==", ">": "<", "<": ">", ">=": "<=", "<=": ">="}[jop]
            return f"{self.cmp(b, a, jop)} {flipped} 0"
        if isinstance(a, E.Func) or isinstance(b, E.Func):
            c = self.coll(jop)
            if c:
                return f"Cobol.compareText({self.text(a)}, {self.text(b)}, CS{c}) {jop} 0"
            return f"Cobol.compareText({self.text(a)}, {self.text(b)}) {jop} 0"
        raise Untranslatable("comparison of two non-data operands")

    def p_scaled_expr(self, e, condition: bool) -> None:
        """#4670: refuses, by name, an arithmetic expression whose P-scaled operand GnuCOBOL 3.1.2 evaluates at a
        precision of its own (no model): in a condition, any expression naming one (IF PR / 7 > 171 and PR * 2 > 2399
        are false for PIC 99PP VALUE 1200); in a COMPUTE, a right-P item in a division or beside two more operands
        ((PR / 7) * PR drops quotient digits; I5 + PR * 0.5 and B0 * .03 * PS lose the product). A P-scaled item
        alone, a left-P item anywhere in a COMPUTE, and one operation of a right-P item with one operand are
        modelled (measured against the oracle)."""
        refs: list = []
        division = False
        leaves = 0

        def walk(x) -> None:
            nonlocal division, leaves
            if isinstance(x, E.Bin):
                division |= x.op == "/"
                walk(x.left)
                walk(x.right)
            elif isinstance(x, E.Neg):
                walk(x.operand)
            else:
                leaves += 1
                if isinstance(x, E.Ref):
                    refs.append(x)

        walk(e)
        if not isinstance(e, (E.Bin, E.Neg)) or not refs:
            return
        for r in refs:
            try:
                it = self.resolve(r)
            except Untranslatable:
                continue  # refused where it is translated
            if it.p_scaled and (condition or (it.scale < 0 and (division or leaves > 2))):
                where = "a condition" if condition else "a COMPUTE with a division or three operands"
                raise Untranslatable(f"{r.name}, PIC {it.pic}: a P-scaled operand in {where} (GnuCOBOL's "
                                     "intermediate precision for it is not modelled, #4670)")  # fmt: skip

    def rel_float(self, jop: str, a, b) -> str:
        """A comparison with a COMP-1 / COMP-2 comparand, in floating point (IBM: "if either comparand is a
        floating-point value"): long, unless both are COMP-1 items -- a fixed-point comparand converted to long."""
        for x in (a, b):
            if (isinstance(x, E.Fig) and x.kind != "ZEROS") or not (self.is_numeric(x) or isinstance(x, E.Fig)):
                raise Untranslatable(f"a COMP-1 / COMP-2 item compared with a nonnumeric operand ({FLOAT_BYTES})")
        fa, fb = self.float_item(a), self.float_item(b)
        mode = "SHORT" if fa is not None and fb is not None and fa.usage == fb.usage == "COMP-1" else "LONG"
        with self.floating(mode):
            return f"{self.num(a)}.compareTo({self.num(b)}) {jop} 0"

    def cmp(self, a: E.Ref, b, jop: str = "<") -> str:
        """A comparison of `a` with `b` as an int (<0, 0, >0); `jop` the relation it is for: an alphanumeric one is
        made under the PROGRAM COLLATING SEQUENCE where that can change its result (self.coll)."""
        fa = self.field_expr(a)
        numeric = self.is_numeric(a) and (
            self.is_numeric(b) or (isinstance(b, E.Fig) and b.kind == "ZEROS") or isinstance(b, (E.Bin, E.Neg))
        )
        c = "" if numeric else self.coll(jop, a, b)
        if isinstance(b, E.Ref):
            self.digits_as_text(a, b)
            return f"Cobol.compare({fa}, {self.field_expr(b)}, CS{c})"
        if isinstance(b, E.Lit):
            if isinstance(b.value, Decimal) and (not self.is_numeric(a) or a.refmod is not None):
                return f"Cobol.compare({fa}, {jstr(self.literal_text(b.value, a, jop))}, CS{c})"  # #4665
            if isinstance(b.value, Decimal):
                return f"Cobol.compare({fa}, {self.const(b.value)}, CS{c})"
            return f"Cobol.compare({fa}, {self.text(b)}, CS{c})"
        if isinstance(b, E.Fig):
            if b.kind == "ALL":  # the literal repeated to the item's length (#4557)
                return f"Cobol.compareAll({fa}, {jstr(b.all_literal or '')}, CS{c})"
            return f"Cobol.compareFigurative({fa}, Figurative.{self.fig(b.kind)}, CS{c})"
        if isinstance(b, E.Func):
            if c:
                return f"Cobol.compareText(Cobol.text({fa}, CS), {self.text(b)}, CS{c})"
            return f"Cobol.compareText(Cobol.text({fa}, CS), {self.text(b)})"
        if isinstance(b, (E.Bin, E.Neg)):
            if not self.is_numeric(a) or a.refmod is not None:  # #4665: GnuCOBOL compares it as some text
                raise Untranslatable(f"the nonnumeric {a.name} compared with an arithmetic expression: not modelled "
                                     f"(C13)")  # fmt: skip
            return f"Cobol.num({fa}, CS).compareTo({self.num(b)})"
        raise Untranslatable(f"comparison with {type(b).__name__}")

    # ---- a numeric operand compared as a nonnumeric one (#4665) ------------------------------------------------
    # IBM Enterprise COBOL 6.4 Language Reference, "Comparison of numeric and alphanumeric operands": against an
    # alphanumeric, alphabetic or edited operand (a numeric-edited item is not numeric) a numeric one is compared as
    # though moved to an alphanumeric item of as many characters as its digits -- a nonnumeric comparison, never one
    # by value. GnuCOBOL (the oracle) compares the same characters, except where register C13 records otherwise:
    # those are refused by name here.
    def literal_text(self, v: Decimal, against: E.Ref | L.Item | None = None, jop: str = "<") -> str:
        """A numeric literal as the characters it is compared as against a nonnumeric operand (`against`, in relation
        `jop`): its digits as written (leading zeros kept, the decimal point dropped). A signed one is refused:
        GnuCOBOL compares its sign character, IBM moves no sign (C13). A non-integer one IBM does not allow; the
        oracle's digits are modelled (C13), except an equality with a numeric-edited item of fewer decimal places:
        GnuCOBOL decides that one when it compiles (= false, NOT = true) whatever the item holds (C13)."""
        spelling = getattr(v, "spelling", None)
        if spelling is None:  # a value of no literal (DFHRESP, CVDA): its digits
            if v < 0 or v != v.to_integral_value():
                raise Untranslatable(f"the value {v} compared with a nonnumeric operand: not modelled (C13)")
            return str(int(v))
        if spelling[:1] in "+-":
            raise Untranslatable(f"the signed numeric literal {spelling} compared with a nonnumeric operand: GnuCOBOL "
                                 f"compares its sign character, IBM no sign (C13)")  # fmt: skip
        if jop in ("==", "!=") and against is not None:
            try:
                it = self.resolve(against) if isinstance(against, E.Ref) else against
            except Untranslatable:
                it = None
            exp = v.as_tuple().exponent
            places = -exp if isinstance(exp, int) else 0
            if it is not None and it.category == "NUMERIC-EDITED" and places > it.scale:
                raise Untranslatable(f"the numeric literal {spelling} compared for equality with the numeric-edited "
                                     f"{it.name}, which has fewer decimal places: GnuCOBOL decides it when it "
                                     f"compiles, IBM rejects a non-integer (C13)")  # fmt: skip
        return spelling.replace(".", "").replace(",", "")

    def digits_as_text(self, a: E.Ref, b: E.Ref) -> None:
        """Refuse a numeric item compared as its characters with a nonnumeric one, a group too (#4671; `a` against `b`, either
        way round) where the oracle's characters are not IBM's (C13): a SIGN SEPARATE item (GnuCOBOL compares its
        sign character), a P-scaled one (GnuCOBOL its stored digits) and a packed or binary one (IBM
        rejects the program)."""
        for num, other in ((a, b), (b, a)):
            try:
                it, ot = self.resolve(num), self.resolve(other)
            except Untranslatable:
                continue
            text = other.refmod is not None or ot.category in ("ALPHANUMERIC", "ALPHABETIC", "NUMERIC-EDITED",
                                                               "ALPHANUMERIC-EDITED", "GROUP")  # fmt: skip
            if num.refmod is not None or it.category != "NUMERIC" or not text:
                continue
            if it.usage != "DISPLAY":  # IBM's table has no entry for a native numeric item against a nonnumeric one
                raise Untranslatable(f"{num.name} ({it.usage}) compared with the nonnumeric {other.name}: IBM rejects "
                                     f"a packed or binary operand there, GnuCOBOL compares its "
                                     f"digits (C13)")  # fmt: skip
            if it.sign_separate and it.signed:
                raise Untranslatable(f"{num.name} (SIGN SEPARATE) compared with the nonnumeric {other.name}: GnuCOBOL "
                                     f"compares its sign character, IBM no sign (C13)")  # fmt: skip
            if "P" in it.symbols():
                raise Untranslatable(f"{num.name} (P-scaled) compared with the nonnumeric {other.name}: not modelled "
                                     f"(C13)")  # fmt: skip

    # ---- PROGRAM COLLATING SEQUENCE (#4539) -------------------------------------------------------------------
    def coll(self, jop: str, *operands) -> str:
        """The argument suffix ', COLLATING' when a nonnumeric relation `jop` compares under the PROGRAM COLLATING
        SEQUENCE, else ''.

        IBM (Enterprise COBOL 6.4 Language Reference, OBJECT-COMPUTER paragraph; "Comparison of alphanumeric
        operands"): the program collating sequence orders the nonnumeric comparisons of relation conditions
        (condition-names, EVALUATE, PERFORM UNTIL and SEARCH conditions are relation conditions), never a numeric one
        (by value) nor a national one (the translator refuses national data). NATIVE, STANDARD-1 and STANDARD-2 are
        the data's byte order (register D1; Gen.collating). Under an EBCDIC or a literal alphabet an ordering relation
        (<, >, <=, >=, a THRU range) is made in the alphabet (Sort.Collating: IBM's order, refused by name where
        GnuCOBOL's differs); an equality only when the alphabet has ALSO -- without it each character has a position
        of its own, so equal positions are equal bytes. Each item operand must hold characters only (an alphabet
        orders characters; a packed or binary byte is no character)."""
        name = self.program_collating
        if name is None or (jop == "==" and "ALSO" not in self.alphabets.get(name, [])):
            return ""
        expr = self.collating("relation condition: PROGRAM", name)
        if expr is None:
            return ""
        for e in operands:
            if isinstance(e, E.Ref):
                it = self.resolve(e)
                if not (_text_item(it) or _unsigned_zoned(it)):
                    raise Untranslatable(f"{e.name} compared under PROGRAM COLLATING SEQUENCE {name}: holds "
                                         f"numeric or national items: not modelled")  # fmt: skip
        self.pcs_used = expr
        return ", COLLATING"

    def fig(self, kind: str) -> str:
        """The runtime's Figurative constant, refused by name where the PROGRAM COLLATING SEQUENCE defines it."""
        self.fig_char(kind)
        return _fig(kind)

    def fig_char(self, kind: str) -> str | None:
        """A figurative's character (None for ALL). HIGH-VALUE and LOW-VALUE are the characters of the highest and
        the lowest position in the program collating sequence (IBM: Language Reference, "Figurative constant
        values"; GnuCOBOL likewise: LOW-VALUE is a literal alphabet's first character). Under a literal alphabet
        they are not X'FF' / X'00': refused by name. Under EBCDIC they are the native ones on both sides."""
        name = self.program_collating
        if kind in ("HIGH", "LOW") and name is not None:
            defn = self.alphabets.get(name) or ["?"]
            if defn[0] not in ("NATIVE", "STANDARD-1", "STANDARD-2", "EBCDIC"):
                raise Untranslatable(f"{kind}-VALUE under PROGRAM COLLATING SEQUENCE {name} (the character of its "
                                     f"{'highest' if kind == 'HIGH' else 'lowest'} position): not modelled")  # fmt: skip
        return FIG_CHAR.get(kind)

    def cond_field(self, cn: L.Item, subscripts=()) -> str:
        """The item an 88 tests, its subscripts applied (the 88's own, as written on the condition-name)."""
        parent = cn.parent
        if parent is None:
            raise Untranslatable(f"88 {cn.name}: no parent item")
        packed = self.check_lift(parent)  # an 88 on a synced group, or on an alias of typed bytes (#10822)
        if parent.category != "FLOAT" and self.overlaps_float(parent):
            raise Untranslatable(f"88 {cn.name}: its item's bytes hold a COMP-1 / COMP-2 item ({FLOAT_BYTES})")
        if parent.usage != "COMP-5" and self.overlaps_float(parent, self.comp5_extents):
            raise Untranslatable(f"88 {cn.name}: its item's bytes hold a COMP-5 item ({COMP5_BYTES})")
        f = self.ids.get(id(parent))
        if f is None:
            raise Untranslatable(f"88 {cn.name}: no item")
        levels = _occurs_chain(parent)
        if len(levels) != len(subscripts):
            raise Untranslatable(f"88 {cn.name}: {len(subscripts)} subscripts for {len(levels)} OCCURS levels")
        if packed:
            f = f"\x00PACK:{f}\x00"  # resolved by after_statement (a test packs, SET TO TRUE also unpacks)
        for lvl, sub in zip(levels, subscripts, strict=True):
            f += f".at({self.int_expr(sub)}, {lvl.size})"
        return f

    @staticmethod
    def value_node(v):
        """An 88 / VALUE entry as an expression node."""
        kind = v[0]
        if kind == "num":
            return E.Lit(v[1])
        if kind == "lit":
            return E.Lit(v[1])
        if kind == "hex":
            return E.Lit(v[1])
        if kind == "fig":
            return E.Fig(v[1])
        raise Untranslatable(f"88 value {kind}")

    def cond_test(self, cn: L.Item, subscripts=()) -> str:
        """An 88's test. Without subscripts it is a named method of the service (isAcctActive() for 88
        ACCT-ACTIVE), emitted once and called at each use: the same test, so behaviour does not change."""
        if subscripts:
            return self._cond_body(cn, subscripts)
        known = self.cond_methods.get(id(cn))
        if known is not None and id(cn) in self.cond_views:
            needs, rel = self.cond_views[id(cn)]
            for it in needs:
                self.need_view(it)
            for f, xs in rel.items():
                self.view_release.setdefault(f, []).extend(xs)
        if known is None:
            outer_need, outer_rel = self.view_need, self.view_release
            self.view_need, self.view_release = {}, {}
            try:
                body = self._method_packs(self._cond_body(cn, subscripts))
                mine = (
                    [x for ks in self.view_need.values() for xs in ks.values() for x in xs],
                    dict(self.view_release),
                )
            finally:
                self.view_need, self.view_release = outer_need, outer_rel
            if mine[0] or mine[1]:
                self.cond_views[id(cn)] = mine
                for it in mine[0]:
                    self.need_view(it)
                for f, xs in mine[1].items():
                    self.view_release.setdefault(f, []).extend(xs)
            base = "is" + "".join(w[:1].upper() + w[1:] for w in [camel(cn.name)])
            name, k = base, 1
            paras = {self.method(i) for i in range(len(self.p.proc.paragraphs))} if self.structured else set()
            while name in self.taken_names or name in JAVA_RESERVED or name in METHODS_TAKEN or name in paras:
                k += 1
                name = f"{base}{k}"
            self.taken_names.add(name)
            known = self.cond_methods[id(cn)] = (name, body, cn)
        return f"{known[0]}()"

    def _method_packs(self, body: str) -> str:
        """A condition method packs for itself: every call, from any statement, reads the typed fields as they are."""

        def pack(m: re.Match) -> str:
            name = m.group(1)
            if name in self.alias_group:
                self.alias_helpers[name] = self.ids[self.alias_group[name]]
                return f"packed_{name}()"
            return f"pack_{name}()"

        return re.sub("\x00PACK:([^\x00]*)\x00", pack, body)

    def cond_method_lines(self) -> list[str]:
        """The condition-name methods, in order of first use: each traces to its 88 and the item it tests."""
        out = []
        for name, body, cn in self.cond_methods.values():
            parent = cn.parent.name if cn.parent is not None else "?"
            out += [f"    /** 88 {cn.name} of {parent}. */", f"    private boolean {name}() {{ return {body}; }}", ""]
        return out + self.le_member_lines()

    def le_member_lines(self) -> list[str]:
        """#11114 (register L8, ASSUMED): one procedure-pointer slot per item SET TO ENTRY, and one handler per target
        (one object, so CEEHDLR's twice-registered test and CEEHDLU's match see the same routine): the four handler
        items cross to the sibling program as its BY REFERENCE byte items, and back."""
        cee = "__PACKAGE__.cobolrt.le.Ceecond"
        out = []
        if self.le_labelled:
            out += ["    /** The SERVICE LABEL each CEE3SRP token names, by its serial. */",
                    "    private final java.util.Map<Integer, Integer> leLabels = new java.util.HashMap<>();", "",
                    "    private void leResumeAt(Field token, int label) {",
                    "        int serial = 0;",
                    "        for (int k = 0; k < 4; k++) {",
                    "            serial = (serial << 8) | (token.storage().bytes[token.offset() + k] & 0xFF);",
                    "        }",
                    "        leLabels.put(serial, label);",
                    "    }", "",
                    "    /** The label CEESGL resumed at, 0 for after the CALL; a point no label noted stops. */",
                    "    private int leResumed() {",
                    f"        int serial = {cee}.task().resumePoint();",
                    "        Integer label = serial == 0 ? Integer.valueOf(0) : leLabels.get(serial);",
                    "        if (label == null) {",
                    '            throw new IllegalStateException("CEESGL: resumed at a point no SERVICE LABEL noted");',
                    "        }",
                    "        return label;",
                    "    }", ""]  # fmt: skip
        for ptr, slot in self.le_slots.items():
            out += [f"    /** PROCEDURE-POINTER {ptr}: the handler SET TO ENTRY (null until then). */",
                    f"    private {cee}.Handler {slot};", ""]  # fmt: skip
        for target in sorted({t for t, _ in self.le_handlers.values()}):
            fld = self.le_entries[target]
            refs = ", ".join(f"a{k}" for k in range(4))
            name = self.le_handler_name(target)
            big = "true" if target in self.le_entry_big else "false"
            out += [f"    /** ENTRY '{target}': the sibling program as an LE condition handler. */",
                    f"    private final {cee}.Handler {name} = {cee}.handler(this::{name}Call, {big});", "",
                    f"    private void {name}Call(byte[][] items) {{"]  # fmt: skip
            out += [f"        CobolRef<byte[]> a{k} = CobolRef.of(items[{k}]);" for k in range(4)]
            out.append(f"        this.{fld}.getObject().handleCall({refs});")
            out += [f"        items[{k}] = a{k}.get();" for k in range(4)]
            out += ["    }", ""]
        return out

    @staticmethod
    def le_handler_name(target: str) -> str:
        return "leHandler" + re.sub(r"[^A-Za-z0-9]", "_", target.title().replace("-", ""))

    # the head of every SET TO ENTRY refusal (refusal_map `procedure-pointer` matches it)
    _ENTRY_HOLE = "SET TO ENTRY: procedure / function pointers are modelled only as an LE handler;"

    def set_entry(self, s: S.Stmt, ind: str) -> list[str]:
        """#11114: `SET p TO ENTRY 'NAME'`, NAME a handler-shaped sibling program (register L8, ASSUMED); #11509: any
        other program, where only MQCB takes the pointer (program.entry_address_pointers, register W12, ASSUMED)."""
        ptr, target = s.data["ptr"], s.data["target"]
        if ptr in self.entry_address_pointers:
            return [f"{ind}Cobol.moveFigurative(Figurative.HIGH_VALUES, {self.field_expr(E.Ref(ptr))}, CS);"]
        if target not in self.le_entries:
            why = self.le_entry_why.get(target) or self.entry_refusal_why(ptr, target)
            raise Untranslatable(f"{self._ENTRY_HOLE} {ptr} TO ENTRY '{target}': {why} (register L8)")
        if ptr in self.le_ptr_why:
            raise Untranslatable(f"{self._ENTRY_HOLE} {self.le_ptr_why[ptr]} (register L8)")
        self.le_handlers[id(s)] = (target, ptr)
        return [f"{ind}{self.le_slot(ptr)} = {self.le_handler_name(target)};"]

    def entry_refusal_why(self, ptr: str, target: str) -> str:
        """#11509: why `SET ptr TO ENTRY 'target'` is not an LE handler registration, by class (register L8): the target
        is a program of its own file (link-edited, never a sibling of this source), and/or the pointer is an entry
        address handed to a non-LE consumer (a callback descriptor member), whose bytes no model reads."""
        parts = [
            f"{target} is not a program of this source (an estate program in its own file has no entry address here)"
        ]
        if ptr not in self.le_proc_ptrs:
            parts.append(
                f"{ptr} is never given to CEEHDLR / CEEHDLU or CALLed through, so it is an entry address for a "
                "non-LE consumer (its bytes are not modelled)"
            )
        return "; ".join(parts)

    def le_slot(self, ptr: str) -> str:
        return self.le_slots.setdefault(ptr, "lePtr" + re.sub(r"[^A-Za-z0-9]", "_", ptr.title().replace("-", "")))

    def le_call(self, prog: str, s: S.Stmt, ind: str) -> list[str]:
        """#11114: CEEHDLR / CEEHDLU / CEESGL on Ceecond (register L8, ASSUMED: IBM's text, the C model the twin of)."""
        args = s.data["args"]
        if prog.startswith("GGCLENV"):  # det/bll.py's guard before FUNCTION NUMVAL / NUMVAL-C
            self.le_frame = True
            currency = _b(prog == "GGCLENVC")
            return [
                f"{ind}__PACKAGE__.cobolrt.le.Ceecond.task().numval({self.numval_arg(args[0][1])}, {currency}, CS);"
            ]
        if prog.startswith("GGC"):  # det/bll.py's lowering of SERVICE LABEL
            return self.le_resume(prog, args[0][1], ind)
        if prog == "CEECMI":  # reads no handler frame; here so it sits with the other Ceecond services
            if len(args) != 4 or any(m != "REFERENCE" or not isinstance(a, E.Ref) for m, a in args):
                raise Untranslatable("CALL CEECMI: 4 items BY REFERENCE expected")
            self.le_big_endian(prog, args)
            refs = ", ".join(self.field_expr(a) for _, a in args)
            return [f"{ind}__PACKAGE__.cobolrt.le.Ceecond.cmi({refs});"]
        if prog == "CEEMGET":  # #11114: a stand-in message (register L8); reads no handler frame either
            if len(args) != 4 or any(m != "REFERENCE" or not isinstance(a, E.Ref) for m, a in args):
                raise Untranslatable("CALL CEEMGET: 4 items BY REFERENCE expected")
            self.le_big_endian(prog, args)
            refs = ", ".join(self.field_expr(a) for _, a in args)
            return [f"{ind}__PACKAGE__.cobolrt.le.Ceecond.mget({refs}, CS);"]
        if prog == "CEEMSG":  # #11114: dispatches the CEEMGET stand-in to the default message file (register L8)
            if len(args) != 3 or any(m != "REFERENCE" or not isinstance(a, E.Ref) for m, a in args):
                raise Untranslatable("CALL CEEMSG: 3 items BY REFERENCE expected")
            self.le_big_endian(prog, args)
            refs = ", ".join(self.field_expr(a) for _, a in args)
            return [f"{ind}__PACKAGE__.cobolrt.le.Ceecond.msg({refs});"]
        want = {"CEEHDLR": 3, "CEEHDLU": 2, "CEESGL": 3, "CEE3SRP": 2, "CEEMRCE": 2}[prog]
        if len(args) != want or any(m != "REFERENCE" for m, _ in args):
            raise Untranslatable(f"CALL {prog}: {want} items BY REFERENCE expected (another form is not modelled)")
        if s.data.get("returning") is not None:
            raise Untranslatable(f"CALL {prog}: RETURNING is not modelled")

        def item(a, size: int, what: str, omit: bool = True) -> str:
            if a is None:
                if not omit:
                    raise Untranslatable(f"CALL {prog}: an omitted {what} is not modelled")
                return "null"
            if not isinstance(a, E.Ref) or a.subscripts or a.refmod is not None:
                raise Untranslatable(f"CALL {prog}: the {what} is not an unsubscripted data item")
            it = self.resolve(a)
            if it.usage in ("POINTER", "PROCEDURE-POINTER", "FUNCTION-POINTER") or (it.size or 0) < size:
                raise Untranslatable(f"CALL {prog}: the {what} {a.name} is not a {size}-byte data item")
            return self.field_expr(a)

        out_args = []
        meth = {"CEEHDLR": "hdlr", "CEEHDLU": "hdlu", "CEESGL": "sgl", "CEE3SRP": "srp", "CEEMRCE": "mrce"}[prog]
        if prog in ("CEEHDLR", "CEEHDLU"):
            r = args[0][1]
            if not isinstance(r, E.Ref) or r.subscripts or r.refmod is not None:
                raise Untranslatable(f"CALL {prog}: the routine is not a PROCEDURE-POINTER item")
            ptr = self.resolve(r)
            if ptr.name in self.le_ptr_why:
                raise Untranslatable(f"CALL {prog}: {self.le_ptr_why[ptr.name]} (register L8)")
            # (layout reads the usage as POINTER: program._le_pointers names them)
            if ptr.name not in self.le_proc_ptrs:
                raise Untranslatable(f"CALL {prog}: the routine {r.name} is not a PROCEDURE-POINTER item")
            out_args.append(self.le_slot(ptr.name))
            if prog == "CEEHDLR":
                token = self.le_token(ptr.name, args[1][1])
                if token:
                    meth = "hdlrAddress"
                out_args.append(token or item(args[1][1], 4, "token"))
        elif prog in ("CEE3SRP", "CEEMRCE"):
            if prog == "CEE3SRP" and not self.le_labelled:
                raise Untranslatable("CALL CEE3SRP: no SERVICE LABEL follows it (where a resume goes is unknown)")
            out_args.append(item(args[0][1], 4, "resume token", omit=False))
        else:
            out_args.append(item(args[0][1], 12, "condition token", omit=False))
            q = args[1][1]
            if q is not None:  # #11114 (L8): a 4-byte binary q_data_token; the runtime takes only zero
                it = self.resolve(q) if isinstance(q, E.Ref) and not q.subscripts and q.refmod is None else None
                if it is None or it.usage not in ("BINARY", "COMP-5") or it.size != 4 or it.children:
                    raise Untranslatable("CALL CEESGL: q_data is not a 4-byte binary item (not modelled)")
                out_args.append(self.field_expr(q))
        out_args.append(item(args[-1][1], 12, "feedback code"))
        self.le_frame = True
        return [f"{ind}__PACKAGE__.cobolrt.le.Ceecond.task().{meth}({', '.join(out_args)});"]

    def le_big_endian(self, prog: str, args) -> None:
        """#8062, #11114: refuse an item whose bytes the twins (both big-endian) would not read as the oracle wrote them."""
        for _, a in args:
            for x in self.resolve(a).walk():
                if x.usage in ("COMP-5", "INDEX") or not x.size:  # BINARY-SHORT and its kin lay out as nothing
                    why = f"a {x.usage} item (native byte order on the oracle)" if x.size else "an item with no storage"
                    raise Untranslatable(f"CALL {prog}: {a.name} holds {x.name}, {why}: not modelled")

    def le_resume(self, prog: str, a, ind: str) -> list[str]:
        """#11114: at a SERVICE LABEL, note the token CEE3SRP just gave; after a CEESGL, set `a` to the number of the
        label a handler's CEEMRCE moved the resume cursor to (0: after the CEESGL). A point no label noted stops."""
        field = self.field_expr(a)
        if prog.startswith("GGCLESRP"):
            return [f"{ind}leResumeAt({field}, {prog[len('GGCLESRP') :]});"]
        return [f"{ind}Cobol.store({field}, BigDecimal.valueOf(leResumed()), false, CS);"]

    def le_token(self, routine: str, a) -> str | None:
        """#11114 (register L8, ASSUMED): CEEHDLR's token that is a POINTER item: its Field,
        else None. Its kind must be the one every handler SET TO ENTRY for this routine takes: the handler
        reads the bytes as its own parameter says."""
        it = self.resolve(a) if isinstance(a, E.Ref) else None
        address = it is not None and it.usage == "POINTER" and not a.subscripts and a.refmod is None
        why = self.le_token_ptrs.get(a.name) if address else None
        if why:
            raise Untranslatable(f"CALL CEEHDLR: {why} (register L8)")
        for target in sorted(self.le_setentry.get(routine, ())):
            if target in self.le_entries and (target in self.le_entry_pointer) != address:
                takes = "a POINTER" if target in self.le_entry_pointer else "a 4-byte item"
                name = a.name if isinstance(a, E.Ref) else "OMITTED"
                raise Untranslatable(
                    f"CALL CEEHDLR: the token {name} is not what the LE handler {target} takes ({takes}; register L8)"
                )
        return self.pointer_item(a.name, a) if address else None

    def _cond_body(self, cn: L.Item, subscripts=()) -> str:
        if cn.parent is not None and id(cn.parent) in self.lifted and not subscripts:
            item = E.Ref(cn.parent.name)
            tests = []
            for v in cn.values:
                if v[0] == "range":
                    tests.append(f"({self.rel('>=', item, self.value_node(v[1]))} && "
                                 f"{self.rel('<=', item, self.value_node(v[2]))})")  # fmt: skip
                else:
                    tests.append(self.rel("=", item, self.value_node(v)))
            return "(" + " || ".join(tests) + ")" if len(tests) > 1 else tests[0]
        with self.reading():  # a test never writes: no unpack after its statement
            f = self.cond_field(cn, subscripts)
        if cn.parent is not None and cn.parent.category == "FLOAT":  # Cobol.compare: in floating point (long)
            for v in cn.values:
                for x in v[1:] if v[0] == "range" else [v]:
                    if not (x[0] == "num" or x == ("fig", "ZEROS")):
                        raise Untranslatable(f"88 {cn.name}: a nonnumeric value of a {cn.parent.usage} item")
        tests = []
        for v in cn.values:
            if v[0] == "range":
                lo, hi = v[1], v[2]
                tests.append(f"({self.vcmp(f, lo, cn, '<')} >= 0 && {self.vcmp(f, hi, cn, '<')} <= 0)")
            else:
                tests.append(f"{self.vcmp(f, v, cn, '==')} == 0")
        return "(" + " || ".join(tests) + ")" if len(tests) > 1 else tests[0]

    def vcmp(self, f: str, v, cn: L.Item | None = None, jop: str = "==") -> str:
        """An 88 value against its item as an int; a nonnumeric one under the PROGRAM COLLATING SEQUENCE where that
        can change the result (a THRU range: `jop` "<"; a value: "==")."""
        kind = v[0]
        parent = cn.parent if cn is not None else None
        numeric = (
            parent is not None and parent.category == "NUMERIC" and (kind == "num" or tuple(v) == ("fig", "ZEROS"))
        )
        c = ""
        if cn is not None and parent is not None and not numeric:
            c = self.coll(jop)
            if c and not (_text_item(parent) or _unsigned_zoned(parent)):
                raise Untranslatable(f"88 {cn.name} under PROGRAM COLLATING SEQUENCE {self.program_collating}: "
                                     f"{parent.name} holds numeric or national items: not modelled")  # fmt: skip
        if kind == "num" and parent is not None and parent.category not in ("NUMERIC", "FLOAT"):
            return f"Cobol.compare({f}, {jstr(self.literal_text(v[1], parent, jop))}, CS{c})"  # #4665
        if kind == "num":
            return f"Cobol.compare({f}, {self.const(v[1])}, CS{c})"
        if kind == "lit":
            return f"Cobol.compare({f}, {jstr(v[1])}, CS{c})"
        if kind == "fig":
            return f"Cobol.compareFigurative({f}, Figurative.{self.fig(v[1])}, CS{c})"
        if kind == "hex":
            return f"Cobol.compare({f}, {self.hex_text(v[1])}, CS{c})"
        raise Untranslatable(f"88 value {kind}")

    # ---- moves --------------------------------------------------------------------------------------------------
    def move(self, src, target: E.Ref) -> str:
        national = self.national_field(target)
        if national is not None:
            # #11114: national spaces -- of SPACE, or of the zero-length XML-NTEXT (IBM: treated as SPACE)
            if (isinstance(src, E.Fig) and src.kind == "SPACES") or self.is_xml_ntext(src):
                return f"{national}.putRaw(Funcs.nationalSpaces({national}.length()));"
            raise Untranslatable(f"MOVE to the national item {target.name}: of SPACE or XML-NTEXT only (#4272)")
        if self.float_item(target) is not None or self.float_item(src) is not None:
            return self.move_float(src, target)
        lt = self.lift(target)
        if lt:
            if lt[0] == "X" and isinstance(src, E.Lit) and isinstance(src.value, Decimal):
                digits = self.literal_digits_to_text(src.value, target)  # #10822: a number into text is its digits
                if digits is not None:
                    src = E.Lit(digits)
            return self.move_lifted(src, lt)
        spliced = self.move_into_lifted(src, target)
        if spliced is not None:
            return spliced
        ls = self.lift(src)
        if ls and ls[0] == "X":  # a String sender: as an alphanumeric item of its length
            return f"Cobol.move({ls[1]}, {self.field_expr(target)}, CS);"
        if ls and self.resolve(target).category in ("NUMERIC", "NUMERIC-EDITED"):  # a number into a numeric item
            return f"Cobol.move({self.num(src)}, {self.field_expr(target)}, CS);"
        return self._move(src, target)

    def move_into_lifted(self, src, target: E.Ref) -> str | None:
        """#10822: an item, literal or figurative MOVEd into a reference modification of a typed String item: the MOVE
        into those characters (Cobol.moveTextInto and its kin), so the item stays typed. The sender is read as
        `_move_from` reads it. None: not that shape, the item moved into itself (the bytes overlap), or a family view
        (proto `variants`)."""
        if target.refmod is None or target.subscripts or not isinstance(src, (E.Ref, E.Lit, E.Fig)):
            return None
        lt = self.lift(E.Ref(target.name, target.qualifiers))
        if lt is None or lt[0] != "X" or self._family_of(lt[2]) is not None:
            return None
        if isinstance(src, E.Ref):
            if self.resolve(src) is lt[2]:
                return None
            self.noninteger_to_text(src, target)
        start, length = target.refmod
        span = f"{self.int_expr(start)}, {'null' if length is None else self.int_expr(length)}"
        if isinstance(src, E.Fig):
            if src.kind == "ALL":
                return f"{lt[1]} = Cobol.moveAllInto({lt[1]}, {jstr(src.all_literal or '')}, {span}, CS);"
            return f"{lt[1]} = Cobol.moveFigurativeInto({lt[1]}, Figurative.{self.fig(src.kind)}, {span}, CS);"
        if isinstance(src, E.Lit):
            # a number's digits as written; a noninteger one is refused (Table 47)
            digits = self.literal_digits_to_text(src.value, target) if isinstance(src.value, Decimal) else None
            sender = self.text(src) if digits is None else jstr(digits)
            return f"{lt[1]} = Cobol.moveTextInto({lt[1]}, {sender}, {span}, CS);"
        with self.reading():
            chars = self.typed_text(src) or self.typed_part(src)
            sender = chars[0] if chars else self.field_expr(src)
            return f"{lt[1]} = Cobol.moveTextInto({lt[1]}, {sender}, {span}, CS);"

    def move_float(self, src, target: E.Ref) -> str:
        """A MOVE with a COMP-1 / COMP-2 sender or receiver (#4271): numbers only -- into a float, a numeric
        literal, ZERO or a numeric item (converted to its precision); out of one, into a numeric or numeric-edited
        item (rounded, IBM "Conversions and precision"). Its bytes never move (register C6)."""
        tf, sf = self.float_item(target), self.float_item(src)
        if tf is not None:
            ft = self.value_field(target)
            if isinstance(src, E.Lit) and isinstance(src.value, Decimal):
                return f"Cobol.move({self.const(src.value)}, {ft}, CS);"
            if isinstance(src, E.Fig) and src.kind == "ZEROS":
                return f"Cobol.moveFigurative(Figurative.ZEROS, {ft}, CS);"
            if isinstance(src, E.Ref) and (sf is not None or self.resolve(src).category == "NUMERIC"):
                if self.lift(src):
                    return f"Cobol.move({self.num(src)}, {ft}, CS);"
                with self.reading():
                    return f"Cobol.move({self.value_field(src)}, {ft}, CS);"
            raise Untranslatable(f"MOVE of a nonnumeric operand to {tf.name} {tf.usage} ({FLOAT_BYTES})")
        if sf is None:
            raise Untranslatable("MOVE: no floating-point operand")
        tcat = self.resolve(target).category
        if tcat not in ("NUMERIC", "NUMERIC-EDITED"):
            raise Untranslatable(f"MOVE {sf.name} {sf.usage} to a {tcat.lower()} item ({FLOAT_BYTES})")
        lt = self.lift(target)
        if lt:
            return self.violate(lt[2])  # a typed target takes no rounded float: it stays byte storage
        ft = self.field_expr(target)
        with self.reading():
            return f"Cobol.move({self.value_field(src)}, {ft}, CS);"

    def _move(self, src, target: E.Ref) -> str:
        if self.same_number_layout(src, target):
            self._group_copy += 1
            try:
                ft = self.field_expr(target)
                with self.reading():
                    return self._move_from(src, ft, target)
            finally:
                self._group_copy -= 1
        ft = self.field_expr(target)
        with self.reading():
            return self._move_from(src, ft, target)

    def same_number_layout(self, src, target) -> bool:
        """#7646: `MOVE group TO group` where each holds a COMP-1 / COMP-2 / COMP-5 item, the two lay those items at the
        same offsets with the same usage, and the groups are the same size, no table among them. The move is a byte copy
        (MOVE of a group is alphanumeric), so each number arrives with its own bytes in the format the port holds (HFP,
        or COMP-5 big-endian under zos_comp5) as in the oracle's (IEEE, little-endian): no byte is read as anything
        else, and the numbers the two sides print afterwards agree. Any other byte use of such a group stays refused."""
        if not (isinstance(src, E.Ref) and isinstance(target, E.Ref)):
            return False
        if src.refmod is not None or target.refmod is not None or src.subscripts or target.subscripts:
            return False
        try:
            a, b = self.resolve(src), self.resolve(target)
        except Untranslatable:
            return False
        if a.pic is not None or b.pic is not None or not a.children or not b.children or a.size != b.size:
            return False
        if a.occurs > 1 or b.occurs > 1 or _occurs_chain(a) or _occurs_chain(b):
            return False
        kinds = []
        for g in (a, b):
            numbers = []
            for x in g.walk():
                if x.occurs > 1 or x.depending:
                    return False
                if x.category == "FLOAT" or (x.usage == "COMP-5" and x.size > 1):
                    numbers.append((x.offset - g.offset, x.size, x.usage))
            kinds.append(sorted(numbers))
        return bool(kinds[0]) and kinds[0] == kinds[1]

    def literal_digits_to_text(self, v: Decimal, target: E.Ref) -> str | None:
        """#8223: a numeric literal MOVEd to a group or an alphanumeric / alphabetic / alphanumeric-edited receiver (or a
        reference-modified one) is its digits as written, leading zeros kept, no sign (MOVE 08000000 TO a group
        stores 08000000, MOVE -0012 TO PIC X(6) stores 0012; GnuCOBOL measured, IBM Table 47 agrees for an integer).
        A noninteger literal is an invalid MOVE in Enterprise COBOL (Table 47; C11) and is refused. None: the receiver
        is numeric or numeric-edited, which takes the value."""
        try:
            tt = self.resolve(target)
        except Untranslatable:
            return None
        if target.refmod is None and tt.category not in ("GROUP", "ALPHABETIC", "ALPHANUMERIC", "ALPHANUMERIC-EDITED"):
            return None
        spelling = getattr(v, "spelling", None)
        if spelling is None:
            spelling = str(abs(v))
        digits = spelling.lstrip("+-")
        if "." in digits or "," in digits:
            raise Untranslatable(
                f"MOVE of the noninteger literal {spelling} to the {tt.category.lower()} {target.name}: an invalid "
                "MOVE in Enterprise COBOL (Language Reference, Table 47; C11)"
            )
        return digits

    def noninteger_to_text(self, src: E.Ref, target: E.Ref) -> None:
        """Refuse a MOVE of a noninteger numeric item to an alphanumeric one (#4996): Enterprise COBOL 6.4 Language
        Reference, MOVE, "Valid and invalid elementary moves" (Table 47), numeric noninteger sending item to an
        alphabetic / alphanumeric / alphanumeric-edited receiver: NO, a compile error on z/OS (an integer one,
        a right-P item too, is valid: each P counts as a zero). GnuCOBOL accepts it with a warning (register C11)."""
        if src.refmod is not None:
            return
        try:
            it, tt = self.resolve(src), self.resolve(target)
        except Untranslatable:
            return
        if it.category == "NUMERIC" and it.scale > 0 and tt.category in ("ALPHABETIC", "ALPHANUMERIC",
                                                                         "ALPHANUMERIC-EDITED"):  # fmt: skip
            raise Untranslatable(
                f"MOVE {src.name} (PIC {it.pic}, a noninteger numeric item) to the {tt.category.lower()} "
                f"{target.name}: an invalid MOVE in Enterprise COBOL (Language Reference, Table 47; C11)"
            )

    def _move_from(self, src, ft: str, target: E.Ref) -> str:
        if isinstance(src, E.Ref):
            self.noninteger_to_text(src, target)
            receiver = "ALPHANUMERIC" if target.refmod is not None else self.resolve(target).category
            if receiver in ("ALPHANUMERIC", "GROUP"):  # #10822: a typed item's characters, from its value
                chars = self.typed_text(src) or self.typed_part(src)
                # a group receiver takes the sender's bytes: an unsigned DISPLAY number's are its digits; a sign, a
                # packed or a binary one is not text
                if chars is not None and (receiver == "ALPHANUMERIC" or chars[2] == "X" or self.digit_bytes(chars[1])):
                    return f"Cobol.move({chars[0]}, {ft}, CS);"
            # #10822: a reference modification is alphanumeric whatever the item, so its characters say it all
            elif src.refmod is not None and (part := self.typed_part(src)) is not None:
                return f"Cobol.move({part[0]}, {ft}, CS);"
            return f"Cobol.move({self.field_expr(src)}, {ft}, CS);"
        if isinstance(src, E.Lit):
            if isinstance(src.value, Decimal):
                text = self.literal_digits_to_text(src.value, target)
                if text is not None:
                    return f"Cobol.move({jstr(text)}, {ft}, CS);"
                return f"Cobol.move({self.const(self.literal_moved(src.value, target))}, {ft}, CS);"
            return f"Cobol.move({self.text(src)}, {ft}, CS);"
        if isinstance(src, E.Fig):
            if src.kind == "ALL":
                return f"Cobol.moveAll({jstr(src.all_literal or '')}, {ft}, CS);"
            return f"Cobol.moveFigurative(Figurative.{self.fig(src.kind)}, {ft}, CS);"
        if isinstance(src, E.Func):
            if self.is_numeric(src):
                return f"Cobol.move({self.num(src)}, {ft}, CS);"
            return f"Cobol.move({self.text(src)}, {ft}, CS);"
        if isinstance(src, E.LengthOf):
            return f"Cobol.move({self.num(src)}, {ft}, CS);"
        raise Untranslatable(f"MOVE from {type(src).__name__}")

    def initialize(self, ref: E.Ref, replacing: dict | None = None) -> list[str]:
        """INITIALIZE: every elementary item of the group (not FILLER, not under a REDEFINES) to spaces or zero; with
        REPLACING (#4892), only the items of a named category, each to its value as by MOVE, the others unchanged."""
        lo = self.lift(ref)
        if lo and replacing is not None:
            value = replacing.get(_replacing_category(self.resolve(ref)))
            return [] if value is None else [self.move(value, ref)]
        if lo:
            return [self.move(E.Fig("SPACES" if lo[0] == "X" else "ZEROS"), ref)]
        it = self.resolve(ref)
        plain = self.typed_initialize and replacing is None and self._initialize_apart(it, ref)
        typed = self.lifted
        if plain:
            self.lifted = {}  # (the group's own bytes, for its untyped items: nothing to pack or unpack)
        self._init_bytes += 1  # walked to its elementary items below: a float among them is set to zero
        try:
            base = self.value_field(ref)
        finally:
            self._init_bytes -= 1
            self.lifted = typed
        out = []

        def walk(x: L.Item, redef: bool, shift: str) -> None:
            redef = redef or (bool(x.redefines) and x is not it)
            if redef:
                return
            if x.children and x.pic is None:
                for c in x.children:
                    if c.occurs > 1:
                        for k in range(c.occurs):
                            walk_occ(c, k)
                    else:
                        walk(c, redef, shift)
                return
            if x.name == "FILLER" and x is not it:
                return
            if x.usage == "POINTER":  # INITIALIZE sets a pointer NULL (GnuCOBOL, measured; oracle_assumptions.md C9):
                # all zero bytes. A port's pointer only ever holds NULL (an address is not modelled), so this is also
                # "unchanged"; a write-only pointer is skipped as before
                if x.name.upper() not in self.write_only_pointers:
                    rel = x.offset - it.offset
                    out.append(f"Cobol.moveFigurative(Figurative.LOW_VALUES, Field.group({base}.storage(), "
                               f"{base}.offset() + {rel}, {x.size}), CS);")  # fmt: skip
                return
            if plain and id(x) in self.lifted:
                out.append(self.move(E.Fig("SPACES" if self.lifted[id(x)] == "X" else "ZEROS"), E.Ref(x.name)))
                return
            out.append(self._init_one(x, base, it, replacing=replacing))

        def walk_occ(c: L.Item, k: int) -> None:
            # a table element: its own offset plus k strides, relative to the INITIALIZE target
            if replacing is not None and k == 0:
                # #4892 (register C17): GnuCOBOL sets a table's first occurrence and copies it over the others, so
                # an item REPLACING does not name would take the first occurrence's value -- IBM leaves it as it is
                unnamed = [x for x in c.walk() if not x.children and x.name != "FILLER" and not x.redefines
                           and _replacing_category(x) not in replacing]  # fmt: skip
                if unnamed:
                    if any(x.occurs > 1 for x in c.walk() if x is not c):
                        raise Untranslatable(
                            f"INITIALIZE REPLACING of the table {c.name}, which holds a nested table and items "
                            "REPLACING does not name (the oracle copies its first occurrence: register C17)"
                        )
                    # IBM leaves those items as they are; the oracle gives each the first occurrence's value. Where
                    # the occurrences already agree the two are the same, so the port checks that at run time and
                    # stops by name when they differ, never answering for a case the oracle would get wrong
                    for leaf in unnamed:
                        first = self.factory(leaf, f"{base}.storage()", f"{base}.offset() + {leaf.offset - it.offset}")
                        for j in range(1, c.occurs):
                            other = self.factory(
                                leaf, f"{base}.storage()", f"{base}.offset() + {leaf.offset - it.offset + j * c.size}"
                            )
                            msg = (f"INITIALIZE REPLACING of the table {c.name}: occurrence {j + 1} of {leaf.name} "
                                   "differs from the first, which the oracle would copy (register C17)")  # fmt: skip
                            out.append(f"if (!Cobol.sameBytes({first}, {other})) throw new Hole({jstr(msg)});")
            for leaf in c.walk():
                if leaf.children or leaf.name == "FILLER" or leaf.redefines:
                    continue
                out.append(self._init_one(leaf, base, it, extra=k * c.size, replacing=replacing))

        walk(it, False, "")
        out = [x for x in out if x]
        # proto `initcall` (#12841): mark a long record's statements, for init_calls to move into a method
        one_record = replacing is None and it.children and not ref.subscripts and ref.refmod is None
        if self.init_call and one_record and not _occurs_chain(it) and len(out) >= INIT_CALL_LINES:
            return [INIT_BEGIN + it.name, *out, INIT_END]
        return out

    def init_calls(self, lines: list[str]) -> list[str]:
        """Each marked INITIALIZE segment of a finished statement as a call of a private method holding it. Run after
        after_statement: the segment's `pack_` tokens are then field names, and the packs and unpacks it added stay
        around the call. Equal statements share one method."""
        out: list[str] = []
        rest = iter(lines)
        for ln in rest:
            if not ln.lstrip().startswith(INIT_BEGIN):
                out.append(ln)
                continue
            ind = ln[: len(ln) - len(ln.lstrip())]
            record = ln.lstrip()[len(INIT_BEGIN) :]
            body = []
            for x in rest:
                if x.lstrip() == INIT_END:
                    break
                body.append(x.removeprefix(ind))
            out.append(f"{ind}{self.init_method(record, tuple(body))}();")
        return out

    def init_method(self, record: str, body: tuple[str, ...]) -> str:
        words = camel(record)
        base = "initialize" + words[:1].upper() + words[1:]
        known = self.init_methods.get((base, body))
        if known is None:
            paras = {self.method(i) for i in range(len(self.p.proc.paragraphs))}
            name, k = base, 1
            while name in self.taken_names or name in METHODS_TAKEN or name in paras:
                k += 1
                name = f"{base}{k}"
            self.taken_names.add(name)
            known = self.init_methods[(base, body)] = name
        return known

    def init_method_lines(self) -> list[str]:
        out = []
        for (_base, body), name in self.init_methods.items():
            out += [f"    private void {name}() {{", *(f"        {x}" for x in body), "    }", ""]
        return out

    def _initialize_apart(self, it: L.Item, ref: E.Ref) -> bool:
        """Proto `carry` (#10900): whether INITIALIZE of the group `it` may set its typed items by assignment and only its
        other items' bytes. Each is its own item's value either way; what rules it out is a typed item whose bytes another
        view shares (a variant family, or a REDEFINES alias, whose uses are synced through the group), or a typed item of
        another layout over the group's bytes: its value would be stale, and the next pack would write it back."""
        inside = list(it.walk())
        if self._typed_over(it):
            return False
        return (
            bool(it.children)
            and not ref.subscripts
            and ref.refmod is None
            and any(id(x) in self.lifted for x in inside)
            and self._family_of(it) is None
            and not any(id(x) in self.alias_of for x in inside)
            and not {id(g) for g in self.alias_of.values()} & {id(x) for x in inside}
        )

    def _typed_over(self, it: L.Item) -> bool:
        """Whether a typed item INITIALIZE of `it` does not set lies over `it`'s bytes: under a REDEFINES inside it, in a
        layout beside it that redefines it (or that it redefines), or in an 01 level sharing its record's storage."""
        rec = it.record or it
        name = rec.name.upper()
        for r in self.records:
            if r is not rec and (r.redefines or "").upper() == name:
                return True
        if rec.redefines:
            return True
        own: set[int] = set()
        todo = [it]
        while todo:
            x = todo.pop()
            own.add(id(x))
            todo += [c for c in x.children if not c.redefines]
        lo, hi = it.offset, it.offset + it.size * it.occurs
        return any(
            id(x) in self.lifted and id(x) not in own and x.offset < hi and x.offset + x.size * x.occurs > lo
            for x in rec.walk()
        )

    def _init_one(self, x: L.Item, base: str, top: L.Item, extra: int = 0, replacing: dict | None = None) -> str:
        if replacing is not None and _replacing_category(x) not in replacing:
            return ""  # REPLACING names another category: the item is left as it is
        why = p_unmodelled(x)
        if why:
            raise Untranslatable(f"INITIALIZE {why}")
        rel = x.offset - top.offset + extra
        field = self.factory(x, f"{base}.storage()", f"{base}.offset() + {rel}")
        if replacing is not None:
            value = replacing[_replacing_category(x)]
            if isinstance(value, E.Fig):
                return f"Cobol.moveFigurative(Figurative.{self.fig(value.kind)}, {field}, CS);"
            if isinstance(value.value, str):
                return f"Cobol.move({jstr(value.value)}, {field}, CS);"
            if isinstance(value.value, Decimal):
                return f"Cobol.move({self.const(value.value)}, {field}, CS);"
            raise Untranslatable("INITIALIZE REPLACING BY a hexadecimal literal")
        fig = "ZEROS" if x.category in ("NUMERIC", "NUMERIC-EDITED", "FLOAT") else "SPACES"
        return f"Cobol.moveFigurative(Figurative.{_fig(fig)}, {field}, CS);"

    # ---- fields -------------------------------------------------------------------------------------------------
    def factory(self, it: L.Item, storage: str, offset: str) -> str:
        f = self._factory(it, storage, offset)
        # #4462: DECIMAL-POINT IS COMMA -- an edited PICTURE's `,` is its decimal point, and so is an alphanumeric
        # sender's `,` when the item receives one (the runtime's Field.decimalComma)
        return f"{f}.decimalComma()" if it.decimal_comma else f

    def _factory(self, it: L.Item, storage: str, offset: str) -> str:
        cat = it.category
        if cat in ("GROUP", "POINTER", "NATIONAL"):  # their bytes only (#4270: SET p TO q; #11114: resolve)
            return f"Field.group({storage}, {offset}, {it.size})"
        if cat in ("ALPHANUMERIC",):
            return f"Field.alphanumeric({storage}, {offset}, {it.size}, {_b(it.justified)})"
        if cat == "ALPHABETIC":
            return f"Field.alphabetic({storage}, {offset}, {it.size}, {_b(it.justified)})"
        if cat == "NUMERIC":
            if it.usage == "PACKED":
                return f"Field.packed({storage}, {offset}, {it.digits}, {it.scale}, {_b(it.signed)})"
            if it.usage in ("BINARY", "COMP-5"):
                return f"Field.binary({storage}, {offset}, {it.digits}, {it.scale}, {_b(it.signed)}, {_b(it.usage == 'COMP-5')})"
            return (f"Field.zoned({storage}, {offset}, {it.digits}, {it.scale}, {_b(it.signed)}, "
                    f"{_b(it.sign_leading)}, {_b(it.sign_separate)})")  # fmt: skip
        if cat == "FLOAT":  # #4271: IBM hexadecimal floating point, 4 (COMP-1) or 8 (COMP-2) bytes
            return f"Field.hfp({storage}, {offset}, {_b(it.usage == 'COMP-2')})"
        if cat == "NUMERIC-EDITED":
            return (
                f"Field.numericEdited({storage}, {offset}, {it.size}, {jstr(it.picture())}, {_b(it.blank_when_zero)})"
            )
        if cat == "ALPHANUMERIC-EDITED":
            return f"Field.alphanumericEdited({storage}, {offset}, {it.size}, {jstr(it.picture())})"
        raise Untranslatable(f"{it.name}: {cat}")

    # ---- statements ---------------------------------------------------------------------------------------------
    def paragraph(self, p: S.Paragraph, ind: str) -> list[str]:
        """A paragraph's statements; with NEXT SENTENCE in it, each sentence is a labelled block NEXT SENTENCE
        breaks out of (out of an inline PERFORM too, as COBOL's does)."""
        ends = [e for e in p.sentence_ends if e > 0] + [len(p.body)]
        if not any(s.kind == "NEXT-SENTENCE" for s in S.walk(p.body)):
            out, start = [], 0
            for end in ends:  # a period resets cobc's arithmetic state (cb_end_statement, #4287)
                self.leak = None
                out += self.block(p.body[start:end], ind)
                start = max(start, end)
            self.leak = None
            return out
        out, start = [], 0
        for k, end in enumerate(ends):
            if end <= start:
                continue
            self.sentence = f"sentence{k}"
            self.leak = None
            out += [f"{ind}{self.sentence}: {{", *self.block(p.body[start:end], ind + "    "), f"{ind}}}"]
            start = end
        self.sentence = None
        self.leak = None
        return out

    def block(self, stmts: list, ind: str) -> list[str]:
        out = []
        for s in stmts:
            out += self.statement(s, ind)
        return out

    def statement(self, s: S.Stmt, ind: str) -> list[str]:
        self.stats["statements"] += 1
        outer, self.touched = self.touched, {}
        outer_io, self.io_typed = self.io_typed, set()
        outer_digits, self.digit_targets = self.digit_targets, []
        outer_need, outer_rel = self.view_need, self.view_release
        self.view_need, self.view_release = {}, {}
        # #10815: the programmer's comments before this statement (and its `*>` comment), above its Java
        notes = [f"{ind}// {c}".rstrip() for c in self.comments.for_statement(s.line, s.text)] if self.comments else []
        try:
            code = self.after_statement(s, self._statement(s, ind), ind)
            if s.kind == "INITIALIZE":
                code = self.init_calls(code)
            self.stats["translated"] += 1
            return notes + code
        except Untranslatable as e:
            why = f"line {s.line}: {s.kind} {e}"
            self.stats["holes"].append(why)
            return [*notes, f"{ind}// {_comment(s.text)}", f"{ind}if (true) throw new Hole({jstr(why)});"]
        finally:
            self.touched, self.digit_targets = outer, outer_digits
            self.io_typed = outer_io
            self.view_need, self.view_release = outer_need, outer_rel

    def _statement(self, s: S.Stmt, ind: str) -> list[str]:
        k = s.kind
        c = f"{ind}// {_comment(s.text)}"
        if k == "HOLE":
            raise Untranslatable(s.data.get("why", "not parsed"))
        if k == "SETENTRY":
            return [c, *self.set_entry(s, ind)]
        if _holds_wide(s):  # #4272: never translated with the stand-in byte (source.narrowed)
            raise Untranslatable(WIDE_WHY)
        if k in ("SORT", "MERGE"):
            return [c, *self.sort(s, ind)]
        if k in ("RELEASE", "RETURN"):
            return [c, *self.release_return(s, ind)]
        if k == "MOVE":
            view = self.pointer_view_statement(s, ind)
            if view is not None:
                return [c, *view]
            self.screened = id(s) in self.screen_digits
            moved = [ind + self.move(s.data["from"], t) for t in s.data["to"]]
            self.screened = False
            return [c, *moved]
        if k == "IF":
            out = [c, f"{ind}if ({self.cond_top(s.data['cond'])}) {{", *self.block(s.body, ind + "    ")]
            if s.orelse:
                out += [f"{ind}}} else {{", *self.block(s.orelse, ind + "    ")]
            return [*out, f"{ind}}}"]
        if k == "EVALUATE":
            return [c, *self.evaluate(s, ind)]
        if k == "PERFORM":
            return [c, *self.perform(s, ind)]
        if k == "ALTER":
            return [c, *self.alter(s, ind)]
        if k == "GOTO":
            t = s.data["targets"]
            slot = self.alter_slots.get(self.cur)
            if slot is not None and s.data["depending"] is None:  # the altered GO TO reads its slot (#5560)
                if self.structured:  # #10904: a switch over every target the slot can hold
                    sw = [c, f"{ind}switch ({slot}) {{"]
                    for name in self.alter_targets[self.cur]:
                        sw.append(f"{ind}    case {self.para_index[name]}:")
                        sw.extend(self.goto_one(name, ind + "        "))
                    why = "GO TO with no operand reached before any ALTER"
                    return [*sw, f'{ind}    default: throw new Hole("{why}");', f"{ind}}}"]
                return [
                    c,
                    f'{ind}if ({slot} < 0) throw new Hole("GO TO with no operand reached before any ALTER");',
                    f"{ind}if (true) return GOTO | {slot};",
                ]
            if s.data["depending"] is None:
                if len(t) != 1 or t[0] not in self.para_index:
                    raise Untranslatable(f"GO TO {t}")
                return [c, *self.goto_one(t[0], ind)]
            sw = [c, f"{ind}switch ({self.int_expr(s.data['depending'])}) {{"]
            for i, name in enumerate(t, 1):
                if name not in self.para_index:
                    raise Untranslatable(f"GO TO {name}: undeclared paragraph")
                if self.structured:  # #10904: each case is the single-target jump (return / ending path / tail call)
                    sw.append(f"{ind}    case {i}:")
                    sw.extend(self.goto_one(name, ind + "        "))
                else:
                    sw.append(f"{ind}    case {i}: return GOTO | {self.para_index[name]};")
            return [*sw, f"{ind}    default: break;", f"{ind}}}"]
        if k == "ENTRY":  # #4462 (stmt._entry): the program's first statement is its entry, else not modelled
            if s.data.get("first"):
                return [c]
            raise Untranslatable(f"ENTRY {s.data['name']}: an alternate entry point is not modelled")
        if k in ("EXIT", "CONTINUE"):
            what = s.data.get("what") or []
            if k == "EXIT" and what[:1] == ["PROGRAM"]:
                return [c, f"{ind}if (true) throw new Goback();"]
            if k == "EXIT" and what[:1] == ["PARAGRAPH"]:
                return [c, f"{ind}if (true) return{'' if self.structured else ' ' + str(self.cur + 1)};"]
            return [c]
        if k == "NEXT-SENTENCE":
            if not getattr(self, "sentence", None):
                raise Untranslatable("NEXT SENTENCE outside a sentence")
            return [c, f"{ind}if (true) break {self.sentence};"]
        if k in ("GOBACK", "STOP"):
            return [c, f"{ind}if (true) throw new Goback();"]
        if k == "DISPLAY":
            if s.data["upon"] not in (None, "SYSOUT", "CONSOLE", "SYSERR"):
                raise Untranslatable(f"DISPLAY UPON {s.data['upon']}")
            with self.reading():  # #10822: a group named here is only read: its typed numbers need no unpack
                ops = [self.display_operand(o) for o in s.data["operands"]]
            fn = "displayNoAdvancing" if s.data["no_advancing"] else "display"
            return [c, f"{ind}Sysout.{fn}({', '.join(ops)});"]
        if k == "SEARCH":
            return [c, *self.search(s, ind)]
        if k == "EXHIBIT":  # #4462 (stmt._exhibit): EXHIBIT NAMED, one DISPLAY line of `name = value` / literal
            parts: list[str] = []
            for written, o in s.data["operands"]:
                if parts:
                    parts.append(jstr(" "))
                if isinstance(o, E.Ref) and not o.qualifiers and not o.subscripts and o.refmod is None:
                    with self.reading():
                        parts += [jstr(f"{written} = "), self.display_operand(o)]
                elif isinstance(o, E.Lit) and isinstance(o.value, str):
                    parts.append(self.display_operand(o))
                else:  # a qualified / subscripted name: IBM shows it as written, GnuCOBOL respells it ("A in R")
                    raise Untranslatable(f"EXHIBIT NAMED of {written}: only plain names and nonnumeric literals")
            return [c, f"{ind}Sysout.display({', '.join(parts)});"]
        if k == "COMPUTE":
            view = self.pointer_view_statement(s, ind)
            if view is not None:
                return [c, *view]
            mode = self.float_mode([s.data["expr"]], [t for t, _ in s.data["targets"]])
            if self.ieee_statement(s.data["expr"]):
                mode = "IEEE"
                self.ieee_targets(s.data["targets"])
            try:
                if mode is not None:
                    self.float_statement(s.data["targets"])
                self.p_scaled_expr(s.data["expr"], False)
                plan = self.plan_arith(s.data["expr"], [t for t, _ in s.data["targets"]])
                plan = {} if mode is not None else plan
                self.float_top = id(s.data["expr"]) if mode is not None else 0
                with self.floating(mode), self.osvs_plan(plan):
                    value = self.num(s.data["expr"])
                self.float_top = 0
                return [c, *self.store_all(s, s.data["targets"], value, ind, s.data["expr"])]
            finally:
                self.numval_store = False  # (set by float_mode for this statement's stores only)
        if k == "ARITH":
            d = s.data
            view = self.pointer_view_statement(s, ind)
            if view is not None:
                return [c, *view]
            receivers = [t for t, _ in d.get("targets") or []] + [t for t, _ in d.get("giving") or []]
            receivers += [d["remainder"]] if d.get("remainder") is not None else []
            mode = self.float_mode(d["operands"], receivers, d["op"] in ("*", "*="))
            try:
                if mode is not None:
                    self.float_statement(list(d.get("targets") or []) + list(d.get("giving") or []))
                    if d.get("remainder") is not None:
                        raise Untranslatable(f"DIVIDE REMAINDER in floating point ({FLOAT_BYTES})")
                    with self.floating(mode):
                        return [c, *self.arith_float(s, ind)]
                return [c, *self.arith(s, ind)]
            finally:
                self.numval_store = False
        if k == "SET-NULL":
            # #4270 (CBSA CREACC's SET COMM-PCB-POINTER TO NULL): a data pointer set to NULL holds no address --
            # binary zeros, as INITIALIZE leaves one (oracle_assumptions.md C9: GnuCOBOL's NULL is a zero
            # `void *`, IBM's NULL is X'00000000'; the pointer's width differs, its bytes are all zero on both)
            out = [c]
            for r in s.data["targets"]:
                it = self.resolve(r)
                if it.usage != "POINTER":
                    raise Untranslatable(f"SET {r.name} TO NULL: not a pointer")
                if len(_occurs_chain(it)) != len(r.subscripts):  # #5079: one element, never a table's first by default
                    raise Untranslatable(f"SET {r.name} TO NULL: a pointer table named without its subscripts")
                out.append(f"{ind}Cobol.moveFigurative(Figurative.LOW_VALUES, {self.field_expr(r)}, CS);")
            return out
        if k == "SET-POINTER":
            if s.data["target"] in self.write_only_pointers:
                return [c, f"{ind}// the pointer is never read (write_only_pointers): no effect any output can show"]
            if self.cics is None and not self.le_registers:
                raise Untranslatable("SET ADDRESS OF (pointers)")
            ptr = self.pointer_item(s.data["target"], s.data.get("target_ref"))
            target = s.data["target"]
            token = target in self.le_token_ptrs and self.le_token_ptrs[target] is None
            of, windowed = self.address_item(s.data.get("of_ref") or s.data["of"], le_token=token)
            if token or self.cics is None:  # #11114 (L8): a handle of the item's bytes, for a handler to SET ADDRESS OF
                self.uses_mvs = True
                return [c, f"{ind}DetMvs.addressOf({ptr}, {of});"]
            return [c, f"{ind}DetCics.{'setPointerToItem' if windowed else 'setPointerToRecord'}(task, {ptr}, {of});"]
        if k == "SET-ADDRESS":  # #4771 (X47): the record's storage becomes the pointer's / another record's
            if self.cics is None and not s.data["pointer"]:
                lines = self.batch_set_address(s.data["record"], s.data.get("of_ref") or s.data["of"])
                return [c, *(ind + x for x in lines)]
            rec = self.address_record(s.data["record"])
            if self.cics is None:  # #5856 (A2): the z/OS control block the pointer addresses (PSA / TCB / TIOT)
                self.uses_mvs = True
                # #11114: a pointer the caller handed in (an LE handler's token) aliases the record: initialState()
                # undoes it, as for CICS
                if self.resolve(E.Ref(s.data["pointer"])).section == "LINKAGE":
                    self.uses_set_address = True
                return [
                    c,
                    f"{ind}DetMvs.setAddress({rec}, {self.pointer_item(s.data['pointer'], s.data.get('pointer_ref'))}, CS);",
                ]
            self.uses_set_address = True
            if s.data["pointer"]:
                return [
                    c,
                    f"{ind}DetCics.setAddress(task, {rec}, {self.pointer_item(s.data['pointer'], s.data.get('pointer_ref'))});",
                ]
            of, windowed = self.address_item(s.data.get("of_ref") or s.data["of"])
            return [c, f"{ind}DetCics.{'setAddressOfItem' if windowed else 'setAddressOfRecord'}(task, {rec}, {of});"]
        if k == "INITIALIZE":
            out = [c]
            for r in s.data["refs"]:
                out += [ind + x for x in self.initialize(r, s.data.get("replacing"))]
            return out
        if k == "SET-TRUE":
            out = [c]
            for r in s.data["conds"]:
                cn = self.resolve_cond(r)
                if cn is None or not cn.values:
                    raise Untranslatable(f"SET {r.name} TO TRUE")
                v = cn.values[0]
                if v[0] == "range":
                    v = v[1]
                if cn.parent is not None and id(cn.parent) in self.lifted and not r.subscripts:
                    out.append(ind + self.move(self.value_node(v), E.Ref(cn.parent.name)))
                    continue
                f = self.cond_field(cn, r.subscripts)
                out.append(ind + self._move_value(v, f))
            return out
        if k == "SET-TO":
            return [c] + [ind + self.move(s.data["value"], t) for t in s.data["targets"]]
        if k == "SET-BY":
            out = [c]
            for t in s.data["targets"]:
                f = self.field_expr(t)
                op = "add" if s.data["up"] else "subtract"
                out.append(
                    f"{ind}Cobol.store({f}, Cobol.receiverNum({f}, CS).{op}({self.num(s.data['by'])}), false, CS);"
                )  # #4692
            return out
        if k == "CALL":
            return [c, *self.call(s, ind)]
        if k == "ACCEPT":
            frm = s.data["from"]
            if frm == "SYSIN":  # #5106: the batch input stream, one record per ACCEPT
                return [c, f"{ind}Accept.sysin({self.field_expr(s.data['target'])}, CS);"]
            # #4893: the run's clock (FUNCTION CURRENT-DATE's) as the unsigned integer item IBM names (Accept.from)
            if frm not in ("DATE", "DATE YYYYMMDD", "TIME", "DAY", "DAY YYYYDDD"):
                raise Untranslatable(f"ACCEPT FROM {frm}")
            src = f"Accept.from({self.current_date_expr()}, {jstr(frm)})"
            lt = self.lift(s.data["target"])
            if lt and lt[0] == "X":  # a typed receiver (#10822): the digits as the MOVE leaves them
                return [c, f"{ind}{lt[1]} = Cobol.moveText({src}, {lt[2].size}, CS);"]
            if lt:  # (an unsigned sender: no negative zero, so the number stored as the item stores it)
                return [c, ind + self.store_into(s.data["target"], f"Cobol.num({src}, CS)", False)]
            return [c, f"{ind}Cobol.move({src}, {self.field_expr(s.data['target'])}, CS);"]
        if k == "STRING":
            return [c, *self.string(s, ind)]
        if k == "JSONGEN":
            return [c, *self.json_generate(s, ind)]
        if k == "XMLGEN":
            return [c, *self.xml_generate(s, ind)]
        if k == "XMLPARSE":
            return [c, *self.xml_parse(s, ind)]
        if k == "JSONPARSE":
            return [c, *self.json_parse(s, ind)]
        if k == "UNSTRING":
            return [c, *self.unstring(s, ind)]
        if k == "INSPECT":
            return [c, *self.inspect(s, ind)]
        if k in ("OPEN", "CLOSE", "READ", "WRITE", "REWRITE", "START", "DELETE"):
            return [c, *self.io(s, ind)]
        if k == "EXEC":
            words = s.text.split()
            if len(words) > 1 and words[1].upper() == "SQL" and self.sql is not None:
                try:  # (the translator's own error class, by its instance: no import of det.sql here)
                    cmd = self.sql.command(s.text, s.line, ind)
                    if self.ports is not None:  # #10906 (proto `ports`)
                        cmd = self.ports.sql(s.text, cmd, self.sql.statement_lines, ind)
                    return [c, *cmd]
                except (self.sql.Error, E.ExprError, KeyError) as e:
                    raise Untranslatable(f"EXEC SQL: {e}") from e
            if len(words) > 1 and words[1].upper() == "DLI":  # #5278: SCHD / TERM under CICS (det/dli.py)
                try:
                    return [c, *dli.command(self, s.text, ind)]
                except (E.ExprError, KeyError) as e:
                    raise Untranslatable(f"EXEC DLI: {e}") from e
            if self.cics is None or len(words) < 2 or words[1].upper() != "CICS":
                raise Untranslatable("EXEC " + (words[1] if len(words) > 1 else ""))
            from gitgalaxy.tools.cobol_to_java.det.cics import CicsError

            try:
                cmd = self.cics.command(s.text, ind)
                return [c, *(self.ports.wrap(s.text, cmd, ind) if self.ports is not None else cmd)]
            except (CicsError, E.ExprError, KeyError) as e:
                raise Untranslatable(f"EXEC CICS: {e}") from e
        raise Untranslatable(f"{k} not translated")

    def _move_value(self, v, f: str) -> str:
        kind = v[0]
        if kind == "num":
            return f"Cobol.move({self.const(v[1])}, {f}, CS);"
        if kind == "lit":
            return f"Cobol.move({jstr(v[1])}, {f}, CS);"
        if kind == "fig":
            return f"Cobol.moveFigurative(Figurative.{self.fig(v[1])}, {f}, CS);"
        if kind == "hex":
            return f"Cobol.move({self.hex_text(v[1])}, {f}, CS);"
        raise Untranslatable(f"value {kind}")

    @_reads
    # ---- SEARCH / SEARCH ALL (#4462) --------------------------------------------------------------------------
    def search(self, s: S.Stmt, ind: str) -> list[str]:
        """SEARCH table [VARYING index] [AT END ...] WHEN c ... and SEARCH ALL table [AT END ...] WHEN keys ...: the
        table's first INDEXED BY index (or the VARYING one of its own) walks it (IBM Enterprise COBOL 6.4 Language Reference, SEARCH statement;
        GnuCOBOL's code, the harness's oracle, the same loops). The table's size is its OCCURS, or the DEPENDING ON
        item's value."""
        d = s.data
        if d.get("error") or d["table"] is None:
            raise Untranslatable(f"SEARCH: {d.get('error')}")
        table = self.resolve(d["table"])
        if not (table.occurs > 1 or table.depending):
            raise Untranslatable(f"SEARCH {table.name}: no OCCURS")
        if not table.indexed_by:
            raise Untranslatable(f"SEARCH {table.name}: no INDEXED BY")
        if not s.whens:
            raise Untranslatable("SEARCH with no WHEN")
        dep = table.depending
        size = self.int_expr(E.Parser(E.tokenize(dep)).ref()) if dep else str(table.occurs)
        idx = E.Ref(table.indexed_by[0])
        varying = d.get("varying")
        if varying is not None and varying.name in table.indexed_by:
            idx, varying = varying, None  # VARYING one of the table's own indexes: it walks the table
        elif varying is not None:  # IBM steps it with the index; GnuCOBOL (the oracle) sets it to the index's value
            raise Untranslatable(f"SEARCH VARYING {varying.name}: IBM and GnuCOBOL step it differently")
        fi = self.field_expr(idx)
        loop = self.tmpname("search")
        at_end = self.block(s.phrases.get("AT-END", []), ind + "        ")
        if d["all"]:
            return self.search_all(s, table, idx, fi, size, loop, at_end, ind)
        out = [f"{ind}{loop}: while (true) {{",
               f"{ind}    if ({self.int_expr(idx)} > {size}) {{", *at_end, f"{ind}        break {loop};",
               f"{ind}    }}"]  # fmt: skip
        for i, (cond, body) in enumerate(s.whens):
            out += [f"{ind}    {'} else ' if i else ''}if ({self.cond_top(cond)}) {{", *self.block(body, ind + "        "),
                    f"{ind}        break {loop};"]  # fmt: skip
        out.append(f"{ind}    }}")
        out.append(f"{ind}    Cobol.store({fi}, Cobol.num({fi}, CS).add(BigDecimal.ONE), false, CS);")
        return [*out, f"{ind}}}"]

    def search_all(self, s: S.Stmt, table: L.Item, idx: E.Ref, fi: str, size: str, loop: str, at_end: list[str],
                   ind: str) -> list[str]:  # fmt: skip
        """SEARCH ALL: a binary search of the occurrences 1..size. Its WHEN is `key = value` (or a key's
        condition-name) for the leading keys of the table's KEY phrase, each key subscripted by the index, joined by
        AND -- anything else is refused. Each step sets the index to (head + tail) / 2; the WHEN true runs its body;
        else the first key, in KEY order, not equal to its value moves head up (an ASCENDING key below its value, a
        DESCENDING one above) or tail down. head >= tail - 1: AT END. A table out of key order, or keys equal in
        several occurrences, leave IBM's result undefined; this is GnuCOBOL's walk."""
        cond, body = s.whens[0]
        keys = {name: asc for asc, name in table.keys}
        if not keys:
            raise Untranslatable(f"SEARCH ALL {table.name}: no ASCENDING / DESCENDING KEY")
        terms: list = []

        def conj(c):
            if isinstance(c, E.And):
                conj(c.left)
                conj(c.right)
            else:
                terms.append(c)

        conj(cond)
        named: dict[str, tuple[E.Ref, object]] = {}
        for t in terms:
            key = value = None
            if isinstance(t, E.Rel) and t.op == "=":
                for a, b in ((t.left, t.right), (t.right, t.left)):
                    if isinstance(a, E.Ref) and a.name in keys:
                        key, value = a, b
                        break
            elif isinstance(t, E.CondName) and t.abbrev is None:
                cn = self.resolve_cond(t.ref)
                if cn is not None and cn.parent is not None and cn.parent.name in keys and len(cn.values) == 1 \
                        and cn.values[0][0] != "range":  # fmt: skip
                    key, value = E.Ref(cn.parent.name, list(t.ref.qualifiers), list(t.ref.subscripts)), \
                        self.value_node(cn.values[0])  # fmt: skip
            if key is None or not key.subscripts or key.subscripts[-1] != idx or key.refmod is not None:
                raise Untranslatable(f"SEARCH ALL {table.name}: WHEN must be KEY = value AND ... (on {idx.name})")
            if key.name in named:
                raise Untranslatable(f"SEARCH ALL {table.name}: key {key.name} named twice")
            named[key.name] = (key, value)
        order = [name for _, name in table.keys]
        if set(named) != set(order[: len(named)]):
            raise Untranslatable(f"SEARCH ALL {table.name}: WHEN names keys {sorted(named)}, not the leading keys")
        head, tail, mid = self.tmpname("head"), self.tmpname("tail"), self.tmpname("mid")
        out = [f"{ind}int {head} = 0, {tail} = {size} + 1;",
               f"{ind}{loop}: while (true) {{",
               f"{ind}    if ({head} >= {tail} - 1) {{", *at_end, f"{ind}        break {loop};", f"{ind}    }}",
               f"{ind}    int {mid} = ({head} + {tail}) / 2;",
               f"{ind}    Cobol.store({fi}, BigDecimal.valueOf({mid}), false, CS);",
               f"{ind}    if ({self.cond(cond)}) {{", *self.block(body, ind + "        "),
               f"{ind}        break {loop};", f"{ind}    }}"]  # fmt: skip
        for i, name in enumerate(order[: len(named)]):
            key, value = named[name]
            low = self.rel("<" if keys[name] else ">", key, value)
            out += [f"{ind}    {'} else ' if i else ''}if (!({self.rel('=', key, value)})) {{",
                    f"{ind}        if ({low}) {head} = {mid}; else {tail} = {mid};"]  # fmt: skip
        # (every key equal and the WHEN false cannot be: the WHEN is those equalities)
        out += [f"{ind}    }} else {{", f"{ind}        break {loop};", f"{ind}    }}", f"{ind}}}"]
        return [f"{ind}{{", *[("    " + x) for x in out], f"{ind}}}"]

    def display_operand(self, o) -> str:
        lo = self.lift(o)
        if lo and lo[0] == "X":
            return lo[1]
        # proto `variants`: a number of a view displays the current view's bytes
        if lo and lo[0] in ("NUM", "BIN") and self._family_of(lo[2]) is not None:
            self.view_shown.add(id(lo[2]))
            return f"Cobol.displayText({lo[1]}Field(), CS)"
        if lo and lo[0] in ("NUM", "BIN") and not (lo[2].sign_separate or lo[2].sign_leading or lo[2].p_scaled):
            # #10822: a typed number displays as its PICTURE's zoned digits (the sign overpunched), from its value:
            # its bytes are never read, so the item stays typed
            it = lo[2]
            value = lo[1] if lo[0] == "NUM" else f"BigDecimal.valueOf({lo[1]})"
            return f"Cobol.displayNumber({value}, {it.digits}, {it.scale}, {str(bool(it.signed)).lower()}, CS)"
        if isinstance(o, E.Ref):
            it = self.resolve(o)
            if it.p_scaled and o.refmod is None:  # GnuCOBOL: PIC 99PP VALUE 1200 as `0012`; IBM: its digits
                raise Untranslatable(f"{o.name}, PIC {it.pic}: a P-scaled item's DISPLAY form (#4670)")
            if self.float_item(o) is not None:  # IBM: as external floating point -.9(8)E-99 / -.9(17)E-99
                return f"Cobol.displayText({self.value_field(o)}, CS)"
            return f"Cobol.displayText({self.field_expr(o)}, CS)"
        if isinstance(o, E.Lit):
            if isinstance(o.value, Decimal):
                return jstr(str(o.value))
            return self.text(o)
        if isinstance(o, E.Fig):
            ch = self.fig_char(o.kind)
            if ch is None:
                raise Untranslatable("DISPLAY ALL")
            return jstr(ch)
        if isinstance(o, E.Func):
            if self.is_numeric(o):  # #4557: no runtime formatter; GnuCOBOL shows each result in its own picture
                raise Untranslatable(f"DISPLAY of numeric FUNCTION {o.name}: its display picture is not modelled")
            return self.text(o)
        raise Untranslatable(f"DISPLAY of {type(o).__name__}")

    def float_statement(self, targets: list) -> None:
        """What a floating-point statement does not model: ROUNDED into a float (its precision is the rounding).
        HFP exponent overflow and underflow are refused by name in the runtime; a zero divisor is libcob's NaN (#4675)."""
        for t, rounded in targets:
            if rounded and self.float_item(t) is not None:
                raise Untranslatable(f"ROUNDED into {t.name}, a floating-point item ({FLOAT_BYTES})")

    def arith_float(self, s: S.Stmt, ind: str) -> list[str]:
        """ADD / SUBTRACT / MULTIPLY / DIVIDE in floating point (self.fmode): as arith, each operation HFP's."""
        d = s.data
        if d.get("giving") is not None or len(d["operands"]) > 1:
            self.leak = None  # cobc's build_decimal_assign (#4287)
        op, ops = d["op"], d["operands"]
        lng = _b(self.fmode == "LONG")
        if d.get("giving") is not None:
            if op in ("+", "-"):
                val = self.fnum(ops[0])
                for o in ops[1:]:
                    val = f"Hfp.{'add' if op == '+' else 'subtract'}({val}, {self.fnum(o)}, {lng})"
            else:
                fn = "multiply" if op == "*" else "divide"
                val = f"Hfp.{fn}({self.fnum(ops[0])}, {self.fnum(ops[1])}, {lng})"
            nanx = E.Bin("/", ops[0], ops[1]) if op == "/" else None  # a zero divisor: libcob's NaN (#4675)
            return self.store_all(s, d["giving"], val, ind, nanx)
        total = self.fnum(ops[0]) if ops else "BigDecimal.ZERO"
        for o in ops[1:]:
            total = f"Hfp.add({total}, {self.fnum(o)}, {lng})"
        tsum = self.tmpname("t")
        out = [f"{ind}BigDecimal {tsum} = {total};"]
        checked = "SIZE-ERROR" in s.phrases or "NOT-SIZE-ERROR" in s.phrases
        err = self.tmpname("sizeError")
        if checked:
            out.append(f"{ind}boolean {err} = false;")
        for tgt, rounded in d["targets"]:
            if not isinstance(tgt, E.Ref):
                raise Untranslatable("arithmetic target is not a data item")
            cur = self.fnum(tgt)
            val = {"+=": f"Hfp.add({cur}, {tsum}, {lng})", "-=": f"Hfp.subtract({cur}, {tsum}, {lng})",
                   "*=": f"Hfp.multiply({tsum}, {cur}, {lng})", "/=": f"Hfp.divide({cur}, {tsum}, {lng})"}[op]  # fmt: skip
            if checked:
                out.append(f"{ind}{err} |= Cobol.storeChecked({self.value_field(tgt)}, {val}, {_b(rounded)}, CS);")
            elif op == "/=":  # a zero divisor: libcob's NaN, the target unchanged (#4675)
                qv = self.tmpname("q")
                out += [
                    f"{ind}BigDecimal {qv} = {val};",
                    f"{ind}if (!Cobol.isNan({qv})) {self.store_into(tgt, qv, rounded)}",
                ]
            else:
                out.append(ind + self.store_into(tgt, val, rounded))
        if checked:
            if "SIZE-ERROR" in s.phrases:
                out += [f"{ind}if ({err}) {{", *self.phrase_block(s.phrases["SIZE-ERROR"], ind + "    "), f"{ind}}}"]
            if "NOT-SIZE-ERROR" in s.phrases:
                out += [
                    f"{ind}if (!{err}) {{",
                    *self.phrase_block(s.phrases["NOT-SIZE-ERROR"], ind + "    "),
                    f"{ind}}}",
                ]
        return out

    def store_all(self, s: S.Stmt, targets: list, value: str, ind: str, expr=None, after=None) -> list[str]:
        """The value of a decimal expression `expr` (None: a floating-point value) stored in each target, then
        `after(v)`'s lines, then the SIZE ERROR phrases. libcob's NaN (a zero divisor, #4655) changes no target: a
        lifted one is guarded; one with a division or an exponent also raises the statement's size error, which a
        statement with ON SIZE ERROR clears first and reads after (the receivers may still change: an aligned NaN
        is 0, 0 ** 0 is 1)."""
        out = []
        checked = "SIZE-ERROR" in s.phrases or "NOT-SIZE-ERROR" in s.phrases
        if not checked:
            v = self.tmpname("v")
            out.append(f"{ind}BigDecimal {v} = {value};")
            nan = expr is not None and _may_nan(expr)
            for t, rounded in targets:
                guard = f"if (!Cobol.isNan({v})) " if nan and self.lift(t) else ""
                out.append(ind + guard + self.store_into(t, v, rounded))
            return out + (after(v) if after else [])
        v, err = self.tmpname("v"), self.tmpname("sizeError")
        sized = expr is not None and _raises_size(expr)
        if sized:
            out.append(f"{ind}Cobol.sizeClear();")
        out.append(f"{ind}BigDecimal {v} = {value};")
        out.append(f"{ind}boolean {err} = {'Cobol.sizeRaised()' if sized else 'false'};")
        for t, rounded in targets:
            sv = self.checked_store(t, v, rounded)
            out.append(f"{ind}{err} |= Cobol.storeChecked({self.value_field(t)}, {sv}, {_b(rounded)}, CS);")
        out += after(v) if after else []
        if "SIZE-ERROR" in s.phrases:
            out += [f"{ind}if ({err}) {{", *self.phrase_block(s.phrases["SIZE-ERROR"], ind + "    "), f"{ind}}}"]
        if "NOT-SIZE-ERROR" in s.phrases:
            out += [f"{ind}if (!{err}) {{", *self.phrase_block(s.phrases["NOT-SIZE-ERROR"], ind + "    "), f"{ind}}}"]
        return out

    def phrase_block(self, body: list, ind: str) -> list[str]:
        """A SIZE ERROR phrase's statements: their own arithmetic mode, never the statement's (#4675)."""
        with self.floating(None):
            return self.block(body, ind)

    def checked_store(self, t: E.Ref, value: str, rounded: bool) -> str:
        """`value`, wrapped in Hfp.fixedStore when it is a NUMVAL-only floating-point result stored in a fixed-point
        receiver (#4741): what IBM leaves undefined there is refused at run time."""
        if not self.numval_store:
            return value
        it = self.resolve(t)
        if it.category not in ("NUMERIC", "NUMERIC-EDITED"):
            return value
        return f"Hfp.fixedStore({value}, {it.scale}, {_b(rounded)})"

    def store_into(self, t: E.Ref, value: str, rounded: bool) -> str:
        """An arithmetic result (no ON SIZE ERROR) stored in a target: a lifted binary item through Cobol.binary."""
        value = self.checked_store(t, value, rounded)
        lt = self.lift(t)
        if lt and lt[0] == "BIN":
            it = lt[2]
            comp5 = ", true" if it.usage == "COMP-5" else ""  # no TRUNC truncates a COMP-5 item (#4684)
            return f"{lt[1]} = Cobol.binary({value}, {it.digits}, {_b(it.signed)}, {_b(rounded)}{comp5}, CS);"
        if lt and lt[0] == "NUM":
            it = lt[2]
            fn = "packed" if it.usage == "PACKED" else "zoned"
            return f"{lt[1]} = Cobol.{fn}({value}, {it.digits}, {it.scale}, {_b(it.signed)}, {_b(rounded)}, CS);"
        return f"Cobol.store({self.value_field(t)}, {value}, {_b(rounded)}, CS);"

    def int_operand(self, s: S.Stmt) -> bool:
        """`ADD x TO y` / `SUBTRACT x FROM y` that cobc compiles to cob_add_int (typeck.c cb_build_add: the sender
        fits an int, no ROUNDED, no SIZE ERROR): the sender is read by cob_get_int (a COMP / BINARY target takes the
        decimal path under TRUNC(STD): Cobol.intOperand decides at run time). Only a zoned sender holding a
        non-digit reads differently (register C11, #4662)."""
        d = s.data
        ops = d["operands"]
        if d.get("giving") is not None or d["op"] not in ("+=", "-=") or len(ops) != 1:
            return False
        if "SIZE-ERROR" in s.phrases or "NOT-SIZE-ERROR" in s.phrases or not isinstance(ops[0], E.Ref):
            return False
        if self.lift(ops[0]) is not None or any(rounded or not isinstance(t, E.Ref) for t, rounded in d["targets"]):
            return False
        src = self.resolve(ops[0])
        if src.category != "NUMERIC" or src.usage != "DISPLAY" or src.scale > 0 or src.digits > 9:
            return False
        return all(
            self.lift(t) is None and self.resolve(t).usage in ("DISPLAY", "PACKED", "BINARY", "COMP-5")
            for t, _ in d["targets"]
        )

    def arith(self, s: S.Stmt, ind: str) -> list[str]:
        d = s.data
        op = d["op"]
        ops = d["operands"]
        if d.get("giving") is not None:
            # cobc: one expression, as COMPUTE (cb_build_binary_list): ((A + B) + C), ((C - A) - B), A * B, A / B
            expr = ops[0]
            for o in ops[1:] if op in ("+", "-") else ops[1:2]:
                expr = E.Bin(op, expr, o)
            plan = {} if d.get("remainder") is not None else self.plan_arith(expr, [t for t, _ in d["giving"]])
            with self.osvs_plan(plan):
                val = self.num(expr)
            after = None
            if d.get("remainder") is not None:
                # cob_div_remainder: from the quotient truncated to the first receiver's places (not its PICTURE's
                # high-order digits); a zero divisor leaves the remainder unchanged (#4655)
                q = self.resolve(d["giving"][0][0])

                def after(v, q=q):
                    rem = f"Cobol.remainder({self.num(ops[0])}, {v}, {self.num(ops[1])}, {q.scale})"
                    if not self.lift(d["remainder"]):
                        return [ind + self.store_into(d["remainder"], rem, False)]
                    r = self.tmpname("r")  # a typed receiver (#10822): no store of libcob's NaN
                    return [f"{ind}BigDecimal {r} = {rem};",
                            f"{ind}if (!Cobol.isNan({r})) {self.store_into(d['remainder'], r, False)}"]  # fmt: skip

            return self.store_all(s, d["giving"], val, ind, expr, after)
        if len(ops) > 1:
            # cobc: the operands' sum is one expression, aligned when the first receiver is loaded (#4287)
            expr = ops[0]
            for o in ops[1:]:
                expr = E.Bin("+", expr, o)
            with self.osvs_plan(self.plan_arith(expr, [t for t, _ in d["targets"]], operands_first=True)):
                total = self.num(expr)
        else:
            total = self.num(ops[0]) if ops else "BigDecimal.ZERO"
        if self.int_operand(s):  # #4662: cobc's cob_add_int(y, cob_get_int(x)) reads a non-digit x differently
            binary = any(self.resolve(t).usage == "BINARY" for t, _ in s.data["targets"])
            total = f"Cobol.intOperand({self.field_expr(ops[0])}, CS, {_b(binary)})"
        out = []
        tsum = self.tmpname("t")
        out.append(f"{ind}BigDecimal {tsum} = {total};")
        checked = "SIZE-ERROR" in s.phrases or "NOT-SIZE-ERROR" in s.phrases
        err = self.tmpname("sizeError")
        if checked:
            out.append(f"{ind}boolean {err} = false;")
        for tgt, rounded in d["targets"]:
            if not isinstance(tgt, E.Ref):
                raise Untranslatable("arithmetic target is not a data item")
            lt = self.lift(tgt)
            if not checked and self.native_add(s, op, ops, tgt, rounded):
                # where cobc compiles native integer ADD / SUBTRACT (#4684, C4): IBM's absolute value, the marked store
                it = self.resolve(tgt)
                sign = "add" if op == "+=" else "subtract"
                if lt and lt[0] == "BIN":
                    val = f"BigDecimal.valueOf({lt[1]}).{sign}({tsum})"
                    out.append(f"{ind}{lt[1]} = Cobol.binaryNative({val}, {it.digits}, false, "
                               f"{_b(it.usage == 'COMP-5')}, CS);")  # fmt: skip
                else:
                    f = self.field_expr(tgt)
                    out.append(f"{ind}Cobol.storeNative({f}, Cobol.num({f}, CS).{sign}({tsum}), CS);")
                continue
            if lt and lt[0] in ("BIN", "NUM") and not checked:  # a lifted target: its value, the store as above
                cur = f"BigDecimal.valueOf({lt[1]})" if lt[0] == "BIN" else lt[1]
                if op == "/=":  # a zero divisor: libcob's NaN, the target unchanged (#4655)
                    qv = self.tmpname("q")
                    out.append(f"{ind}BigDecimal {qv} = Cobol.divide({cur}, {tsum});")
                    out.append(f"{ind}if (!Cobol.isNan({qv})) {self.store_into(tgt, qv, rounded)}")
                    continue
                val = {"+=": self.wide_op("add", cur, tsum), "-=": self.wide_op("subtract", cur, tsum),
                       "*=": self.wide_op("multiply", tsum, cur)}[op]  # fmt: skip
                out.append(ind + self.store_into(tgt, val, rounded))
                continue
            f = self.field_expr(tgt)
            cur = f"Cobol.receiverNum({f}, CS)"  # #4692: a receiver holding a non-digit is refused (register C11)
            val = {"+=": self.wide_op("add", cur, tsum), "-=": self.wide_op("subtract", cur, tsum),
                   "*=": self.wide_op("multiply", tsum, cur), "/=": f"Cobol.divide({cur}, {tsum})"}[op]  # fmt: skip
            if checked:
                out.append(f"{ind}{err} |= Cobol.storeChecked({f}, {val}, {_b(rounded)}, CS);")
            else:
                out.append(f"{ind}Cobol.store({f}, {val}, {_b(rounded)}, CS);")
        if checked:
            if "SIZE-ERROR" in s.phrases:
                out += [f"{ind}if ({err}) {{", *self.phrase_block(s.phrases["SIZE-ERROR"], ind + "    "), f"{ind}}}"]
            if "NOT-SIZE-ERROR" in s.phrases:
                out += [
                    f"{ind}if (!{err}) {{",
                    *self.phrase_block(s.phrases["NOT-SIZE-ERROR"], ind + "    "),
                    f"{ind}}}",
                ]
        return out

    def native_add(self, s: S.Stmt, op: str, ops: list, tgt: E.Ref, rounded: bool) -> bool:
        """Whether cobc 3.1.2 compiles this ADD / SUBTRACT ... TO / FROM target to native integer arithmetic
        (cb_build_add / cb_build_sub -> cb_build_optim_add / _sub, #4684): no ROUNDED and no store option -- no ON
        SIZE ERROR (for COMP-5 a NOT ON SIZE ERROR alone keeps it native: build_store_option checks only the ON
        phrase), no NOT ON SIZE ERROR for COMP / COMP-4 / BINARY (TRUNC(STD) adds one at run time) --, an unsigned
        binary target of no decimal places, and one operand that fits a C int (cb_fits_int; cobc folds a list of
        literals into one). There cobc's result below zero wraps modulo 2 ** bits where IBM, the reference, stores the
        absolute value: oracle_assumptions C4, a declared oracle-vs-IBM difference. The det port stores IBM's value
        (Cobol.storeNative / binaryNative mark the statement; a phrase-checked one keeps IBM's size check)."""
        if op not in ("+=", "-=") or rounded or "SIZE-ERROR" in s.phrases or tgt.refmod is not None:
            return False
        try:
            it = self.resolve(tgt)
        except Untranslatable:
            return False
        if it.category != "NUMERIC" or it.usage not in ("BINARY", "COMP-5") or it.signed or it.scale != 0:
            return False
        if "NOT-SIZE-ERROR" in s.phrases and it.usage != "COMP-5":
            return False
        if ops and all(isinstance(o, E.Lit) and isinstance(o.value, Decimal) for o in ops):
            return _fits_int_literal(sum((o.value for o in ops), Decimal(0)))
        return len(ops) == 1 and self.fits_int(ops[0])

    def fits_int(self, e) -> bool:
        """cobc's cb_fits_int: an integer literal within a C int, or an item of no decimal places whose values a C int
        holds by its layout (binary of at most 4 bytes, zoned of at most 9 bytes, packed of at most 9 digits)."""
        if isinstance(e, E.Lit):
            return isinstance(e.value, Decimal) and _fits_int_literal(e.value)
        if not isinstance(e, E.Ref) or e.refmod is not None:
            return False
        try:
            it = self.resolve(e)
        except Untranslatable:
            return False
        if it.children:
            return False
        if it.usage == "INDEX":
            return True
        if it.category != "NUMERIC" or it.scale > 0:
            return False
        if it.usage in ("BINARY", "COMP-5"):
            return it.size <= 4
        if it.usage == "DISPLAY":
            return it.size < 10
        if it.usage == "PACKED":
            return it.digits < 10
        return False

    def evaluate(self, s: S.Stmt, ind: str) -> list[str]:
        # ARITHMETIC-OSVS (#4287): cobc builds each WHEN's condition in turn at END-EVALUATE, the state carried over
        groups = []
        for conds, _ in s.whens:
            g: list = []
            for objs in conds or []:
                for subj, obj in zip(s.data["subjects"], objs, strict=False):
                    self.when_relations(subj, obj, g)
            groups.append(g)
        plans = self.plan_relations(groups, evaluate=True)
        leak_out = self.leak
        with self.relations_planned(plans):
            out = self.evaluate_planned(s, ind)
        if self.leak is not None and any(plans):
            # cobc builds the WHEN conditions after the last WHEN's statements, from the state they leave
            raise Untranslatable("ARITHMETIC-OSVS: an EVALUATE whose last WHEN leaves cobc's arithmetic state to its "
                                 "conditions (#4287)")  # fmt: skip
        self.leak = leak_out
        return out

    def when_relations(self, subject, obj, out: list) -> None:
        """The relations of one WHEN test in the order when_test generates them (cobc's evaluate_test)."""
        kind = obj[0]
        if kind in ("ANY", "UNPARSED") or (isinstance(subject, tuple) and subject[0] == "UNPARSED"):
            return
        if subject in ("TRUE", "FALSE"):
            if kind == "COND":
                self.cond_relations(obj[1], out)
            return
        if kind == "VALUE":
            out.append(self._relation(subject, obj[1], True))
        elif kind == "RANGE":  # cobc: low <= subject AND subject <= high
            out += [self._relation(obj[1], subject), self._relation(subject, obj[2])]

    def evaluate_planned(self, s: S.Stmt, ind: str) -> list[str]:
        subjects = s.data["subjects"]
        out = []
        first = True
        for conds, body in s.whens:
            if conds is None:
                test = "true"
            else:
                alts = []
                for objs in conds:
                    if len(objs) != len(subjects):
                        raise Untranslatable("WHEN with a different number of ALSO objects")
                    alts.append(
                        " && ".join(self.when_test(subj, obj) for subj, obj in zip(subjects, objs, strict=True))
                    )
                test = " || ".join(f"({a})" for a in alts)
            kw = "if" if first else "} else if"
            if conds is not None:  # cb_end_cond after the WHEN's objects: its statements start clean
                self.leak = None
            out += [f"{ind}{kw} ({test}) {{", *self.block(body, ind + "    ")]
            first = False
        if not first:
            out.append(f"{ind}}}")
        return out

    def when_test(self, subject, obj) -> str:
        kind = obj[0]
        if kind == "ANY":
            return "true"
        if kind == "UNPARSED":
            raise Untranslatable(f"WHEN {obj[1]}")
        if isinstance(subject, tuple) and subject[0] == "UNPARSED":
            raise Untranslatable(f"EVALUATE {subject[1]}")
        if subject in ("TRUE", "FALSE"):
            if kind == "COND":
                t = self.cond(obj[1])
            elif kind == "VALUE" and isinstance(obj[1], E.Ref):
                cn = self.resolve_cond(obj[1])
                if cn is None:
                    raise Untranslatable(f"WHEN {obj[1].name}: not a condition")
                t = self.cond_test(cn, obj[1].subscripts)
            elif kind in ("TRUE", "FALSE"):
                t = "true" if kind == "TRUE" else "false"
            else:
                raise Untranslatable("WHEN object for EVALUATE TRUE")
            t = f"!({t})" if (obj[-1] is True and kind in ("COND", "VALUE")) else t
            return t if subject == "TRUE" else f"!({t})"
        if kind == "VALUE":
            with self.relation():
                t = self.rel("=", subject, obj[1])
            return f"!({t})" if obj[3] else t
        if kind == "RANGE":
            with self.relation():
                lo = self.rel(">=", subject, obj[1])
            with self.relation():
                hi = self.rel("<=", subject, obj[2])
            t = f"({lo} && {hi})"
            return f"!{t}" if obj[3] else t
        if kind == "COND":
            raise Untranslatable("a condition as WHEN object of a value subject")
        raise Untranslatable(f"WHEN {kind}")

    def perform(self, s: S.Stmt, ind: str) -> list[str]:
        d = s.data
        # cobc builds an UNTIL condition before the inline statements (#4287): it sees the state before them, and
        # they start from the clean one it leaves
        leak_before = self.leak
        if d["until"] is not None or d["varying"] is not None:
            self.leak = None
        if d["inline"] or d["target"] is None:
            body = self.block(s.body, ind + "    ")
        else:
            t = d["target"]
            if t not in self.para_index:
                raise Untranslatable(f"PERFORM {t}: undeclared paragraph")
            thru = d["thru"] or t
            if thru not in self.para_index:
                raise Untranslatable(f"PERFORM THRU {thru}: undeclared paragraph")
            if self.p.proc.paragraphs[self.para_index[t]].section == t and d["thru"] is None:
                # PERFORM section: its paragraphs
                sec = [i for i, p in enumerate(self.p.proc.paragraphs) if p.section == t]
                body = self.perform_call(sec[0], sec[-1], ind + "    ")
            else:
                body = self.perform_call(self.para_index[t], self.para_index[thru], ind + "    ")
        if d["times"] is not None:
            i = self.tmpname("i")
            return [
                f"{ind}for (int {i} = 0, n_{i} = {self.int_expr(d['times'])}; {i} < n_{i}; {i}++) {{",
                *body,
                f"{ind}}}",
            ]
        leak_after = self.leak
        if d["until"] is not None:
            self.leak = leak_before
            cond = self.cond_top(d["until"])
            self.leak = leak_after
            if d["test_after"]:
                return [f"{ind}do {{", *body, f"{ind}}} while (!({cond}));"]
            return [f"{ind}while (!({cond})) {{", *body, f"{ind}}}"]
        if d["varying"] is not None:
            var, frm, by, until = d["varying"]
            if self.lift(var) is not None:  # #10822: a typed variable is read and stored typed, never through its bytes
                init = (
                    self.move(frm, var)
                    if not isinstance(frm, (E.Bin, E.Neg))
                    else self.store_into(var, self.num(frm), False)
                )
                step = self.store_into(var, f"{self.num(var)}.add({self.num(by)})", False)  # read before stored
            else:
                f = self.field_expr(var)
                init = (
                    self.move(frm, var)
                    if not isinstance(frm, (E.Bin, E.Neg))
                    else f"Cobol.store({f}, {self.num(frm)}, false, CS);"
                )
                step = f"Cobol.store({f}, Cobol.receiverNum({f}, CS).add({self.num(by)}), false, CS);"  # #4692: read before stored
            self.leak = leak_before
            until_code = self.cond_top(until)
            self.leak = leak_after
            if d["test_after"]:  # the body runs, then the condition; the step only when it is still false
                return [f"{ind}{init}", f"{ind}while (true) {{", *body, f"{ind}    if ({until_code}) break;",
                        f"{ind}    {step}", f"{ind}}}"]  # fmt: skip
            return [f"{ind}{init}", f"{ind}while (!({until_code})) {{", *body, f"{ind}    {step}", f"{ind}}}"]
        self.leak = leak_after
        if d["inline"]:
            return [f"{ind}{{", *body, f"{ind}}}"]
        return [x[4:] if x.startswith(ind + "    ") else x for x in body]

    def codec_for(self, cls: str) -> str:
        """The in_ / out_ / fill_ codec of contract DTO `cls` (det.cics.Cics.codec), made on first use."""
        if self.dto_codecs is None and self.dto_codecs_factory is not None:
            self.dto_codecs = self.dto_codecs_factory()
        if self.dto_codecs is None:
            raise Untranslatable(f"no generated project to carry {cls} across a CALL")
        try:
            return self.dto_codecs.codec(cls)
        except Exception as e:  # det.cics.CicsError: a DTO property the port cannot convert
            raise Untranslatable(f"{cls}: {e}") from e

    def dynamic_call(self, s: S.Stmt, ind: str) -> list[str]:
        """#4736: CALL identifier over the programs the identifier can hold (det.dyncall): the one CALL when it can
        hold one name, else a switch on its content with those cases, any other content ending the run by name."""
        from gitgalaxy.tools.cobol_to_java.det import dyncall

        for ph in ("EXCEPTION", "NOT-EXCEPTION", "OVERFLOW", "NOT-OVERFLOW"):
            if ph in s.phrases:
                raise Untranslatable(f"{s.data['dynamic'].name}: ON EXCEPTION / OVERFLOW phrases are not modelled")
        names = dyncall.targets(self, s)

        def one(name: str, at: str) -> list[str]:
            return self.call(replace(s, data={**s.data, "program": name, "dynamic": None}), at)

        if len(names) == 1:
            return one(names[0], ind)
        f = self.field_expr(s.data["dynamic"])
        out = [f'{ind}switch (Cobol.text({f}, CS).replaceAll(" +$", "")) {{']
        for n in names:
            out += [f"{ind}    case {jstr(n)}: {{", *one(n, ind + "        "), f"{ind}        break;", f"{ind}    }}"]
        why = f"CALL {s.data['dynamic'].name}: the program name is none of {', '.join(names)}"
        out += [f"{ind}    default: throw new Hole({jstr(why)});", f"{ind}}}"]
        return out

    def call(self, s: S.Stmt, ind: str) -> list[str]:
        if s.data.get("dynamic") is not None:
            return self.dynamic_call(s, ind)
        prog = s.data["program"]
        args = s.data["args"]
        if prog == "CEE3ABD":
            code = args[0][1] if args else None
            if code is None:
                return [f'{ind}if (true) throw CobolAbend.user(0, "CEE3ABD");']
            return [f'{ind}if (true) throw CobolAbend.user({self.int_expr(code)}, "CEE3ABD");']
        if prog in BLL_CALLS:  # #5119 (X56): det/bll.py's lowering of an address held in data / a paragraph reload
            if (
                self.cics is None
                or len(args) != 2
                or any(m != "REFERENCE" or not isinstance(a, E.Ref) for m, a in args)
            ):
                raise Untranslatable(f"CALL {prog}: the BLL lowering's two items expected")
            a, b = (x for _, x in args)
            if prog == "GGCBLLP":
                return [f"{ind}DetCics.bllToData(task, {self.pointer_item(a.name)}, {self.field_expr(b)});"]
            if prog == "GGCBLLG":
                return [f"{ind}DetCics.bllFromData(task, {self.field_expr(a)}, {self.pointer_item(b.name)});"]
            return [f"{ind}DetCics.bllReload(task, {self.address_record(a.name)}, {self.pointer_item(b.name)});"]
        callee = self.callees.get(prog)
        if callee is not None:
            sib = prog in self.callee_returns  # #5106: a sibling of this source (BY CONTENT hands it a copy)
            by_reference = ("REFERENCE", "CONTENT") if sib else ("REFERENCE",)
            takes = self.callee_modes.get(prog, [])  # #11114: a BY VALUE parameter is passed BY VALUE, no other is
            for k, (m, a) in enumerate(args):
                modes = ("VALUE",) if takes[k : k + 1] == ["VALUE"] else by_reference
                if m not in modes or not (isinstance(a, E.Ref) or (a is None and sib)):
                    raise Untranslatable(f"CALL {prog}: items BY REFERENCE expected")
            ret = s.data.get("returning")
            if prog in self.callee_returns and (ret is not None) != self.callee_returns[prog]:
                raise Untranslatable(f"CALL {prog}: RETURNING does not match the sibling program's")
            refs, out, back = [], [], []
            types = self.callee_types.get(prog, [])
            pointers = self.callee_pointers.get(prog, []) if self.cics is None else []
            copies, passed, unchanged = [], [], []  # #11114: the checks a CALL carrying pointers takes
            unpacks: dict[str, None] = {}
            for k, (mode, a) in enumerate(args):
                v = self.tmpname("arg")
                refs.append(v)
                typ = types[k] if k < len(types) else "CobolRef<String>"
                if a is None:  # OMITTED: no storage behind the parameter (the sibling never names it, program._fits)
                    out.append(f"{ind}{typ} {v} = null;")
                    continue
                if typ == "CobolRef<String>":  # a typed text item stays typed: packed in, read back after the copy-back
                    f = self.receiver(a, unpacks)
                    out.append(f"{ind}CobolRef<String> {v} = CobolRef.of(Cobol.text({f}, CS));")
                    back.append(f"{ind}Cobol.move({v}.get(), {f}, CS);")
                    continue
                f = self.field_expr(a)
                if typ == "CobolRef<byte[]>":  # #5106: a sibling's item: its bytes in and, BY REFERENCE, out again
                    if a.subscripts:  # #11114: the element the CALL names, found once, before the sibling runs
                        element = self.tmpname("element")
                        out.append(f"{ind}Field {element} = {f};")
                        f = element
                    length = f"{f}.length()"
                    size = self.callee_sizes[prog][k]
                    if a.name in self.anchor_records and self.resolve(a).size < size:
                        # #11114 (L8): a re-addressed anchor: the sibling's length from its address, never padded
                        length = str(size)
                        out.append(
                            f"{ind}if ({f}.storage().bytes.length - {f}.offset() < {size}) {{ throw new "
                            f'UnsupportedOperationException("CALL {prog}: fewer than {size} bytes of storage behind '
                            f'{a.name}: not modelled"); }}'
                        )
                    out.append(
                        f"{ind}CobolRef<byte[]> {v} = CobolRef.of(java.util.Arrays.copyOfRange({f}.storage().bytes, "
                        f"{f}.offset(), {f}.offset() + {length}));"
                    )
                    if any(pointers):
                        if pointers[k]:
                            copies.append((v, pointers[k]))
                        if mode == "REFERENCE":
                            passed.append((f, length))
                            out.append(f"{ind}byte[] {v}Was = {v}.get().clone();")
                            unchanged.append(
                                f"{ind}if (!java.util.Arrays.equals({v}Was, java.util.Arrays.copyOfRange("
                                f"{f}.storage().bytes, {f}.offset(), {f}.offset() + {length}))) {{ throw new "
                                f'UnsupportedOperationException("CALL {prog}: {a.name} changed under the CALL, '
                                f'through a POINTER: not modelled"); }}'
                            )
                    if mode == "REFERENCE":  # BY CONTENT: the sibling changes its copy, never the caller's item
                        back.append(
                            f"{ind}System.arraycopy({v}.get(), 0, {f}.storage().bytes, {f}.offset(), "
                            f"Math.min({v}.get().length, {length}));"
                        )
                    continue
                # a group USING item the callee takes as its contract DTO: built from the item's bytes, and the
                # object the callee filled written back (BY REFERENCE) -- the codec a LINKed COMMAREA crosses with
                cls = self.codec_for(typ)
                out.append(f"{ind}{typ} {v} = out_{cls}({f}.storage(), {f}.offset());")
                back.append(f"{ind}in_{cls}({v}, {f}.storage(), {f}.offset());")
            if copies and passed:  # a copy is passed, so no POINTER may lead back into an item BY REFERENCE
                self.uses_mvs = True
                fields = ", ".join(f for f, _ in passed)
                lengths = ", ".join(n for _, n in passed)
                out += [
                    f'{ind}DetMvs.refusePointerInto("{prog}", {v}.get(), new int[] {{{", ".join(map(str, at))}}}, '
                    f"new int[] {{{lengths}}}, {fields});"
                    for v, at in copies
                ]
            for k in range(len(args), self.sibling_counts.get(prog, 0)):
                # #11114 (L8): a left-out item is OMITTED (null); IBM leaves its address undefined
                v = self.tmpname("arg")
                refs.append(v)
                out.append(f"{ind}{types[k] if k < len(types) else 'CobolRef<String>'} {v} = null;")
            rc = self.tmpname("rc")
            out.append(f"{ind}int {rc} = {callee}.getObject().handleCall({', '.join(refs)});")
            out += unchanged  # before any copy back: the same item may be passed twice
            out += back
            out += [f"{ind}{u}" for u in unpacks]
            ret_ref = ret if (self.callee_returns.get(prog) and ret is not None) else E.Ref("RETURN-CODE")
            target = self.field_expr(ret_ref)
            out.append(f"{ind}Cobol.store({target}, BigDecimal.valueOf({rc}), false, CS);")
            return out
        if prog in (
            "CEEHDLR",
            "CEEHDLU",
            "CEESGL",
            "CEE3SRP",
            "CEEMRCE",
            "CEECMI",
            "CEEMGET",
            "CEEMSG",
        ) or prog.startswith(
            ("GGCLESRP", "GGCLERES", "GGCLENV")
        ):  # #11114: LE condition handling (register L8, ASSUMED)
            return self.le_call(prog, s, ind)
        if prog in (*dli.CALLS, *dli.REFUSED_BY_NAME):  # #4893: IMS DL/I (det/dli.py, register family I)
            if prog not in dli.CALLS:
                raise Untranslatable(dli.REFUSED_BY_NAME[prog])
            return dli.call(self, s, ind)
        lib = LIBRARY.get(prog)
        if lib is not None:
            if len(args) != lib[1] or any(m != "REFERENCE" or not isinstance(a, E.Ref) for m, a in args):
                raise Untranslatable(f"CALL {prog}: {lib[1]} items BY REFERENCE expected")
            if prog == "CEENCOD":  # #8062: both twins read the number's bytes big-endian
                self.le_big_endian(prog, args)
            floats = LIBRARY_FLOATS.get(prog, ())
            lib_unpacks: dict[str, None] = {}  # #10822: a typed text / binary argument is packed in, read back after
            reads = LIBRARY_INPUTS.get(prog, ())
            refs = []
            for i, (_, a) in enumerate(args):
                with self.reading() if i in reads else contextlib.nullcontext():
                    refs.append(
                        self.value_field(a) if i in floats else self.receiver(a, lib_unpacks, kinds=("X", "BIN"))
                    )
            after = [f"{ind}{u}" for u in lib_unpacks]
            # a COMP-2 argument (CEELOCT's output_seconds, CEEDATM's input) is a float the runtime reads and stores by
            # value (Cobol.num / Cobol.store, as MOVE does), never by bytes: HFP on z/OS, IEEE on the oracle (C6)
            if prog in LIBRARY_CLOCK:
                refs = [self.current_date_expr(), *refs]
            if prog in LIBRARY_CHARSET:
                refs.append("CS")
            if prog in LIBRARY_RC:
                rc = self.tmpname("rc")
                target = self.field_expr(E.Ref("RETURN-CODE"))
                return [f"{ind}int {rc} = {lib[0]}({', '.join(refs)});", *after,
                        f"{ind}Cobol.store({target}, BigDecimal.valueOf({rc}), false, CS);"]  # fmt: skip
            if (
                prog == "CEELOCT" and self.cics is not None
            ):  # #6882: IBM's one failure, CEE2F3, may be planned (faults.cfg)
                plan = self.tmpname("plan")
                return [f"{ind}int[] {plan} = task.planned(\"CALL-CEELOCT\", \"-\");",
                        f"{ind}if ({plan}[0] != 0) {{ {lib[0].rpartition('.')[0]}.fail({refs[-2]}, {plan}[0]); }}",
                        f"{ind}else {{ {lib[0]}({', '.join(refs)}); }}", *after]  # fmt: skip
            return [f"{ind}{lib[0]}({', '.join(refs)});", *after]
        from gitgalaxy.tools.cobol_to_java.det import mq

        if mq.handles(prog):  # #4892: an MQI call, on the task's queue manager (det/mq.py, register W)
            return mq.call(self, prog, args, ind)
        from gitgalaxy.tools.cobol_to_java.det.dyncall import REFUSED_BY_NAME

        if prog in REFUSED_BY_NAME:
            raise Untranslatable(REFUSED_BY_NAME[prog])
        takes_n = self.sibling_counts.get(prog)
        # #11114: a short CALL the sibling can take is translated above (L8)
        if takes_n is not None and len(args) != takes_n:
            raise Untranslatable(
                f"{prog}: a sibling program of this source takes {takes_n} USING items and this CALL passes "
                f"{len(args)}; IBM: the number of operands in each USING phrase must be identical (not modelled)"
            )
        if prog in self.siblings:
            from gitgalaxy.tools.cobol_to_java.det.dyncall import sibling_refusal

            raise Untranslatable(sibling_refusal(prog, self.sibling_why.get(prog)))
        raise Untranslatable(f"CALL {prog}")

    def string(self, s: S.Stmt, ind: str) -> list[str]:
        d = s.data
        parts = []
        for sources, delim in d["parts"]:
            for src in (*sources, *([delim] if delim is not None else [])):
                self.string_sender(src)
            for src in sources:
                with self.reading():  # #10822: a sender or delimiter is only read: no unpack after the statement
                    a, a_field = self.string_operand(src)
                    b, b_field = self.string_operand(delim) if delim is not None else (None, False)
                if delim is None:
                    parts.append(f"Cobol.StringPart.size({a})" if a_field else f"Cobol.StringPart.size({a}, CS)")
                else:
                    tail = "" if a_field and b_field else ", CS"
                    parts.append(f"Cobol.StringPart.delimited({a}, {b}{tail})")
        unpacks: dict[str, None] = {}
        pointer = self.receiver(d["pointer"], unpacks, counter=True) if d.get("pointer") is not None else "null"
        call = f"Cobol.string({self.receiver(d['into'], unpacks)}, {pointer}, CS, {', '.join(parts)})"
        return self.overflow(s, call, ind, unpacks)

    def json_tree(self, d: dict, cls: str, what: str, src_ref: E.Ref) -> str:
        """#7524: the `cls` node tree (JsonGenerate / JsonParse) of the group `src_ref` names, as Java text: its non-ignored
        DISPLAY alphanumeric / numeric items under their names (NAME OF literals applied, SUPPRESSed items left out).
        The oracle has no JSON statement, so the model is IBM's text alone (registers X76 / X77); what it does not define
        is refused by name."""
        names = {id(self.resolve(r)): lit for r, lit in d["names"] if lit is not None}
        # #7524: NAME OF x IS OMITTED (IBM: an anonymous JSON object, the top-level parent name not generated; x must be
        # identifier-2). The last NAME specification of the same item wins.
        omitted = False
        for r, lit in d["names"]:
            if self.resolve(r) is not self.resolve(src_ref):
                if lit is None:
                    raise Untranslatable(f"{what}: NAME OF {r.name} IS OMITTED (IBM needs the source itself)")
            else:
                omitted = lit is None
        suppressed = {id(self.resolve(r)) for r in d["suppress"]}
        xml_attrs_default = bool(d.get("with_attributes"))
        xml_types: dict[int, str] = {}
        for r, kind in d.get("types", []):
            ti = self.resolve(r)
            if ti.category == "GROUP":
                raise Untranslatable(
                    f"{what}: TYPE OF {ti.name} IS {kind} names a group (IBM needs an elementary item)"
                )
            xml_types[id(ti)] = kind
        # #7524: SUPPRESS item WHEN figurative ... (an elementary item) and SUPPRESS EVERY [NUMERIC | NONNUMERIC] WHEN ...
        named_when: dict[int, list[str]] = {}
        for r, vals in d["when"]:
            w = self.resolve(r)
            if w.category == "GROUP":
                raise Untranslatable(f"{what}: SUPPRESS {w.name} WHEN names a group (IBM needs an elementary item)")
            if any(v != "ZERO" and not self.json_when_fits(w, v) for v in vals):
                raise Untranslatable(f"{what}: SUPPRESS {w.name} WHEN {' OR '.join(vals)} does not fit its usage")
            named_when.setdefault(id(w), []).extend(vals)
        # #7524: CONVERTING item TO JSON BOOLEAN USING condition-name | literal (IBM 6.4: true when the item matches, else
        # false; identifier-7 a single-byte PIC X elementary item, the 88 directly subordinate to it).
        bool_tests: dict[int, str] = {}
        # #7524: JSON PARSE CONVERTING item FROM JSON BOOLEAN USING ... (IBM 6.4): true / false store one character each
        bool_parse: dict[int, tuple[str, str]] = {}
        for entry in d.get("bools", []):
            r, test = entry[0], entry[1]
            b = self.resolve(r)
            if (
                r.subscripts
                or r.refmod is not None
                or b.category != "ALPHANUMERIC"
                or b.usage != "DISPLAY"
                or b.size != 1
            ):
                raise Untranslatable(f"{what}: CONVERTING TO JSON BOOLEAN needs a one-byte PIC X item, not {b.name}")
            if cls == "JsonParse":
                if id(b) in bool_parse:
                    raise Untranslatable(f"{what}: CONVERTING {b.name} FROM BOOLEAN is named twice")
                bool_parse[id(b)] = (
                    self.json_bool_char(b, test, what, True),
                    self.json_bool_char(b, entry[2] if entry[2] is not None else test, what, entry[2] is not None),
                )
            elif isinstance(test, str):
                if len(test) != 1:
                    raise Untranslatable(f"{what}: CONVERTING ... USING {test!r} is not a single-byte literal")
                bool_tests[id(b)] = self.cond(E.Rel("=", r, E.Lit(test)))
            else:
                cn = self.resolve_cond(test)
                if cn is None or cn.parent is not b:
                    raise Untranslatable(
                        f"{what}: CONVERTING ... USING {test.name} is not an 88 directly under {b.name}"
                    )
                bool_tests[id(b)] = self.cond(E.CondName(test))
        # #7524: CONVERTING item TO NULL USING figurative (IBM 6.4, format 2): the item is JSON null when it equals the
        # figurative, else it is generated by the general rules.
        null_tests: dict[int, tuple[L.Item, str]] = {}
        for r, fig in d.get("nulls", []):
            n = self.resolve(r)
            if r.subscripts or r.refmod is not None:
                raise Untranslatable(
                    f"{what}: CONVERTING {n.name} TO NULL names a subscripted or reference-modified item"
                )
            if id(n) in null_tests or id(n) in bool_tests or id(n) in bool_parse or id(n) in named_when or d["generic"]:
                raise Untranslatable(
                    f"{what}: CONVERTING {n.name} TO NULL with SUPPRESS ... WHEN or another CONVERTING (IBM does not state it)"
                )
            if cls == "JsonParse":
                # IBM (JSON PARSE, format 2): the figurative must be a legal sender in the implicit MOVE to the item
                if n.category in ("NUMERIC", "FLOAT") and fig != "ZERO":
                    raise Untranslatable(
                        f"{what}: CONVERTING {n.name} FROM NULL USING {fig} is not a legal MOVE to a number"
                    )
            elif n.category != "GROUP" and not self.json_when_fits(n, fig):
                raise Untranslatable(f"{what}: CONVERTING {n.name} TO NULL USING {fig} is not a permitted comparison")
            if n.category == "GROUP" and (
                self.overlaps_float(n) is not None
                or self.check_lift(n)
                or self.overlaps_float(n, self.comp5_extents) is not None
            ):
                raise Untranslatable(
                    f"{what}: CONVERTING {n.name} TO NULL: the group overlaps a float, COMP-5 or lifted item"
                )
            null_tests[id(n)] = (n, fig)
        src = self.resolve(src_ref)
        if src.category != "GROUP" or src_ref.subscripts or src_ref.refmod is not None:
            why = (
                "IBM allows an elementary receiver but its pages do not say which JSON text fills it"
                if cls == "JsonParse" and src.category != "GROUP"
                else "an elementary item is not modelled"
            )
            raise Untranslatable(f"{what}: {src.name} is not a plain group ({why})")
        seen: set[str] = set()
        leaves = [0]

        def elem(it: L.Item, name: str, idx: tuple[int, ...], top: bool = False) -> str | None:
            """The Java node of one occurrence of `it` (`idx`: its enclosing tables' subscripts) named `name`."""
            if it.category == "GROUP":
                kids = [x for x in (node(c, False, idx) for c in it.children) if x is not None]
                if not kids and not top:
                    return None  # a group whose members are all ignored is ignored
                return f"__PACKAGE__.cobolrt.{cls}.group({jstr(name)}{''.join(', ' + k for k in kids)})"
            numeric = it.category in ("NUMERIC", "FLOAT")
            if it.category == "FLOAT":
                # IBM (JSON GENERATE, format conversion of elementary data): a COMP-1 is converted as if moved to
                # PICTURE -9.9(8)E+99; for a COMP-2 IBM's own picture is illegal. Only the value is read (X76).
                # JSON PARSE (X77): IBM lists floating-point receivers as valid and states no rounding or exponent rule;
                # a COMP-1 or COMP-2 takes the value converted to its precision (Cobol.store, Hfp). GENERATE refuses COMP-2.
                if it.usage != "COMP-1" and (cls != "JsonParse" or it.usage != "COMP-2"):
                    why = "IBM's conversion picture -9.9(17)E+99 is illegal"
                    raise Untranslatable(f"{what}: {it.name} is {it.usage}; {why} (not modelled)")
            elif it.category not in ("ALPHANUMERIC", "ALPHABETIC", "NUMERIC"):
                raise Untranslatable(
                    f"{what}: {it.name} is {it.usage} {it.category} (only text and numbers are modelled)"
                )
            if (
                it.category != "FLOAT"
                and it.usage != "DISPLAY"
                and not (numeric and it.usage in ("BINARY", "COMP-5", "PACKED"))
            ):
                raise Untranslatable(
                    f"{what}: {it.name} is {it.usage} {it.category} (only DISPLAY text and numbers are modelled)"
                )
            if numeric and (it.p_scaled or it.scale < 0 or it.sign_separate or it.sign_leading):
                raise Untranslatable(f"{what}: {it.name} is a P-scaled or separately signed number (not modelled)")
            if it.category != "FLOAT" and (self.overlaps_float(it) is not None or self.check_lift(it)):
                raise Untranslatable(f"{what}: {it.name} overlaps a float or lifted item")
            if (
                it.category != "FLOAT"
                and it.usage != "COMP-5"
                and self.overlaps_float(it, self.comp5_extents) is not None
            ):
                raise Untranslatable(
                    f"{what}: {it.name} overlaps a COMP-5 item (its bytes are the oracle's, not z/OS's)"
                )
            f = self.ids.get(id(it))
            if f is None:
                raise Untranslatable(f"{what}: {it.name} has no storage name")
            if id(it) in bool_parse:
                if idx or it.occurs != 1:
                    raise Untranslatable(
                        f"{what}: CONVERTING FROM JSON BOOLEAN on {it.name}, an item in a table (not modelled)"
                    )
                leaves[0] += 1
                t_ch, f_ch = bool_parse[id(it)]
                return f"__PACKAGE__.cobolrt.JsonParse.bool({jstr(name)}, {f}, {jstr(t_ch)}, {jstr(f_ch)})"
            if id(it) in bool_tests:
                if idx or it.occurs != 1:
                    raise Untranslatable(
                        f"{what}: CONVERTING TO JSON BOOLEAN on {it.name}, an item in a table (not modelled)"
                    )
                if id(it) in named_when or d["generic"]:
                    raise Untranslatable(
                        f"{what}: CONVERTING TO JSON BOOLEAN with SUPPRESS ... WHEN (IBM does not state it)"
                    )
                leaves[0] += 1
                return f"__PACKAGE__.cobolrt.{cls}.bool({jstr(name)}, {bool_tests[id(it)]})"
            for lvl, k in zip(_occurs_chain(it), idx, strict=False):
                f += f".at({k}, {lvl.size})"
            leaves[0] += 1
            if leaves[0] > JSON_TABLE_LEAVES:
                raise Untranslatable(f"{what}: more than {JSON_TABLE_LEAVES} items and table elements (not modelled)")
            vals = list(named_when.get(id(it), []))
            for kind, gv in d["generic"]:
                if kind is None or (kind == "NUMERIC") == numeric:
                    vals += [v for v in gv if v == "ZERO" or self.json_when_fits(it, v)]
            if vals and idx:
                raise Untranslatable(f"{what}: SUPPRESS ... WHEN on {it.name}, an item in a table (not modelled)")
            wh = "".join(f", {jstr(v)}" for v in dict.fromkeys(vals))
            kind = ("floating" if it.category == "FLOAT" and cls == "JsonParse" else "number") if numeric else "text"
            expr = f"__PACKAGE__.cobolrt.{cls}.{kind}({jstr(name)}, {f}{wh})"
            if cls == "XmlGenerate":
                xtype = xml_types.get(id(it))
                if xtype is None and xml_attrs_default and not idx and it.occurs == 1:
                    xtype = "ATTRIBUTE"
                if xtype == "ATTRIBUTE":
                    if idx or it.occurs != 1:
                        raise Untranslatable(f"{what}: TYPE OF {it.name} IS ATTRIBUTE on a table item (not modelled)")
                    expr = f"__PACKAGE__.cobolrt.XmlGenerate.attribute({expr})"
                elif xtype == "CONTENT":
                    if idx or it.occurs != 1:
                        raise Untranslatable(f"{what}: TYPE OF {it.name} IS CONTENT on a table item (not modelled)")
                    expr = f"__PACKAGE__.cobolrt.XmlGenerate.content({expr})"
            return expr

        def node(it: L.Item, top: bool, idx: tuple[int, ...]) -> str | None:
            """The Java node of `it`, or None when IBM leaves it out (FILLER, REDEFINES, SUPPRESSed, an empty group)."""
            if it.name.upper() == "FILLER" or it.redefines:
                return None
            if it.occurs != 1 and top:
                raise Untranslatable(f"{what}: {it.name} is a table (OCCURS is not modelled)")
            if it.depending and idx:
                # IBM's pages do not say how a variable-length table inside another table is generated: refused
                raise Untranslatable(f"{what}: {it.name} is OCCURS DEPENDING ON inside another table (not modelled)")
            if id(it) in suppressed and not top:
                return None
            name = names.get(id(it), it.name)
            if name in seen:
                raise Untranslatable(f"{what}: the name {name} is not unique")
            if id(it) in null_tests:
                if top or idx or it.occurs != 1:
                    raise Untranslatable(
                        f"{what}: CONVERTING {it.name} TO NULL on the source itself or an item in a table (IBM does not state the shape)"
                    )
                inner = elem(it, name, idx, top)
                if inner is None:
                    return None
                fld = self.ids.get(id(it))
                if fld is None:
                    raise Untranslatable(f"{what}: {it.name} has no storage name")
                fig = jstr(null_tests[id(it)][1])
                if cls == "JsonParse":
                    seen.add(name)
                    return f"__PACKAGE__.cobolrt.JsonParse.convertNull({inner}, {fld}, {fig})"
                pkind = "text" if it.category in ("GROUP", "ALPHANUMERIC", "ALPHABETIC") else "number"
                seen.add(name)
                return (
                    f"__PACKAGE__.cobolrt.{cls}.nullIf({inner}, "
                    f"__PACKAGE__.cobolrt.{cls}.{pkind}({jstr(name)}, {fld}, {fig}))"
                )
            if it.occurs == 1:
                out = elem(it, name, idx, top)
                if out is not None:
                    seen.add(name)
                return out
            # IBM: a table is an array under the item's name; a group's elements are objects, an elementary item's values
            elems = []
            for k in range(1, it.occurs + 1):
                if k > 1:  # names are unique per item, not per occurrence: only the first occurrence is checked
                    saved = set(seen)
                    seen.clear()
                elems.append(elem(it, "", (*idx, k)))
                if k > 1:
                    seen.clear()
                    seen.update(saved)
            if None in elems:
                return None
            seen.add(name)
            if it.depending:
                # IBM (JSON GENERATE): a table is generated with the occurrences its ODO object holds, none as `[]`. A
                # value outside the clause's bounds is not stated by IBM (undefined): a runtime Hole. JSON PARSE takes
                # the same occurrences (ASSUMED, X77) and never updates the ODO object (IBM).
                cnt = self.int_expr(E.Parser(E.tokenize(it.depending)).ref())
                low = it.occurs_min if it.occurs_min is not None else 0
                return (
                    f"__PACKAGE__.cobolrt.{cls}.table({jstr(name)}, {cnt}, {low}, {jstr(it.depending)}"
                    f"{''.join(', ' + str(e) for e in elems)})"
                )
            return f"__PACKAGE__.cobolrt.{cls}.array({jstr(name)}{''.join(', ' + str(e) for e in elems)})"

        root = node(src, True, ()) or ""
        return f"__PACKAGE__.cobolrt.{cls}.anonymous({root})" if omitted else root

    def json_bool_char(self, b: L.Item, test: E.Ref | str, what: str, given: bool) -> str:
        """#7524: the one character a JSON PARSE CONVERTING ... FROM BOOLEAN stores: a one-byte literal, or the first VALUE
        literal of the 88 directly under `b` (IBM 6.4). `given` False is the one condition-name form: the false character is
        the 88's single-byte WHEN SET TO FALSE value, and an 88 without one is refused by name."""
        if isinstance(test, str):
            if len(test) != 1:
                raise Untranslatable(f"{what}: CONVERTING ... USING {test!r} is not a single-byte literal")
            return test
        cn = self.resolve_cond(test)
        if cn is None or cn.parent is not b:
            raise Untranslatable(f"{what}: CONVERTING ... USING {test.name} is not an 88 directly under {b.name}")
        if not given:
            fv = cn.false_values[0] if cn.false_values else None
            if fv is not None and fv[0] == "lit":
                return str(fv[1])
            raise Untranslatable(
                f"{what}: CONVERTING {b.name} FROM BOOLEAN USING one condition-name needs {cn.name} to state"
                " WHEN SET TO FALSE with one single-byte literal (not modelled otherwise)"
            )
        first = cn.values[0] if cn.values else None
        if first is not None and first[0] == "lit" and len(first[1]) == 1:
            return str(first[1])
        raise Untranslatable(f"{what}: the first VALUE of {cn.name} is not a single character (not modelled)")

    @staticmethod
    def json_when_fits(it: L.Item, value: str) -> bool:
        """IBM (JSON GENERATE, SUPPRESS ... WHEN): SPACE, LOW-VALUE and HIGH-VALUE select USAGE DISPLAY items, and of the
        zoned decimal ones only integers; ZERO selects every item."""
        return value == "ZERO" or (it.usage == "DISPLAY" and (it.category != "NUMERIC" or it.scale == 0))

    def json_generate(self, s: S.Stmt, ind: str) -> list[str]:
        """#7524: JSON GENERATE from a group of DISPLAY alphanumeric / numeric items (Enterprise COBOL 6.3 LR, X76)."""
        d = s.data
        root = self.json_tree(d, "JsonGenerate", "JSON GENERATE", d["src"])
        into = self.field_expr(d["into"])
        call = f"__PACKAGE__.cobolrt.JsonGenerate.generate({into}, {root}, CS)"
        code = "GG-JSON-CODE" in self.items
        if code or "EXCEPTION" in s.phrases or "NOT-EXCEPTION" in s.phrases:
            # IBM: a receiver too small raises the exception condition (JSON-CODE 1, Programming Guide Table 107; ON
            # EXCEPTION runs, else NOT ON EXCEPTION, and without the phrases control goes to the end of the statement).
            # The receiver and COUNT are undefined then; the port leaves them as they were.
            v = self.tmpname("jsonbytes")
            out = [f"{ind}int {v} = __PACKAGE__.cobolrt.JsonGenerate.tryGenerate({into}, {root}, CS);"]
            if d["count"] is not None:
                n = self.field_expr(d["count"])
                out.append(f"{ind}if ({v} >= 0) Cobol.store({n}, BigDecimal.valueOf({v}), false, CS);")
            if code:
                jc = self.field_expr(E.Ref("JSON-CODE"))
                out.append(f"{ind}Cobol.store({jc}, BigDecimal.valueOf({v} < 0 ? 1 : 0), false, CS);")
            if "EXCEPTION" in s.phrases:
                out += [f"{ind}if ({v} < 0) {{", *self.block(s.phrases["EXCEPTION"], ind + "    "), f"{ind}}}"]
            if "NOT-EXCEPTION" in s.phrases:
                out += [f"{ind}if ({v} >= 0) {{", *self.block(s.phrases["NOT-EXCEPTION"], ind + "    "), f"{ind}}}"]
            return out
        if d["count"] is None:
            return [f"{ind}{call};"]
        n = self.field_expr(d["count"])
        return [f"{ind}Cobol.store({n}, BigDecimal.valueOf({call}), false, CS);"]

    def xml_generate(self, s: S.Stmt, ind: str) -> list[str]:
        """XML GENERATE from a group of DISPLAY / binary / packed / COMP-1 items (Enterprise COBOL 6.4 LR, X82)."""
        d = s.data
        root = self.json_tree(d, "XmlGenerate", "XML GENERATE", d["src"])
        into = self.field_expr(d["into"])
        decl = "true" if d.get("xml_decl") else "false"
        call = f"__PACKAGE__.cobolrt.XmlGenerate.generate({into}, {root}, CS, {decl})"
        code = "GG-XML-CODE" in self.items
        if code or "EXCEPTION" in s.phrases or "NOT-EXCEPTION" in s.phrases:
            v = self.tmpname("xmlbytes")
            out = [f"{ind}int {v} = __PACKAGE__.cobolrt.XmlGenerate.tryGenerate({into}, {root}, CS, {decl});"]
            if d["count"] is not None:
                n = self.field_expr(d["count"])
                out.append(f"{ind}if ({v} >= 0) Cobol.store({n}, BigDecimal.valueOf({v}), false, CS);")
            if code:
                xc = self.field_expr(E.Ref("XML-CODE"))
                out.append(
                    f"{ind}Cobol.store({xc}, BigDecimal.valueOf({v} < 0 ? __PACKAGE__.cobolrt.XmlGenerate.CODE_TOO_SMALL : 0), false, CS);"
                )
            if "EXCEPTION" in s.phrases:
                out += [f"{ind}if ({v} < 0) {{", *self.block(s.phrases["EXCEPTION"], ind + "    "), f"{ind}}}"]
            if "NOT-EXCEPTION" in s.phrases:
                out += [f"{ind}if ({v} >= 0) {{", *self.block(s.phrases["NOT-EXCEPTION"], ind + "    "), f"{ind}}}"]
            return out
        if d["count"] is None:
            return [f"{ind}{call};"]
        n = self.field_expr(d["count"])
        return [f"{ind}Cobol.store({n}, BigDecimal.valueOf({call}), false, CS);"]

    def xml_parse(self, s: S.Stmt, ind: str) -> list[str]:
        """XML PARSE identifier-1 PROCESSING PROCEDURE proc-1 [THRU proc-2] (Enterprise COBOL 6.4 LR, X83)."""
        d = s.data
        src = self.field_expr(d["src"])
        t = d["proc"]
        if t not in self.para_index:
            raise Untranslatable(f"XML PARSE PROCESSING PROCEDURE {t}: undeclared paragraph")
        thru = d["thru"] or t
        if thru not in self.para_index:
            raise Untranslatable(f"XML PARSE PROCESSING PROCEDURE THRU {thru}: undeclared paragraph")
        if self.p.proc.paragraphs[self.para_index[t]].section == t and d["thru"] is None:
            sec = [i for i, p in enumerate(self.p.proc.paragraphs) if p.section == t]
            body = self.perform_call(sec[0], sec[-1], ind + "    ")
        else:
            body = self.perform_call(self.para_index[t], self.para_index[thru], ind + "    ")
        ev = (
            self.field_expr(E.Ref("XML-EVENT")) if "GG-XML-EVENT" in self.items or "XML-EVENT" in self.items else "null"
        )
        tx = self.field_expr(E.Ref("XML-TEXT")) if "GG-XML-TEXT" in self.items or "XML-TEXT" in self.items else "null"
        has_code = "GG-XML-CODE" in self.items or "XML-CODE" in self.items
        cd = self.field_expr(E.Ref("XML-CODE")) if has_code else "null"
        phrases = "EXCEPTION" in s.phrases or "NOT-EXCEPTION" in s.phrases
        fn = "tryParse" if (has_code or phrases) else "parse"
        v = self.tmpname("xmlcode")
        out = [
            f"{ind}int {v} = __PACKAGE__.cobolrt.XmlParse.{fn}({src}, {ev}, {tx}, {cd}, CS, () -> {{",
            *body,
            f"{ind}}});",
        ]
        if "EXCEPTION" in s.phrases:
            out += [f"{ind}if ({v} != 0) {{", *self.block(s.phrases["EXCEPTION"], ind + "    "), f"{ind}}}"]
        if "NOT-EXCEPTION" in s.phrases:
            out += [f"{ind}if ({v} == 0) {{", *self.block(s.phrases["NOT-EXCEPTION"], ind + "    "), f"{ind}}}"]
        return out

    def json_parse(self, s: S.Stmt, ind: str) -> list[str]:
        """#7524: JSON PARSE of an alphanumeric item INTO a group of DISPLAY alphanumeric / numeric items (X77).
        JSON-CODE is IBM's exception code (Programming Guide, Table 109) and JSON-STATUS its additive nonexception bits
        (Table 108); the runtime's `run` returns the code and the status."""
        d = s.data
        root = self.json_tree(d, "JsonParse", "JSON PARSE", d["into"])
        text = self.field_expr(d["src"])
        code = "GG-JSON-CODE" in self.items
        stat = "GG-JSON-STATUS" in self.items
        phrases = "EXCEPTION" in s.phrases or "NOT-EXCEPTION" in s.phrases
        if not (code or stat or phrases):
            return [f"{ind}__PACKAGE__.cobolrt.JsonParse.parse({text}, {root}, CS);"]
        # IBM: an exception stops the parse (ON EXCEPTION runs, else control goes to the end of the statement and
        # NOT ON EXCEPTION is ignored); items stored before it keep their values (assumed, X77).
        v = self.tmpname("jsoncode")
        st = self.tmpname("jsonstat")
        flags = f"{str(code).lower()}, {str(stat).lower()}"
        out = [
            f"{ind}int[] {st} = new int[1];",
            f"{ind}int {v} = __PACKAGE__.cobolrt.JsonParse.tryParse({text}, {root}, CS, {st}, {flags});",
        ]
        if code:
            out.append(f"{ind}Cobol.store({self.field_expr(E.Ref('JSON-CODE'))}, BigDecimal.valueOf({v}), false, CS);")
        if stat:  # after a success or an exception (the bits seen before it); 100 / unstated codes are runtime Holes
            js = self.field_expr(E.Ref("JSON-STATUS"))
            out.append(f"{ind}Cobol.store({js}, BigDecimal.valueOf({st}[0]), false, CS);")
        if "EXCEPTION" in s.phrases:
            out += [f"{ind}if ({v} != 0) {{", *self.block(s.phrases["EXCEPTION"], ind + "    "), f"{ind}}}"]
        if "NOT-EXCEPTION" in s.phrases:
            out += [f"{ind}if ({v} == 0) {{", *self.block(s.phrases["NOT-EXCEPTION"], ind + "    "), f"{ind}}}"]
        return out

    def receiver(
        self, ref: E.Ref, unpacks: dict[str, None], counter: bool = False, kinds: tuple[str, ...] | None = None
    ) -> str:
        """The Field a STRING / UNSTRING writes (#10822). A typed String, or a plain alias of one, stays typed: packed
        into its bytes as the call's operand (what the statement leaves alone keeps its value), its unpack added to
        `unpacks` for overflow() to run before the ON OVERFLOW phrases. A `counter` (POINTER, TALLYING IN, COUNT IN)
        may be a typed number too: only integers are stored in it. A typed number that receives text stays bytes.
        `kinds` names the typed kinds the caller's writer may leave in the item (INSPECT / SQL INTO / CALL, #10822)."""
        it = self.resolve(ref)
        holder = self.alias_of.get(id(it))
        typed = it if id(it) in self.lifted else holder
        kinds = kinds or (("X", "BIN", "NUM") if counter else ("X",))
        if (
            typed is None
            or self.lifted.get(id(typed)) not in kinds
            or ref.subscripts
            or (counter and ref.refmod is not None)
            or self._family_of(typed) is not None
        ):
            return self.field_expr(ref)
        name = self.ids[id(typed)]
        self.synced[id(typed)] = typed
        if self.lifted[id(typed)] == "NUM" and not self._reading:
            self.initialized.add(id(typed))  # its bytes are a number after the call: sync_code unpacks it
        unpacks[f"unpack_{name}();"] = None
        if typed is it:
            out = f"pack_{name}()"
        else:
            alias = self.ids[id(it)]
            self.alias_group[alias], self.alias_helpers[alias] = id(typed), name
            out = f"packed_{alias}()"
        if ref.refmod is not None:
            start, length = ref.refmod
            out += f".ref({self.int_expr(start)}, {('Integer.valueOf(' + self.int_expr(length) + ')') if length is not None else 'null'})"
        return out

    def operand(self, ref: E.Ref) -> str:
        """The Field a runtime call only reads (#10822): a typed item stays typed, packed into its bytes as the
        operand; nothing is read back."""
        with self.reading():
            return self.receiver(ref, {}, kinds=("X", "BIN", "NUM"))

    def overflow(self, s: S.Stmt, call: str, ind: str, unpacks: dict[str, None]) -> list[str]:
        """A STRING / UNSTRING call (true: OVERFLOW), its typed receivers read back, and its ON OVERFLOW / NOT ON
        OVERFLOW phrases."""
        after = [f"{ind}{u}" for u in unpacks]
        if not ("OVERFLOW" in s.phrases or "NOT-OVERFLOW" in s.phrases):
            return [f"{ind}{call};", *after]
        v = self.tmpname("overflow")
        out = [f"{ind}boolean {v} = {call};", *after]
        if "OVERFLOW" in s.phrases:
            out += [f"{ind}if ({v}) {{", *self.block(s.phrases["OVERFLOW"], ind + "    "), f"{ind}}}"]
        if "NOT-OVERFLOW" in s.phrases:
            out += [f"{ind}if (!{v}) {{", *self.block(s.phrases["NOT-OVERFLOW"], ind + "    "), f"{ind}}}"]
        return out

    def unstring(self, s: S.Stmt, ind: str) -> list[str]:
        d = s.data
        self.unstring_operands(d)
        delims = []
        reads: dict[str, None] = {}  # #10822: a typed sender / delimiter is packed as the operand; read-only, no unpack
        written = {id(self.resolve(t)) for t, _, _ in d["intos"]}
        for x in (d.get("pointer"), d.get("tallying"), *(y for _, dl, cnt in d["intos"] for y in (dl, cnt))):
            if isinstance(x, E.Ref):
                written.add(id(self.resolve(x)))

        def operand_text(e) -> str:
            if isinstance(e, E.Ref) and id(self.resolve(e)) not in written:
                with self.reading():
                    return self.receiver(e, reads)
            return self.str_arg(e)

        for operand, every in d["delims"]:
            a = operand_text(operand)
            delims.append(f"Cobol.Delim.of({a}, {_b(every)})" if isinstance(operand, E.Ref)
                          else f"Cobol.Delim.of({a}, {_b(every)}, CS)")  # fmt: skip
        intos = []
        unpacks: dict[str, None] = {}
        for target, dl, cnt in d["intos"]:
            x = f"Cobol.Into.of({self.receiver(target, unpacks)})"
            if dl is not None:
                x += f".delimiterIn({self.receiver(dl, unpacks)})"
            if cnt is not None:
                x += f".countIn({self.receiver(cnt, unpacks, counter=True)})"
            intos.append(x)
        ptr = self.receiver(d["pointer"], unpacks, counter=True) if d.get("pointer") is not None else "null"
        tal = self.receiver(d["tallying"], unpacks, counter=True) if d.get("tallying") is not None else "null"
        call = (f"Cobol.unstring({operand_text(d['src'])}, {ptr}, {tal}, java.util.List.of({', '.join(delims)}), "
                f"CS, {', '.join(intos)})")  # fmt: skip
        return self.overflow(s, call, ind, unpacks)

    def unstring_operands(self, d: dict) -> None:
        """Refuse the numeric UNSTRING operands the port does not model (#5032, sibling of string_sender), each by name.
        What Enterprise COBOL 6.4 (Language Reference SC27-8713-03, UNSTRING, pp. 465-466) rejects: a numeric sending
        item or DELIMITED BY / DELIMITER IN item (identifier-1, -2, -3, -5 are never category numeric), a numeric INTO
        item with the symbol 'P', and a COUNT IN / POINTER / TALLYING IN item that is not an integer without a P.
        The port's own CONSERVATIVE choice, not an IBM compile error (REFUSED, register C11): a decimal (no P) INTO
        item, which IBM allows and moves as an unsigned integer. Reference-modified items are alphanumeric."""
        roles = [("sending item", d["src"], "not_numeric")]
        roles += [("DELIMITED BY item", op, "not_numeric") for op, _every in d["delims"]]
        for tgt, dl, cnt in d["intos"]:
            roles += [
                ("INTO item", tgt, "into"),
                ("DELIMITER IN item", dl, "not_numeric"),
                ("COUNT IN item", cnt, "int"),
            ]
        roles += [("POINTER item", d.get("pointer"), "int"), ("TALLYING item", d.get("tallying"), "int")]
        for role, e, rule in roles:
            if not isinstance(e, E.Ref) or e.refmod is not None:
                continue
            try:
                it = self.resolve(e)
            except Untranslatable:
                continue
            if it.category != "NUMERIC":
                continue
            what = f"UNSTRING {role} {e.name}, PIC {it.pic}: "
            if rule == "int" and (it.p_scaled or it.scale > 0):
                raise Untranslatable(
                    what + "must be an integer without a P: a compile error in Enterprise COBOL (Language Reference, "
                    "UNSTRING; C11)"
                )
            if rule == "into" and it.p_scaled:
                raise Untranslatable(
                    what + "a numeric INTO item may not have a P: a compile error in Enterprise COBOL (Language "
                    "Reference, UNSTRING; C11)"
                )
            if rule == "into" and it.scale > 0:
                raise Untranslatable(
                    what + "a decimal numeric INTO item is not modelled (the port's conservative choice, not an IBM "
                    "compile error; C11)"
                )
            if rule == "not_numeric":
                raise Untranslatable(
                    what + "a numeric item here is a compile error in Enterprise COBOL (Language Reference, UNSTRING: "
                    "the sending, DELIMITED BY and DELIMITER IN items are never category numeric; C11)"
                )

    def string_operand(self, e) -> tuple[str, bool]:
        """A STRING sender or delimiter: (expression, is it a Field). A typed item (#10822) is its text -- a number
        only when an unscaled USAGE DISPLAY one, as its stored bytes read (unsigned, or signed_text); a literal /
        function, its text."""
        text = self.typed_text(e) if isinstance(e, E.Ref) else None
        if text is not None and (text[2] == "X" or self.digit_bytes(text[1])):
            return text[0], False
        signed = self.signed_text(e)
        if signed is not None:
            return signed, False
        return self.str_arg(e), isinstance(e, E.Ref)

    def signed_text(self, e) -> str | None:
        """#10822: the stored characters of a typed signed USAGE DISPLAY integer, made from its value: the sign in
        the last digit, or (SIGN SEPARATE) a '+' or '-' before or after the digits -- it is never negative zero
        (fits_without_negative_zero). None: not such an item, or a leading overpunched sign (its bytes are read)."""
        lo = self.lift(e)
        if not lo or lo[0] != "NUM" or self._family_of(lo[2]) is not None:
            return None
        _kind, name, it = lo
        if it.usage != "DISPLAY" or not it.signed or it.scale or it.p_scaled:
            return None
        if not it.sign_separate:
            return None if it.sign_leading else f"Cobol.displayNumber({name}, {it.digits}, 0, true, CS)"
        sign = f'({name}.signum() < 0 ? "-" : "+")'
        digits = f"Cobol.displayNumber({name}, {it.digits}, 0, false, CS)"
        return f"({sign} + {digits})" if it.sign_leading else f"({digits} + {sign})"

    def string_sender(self, e) -> None:
        """Refuse a numeric STRING sender that is not an integer without a P (#4996): Enterprise COBOL 6.4 Language
        Reference, STRING: "If identifier-1 or identifier-2 references a data item of category numeric, each numeric
        item must be described as an integer without the symbol 'P' in its PICTURE character-string" -- a compile
        error on z/OS. GnuCOBOL sends the stored bytes (register C11). A reference-modified item is alphanumeric.
        A numeric literal is no better (#7523): "literal-1 or literal-2 must be of category alphanumeric, DBCS, or
        national" (STRING, same page), so `STRING 15 ...` and `DELIMITED BY 1.5` are refused whole, integer or not."""
        if isinstance(e, E.Neg):
            e = e.operand
        if isinstance(e, E.Lit) and isinstance(e.value, Decimal):
            raise Untranslatable(
                f"STRING sender {e.value}: a numeric literal is a compile error in Enterprise COBOL (Language "
                f"Reference, STRING: literal-1 and literal-2 must be alphanumeric, DBCS or national; C11)"
            )
        if not isinstance(e, E.Ref) or e.refmod is not None:
            return
        try:
            it = self.resolve(e)
        except Untranslatable:
            return
        if it.category == "NUMERIC" and (it.p_scaled or it.scale > 0):
            raise Untranslatable(
                f"STRING sender {e.name}, PIC {it.pic}: a numeric item with a P or a decimal place is "
                f"a compile error in Enterprise COBOL (Language Reference, STRING; C11)"
            )

    def str_arg(self, e) -> str:
        """A STRING / INSPECT operand: a Field (an expression starting `f`) or a Java String."""
        if isinstance(e, E.Ref):
            return self.field_expr(e)
        return self.text_or_field(e)

    def text_or_field(self, e) -> str:
        if isinstance(e, E.Fig):
            ch = self.fig_char(e.kind)
            if ch is None:
                raise Untranslatable("STRING ALL")
            return jstr(ch)
        return self.text(e)

    def inspect(self, s: S.Stmt, ind: str) -> list[str]:
        d = s.data
        unpacks: dict[str, None] = {}
        writes = any(c[0] != "tally" for c in d["clauses"])
        with contextlib.nullcontext() if writes else self.reading():  # TALLYING alone only reads the target
            f = self.receiver(d["target"], unpacks)
        if not writes:
            unpacks.clear()
        counters: dict[str, None] = {}  # (a TALLYING counter is read and written: it counts on from its value)

        def txt(e, like=None) -> str:
            """An INSPECT operand as text; a figurative as long as the operand it stands against."""
            if isinstance(e, E.Fig) and e.kind != "ALL":
                ch = str(self.fig_char(e.kind))
                n = len(like.value) if isinstance(like, E.Lit) and isinstance(like.value, str) else 1
                return jstr(ch * n)
            if isinstance(e, E.Fig):
                return jstr(e.all_literal or "")
            with self.reading():
                return self.text(e)

        clauses = []
        for c in d["clauses"]:
            if c[0] == "tally":
                _, counter, mode, pat, bounds = c
                expr = (f"Cobol.Clause.tally({self.receiver(counter, counters, counter=True)}, Cobol.Mode.{mode}, "
                        f"{'null' if pat is None else txt(pat)}, CS)")  # fmt: skip
            elif c[0] == "replace":
                _, mode, pat, by, bounds = c
                expr = (f"Cobol.Clause.replace(Cobol.Mode.{mode}, {'null' if pat is None else txt(pat)}, "
                        f"{txt(by, pat)}, CS)")  # fmt: skip
            else:
                _, a, b, bounds = c
                expr = f"Cobol.Clause.converting({txt(a)}, {txt(b, a)}, CS)"
            for which, x in bounds:
                expr += f".{which.lower()}({txt(x)}, CS)"
            clauses.append(expr)
        return [f"{ind}Cobol.inspect({f}, CS, {', '.join(clauses)});", *(f"{ind}{u}" for u in (*unpacks, *counters))]

    # ---- files --------------------------------------------------------------------------------------------------
    def io(self, s: S.Stmt, ind: str) -> list[str]:
        k = s.kind
        out = []
        if k in ("DELETE", "START") and self.p.files.get(s.data["file"]) is not None:
            rel = self.p.files[s.data["file"]]
            if k == "DELETE" or rel.organization == "RELATIVE":
                return self.relative_io(s, rel, ind)
        if k in ("OPEN", "CLOSE"):
            for entry in s.data["files"]:
                mode, name = entry if k == "OPEN" else (None, entry)
                fd = self.p.files.get(name)
                if fd is None:
                    raise Untranslatable(f"{k} {name}: no SELECT")
                v = jname(fd.select)
                st = self.tmpname("st")
                if fd.handle is None:
                    raise Untranslatable(f"{name}: {fd.why}")
                if k == "OPEN":
                    call = f"{v}.open({jstr(mode or 'INPUT')})"
                else:
                    call = f"{v}.closeWithLock()" if name in s.data.get("locks", ()) else f"{v}.close()"
                cmd = [f"{ind}String {st} = {call};", *self.status(fd, st, ind)]
                out += self.file_port(k, fd, cmd, ind)
            return out
        if k == "READ":
            fd = self.p.files.get(s.data["file"])
            if fd is None:
                raise Untranslatable(f"READ {s.data['file']}: no SELECT")
            self.check_record_bytes(fd.record, f"READ {fd.select}")
            if fd.handle is None:
                raise Untranslatable(f"{fd.select}: {fd.why}")
            if fd.varying is not None and (
                s.data["key"] is not None or not (s.data["next"] or fd.access == "SEQUENTIAL")
            ):
                raise Untranslatable(f"keyed READ of the variable-length file {fd.select}")
            v = jname(fd.select)
            if fd.organization == "RELATIVE":
                if s.data["key"] is not None:
                    raise Untranslatable(f"READ {fd.select}: KEY on a relative file is not modelled")
                st = self.tmpname("st")
                rk = E.Ref(fd.relative_key[0], fd.relative_key[1:])
                if (
                    s.data["next"] or fd.access == "SEQUENTIAL"
                ):  # #11410: the next occupied slot; the key item gets its number
                    out.append(f"{ind}String {st} = {v}.readNext();")
                    slot = self.move_count(f"BigDecimal.valueOf({v}.lastSlot())", rk)
                    out += [f'{ind}if ({st}.startsWith("0")) {{', f"{ind}    {slot}", f"{ind}}}"]
                else:
                    out.append(f"{ind}String {st} = {v}.readSlot({self.int_expr(rk)});")
                out += self.status(fd, st, ind)
                out += self.unhandled_io(fd, s, st, ind, ("10",), ("21", "22", "23", "24"))
                if s.data["into"] is not None:
                    rec = self.ids[id(fd.record)]
                    out += [f'{ind}if ({st}.startsWith("0")) {{',
                            f"{ind}    Cobol.move({rec}, {self.field_expr(s.data['into'])}, CS);", f"{ind}}}"]  # fmt: skip
                out = self.file_port(k, fd, out, ind, st if s.phrases else "")
                return out + self.io_phrases(s, st, ind, at_end="10", invalid=("21", "22", "23", "24"))
            seq = s.data["next"] or fd.access == "SEQUENTIAL" or fd.organization == "SEQUENTIAL"
            st = self.tmpname("st")
            if seq and s.data["key"] is None:
                out.append(f"{ind}String {st} = {v}.readNext();")
            else:
                key = self.resolve(s.data["key"]) if s.data["key"] is not None else fd.key_item
                if key is None or key.record is not fd.record:
                    raise Untranslatable(f"READ {fd.select}: its key is not in its record")
                out.append(f"{ind}String {st} = {v}.readKey({key.offset}, {key.size});")
            out += self.status(fd, st, ind)
            out += self.unhandled_io(fd, s, st, ind, ("10",), ("21", "22", "23", "24"))
            if fd.varying is not None and fd.varying["depending"] is not None:
                # #11410: the DEPENDING ON item holds each record's length as it is read (as the sort's USING does)
                length = f"java.math.BigDecimal.valueOf({v}.lastLength())"
                stored = self.move_count(length, E.Ref(fd.varying["depending"]))
                out.append(f'{ind}if ({st}.startsWith("0")) {{')
                out.append(f"{ind}    {stored}")
                out.append(f"{ind}}}")
            if s.data["into"] is not None:
                rec = self.ids[id(fd.record)]
                out.append(f'{ind}if ({st}.startsWith("0")) {{')
                out.append(f"{ind}    Cobol.move({rec}, {self.field_expr(s.data['into'])}, CS);")
                out.append(f"{ind}}}")
            out = self.file_port(k, fd, out, ind, st if s.phrases else "")
            out += self.io_phrases(s, st, ind, at_end="10", invalid=("21", "22", "23", "24"))
            return out
        if k in ("WRITE", "REWRITE"):
            rec_item = self.resolve(s.data["record"])
            fd = next((f for f in self.p.files.values() if f.record is not None and rec_item.fd == f.fd), None)
            if fd is None:
                raise Untranslatable(f"{k} {s.data['record'].name}: no file")
            self.check_record_bytes(rec_item, f"{k} {fd.select}")
            if fd.handle is None:
                raise Untranslatable(f"{fd.select}: {fd.why}")
            v = jname(fd.select)
            if s.data["from"] is not None:
                out.append(ind + self.move(s.data["from"], s.data["record"]))
            st = self.tmpname("st")
            if fd.organization == "RELATIVE":
                slot = self.int_expr(E.Ref(fd.relative_key[0], fd.relative_key[1:]))
                out.append(f"{ind}String {st} = {v}.{k.lower()}Slot({slot}, {rec_item.size});")
            elif fd.varying is not None:  # the record's length is the DEPENDING ON item's value when it is written
                length = self.int_expr(E.Ref(fd.varying["depending"]))
                out.append(f"{ind}String {st} = {v}.{k.lower()}({length});")
            else:
                out.append(f"{ind}String {st} = {v}.{k.lower()}({rec_item.size});")
            out += self.status(fd, st, ind)
            out += self.unhandled_io(fd, s, st, ind, (), ("21", "22", "23", "24"))
            out = self.file_port(k, fd, out, ind, st if s.phrases else "")
            out += self.io_phrases(s, st, ind, at_end=None, invalid=("21", "22", "23", "24"))
            return out
        if k == "START":
            # #11410 (AIXAKSD): START of an indexed file by its primary or an alternate key (IBM, START statement)
            fd = self.p.files.get(s.data["file"])
            if fd is None:
                raise Untranslatable(f"START {s.data['file']}: no SELECT")
            if fd.handle is None:
                raise Untranslatable(f"{fd.select}: {fd.why}")
            if fd.organization != "INDEXED" or fd.varying is not None:
                raise Untranslatable(f"START of the {fd.organization.lower()} file {fd.select}")
            key = self.resolve(s.data["key"]) if s.data["key"] is not None else fd.key_item
            if key is None or key.record is not fd.record:
                raise Untranslatable(f"START {fd.select}: its key is not in its record")
            st = self.tmpname("st")
            out.append(f"{ind}String {st} = {jname(fd.select)}.start({jstr(s.data['op'])}, {key.offset}, {key.size});")
            out += self.status(fd, st, ind)
            out += self.unhandled_io(fd, s, st, ind, (), ("21", "22", "23", "24"))
            out = self.file_port(k, fd, out, ind, st if s.phrases else "")
            out += self.io_phrases(s, st, ind, at_end=None, invalid=("21", "22", "23", "24"))
            return out
        raise Untranslatable(k)

    def relative_io(self, s: S.Stmt, fd: FileDef, ind: str) -> list[str]:
        """#11410: DELETE and START of a RELATIVE file (IBM, DELETE / START statements; the RELATIVE KEY item names the
        slot). Any other file's DELETE stays refused as it was."""
        k = s.kind
        if fd.organization != "RELATIVE" or fd.handle is None or fd.relative_key is None:
            raise Untranslatable(
                f"{k} not modelled" if k == "DELETE" else f"START of the {fd.organization.lower()} file"
            )
        v = jname(fd.select)
        rk = E.Ref(fd.relative_key[0], fd.relative_key[1:])
        if k == "START":
            key = s.data["key"]
            if key is not None and (key.name, list(key.qualifiers)) != (fd.relative_key[0], list(fd.relative_key[1:])):
                raise Untranslatable(f"START {fd.select}: its key is not the RELATIVE KEY")
            call = f"{v}.startSlot({jstr(s.data['op'])}, {self.int_expr(rk)})"
        else:
            call = f"{v}.deleteSlot({self.int_expr(rk)})"
        st = self.tmpname("st")
        out = [f"{ind}String {st} = {call};", *self.status(fd, st, ind)]
        out += self.unhandled_io(fd, s, st, ind, (), ("21", "22", "23", "24"))
        out = self.file_port(k, fd, out, ind, st if s.phrases else "")
        return out + self.io_phrases(s, st, ind, at_end=None, invalid=("21", "22", "23", "24"))

    def file_port(self, verb: str, fd: FileDef, lines: list[str], ind: str, after: str = "") -> list[str]:
        """#10906 (proto `ports`): one file verb's lines as a port call (unchanged with the switch off)."""
        return lines if self.ports is None else self.ports.file(verb, fd.select, lines, ind, after)

    # ---- SORT / MERGE / RELEASE / RETURN (IBM Enterprise COBOL for z/OS 6.4 Language Reference) ----------------
    def sort_file(self, name: str) -> FileDef:
        fd = next((f for f in self.p.files.values() if f.sort and name in (f.select, f.fd)), None)
        if fd is None:
            raise Untranslatable(f"{name}: no SD file")
        if fd.record is None or fd.sort_length is None:
            raise Untranslatable(f"{name}: an SD with no record")
        return fd

    def sort_table(self, d: dict, ind: str) -> list[str]:
        """SORT table ON {ASCENDING | DESCENDING} KEY k ... (format 2): the table's entries, each a record of the
        sort, ordered by the keys inside an entry and put back in place. One OCCURS level with a fixed count; a key
        is a data item of the entry (or the entry itself, for an elementary table); SORT-RETURN 0. A table with
        OCCURS ... DEPENDING ON sorts its first `count` entries, the count read when the SORT runs (IBM: the
        DEPENDING ON item's value, within the OCCURS bounds, else undefined: the port stops by name); the entries
        past the count are not touched. No KEY phrase: the OCCURS clause's own ASCENDING / DESCENDING KEY (IBM)."""
        tbl = self.resolve(E.Ref(d["file"]))
        if _occurs_chain(tbl) != [tbl] or tbl.occurs < 2:
            raise Untranslatable(f"SORT {d['file']}: not a table of one OCCURS level")
        self.check_record_bytes(tbl, f"SORT {d['file']}")
        coll = self.collating("SORT", d["collating"] or self.program_collating)
        keys = []
        if not d["keys"] and not tbl.keys:
            raise Untranslatable(f"SORT {d['file']}: no KEY phrase and no KEY in the OCCURS clause")
        if not d["keys"] and len(tbl.keys) > 1:  # IBM orders by every key; GnuCOBOL (the oracle) by the first only
            raise Untranslatable(f"SORT {d['file']}: no KEY phrase and {len(tbl.keys)} keys in the OCCURS clause: "
                                 "IBM and GnuCOBOL differ")  # fmt: skip
        for ref, asc in d["keys"] or [(E.Ref(name), asc) for asc, name in tbl.keys]:
            it = self.resolve(ref)
            top = it
            while top is not tbl and top.parent is not None:
                top = top.parent
            if top is not tbl or _occurs_chain(it) != [tbl] or ref.subscripts:
                raise Untranslatable(f"SORT {d['file']} KEY {ref.name}: not a data item of one entry of the table")
            if coll and it.category != "NUMERIC" and not _text_item(it):
                raise Untranslatable(f"SORT {d['file']} KEY {ref.name}: holds numeric or national items, under "
                                     f"COLLATING SEQUENCE {d['collating'] or self.program_collating}: not modelled")  # fmt: skip
            keys.append(f"new Sort.Key(r -> {self.factory(it, 'r', str(it.offset - tbl.offset))}, {_b(asc)})")
        self.sorts_table = True
        var, i, n = self.tmpname("tsort"), self.tmpname("i"), str(tbl.occurs)
        pre: list[str] = []
        if tbl.depending:
            n = self.tmpname("n")
            count = self.int_expr(E.Parser(E.tokenize(tbl.depending)).ref())
            low = tbl.occurs_min if tbl.occurs_min is not None else 0
            pre = [f"{ind}int {n} = {count};",
                   f"{ind}if ({n} < {low} || {n} > {tbl.occurs}) throw new Hole("
                   + jstr(f"SORT {d['file']}: {tbl.depending} outside {low} to {tbl.occurs} (IBM: undefined)") + ");"]  # fmt: skip
        entry = f"{self.field_expr(E.Ref(d['file']))}.at({i}, {tbl.size})"
        out = [
            *pre,
            f"{ind}Sort {var} = new Sort({jstr(d['file'])}, {tbl.size}, {_b(d['duplicates'])}, CS,"
            + (f" {coll}," if coll else ""),
        ]
        out += [f"{ind}        {k}{',' if m < len(keys) - 1 else ');'}" for m, k in enumerate(keys)]
        out += [f"{ind}for (int {i} = 1; {i} <= {n}; {i}++) {{", f"{ind}    {var}.add({entry});", f"{ind}}}",
                f"{ind}{var}.sort();",
                f"{ind}for (int {i} = 1; {i} <= {n}; {i}++) {{", f"{ind}    {entry}.putRaw({var}.next());", f"{ind}}}",
                f"{ind}Cobol.store({self.field_expr(E.Ref('SORT-RETURN'))}, BigDecimal.ZERO, false, CS);"]  # fmt: skip
        return out

    def procedure_range(self, rng: tuple, ind: str) -> list[str]:
        """An INPUT / OUTPUT PROCEDURE: run as PERFORM name [THRU name] runs it (a section: its paragraphs)."""
        t, thru = rng
        if t not in self.para_index or (thru is not None and thru not in self.para_index):
            raise Untranslatable(f"PROCEDURE {t}{' THRU ' + thru if thru else ''}: undeclared paragraph")
        if thru is None and self.p.proc.paragraphs[self.para_index[t]].section == t:
            sec = [i for i, p in enumerate(self.p.proc.paragraphs) if p.section == t]
            return self.perform_call(sec[0], sec[-1], ind)
        return self.perform_call(self.para_index[t], self.para_index[thru or t], ind)

    def sort(self, s: S.Stmt, ind: str) -> list[str]:
        """SORT / MERGE: a Sort over the SD's records, filled from the USING files or the INPUT PROCEDURE's RELEASEs,
        ordered, then emptied into the GIVING files or by the OUTPUT PROCEDURE's RETURNs; SORT-RETURN 0."""
        d, verb = s.data, s.kind
        if d["table"]:
            return self.sort_table(d, ind)
        sd = self.sort_file(d["file"])
        var = f"sort_{jname(sd.select)}"
        coll = self.collating(verb, d["collating"] or self.program_collating)
        keys = []
        for ref, asc in d["keys"]:
            it = self.resolve(ref)
            top = it
            while top.parent is not None:
                top = top.parent
            if it.section != "FILE" or top.fd != sd.fd:
                raise Untranslatable(f"{verb} KEY {ref.name}: not in a record of {sd.fd}")
            if _occurs_chain(it) or it.depending:
                raise Untranslatable(f"{verb} KEY {ref.name}: under an OCCURS")
            if sd.sort_min_length is not None and it.offset + it.size > sd.sort_min_length:
                # IBM: a key lies within every record of the sort; past a shorter record's end it names no byte
                raise Untranslatable(f"{verb} KEY {ref.name}: past the end of the shortest record of {sd.fd} "
                                     f"({sd.sort_min_length} bytes): not modelled")  # fmt: skip
            if coll and it.category != "NUMERIC" and not _text_item(it):
                # the alphabet orders characters: a packed, binary or zoned byte is no character of the data's
                # code page (on z/OS its byte is the same in ASCII and EBCDIC; a character's is not)
                raise Untranslatable(f"{verb} KEY {ref.name}: holds numeric or national items, under COLLATING "
                                     f"SEQUENCE {d['collating'] or self.program_collating}: not modelled")  # fmt: skip
            keys.append(f"new Sort.Key(r -> {self.factory(it, 'r', str(it.offset))}, {_b(asc)})")
        out = [
            f"{ind}{var} = new Sort({jstr(sd.fd or sd.select)}, {sd.sort_length}, {_b(d['duplicates'])}, CS,"
            + (f" {coll}," if coll else "")
        ]
        out += [f"{ind}        {k}{',' if n < len(keys) - 1 else ');'}" for n, k in enumerate(keys)]
        if d["input"] is not None:
            out += self.procedure_range(d["input"], ind)
        for n, name in enumerate(d["using"]):
            if n and verb == "MERGE":
                out.append(f"{ind}{var}.nextInput();")
            out += self.using_file(verb, var, sd, name, ind)
        out.append(f"{ind}{var}.{'sort' if verb == 'SORT' else 'merge'}();")
        if d["output"] is not None:
            out += self.procedure_range(d["output"], ind)
        for name in d["giving"]:
            out += self.giving_file(verb, var, sd, name, ind)
            if any(self.p.files[u].varying is not None for u in d["using"] if u in self.p.files):
                raise Untranslatable(f"{verb} GIVING {name}: records of a RECORD VARYING USING file (IBM writes each at "
                                     f"its own length; a fixed file receives them padded by the oracle): not modelled")  # fmt: skip
        out.append(f"{ind}{var} = null;")
        out.append(f"{ind}Sort.finished({self.field_expr(E.Ref('SORT-RETURN'))}, CS);")
        return out

    def collating(self, verb: str, name: str | None) -> str | None:
        """The SORT / MERGE's COLLATING SEQUENCE (or PROGRAM COLLATING SEQUENCE) alphabet as a Sort.Collating, or None
        for the data's byte order: NATIVE (register D1), STANDARD-1 / STANDARD-2 (ASCII / ISO 646, which the
        harness's ISO-8859-1 data is in byte order). EBCDIC and a literal alphabet (literals, THRU, ALSO, SPACE /
        ZERO / QUOTE) are modelled; an ordinal (a numeric literal names a code of the native set: EBCDIC on z/OS),
        HIGH-VALUE / LOW-VALUE and anything else are refused by name."""
        if name is None:
            return None
        defn = self.alphabets.get(name) or []
        kind = defn[0] if defn else "no ALPHABET"
        what = f"{verb} COLLATING SEQUENCE {name}"
        if kind in ("NATIVE", "STANDARD-1", "STANDARD-2"):
            return None
        if kind == "EBCDIC":
            return f"Sort.Collating.ebcdic({jstr(name)}, CS)"
        if not (kind[0] in "'\"" or kind in ("SPACE", "SPACES", "ZERO", "ZEROS", "ZEROES", "QUOTE", "QUOTES")):
            raise Untranslatable(f"{what} ({kind}): not modelled")
        figurative = {"SPACE": " ", "SPACES": " ", "ZERO": "0", "ZEROS": "0", "ZEROES": "0", "QUOTE": '"',
                      "QUOTES": '"'}  # fmt: skip

        def chars(t: str) -> str:
            if t[0] in "'\"":
                return t[1:-1].replace(t[0] * 2, t[0])
            if t in figurative:
                return figurative[t]
            raise Untranslatable(f"{what}: {t} in the alphabet (an ordinal names a code of the native set, EBCDIC on "
                                 f"z/OS; HIGH-VALUE / LOW-VALUE): not modelled")  # fmt: skip

        entries, i = [], 0
        while i < len(defn):
            first = chars(defn[i])
            if not first:
                raise Untranslatable(f"{what}: an empty literal")
            i += 1
            if i < len(defn) and defn[i] in ("THRU", "THROUGH"):
                last = chars(defn[i + 1]) if i + 1 < len(defn) else ""
                if len(first) != 1 or len(last) != 1:
                    raise Untranslatable(f"{what}: THRU between literals of one character only")
                entries.append("T" + first + last)
                i += 2
                continue
            group = first
            while i < len(defn) and defn[i] == "ALSO":
                also = chars(defn[i + 1]) if i + 1 < len(defn) else ""
                if len(first) != 1 or len(also) != 1:
                    raise Untranslatable(f"{what}: ALSO between literals of one character only")
                group += also
                i += 2
            entries += ["A" + group] if len(group) == 1 or len(first) == 1 else ["A" + c for c in group]
        if not entries:
            raise Untranslatable(f"{what}: an empty alphabet")
        return f"Sort.Collating.alphabet({jstr(name)}, CS, {', '.join(jstr(e) for e in entries)})"

    def _sort_io_file(self, verb: str, sd: FileDef, name: str, using: bool) -> tuple[FileDef, L.Item]:
        """A USING / GIVING file and its record (checked present, so callers get it as a non-optional Item)."""
        fd = self.p.files.get(name)
        if fd is None or fd.sort:
            raise Untranslatable(f"{verb} USING / GIVING {name}: no such file")
        if fd.handle is None:
            raise Untranslatable(f"{name}: {fd.why}")
        if fd.record is None:
            raise Untranslatable(f"{verb} USING / GIVING {name}: no record")
        lo, hi = sd.sort_min_length or 0, sd.sort_length or 0
        if fd.varying is not None:
            lengths = (fd.varying["min"], fd.varying["max"])
            if not using:
                raise Untranslatable(f"{verb} GIVING {name}: a RECORD VARYING file (IBM writes each record at its own "
                                     f"length; the oracle writes an empty file): not modelled")  # fmt: skip
            if lengths[1] != fd.record.size or lengths[0] is None or not lo <= lengths[0]:
                raise Untranslatable(f"{verb} USING {name}: RECORD VARYING {lengths[0]} TO {lengths[1]} over a "
                                     f"{fd.record.size}-byte record, outside the sort file's {lo}..{hi}, or not "
                                     f"FROM m TO n filling the record: not modelled")  # fmt: skip
        elif not lo <= fd.record.size <= hi:
            # IBM: a USING / GIVING record is no shorter than the SD's shortest record nor longer than its longest
            raise Untranslatable(f"{verb} USING / GIVING {name}: records of {fd.record.size} bytes, outside the sort "
                                 f"file's {lo}..{hi}: not modelled")  # fmt: skip
        self.check_record_bytes(fd.record, f"{verb} USING / GIVING {name}")
        return fd, fd.record

    def using_file(self, verb: str, var: str, sd: FileDef, name: str, ind: str) -> list[str]:
        """USING: the file opened, every record read into the sort, closed. Its FILE STATUS item is left as it was:
        GnuCOBOL's implicit I/O does not set it (and IBM's depends on FASTSRT: register F4)."""
        fd, record = self._sort_io_file(verb, sd, name, True)
        v, rec, st, what = jname(fd.select), self.ids[id(record)], self.tmpname("st"), f"{verb} USING {name}"
        # a RECORD VARYING file's DEPENDING ON item holds each record's length as it is read (the oracle's implicit
        # READ sets it; IBM does not say): the port follows it
        dep = []
        if fd.varying is not None:
            length = f"java.math.BigDecimal.valueOf({v}.lastLength())"
            dep.append(f"{ind}    {self.move_count(length, E.Ref(fd.varying['depending']))}")
        return [f'{ind}String {st} = {v}.open("INPUT");',
                f'{ind}Sort.expect({st}, {jstr(what + ": OPEN")}, "00");',
                f"{ind}while (true) {{", f"{ind}    {st} = {v}.readNext();",
                f'{ind}    if ({st}.equals("10")) {{', f"{ind}        break;", f"{ind}    }}",
                f'{ind}    Sort.expect({st}, {jstr(what + ": READ")}, "00");', *dep, f"{ind}    {var}.add({rec});", f"{ind}}}",
                f"{ind}{st} = {v}.close();",
                f'{ind}Sort.expect({st}, {jstr(what + ": CLOSE")}, "00");']  # fmt: skip

    def giving_file(self, verb: str, var: str, sd: FileDef, name: str, ind: str) -> list[str]:
        """GIVING: the file opened OUTPUT, every record in order written from its record area, closed (its FILE
        STATUS left as it was, as USING)."""
        fd, record = self._sort_io_file(verb, sd, name, False)
        v, rec, st, what = jname(fd.select), self.ids[id(record)], self.tmpname("st"), f"{verb} GIVING {name}"
        r = self.tmpname("r")
        return [f"{ind}{var}.rewind({record.size});", f'{ind}String {st} = {v}.open("OUTPUT");',
                f'{ind}Sort.expect({st}, {jstr(what + ": OPEN")}, "00");',
                f"{ind}for (byte[] {r} = {var}.next(); {r} != null; {r} = {var}.next()) {{",
                f"{ind}    {rec}.putRaw({r});", f"{ind}    {st} = {v}.write({record.size});",
                f'{ind}    Sort.expect({st}, {jstr(what + ": WRITE")}, "00");',
                f"{ind}}}", f"{ind}{st} = {v}.close();",
                f'{ind}Sort.expect({st}, {jstr(what + ": CLOSE")}, "00");']  # fmt: skip

    def release_return(self, s: S.Stmt, ind: str) -> list[str]:
        """RELEASE record [FROM x]: (MOVE x TO record) the record into the active sort. RETURN file [INTO x]: the
        next record into the SD record area ([MOVE it TO x]); AT END when none is left."""
        if s.kind == "RELEASE":
            it = self.resolve(s.data["record"])
            sd = self.sort_file(it.fd or "")
            if it.parent is not None or it.size > (sd.sort_length or 0):
                raise Untranslatable(f"RELEASE {it.name}: not a record of the sort file")
            var = f"sort_{jname(sd.select)}"
            out = [ind + self.move(s.data["from"], s.data["record"])] if s.data["from"] is not None else []
            what = jstr(f"RELEASE {it.name} outside an input procedure")
            reg = self.field_expr(E.Ref("SORT-RETURN"))
            return [*out, f"{ind}Sort.active({var}, {what}).release({self.field_expr(s.data['record'])}, {reg}, CS);"]
        sd = self.sort_file(s.data["file"])
        self.check_record_bytes(sd.record, f"RETURN {sd.select}")
        var, rec, st = f"sort_{jname(sd.select)}", self.ids[id(sd.record)], self.tmpname("st")
        what = jstr(f"RETURN {s.data['file']} outside an output procedure")
        reg = self.field_expr(E.Ref("SORT-RETURN"))
        out = [f'{ind}String {st} = Sort.active({var}, {what}).returnInto({rec}, {reg}, CS) ? "00" : "10";']
        if s.data["into"] is not None:
            out += [f'{ind}if ({st}.equals("00")) {{',
                    f"{ind}    {var}.returnInto({rec}, {self.field_expr(s.data['into'])});",
                    f"{ind}}}"]  # fmt: skip
        return out + self.io_phrases(s, st, ind, at_end="10", invalid=())

    def typed_store(self, target: E.Ref) -> tuple | None:
        """#10822: the lifted item an I/O statement's runtime value (status, slot number, record length) may be
        assigned to as it is: (kind, Java name, item); None for a byte item or a view's. A group member is noted:
        after_statement demotes it when the same statement writes its group's bytes."""
        lt = self.lift(target)
        if lt is None or self._family_of(lt[2]) is not None:
            return None
        self.io_typed.add(id(lt[2]))
        return lt

    def status(self, fd: FileDef, st: str, ind: str) -> list[str]:
        if fd.status is None:
            return []
        target = E.Ref(fd.status[0], fd.status[1:])
        lt = self.typed_store(target)
        if lt is not None and lt[0] == "X":  # #10822: a typed text item takes the status as it is
            _, name, it = lt
            return [f"{ind}{name} = {st};" if it.size == 2 else f"{ind}{name} = Cobol.fit({st}, {it.size});"]
        return [ind + self.move_text(st, target)]

    def move_count(self, value: str, target: E.Ref) -> str:
        """#10822: a number the runtime counts (a RELATIVE KEY slot, a record's length) MOVEd to its item: a typed
        number stores it (the high-order digits lost as a MOVE loses them), any other item takes the MOVE."""
        lt = self.typed_store(target)
        if lt is not None and lt[0] in ("NUM", "BIN") and not lt[2].p_scaled:
            return self.store_into(target, value, False)
        return self.move_text(value, target)

    def unhandled_io(self, fd: FileDef, s: S.Stmt, st: str, ind: str, at_end: tuple, invalid: tuple) -> list[str]:
        """A READ / WRITE / REWRITE that fails on a file with no FILE STATUS, no phrase for that condition and no
        USE declarative (the det parser has none) is a run-time error on IBM (Enterprise COBOL for z/OS Language
        Reference, "Error handling for input-output": the program abends); ignoring the status would carry on and end
        RETURN-CODE 0. The port stops by name instead (#4268). INVALID KEY is the 21-24 group, handled only when the
        statement carries the phrase; a READ's end-of-file 10 is left as it was (a sibling gap)."""
        if fd.status is not None:
            return []
        ok = list(at_end)
        if "INVALID-KEY" in s.phrases:
            ok += invalid
        test = "".join(f" && !{st}.equals({jstr(c)})" for c in ok)
        what = f"{s.kind} {fd.select}: FILE STATUS "
        return [f'{ind}if (!{st}.startsWith("0"){test}) throw new Hole(' + jstr(what) + f' + {st} + " with no FILE STATUS, '
                'handling phrase or declarative: IBM abends (not modelled)");']  # fmt: skip

    def move_text(self, java: str, target: E.Ref) -> str:
        return f"Cobol.move({java}, {self.field_expr(target)}, CS);"

    def io_phrases(self, s: S.Stmt, st: str, ind: str, at_end, invalid) -> list[str]:
        out = []
        if at_end and "AT-END" in s.phrases:
            out += [
                f"{ind}if ({st}.equals({jstr(at_end)})) {{",
                *self.block(s.phrases["AT-END"], ind + "    "),
                f"{ind}}}",
            ]
        if at_end and "NOT-AT-END" in s.phrases:
            out += [
                f'{ind}if ({st}.startsWith("0")) {{',
                *self.block(s.phrases["NOT-AT-END"], ind + "    "),
                f"{ind}}}",
            ]
        if "INVALID-KEY" in s.phrases:
            test = " || ".join(f"{st}.equals({jstr(c)})" for c in invalid)
            out += [f"{ind}if ({test}) {{", *self.block(s.phrases["INVALID-KEY"], ind + "    "), f"{ind}}}"]
        if "NOT-INVALID-KEY" in s.phrases:
            out += [
                f'{ind}if ({st}.startsWith("0")) {{',
                *self.block(s.phrases["NOT-INVALID-KEY"], ind + "    "),
                f"{ind}}}",
            ]
        return [IO_DONE, *out] if out else out

    def tmpname(self, base: str) -> str:
        self.tmp += 1
        return f"{base}{self.tmp}"


FIG_CHAR = {"SPACES": " ", "ZEROS": "0", "QUOTES": '"', "LOW": "\x00", "HIGH": "\xff"}


JAVA_RESERVED = {"abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const",
                 "continue", "default", "do", "double", "else", "enum", "extends", "final", "finally", "float", "for",
                 "goto", "if", "implements", "import", "instanceof", "int", "interface", "long", "native", "new",
                 "package", "private", "protected", "public", "return", "short", "static", "strictfp", "super",
                 "switch", "synchronized", "this", "throw", "throws", "transient", "try", "void", "volatile", "while",
                 "true", "false", "null", "var", "record", "yield"}  # fmt: skip
# the service's own members a paragraph method must not shadow
METHODS_TAKEN = {"initialState", "perform", "run", "runTask", "runBatch", "runProgram", "handleCall", "handleTransaction", "handleLink", "lastLinkBytes",
                 "store", "condition", "paragraph", "dd", "cx", "task", "files", "datasets", "clock", "handlers",
                 "stores", "heldKey", "caBack", "resetPerform", "enterPerform", "exitPerform", "fields0", "fields1", "fields2", "fields3"}  # fmt: skip


# proto `initcall`: the fewest statements of an INITIALIZE worth a method, and the marks around them
INIT_CALL_LINES = 5
INIT_BEGIN = "\x00INITCALL:"
INIT_END = "\x00INITDONE\x00"
JSON_TABLE_LEAVES = 256  # #7524: the most items and table elements one JSON GENERATE statement is expanded to
COMP5_BYTES = "COMP-5 is little-endian on the oracle, big-endian on z/OS: oracle_assumptions.md C7"
FLOAT_BYTES = "IBM hexadecimal floating point on z/OS, IEEE on the oracle: oracle_assumptions.md C6"
# Owner decision 2026-10-27 (#5867, register C6): in these programs a COMPUTE whose expression holds `**` or FUNCTION
# ANNUITY is IEEE 754 binary64 throughout (DBB EPSMPMT's payment formula). IBM documents neither routine bit for bit; the
# ASSUMED HFP power (#4702) still governs every other program.
IEEE_BINARY64_PROGRAMS = frozenset({"EPSMPMT"})


def camel(cobol: str) -> str:
    """ACCT-CURR-BAL -> acctCurrBal; 1000-CARDFILE-GET-NEXT -> 1000CardfileGetNext (callers prefix a digit)."""
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", cobol) if p]
    if not parts:
        return "x"
    return parts[0].lower() + "".join(p[:1].upper() + p[1:].lower() for p in parts[1:])


def legal_ident(base: str, prefix: str) -> str:
    """#7375: a Java identifier cannot start with a digit (COBOL names may: 50702-MESSAGE); prefix it."""
    return base if base[:1].isalpha() else prefix + base[:1].upper() + base[1:]


def _replacing_category(it: L.Item) -> str:
    """#4892: the INITIALIZE REPLACING category of an elementary item (an internal float is of the numeric category)."""
    return "NUMERIC" if it.category == "FLOAT" else it.category


def _fig(kind: str) -> str:
    """The runtime's Figurative constant for a figurative of the AST."""
    return {"LOW": "LOW_VALUES", "HIGH": "HIGH_VALUES"}.get(kind, kind)


def _ancestors(it: L.Item) -> list[str]:
    out = []
    a = it.parent
    while a is not None:
        out.append(a.name)
        a = a.parent
    return out


def _text_item(it: L.Item) -> bool:
    """Every elementary item of `it` (itself, or a group's) holds characters: alphanumeric, alphabetic or edited,
    USAGE DISPLAY, not national / DBCS."""
    if it.children:
        return all(_text_item(c) for c in it.children)
    return (it.usage == "DISPLAY" and not it.symbols() & set("NG")
            and it.category in ("ALPHANUMERIC", "ALPHABETIC", "NUMERIC-EDITED", "ALPHANUMERIC-EDITED"))  # fmt: skip


def _unsigned_zoned(it: L.Item) -> bool:
    """An unsigned zoned decimal item (USAGE DISPLAY): its bytes are digit characters, as an alphanumeric item's."""
    return not it.children and it.category == "NUMERIC" and it.usage == "DISPLAY" and "S" not in it.symbols()


def _may_nan(e) -> bool:
    """An expression whose value can be libcob's NaN at run time (#4655): a division (a zero divisor), an exponent
    (no finite result), or an operation on one. A function's value never is (cob_intr_binop gives 0)."""
    if isinstance(e, E.Bin):
        return e.op in ("/", "**") or _may_nan(e.left) or _may_nan(e.right)
    if isinstance(e, E.Neg):
        return _may_nan(e.operand)
    return False


def _raises_size(e) -> bool:
    """An expression that can raise libcob's size error (#4655): a division or an exponent anywhere, a function's
    arguments included (FUNCTION MOD / REM by zero give 0 and raise nothing)."""
    if isinstance(e, E.Bin):
        return e.op in ("/", "**") or _raises_size(e.left) or _raises_size(e.right)
    if isinstance(e, E.Neg):
        return _raises_size(e.operand)
    if isinstance(e, E.Func):
        return any(_raises_size(a) for a in e.args if not isinstance(a, tuple))
    return False


def _fits_int_literal(v: Decimal) -> bool:
    """cb_fits_int of a numeric literal: no decimal places as written (3.0 has one), within a C int."""
    exponent = v.as_tuple().exponent
    return isinstance(exponent, int) and exponent >= 0 and -(2**31) <= v <= 2**31 - 1


def _b(v: bool) -> str:
    return "true" if v else "false"


def _camel(name: str) -> str:
    parts = name.lower().split("-")
    return parts[0] + "".join(p.title() for p in parts[1:])


def _comment(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace(WIDE, "?")).strip()[:150].replace("*/", "* /")


# #4272 (docs/language_status/oracle_assumptions.md D4): no single-byte code page holds the character, so the literal's
# bytes and length are what the source's transfer to the compiler made of it, not what COBOL says
WIDE_WHY = ("an alphanumeric literal holds a character beyond the single-byte code page (national / DBCS text in the "
            "source): its bytes and length depend on how the source reached the compiler")  # fmt: skip


def _holds_wide(s: S.Stmt) -> bool:
    """Whether the statement's own text or parts (not the statements nested in it: each is its own hole) hold a
    PROCEDURE DIVISION literal's wide character (source.WIDE). An EVALUATE's WHEN conditions are its own."""
    return _wide_in((s.text, s.data, [cond for cond, _ in s.whens]))


def _wide_in(x: Any) -> bool:
    if isinstance(x, str):
        return WIDE in x
    if isinstance(x, S.Stmt):  # a nested statement is translated (or refused) on its own
        return False
    if isinstance(x, dict):
        return any(_wide_in(k) or _wide_in(v) for k, v in x.items())
    if isinstance(x, (list, tuple, set, frozenset)):
        return any(_wide_in(v) for v in x)
    if hasattr(x, "__dataclass_fields__"):
        return any(_wide_in(getattr(x, f)) for f in x.__dataclass_fields__)
    return False
