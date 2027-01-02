# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import NATIONAL

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# #2503: HLASM (IBM High Level Assembler) -- full z/Architecture assembler
# source, the language bms.py's mapset macros are a dialect of. An HLASM
# statement is name field (column 1), operation field, operand field, remarks;
# continuation is a non-blank column 72 with the line resuming at column 16.
#
# The name field: an ordinary symbol -- a letter (plus @#$) then alphanumerics,
# 63 characters max (HLASM Language Reference, "Symbols"). Conditional-assembly
# statements may instead carry a sequence symbol (`.SKIP`) or a SET symbol
# (`&X`) in the name field -- the macro-directive rules widen to those.
_COMMENT_LINE = r"^\.?\*[^\n]*?"
_ID = r"[A-Z" + NATIONAL + r"a-z0-9@#$]"
_NAME = r"[A-Z" + NATIONAL + r"a-z@#$]" + _ID + r"{0,62}"
# Statement position: "column 1 name-or-nothing, then blanks" (bms.py's shape).
# The name class contains no whitespace, so `{0,63}` + `[ \t]+` partitions at
# exactly one position (no backtracking ambiguity, how_to Rule 5/14).
_STMT = r"^" + _ID + r"{0,63}[ \t]+"
# An operation field ends at blanks or end-of-line, NEVER at `=`: a keyword
# operand on a continuation line (`               WAIT=YES`) sits in statement
# position too (empty name field + column-16 indent), and only this lookahead
# keeps it from reading as a WAIT statement. `\b` cannot do this job -- it
# fires happily between `WAIT` and `=`.
_OPEND = r"(?=[ \t]|$)"
# #9422: the text after the operand field (the first blank outside quotes) is the remarks field, a comment. Owner
# 2026-11-29/30 (#2535 reversed): a keyword inside a quoted operand is not a code hit either. A statement keyword
# counts only in operation position; an operand arm walks the operand items with `_OPERANDS` -- non-blank characters
# or WHOLE quoted strings (disjoint first characters, so no backtracking blow-up), so it can never start inside a
# string, and an unclosed quote ends the walk. What anchoring cannot see -- a continuation line (column 16) that is
# the rest of a quoted string or of a remark -- hlasm's literal shield (`core/literal_shields.py::l_hlasm`) blanks.
_OPERANDS = r"^" + _ID + r"{0,63}[ \t]+[^ \t\n]+[ \t]+(?:[^ \t\n']|'[^'\n]*')*?"
# `EXEC` as an operation; one hit per statement.
_EXEC = r"^" + _ID + r"{0,63}[ \t]+EXEC\s+"


# #12170: the z/OS callable services an assembler program reaches through the CALL macro (`CALL CEEGTST,(HEAP,LEN),VL`),
# the same names cobol.py and pli.py count; `names` is an alternation of service names.
def _call(names: str) -> str:
    return _STMT + r"CALL[ \t]+(?:" + names + r")(?=[ \t,]|$)"


# A system macro whose keyword operand `key=` holds one of `values`, on the statement's first line.
def _macro_with(macro: str, key: str, values: str) -> str:
    return _STMT + macro + r"[ \t]+(?:[^ \t\n]{0,200}?,)?" + key + r"=(?:" + values + r")(?=[ \t,]|$)"


# #7063: a macro definition's prototype statement (the line after `MACRO`, any `*`/`.*` comment lines between skipped):
# `[&LAB] NAME [&PARMS]`. The macro is a unit another member reaches by writing its name, so it opens a func_start unit
# named for the prototype's operation field (the `.mac` member, or a macro defined in-file).
_PROTO_END = r"(?=[ \t]|\r?$)"
_MACRO_PROTOTYPE = (
    r"^[ \t]{1,71}MACRO[ \t]*\r?\n(?:\.?\*[^\n]*\n)*"
    r"(?:[.&]?"
    + _NAME
    + r")?[ \t]+(?!(?:MEND|MEXIT|MNOTE|COPY|AIF|AGO|ANOP|ACTR|[GL]CL[ABC]|SET[ABC])"
    + _PROTO_END
    + r")"
    r"(" + _NAME + r")" + _PROTO_END
)

# #7063, #7100: `LINK` / `XCTL` / `LOAD` / `ATTACH[X] EPLOC=field` names its program through a field, so the edge needs the constant behind it.
# An 8-byte program-name constant: `field DC CL8'NAME'` (padded) or `field DC C'NAME    '` (exactly 8 bytes).
_NAME_CONST = re.compile(
    r"^(" + _NAME + r")[ \t]+DC[ \t]+(?:CL8'([^'\n]{1,8})'(?!')|C'([^'\n]{8})'(?!'))",
    re.M | re.I,
)
_PROGRAM_NAME = re.compile(r"[A-Z" + NATIONAL + r"@#$][\w@#$]{0,7}", re.I)
_EPLOC_USE = re.compile(
    _STMT + r"(?:LINKX?|XCTLX?|LOAD|ATTACHX?)[ \t]+(?:[^ \t\n]{0,200}?,)?EPLOC=(" + _NAME + r")(?![\w@#$])",
    re.M | re.I,
)


def _eploc_callees(code: str, sats: list[Any]) -> None:
    """Add the program named by each `LINK`/`XCTL`/`LOAD`/`ATTACH EPLOC=field` to its unit's `calls_out_to` (#7063).

    The field resolves through an in-file `DC` of an 8-byte name, wherever the file defines it. A field defined more than
    once with different names, one not defined here (a COPY member, a run-time `MVC`) and `EPLOC=(reg)` add no edge."""
    if "EPLOC=" not in code.upper():
        return
    values: dict[str, str | None] = {}
    for m in _NAME_CONST.finditer(code):
        value = (m.group(2) or m.group(3)).strip()
        key = m.group(1).upper()
        ok = value if _PROGRAM_NAME.fullmatch(value) else None
        values[key] = ok if values.get(key, ok) == ok else None
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        callees = sat.setdefault("calls_out_to", [])
        qualifiers = sat.setdefault("calls_out_qualifiers", {})
        for m in _EPLOC_USE.finditer(code, start, end):
            callee = values.get(m.group(1).upper())
            if callee and callee.upper() not in {c.upper() for c in callees}:
                callees.append(callee)
                qualifiers[callee] = [""]


