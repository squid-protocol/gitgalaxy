# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Apollo Guidance Computer source syntax: opcodes, labels, calls and routine ends (epic #9972).

An AGC listing line is `LABEL <tab> OPCODE <tab> OPERAND # comment`, the label in column 1. Code runs in two
languages. BASIC code is the machine's own instructions, one per line with its operand (`TC NOVAC`). INTERPRETIVE
code (entered by `TC INTPRET`, left by `EXIT`) is a virtual machine for vector arithmetic: a line holds one or two
operations and their operands follow, one per line, in order::

    KEPLERN     SETPD   BOV             # two operations ...
                        0               # ... SETPD's operand
                        +1              # ... BOV's branch target
                STCALL  MARKTIME        # a store form carries its first operand on the line
                        SETINTG         # ... and STCALL's call target follows

Read 1 of the Apollo-11 review (#9972) found the engine blind to most of this: #9965 (label syntax), #9966 (opcode
set), #9967 (routine ends), #9968-#9970 (calls). This module is the one place that knowledge lives; the
agc_assembly rules and the detector's label slicer use it.
"""

from __future__ import annotations

import re

# Basic and extended machine instructions, plus the assembler's implied-address spellings (yaYUL).
BASIC_OPCODES = frozenset(
    {
        *("TC", "TCR", "TCF", "CCS", "-CCS", "DAS", "LXCH", "INCR", "ADS", "CA", "CAE", "CAF", "CS", "INDEX", "NDX"),
        *("RESUME", "DXCH", "TS", "XCH", "AD", "MASK", "MSK", "RETURN", "RELINT", "INHINT", "EXTEND", "NOOP"),
        *("XXALQ", "XLQ", "OVSK", "TCAA", "DOUBLE", "DDOUBL", "COM", "ZL", "ZQ", "DTCF", "DTCB", "SQUARE"),
        *("READ", "WRITE", "RAND", "WAND", "ROR", "WOR", "RXOR", "EDRUPT", "DV", "BZF", "MSU", "QXCH", "AUG"),
        *("DIM", "DCA", "DCS", "DCOM", "SU", "BZMF", "MP", "MULT"),
        # Kept from the pre-#9966 list (#857 pinned them): not in the Block II set, harmless to accept.
        *("BMI", "BVBZ"),
    }
)

# Interpretive operations -> how many operand lines follow, and what each one is.
#   "call"     -- the operand is a routine the interpreter calls (returns by RVQ)
#   "transfer" -- the operand is a branch target
#   "data"     -- any other operand (an address, a constant, a flag, a push-down offset)
_CALL = ("call",)
_JUMP = ("transfer",)
_ONE = ("data",)
_FLAG_JUMP = ("data", "transfer")  # BON flag / target
_TWO = ("data", "address")  # SSP cell / value: a label value is an address stored for a later GOTO
_NONE: tuple[str, ...] = ()
INTERPRETIVE_OPERANDS: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(("CALL", "RTB", "CALRB", "ITC"), _CALL),
    **dict.fromkeys(("GOTO", "BHIZ", "BMN", "BOV", "BOVB", "BPL", "BZE"), _JUMP),
    # computed GO TO / CALL: the index, then the address table they go through (ORBITAL_INTEGRATION `DMP CGOTO`
    # / -1/12 / MPAC / DIFEQTAB); the table's CADRs name the real targets
    "CGOTO": ("data", "transfer"),
    "CCALL": ("data", "call"),
    **dict.fromkeys(("BOF", "BOFF", "BOFCLR", "BOFINV", "BOFSET", "BON", "BONCLR", "BONINV"), _FLAG_JUMP),
    **dict.fromkeys(("BONSET", "CLRGO", "INVGO", "SETGO"), _FLAG_JUMP),
    **dict.fromkeys(("TIX",), _JUMP),
    **dict.fromkeys(
        (
            *("DLOAD", "TLOAD", "SLOAD", "VLOAD", "PDDL", "PDVL", "SETPD", "DAD", "DSU", "BDSU", "DMP", "DMPR"),
            *("DDV", "BDDV", "SIGN", "VAD", "VSU", "BVSU", "VXSC", "V/SC", "VXV", "VXM", "MXV", "DOT", "VPROJ"),
            *("NORM", "SL", "SR", "SLR", "SRR", "VSL", "VSR", "SET", "CLEAR", "CLR", "INVERT", "INV"),
            *("AXC", "AXT", "LXA", "LXC", "SXA", "XAD", "XSU", "XCHX", "INCR", "STQ"),
            # checked against the interpreter's own op tables (Luminary INTERPRETER INDJUMP/MISCJUMP/UNAJUMP)
            *("TAD", "ITA"),
        ),
        _ONE,
    ),
    # SSP stores a constant: its address, then the value (CONIC_SUBROUTINES `SSP CALL / GEOMSGN / 37777 / GEOM`).
    "SSP": _TWO,
    **dict.fromkeys(
        (
            *("ABS", "ABVAL", "ACOS", "ARCCOS", "ASIN", "ARCSIN", "COS", "COSINE", "SIN", "SINE", "DCOMP", "DSQ"),
            *("ROUND", "SQRT", "UNIT", "VCOMP", "VDEF", "VSQ", "PUSH", "EXIT", "RVQ", "STADR"),
        ),
        _NONE,
    ),
}
# Store forms: their first operand is written on the operation's own line; these follow on the next lines.
# STQ is not one: it pairs like any operation (`STQ CALL`, `STQ SETPD`) and its operand is on the next line.
STORE_FORMS: dict[str, tuple[str, ...]] = {
    "STORE": _NONE,
    "STODL": _ONE,
    "STOVL": _ONE,
    "STCALL": _CALL,
}
# Numbered shifts (`SR1`, `VSL4`, `SL2R`) carry their count in the name: no operand.
_NUMBERED_SHIFT = re.compile(r"^V?S[LR]\d+R?$")


def _base(token: str) -> str:
    """`TIX,2` -> `TIX`, `VLOAD*` -> `VLOAD`, `SL*` -> `SL`."""
    return token.split(",", 1)[0].rstrip("*")


def interpretive_operands(token: str) -> tuple[str, ...] | None:
    """The operand kinds of interpretive operation `token`, or None when it is not one."""
    base = _base(token)
    if base in INTERPRETIVE_OPERANDS:
        return INTERPRETIVE_OPERANDS[base]
    if _NUMBERED_SHIFT.match(base):
        return _NONE
    return None


INTERPRETIVE_OPCODES = frozenset(INTERPRETIVE_OPERANDS) | frozenset(STORE_FORMS)

# Assembler directives and data words: they reserve or name storage, they do not run.
DATA_PSEUDO_OPS = frozenset(
    {
        *("OCT", "OCTAL", "DEC", "2DEC", "DEC*", "2DEC*", "2OCT", "ADRES", "CADR", "FCADR", "ECADR", "GENADR"),
        *("2CADR", "2FCADR", "2BCADR", "BBCON", "BBCON*", "REMADR", "DNCHAN", "DNPTR", "MM", "VN", "NV"),
        *("1DNADR", "2DNADR", "3DNADR", "4DNADR", "5DNADR", "6DNADR", "-1DNADR", "-2DNADR", "-3DNADR"),
        *("-4DNADR", "-5DNADR", "-6DNADR", "EQUALS", "=", "=MINUS", "=ECADR", "ERASE", "SETLOC", "BANK", "BLOCK"),
        *("COUNT", "COUNT*", "EBANK=", "SBANK=", "MEMORY", "SUBRO", "CHECK=", "BNKSUM", "-GENADR", "-2CADR", "-CADR"),
    }
)

# Assembler directives: they emit no word, so an interpretive operand queue runs on across them.
_DIRECTIVES = frozenset({"SETLOC", "BANK", "BLOCK", "COUNT", "COUNT*", "EBANK=", "SBANK=", "MEMORY", "SUBRO", "BNKSUM"})
# Constant words that can stand as an interpretive operand.
OPERAND_WORDS = DATA_PSEUDO_OPS - _DIRECTIVES - {"EQUALS", "=", "=MINUS", "=ECADR", "ERASE", "CHECK="}

# A dispatch helper takes its real target from the address constant written after the `TC` (#9970):
# `TC BANKCALL` / `CADR P40AUTO`, `TC WAITLIST` / `EBANK= X` / `2CADR TASK`.
DISPATCH_HELPERS = frozenset(
    {
        *("BANKCALL", "IBNKCALL", "POSTJUMP", "ISWCALL", "SWCALL", "BANKJUMP", "WAITLIST", "LONGCALL"),
        *("TWIDDLE", "NOVAC", "FINDVAC", "SPVAC", "KILLTASK"),
        # `TC USPRCADR` / `CADR COSINE`: interpretive code run from basic code, back to L+2 (INTER-BANK_COMMUNICATION)
        "USPRCADR",
    }
)
_TARGET_WORDS = frozenset({"CADR", "2CADR", "ADRES", "GENADR", "FCADR", "2FCADR", "2BCADR"})
_BANK_LINES = frozenset({"EBANK=", "SBANK="})

# Every opcode a routine may begin on (#9966): the whole basic and interpretive sets.
ROUTINE_OPCODES = BASIC_OPCODES | INTERPRETIVE_OPCODES

# A label (#9965): the assembler's column-1 token -- letters, digits and `_ + - / . * = ?`. A pure signed number in
# column 1 (`-1`, `+2`) is a location offset, not a label.
# `'`: Luminary's COUNT'EM; `,()`: STORE,1, S40.2,3, R10,R11, BOV(B), MU(P) (blind batch 3)
LABEL_CHARS = r"[A-Za-z0-9_+\-/.*=?',()&]"  # `TSL&TCQ`, `BITS4&5` (Luminary FINDCDUW, constants)
_LABEL_TOKEN = re.compile(rf"^{LABEL_CHARS}+$")
_NUMBER = re.compile(r"^[+-]?\d+D?$")
_INDEX_SUFFIX = re.compile(r",[12]$")
# Register and memory-cell operands that a `TC` returns through rather than calls (#9968).
RETURN_REGISTERS = frozenset({"A", "L", "Q", "Z"})


def _opcode_alternation() -> str:
    # Longest first so `TCF` is tried before `TC`; `re.escape` for `V/SC`.
    return "|".join(re.escape(op) for op in sorted(ROUTINE_OPCODES, key=lambda s: (-len(s), s)))


def func_start_pattern() -> str:
    """`func_start`: a column-1 label followed, on the same line, by an instruction (never data).

    A bare `LABEL EQUALS` names the next word, so it starts a routine when the next code line is an unlabelled
    instruction (Comanche UPDATE_PROGRAM :480 `UPOUT EQUALS` / `TC INTWAKEU`).
    """
    instruction = rf"(?:{_opcode_alternation()}|V?S[LR]\d+R?)(?:,[12])?\*?(?=[ \t#]|$)"
    return (
        rf"^(?![+-]?\d+[ \t])({LABEL_CHARS}+)"
        # numbered shifts (`DHOOKYQ7 SR1 DDV`) carry their count in the name, so they are matched by shape
        rf"(?=[ \t]+{instruction}"
        rf"|[ \t]+(?:EQUALS|=)[ \t]*(?:#[^\n]*)?\n(?:[ \t]*(?:#[^\n]*)?\n)*[ \t]+{instruction})"
    )


def _fields(line: str) -> tuple[str | None, list[str]]:
    """(label or None, the remaining whitespace-separated tokens) of one line, comment removed."""
    code = line.split("#", 1)[0].rstrip()
    if not code.strip():
        return None, []
    tokens = code.split()
    if code[0] not in " \t":
        return tokens[0], tokens[1:]
    # ` +2  TC POODOO1` (Luminary WAITLIST :562): a location offset written after a blank is still the label
    # field, not the operation.
    # The same for a data word: Comanche TVCRESTARTS :249 `\t+1\tGENADR\tEXECCOPY +1`, a restart table.
    if len(tokens) > 1 and _NUMBER.match(tokens[0]) and _base(tokens[1]) in ROUTINE_OPCODES | DATA_PSEUDO_OPS:
        return tokens[0], tokens[1:]
    return None, tokens


def is_name(token: str) -> bool:
    """Whether an operand token names a label (not a number, offset or register)."""
    return bool(_LABEL_TOKEN.match(token)) and not _NUMBER.match(token) and token not in RETURN_REGISTERS


def scan_control_flow(text: str, addresses: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(calls, transfers) named in `text`, in source order, duplicates kept.

    Calls: `TC X` (#9968: the whole label token; registers and offsets skipped), interpretive `CALL`/`STCALL`/
    `RTB`/`CALRB` with their target on a following operand line (#9969), and the address constant after a dispatch
    helper (#9970). Transfers: `TCF`/`BZF`/`BZMF X` and interpretive branches (`GOTO`, `BPL`, `BON` ...).

    `addresses` collects the labels an SSP stores as addresses, except a return point (owner ruling 2026-12-02): an
    address that is the next label below the store is where the code comes back to (`SSP QPRET / ALOADED`, then
    the jump away, then `ALOADED`), a local label of the routine, not an entry.
    """
    calls: list[str] = []
    lines = text.splitlines()
    next_label: list[str | None] = [None] * len(lines)
    if addresses is not None:
        following: str | None = None
        for i in range(len(lines) - 1, -1, -1):
            next_label[i] = following
            label = _fields(lines[i])[0]
            if label is not None and not _NUMBER.match(label):
                following = label
    transfers: list[str] = []
    pending: list[str] = []  # operand kinds still owed by the last interpretive line
    after_helper = False
    loaded = ""  # the constant the last `DCA X` loaded: `DXCH Z` then jumps to the address it holds
    for index, line in enumerate(lines):
        _label, tokens = _fields(line)
        if not tokens:
            continue
        op = _base(tokens[0])
        if after_helper:
            if op in _BANK_LINES:
                continue
            after_helper = False
            if op in _TARGET_WORDS and len(tokens) > 1 and is_name(tokens[1]):
                calls.append(tokens[1])
                continue
        if pending and op in OPERAND_WORDS:
            # an operand written as a constant word (`SSP RTB / QMAJ / FCADR P63SPOT2 / R51P63`): it fills the
            # next slot as data, and the operation's later operands still follow
            pending.pop(0)
            continue
        if pending and op in _DIRECTIVES:
            continue
        known = op in BASIC_OPCODES or op in DATA_PSEUDO_OPS or interpretive_operands(tokens[0]) is not None
        known = known or op in STORE_FORMS
        if pending and _label is None and op in BASIC_OPCODES and interpretive_operands(tokens[0]) is None:
            # no machine instruction can stand inside interpretive code before EXIT: an operand named like one
            # (`DSU BMN / DV / V2T155`, the erasable DV) is still an operand
            known = op in STORE_FORMS
        if pending and not known:
            kind = pending.pop(0)
            if kind != "data":
                # an interpretive address may carry an index register (`GOTO / TABLE,1`): the label is before it
                tokens[0] = _INDEX_SUFFIX.sub("", tokens[0])
            if is_name(tokens[0]):
                if kind == "call":
                    calls.append(tokens[0])
                elif kind == "transfer":
                    transfers.append(tokens[0])
                elif kind == "address" and addresses is not None and next_label[index] != tokens[0]:
                    addresses.append(tokens[0])
            continue
        pending = []
        # `INCR,2` (index suffix) is the interpretive INCR; a bare `INCR` is the machine's.
        if op in BASIC_OPCODES and "," not in tokens[0]:
            target = tokens[1] if len(tokens) > 1 else ""
            # `TC SUPDXCHZ` is DXCH Z with superbank switching (Luminary EXTENDED_VERBS :950-951 `DCA V82CON`)
            jumps_through_l = (op == "DXCH" and target == "Z") or (op in ("TC", "TCR") and target == "SUPDXCHZ")
            if jumps_through_l and loaded in _ACTIVE_CONSTANTS:
                # `DCA LODNNLOC` / `DXCH Z` with `LODNNLOC 2CADR LODNNTAB`: a bank-switching call of LODNNTAB
                calls.append(_ACTIVE_CONSTANTS[loaded])
            elif op == "TCF" and target == "SUPDXCHZ" and loaded in _ACTIVE_CONSTANTS:
                # P20-P25 `DCA VB56CADR` / `TCF SUPDXCHZ`: a one-way bank-switching jump
                transfers.append(_ACTIVE_CONSTANTS[loaded])
            if op != "EXTEND":
                loaded = target if op == "DCA" else ""
            if not is_name(target):
                continue
            if op in ("TC", "TCR"):
                calls.append(target)
                after_helper = target in DISPATCH_HELPERS
            elif op in ("TCF", "BZF", "BZMF"):
                transfers.append(target)
            continue
        if op in STORE_FORMS:
            pending = list(STORE_FORMS[op])
            continue
        # Up to two interpretive operations on the line, their operands queued in order.
        for tok in tokens[:2]:
            kinds = interpretive_operands(tok)
            if kinds is None:
                break
            pending.extend(kinds)
    return calls, transfers


