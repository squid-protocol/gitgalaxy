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

from .._shared_patterns import (
    CALLS_OUT_CALL_VERB,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)

# #7207: x86 / ARM register names and a destination operand (register, or a `[mem]` with an optional size word).
_ASM_REG = r"(?:[er]?[abcd]x|[abcd][lh]|[er]?[sd]i|[er]?[sb]p|r\d{1,2}[dwb]?|[xw]\d{1,2}|sp|lr|pc)\b"
_ASM_DST = r"(?:" + _ASM_REG + r"|(?:(?:byte|word|dword|qword)[ \t]+(?:ptr[ \t]+)?)?\[[^\]\n]{1,60}\])"

_NOT_DIRECTIVE = r"(?<!\.)"

# #12191: `state_mutation` is a read-modify-write mnemonic, or a store whose DESTINATION is memory. Each arm is read
# at one instruction position (so one statement is one hit). A register destination, a load, `cmp` / `test` and `push`
# are not counted.
_ASM_STATEMENT = r"^[ \t]*(?:[A-Za-z_.$@][\w.$@]*:[ \t]*)?(?:(?:lock|xacquire|xrelease);?[ \t]+)?"
_ASM_RMW = r"(?:xchg|cmpxchg(?:8b|16b)?|xadd|inc|dec|neg|not)[bwlq]?\b"
# x86 mnemonics that write their destination operand.
_ASM_X86_WRITE = (
    r"(?:mov|movnti|movdq[au]|mov[au]p[sd]|movs[sd]|mov[dq]|vmov[a-z0-9]{1,8}"
    r"|add|adc|sub|sbb|and|or|xor|shl|shr|sal|sar|rol|ror|rcl|rcr|bts|btr|btc|pop|set[a-z]{1,3}|fstp?|fisttp|fistp?)"
)
# Intel / NASM / MASM: the destination comes first and is `<size> ptr ...`, `[...]` or `table[...]`.
_ASM_SIZE = r"(?:byte|word|dword|qword|tbyte|tword|oword|xmmword|ymmword|zmmword)[ \t]+"
_ASM_INTEL_STORE = (
    _ASM_X86_WRITE
    + r"[ \t]+(?:"
    + _ASM_SIZE
    + r"ptr[ \t]|(?:"
    + _ASM_SIZE
    + r")?(?:[c-gs]s:[ \t]*)?(?:[A-Za-z_]\w{0,60})?\[)"
)
# AT&T: the destination is the LAST operand, a memory reference `disp(%base,%index,scale)`.
_ASM_ATT_STORE = (
    _ASM_X86_WRITE
    + r"[bwlq]?[ \t]+(?:[^;#\n]{0,60},[ \t]*)?(?:%[c-gs]s:)?[\w.$@+\-*]{0,60}\((?=[ \t]*[%,])[^)\n]{1,40}\)"
    r"(?=[ \t]*(?:$|[#;]|//|/\*))"
)
# x86 string stores: the destination is implicit (`[rdi]`).
_ASM_STRING_STORE = r"(?:rep[a-z]{0,2}[ \t]+(?:stos|movs)[bwdq]|(?:stos[bwdq]|movs[bwq])(?=[ \t]*(?:$|[#;])))\b"
# ARM / AArch64 stores and atomics: the memory operand is the `[...]` (a register list `{...}` for `stm`).
_ASM_ARM_STORE = (
    r"(?:(?:str(?:s?[bh]|d)?|stur[bh]?|stp|stnp|stlr[bh]?|stl?xr[bh]?|stl?xp|vstr|vst[1-4]|st[1-4]"
    r"|(?:ld(?:add|clr|eor|set)|swp|cas)(?:al|a|l)?[bh]?)(?:\.(?:[wn]|\d{1,2}))?[ \t]+[^;\n]{0,80}\["
    r"|(?:stm(?:ia|ib|da|db|fd|ea|fa|ed)?|vstm(?:ia|db)?)(?:\.w)?[ \t]+[^;\n]{0,40}\{)"
)
# RISC-V, MIPS and PowerPC stores: `sw rs, off(base)`.
_ASM_RISC_STORE = (
    r"(?:c\.)?(?:s[bhwd](?:sp|c1|l|r)?|fs[bhwdq](?:sp)?|st[bhwd](?:u|x|ux)?|sc\.[wd](?:\.[a-z]{2,4})?"
    r"|amo[a-z]{3,4}\.[wd](?:\.[a-z]{2,4})?)[ \t]+[^;\n]{0,80}\([^)\n]{1,40}\)"
)
_ASM_STATE_MUTATION = (
    _ASM_STATEMENT
    + r"(?:"
    + r"|".join((_ASM_RMW, _ASM_INTEL_STORE, _ASM_ATT_STORE, _ASM_STRING_STORE, _ASM_ARM_STORE, _ASM_RISC_STORE))
    + r")"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "x86-64 (NASM/GAS) & ARMv8 (AArch64) - Backwards Compatible",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard assembly, GNU Assembler, NASM, MASM, and architecture-specific extensions.
    "extensions": [
        ".asm",
        ".s",
        ".S",
        ".inc",
        ".nasm",
        ".s64",
        ".masm",
        ".arm",
        ".a51",
        # #5624: Argonaut / Devpac / vasm sources (DOOM-FX: `.a` code, `.i` includes). Both are
        # contested (static-library archives, SWIG/preprocessed C), so they join COLLISION_FREQUENCIES
        # and are assembly only on the dialect evidence in `internal_discriminator` below.
        ".a",
        ".i",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Assembly is assembled directly to machine code; no extensionless exact configurations exist.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, linker scripts (.ld), and build systems acting as disambiguation anchors to resolve .inc or .s files.
    "discriminators": [
        ".asm",
        ".s",
        ".S",
        ".c",
        ".cpp",
        ".ld",
        "Makefile",
        "CMakeLists.txt",
    ],
    # EXECUTION SIGNATURES: Assembly is compiled/assembled to binary; no shebangs exist.
    "shebangs": [],
    # #5624: collision resolution for `.a` / `.i` / `.inc` / `.asm`: the 68k / 65816 / SuperFX
    # assemblers' export and section statements (`xdef`/`xref`, a lone `public NAME`, `section NAME`
    # with an optional `,CODE`), `include x.i`, and `name var ...` / `name macro` definitions. HLASM and the other `.inc` claimants never write them in operation
    # position. Registered before hlasm, so nothing here may match an HLASM member (no EQU/MACRO).
    "extensions_needing_discriminator": [".a", ".i"],
    "internal_discriminator": re.compile(
        r"^[ \t]+(?:xdef|xref)[ \t]+[A-Za-z_]"
        r"|^[ \t]+public[ \t]+[A-Za-z_]\w{0,63}[ \t]*(?:;[^\n]{0,200})?$"
        r"|^[ \t]+include[ \t]+[\w./\\-]{1,100}\.i\b"
        r"|^[A-Za-z_]\w{0,63}[ \t]+(?:var[ \t]+[$%#(\w-]|macro\b)"
        r"|^[ \t]+section[ \t]+[A-Za-z_]\w{0,63}(?:,[ \t]*(?:code|data|bss)\w{0,8})?[ \t]*(?:;[^\n]{0,200})?$",
        re.M | re.I,
    ),
    # UPGRADED: Maps to Family 8 (Singular/Unique)
    # Rationale: Uses unique line delimiters ';' (NASM/Intel) and '#' (GAS/ARM).
    "lexical_family": "line_exclusive",
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_CALL_VERB,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions only. EXCLUDES system exits/halts (Error Exits) and, since
        # #2764, every UNCONDITIONAL control transfer.
        #
        # BUG FIX #2764: this alternation used to carry `jmp|call|ret|b|bl|bx|blr`
        # alongside the conditional jumps. None of those is a decision -- `call` is
        # a call, `ret` is a return, `jmp`/`b`/`bl`/`bx`/`blr` are unconditional
        # transfers -- yet `branch` feeds avg_func_complexity, max_func_complexity,
        # func_internal_density, cog_raw, control_flow_ratio and
        # risk_cognitive_load, all of which are decision-DENSITY measures. Counting
        # calls and returns made cognitive load track how many subroutines a file
        # has, which `functions_found` already measures (measured against the
        # keyword-rosetta control corpus: 23 of 25 branch hits were call/ret/jmp,
        # avg_func_complexity +811% over the cross-language median).
        # #2545 already settled the same question for high-level languages when it
        # took bare `return` out of `branch` in kotlin/apex/objective-c/
        # powershell/solidity/zig; `ret` IS `return`, and no other language's
        # `branch` rule counts its call syntax. Per that precedent the tokens are
        # RELOCATED to `structural_boundaries` (Rule 3), not deleted -- so
        # control_flow_ratio's denominator is unchanged and no signal is lost.
        # Side effect: ARM's single-letter `b` mnemonic no longer inflates `branch`
        # from prose/paths (the filename inside `%include "b.asm"` matched
        # `\bb\b`); that false positive moves with the token to the bulk
        # structural signal, where it is not a decision claim.
        "branch": re.compile(
            r"\b(je|jne|jz|jnz|ja|jb|jl|jg|jge|jle|jae|jbe|cbz|cbnz|tbz|tbnz|beq|bne|loop)\b",
            re.I,
        ),
        # 2. args (Calls & Signatures With Arguments)
        # Assembly uses ABI registers for parameter coupling. Also covers the
        # legacy 8/16-bit x86 register forms (al/ah/ax, etc.) and the r8/r9
        # sub-register suffixes (r8d/r8w/r8b), since this language's own
        # _meta declares it "Backwards Compatible" and real corpus code
        # (e.g. 16-bit real-mode bootloaders) uses exactly these forms for
        # register-coupling. (#856 follow-up) Previously `[er][89]` matched
        # the nonexistent registers "e8"/"e9" while failing to match the
        # real r8d/r9d/r8w/r9w/r8b/r9b forms, since the trailing `\b` never
        # fires between two word characters (the digit and the size suffix).
        "args": re.compile(
            r"\b([er]di|[er]si|[er]dx|[er]cx|r[89][dwb]?|x[0-7]|w[0-7]|v[0-7]|xmm[0-7]|r[0-7]"
            r"|a[xhl]|b[xhl]|c[xhl]|d[xhl]|si|di)\b",
            re.I,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Data movement, arithmetic primitives, and unconditional control transfer
        # (calls, returns and unconditional jumps -- structure, not decisions;
        # #2764 relocated those here out of `branch`, the same "relocate, not
        # delete" branch #2545 took for objective-c/solidity `return`).
        # EXCLUDES: Linker visibility (api) and sections (globals).
        # Longest-first ordering on the `blr|bl|bx|b` family keeps the alternation
        # from having to backtrack off the single-letter ARM mnemonic.
        "structural_boundaries": re.compile(
            r"\b(mov(?:abs|[sz]x|[bwlq]|aps|ups|dqu)?|vmov[a-z]+|lea|ldr[s]?[bhw]?|str[bhw]?|push|pop|add|sub|inc|dec|mul|imul|div|idiv|nop|ldp|stp"
            r"|jmp|call|ret|blr|bl|bx|b)\b",
            re.I,
        ),
        # 4. func_start (Executable Logic Anchors)
        # Subroutine entry points. EXCLUDES data labels or local loop markers.
        # The trailing negative lookahead is the generic-assembly counterpart to
        # agc_assembly's "label must be followed by a real opcode" positive lookahead,
        # inverted for the own-line-label convention this dialect uses: a label whose
        # colon is followed (same line, or the very next line) only by a pure
        # data-emission / location-counter directive (`.asciz`, `.byte`, `.org`,
        # `.endobj`, NASM `db`/`resb`/`times`, ...) is a data object, not a subroutine
        # entry -- e.g. cosmopolitan/ape.S's `ape.mbrpad:` / `.org 0x1b4`
        # (assembly/function/existence/agree[gitgalaxy]_vs[ctags], the mirror of
        # agc_assembly's own data-label win). Section/visibility/type/align directives
        # are deliberately NOT in the list -- those legitimately sit between a real
        # function's label and its first instruction.
        # #5624: a COLUMN-0 label with no colon, alone on its line and followed (past blank lines) by an
        # indented instruction, is an entry too -- the Argonaut / Devpac / vasm convention (`_RLInitIRQ`
        # / `\tmode 'A!'`). `name equ ...`, `name macro` and `name dc.b ...` keep their statement on the
        # label's line, and a label before `dc`/`ds`/`equ`/... is data, so neither matches. Exports
        # (`public`/`xdef`) are not required: like the colon form, every code label is a unit, except
        # the dialect's own local-label convention, a name ending in three or more digits (`FIC200`).
        "func_start": re.compile(
            r"^(?:[ \t]*(?!\.L|\.LC|\d|\.text|\.data|\.bss)(?=[a-zA-Z_?@.][a-zA-Z0-9_.$?@]*[ \t]*:"
            r"(?![ \t]*(?:\r?\n[ \t]*)?"
            r"(?:\.(?:org|endobj|asciz|ascii|string|byte|hword|short|word|long|int|value"
            r"|quad|octa|single|double|float|fill|space|skip|zero|incbin)"
            r"|d[bwdq]|res[bwdq]|times)\b))"
            r"|(?!(?i:end|endm|endc|endif|else|even|mend)\b)(?![A-Za-z_?@][A-Za-z_?@$]*[0-9]{3,}\b)"
            r"(?=[A-Za-z_?@][A-Za-z0-9_$?@]*[ \t]*(?:;[^\n]{0,200})?\r?\n"
            r"(?:[ \t]*(?:;[^\n]{0,200})?\r?\n){0,6}"
            r"[ \t]+(?!(?i:d[cs](?:\.[bwl])?|dcb|rs(?:\.[bwl])?|d[bwdq]|res[bwdq]|equ|set|var|macro|reg|org|times"
            r"|include|incbin|section|xdef|xref|public|global|end[a-z]?)\b)[A-Za-z_?@.]))"
            r"([a-zA-Z_?@.][a-zA-Z0-9_.$?@]*)",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # Maps to assembler structure definition macros.
        "class_start": re.compile(
            r"^[ \t]*(?:(?:struc|STRUCT|\.struct)[ \t]+[a-zA-Z_?@.][a-zA-Z0-9_.$?@]*|[a-zA-Z_?@.][a-zA-Z0-9_.$?@]*[ \t]+(?:struc|STRUCT|\.struct))\b",
            re.M | re.I,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # Stack preservation and defensive frame setups.
        # C2: frame mechanics/alignment are structure; CFI/pointer-auth hardening stays.
        "safety": re.compile(
            r"\b(endbr64|paciasp|autiasp|bti|retab)\b",
            re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: indirect jumps and interrupt disabling)
        # Indirect jumps and hardware interrupt disabling.
        "safety_bypasses": re.compile(
            r"\b(?:jmp|call)\s+(?:\*|\[|[er]?[abcd]x|r\d+)\b|\bbr\s+[xw]\d+\b|\b(cli|msr\s+daifclr)\b",
            re.I,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # CPU halts and debug traps. EXCLUDES prints (Phase 5).
        "high_risk_execution": re.compile(r"\b(hlt|int\s+3|brk|ud2|sys_exit|sys_kill)\b", re.I),
        # 9. io (I/O & Network Boundaries)
        # System calls and hardware I/O ports.
        "io": re.compile(
            # #2841 contract C1: bare in/out matched comment prose; the
            # instruction form is line-anchored with an operand.
            r"^[ \t]*(?:in|out)[ \t]+[a-z0-9]|\b(?:ins[bdw]|outs[bdw]|syscall|svc|int\s+0x80|sys_read|sys_open)\b",
            re.I | re.M,
        ),
        # 10. api (Public / Exported Surface)
        # Linker-visible global exports.
        # BUG FIX #2730 (api contract): `EXTERN`/`IMPORT` declare a symbol
        # defined in *another* translation unit -- they make an outside name
        # visible HERE, the opposite direction from the contract ("a
        # declaration that makes a named function or type visible outside
        # this file"). Dropped; the remaining directives all publish a local
        # symbol to the linker.
        "api": re.compile(
            r"^[ \t]*(?:\.global|\.globl|global|EXPORT|PUBLIC)\b",
            re.M | re.I,
        ),
        # #2774: the ORPHAN-CENSUS EXEMPTION -- see the matching note in
        # shell.py. This rule captures the exported NAME (not the visibility
        # modifier the `api` rule matches), and `_is_orphan` discounts only that
        # capture's own span, so naming a function in an export statement stops
        # counting as a use. Leading `_` keeps it out of `coding_analysis`'s
        # rule loop and the counts schema, the same way `_scope_filters` does.
        "_visibility_export": re.compile(
            r"^[ \t]*(?:\.global|\.globl|global|EXPORT|PUBLIC)[ \t]+([a-zA-Z_.$][\w.$]*)",
            re.M | re.I,
        ),
        # 11. flux (State Mutation)
        # Read-modify-write mnemonics and writes into memory.
        "state_mutation": re.compile(
            # #2765 contract (fallback family), #12191: see `_ASM_STATE_MUTATION`. Anchoring to the statement start
            # keeps `inc` from matching the `.inc` of an `include` directive.
            _ASM_STATE_MUTATION,
            re.I | re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # #7207: an instruction's shape (operands: a register or `[mem]` destination, a symbol-like branch target,
        # a pushed/popped register), not just the mnemonic.
        "dead_code": re.compile(
            commented_keyword_statement(
                "jmp|call|mov|push|pop|cmp|add|sub",
                marker=r"(?:;|#|//)",
                extra=r"(?:(?<=mov)|(?<=add)|(?<=sub)|(?<=cmp))[ \t]+" + _ASM_DST + r"[ \t]*,[ \t]*[^\n]{1,60}(?m:$)"
                r"|(?:(?<=jmp)|(?<=call))[ \t]+(?:(?:short|near|far)[ \t]+)?"
                r"(?:[\w.@$]*[_.@$\d][\w.@$]*|\[[^\]\n]{1,60}\]|" + _ASM_REG + r")[ \t]*(?m:$)"
                r"|(?:(?<=push)|(?<=pop))[ \t]+(?:"
                + _ASM_REG
                + r"|\[[^\]\n]{1,60}\]|0x[\da-f]{1,16}|\d{1,10})[ \t]*(?m:$)",
            ),
            re.I,
        ),
        # 13. doc (Structured Documentation)
        # #2882 contract C4: doc counts the block, not the author tag -- @author is ownership's alone.
        "doc": re.compile(r"^[;#@/|]+\s*@(?:param|return|brief|note)", re.M | re.I),
        # 14. test (Testing & Assertions)
        # #2853 contract C3/C1: dropped the `(?i)` bare prose menu
        # `describe|expect|assert` (comment vocabulary, and a linker `ASSERT(`
        # guard is safety's, not a test). The real test surface in the corpus is
        # the nasm/masm `testcase` macro table (kept, case-insensitively) and a
        # call-anchored `it(`.
        "test": re.compile(r"(?i)\bTestCase\b|\bit[ \t]*\("),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            r"\b(lock|xadd|mfence|lfence|sfence|dmb|dsb|isb|ldxr|stxr|ldaxr|stlxr)\b",
            re.I,
        ),
        # 16. ui_framework
        "ui_framework": None,
        # 17. closures
        "closures": None,
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract corollary 4: a section switch (`.data`, `section .bss`)
            # is a region header, not shared state (#2805's WORKING-STORAGE
            # precedent); the global is the labeled storage the region holds
            # (`buf: resd 4`, `msg: .asciz "x"`, `.comm sym,4`).
            # #2859: the label may also sit on its own line with the storage
            # directive on the next (`msg:\n    .asciz "x"`) -- the third arm
            # catches that two-line form. The directive allow-list keeps a label
            # followed by an *instruction* (`loop:\n  mov ...`) from matching.
            r"^[ \t]*(?:\.comm|\.lcomm)[ \t]+[A-Za-z_.$][\w.$]*"
            r"|^[ \t]*[A-Za-z_.$][\w.$]*:?[ \t]+(?:\.(?:byte|word|long|quad|short|int|octa|space|zero|skip|fill|ascii|asciz|string|hword|xword)|d[bwdqt]|res[bwdqt])\b"
            r"|^[ \t]*[A-Za-z_.$][\w.$]*:[ \t]*\n[ \t]*(?:\.(?:byte|word|long|quad|short|int|octa|space|zero|skip|fill|ascii|asciz|string|hword|xword)|d[bwdqt]|res[bwdqt])\b",
            re.M | re.I,
        ),
        # 19. decorators
        "decorators": None,
        # 20. generics
        "generics": None,
        # 21. comprehensions (Iterators / Comprehensions)
        # Instruction repetition prefixes.
        "comprehensions": re.compile(
            r"^[ \t]*(?:%rep|\.rept|\.irp)\b|\b(?:rep|repe|repne|repz|repnz)\b",
            re.M | re.I,
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # FPU, SSE, AVX, and NEON instructions.
        "scientific": re.compile(
            r"\b(fadd|fsub|fmul|fdiv|fsqrt|vadd[ps][sd]|vsub[ps][sd]|vmul[ps][sd]|fmla|fmov)\b",
            re.I,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # Complex SIB addressing and block replication.
        "reflection_metaprogramming": re.compile(r"\[\s*[a-zA-Z0-9_]+\s*\+\s*[a-zA-Z0-9_]+\s*\*\s*\d+", re.I),
        # 24. import (Dependency Inclusions)
        "import": re.compile(r"^[ \t]*(?:%include|\.include|\.incbin|INCLUDE|INCLUDELIB)\b", re.M | re.I),
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:%include|\.include|\.incbin|INCLUDE|INCLUDELIB)\s+(?:['\"]([^'\"]+)['\"]|([^'\"\s]+))",
            re.M | re.I,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `Copyright:` out; @author is ownership's (doc released it, C4)
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:[;#@|]+|//+|/\*+|\*+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.M | re.I,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        # #7064: `.stub` / `.hack` is a directive (a macro name in code), not a comment marker: 52 hits in one real file
        "planned_debt": re.compile(_NOT_DIRECTIVE + "(?:" + GLOBAL_PLANNED_DEBT.pattern + ")", re.I),
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": re.compile(_NOT_DIRECTIVE + "(?:" + GLOBAL_FRAGILE_DEBT.pattern + ")", re.I),
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit|rfc)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries
        "ssr_boundaries": None,
        # 32. events (Event Emitters / Pub-Sub)
        # Interrupt vectors and exception handlers.
        "events": re.compile(
            r"\b(int\s+(?:0x)?[0-9a-fA-F]+|iret[qd]?|reti|svc|hvc|smc)\b|^[ \t]*(?:vector|handler|isr)_[a-zA-Z0-9_]+:",
            re.M | re.I,
        ),
        # 33. dependency_injection
        "dependency_injection": None,
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(
            r"^[ \t]*(?:%macro|\.macro|%endmacro|\.endm|%define|\.equ|\.set|#define)\b",
            re.M | re.I,
        ),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Raw memory addressing and dereferencing.
        "pointers": re.compile(r"(?i)(?:byte|word|dword|qword)[ \t]+ptr[ \t]*\[[^\]]*\]|\[[^\]]+\]"),
        # 36. memory_alloc (Manual Memory Management)
        "memory_alloc": re.compile(
            r"\b(?:call|bl)\s+(?:_?malloc|_?calloc)\b|\b(?:sys_mmap|sys_brk)\b",
            re.I,
        ),
        # 37. inline_asm
        "inline_asm": None,  # This is base assembly.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(?:call|bl)\s+(?:log_info|log_error|log_warn|log_debug|syslog)\b",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(r"\b(?:call|bl)\s+(?:printf|puts|sys_write)\b", re.I),
        # # 40. explicit_casts (Explicit Type Casting)
        # #12203: a conversion or extension instruction (the string moves `movsb` / `movsd` are not), or a size override
        # (`dword ptr [x]`, NASM `dword [x]`). The instruction takes the override on its own line with it: one site.
        "explicit_casts": re.compile(
            r"(?<![^\n])[ \t]*(?:[\w.$@?]{1,80}:[ \t]*)?"
            r"(?:v?f?cvt[a-z0-9]{0,20}(?:\.[a-z0-9]{1,4}){0,3}|[su]cvtf"
            r"|mov[sz]x|movsxd|movz(?:b[wlq]|w[lq])|movs(?:b[wlq]|w[lq]|lq)"
            r"|cbw|cwde|cdqe|cwd|cdq|cqo|cbtw|cwtl|cwtd|cltd|cltq|cqto"
            r"|[su]xt[bhw](?:16)?(?:\.w)?|[sz]ext\.[bhw]|fild|fist(?:tp|p)?)"
            r"(?![\w.:])(?![ \t]+(?:d[bwdq]|equ)\b)"
            r"(?:[^\n;]{0,80}?(?:\b(?:byte|word|dword|qword|tbyte|fword|oword|xmmword|ymmword|zmmword)[ \t]+ptr\b"
            r"|(?<![.\w])(?:byte|word|dword|qword|tword|oword|yword|zword)[ \t]*\[))?"
            r"|\b(?:byte|word|dword|qword|tbyte|fword|oword|xmmword|ymmword|zmmword)[ \t]+ptr\b"
            r"|(?<![.\w])(?:byte|word|dword|qword|tword|oword|yword|zword)[ \t]*\[",
            re.I,
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # Hard execution destruction and unrecoverable hardware exceptions. [cite: 780]
        "panics_and_aborts": re.compile(r"(?i)\b(?:hlt|ud2|brk|svc|int[ \t]+3)\b"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # Forcing hardware threads to sleep or pause execution. [cite: 781]
        "thread_sleeps": re.compile(r"(?i)\b(?:pause|hlt|wfi|wfe)\b"),
        # 43. bitwise_ops (Bitwise Operations)
        # Low-level byte manipulation natively supported by the instruction set. [cite: 782]
        "bitwise_ops": re.compile(
            r"(?i)\b(?:(?:and|or|xor|not|shl|shr|sal|sar|rol|ror|rcl|rcr|bt[src])[bwlq]?"
            # #12200: the ARM (with the flag-setting `s`), RISC-V / MIPS and SIMD spellings. popcnt / bsf are library-like
            # bit queries, `test` / `bt` only set flags: not sites.
            r"|(?:and|orr|eor|bic|orn|eon|mvn|lsl|lsr|asr)s|orr|eor|bic|orn|eon|mvn|lsl|lsr|asr|andn|andi|ori|xori|nor|shld|shrd"
            r"|s(?:ll|rl|ra)(?:i|v|iw|w)?|v?(?:pand|pandn|por|pxor|psll(?:[wdq]|dq)|psrl(?:[wdq]|dq)|psra[wd]))\b"
        ),
        # 44. sync_locks (Resource Management & Stability)
        # Explicit hardware coordination to prevent race conditions (e.g., atomic instructions, memory barriers). [cite: 783]
        "sync_locks": re.compile(r"(?i)\b(?:lock|xchg|cmpxchg|stxr|ldxr|dmb|dsb|isb)\b"),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # Explicit locking of data to prevent mutation (e.g., read-only data sections or constants). [cite: 784]
        "immutability_locks": re.compile(r"(?i)\bequ\b|\.(?:rodata|rdata)\b"),
        # 46. cleanup (Resource Cleanup / Teardown)
        # Assembly relies on manual memory management via standard instructions, lacking dedicated cleanup APIs. [cite: 785]
        "cleanup": re.compile(r"\b(?:call|bl)\s+_?free\b", re.I),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Logic hidden from view via visibility directives. [cite: 786]
        "encapsulation": re.compile(r"^[ \t]*(?:\.local|\.private)\b", re.M | re.I),
        # 48. listeners (Event Listeners / Observers)
        # Assembly relies on hardware interrupts rather than high-level listener subscriptions. [cite: 787]
        "listeners": None,
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # Framework code that explicitly bypasses verification. [cite: 788]
        "test_skip": None,
        # --- HYBRID DOMAIN SENSORS ---
        # auth_middleware (#3004): contract-level absence. Generic assembly has
        # no auth macro vocabulary -- a syscall number is not a named construct.
        # (The mainframe analogue, RACROUTE, is hlasm's own rule.)
        "auth_middleware": None,
        # serialization_parsing: Assembly has no native or universal JSON/XML/YAML
        # parsing construct -- unlike malloc/free/printf there is no single
        # ubiquitous libc convention for this, so per Strict Feature Parity
        # (Rule 4) this stays None rather than forcing a fit.
        "serialization_parsing": None,
        # regex_execution: No native regex instruction; the realistic native
        # equivalent is a call into the POSIX libc regex API.
        "regex_execution": re.compile(
            r"\b(?:call|bl)\s+_?(?:regcomp|regexec|regfree|re_search|re_match)\b",
            re.I,
        ),
        # time_date_logic: rdtsc/rdtscp are real native timestamp-counter
        # instructions; also covers calls into the libc time API.
        "time_date_logic": re.compile(
            r"\brdtscp?\b|\b(?:call|bl)\s+_?(?:time|clock|clock_gettime|gettimeofday)\b",
            re.I,
        ),
        # ipc_rpc_bridges: Raw process/IPC syscalls and their libc wrappers.
        # Distinct from `io`'s generic sys_read/sys_open/syscall tokens.
        "ipc_rpc_bridges": re.compile(
            r"\b(?:call|bl)\s+_?(?:fork|execve|pipe|socket|clone)\b|\bsys_(?:fork|execve|pipe|clone)\b",
            re.I,
        ),
        # system_config_mutation (#3084): contract-level absence. userland
        # instruction stream; no OS-configuration vocabulary in the language's
        # own morphology.
        "system_config_mutation": None,
    },
}
