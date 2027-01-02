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

from gitgalaxy.core.fortran_calls import fortran_call_pass
from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use

from .._shared_patterns import (
    CALLS_OUT_CALL_VERB,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)

# #5638: intrinsics and statement words that read `NAME(` but are no user routine, lowercase
_CALLS_OUT_IGNORE_WORDS = (
    "abs aimag aint anint acos asin atan atan2 cos cosh sin sinh tan tanh exp log log10 sqrt mod modulo "
    "max min amax1 amin1 max0 min0 dmax1 dmin1 sign dim int nint ifix idint float real dble cmplx conjg "
    "char ichar iachar achar len len_trim index scan verify trim adjustl adjustr repeat transfer "
    "size shape lbound ubound allocated associated present sum product maxval minval maxloc minloc "
    "count any all dot_product matmul transpose reshape spread pack unpack merge cshift eoshift "
    "floor ceiling fraction exponent nearest rrspacing spacing huge tiny epsilon digits radix "
    "range precision selected_int_kind selected_real_kind kind ishft ishftc iand ior ieor not btest "
    "ibset ibclr ibits mvbits random_number random_seed system_clock date_and_time cpu_time "
    "get_command_argument command_argument_count get_environment_variable null "
    "dabs dsqrt dexp dlog dsin dcos dtan datan dsign dmod iabs isign idim amod "
    "if elseif while do select case where forall read write print open close inquire rewind "
    "backspace endfile return stop pause allocate deallocate nullify goto assign associate "
    "block format wait flush type class"
)