def scan_calls(text: str) -> list[str]:
    """The `_calls_out_scan` hook: the calls of `scan_control_flow`."""
    return scan_control_flow(text)[0]


def scan_transfers(text: str) -> list[str]:
    """The `_transfers_out` hook: the transfers of `scan_control_flow`."""
    return scan_control_flow(text)[1]


def unit_end(sandbox: str) -> int:
    """#9967: where a routine that starts at `sandbox[0]` really ends, as an offset into `sandbox`.

    `sandbox` runs from the routine's label to the next routine's. An AGC routine has no closing statement: `TC Q`
    returns from one path while another continues (a CCS skip), `EXIT` only leaves interpretive mode, and `RESUME`,
    `GOBACK` or `EXIT` may be a label's own name. So nothing inside ends it early. What does not belong to it is the
    data after its last instruction -- constant tables, `SETLOC`/`BANK` directives -- which the next label would
    otherwise inherit (PINBALL_NOUN_TABLES' GTSFIN was 5 lines of code and 680 of tables). The address constant a
    dispatch helper reads (`TC BANKCALL` / `CADR X`) is part of the call, not trailing data.
    """
    end = 0
    pos = 0
    after_helper = False
    for line in sandbox.splitlines(keepends=True):
        line_end = pos + len(line.rstrip("\r\n"))
        pos += len(line)
        label, tokens = _fields(line)
        if not tokens:
            if label is not None and end == 0:
                end = line_end
            continue
        op = _base(tokens[0])
        if after_helper and (op in _BANK_LINES or op in _TARGET_WORDS):
            end = line_end
            after_helper = op in _BANK_LINES
            continue
        after_helper = op in ("TC", "TCR") and len(tokens) > 1 and tokens[1] in DISPATCH_HELPERS
        if op not in DATA_PSEUDO_OPS:
            end = line_end
    return end if end else len(sandbox)