# #7063: an installation macro is invoked by writing its name in the operation field, so a use is a call edge to the member
# that defines it (a `.mac` member, or a `MACRO` prototype in the same file). The macro index is cross-file and a per-file
# scan cannot see it, so every operation-field name that is not a machine instruction, assembler directive or IBM system
# macro is named as a callee and the call resolver keeps only those some file's unit defines (the prototype is a unit, see
# func_start). The name field may be a symbol, a `&SET` symbol or a sequence symbol (`&LAB`, `.SKIP`).
_NOT_USER_MACRO = frozenset(
    """
    A AH AHI AL ALR AR AG AGR AGHI AFI AP AXR AE AD AW AU AEBR ADBR N NR NC NI NG NGR NIHH NILL O OR OC OI OG OGR
    X XR XC XI XG XGR S SH SL SLR SR SG SGR SP SLA SLL SRA SRL SLDL SRDL SLDA SRDA M MR MH MHI MS MSR MP MVC MVI MVN MVO
    MVZ MVCL MVCLE MVCIN D DR DP L LR LG LGR LGF LH LHI LA LAE LARL LM LMG LT LTR LTG LCR LNR LPR LNGR LPGR LCGR LB LGB LLC
    LLH LLGC LLGH LLGF LGHI LHY LY LRV LRVR IC ICM ICY ST STG STH STC STCM STM STMG STY STHY STCY STRL STCK STCKF STCKE
    CVB CVD C CR CH CHI CG CGR CGHI CL CLG CLR CLC CLI CLM CLCL CLCLE CP CS CDS CLGR CLFI CHHSI CIJ CRJ CLIJ CLRJ CIB CRB
    CLIB CLRB CLGIJ CLGRJ CGIJ CGRJ TM TMH TML TMLL TMHH TS TR TRT TRTE TRE TP ED EDMK PACK UNPK UNPKU ZAP SRP SRNM SPM
    EX EXRL B BR BE BNE BH BNH BL BNL BZ BNZ BP BNP BM BNM BO BNO BER BNER BHR BNHR BLR BNLR BZR BNZR BPR BNPR BMR BNMR
    BOR BNOR BC BCR BCT BCTR BCTG BXH BXLE BXHG BXLEG BAL BALR BAS BASR BRAS BRASL BASSM BSM BRC BRCL BRCT BRCTG BRXH BRXLE
    J JE JNE JH JNH JL JNL JZ JNZ JP JNP JM JNM JO JNO JLU NOP NOPR BRU JC JAS
    SVC SSM STNSM STOSM SPKA IPK PC PT PR TRAP2 LPSW ISK SSK RRB SIGP DIAG STIDP STPT SPT SCK SCKC STCKC TB IAC SAC SAR EAR
    LAM STAM LCTL STCTL LCTLG STCTG IPM SPM EPAR ESAR PALB IPTE
    CSECT RSECT DSECT COM START END LOCTR DC DS EQU ORG USING DROP LTORG CNOP CCW CCW0 CCW1 ENTRY EXTRN WXTRN CXD DXD
    AMODE RMODE ALIAS TITLE EJECT SPACE PRINT PUNCH REPRO ICTL ISEQ OPSYN COPY MACRO MEND MEXIT MNOTE AIF AGO ANOP ACTR
    AREAD ASPACE AINSERT SETA SETB SETC GBLA GBLB GBLC LCLA LCLB LCLC CATTR XATTR PUSH POP
    GETMAIN FREEMAIN STORAGE WTO WTOR WAIT POST ENQ DEQ ATTACH ATTACHX DETACH LOAD DELETE LINK LINKX XCTL XCTLX CALL RETURN SAVE
    OPEN CLOSE GET PUT READ WRITE CHECK POINT NOTE FIND STOW BLDL DCB DCBD DEVTYPE RDJFCB OBTAIN TRKCALC SYNADAF SYNADRLS
    TIME STIMER STIMERM TTIMER SPIE ESPIE ESTAE ESTAEX SETRP ABEND SDUMP SNAP CHAP TESTAUTH MODESET SYSEVENT RACROUTE
    RACINIT SAFCOMP IDENTIFY CVT IEFJFCBN IHAPSA IKJTCB TCB ASCB ASSB IHAASCB IHAASSB EOV PGSER PGRLSE PGFIX PGFREE
    DFHEIENT DFHEIRET DFHEISTG DFHEIEND DFHEIBLK DFHREGS DFHEIPLR DFHAID DFHBMSCA DFHMSD DFHMDI DFHMDF DFHPCT DFHPPT
    DFHFCT DFHDCT DFHTCT DFHSIT DFHTST DFHJCT DFHRCT DFHPC DFHFC DFHTC DFHKC DFHSC DFHIC DFHTD DFHTS DFHDC DFHSP
    EXEC END_EXEC YREGS REGEQU REGS ASMMREL IEABRC
    SNAPX SNAP WTL WTORX FREEPOOL GETPOOL BUILD GENCB MODCB SHOWCB TESTCB RPL ACB EXLST IDENTIFY EVENTS TCLEARQ SPLEVEL
    DYNALLOC SDUMPX SETLOCK MODEL RESERVE DEQ ENQ CALLDISP SYSSTATE IEFSSREQ CSRL CSRCESRV LOCASCB DSPSERV IARVSERV
    ALESERV AXSET ETCON ETCRE ETDES ETDIS TCBTOKEN IEAARR IEAMSCHD STATUS RESMGR SRBSTAT
    """.split()  # noqa: SIM905  (a wrapped word list reads better than a 700-item literal)
)
_MACRO_USE = re.compile(
    r"^(?:[&.]?" + _ID + r"{0,63})?[ \t]+(" + _NAME + r")(?=[ \t]|\r?$)",
    re.M,
)


def _is_continuation(code: str, pos: int) -> bool:
    """True when the line at `pos` continues the previous statement (a non-blank in column 72 above): its first word is
    an operand, not an operation-field name."""
    if pos < 2:
        return False
    prev_start = code.rfind("\n", 0, pos - 1) + 1
    prev = code[prev_start : pos - 1].rstrip("\r")
    return len(prev) >= 72 and prev[71] not in " \t"


def _macro_use_callees(code: str, sats: list[Any]) -> None:
    """Add every operation-field name that is not a machine instruction or assembler directive to its unit's
    `calls_out_to` (#7063). The call resolver keeps the ones a macro member defines and drops the rest."""
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        callees = sat.setdefault("calls_out_to", [])
        qualifiers = sat.setdefault("calls_out_qualifiers", {})
        seen = {c.upper() for c in callees}
        seen.add(str(sat.get("name", "")).upper())
        for m in _MACRO_USE.finditer(code, start, end):
            name = m.group(1)
            key = name.upper()
            if key in seen or key in _NOT_USER_MACRO or _is_continuation(code, m.start()):
                continue
            seen.add(key)
            callees.append(name)
            qualifiers[name] = [""]


# #7100: `BAL` / `BAS` / `BRAS` / `BRASL reg,NAME` branches and links to a symbol: a call edge when NAME is a unit (a
# CSECT / START / entry or macro); the call resolver drops names no unit defines. `BALR` / `BASR` / `BASSM` take
# registers only (indirect) and name nothing; `=A(...)` literals and `(reg)` operands do not match.
_BRANCH_LINK = re.compile(
    _STMT + r"(?:BAL|BAS|BRASL?)[ \t]+[0-9R]{1,3},(" + _NAME + r")(?![\w@#$(=])",
    re.M | re.I,
)


def _branch_link_callees(code: str, sats: list[Any]) -> None:
    """Add the symbol each `BAL`/`BAS`/`BRAS`/`BRASL reg,NAME` names to its unit's `calls_out_to` (#7100)."""
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        callees = sat.setdefault("calls_out_to", [])
        qualifiers = sat.setdefault("calls_out_qualifiers", {})
        seen = {c.upper() for c in callees}
        seen.add(str(sat.get("name", "")).upper())
        for m in _BRANCH_LINK.finditer(code, start, end):
            name = m.group(1)
            if name.upper() in seen or _is_continuation(code, m.start()):
                continue
            seen.add(name.upper())
            callees.append(name)
            qualifiers[name] = [""]


def _file_calls(code: str, sats: list[Any]) -> None:
    """The whole-segment callee passes of HLASM (#7063): `EPLOC=field` through an in-file constant, macro uses, then
    branch-and-link to a symbol (#7100)."""
    _eploc_callees(code, sats)
    _macro_use_callees(code, sats)
    _branch_link_callees(code, sats)