# #12170: `y = TRANSFER(x, mold)` (a value, so it follows an operator or an opening bracket) and `CALL C_F_POINTER(p, x)`.
_REINTERPRETS = r"(?<=[=(,+*/\-])\s{0,20}\bTRANSFER\s*\(|\bC_F_(?:PROC)?POINTER\s*\("
# #12170: a WRITE to the console or the error stream: `*`, unit 6, unit 0, and iso_fortran_env's names for them (`stderr` /
# `stdout` are what `use, intrinsic :: iso_fortran_env` is usually asked to call them).
_CONSOLE_UNIT = r"(?:UNIT\s*=\s*)?(?:\*|[06]\b|(?:OUTPUT|ERROR)_UNIT\b|STD(?:OUT|ERR)\b)"
# The type-specific names of the elementary functions (`DSQRT`, `ALOG10`, `CEXP`) and the F2008 special functions.
_MATH_FUNCS = (
    r"[DC]?(?:SQRT|EXP|LOG|SIN|COS)|A?LOG(?:10)?|D(?:LOG10|TAN|ASIN|ACOS|ATAN2?|SINH|COSH|TANH)|TAN|ASIN|ACOS|ATAN2?"
    r"|SINH|COSH|TANH|ASINH|ACOSH|ATANH|HYPOT|NORM2|ERF|ERFC|ERFC_SCALED|GAMMA|LOG_GAMMA|BESSEL_[JY][01N]"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Fortran 2018 (Backwards compatible with Legacy Fortran 77)",
        "last_updated": "2026-03-01",
        "blueprint_version": "v7.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard fixed-format, free-format, legacy dialects, and preprocessor files.
    "extensions": [
        ".f",
        ".f90",
        ".f77",
        ".for",
        ".fpp",
        ".f95",
        ".f03",
        ".f08",
        ".f18",
        ".ftn",
        ".inc",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Fortran rarely uses extensionless configurations.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests (fpm), and build files to resolve ambiguous files like .inc.
    "discriminators": [
        ".f90",
        ".f77",
        ".f",
        "fpm.toml",
        "CMakeLists.txt",
        "Makefile",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for modern Fortran "scripting" wrappers.
    "shebangs": ["fortran", "f90", "f77", "gfortran"],
    # #4974: internal discriminator for shared extensions (.inc).
    # Fortran include files (.inc) frequently define common blocks, specification
    # statements, or procedures. A .inc file is Fortran on this positive evidence
    # across fixed-form and free-form Fortran constructs.
    "internal_discriminator": re.compile(
        r"(?mi)(?:^[ \t]*(?:COMMON\s*(?:/[^/\n]*/|[A-Za-z_]\w*[ \t]*[,(])|"
        r"EQUIVALENCE\s*\([^)\n]+,[^)\n]+\)|"
        r"PARAMETER\s*\([^)\n]*=[^)\n]*\)|"
        r"IMPLICIT[ \t]+(?:NONE\b|(?:INTEGER|REAL|CHARACTER|DOUBLE|COMPLEX|LOGICAL|BYTE)\b)|"
        r"DOUBLE[ \t]+(?:PRECISION|COMPLEX)\b|"
        r"(?:INTEGER|REAL|COMPLEX|LOGICAL|CHARACTER|TYPE|CLASS)\b[^;\n]*::|"
        r"(?:INTEGER|REAL|COMPLEX|LOGICAL|CHARACTER|BYTE)\s*\*\s*(?:\d+|\([^)\n]+\))|"
        r"(?:INTEGER|REAL|LOGICAL|COMPLEX|BYTE)[ \t]+[A-Za-z_]\w*(?:\s*\([^)\n]+\))?(?:[ \t]*,[ \t]*[A-Za-z_]\w*(?:\s*\([^)\n]+\))?){0,50}[ \t]*(?:!.*)?$|"
        r"CHARACTER\s*(?:\*\s*(?:\d+|\([^)\n]+\))|\([^)\n]+\))?[ \t]+[A-Za-z_]\w*|"
        r"(?:(?:PURE|ELEMENTAL|RECURSIVE|IMPURE|MODULE)[ \t]+){0,3}SUBROUTINE\s+[A-Za-z_]\w*|"
        r"(?:(?:PURE|ELEMENTAL|RECURSIVE|IMPURE|MODULE)[ \t]+|(?:INTEGER|REAL|COMPLEX|LOGICAL|CHARACTER|DOUBLE[ \t]+PRECISION)(?:\*\d+|\([^)\n]+\))?[ \t]+)FUNCTION\s+[A-Za-z_]\w*|"
        r"(?:PROGRAM|MODULE\s+(?!PROCEDURE\b)|SUBMODULE|BLOCK\s+DATA)\s+[A-Za-z_]\w*|"
        r"END\s+(?:SUBROUTINE|FUNCTION|MODULE|PROGRAM|BLOCK\s+DATA|TYPE|INTERFACE)\b|"
        r"DIMENSION[ \t]+[A-Za-z_]\w*\s*\([^)\n]+\)|"
        r"DATA[ \t]+[A-Za-z_]\w*[ \t]*/[^/\n]*/|"
        r"(?:\d+[ \t]+)?FORMAT\s*\([^)\n]*\)|PRINT\s*\*\s*,|WRITE\s*\(\s*\*\s*,\s*\*|"
        r"CONTAINS[ \t]*$|INTERFACE(?:\s+[A-Za-z_]\w*|\s*$))|"
        r"\.(?:TRUE|FALSE|AND|OR|NOT|EQ|NE|LT|LE|GT|GE|EQV|NEQV)\.)",
    ),
    # #4974: the shared .inc extension. Fortran is Tier-2 proven by the
    # `internal_discriminator` above or it is not a candidate for these extensions in
    # the Tier-3 lexical scan: a neighbourhood vote cannot confer Fortran with no
    # Fortran marker, and its broad rules do not outscore rival claimants (C/C++/Assembly/PHP).
    "extensions_needing_discriminator": [".inc"],
    # UPGRADED: Maps to Family 7 (The Positional Ancients)
    # Rationale: Fixed-format requires Column 1 monitoring ('C' or '*'); Free-format uses '!'.
    "lexical_family": "positional_anchored",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). Fortran names are
    # case-insensitive (FORTRAN 77 onward). Measured: crucible wrf/module_domain.F calls
    # `domain_ClockIsSimStartTime(grid)` for `domain_clockissimstarttime`, which the
    # case-sensitive test read as uncalled; wrf/module_sf_noahdrv.F's `lsm` now reads as
    # referenced only by a string literal (`'... Noah LSM RELATED TABLES'`), the stated
    # corollary-3 limit (#2535) that folding exposes but does not introduce. TOP LEVEL, never
    # inside `rules` (#2806).
    "identifier_case": "insensitive",
    # #2540: Fortran resolves module names case-insensitively (`USE A` and
    # `use a` both bind module a). The dependency DAG's import-token ->
    # file lookup (network_risk_sensor.py) must case-fold for this
    # language or uppercase legacy style (`USE A`) never resolves to
    # `a.f90` and the whole import chain goes invisible.
    "case_insensitive_imports": True,
    # Fortran `USE mod` names a MODULE declared inside a file whose stem may differ from the
    # module name (e.g. `module fpm_cmd_export` inside `src/fpm/cmd/export.f90`).
    "imports_may_name_declaration": True,
    "imports_declaration_is_flat": True,
    # #10715: `submodule (ancestor:parent) name` also imports the parent submodule, known as `ancestor:parent`.
    "imports_follow_submodules": True,
    "import_target_langs": frozenset({"fortran"}),
    # #10715: an include that spells the whole file name (`#include "params.h"`) names it whatever its
    # language: a preprocessed header reads as C. `USE mod` still binds Fortran files only.
    "import_named_file_any_language": True,
    # #5638: `x = F(a)` is a call to the function F unless the unit declares F an array
    # (core/fortran_calls.py). TOP LEVEL, never inside `rules` (#2806).
    "calls_out_function_refs": True,
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_CALL_VERB,
        "_calls_out_file_pass": fortran_call_pass,
        # #5638: intrinsics and statement words that read `NAME(` but are not a user routine, lowercase
        "_calls_out_ignore": frozenset(_CALLS_OUT_IGNORE_WORDS.split()),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Control flow that forces the CPU to make a decision or jump. High density creates jagged shapes.
        # Includes standard conditional blocks, legacy computed GO TO, and modern SELECT TYPE / SELECT RANK.
        "branch": re.compile(
            r"\b((?<!END[ \t])IF|ELSEIF|ELSE|(?<!END[ \t])DO|SELECT\s+CASE|CASE|DEFAULT|(?<!END[ \t])WHERE|ELSEWHERE|SELECT\s+TYPE|SELECT\s+RANK)\b",
            re.I,
        ),
        "short_circuit": re.compile(r"\.(?:AND|OR)\.", re.I),
        # 2. args (Calls & Signatures With Arguments)
        # Signatures defining input parameters. Drives the physical size/mass of the function.
        # Upgraded to capture both the declaration block and explicit INTENT binding markers
        # that act as the true coupling mass in legacy Fortran, as well as VALUE and OPTIONAL.
        # #1209: name and parameter-list span split into their own
        # capture groups (was only reachable via group(0), the whole
        # match including the "SUBROUTINE"/"FUNCTION"/"ENTRY" prefix and
        # name) so detector.py's counter isolates just "(...)" instead of
        # whitespace-splitting the prefix text -- the same overcount
        # shape #1199 fixed elsewhere. The args group's trailing empty
        # alternative (`|`) makes it participate even when the parens are
        # genuinely absent (a bare `SUBROUTINE Foo` with zero arguments
        # is valid Fortran with no "()" at all) -- without it, a
        # zero-arg bare subroutine's ONLY participating group would be
        # the name itself, which the existing whitespace-split fallback
        # would then miscount as 1 argument instead of 0. The bare
        # INTENT/VALUE/OPTIONAL alternative is left alone -- it's a
        # signal for keyword usage inside a parameter declaration line,
        # not a per-function signature match, and (per func_start's own
        # anchoring at the declaration line) is never actually the FIRST
        # match within a sliced function block in practice.
        "args": re.compile(
            r"\b(?:SUBROUTINE|FUNCTION|ENTRY)\s+([A-Za-z_]\w*)\s*(\([^)]*\)|)|\b(?:INTENT\s*\(\s*(?:IN|OUT|INOUT)\s*\)|VALUE\b|OPTIONAL\b)",
            re.I,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries defining straight-line execution and data types.
        # CRITICAL GUARDRAIL: Access modifiers (PUBLIC, PRIVATE, PROTECTED) do not belong here. Explicitly omitted to prevent the Structural Complexity Inflation Bug
        "structural_boundaries": re.compile(
            r"\b(PROGRAM|MODULE|SUBMODULE|BLOCK\s+DATA|CONTAINS|END\s+(?:PROGRAM|MODULE|SUBROUTINE|FUNCTION|BLOCK|TYPE|ASSOCIATE)|RETURN|EXIT|CYCLE|IMPLICIT|USE|ASSOCIATE|BLOCK|INTEGER|REAL|COMPLEX|LOGICAL|CHARACTER|DOUBLE\s+PRECISION|CLASS|WHILE)\b",
            re.I,
        ),
        # 4. func_start (Executable Logic Anchors)
        # =====================================================================
        # [ CONTEXT: FORTRAN FUNCTION AST EXTRACTOR & REDOS SHIELD]
        # PURPOSE: Anchors executable logic blocks (Program, Subroutine, Function, Entry)
        #   across 60+ years of Fortran dialects (F77 through F2018).
        # VULNERABILITY: Fortran allows extreme signature variability: prefix stacking
        #   (PURE RECURSIVE), legacy memory sizing (REAL*8), modern kinds (INTEGER(KIND=4)),
        #   derived types (TYPE(MyStruct)), object-oriented classes (CLASS(Obj)), and
        #   trailing attributes (RESULT, BIND(C)). Using unbounded `\s+` across these
        #   permutations causes Catastrophic Backtracking (ReDoS) on large legacy files.
        # THE "IRON WALL" FIX:
        #   1. Strict `[ \t\n]` bounds prevent horizontal/vertical bleeding.
        #   2. Negative lookahead `(?!\bEND\b)` prevents ghosting `END SUBROUTINE FOO`.
        #   3. Clamped quantifiers `{0,5}` on prefixes stop runaway recursion.
        #   4. Added `CLASS` to the base types to support modern Object-Oriented Fortran.
        #   5. Positive lookaheads on the tail `(?=...)` safely handle line continuations (`&`)
        #      and F90 comments (`!`) without consuming them into the capture group.
        # =====================================================================
        "func_start": re.compile(
            # 1. THE HORIZONTAL ANCHOR & END SHIELD
            # Stops O(N^2) vertical spirals. Explicitly blocks "END SUBROUTINE FOO" from triggering.
            r"^[ \t]*(?!\bEND\b)"
            # =====================================================================
            # [ THE VERTICAL LEGACY SHIELD ] (Hard-learned from Pathological Fuzzer):
            # Fortran allows extreme prefix stacking (e.g., `PURE RECURSIVE REAL*8`).
            # We previously restricted this to `[ \t]+` to avoid newline spirals.
            # FIX: Fortran developers frequently use line continuations (`&`) or split types.
            # We carefully upgraded `[ \t]` to `[ \t\n]` inside the rigidly bounded
            # `{0,5}` modifier limits so the engine can safely leap over vertical lines
            # without resorting to unbounded `\s+` which triggers ReDoS.
            # =====================================================================
            # 2. THE PREFIX STACK
            # F95/F2008 allows stacking prefixes. Capped at {0,5} to prevent ReDoS.
            r"(?:(?:PURE|ELEMENTAL|RECURSIVE|IMPURE|MODULE)[ \t\n]+){0,5}"
            # 3. THE RETURN TYPE
            # Optional for Subroutines/Programs, mandatory for explicit Functions.
            r"(?:"
            # 3a. Base Types (Primitives + Derived + Classes + Legacy + Complex)
            r"(?:INTEGER|REAL|COMPLEX|LOGICAL|CHARACTER|TYPE|CLASS|DOUBLE[ \t\n]+PRECISION|DOUBLE[ \t\n]+COMPLEX)"
            # 3b. Legacy Sizing (*8) or Modern Kinds/Lengths ((KIND=4, LEN=*)) and Attributes.
            # #1531: this lazy class includes letters/newlines with no length cap, so on a
            # body-less type declaration line immediately preceding an unrelated later
            # SUBROUTINE/FUNCTION (e.g. `CHARACTER(len=*), INTENT(IN) :: message` followed a
            # few lines later by `END SUBROUTINE wrf_message`), backtracking let it swallow
            # the ENTIRE intervening subroutine body -- including its own trailing
            # `END SUBROUTINE <name>` -- and match keyword+identifier there instead,
            # producing a phantom duplicate whose start_line/args belonged to a type
            # declaration, not any real definition. `{0,40}` caps the class at comfortably
            # more than any real single/continued attribute list needs (confirmed against
            # language-crucible's fortran corpus) while landing well short of the ~95+ chars
            # needed to reach a phantom match. A per-character `(?!\bEND\b)` exclusion was
            # tried first and is more semantically precise, but disables the `re` module's
            # fast path for a plain bounded character class -- confirmed via direct timing
            # (0.01s here vs. ~13s with the lookahead) on a payload of thousands of repeated
            # type-declaration lines with one distant END, a real ReDoS regression on a
            # non-pathological, plausible shape. A numeric bound has none of that risk.
            r"(?:[A-Za-z0-9_ \t&*,()=:]|&\s*\n){0,40}?"
            r")?"
            # 4. THE EXECUTION BLOCK KEYWORD
            # Supports multi-line continuation `&` inside the spaces
            r"(?:FUNCTION|SUBROUTINE|PROGRAM|ENTRY)[ \t\n&+]+"
            # 5. THE IDENTIFIER CAPTURE (FUNCTION IDENTIFIER - GROUP 1)
            # Extracts the actual block name.
            r"([A-Za-z_]\w*)"
            # 6. THE TRAILING ANCHOR (Lookahead)
            # Confirms the boundary without consuming it. Handles opening parens `(`, comments `!`,
            # line continuations `&`, EOF `$`, or explicit F2003+ modifiers (RESULT, BIND).
            r"(?=[ \t\n]*(?:[\(!&]|$|\bRESULT\b|\bBIND\b))",
            re.I | re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # Defines object-oriented and structural boundaries. Drives API Surface Area math.
        # Maps to Fortran MODULEs, SUBMODULEs, INTERFACEs, and structural TYPE definitions (Fortran's struct/class equivalent).
        # Upgraded to handle SUBMODULE (parent) child syntax and trailing comments.
        # #1264: `(?!PROCEDURE\b)` excludes `MODULE PROCEDURE name1, name2` --
        # a separate-module-procedure implementation stub, not a `MODULE
        # <name>` declaration -- from being misread as a module named
        # "PROCEDURE". Invisible until #1264 wired class_start into the
        # named-entity extractor; previously class_start only fed a
        # numeric signal count that never surfaced the bad name.
        "class_start": re.compile(
            # An interface block names no type (a bare one captured the next line's word, #11125); the separators stay on
            # one line so a header never reads the following line, and `module subroutine|function|procedure` is a
            # submodule interface body, not a module.
            r"^[ \t]*(?!\bEND\b)(?:(?:MODULE|BLOCK[ \t]+DATA)[ \t]+|SUBMODULE[ \t]*(?:\([^)]*\))?[ \t]+)(?!(?:PROCEDURE|SUBROUTINE|FUNCTION)\b)([A-Za-z_]\w*)|"
            r"^[ \t]*(?!\bEND\b)TYPE(?:[ \t]*::\s*|,[^:]*::\s*|\s+)([A-Za-z_]\w*)(?=[ \t]*(?:!|\n|$))",
            re.I | re.M,
        ),
        # #11125: a procedure inside `interface ... end interface` is a bodiless interface body, not a unit.
        "_scope_filters": {"func_start": "outside_literals+fortran_interface_body"},
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # Fortification markers establishing strict boundaries: explicit typing (`IMPLICIT NONE`),
        # explicit intent (`INTENT(IN)`), bounds safety (`ALLOCATABLE`), and fatal assertions (`ERROR STOP`).
        # BUG FIX: the shared trailing `\b` broke the INTENT(...) alternative,
        # which ends in a literal `)` (non-word) -- `\b` right after can only
        # fire if the very next char is a word character, never true for the
        # realistic form ("INTENT(IN) :: x", followed by whitespace). INTENT(...)
        # never actually matched in practice. Split it out of the shared group.
        "safety": re.compile(
            r"\bIMPLICIT\s+NONE\b|\bINTENT\s*\(\s*(?:IN|OUT|INOUT)\s*\)|"
            r"\b(?:ALLOCATABLE|SAVE|PARAMETER|VALUE|ERROR\s+STOP|ASYNCHRONOUS|ASSOCIATED|ALLOCATED|PRESENT)\b"
            # #12170: validation calls of ieee_arithmetic / ieee_exceptions, and choosing which exceptions trap.
            r"|\bIEEE_(?:IS_FINITE|IS_NAN|IS_NORMAL|GET_FLAG|SET_HALTING_MODE)\s*\(",
            re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: COMMON, EQUIVALENCE and implicit typing)
        # Actively bypasses memory safety and compiler predictability.
        # Legacy memory sharing (`COMMON`, `EQUIVALENCE`), dangerous implicit typing rules, and unprotected legacy array `DIMENSION` bounds.
        "safety_bypasses": re.compile(
            r"\b(COMMON|EQUIVALENCE|IMPLICIT\s+(?:REAL|INTEGER|CHARACTER|COMPLEX|LOGICAL|DOUBLE))\b"
            # #12170: a reinterpretation (`TRANSFER(x, mold)`, a C address given a Fortran type; ruling 2026-12-28) and the
            # assumed type `TYPE(*)`, which accepts an argument of any type unchecked.
            r"|" + _REINTERPRETS + r"|\bTYPE\s*\(\s*\*\s*\)",
            re.I,
        ),
        # 8. danger (High-Risk Execution)
        # Extreme tech debt, unconstrained legacy jumps (`GO TO`, `ASSIGN`), and raw terminal output.
        # CRITICAL GUARDRAIL: Terminal prints (`PRINT`, `WRITE(*,...)`) strictly routed here, away from `io` and `telemetry`.
        # #2878 contract C3: GO TO is a jump and nobody's signal (reverses #2822's hand-off);
        # ASSIGN rewrites where control goes and RETURN n abandons the caller's flow, both stay;
        # C1a STOP/ERROR STOP/CALL EXIT|ABORT and C1b CALL SYSTEM/EXECUTE_COMMAND_LINE join.
        "high_risk_execution": re.compile(
            r"\b(?:ASSIGN|RETURN\s+\d+|ERROR\s+STOP|STOP|CALL\s+(?:EXIT|ABORT|MPI_ABORT|SYSTEM|EXECUTE_COMMAND_LINE))\b|\bEXECUTE_COMMAND_LINE\s*\(",
            re.I,
        ),
        # 9. io (I/O & Network Boundaries)
        # File operations, hardware inquiries, and disk boundaries.
        # Negatively asserts `*` or `6` to ensure raw standard-out terminal prints do not trigger IO.
        # BUG FIX: the shared trailing `\b` broke the WRITE alternative, which
        # ends in a literal comma (non-word) -- `\b` right after can only fire
        # if the very next char is a word character, never true for the
        # overwhelmingly common realistic forms ("WRITE(10,*)", "WRITE(10,
        # '(I5)')", "WRITE(10, x)" -- all followed by `*`, `'`, or whitespace).
        # This made the file-unit-WRITE detection almost never fire in
        # practice. Split WRITE out of the shared-boundary group; it's already
        # unambiguously delimited by its own literal `(` and trailing `,`.
        "io": re.compile(
            # #2841 contract C2: CLOSE is cleanup's hit.
            r"\b(?:OPEN|READ|INQUIRE|REWIND|BACKSPACE|ENDFILE|FLUSH|FORMAT)\b|"
            # #12170: a write to the error stream is debug_prints', like one to `*` (ruling 2026-12-27).
            r"\bWRITE\s*\((?!\s*" + _CONSOLE_UNIT + r"\s*[,)])[^,\n]{1,200},"
            # #12170: the data calls of NetCDF and HDF5, the two file libraries of the language's own field.
            r"|\b(?:NF90|NF|NFMPI)_(?:OPEN|CREATE|SYNC|(?:GET|PUT)_(?:VAR|ATT)\w{0,30})\s*\("
            r"|\bH5(?:[AD](?:READ|WRITE)|F(?:OPEN|CREATE|FLUSH))_F\s*\(",
            re.I,
        ),
        # 10. api (Public / Exported Surface)
        # Code exposed to the outside world. Visibility exports (`PUBLIC`) and FFI bridges (`BIND(C)`).
        "api": re.compile(
            r"\b(PUBLIC|BIND\s*\(\s*C\s*\))\b|"
            r"^[ \t]*(?:(?:PURE|ELEMENTAL|RECURSIVE)[ \t]+){0,5}(?:TYPE\s*\([^)]*\)[ \t]+)?(?:SUBROUTINE|FUNCTION)\s+[A-Za-z_]\w*",
            re.M | re.I,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. Variable assignments and standard memory manipulations.
        # Captures standard `=` (avoiding `==`, `<=`, etc.)
        # TWO FIXES:
        # 1. QUADRATIC BLOWUP: the unbounded `[A-Za-z0-9_%()]+` (no \b
        #    anchor) got retried at every position in a long `=`-less
        #    line, backtracking O(n) per position for O(n^2) total.
        #    Bounded to {0,199}; real Fortran variable/array-element
        #    expressions (even with subscripts) don't get remotely
        #    that long.
        # 2. KIND=/LEN=/etc EXCLUSION WAS LEAKY: the negative lookahead
        #    only blocks a match starting exactly at "KIND", not one
        #    starting mid-word (e.g. "KIND = 5" still matched "IND = "
        #    starting at position 1, since \bKIND doesn't apply there).
        #    Added a real `\b` + explicit `[A-Za-z_]` first-char
        #    requirement so the match can only start at a genuine word
        #    boundary, where the exclusion lookahead actually applies.
        "state_mutation": re.compile(
            # #2765 contract: an assignment STATEMENT writes. Anchoring to the statement
            # start (optional label) means `INTEGER :: X = 1` (the `::` breaks the match)
            # and a `KIND=`/`UNIT=` specifier inside a call do not count; a `DO I = 1, N`
            # header writes its control variable like C's `for (i = 0`.
            # #12170: a one-line `IF (..)`, `WHERE (..)` or `FORALL (..)` runs the assignment that follows it.
            r"^[ \t]*(?:\d{1,5}[ \t]+)?"
            r"(?:(?:IF|WHERE|FORALL)[ \t]*\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,120}\)){0,160}\)){1,240}\)[ \t]*)?"
            r"(?!(?:KIND|LEN|UNIT|FMT|FILE|STATUS|ACTION|IOSTAT|ERR|ACCESS|FORM|RECL|IOMSG|STAT|ERRMSG)[ \t]*=)"
            r"[A-Za-z_]\w*(?:[ \t]*\([^()\n]{0,120}\))?(?:%[A-Za-z_]\w*(?:[ \t]*\([^()\n]{0,120}\))?){0,5}[ \t]*=(?![=>])"
            r"|^[ \t]*(?:\d{1,5}[ \t]+)?DO[ \t]+(?:\d{1,5}[ \t]*,?[ \t]*)?[A-Za-z_]\w*[ \t]*=",
            re.I | re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented-out logic, commented-out structural code. Supports both Fortran 90+ (`!`) and legacy F77 (`C`/`*` in column 1).
        # #7207: a statement's shape (`(...)`, an assignment, `if (a .gt. b) then`, a bare `call name` /
        # `subroutine name`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "if|do|where|call|function|subroutine|allocate",
                marker=r"(?:!|^[cC*])",
                extra=r"(?<=if)[ \t]*\([^\n)]{0,200}\)[ \t]*then[ \t]*(?m:$)"
                r"|(?:(?<=call)|(?<=function)|(?<=subroutine))[ \t]+\w{1,64}[ \t]*(?m:$)",
            ),
            re.I,
        ),
        # 13. doc (Structured Documentation)
        # Documentation meant to be parsed by generators (Doxygen style `!>`, `!<`, or `! @`).
        "doc": re.compile(
            r"^[Cc*!dD][ \t]*[@><\\]|^[ \t]*![ \t]*(?:Description|Param|Return):",
            re.I | re.M,
        ),
        # 14. test (Testing & Assertions)
        # Test frameworks like pFUnit, generic assertions, and verification routines.
        # BUG FIX: all 5 pFUnit alternatives are `@`-prefixed -- the
        # leading \b could only fire when a word char immediately
        # preceded the `@`, never true for how these annotations are
        # actually written. None ever matched at all.
        "test": re.compile(
            r"@test\b|@(?:mpi)?assert[a-z]{1,40}\b|call[ \t]+assert_[a-z_]+"
            # #12170: pFUnit's fixtures and suites, and test-drive (the fpm / stdlib test library).
            r"|@(?:mpitest|before|after|testcase|testparameter|suite)\b"
            r"|^[ \t]*use[ \t]+testdrive\b|\bnew_(?:unittest|testsuite)[ \t]*\(|\bcall[ \t]+(?:test_failed|skip_test)[ \t]*\("
            r"|\bcall[ \t]+run_(?:testsuite|selected)[ \t]*\(",
            re.I | re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # Fortran 2008/2018 Coarrays (distributed shared memory programming natively in the language) and OpenMP pragmas.
        "concurrency": re.compile(
            r"\b(COARRAY|SYNC\s+ALL|SYNC\s+IMAGES|SYNC\s+MEMORY|CRITICAL|LOCK|UNLOCK|FAIL\s+IMAGE|FORM\s+TEAM|MPI_[A-Za-z_]+)\b|!\$(?:OMP|ACC)\b"
            # #12170: a loop whose iterations may run concurrently, and asynchronous I/O: the transfer it starts, the wait.
            r"|\bDO\s+CONCURRENT\b|\bASYNCHRONOUS\s*=\s*['\"]YES|^[ \t]*WAIT[ \t]*\((?![^\n]{0,200}\)[ \t]*=)",
            re.I | re.M,
        ),
        # 16. ui_framework (UI / View Components)
        # Fortran handles math and background computing. No native UI frameworks exist.
        "ui_framework": None,
        # 17. closures (Closures / Anonymous Functions)
        # Fortran does not natively support closures, lambdas, or anonymous functions.
        "closures": None,
        # 18. globals (Global / Shared State)
        # Persistent application state across scopes. F77 `COMMON` blocks, `SAVE` variables, and `EXTERNAL` procedures.
        "globals": re.compile(
            # #2858 contract: COMMON (shared storage), SAVE (a local whose storage
            # outlives the call) and a DATA-initialised variable (implicitly SAVEd)
            # are program-lifetime bindings; EXTERNAL declares a procedure NAME --
            # linkage, not state (corollary 4; 9 of 16 crucible hits).
            r"\b(COMMON|SAVE)\b|^[ \t]*DATA[ \t]+[A-Za-z_]",
            re.I | re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        # Fortran does not have Python-style decorators, but compiler directives heavily modify block execution behaviors.
        # BUG FIX: the shared trailing `\b` after the `$`-ending alternatives
        # (!DIR$/cDEC$) is a no-op in the realistic form -- real directives are
        # always written with a space after the `$` ("!DIR$ SIMD"), and `\b`
        # can never fire between two non-word characters. Only the OMP/ACC
        # alternatives (which end in a word character) legitimately need it.
        "decorators": re.compile(r"^[ \t]*(?:!DIR\$|cDEC\$|!\$OMP\b|!\$ACC\b)", re.I | re.M),
        # 20. generics (Generics / Type Parameters)
        # Fortran Generic Interfaces overriding operators/assignments, and Parameterized Derived Types (PDTs).
        # CRITICAL GUARDRAIL: Safely bounds `<[^>]*>` and parentheses `\([^)]*\)` to avoid ReDoS.
        # BUG FIX: the shared trailing `\b` applied to every alternative broke
        # 3 of 5 -- GENERIC::, TYPE name(...), and EXTENDS(...) all end in a
        # non-word character (`:` or `)`), so a `\b` immediately after can only
        # fire if the very next character is a word character, never true for
        # realistic code ("GENERIC :: foo", "TYPE point(k, n)", "EXTENDS(base)"
        # followed by whitespace/newline/EOF). Moved the boundary onto only the
        # two alternatives that actually end in a word character.
        "generics": re.compile(
            r"\b(?:INTERFACE\s+ASSIGNMENT\b|INTERFACE\s+OPERATOR\b|GENERIC\s*::|"
            r"TYPE\s+[A-Za-z_]\w*\s*\([^)]*\)|EXTENDS\s*\([^)]*\))",
            re.I,
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        # Modern Fortran implicit loops, array constructors (`[...]`, `(/.../)`), and parallel execution syntax (`DO CONCURRENT`, `FORALL`).
        "comprehensions": re.compile(r"\b(?:FORALL|DO\s+CONCURRENT)\b|\[[^\]]+\]|\(\/[^/]+\/\)", re.I),
        # 22. scientific (Numerical / Compute Libraries)
        # Native Fortran superpower: Vectorized matrix operations, tensor reductions, and strict scientific primitive typing.
        # #2899: intrinsics anchored to their call form -- with re.I, bare `sum`, `exp`,
        # `mod` etc. matched ordinary variable names (fortran's top bleed, 28/file).
        "scientific": re.compile(
            r"\b(MATMUL|DOT_PRODUCT|TRANSPOSE|SUM|PRODUCT|MAXVAL|MINVAL|MAXLOC|MINLOC|RESHAPE|MOD|MODULO|"
            # #12170: judged by function (ruling 2026-12-28): the special functions and the legacy type-specific names join;
            # CEILING and FLOOR (utilities) and a primitive's `KIND=` leave. BLAS / LAPACK are the linear algebra library,
            # PLplot the plotting one, and the random generator counts as C's does.
            + _MATH_FUNCS
            + r")\s*\(|\bCALL\s+(?:RANDOM_NUMBER|RANDOM_SEED)\b"
            r"|\bCALL\s+[SDCZ](?:(?:GE|GB|GT|PO|PB|PT|SY|HE|TR|TB|TP|OR|UN)(?:SV|SVX|TRF|TRS|TRI|CON|EV|EVD|EVR|EVX|SVD|SDD|LS|LSY|LSD|QRF"
            r"|MM|MV|SM|RK|R2K|GQR|MQR)|AXPY|COPY|SCAL|SWAP|GER|GERU|GERC)\s*\("
            r"|\bCALL\s+PL(?:INIT|END|ENV|COL0|LAB|LINE|POIN|STRING|HIST|BIN|FILL|CONT|SHADES?|SURF3D|MESH|SSUB|ADV|BOX)\b"
            r"|^[ \t]*USE\b[^!\n]{0,40}\bIEEE_ARITHMETIC\b",
            re.I | re.M,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # High Cognitive Load: Memory aliasing (`EQUIVALENCE`), multiple entry points (`ENTRY`), Object-Oriented runtime dispatch (`CLASS DEFAULT`, `%`), and unstructured `NAMELIST` loading.
        "reflection_metaprogramming": re.compile(
            # #12170: ENTRY as a statement; `entry%name` and `entry = 1` use a variable.
            r"\b(EQUIVALENCE|SELECT\s+TYPE|CLASS\s+DEFAULT|NAMELIST|VOLATILE)\b|^[ \t]*ENTRY[ \t]+[A-Za-z_]",
            re.I | re.M,
        ),
        # 24. import (Dependency Inclusions)
        # Dependency linkage across Fortran modules and files.
        # #2875 contract C5: statement position (`use ysu (option1)` inside a string
        # literal was counted); C3: `IMPORT` is host association inside an interface
        # body -- nothing external is bound. `#include` is the preprocessor form.
        "import": re.compile(
            r"^[ \t]*(?:USE(?=[ \t]*(?:,|::)|[ \t]+[A-Za-z])|INCLUDE[ \t]*['\"]|#[ \t]*include\b)", re.I | re.M
        ),
        "_declaration_capture": re.compile(
            r"^[ \t]*MODULE[ \t]+(?!PROCEDURE\b|SUBROUTINE\b|FUNCTION\b|PURE\b|ELEMENTAL\b|RECURSIVE\b|IMPURE\b)([a-zA-Z][a-zA-Z0-9_]*)",
            re.IGNORECASE | re.MULTILINE,
        ),
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:USE(?:\s+|\s*(?:,[^:]*)?::\s*)([a-zA-Z0-9_]+)|INCLUDE[ \t\n]*['\"]([^'\"]+)['\"]|SUBMODULE\s*\((?=[^)]*\))\s*([^):]+)[^)]*\)|#[ \t]*(?-i:include)[ \t]*(?:\"([^\"\n]+)\"|<([^<>\n]+)>))",
            re.IGNORECASE | re.MULTILINE,
        ),
        # 25. ownership (Authorship Metadata)
        # Identifying the developer, maintainer, or copyright holder natively.
        # #2882 contract: C1 the keyed line tolerates indentation; `Developer:` joins the family; C2 `Copyright` never counted here
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:!+|[cCdD*](?=[ \t]))[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # Audit tags establishing traceability of intent back to physics papers or architectural specifications.
        # CRITICAL: Removed (?i) to enforce strict uppercase [SPEC-XYZ] tags and prevent prose collisions.
        "spec_exposure": re.compile(r"\[\s*(?:SPEC\s*-\s*\d+|AUDIT-[A-Z0-9_-]+)\s*\]"),
        # 31. ssr_boundaries (Server-Side Rendering)
        # Fortran does not perform Server-Side Rendering.
        "ssr_boundaries": None,
        # 32. events (Event Emitters / Pub-Sub)
        # Fortran 2018 natively introduced Event-Driven programming primitives for Coarray synchronization.
        "events": re.compile(r"\b(EVENT\s+POST|EVENT\s+WAIT|EVENT_QUERY)\b", re.I),
        # 33. dependency_injection (Dependency Injection / IoC)
        # Fortran handles linkages procedurally or via modules. No native DI containers or decorators exist.
        "dependency_injection": None,
        # Low-level systems language concepts mapped to Fortran paradigms.
        # 34. macros (Preprocessor Directives / Macros)
        # Fortran utilizes the standard C Preprocessor (cpp) allowing for structural `#define`, `#ifdef` pathing (e.g., `#ifdef MPI`).
        "macros": re.compile(
            r"^[ \t]*#(?:define|undef|if|ifdef|ifndef|elif|else|endif|include|pragma)\b",
            re.M | re.I,
        ),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Explicit memory mapping: the `POINTER` attribute, the pointer assignment `p => t`, and the C-FFI address
        # types and calls (`type(c_ptr)`, `c_loc`, `c_f_pointer`).
        # #11125: a bare `=>` is also a `use` rename, `associate`, `select type` and a type-bound binding, so the
        # assignment counts only where it starts a statement (not on a line a trailing `&` continues).
        "pointers": re.compile(
            r"\bpointer\b|\btype[ \t]*\([ \t]*c_(?:fun)?ptr[ \t]*\)|\bc_(?:fun)?loc[ \t]*\(|\bc_f_(?:proc)?pointer[ \t]*\("
            r"|(?<!&\n)(?<!&\r\n)(?:^|;)[ \t]*(?:\d+[ \t]+)?(?:if[ \t]*\((?:[^()\n]|\([^()\n]*\))*\)[ \t]*)?"
            r"[a-z_]\w*(?:[ \t]*%[ \t]*[a-z_]\w*|\((?:[^()\n]|\([^()\n]*\))*\))*[ \t]*=>",
            re.M | re.I,
        ),
        # 36. memory_alloc (Manual Memory Management)
        # Dynamic memory allocation managed explicitly by the developer on the heap.
        # #10892: DEALLOCATE / FREE are releases, counted by `cleanup`.
        "memory_alloc": re.compile(r"\b(ALLOCATE|MOVE_ALLOC|MALLOC)\b", re.I),
        # 37. inline_asm (The Bare Metal)
        # Fortran delegates assembly to standard C linkage. Inline ASM is explicitly not supported natively in Fortran code.
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (The Structured Observers)
        # CRITICAL GUARDRAIL: Isolates structured diagnostic output (custom Fortran loggers) away from raw terminal prints.
        "telemetry": re.compile(
            r"\b(?:call[ \t]+)?(?:log_info|log_error|log_warn|log_debug|logger%info|logger%error|logger%warn|logger%debug|flog)\b"
            # #12170: the recording methods of stdlib_logger, on any logger object.
            r"|%[ \t]*log_(?:information|warning|error|debug|message|io_error|text_error)[ \t]*\(",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # Raw terminal output natively dumping to stdout.
        "debug_prints": re.compile(
            r"\b(?:PRINT\b|WRITE\s*\(\s*" + _CONSOLE_UNIT + r"\s*[,)])"
            # #12170: gfortran's stack dump.
            r"|\bCALL\s+BACKTRACE\b",
            re.I,
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        # Forceful type coercion bypassing the safety engine. Strictly defining known Fortran intrinsic type conversion functions.
        "explicit_casts": re.compile(
            # #12203: a type spec (`real(dp) :: x`, `real(8) function f`, `type(real(8))`, `implicit real(a-h)`) declares
            # and converts nothing: it is followed by `::` or a name, which a call never is.
            r"(?i)(?<!implicit )(?<!type\()(?<!class\()(?<!procedure\()"
            r"\b(?:int|real|cmplx|dble|achar|char|iachar|ichar|nint|floor|ceiling|float|ifix|idint|idnint|sngl|dfloat|dcmplx|logical)"
            r"(?![ \t]*\((?:[^()\n]|\([^()\n]{0,80}\)){0,80}\)[ \t]*(?:::|[A-Za-z_]|,[^\n]{0,150}::))"
            r"[ \t]*\([^)]{0,2000}\)"
            # #12170: a reinterpretation is a site here and of safety_bypasses (ruling 2026-12-28).
            r"|" + _REINTERPRETS
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # Hard execution destruction and unrecoverable exceptions.
        "panics_and_aborts": re.compile(r"(?i)\b(?:stop|error[ \t]+stop|call[ \t]+(?:exit|abort|mpi_abort))\b"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # Forcing threads to sleep.
        "thread_sleeps": re.compile(r"(?i)\bcall[ \t]+(?:sleep|usleep|sleepqq|pxfsleep)\b"),
        # 43. bitwise_ops (Bitwise Operations)
        # Low-level byte manipulation utilizing Fortran's explicit intrinsic bitwise functions.
        # #12170: F2008's shifts join; ISHFTC leaves, a rotate being a library call and no operator (ruling 2026-12-28).
        "bitwise_ops": re.compile(
            r"(?i)\b(?:iand|ior|ieor|not(?=[ \t]*\()|ishft|btest|ibset|ibclr|ibits|(?:d?shift[lra]|[lr]shift)(?=[ \t]*\())\b"
            # #12200: the GNU and() / or() / xor() intrinsics; `.or.(` and `x%or(` are not them
            r"|(?i:(?<![.\w%])(?:and|or|xor)(?=\())"
        ),
        # 44. sync_locks (Resource Management & Stability)
        # Explicit coordination to prevent race conditions .
        "sync_locks": re.compile(
            r"(?i)\b(?:lock|unlock|critical|sync[ \t]+all|sync[ \t]+images|sync[ \t]+memory)\b"
            # #12170: the atomic subroutines on coarrays.
            r"|\bcall[ \t]+atomic_(?:define|ref|add|and|or|xor|cas|fetch_(?:add|and|or|xor))\b"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # Explicit locking of data to prevent mutation .
        # BUG FIX: the shared trailing `\b` broke the intent(...) alternative,
        # which ends in a literal `)` (non-word) -- same defect class as the
        # `safety` rule's INTENT(...) alternative above. Dropped the trailing
        # boundary for it; `)` is already unambiguous.
        "immutability_locks": re.compile(r"(?i)\bparameter\b|\bintent[ \t]*\([ \t]*in[ \t]*\)"),
        # 46. cleanup (Resource Cleanup / Teardown)
        # Explicit destruction of state or closing of streams .
        "cleanup": re.compile(
            r"(?i)\b(?:close|deallocate|nullify)\b|\bfree\b(?=[ \t]*\()"
            # #12170: MPI's teardown and handle releases, a NetCDF dataset's or an HDF5 object's close.
            r"|\bcall[ \t]+mpi_(?:finalize|(?:comm|type|win|group|op|info)_free|file_close)\b"
            r"|\b(?:nf90|nf|nfmpi)_close[ \t]*\(|\bh5(?:[a-z]{1,2})?close_f[ \t]*\("
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Logic hidden from view via visibility modifiers .
        "encapsulation": re.compile(r"(?i)\bprivate\b"),
        # 48. listeners (Event Listeners / Observers)
        # Waiting to receive state from an external broadcast .
        "listeners": None,
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # Framework code that explicitly bypasses verification.
        # #12600: pFUnit's `@disable` (its preprocessor reads it alone on a line) and test-drive's `call skip_test(..)`.
        "test_skip": re.compile(r"^[ \t]*@disable[ \t\r]*$|\bcall[ \t]+skip_test[ \t]*\(", re.I | re.M),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Fortran Specifics) ---
        # auth_middleware (#3004): contract-level absence. A numerical language:
        # no session, credential or privilege vocabulary; OS identity is outside
        # the language.
        "auth_middleware": None,
        # #2898: READ(/WRITE(/OPEN( removed -- formatted record I/O is io's (its rule
        # already counts them). NAMELIST and FORMAT are fortran's serialization formats.
        "serialization_parsing": re.compile(r"(?i)\b(NAMELIST|FORMAT)\b"),
        # #2898: contract-level absence. SCAN/INDEX/VERIFY/ADJUSTL/ADJUSTR are string
        # intrinsics that take no pattern -- standard fortran has no regex engine.
        "regex_execution": None,
        "time_date_logic": re.compile(r"(?i)\b(DATE_AND_TIME|SYSTEM_CLOCK|CPU_TIME)\b"),
        # BUG FIX: the shared trailing `\b` made the `OMP_` prefix alternative
        # unreachable -- `OMP_` ends in `_` (a word char), and real OpenMP
        # runtime calls always continue with more word characters right after
        # (`OMP_GET_THREAD_NUM`), so the boundary could never fire (both sides
        # word chars). `OMP_` was clearly meant as a prefix match, not an
        # exact-token match -- dropped the trailing boundary for it.
        "ipc_rpc_bridges": re.compile(r"(?i)\b(?:MPI_Init|MPI_Send|MPI_Recv|MPI_Bcast|EXECUTE_COMMAND_LINE)\b|\bOMP_"),
        # system_config_mutation (#3084): contract-level absence. scientific-
        # compute domain; no host-configuration vocabulary in the language's own
        # morphology.
        "system_config_mutation": None,
    },
}