# --- #9971 (owner ruling 2026-12-02, option B): which labels are routines ------------------------------------------
# A routine is a label something CALLS or names as an address; a label only jumped to (TCF, BZF, interpretive GOTO,
# branches, loops) or not referenced at all is a local label inside the routine above it. Calls come from every file
# of the program (`NOVAC` is called from 34 files), so the engine builds one entry set per program directory before
# extraction (galaxyscope's pre-pass) and the `agc_program_entry` func_start filter applies it.

# Address constants: a label named here is reached by address -- a task, a job, a restart point, a dispatch target.
ADDRESS_CONSTANTS = frozenset(
    {
        "CADR",
        "2CADR",
        "ADRES",
        "GENADR",
        "FCADR",
        "2FCADR",
        "2BCADR",
        "BBCON",
        "BBCON*",
        "-2CADR",
        "-CADR",
        "-GENADR",
        "REMADR",
    }
)
_ALIASES = frozenset({"EQUALS", "="})
# The listings' formal header block: `# PROGRAM NAME: IMUOP.`, `# SUBROUTINE NAME: V89CALL`, `# PROGRAM NAMES:
# DNTMFAST, UPTMFAST`. A label it names is a declared entry even when only a jump reaches it (the T4RUPT monitors,
# entered from the interrupt's dispatch table by TCF). Free-text "ENTRY" comments are not read: too loose to check.
_HEADER_NAME = re.compile(r"^\s*#.*?\b(?:PROGRAM|SUBROUTINE|ROUTINE)\s+NAMES?\b[\s.:\-=]*(.*)", re.I)
_HEADER_TOKEN = re.compile(rf"{LABEL_CHARS}+")