# The CICS command-level vocabulary is cobol's/pli's verbatim (#2990): a CICS
# assembler program writes the same `EXEC CICS <verb>` the translator expands
# (into DFHECALL) that the COBOL and PL/I hosts write, so the three mainframe
# hosts count the same commands the same way.


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "IBM High Level Assembler (HLASM) V1R6 for z/OS (z/Architecture)",
        "last_updated": "2026-09-16",
        "blueprint_version": "v6.3",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA (#2503): `.asm` and `.mac` (macro members) are
    # the issue's ask; `.hlasm` is IBM's own unambiguous convention (Z Open
    # Editor, zAppBuild, DBB). `.asm` is CONTESTED -- the x86/ARM `assembly`
    # profile claims it too -- so it joins COLLISION_FREQUENCIES
    # (_lens_config.py) and never locks at Tier 1 on extension alone; routing
    # resolves through the internal_discriminator below (Tier 2), the
    # mainframe-sibling ecosystem gravity (Tier 1.5), or the lexical scan.
    # #3477: IMS PSB / DBD generation sources are HLASM macro members (PSBGEN,
    # PCB, SENSEG, DBDGEN, SEGM, FIELD ...); nothing else claims `.psb` / `.dbd`.
    "extensions": [".asm", ".hlasm", ".mac", ".psb", ".dbd"],
    # #7064: `.mac` is NASM / MASM / troff / DSP macro files at least as often as HLASM macro members, so hlasm owns it
    # only on the internal_discriminator's proof (an `&` prototype, CSECT/USING ...), or the mainframe-sibling gravity.
    "extensions_needing_discriminator": [".mac"],
    # #7064: a PDS exported member has no extension; its directory (`PAYR.ASM/`, `SYS1.MACLIB/`) is the dataset qualifier.
    # Read by language_lens for extensionless files only, and still gated on HLASM content evidence.
    "library_directory_suffixes": ["asm", "maclib"],
    "exact_matches": [],
    # ECOSYSTEM ANCHORS (#2503's ask): the mainframe sources HLASM lives
    # beside -- the JCL that assembles and runs it, the COBOL/PL/I programs and
    # copybooks it is called from, the BMS maps it sends. `.mac` (its own macro
    # members) anchors a macro library beside its `.asm` consumers.
    "discriminators": [".mac", ".jcl", ".cbl", ".cob", ".cpy", ".pli", ".pl1", ".bms"],
    # TOXIC NEIGHBORS (#377's mechanism, bms's `.map` reasoning verbatim): an
    # `.asm` sitting beside NASM/MASM sources, linker scripts or a CMake build
    # is x86/ARM assembly, never z/Architecture -- ecosystem gravity must
    # collapse hlasm's claim there. (Tier 2's internal_discriminator still wins
    # for a real HLASM member wherever it lives; disqualifiers only gate the
    # gravity path.)
    "disqualifiers": [".nasm", ".masm", ".s", ".S", ".ld", "CMakeLists.txt"],
    # EXECUTION SIGNATURES: assembled by ASMA90; no interpreter shebang.
    "shebangs": [],
    # Collision resolution for `.asm` (the objective-c-vs-matlab `.m` / bms
    # `.map` mechanism): real HLASM carries CSECT/DSECT/USING/AMODE/RMODE (or
    # the CICS DFHEIENT/DFHEIRET pair, or a MEND closer -- MASM's is ENDM) in
    # operation-field position; x86/ARM assembly never does. Strictly consulted
    # for known extension collisions, never as a global scanner
    # (language_lens.py's Tier 2 guard). Reads RAW text, so a `*` comment line
    # can never satisfy the `^` name-field anchor.
    "internal_discriminator": re.compile(
        r"^"
        + _ID
        + r"{0,63}[ \t]+(?:CSECT|DSECT|RSECT|AMODE|RMODE|USING|DFHEIENT|DFHEIRET)"
        + _OPEND
        # #7065 (HKEP): an IMS DBD / PSB generation member in a `.asm` file has no CSECT or USING, only the
        # generation closers PSBGEN / DBDGEN (IMS System Definition Reference); no x86/ARM assembler has them.
        + r"|^"
        + _ID
        + r"{0,63}[ \t]+(?:PSBGEN|DBDGEN)"
        + _OPEND
        # #7064: MEND and LTORG are ARM armasm's too (MACRO..MEND, LTORG), so they never lock alone: 92
        # armasm64 MEND closers sent 7 of 11 CoreCLR .asm files to hlasm. A macro member counts by its
        # `&` prototype (armasm's is `$`), or by conditional-assembly ops armasm lacks (AIF/AGO/ANOP/MNOTE).
        + r"|^[ \t]+MACRO[ \t\r]*\n(?:\.?\*[^\n]*\n)*[^\n*][^\n]*&[A-Z"
        + NATIONAL
        + r"a-z]"
        + r"|^[&.]?"
        + _ID
        + r"{0,63}[ \t]+(?:AIF|AGO|ANOP|MNOTE)"
        + _OPEND
        + r"|^R[0-9]{1,2}[ \t]+EQU[ \t]+[0-9]{1,2}\b(?:[\s\S]*?^R[0-9]{1,2}[ \t]+EQU[ \t]+[0-9]{1,2}\b){2}"
        # IMP-HLASM-002 / IMP-HLASM-009: macro member using COPY..MEND (armasm uses GET/INCLUDE) or
        # data-only copybook defining HLASM DS/DC storage types (F/H/D/CLn/XLn/PLn).
        + r"|^[ \t]+MACRO[ \t\r]*\n[\s\S]{0,4000}?^[ \t]+COPY[ \t]+"
        + _ID
        + r"{1,8}\b[\s\S]{0,4000}?^[ \t]+MEND\b"
        + r"|^"
        + _ID
        + r"{1,63}[ \t]+(?:DS|DC)[ \t]+[0-9]{0,4}(?:[FHDEXBPZAVY]|CL[0-9]|XL[0-9]|PL[0-9]|BL[0-9])(?![A-Z"
        + NATIONAL
        + r"a-z0-9_])",
        re.M | re.I,
    ),
    # Rationale (how_to Step 4 item 8): HLASM is fixed-form -- a `*` in column
    # 1 is a full-line comment and `.*` in column 1 is a macro comment; there
    # is no inline comment marker (trailing "remarks" are positional, not
    # delimited, and stay in the code stream as a known bound -- every rule
    # here anchors the operation field, so a remark can never satisfy one).
    # prism.py's `_strip_positional_comments` bms mode ('*' and '.*' only, no
    # column-7 check, no inline split -- built for exactly this syntax at
    # #2505) now covers hlasm too; the shared positional anchor set's
    # 'C'/'c'/'/'/'!' would erase any real statement whose column-1 name field
    # starts with one of them (`CHECKPT LR ...` -- the #1898 shape).
    "lexical_family": "positional_anchored",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). HLASM folds lower-case symbols
    # to upper case (COMPAT(NOCASE), the default). Measured: no crucible or keyword-rosetta unit
    # moves. TOP LEVEL, never inside `rules` (#2806).
    "identifier_case": "insensitive",
    # COPY members resolve to PDS members, which are case-insensitive.
    "case_insensitive_imports": True,
    # #3199: this language's import statement names a library MEMBER that the
    # compiler pastes into the importing compilation unit (HLASM `COPY`). A member is
    # source in this same language by construction, so when a copied name is
    # ambiguous the resolver only ever chooses a candidate in it, and drops the
    # edge when there is none. Without that, CBSA's `COPY BNK1CAM` -- a BMS
    # symbolic map, generated at build time and absent from the repository --
    # resolved to whichever same-named file happened to be nearest, which is the
    # map's own build JCL. Every other language keeps unconstrained
    # cross-language resolution (an HTML page importing a .css file).
    "imports_are_source_members": True,
    # #3477: IMS PSB / DBD macros become ims_gen_data rows (core/ims_gen.py) via
    # mainframe_boundary's `hlasm` dialect -- the #3200 boundary_extraction pattern.
    "boundary_extraction": "hlasm",
    "scarcity_bounds_dialect": "hlasm",
    # invocation_model: DEFAULT (by_name), deliberately unlike bms/jcl: HLASM
    # reaches the units func_start extracts by writing their names -- `L
    # R15,=V(SUBRTN)` + `BALR 14,15`, the CALL macro, and a DSECT is reached by
    # `USING dsectname,reg`. The #2866 census applies.
    "rules": {
        # #7063: `LINK`/`XCTL EPLOC=field` resolved through an in-file `DC CL8'name'` (detector.py runs it per segment).
        "_calls_out_file_pass": _file_calls,
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #7063: three forms name a callee, one capture group each way (the detector reads
        # group 1): the `=V(name)` address constant, and its `DC [n]V[Ln](name)` data form (#7100; the
        # first name of a multi-name constant; `DC A(...)` is a data pointer and names none); the CALL macro (MVS/LE), whose first
        # operand is the target (`CALL name,(parms)`; `CALL (15)` / `CALL &SYM` name none);
        # and `LINK[X]` / `XCTL[X]` / `LOAD` / `ATTACH[X] EP=name` (z/OS program management; `EP=` may follow other
        # keyword operands, so a bounded run of non-blank text ending in a comma may
        # precede it). `EPLOC=` and `SF=` name no literal program and do not match.
        "calls_out": re.compile(
            r"(?:^(?:[ \t]+|[A-Z" + NATIONAL + r"@#$][\w@#$]{0,63}[ \t]+|)" + _NAME + r"[ \t]+[^ \t\n]{0,120}=V\("
            r"|" + _STMT + r"DC[ \t]+[0-9]{0,4}V(?:L[0-9]{1,2})?\("
            r"|" + _STMT + r"CALL[ \t]+"
            r"|" + _STMT + r"(?:LINKX?|XCTLX?|LOAD|ATTACHX?)[ \t]+(?:[^ \t\n]{0,200}?,)?EP="
            r")([A-Z" + NATIONAL + r"@#$][\w@#$]*)",
            re.M | re.I,
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch (#2822): the CONDITIONAL branch mnemonics -- branch-on-
        # condition and its extended mnemonics (BE/BNE/BH/BNL/... and register
        # forms), the relative J* family, branch-on-count and branch-on-index
        # loops (BCT/BCTR/BXH/BXLE and 64-bit forms), and the compare-and-
        # branch family (CIJ/CRJ/CLIJ/... and, #12170, their extended mnemonics
        # CIJNE/CGRJE, the long relative JLxx / BRxxL and the BRXH / JXH loops). EXCLUDES unconditional transfers
        # (B/BR/J/BAL/BALR/BAS/BASR -- #2764 relocated assembly's identical
        # tokens to structural_boundaries; a call is not a decision) and
        # conditional ASSEMBLY (AIF is compile-time, macros' -- the pli %IF
        # split verbatim).
        "branch": re.compile(
            _STMT + r"(?:B(?:E|NE|H|NH|L|NL|Z|NZ|P|NP|M|NM|O|NO)R?"
            r"|BCR?|BRCT?G?"
            r"|J(?:E|NE|H|NH|L|NL|Z|NZ|P|NP|M|NM|O|NO)"
            r"|BCTG?R?|BXLEG?|BXHG?"
            r"|C(?:L?G?)(?:IJ|RJ|IB|RB)(?:N?[EHL])?"
            r"|JL?C|BRCL|(?:JL|BR)(?:E|NE|H|NH|L|NL|Z|NZ|P|NP|M|NM|O|NO)|BR(?:E|NE|H|NH|L|NL|Z|NZ|P|NP|M|NM|O|NO)L"
            r"|BRX(?:HG?|LE|LG)|JX(?:H|LE)G?|JCTG?)"
            + _OPEND
            # #12170: the High Level Assembler Toolkit's structured-programming macros.
            + r"|"
            + _STMT
            + r"(?:(?:IF|ELSEIF)[ \t]+\(|WHEN[ \t]+(?:\(|[^ \t\n(,']{1,64}[(,'])|OTHRWISE"
            + _OPEND
            + r"|DO[ \t]+(?:WHILE|UNTIL|FROM)=)",
            re.M | re.I,
        ),
        # args (#2773 fallback family): HLASM has no formal parameter list on
        # an executable unit (parameters arrive via the R1 parameter-list
        # convention, undeclared); the construct that stands in for one is the
        # MACRO PROTOTYPE's symbolic-parameter list -- the line after a MACRO
        # directive, whose operand field declares `&PARM1,&KEY=dflt,...`. One
        # prototype is one hit (its continuation lines are the same
        # statement). A macro CALL's operands are actuals and never count
        # (the contract's call-site exclusion); a prototype with no `&`
        # parameters declares nothing.
        "args": re.compile(
            r"^[ \t]{1,71}MACRO[ \t]*\r?\n"
            r"(?:[.&]?" + _NAME + r")?[ \t]+" + _NAME + r"[ \t]+(&[^\n]{0,300})",
            re.M | re.I,
        ),
        # structural_boundaries (Structural Keywords): the instruction-mnemonic tally of a language
        # whose structure IS its instruction stream (the contract's "an
        # instruction mnemonic in a language with no other structure") -- the
        # load/store/move/compare/arithmetic core, the UNCONDITIONAL transfers
        # and calls (B/BR/J/BAL/BALR/BAS/BASR/BRAS -- #2764's relocation
        # target, assembly.py verbatim: `ret` IS `return`), and the
        # assembler's own structural vocabulary (DC/DS storage definition --
        # a NAMED DC is also globals', a deliberate tally/census dual --
        # USING/DROP addressability, ORG/LTORG/CNOP location control, END,
        # the TITLE/EJECT/SPACE/PRINT listing directives, PUSH/POP, and the
        # EXTRN/WXTRN linkage references #2730 excludes from api). EQU is
        # immutability_locks' alone (one owner).
        "structural_boundaries": re.compile(
            _STMT + r"(?:L|LR|LG|LGR|LGF|LH|LA|LARL|LM|LMG|LT|LTR|LTG"
            r"|ST|STG|STH|STC|STCM|STM|STMG|IC|ICM"
            r"|MVC|MVI|MVCL|MVCLE|MVN|MVZ|MVO"
            r"|CLC|CLI|CLM|CLR|C|CR|CH|CG|CGR|CL|CLG"
            r"|A|AR|AH|AL|ALR|AG|AGR|AFI|AHI|AGHI"
            r"|S|SR|SH|SL|SLR|SG|SGR"
            r"|M|MR|MH|MHI|MS|MSR|D|DR"
            r"|B|BR|J|BRU|BAL|BALR|BAS|BASR|BRAS|BRASL|BSM|BASSM"
            r"|DC|DS|USING|DROP|ORG|LTORG|CNOP|END|TITLE|EJECT|SPACE|PRINT|PUSH|POP|EXTRN|WXTRN)" + _OPEND,
            re.M | re.I,
        ),
        # func_start (#2503's x ask, adjusted to the #2856 contract): `name
        # CSECT` (a control section -- the named executable unit `L
        # R15,=V(name)` / the CALL macro reach), its read-only form `name
        # RSECT`, and `name START` (which opens the first control section
        # under its name). DELIBERATE DEVIATION from #2503's issue text, which
        # asked for DSECT here too: a DSECT is a dummy section -- a storage
        # LAYOUT that assembles no executable logic and emits no object code
        # -- which is #2856's type-declaration exclusion and lands in
        # class_start below (the db2_sql documented-deviation shape). A macro
        # definition's body is compile-time and is macros', but its PROTOTYPE opens a
        # unit (#7063, `_MACRO_PROTOTYPE`): a use elsewhere is a call to it (pli's %name: PROC
        # ruling). The name is required: an unnamed ` CSECT` resumes private
        # code and declares no reachable unit. #3495: `name DFHEIENT` opens a
        # command-level CICS program -- the translator's entry macro generates the
        # program's CSECT under that name (walmartlabs/zECS `ZECS002  DFHEIENT
        # CODEREG=(R12),...`), so a CICS assembler program otherwise had no unit.
        "func_start": re.compile(
            r"^(" + _NAME + r")[ \t]+(?:CSECT|RSECT|START|DFHEIENT)" + _OPEND + r"|" + _MACRO_PROTOTYPE,
            re.M | re.I,
        ),
        # class_start (#2856): `name DSECT` -- the dummy section is HLASM's
        # record/struct declaration (a named storage mapping, the contract's
        # "class, struct, record" family), reached by name via `USING
        # name,reg`. See func_start's deviation note.
        "class_start": re.compile(
            r"^(" + _NAME + r")[ \t]+DSECT" + _OPEND,
            re.M | re.I,
        ),
        # --- PHASE 2: SAFETY & EXECUTION RISK ---
        # safety (Defensive Checks: ESTAE/ESPIE/SETRP recovery handlers) (#2869): the z/OS recovery macros -- ESTAE/ESTAEX and
        # ESPIE/SPIE install a failure handler for the task, SETRP sets the
        # recovery disposition inside one (HLASM's installed-handler family)
        # -- plus the CICS/SQL/DLI handler vocabulary shared verbatim with
        # cobol/pli (#2990): HANDLE CONDITION/ABEND, PUSH/POP HANDLE,
        # SYNCPOINT/RESYNC, SQL COMMIT/ROLLBACK/WHENEVER ... GO TO, DLI
        # checkpoints, and DFHRESP( response tests. `ESTAE 0` CANCELS the
        # handler and is safety_bypasses' -- the operand guard excludes it.
        "safety": re.compile(
            _STMT
            # #12170: compare-and-trap (CIT / CRT / CLFIT ...) is a runtime assertion in one instruction, TP tests packed
            # data before use, TPROT tests access to storage.
            + r"(?:ESTAEX?(?![ \t]+0(?:[ \t,]|$))|ESPIE|SPIE|SETRP|TP|TPROT|(?:CL?G?[RI]T|CLFIT|CLG?T)(?:N?[EHL])?)"
            + _OPEND
            + r"|"
            + _STMT
            + r"SETFRR[ \t]+[AR](?=[ \t,]|$)"
            + r"|"
            + _call("CEEHDLR")
            + r"|"
            + _EXEC
            + r"CICS\s+(?:HANDLE\s+(?:CONDITION|ABEND)|PUSH\s+HANDLE|POP\s+HANDLE|SYNCPOINT|RESYNC)\b"
            r"|" + _EXEC + r"SQL\s+(?:COMMIT|ROLLBACK|WHENEVER\s+(?:SQLERROR|SQLWARNING|NOT\s+FOUND)\s+GO\s*TO)\b"
            r"|" + _EXEC + r"DLI\s+(?:CHKP|SYMCHKP|ROLB|ROLL|ROLS)\b"
            r"|\bDFHRESP[ \t]*\(",
            re.M | re.I,
        ),
        # safety_bypasses (Unsafe Constructs: cancelled recovery, swallowed errors): cancelling an installed recovery environment
        # (`ESTAE 0`), and the CICS/SQL error-swallowing forms shared with
        # cobol/pli: IGNORE CONDITION, NOHANDLE, WHENEVER ... CONTINUE.
        # An unconditional branch is NOT one -- B/J is how assembler writes
        # every loop and exit path, the language's standard paradigm (Rule 2),
        # unlike cobol/pli's GO TO inside structured code.
        "safety_bypasses": re.compile(
            _STMT
            + r"ESTAEX?[ \t]+0(?=[ \t,]|$)"
            # #12170: ACONTROL switches assembler checks and messages off; LDGR / LGDR reinterpret bits (ruling 2026-12-28).
            + r"|"
            + _STMT
            + r"ACONTROL[ \t]+[^ \t\n]{0,80}?(?:\bNOTYPECHECK\b|\bFLAG\((?:[^()\n]{0,60},)?(?:NO[^\W\d_]|[1-9]))"
            + r"|"
            + _STMT
            + r"(?:LDGR|LGDR)"
            + _OPEND
            + r"|"
            + _EXEC
            + r"CICS\s+IGNORE\s+CONDITION\b"
            r"|\bNOHANDLE\b"
            r"|" + _EXEC + r"SQL\s+WHENEVER\s+(?:SQLERROR|SQLWARNING|NOT\s+FOUND)\s+CONTINUE\b",
            re.M | re.I,
        ),
        # high_risk_execution (#2878): ABEND ends the task abnormally (the
        # termination family; also panics_and_aborts' -- the #2878 dual) and
        # EXEC CICS ABEND is cobol's verbatim. LOAD/DELETE with an EP=/EPLOC=/
        # DE= operand bring a load module into storage and discard it -- the
        # loading-code family, pli's FETCH/RELEASE precedent (the operand
        # shape keeps CICS `DELETE FILE(...)` and SQL DELETE out). MODESET
        # switches the task into supervisor state or key zero -- the
        # protection-escape family's textbook member. Dynamic SQL is cobol's
        # family-2 alternative, verbatim.
        "high_risk_execution": re.compile(
            _STMT
            + r"ABEND"
            + _OPEND
            + r"|"
            + _STMT
            + r"(?:LOAD|DELETE)[ \t]+(?:EP|EPLOC|DE)="
            + r"|"
            + _STMT
            # #12189: LINK, XCTL and ATTACH with an entry-point operand hand control to another load module (also
            # ipc_rpc_bridges' / concurrency's); the operand may follow others (`XCTL (2,12),EP=`).
            + r"(?:LINKX?|XCTLX?|ATTACHX?)[ \t]+(?:[^ \t\n]{0,200}?,)?(?:EP|EPLOC|DE)="
            + r"|"
            + _STMT
            # #12189: EX / EXRL run an instruction with a byte changed at run time (also reflection_metaprogramming's).
            + r"(?:EX|EXRL)[ \t]+[\w@#$]"
            + r"|"
            + _STMT
            # #12170: SPKA sets the PSW storage key (MODESET's key switch); CALLRTM ABTERM is ABEND's own path.
            + r"(?:MODESET|SPKA)"
            + _OPEND
            + r"|"
            + _STMT
            # #12189: any SVC calls the supervisor directly, past the system macros (13 is ABEND's).
            + r"SVC[ \t]+[\w@#$]"
            + r"|"
            + _STMT
            # #12189: SYNCH hands control to a routine in another mode; EXCP runs the program's own channel program
            # (also io's); SCHEDULE SRB= and IEAMSCHD run code as a service request block.
            + r"(?:(?:SYNCHX?|EXCP(?:VR)?|IEAMSCHD)[ \t]+[\w@#$(]|SCHEDULE[ \t]+(?:[^ \t\n]{0,200}?,)?SRB=)"
            + r"|"
            + _macro_with("CALLRTM", "TYPE", "ABTERM|MEMTERM")
            + r"|"
            + _EXEC
            + r"CICS\s+ABEND\b"
            r"|" + _EXEC + r"SQL\s+(?:PREPARE|EXECUTE(?:\s+IMMEDIATE)?|TRUNCATE|DROP\s+DATABASE)\b",
            re.M | re.I,
        ),
        # io (#2841): the native access-method macros in operation-field
        # position -- OPEN (its operand list is parenthesised: `OPEN
        # (DCB,(INPUT))`), QSAM GET/PUT, BSAM READ/WRITE/CHECK/POINT -- plus
        # the CICS file/queue command surface, `EXEC SQL` (minus the four
        # no-data statements), `EXEC DLI`, and the DL/I call interface
        # (`CALL ASMTDLI,...` -- assembler's PLITDLI). CLOSE is cleanup's
        # (#2841 C2). One statement is one hit; the CICS alternatives consume
        # through the verb first, so `READ` inside `EXEC CICS READ FILE(...)`
        # is never re-read (pli's finditer note verbatim).
        "io": re.compile(
            r"" + _EXEC + r"CICS\s+(?:READQ|WRITEQ|DELETEQ)\s+(?:TS|TD)\b"
            r"|" + _EXEC + r"CICS\s+(?:READ|WRITE|REWRITE|DELETE|UNLOCK|STARTBR|READNEXT|READPREV|ENDBR|RESETBR"
            r"|SPOOL(?:OPEN|READ|WRITE|CLOSE)|(?:DEFINE|GET|QUERY|UPDATE|REWIND|DELETE)\s+D?COUNTER)\b"
            r"|" + _EXEC + r"SQL\b(?!\s+(?:INCLUDE|DECLARE|WHENEVER|BEGIN\s+DECLARE|END\s+DECLARE)\b)"
            r"|" + _EXEC + r"DLI\b"
            r"|" + _STMT + r"CALL[ \t]+(?:ASMTDLI|AIBTDLI|CEETDLI)\b"
            r"|" + _STMT + r"OPEN[ \t]+\("
            r"|" + _STMT + r"(?:GET|PUT|PUTX|READ|WRITE|CHECK|POINT|BLDL|FIND|STOW)[ \t]+[A-Z" + NATIONAL + r"a-z@#$(]"
            # #12170: channel programs, dataset services, VSAM ERASE, terminal input, sockets, MQ queues, z/OS UNIX files.
            r"|" + _STMT + r"(?:EXCP(?:VR)?|RENAME|TGET|GETLINE)[ \t]+[A-Z" + NATIONAL + r"a-z@#$(]"
            r"|" + _STMT + r"OBTAIN[ \t]+[\w@#$]{1,63}(?:[ \t]{2}|[ \t]?$)"
            r"|" + _STMT + r"ERASE[ \t]+RPL="
            r"|"
            + _macro_with("EZASMI", "TYPE", r"(?:READ|WRITE)V?|RECV(?:FROM|MSG)?|SEND(?:TO|MSG)?")
            + r"|"
            + _call(r"MQPUT1?|MQGET|EZASOKET|BPX[14](?:OPN|RED|WRT|RDV|WRV)"),
            re.M | re.I,
        ),
        # api (#2730 fallback family): a control section's name IS an external
        # symbol -- public to the linker by default -- so the section
        # declarations count (the deliberate func_start dual, bms's
        # DFHMDI/DFHMSD shape), and the ENTRY statement publishes additional
        # entry points from inside one. EXTRN/WXTRN declare a symbol defined
        # in ANOTHER unit -- the opposite direction -- and are excluded
        # (assembly.py's #2730 ruling verbatim).
        "api": re.compile(
            r"^(?:"
            + _NAME
            + r")[ \t]+(?:CSECT|RSECT|START)"
            + _OPEND
            + r"|"
            + _STMT
            + r"ENTRY[ \t]+[A-Z"
            + NATIONAL
            + r"a-z@#$]",
            re.M | re.I,
        ),
        # An ENTRY statement names entries whose executable units are defined
        # elsewhere in the same file; that mention must not clear those units'
        # unreferenced_by_name flag (#2823's export-list shape -- `ENTRY
        # A,B,C` names many at once, so the capture is a REGION).
        # The capture must OPEN on a name character: with a bare `[ \t,]`-
        # bearing class the `[ \t]+` before it and the class overlap (the Rule
        # 14 shape) and a blanks-only tail would "capture" an empty region.
        "_visibility_export_list": re.compile(
            _STMT + r"ENTRY[ \t]+([A-Z" + NATIONAL + r"a-z@#$][A-Z" + NATIONAL + r"a-z0-9@#$, \t]{0,299})",
            re.M | re.I,
        ),
        # state_mutation (#2765 fallback family, assembly.py's ruling): a
        # READ-MODIFY-WRITE mnemonic in instruction position -- the immediate
        # bit-twiddles OI/NI/XI (the flag-byte idiom) and their long-displacement
        # forms OIY/NIY/XIY, their storage-to-
        # storage forms OC/NC/XC, packed-decimal arithmetic into storage
        # (AP/SP/MP/DP) and, #12170, the other in-place storage updates (TR, ED/EDMK, SRP, ASI/AGSI/ALSI/ALGSI). A plain store (ST/MVC/MVI) is assembler's every
        # second statement -- the language's declaration-and-assignment
        # baseline, not a re-assignment signal (the assembly.py precedent:
        # mov is structural, xchg/inc count).
        "state_mutation": re.compile(
            _STMT + r"(?:OIY?|NIY?|XIY?|OC|NC|XC|AP|SP|MP|DP|TR|EDMK|ED|SRP|AL?G?SI)" + _OPEND,
            re.M | re.I,
        ),
        # dead_code: a `*` (or `.*`) comment line whose text is a real
        # statement, each arm operand-guarded (bms's #2732 reasoning: banner
        # prose names mnemonics as English words and must not count) -- an
        # instruction with a two-operand shape (the comma is the guard), a
        # commented USING with its comma-joined operands, a commented DC/DS
        # whose operand opens with a real type shape (`X'00'`, `CL8'..'`,
        # `3A(0)`, `0H` -- "* DC POWER SUPPLY NOTES" has none and stays
        # prose), or a commented EXEC CICS/SQL command.
        "dead_code": re.compile(
            r"^(?:\.\*|\*)" + _ID + r"{0,63}[ \t]+"
            r"(?:(?:L|LA|LR|LH|ST|STH|MVC|MVI|CLC|CLI|LM|STM|BAL|BALR|BAS|BASR|BCT|IC|ICM)[ \t]+[\w@#$&=.'()+*-]{1,63},"
            r"|USING[ \t]+[\w@#$*.]{1,63},"
            r"|D[CS][ \t]+[0-9]{0,4}[A-Z" + NATIONAL + r"](?:L[0-9]{1,3})?(?:['(]|[ \t]*$)"
            r"|EQU[ \t]+[\w@#$*'(]{1,63}[ \t]*$"
            r"|EXEC[ \t]+(?:CICS|SQL)\b)",
            re.M | re.I,
        ),
        # doc: the structured prologue-block convention -- a `*` comment line
        # tagged PURPOSE:/FUNCTION:/DESCRIPTION:/ABSTRACT:/REMARKS: (the
        # cobol REMARKS / pli header-block family, reshaped to HLASM's
        # column-1 comment marker).
        "doc": re.compile(
            r"^\*+[ \t]*(?:PURPOSE|FUNCTION|DESCRIPTION|ABSTRACT|REMARKS)[ \t]*:",
            re.M | re.I,
        ),
        # test (#2852): no framework executes an HLASM unit as a test case --
        # IBM zUnit runs COBOL/PL/I test cases and Test4z is COBOL -- so the
        # stated absence (yacc's ledger family).
        "test": None,
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # concurrency: z/OS multitasking -- ATTACH/ATTACHX creates a subtask,
        # DETACH ends one, WAIT/POST coordinate through ECBs -- plus the CICS
        # task-coordination vocabulary shared with cobol/pli (#2990). #12170: a timer exit
        # (STIMER REAL/TASK, STIMERM SET) is a timer call, also thread_sleeps' (ruling 2026-12-11); IEAMSCHD / SCHEDULE
        # dispatch an SRB; EXEC CICS ENQ / DEQ are sync_locks' alone (ruling 2026-12-29).
        "concurrency": re.compile(
            _STMT
            + r"(?:ATTACHX?|DETACH|WAIT|POST|IEAMSCHD)"
            + _OPEND
            + r"|"
            + _STMT
            + r"(?:SCHEDULE[ \t]+SRB=|STIMER[ \t]+(?:REAL|TASK)\b|STIMERM[ \t]+SET\b)"
            + r"|"
            + _call("BPX[14]PT[CJ]")
            + r"|"
            + _EXEC
            + r"CICS\s+(?:WAIT|WAITCICS|START|RETRIEVE|CANCEL|POST|DELAY|SUSPEND"
            r"|RUN\s+(?:TRANSID|ACTIVITY|ACQPROCESS)|FETCH\s+(?:CHILD|ANY)|FREE\s+CHILD)\b",
            re.M | re.I,
        ),
        # ui_framework: the CICS terminal surface (cobol/pli verbatim, #2990)
        # plus the BMS macros themselves -- mapsets are HLASM source and are
        # sometimes kept in `.asm` members rather than `.bms` ones.
        "ui_framework": re.compile(
            r"" + _EXEC + r"CICS\s+(?:SEND|CONVERSE|ROUTE|PURGE\s+MESSAGE|ISSUE\s+ERASEAUP)\b"
            r"|"
            + _STMT
            + r"DFH(?:MSD|MDI|MDF)"
            + _OPEND
            # #12170: ISPF dialog calls that show, change or remove a panel, popup or message.
            + r"|"
            + _STMT
            + r"(?:CALL[ \t]+|LINKX?[ \t]+EP=)ISP(?:LINK|EXEC),[^\n]{0,80}?"
            r"\b(?:DISPLAY|TBDISPL|ADDPOP|REMPOP|SETMSG|SELECT[ \t]+PANEL)\b",
            re.M | re.I,
        ),
        # closures: no anonymous callable exists; every unit carries a name.
        "closures": None,
        # globals (#2858): named initialized storage -- `name DC ...` defines
        # a program-lifetime binding at its label (assembly.py's labeled-
        # storage ruling). Named `DS` is EXCLUDED by Rule 17's enclosing-form
        # problem: the identical `name DS CL8` line is program storage inside
        # a CSECT and a zero-emission field LAYOUT inside a DSECT, and no
        # anchor can tell them apart -- DSECT fields are near-universally DS,
        # so DC keeps the census honest without a scope filter. GBLA/GBLB/
        # GBLC are compile-time SET symbols and stay macros' (bms's ruling).
        # A section switch (CSECT itself) is a region header, not state
        # (#2805's WORKING-STORAGE precedent).
        "globals": re.compile(
            r"^(" + _NAME + r")[ \t]+DC[ \t]+\S",
            re.M | re.I,
        ),
        # decorators: the attribute directives attached to the section they
        # modify -- AMODE/RMODE addressing attributes and XATTR.
        "decorators": re.compile(
            _STMT + r"(?:AMODE|RMODE|XATTR)" + _OPEND,
            re.M | re.I,
        ),
        # generics: no parametric types.
        "generics": None,
        # comprehensions: no collection-transform form.
        "comprehensions": None,
        # scientific: the floating-point instruction families in operation-
        # field position -- HFP (AE/AD/ME/MD/...), BFP (AEB/ADB/MDB/...),
        # their register forms, and square root. #12170: the LE math services (CEES + type letter + function,
        # CEERAN0) and the BLAS / ESSL vector and matrix kernels.
        "scientific": re.compile(
            _STMT
            + r"(?:[ASMD](?:E|D|X)B?R?|SQ(?:E|D)B?R?|LDEB?R?|LEDB?R?)"
            + _OPEND
            + r"|"
            + _call(
                r"CEE(?:RAN0|S[SDQTER](?:ACS|ASN|ATH|ATN|AT2|COS|CSH|CTN|ERC|ERF|EXP|GMA|LGM|LG1|LG2|LOG|SIN|SNH|SQT|TAN|TNH|XP[DEIQRS]))"
                r"|[SD](?:DOT|AXPY|SCAL|NRM2|ASUM|GEMV|GEMM|TRSM|GETRF|GESV)"
            ),
            re.M | re.I,
        ),
        # reflection_metaprogramming: EX/EXRL execute a target instruction
        # with a runtime-modified length/operand byte -- the assembler's
        # dynamic-instruction idiom (variable-length MVC/CLC). #12192: the
        # services that query loaded modules (CSVQUERY, CSVINFO), add an entry
        # point at run time (IDENTIFY) or walk the call chain (CEETBCK).
        "reflection_metaprogramming": re.compile(
            _STMT
            + r"(?:(?:EX|EXRL|CSVQUERY|CSVINFO|IDENTIFY)[ \t]+[\w@#$]|CALL[ \t]+CEETBCK"
            + _OPEND
            + r"|CALL[ \t]+CEETBCK,)",
            re.M | re.I,
        ),
        # import (#2875): the COPY statement binds a library member into the
        # source (bms verbatim). Macro invocation resolves through SYSLIB too,
        # but an invocation is a call, not a dependency statement.
        "import": re.compile(_STMT + r"COPY[ \t]+[A-Z" + NATIONAL + r"a-z@#$]", re.M | re.I),
        # _dependency_capture: the copied member name (COPY or EXEC SQL INCLUDE).
        "_dependency_capture": re.compile(
            _STMT + r"(?:COPY|EXEC[ \t]+SQL[ \t]+INCLUDE)[ \t]+(" + _ID + r"{1,8})\b",
            re.M | re.I,
        ),
        # ownership (#2882 C1): an author/maintainer tag keyed on a `*`
        # comment line (bms verbatim).
        "ownership": re.compile(
            r"^\*+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)"
            r"[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$"
            r"|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # #7064: only a full-line comment (`*` or the macro comment `.*`)
        # carries debt. The detector also runs these over the code stream, where
        # `xxx` in message text (`DC CL3'xxx'`) and a system service named STUB
        # (`LOAD EP=...  STUB LOADER`) are operands, not markers. One hit per
        # comment line.
        "planned_debt": re.compile(_COMMENT_LINE + "(?:" + GLOBAL_PLANNED_DEBT.pattern + ")", re.I | re.M),
        "fragile_debt": re.compile(_COMMENT_LINE + "(?:" + GLOBAL_FRAGILE_DEBT.pattern + ")", re.I | re.M),
        # hardcoded_secrets: baseline rule in three languages only; the
        # security lens's own detector covers hlasm.
        "hardcoded_secrets": None,
        # spec_exposure: the generic tag anchored to a `*` comment line (bms
        # verbatim).
        "spec_exposure": re.compile(
            r"^\*[^\n\[]{0,200}\[(?:[ \t]*SPEC[ \t]*-[ \t]*[0-9]{1,10}|spec|audit)\b[^\]\n]{0,300}\]",
            re.M | re.I,
        ),
        # ssr_boundaries: the CICS web / document API (cobol/pli verbatim).
        "ssr_boundaries": re.compile(
            r""
            + _EXEC
            + r"CICS\s+(?:WEB\s+[A-Z"
            + NATIONAL
            + r"]+|DOCUMENT\s+[A-Z"
            + NATIONAL
            + r"]+|SOAPFAULT|EXTRACT\s+(?:WEB|TCPIP|CERTIFICATE))\b",
            re.M | re.I,
        ),
        # events: CICS event processing's SIGNAL EVENT (pli verbatim). The
        # receiving side (WAIT/HANDLE AID) is concurrency's/listeners'. #12170: an ENF signal, an MQ connect and put.
        "events": re.compile(
            r"" + _EXEC + r"CICS\s+SIGNAL\s+EVENT\b"
            r"|" + _macro_with("ENFREQ", "ACTION", "SIGNAL") + r"|" + _call(r"MQPUT1?|MQCONNX?"),
            re.M | re.I,
        ),
        "dependency_injection": None,
        # macros (#2503's z ask): the macro-definition and conditional-
        # assembly directives -- MACRO/MEND/MEXIT, AIF/AGO/ANOP/ACTR, the SET
        # statements and their GBL/LCL declarations, AREAD, and MNOTE (a
        # compile-time diagnostic). The name field here may be a sequence
        # symbol (`.SKIP ANOP`) or a SET symbol (`&X SETA 1`), so the class
        # widens to `.`/`&` (bms's shape).
        "macros": re.compile(
            r"^(?:[.&]?" + _NAME + r")?[ \t]+"
            r"(?:MACRO|MEND|MEXIT|AIF|AGO|ANOP|ACTR|AREAD|MNOTE|SETA|SETB|SETC|GBLA|GBLB|GBLC|LCLA|LCLB|LCLC)" + _OPEND,
            re.M | re.I,
        ),
        # pointers: an address CONSTANT -- `DC A(sym)` / `DC V(external)` and
        # the literal forms `=A(sym)` / `=V(external)` -- takes and stores an
        # address (the address-of family). LA is EXCLUDED: load-address is
        # also assembler's everyday unsigned add (`LA R1,4(,R1)`), so counting
        # it would count increments (Rule 2's paradigm-alignment exclusion).
        # #12170: LARL only ever forms an address; AD / VD are the 64-bit constants; EXEC CICS ADDRESS is pli's.
        # The `=A(` literal arm walks the operands (`_OPERANDS`), so an `=A(` inside a quoted operand never counts.
        "pointers": re.compile(
            _STMT
            + r"DC[ \t]+[0-9]{0,4}[AV]D?L?[0-9]{0,2}\("
            + r"|"
            + _OPERANDS
            + r"=[0-9]{0,4}[AV]D?L?[0-9]{0,2}\("
            + r"|"
            + _STMT
            + r"LARL"
            + _OPEND
            + r"|"
            + _EXEC
            + r"CICS\s+ADDRESS\b",
            re.M | re.I,
        ),
        # memory_alloc: GETMAIN, its modern STORAGE OBTAIN form, CPOOL cell
        # pools, and the CICS GETMAIN command (cobol/pli verbatim). FREEMAIN /
        # STORAGE RELEASE are cleanup's alone (ruling 2026-12-29). #12170: 64-bit
        # storage (IARV64 / IARCP64 / IARST64), data spaces and the LE heap.
        "memory_alloc": re.compile(
            _STMT
            + r"(?:GETMAIN|GETPOOL)"
            + _OPEND
            + r"|"
            + _STMT
            + r"(?:STORAGE[ \t]+OBTAIN|CPOOL[ \t]+(?:BUILD|GET)|DSPSERV[ \t]+CREATE)\b"
            r"|"
            + _macro_with(r"IAR(?:V|CP|ST)64", "REQUEST", "GET(?:STOR|SHARED|COMMON)?|BUILD")
            + r"|"
            + _call("CEEGTST|CEECZST|CEECRHP")
            + r"|"
            + _EXEC
            + r"CICS\s+GETMAIN(?:64)?\b",
            re.M | re.I,
        ),
        # inline_asm: this IS assembly; nothing is inline in anything
        # (the assembly/agc_assembly ledger absence, verbatim).
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # telemetry: SNAP/SNAPX dump a formatted storage snapshot to a data
        # set, WTL writes to the system log, and the CICS diagnostic
        # emissions are cobol/pli verbatim (#2990). #12170: SMF records, the
        # system logger, the GTF trace and the CICS monitoring point.
        "telemetry": re.compile(
            _STMT
            + r"(?:SNAPX?|WTL|SMFE?WTM|IXGWRITE|GTRACE)"
            + _OPEND
            + r"|"
            + _EXEC
            + r"CICS\s+(?:WRITEQ\s+TD|WRITE\s+JOURNALNAME|WRITE\s+OPERATOR|DUMP\s+TRANSACTION|ENTER\s+TRACENUM|MONITOR)\b",
            re.M | re.I,
        ),
        # debug_prints: WTO/WTOR write a message to the operator console --
        # the operator-dialog family (#2878 routes dialog output here; pli's
        # DISPLAY precedent). #12170: TPUT / PUTLINE write to the TSO terminal.
        "debug_prints": re.compile(_STMT + r"(?:WTO|WTOR|TPUT|PUTLINE)" + _OPEND, re.M | re.I),
        # explicit_casts: the format-conversion instructions -- CVB/CVD
        # (binary <-> packed decimal, with Y/G forms) and PACK/UNPK
        # (zoned <-> packed). #12170: integer <-> floating point (CDGBR, CFEBR ...), decimal floating point <-> packed /
        # zoned, the bit move LDGR / LGDR (ruling 2026-12-28), the widening register loads (LGFR ...), the Unicode
        # converters (CU12 ...) and PKA / UNPKU.
        "explicit_casts": re.compile(
            _STMT + r"(?:CVB[YG]?|CVD[YG]?|PACK|UNPK[AU]?|PK[AU]"
            r"|C(?:[EDX]L?[FG]|L?[FG][EDX])[BT]?RA?|C[DX][SU]TR|C[SU][DX]TR|C[DX][ZP]T|C[ZP][DX]T"
            r"|LDGR|LGDR|LL?(?:G[FHB]|H)R|L(?:B|LC|LGC|LGT)R|CU(?:12|14|21|24|41|42|TFU|UTF))" + _OPEND,
            re.M | re.I,
        ),
        # panics_and_aborts: ABEND ends the task abnormally (the deliberate
        # high_risk_execution dual, #2878) and EXEC CICS ABEND is cobol's.
        "panics_and_aborts": re.compile(
            _STMT + r"ABEND" + _OPEND + r"|" + _EXEC + r"CICS\s+ABEND\b"
            # #12170: SVC 13 is the ABEND SVC itself; CALLRTM ends another task; the LE abend and condition-signal services.
            r"|"
            + _STMT
            + r"SVC[ \t]+(?:13|X'0D')"
            + _OPEND
            + r"|"
            + _macro_with("CALLRTM", "TYPE", "ABTERM|MEMTERM")
            + r"|"
            + _call("CEE3ABD|ILBOABN0|CEESGL|BPX[14]EXI"),
            re.M | re.I,
        ),
        # thread_sleeps: `STIMER WAIT,...` blocks the task for the interval
        # (WAIT is the first positional operand of the blocking form), and the
        # CICS DELAY/SUSPEND commands (cobol/pli verbatim). #12170: SET and REAL/TASK
        # schedule an exit after the interval: a timer call is a site of this family and
        # of concurrency (ruling 2026-12-11). The LE and z/OS UNIX sleeps and the timed CICS START / POST are cobol's.
        "thread_sleeps": re.compile(
            _STMT + r"STIMERM?[ \t]+(?:WAIT|REAL|TASK|SET)\b"
            r"|"
            + _call("CEE3DLY|CEEDLYM|BPX[14](?:SLP|CTW)")
            + r"|"
            + _EXEC
            + r"CICS\s+(?:START|POST)\b[^\n]{0,200}?\b(?:AFTER|INTERVAL)\b"
            r"|" + _EXEC + r"CICS\s+(?:DELAY|SUSPEND)\b",
            re.M | re.I,
        ),
        # bitwise_ops: the REGISTER logical instructions (N/O/X families) and the shifts. The storage forms
        # OI/NI/XI/OC/NC/XC are `field |= mask`: a compound bitwise assignment is a site here and of
        # state_mutation (ruling 2026-12-28, which ends the one-owner split of #2503). #12170: the register
        # immediates (NILL, OILF, XIHF ...) and the three-operand forms (NRK, SLLK ...).
        "bitwise_ops": re.compile(
            _STMT + r"(?:N|NR|NG|NGR|O|OR|OG|OGR|X|XR|XG|XGR"
            r"|SLL|SRL|SLA|SRA|SLDL|SRDL|SLDA|SRDA|SLLG|SRLG|SLAG|SRAG"
            r"|[NOX]Y|[NOX]IY?|[NOX]C|[NO]I[LH][LHF]|XI[LH]F|[NOX]G?RK|S[LR][LA]K)" + _OPEND,
            re.M | re.I,
        ),
        # sync_locks: the serialization primitives -- compare-and-swap
        # (CS/CDS and 64-bit forms), TEST AND SET, the ENQ/DEQ/RESERVE
        # resource-serialization macros, and CICS ENQ (pli verbatim).
        "sync_locks": re.compile(
            # #12170: PLO, the interlocked-update loads (LAA, LAOG ...), ISGENQ, SETLOCK, latches, UNIX semaphores, and
            # the release side of the CICS ENQ (ruling 2026-12-29).
            _STMT
            + r"(?:CD?S[GY]?|CSST|TS|PLO|LAAL?G?|LA[NOX]G?|ENQ|DEQ|RESERVE|ISGENQ|SETLOCK)"
            + _OPEND
            + r"|"
            + _call("ISGLOBT|ISGLREL|BPX[14]SOP")
            + r"|"
            + _EXEC
            + r"(?:CICS\s+(?:ENQ|DEQ)|SQL\s+LOCK\s+TABLE)\b",
            re.M | re.I,
        ),
        # immutability_locks (#2772): `name EQU value` declares a named
        # assembly-time constant -- the restricted constant-declaration form
        # distinct from the general-purpose (DC/DS) binding -- and RSECT
        # marks a control section read-only, where CSECT (the default) would
        # permit store instructions into it.
        "immutability_locks": re.compile(
            r"^(?:" + _NAME + r")[ \t]+(?:EQU[ \t]+\S|RSECT" + _OPEND + r")",
            re.M | re.I,
        ),
        # cleanup (#2888): CLOSE releases the open data set (`CLOSE (DCB)`),
        # FREEMAIN/STORAGE RELEASE return storage, FREEPOOL releases buffer pools, and the SQL cursor
        # CLOSE and CICS browse/spool teardown are cobol/pli verbatim.
        "cleanup": re.compile(
            _STMT + r"CLOSE[ \t]+[(A-Z" + NATIONAL + r"a-z@#$]"
            r"|" + _STMT + r"(?:FREEMAIN|FREEPOOL)" + _OPEND + r"|" + _STMT + r"STORAGE[ \t]+RELEASE\b"
            r"|" + _EXEC + r"SQL\s+CLOSE\b"
            r"|" + _EXEC + r"CICS\s+(?:ENDBR|SPOOLCLOSE|DELETE|FREE\s+CHILD|FREEMAIN(?:64)?|DELETEQ|RELEASE)\b"
            # #12170: discarding a load module, cell pool, data space, 64-bit storage, dataset, VSAM record or handle.
            r"|" + _STMT + r"(?:DELETE[ \t]+(?:EP|EPLOC|DE)=|CPOOL[ \t]+(?:DELETE|FREE)\b|DSPSERV[ \t]+DELETE\b"
            r"|ERASE[ \t]+RPL=|SCRATCH[ \t]+[\w(])"
            r"|"
            + _macro_with(r"IAR(?:V|CP|ST)64", "REQUEST", "DETACH|FREE|DELETE")
            + r"|"
            + _macro_with("EZASMI", "TYPE", "CLOSE|SHUTDOWN|TERMAPI")
            + r"|"
            + _call("CEEFRST|CEEDSHP|MQCLOSE|MQDISC|BPX[14]CLO"),
            re.M | re.I,
        ),
        # encapsulation (#2766): no declaration-position marker excludes a
        # name from the public surface -- a symbol is external only if a
        # section/ENTRY declares it, and every other label is file-local by
        # LEXICAL SCOPE, which the contract rules out (perl my / shell local
        # precedent). Stated absence.
        "encapsulation": None,
        # listeners: the receiving side of the terminal/session -- CICS
        # RECEIVE/CONVERSE/HANDLE AID (cobol/pli verbatim). #12170: an ENF listener, the attention, termination and
        # dynamic exits, an XCF message / group exit, a UNIX signal handler, and MQ get / subscribe / callback.
        # ESTAE / ESPIE / SETFRR stay safety's.
        "listeners": re.compile(
            r"" + _EXEC + r"CICS\s+(?:RECEIVE|CONVERSE|HANDLE\s+AID)\b"
            r"|" + _STMT + r"(?:STAX[ \t]+[\w@#$(]|RESMGR[ \t]+ADD\b)"
            r"|"
            + _macro_with("ENFREQ", "ACTION", "LISTEN")
            + r"|"
            + _macro_with("CSVDYNEX", "REQUEST", "ADD")
            + r"|"
            + _STMT
            + r"IXCJOIN[ \t]+[^ \t\n]{0,200}?,(?:MSG|GRP)EXIT="
            r"|" + _call("BPX[14]SIA|MQGET|MQSUB|MQCB"),
            re.M | re.I,
        ),
        # test_skip: no test framework, so no skip marker.
        "test_skip": None,
        # --- HYBRID DOMAIN SENSORS ---
        # auth_middleware (#3004): RACROUTE is the SAF interface -- REQUEST=VERIFY
        # builds/destroys a user's ACEE (sign-on) and REQUEST=AUTH asks RACF whether
        # the caller may touch a resource -- and RACHECK/RACINIT/RACDEF/FRACHECK are
        # its pre-SAF ancestors, same statement shape. The CICS command-level auth
        # vocabulary and embedded EXEC SQL GRANT/REVOKE are cobol/pli verbatim.
        # #12170: TESTAUTH asks whether the caller is authorized; VERIFY TOKEN is cobol's.
        "auth_middleware": re.compile(
            _STMT
            + r"(?:RACROUTE|RACHECK|FRACHECK|RACINIT|RACDEF|TESTAUTH)"
            + _OPEND
            + r"|"
            + _EXEC
            + r"CICS\s+(?:SIGNON|SIGNOFF|(?:VERIFY|CHANGE)\s+(?:PASSWORD|PHRASE)|VERIFY\s+TOKEN|QUERY\s+SECURITY)\b"
            r"|" + _EXEC + r"SQL\s+(?:GRANT|REVOKE)\b",
            re.M | re.I,
        ),
        # serialization_parsing: the CICS TRANSFORM command (pli verbatim);
        # HLASM itself has no format codec. #12170: the z/OS JSON and XML System Services parsers.
        "serialization_parsing": re.compile(
            r"" + _EXEC + r"CICS\s+TRANSFORM\b|" + _call("HWTJ(?:PARS|SERI)|GXL[14]PRS"), re.M | re.I
        ),
        # regex_execution: no regular-expression facility -- TR/TRT are table
        # translate/scan operations that take no pattern (pli's INDEX/VERIFY
        # exclusion verbatim).
        "regex_execution": None,
        # time_date_logic: the TIME macro, the store-clock instructions
        # (STCK/STCKF/STCKE) and TOD conversion (CONVTOD), plus CICS
        # ASKTIME/FORMATTIME/CONVERTTIME (cobol/pli verbatim).
        "time_date_logic": re.compile(
            _STMT
            # #12170: TIMEUSED reads the task's CPU clock; STCKCONV / STCKSYNC; the LE date services are cobol's.
            + r"(?:TIME|STCK[FE]?|CONVTOD|TIMEUSED|STCKCONV|STCKSYNC)"
            + _OPEND
            + r"|"
            + _call("CEE(?:GMTO?|DATM|DATE|LOCT|SECS|SECI|ISEC|DAYS|DYWK|UTC)")
            + r"|"
            + _EXEC
            + r"CICS\s+(?:ASKTIME|FORMATTIME|CONVERTTIME)\b",
            re.M | re.I,
        ),
        # ipc_rpc_bridges (#2503's y ask): the CICS bridge macros DFHEIENT/
        # DFHEIRET (command-level entry/return -- the translator-managed
        # boundary into CICS), the CICS program-control and channel
        # vocabulary (cobol/pli verbatim), the z/OS LINK/XCTL supervisor
        # macros (running another load module -- CICS LINK/XCTL's native
        # ancestors, same operand shape as LOAD's), the embedded SQL/DLI
        # bridge, and the DL/I call interface. A plain BALR to a local label
        # crosses no boundary and never counts.
        "ipc_rpc_bridges": re.compile(
            _STMT
            + r"DFHEI(?:ENT|RET)"
            + _OPEND
            + r"|"
            + _STMT
            + r"(?:LINKX?|XCTLX?)[ \t]+(?:EP|EPLOC|DE|SF)="
            + r"|"
            + _EXEC
            + r"CICS\s+(?:LINK|XCTL|START|RETURN|RUN\s+TRANSID|INVOKE\s+(?:APPLICATION|SERVICE|WEBSERVICE))\b"
            r"|" + _EXEC + r"CICS\s+(?:PUT|GET|MOVE)\s+CONTAINER\b"
            r"|" + _EXEC + r"SQL\s+(?:CONNECT|CALL)\b"  # owner ruling 2026-12-29 (#12170): ordinary SQL / DL/I is io's
            r"|" + _STMT + r"CALL[ \t]+(?:ASMTDLI|AIBTDLI|CEETDLI)\b"
            # #12170: sockets, z/OS UNIX pipes and message queues, XCF messaging, the cross-memory Program Call, the EXCI
            # call and the CPI-C / APPC conversation verbs.
            r"|"
            + _macro_with("EZASMI", "TYPE", r"SOCKET|CONNECT|ACCEPT|BIND|LISTEN|SEND(?:TO|MSG)?|RECV(?:FROM|MSG)?")
            + r"|"
            + _STMT
            + r"(?:(?:IXCJOIN|IXCMSG[IO]X?)"
            + _OPEND
            + r"|PC[ \t]+\w{0,8}\()"
            r"|"
            + _call(
                r"EZASOKET|DFHXCIS|BPX[14](?:PIP|SOC|CON|ACP|BND|LSN|SND|RCV|STO|RFM|SMS|RMS|QSN|QRC)"
                r"|CM(?:INIT|ALLC|ACCP|SEND|RCV)|ATB(?:ALLOC|ALC[256]|SEND|RCVW|RCVI|GETC)"
            )
            + r"|"
            + _EXEC
            + r"CICS\s+(?:ALLOCATE|CONNECT\s+PROCESS)\b",
            re.M | re.I,
        ),
        # system_config_mutation (#3084): contract-level absence. deferred, see
        # 3084: the authorized system-macro surface can rewrite system state,
        # but no anchored idiom has measured corpus incidence yet.
        "system_config_mutation": None,
    },
}
