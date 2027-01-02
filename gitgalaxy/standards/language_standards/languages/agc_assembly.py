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

from .. import agc_syntax
from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Apollo Guidance Computer (Luminary 099 / Comanche 055 - Apollo 11)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Apollo Guidance Computer digitized source files.
    "extensions": [".agc"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: AGC code is hardware-level; no extensionless exact configurations exist.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions and emulator/assembler tools to lock in the historical context.
    "discriminators": [".agc", "yaYUL"],
    # EXECUTION SIGNATURES: AGC code is hardware-level or emulator-resident; no shebangs exist.
    "shebangs": [],
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Digitized source uses '#' for line-level Commented / Non-Executable Text.
    "lexical_family": "line_exclusive",
    "scarcity_bounds_dialect": "agc_assembly",
    "temporal_verbs_dialect": "agc_assembly",
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #9968: a whole label token (`TC 2PHSCHNG`, `TC -1CHK`, `TC P34/P74A` -- the old `[A-Z][A-Z0-9]*`
        # dropped the first two and cut the third to `P34`, a wrong link). `_calls_out_scan` below is what
        # the detector uses; this pattern stays for readers of the plain rule.
        "calls_out": re.compile(rf"(?m)\bTCR?[ \t]+({agc_syntax.LABEL_CHARS}+)"),
        # #9968-#9970: the calls a regex cannot read -- interpretive CALL/STCALL/RTB/CALRB whose target is
        # on a following operand line, and the CADR/2CADR after BANKCALL, POSTJUMP, WAITLIST, NOVAC ...
        # -- and register returns (`TC L`, `TC A`) skipped.
        "_calls_out_scan": agc_syntax.scan_calls,
        # TCF/BZF/BZMF and interpretive GOTO/BPL/BON... reach a routine without calling it (contract C4).
        "_transfers_out": agc_syntax.scan_transfers,
        # #3359 (contract C4): `TC Q` transfers control through the Q register --
        # the return idiom, not a call. Upper-case: agc is not declared
        # `identifier_case: insensitive`, so this set is compared exactly.
        "_calls_out_ignore": frozenset(agc_syntax.RETURN_REGISTERS),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions only. EXCLUDES fatal alarms (Error Exits) and, since #2764,
        # every UNCONDITIONAL control transfer.
        #
        # BUG FIX #2764 (sibling of assembly's, same issue): this alternation used
        # to carry `TC|TCF|TCR|CALL|GOTO` (unconditional transfers -- TC is the
        # AGC's subroutine call) and `RESUME|RETURN` (returns) next to the real
        # conditionals. Only BZF/BZMF/BZE/BMN/BPL/BMI/CCS/BVBZ/OVSK test anything.
        # `branch` feeds the decision-density metrics (avg_func_complexity,
        # func_internal_density, cog_raw, control_flow_ratio, risk_cognitive_load)
        # plus #2546's x3 cascading-flux amplifier, so counting calls and returns
        # inflated all of them with subroutine count. Relocated to
        # `structural_boundaries` (Rule 3) per #2545's "relocate, not delete".
        # CCS (Count, Compare and Skip -- the AGC's one real multi-way test) was
        # double-counted in BOTH rules and is now claimed by `branch` alone.
        "branch": re.compile(
            r"\b(BZF|BZMF|BZE|BMN|BPL|BMI|CCS|OVSK|BVBZ)\b",
            re.I,
        ),
        # 2. args (Calls & Signatures With Arguments)
        # Safely captures hardware registers (A, Q, L, Z) ONLY when they are
        # explicitly coupled to an AGC mathematical/memory opcode.
        # Also captures the Bank assignment declarations.
        # BUG FIX (epic #813/#857): AUG/DIM/INCR (real register-mutating
        # instructions already recognized by this file's own
        # `state_mutation` rule) were missing from the opcode list, so
        # `AUG A`/`DIM Q`/`INCR A` -- real, common coupling of a hardware
        # register to an instruction -- were invisible.
        "args": re.compile(
            r"\b(?:[EFB]BANK)="
            r"|"
            r"\b(?:CA|CS|TS|AD|SU|MULT|DV|MASK|DXCH|LXCH|QXCH|XCH|INDEX|AUG|DIM|INCR|CCS)[ \t]+(?:A|Q|L|Z)\b",
            re.I,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Standard instruction flow, data markers, and unconditional control
        # transfer (#2764: TC/TCF/TCR/CALL/GOTO calls-and-jumps and
        # RESUME/RETURN returns moved here out of `branch` -- structure, not
        # decisions). CCS left `structural_boundaries` in the same change: it is a
        # real conditional and was the one token counted by both rules.
        # Longest-first on TCF|TCR|TC so the alternation does not backtrack.
        "structural_boundaries": re.compile(
            r"\b(CA|CAF|CS|TS|DXCH|LXCH|QXCH|XCH|AD|SU|MULT|DV|MASK|SETLOC|BANK|COUNT|ADRES|OCTAL|2OCT|DEC|2DEC|BLOCK|ERASE"
            r"|TCF|TCR|TC|CALL|GOTO|RESUME|RETURN)\b",
            re.I,
        ),
        # 4. func_start (Executable Logic Anchors)
        # Subroutine entry points anchoring logic blocks.
        # BUG FIX: the lookahead's `\s+` can cross a newline (Rule 5),
        # so a bare label on its own line (nothing else on that line)
        # could get falsely bound to an unrelated opcode several blank
        # lines later -- confirmed "MYLABEL\n\n\n\tTC INTERNAL\n"
        # incorrectly captured MYLABEL. Real AGC label+opcode pairs are
        # always on the same physical line (fixed-column YUL/GAP
        # format); bounded to `[ \t]+`.
        # BUG FIX (epic #813/#857): the opcode whitelist was a small,
        # ad hoc subset of the real AGC instruction set -- missing
        # instructions this SAME file's own sibling rules already
        # recognize as legitimate (`args`'s CA|CS|TS|AD|SU|MULT|DV|MASK|
        # DXCH|LXCH|QXCH|XCH|INDEX, `branch`'s TCF|BZE|BMN|RESUME|
        # RETURN|TCR|GOTO|OVSK|BVBZ, `safety`'s RELINT|EDRUPT,
        # `state_mutation`'s INCR|AUG|DIM|DAS), so a label followed by
        # ANY of these real, common opcodes was invisible as a
        # subroutine entry. Confirmed empirically against the real
        # Apollo 11 (Luminary/Comanche) source corpus in
        # language-crucible: the old pattern matched 609 label+opcode
        # pairs across the corpus; `CAF` alone (Clear and Add Fixed --
        # arguably the single most common AGC instruction after
        # TC/CS/TS/CA, 94 occurrences in this corpus) was entirely
        # missing. Widened to the union of opcodes already vetted
        # elsewhere in this file, confirmed against the real corpus to
        # raise total matches to 812 (+33%) with zero new false
        # positives against data/constant pseudo-ops (OCT/OCTAL/DEC/
        # 2DEC/ADRES/CADR/EQUALS/etc. all correctly stay excluded --
        # those mark data declarations, not subroutine entries).
        # #9965 / #9966 (Apollo-11 read 1, epic #9972): the hand-kept 41-opcode list missed every
        # interpretive entry (`SETINTG STQ`, `INTGRCAL STQ` -- ~800 labelled interpretive lines) and
        # basic CAE/DOUBLE/ZL/COM/NDX, and the `[A-Z0-9_-]+` label class missed real labels with
        # `+ / . * = ?` (`M/SOUT`, `CRS61.1`, `CM/DAPON`, `R61C+L01`). Both now come from the full
        # instruction set and the assembler's label syntax in agc_syntax.py. A column-1 signed number
        # (`-1 CAE BANKSET`) is a location offset, not a label.
        "func_start": re.compile(agc_syntax.func_start_pattern(), re.M | re.I),
        # #9971 (owner ruling 2026-12-02, option B): only a called or address-named label is a routine.
        "_scope_filters": {"func_start": "agc_program_entry"},
        # 5. class_start
        # AGC lacks native objects.
        "class_start": None,
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # Real-time safety guards and interrupt control.
        "safety": re.compile(
            r"\b(INHINT|RELINT|TC\s+DOWNRUPT|CS\s+ERESTORE|MUST\s+RESTORE|EDRUPT)\b",
            re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: job sleep/wake, TASKOVER and alarm jumps)
        # Bypassing predictable flow or task management risks.
        "safety_bypasses": re.compile(r"\b(TC\s+JOBSLEEP|TC\s+JOBWAKE|TCF\s+2|TASKOVER|TCF\s+ADRERR)\b", re.I),
        # 8. danger (High-Risk Execution / System Calls)
        # High-risk failure states and alarms. EXCLUDES MOD history (Phase 2 debt).
        "high_risk_execution": re.compile(r"\b(CURTAINS|SOFTWARE\s+RESTART|SYSTEM_FAILURE|WHIMPER|HALT)\b", re.I),
        # 9. io (I/O & Network Boundaries)
        # Hardware I/O bridging to the Command/Lunar Module.
        "io": re.compile(r"\b(DSKY|CHANNEL|READ|WRITE|V\d+N\d+|OUT\d+|IN\d+)\b", re.I),
        # 10. api (Public / Exported Surface)
        # Global labels and externally visible entry points.
        # BUG FIX #2730 (api contract): the second alternative counted
        # `EXTEND` and `BEXT`, which are AGC *instructions* (the extracode
        # prefix and a bank-extended branch), not declarations that make a
        # name visible outside the file -- 323 of the crucible corpus's 367
        # matches were the bare `EXTEND` opcode. `SUBROUTINE` never fired
        # at all (0 occurrences corpus-wide). Removed the whole alternative;
        # `EQUALS` (the erasable/symbol equate that publishes a label) is
        # AGC assembly's real named-surface declaration and is what
        # docs/api_rule_contract.md records for this language.
        "api": re.compile(r"^[A-Z0-9_-]+\s+EQUALS", re.M | re.I),
        # 11. flux (State Mutation)
        # Direct state mutation and register storage.
        "state_mutation": re.compile(
            # #12191: `ADS` adds into storage; `STODL` / `STOVL` / `SSP` / `SXA` are the interpretive stores.
            r"\b(TS|DXCH|LXCH|QXCH|XCH|INCR|AUG|DIM|ADS|WRSUB|AUGMENT|DIMINISH|STORE|STQ|STCALL|STODL|STOVL|SSP|SXA|DAS)\b",
            re.I,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(r"(?i)#[ \t]*(?:TCF|CCS|INDEX|BZF|BZN|CA|CS)\b"),
        # 13. doc (Structured Documentation)
        "doc": re.compile(
            r"^#\s*(?:Page|MOD\s+(?:BY|NO)|FUNCTIONAL\s+DESCRIPTION|SUBROUTINE|PURPOSE|CALLING\s+SEQUENCE|PROGRAM|REVISION)",
            re.M | re.I,
        ),
        # 14. test (Testing & Assertions)
        # System integrity verifications and self-checks.
        "test": re.compile(
            r"\b(TC\s+ALARM2|SELFCHECK|ROPECHK|ERASCHK|CNTRCHK|CHECK|TC\s+BANKJUMP)\b",
            re.I,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # Priority multitasking scheduler and task management.
        "concurrency": re.compile(
            r"\b(PRIO[1-9]|EXEC|TC\s+NOVAC|TC\s+WAITLIST|TC\s+FINDVAC|ENDOFJOB|PHASCHNG|AWAKE|SLEEP|VARDELAY)\b",
            re.I,
        ),
        # 16. ui_framework (UI / View Components)
        # DSKY (Display/Keyboard) UI verbs and nouns.
        "ui_framework": re.compile(r"\b(V\s+\d+|N\s+\d+|NOUN|VERB|ENTER|PROCEED)\b", re.I),
        # 17. closures
        "closures": None,
        # 18. globals (Global / Shared State)
        # Memory division markers.
        "globals": re.compile(
            # #2858 contract corollary 2: `CAF BIT14` references a fixed constant
            # (the bit-mask table), not shared erasable; a flagword is the shared
            # state every program section reads and writes.
            # #2859: `ERASABLE MEMORY`/`FIXED MEMORY`/`WORKING-STORAGE` were never
            # AGC vocabulary (they only ever matched comment prose, which the code
            # stream strips) and bare `COMMON` matched a routine label (`TCF COMMON`).
            # The unambiguous program-scope declaration is erasable allocation
            # (`NAME ERASE n`): a named cell of shared read/write RAM. The `EQUALS`/`=`
            # equate is deliberately NOT counted -- it binds a symbol to a fixed
            # value/address, which C2 reads as a constant reference, and the rosetta
            # control corpus plants it as a decoy (b/c/main globals = 0). Flagword
            # references stay (C2 ambient shared state).
            r"\bFLAGWRD\d+\b|^[A-Za-z0-9][\w$#]*[ \t]+ERASE\b",
            re.I | re.M,
        ),
        # 19. decorators
        "decorators": None,
        # 20. generics
        "generics": None,
        # 21. comprehensions
        "comprehensions": None,
        # 22. scientific (Numerical / Compute Libraries)
        # Vector math and orbital navigation interpreter routines.
        "scientific": re.compile(
            r"\b(VAD|VSUB|BDSU|DDV|DMP|DSU|SQRT|NORM|SIGN|ABS|SIN|COS|ASIN|ACOS|SPCOS|SPSIN|DOT|CROSS|UNIT|ABVAL|VXV|VXM|MXV)\b",
            re.I,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # Self-modifying logic and VM entry.
        "reflection_metaprogramming": re.compile(r"\b(INDEX|TC\s+INTPRET|DXCH\s+0000|RVQ)\b", re.I),
        # 24. import (Dependency Inclusions)
        # #2875 contract C4: a bare or numeric BANK/SETLOC is a location-counter
        # directive binding nothing; a symbolic operand in opcode position (the
        # capture's own reading) names the unit. `TCF SETLOC` is a label operand (C3).
        # `EBANK=` is an erasable-bank addressing directive and args' token
        # (`[EFB]BANK=`) -- one owner (C6), out of both the count and the capture.
        "import": re.compile(r"^[ \t]*(?:BANK|SETLOC)[ \t]+[A-Za-z][A-Za-z0-9_]*", re.I | re.M),
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:BANK|SETLOC)[ \t\n]+([A-Za-z][A-Za-z0-9_]*)",  # #2875 C4/C6: symbolic operand, EBANK= is args'
            re.I | re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 MOD BY / AUTHOR / Contact keyed lines on `#`; every alternative captures (C3)
        "ownership": re.compile(
            r"(?m)^[ \t]*#+[ \t]*MOD[ \t]+BY[ \t]*[:\-]+[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.M | re.I,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # Linkage to MIT GSOP or mission versions.
        "spec_exposure": re.compile(
            r"(?:\b(GSOP|LUMINARY|COMANCHE|COLOSSUS|SUNDISK|SUNBURST|PCR\s*\d+|PCN\s*\d+|SPEC\s*-\s*\d+)\b|(?<![\w-])(#\s*REF:))",  # #7863: `#` is non-word, so the REF member takes a lookbehind, not \b
            re.I,
        ),
        # 31. ssr_boundaries
        "ssr_boundaries": None,
        # 32. events (Event Emitters / Pub-Sub)
        # Hardware interrupt vectors (Rupts).
        "events": re.compile(
            r"\b(RUPT|TIME1|TIME2|KEYRUPT|UPRUPT|DOWNRUPT|RADAR|OPTIC|HANDRUPT|ERRUPT)\b",
            re.I,
        ),
        # time_date_logic (#12596): an operand naming the mission clock, the TIME2,TIME1 counter pair (10 ms ticks).
        # TIME3-TIME6 are countdown timers that request interrupts, not the clock (timers are not time_date_logic,
        # ruling 2026-12-28). A column-1 `TIME1` is a label, not a use.
        "time_date_logic": re.compile(r"(?<=[ \t])TIME[12](?![^ \t\r\n#+-])", re.I),
        # 33. dependency_injection
        "dependency_injection": None,
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(r"^[ \t]*(?:MACRO|ENDMAC|DEFINE)\b", re.M | re.I),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        "pointers": re.compile(r"\b(?:INDEX|INDIRECT|POINTER|CADR|FCADR|ECADR)\b|\*[A-Z0-9_-]+", re.I),
        # 36. memory_alloc (Manual Memory Management)
        "memory_alloc": re.compile(r"\b(?:ERASABLE|FIXED|EQUALS|SHARE)\b", re.I),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # Spacecraft downlink routines.
        "telemetry": re.compile(r"\b(DNTM|DOWNLINK|TELEM|TM|DUMPTEL|TM\s+WORD)\b", re.I),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        "debug_prints": re.compile(r"\b(?:FLASH|PINBALL|OUT\d+)\b", re.I),
        # 40. explicit_casts (Explicit Type Casting)
        # #2898: contract-level absence. EXTEND is an opcode-mode prefix, not a type
        # conversion -- AGC assembly has no cast construct.
        "explicit_casts": None,
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        "panics_and_aborts": re.compile(r"\b(POODOO|BAILOUT|TC\s+ALARM|ABORT)\b", re.I),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(r"\b(TC\s+JOBSLEEP|VARDELAY)\b", re.I),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(
            # #12200: the Boolean instructions (MASK, and the channel RAND/WAND/ROR/WOR/RXOR), the complements COM /
            # DCOM and the interpretive shifts. AD / SU / MULT / DV are arithmetic. A bare `SR` / `SL` is also an
            # editing register (`TS SR`), so the shift needs what follows it on the line.
            r"\b(?:MASK|RAND|WAND|ROR|WOR|RXOR|COM|DCOM|S[LR](?:[1-4]R?|R)|S[LR](?=\*|[ \t]+[\w$]))\b",
            re.I,
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(r"\b(INHINT|RELINT|LOCK|UNLOCK)\b", re.I),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\bFIXED\s+MEMORY\b", re.I),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"\b(ENDOFJOB|RESUME)\b", re.I
        ),  # #2888 C2: EXIT is a control transfer; ENDOFJOB releases the job core set, RESUME the interrupt context
        # 47. encapsulation (Private Scope: private/static/_name)
        # Internal task-local labels or non-global tags.
        # BUG FIX: required a lowercase-starting label, but authentic
        # AGC assembly source is uppercase-only (per this section's own
        # convention -- every other rule here uses `re.I`, and
        # func_start's own capture class is `[A-Z0-9_-]+`) -- confirmed
        # a realistic label ("MYLABEL") never matched at all. Widened
        # to accept any case.
        # #2766: contract-level absence. The old pattern matched every identifier-
        # shaped token at line start (a catch-all, ~12.5 hits/file); AGC assembly has
        # no visibility construct of any kind.
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"\b(EVENT\s+WAIT|TC\s+WAITLIST)\b", re.I),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": None,
    },
}