def program_dir(rel_path: str) -> str:
    """The program a file belongs to: its directory, `/`-separated, `""` at the repository root."""
    rel = rel_path.replace("\\", "/")
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


def program_entries(texts) -> frozenset[str]:
    """Every name the program's files call or name as an address -- the routine entries of #9971's option B.

    Calls and dispatch-helper targets (`scan_control_flow`), every address-constant operand, and every jump whose
    target is not a label of the jumping file (a jump into another file enters it: the interrupt lead-ins'
    `TCF T4RUPTA`). An alias (`CKMDMORE = UPERROR`) passes entry-ness to the name it stands for.

    Jump tables (owner ruling 2026-12-02): a table is a labelled run of `TC`/`TCF` words that code enters by an
    indexed jump (`INDEX X` then `TCF TABLE`); every label the table names is an entry. The interpreter's opcode
    handlers (`INDJUMP`, `MISCJUMP`), the extended-verb fan (`LST2FAN`) and the landing-guidance phase tables
    (`WHATGUID`) are reached no other way.
    """
    names: set[str] = set()
    code_lines: list[list[tuple[str | None, list[str]]]] = []
    indexed: set[str] = set()
    addressed: set[str] = set()  # labels whose address an SSP stores (REENTRY_CONTROL: `SSP GOTOADDR / INITROLL`)
    aliases: dict[str, str] = {}
    declared: set[str] = set()
    every_label: set[str] = set()
    for text in texts:
        stored: list[str] = []
        calls, transfers = scan_control_flow(text, stored)
        names.update(calls)
        addressed.update(stored)
        defined: set[str] = set()
        lines: list[tuple[str | None, list[str]]] = []
        previous = ""
        for line in text.splitlines():
            header = _HEADER_NAME.match(line)
            if header:
                declared.update(t.rstrip(".,:;") for t in _HEADER_TOKEN.findall(header.group(1)))
            label, tokens = _fields(line)
            if label is not None and not _NUMBER.match(label):
                defined.add(label)
            if tokens:
                lines.append((label, tokens))
                op = _base(tokens[0])
                # `INDEX X` then the jump: `TCF TABLE`, or the interpreter's raw word `7 INDJUMP -1` (the INDEX
                # adds the op code to the word, making it `TCF INDJUMP + op`)
                jump = op in _JUMP_WORDS or _RAW_OPCODE_WORD.match(tokens[0]) is not None
                if previous == "INDEX" and jump and len(tokens) > 1 and is_name(tokens[1]):
                    indexed.add(tokens[1])
                previous = op
            if not tokens or len(tokens) < 2:
                continue
            op = _base(tokens[0])
            if op in ADDRESS_CONSTANTS and is_name(tokens[1]):
                names.add(tokens[1])
            elif op in _ALIASES and label is not None and is_name(tokens[1]):
                aliases[label] = tokens[1]
        names.update(t for t in transfers if t not in defined)
        every_label |= defined
        code_lines.append(lines)
    for lines in code_lines:
        names.update(_table_targets(lines, indexed))
    names |= declared & every_label
    names |= addressed & every_label
    for _ in range(4):  # alias chains are short; bounded
        grown = {target for alias, target in aliases.items() if alias in names} - names
        if not grown:
            break
        names |= grown
    return frozenset(names)


_JUMP_WORDS = frozenset({"TC", "TCF"})
_RAW_OPCODE_WORD = re.compile(r"^[0-7]$")


def _table_targets(lines: list[tuple[str | None, list[str]]], indexed: set[str]) -> set[str]:
    """The labels named by the jump tables in one file's code lines: runs of two or more `TC`/`TCF X` words that
    start at a label some indexed jump enters."""
    targets: set[str] = set()
    for i, (label, _tokens) in enumerate(lines):
        if label not in indexed:
            continue
        run: list[str] = []
        for _label, tokens in lines[i:]:
            if _base(tokens[0]) not in _JUMP_WORDS or len(tokens) < 2 or not is_name(tokens[1]):
                break
            run.append(tokens[1])
        if len(run) >= 2:
            targets.update(run)
    return targets


# --- calls through a two-word address constant (`DCA X` / `DXCH Z`) -------------------------------------------------
# `X 2CADR Y` holds Y's full address; loading it into A,L and exchanging into Z (the program counter) jumps to Y with
# the return address left in L, the pinball noun-table and scale-factor readers' calling sequence. The constants live
# anywhere in the program, so galaxyscope's pre-pass builds one table per program directory and each worker selects
# its file's program before extraction. With none selected (a lone file, a unit test) the file's own constants count.
_DOUBLE_ADDRESS = frozenset({"2CADR", "2FCADR", "2BCADR"})
_PROGRAM_CONSTANTS: dict[str, dict[str, str]] = {}
_ACTIVE_CONSTANTS: dict[str, str] = {}


def program_constants(texts) -> dict[str, str]:
    """`{label: target}` for every `LABEL 2CADR TARGET` line of a program's files."""
    out: dict[str, str] = {}
    for text in texts:
        for line in text.splitlines():
            label, tokens = _fields(line)
            if label is not None and len(tokens) > 1 and _base(tokens[0]) in _DOUBLE_ADDRESS and is_name(tokens[1]):
                out[label] = tokens[1]
    return out


def set_program_constants(table: dict[str, dict[str, str]]) -> None:
    """Install the scan's per-program constant tables in this (worker) process; reset on every scan."""
    global _PROGRAM_CONSTANTS, _ACTIVE_CONSTANTS
    _PROGRAM_CONSTANTS = dict(table)
    _ACTIVE_CONSTANTS = {}


def select_program(source_dir: str | None, text: str = "") -> None:
    """Use `source_dir`'s constant table for the next file, or, with no table, the constants of `text` itself."""
    global _ACTIVE_CONSTANTS
    table = _PROGRAM_CONSTANTS.get(source_dir) if source_dir is not None else None
    _ACTIVE_CONSTANTS = table if table is not None else program_constants([text])


# --- code no routine owns (owner ruling 2026-12-02: a synthetic per-file unit) ----------------------------------------
# The interrupt vectors (INTERRUPT_LEAD_INS: unlabelled words at the fixed vector addresses, each `TCF` to its
# handler), the ignition tables run through `INDEX WHICH` (BURN_BABY_BURN P12TABLE/P40TABLE, led by a data word) and
# the word before a table label (`NEWPHASE -1`) are instructions inside no routine. Their jumps would be lost, so each
# stretch of them becomes a unit of its own.


def unowned_code(code: str, owned: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """`(start, end)` offsets into `code` of each stretch of instructions outside every `owned` span.

    A stretch runs from its first instruction to its last; a column-1 label or an owned span ends it, data words and
    blank lines inside it do not. A stretch of data alone is none.
    """
    spans = sorted(owned)
    stretches: list[tuple[int, int]] = []
    first = last = -1
    pos = 0
    span_i = 0

    def close() -> None:
        nonlocal first, last
        if first >= 0:
            stretches.append((first, last))
        first = last = -1

    for line in code.splitlines(keepends=True):
        start = pos
        pos += len(line)
        while span_i < len(spans) and spans[span_i][1] <= start:
            span_i += 1
        if span_i < len(spans) and spans[span_i][0] <= start:
            close()
            continue
        label, tokens = _fields(line)
        if label is not None and not _NUMBER.match(label):
            close()
        if tokens and _base(tokens[0]) in ROUTINE_OPCODES and _base(tokens[0]) not in DATA_PSEUDO_OPS:
            if first < 0:
                first = start
            last = start + len(line.rstrip("\r\n"))
    close()
    return stretches
