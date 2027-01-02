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

from .._shared_patterns import CALLS_OUT_C_STYLE, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "GNU M4 1.4+ / Autoconf 2.71+",
        "last_updated": "2026-03-11",
        "blueprint_version": "v5.1",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard macros, Autotest suites (.at), Autoconf logic (.ac), and template stubs (.in).
    "extensions": [".m4", ".at", ".ac", ".in"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: The undeniable structural anchors of the GNU build system.
    "exact_matches": ["configure.ac", "configure.in"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Automake configurations and standard Makefiles acting as contextual baselines for ambiguous .in templates.
    "discriminators": [
        ".m4",
        "Makefile.am",
        "Makefile.in",
        "aclocal.m4",
        "config.h.in",
    ],
    # EXECUTION SIGNATURES: M4 is a macro processor; no traditional shebangs exist.
    "shebangs": [],
    # UPGRADED: Maps to Family 8 (Singular/Unique)
    # Rationale: M4 uniquely uses the `dnl` (Delete to NewLine) macro to act as its
    # line-level Commented / Non-Executable Text.
    "lexical_family": "line_exclusive",
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        "_calls_out_ignore": frozenset(
            {
                "ifelse",
                "ifdef",
                "define",
                "m4_define",
                "m4_if",
                "m4_ifdef",
                "dnl",
                "include",
                "sinclude",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # M4 branching logic and Autoconf shell-generation branches.
        "branch": re.compile(r"\b(?:ifelse|ifdef|AS_IF|AS_CASE|m4_if|m4_case|m4_cond|m4_ifval|m4_ifblank)\b"),
        # 2. args (Calls & Signatures With Arguments)
        # M4 positional arguments.
        # #2784: m4, like shell, has NO formal parameter list -- `m4_define(foo,
        # [...])` names no parameters, and `$1`/`$@` inside the body IS the whole
        # parameter surface (settled as intended morphology for the FILE-LEVEL
        # count in keyword-rosetta's `m4-parameters-are-use-sites` ledger entry,
        # which this change deliberately leaves untouched: wrapping the existing
        # alternation in one capture group changes no match boundary, so the raw
        # rule count is byte-for-byte identical).
        # What it DOES fix is the PER-FUNCTION arity `_calculate_block_metrics`
        # derives. m4 has no `args_search_text` bound (that exists only for
        # objective-c/c/cpp/dart), so the generic derivation `.search()`es the
        # whole macro body and trusts the single LEFTMOST hit -- which reads
        # `AS_IF([test "$1"], [do_thing($3)])` as arity 1, silently dropping every
        # higher position after the first. Shell hit exactly this in #1518 and
        # solved it with `_args_findall_max_groups`, which makes the shared
        # counter re-scan the whole block and take the HIGHEST positional index
        # seen (`_count_shell_positional_max`) rather than the first match or a
        # count of matches. Group 1 is the hook that helper indexes on, so the
        # alternation is wrapped rather than left group-less. Bare `$@`/`$*`
        # (variadic, no explicit index) resolve to "at least 1" and `$0` (the
        # macro's own name) never raises the max, both handled by that helper.
        "args": re.compile(r"(\$[0-9]+|\$[@*#])"),
        "_args_findall_max_groups": {1},
        # 3. structural_boundaries (Structural Keywords)
        # Execution flow diversion and dependency signaling.
        "structural_boundaries": re.compile(r"\b(?:divert|undivert|m4_divert|m4_undivert|m4_require|AC_REQUIRE)\b"),
        # 4. func_start (Executable Logic Anchors)
        # Defining a macro establishes an executable logic block in M4.
        # BUG FIX (2026-08-20, tri-comparison ledger sweep): the old pattern captured
        # the DEFUN KEYWORD itself as group 1 (e.g. "AC_DEFUN"), not the macro actually
        # being defined -- structurally identical to matching "def" as a function's name
        # instead of what follows it. Now captures the real first-argument macro name,
        # tolerating all three real m4 quoting conventions seen in production autoconf
        # code: classic backtick/apostrophe (`name'), bracket (`[name]`, or the more
        # defensive double-bracket `[[name]]`), and unquoted.
        "func_start": re.compile(
            r"^[ \t]*(?:m4_define|define|AC_DEFUN|AC_DEFUN_ONCE|AU_DEFUN|m4_defun)\s*\("
            r"\s*(?:`([A-Za-z_][A-Za-z0-9_]*)'|\[{1,2}([A-Za-z_][A-Za-z0-9_]*)\]{0,2}|([A-Za-z_][A-Za-z0-9_]*))",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        "class_start": None,  # M4 is a macro processor, lacking objects.
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # Autoconf environment checks and M4 assertions.
        "safety": re.compile(
            r"\b(?:m4_assert|AS_VERSION_COMPARE|AC_CHECK_PROGS?|AC_CHECK_LIB|AC_CHECK_HEADERS?|AC_CHECK_FUNCS?|m4_warn)\b"
        ),
        # 7. safety_bypasses (Unsafe Constructs: quote/comment redefinition and m4_ignore)
        # Dynamically altering the quote characters or comment strings breaks the parser context completely.
        "safety_bypasses": re.compile(r"\b(?:changequote|changecom|m4_changequote|m4_changecom|m4_ignore)\b"),
        # 8. danger (High-Risk Execution / System Calls)
        # Executing raw shell commands during macro expansion (not generation).
        "high_risk_execution": re.compile(r"\b(?:syscmd|esyscmd|m4_syscmd|m4_esyscmd)\b"),
        # 9. io (I/O & Network Boundaries)
        # Reading system values, creating temp files, or emitting generated configurations.
        "io": re.compile(r"\b(?:sysval|mkstemp|maketemp|m4_mkstemp|m4_maketemp|AC_CONFIG_FILES|AC_OUTPUT)\b"),
        # 10. api (Public / Exported Surface)
        # M4 macros are inherently public, but these explicitly export state into the generated Makefile/C headers.
        "api": re.compile(r"\b(?:AC_SUBST|AC_DEFINE|AC_PROVIDE|m4_provide)\b"),
        # #2872: the ORPHAN-CENSUS EXEMPTION -- see the matching note in
        # shell.py and #2823's plural form in scheme.py. `AC_PROVIDE([name])` /
        # `m4_provide([name])` publish the macro `name` as a provided feature;
        # naming a macro in a provide statement is a visibility DECLARATION, not
        # a use, so this captures that NAME (group 1) and `_is_orphan` discounts
        # only that capture's own span. Without it the api plant the corpus wants
        # to land on this form would clear the orphan flag it is meant to leave
        # standing (keyword-rosetta#53). Group 1 is the name inside the argument;
        # the leading `[` is m4's quote char and is optional so the bare
        # `AC_PROVIDE(name)` form is captured too. Singular rather than the list
        # form because each provide clause names exactly one feature. Leading `_`
        # keeps it out of `coding_analysis`'s rule loop and the counts schema, the
        # same way `_scope_filters` does.
        # #3641: possessive blanks around the optional `[`: linear, same matches
        "_visibility_export": re.compile(r"\b(?:AC_PROVIDE|m4_provide)\b[ \t]*\([ \t]*+\[?[ \t]*+([a-zA-Z_]\w*)"),
        # 11. flux (State Mutation)
        # Stack-based macro overriding and list appending.
        "state_mutation": re.compile(
            # #2765 contract: `popdef` restores a definition and is the `cleanup` rule's
            # token (count contract corollary 4); `pushdef`/`m4_append` write one.
            # #12191: also the forced copy / rename over a macro, a set element removal and m4sh's shell-variable
            # writes. A second `define` of a name is a write too, but one statement cannot show the name exists: open.
            r"\b(?:pushdef|m4_pushdef|m4_append|m4_append_uniq|m4_combine|m4_set_add|m4_set_add_all|m4_list_append"
            r"|m4_copy_force|m4_rename_force|m4_set_remove|AS_VAR_(?:SET|APPEND|ARITH|COPY))\b"
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented-out macro definitions.
        # COMMENT-STYLE COMPLETENESS (Engine Rule 12): GNU M4's actual default
        # lexer-level comment delimiter is `#`-to-newline (confirmed in the shared
        # line_exclusive family table in gitgalaxy_config.py, which prism.py uses
        # to segment the comment stream for every line_exclusive language) --
        # `dnl` is a separate, macro-level discard-to-newline mechanism. Real
        # Autoconf/m4 corpus files use `#` comments as heavily as (often more
        # heavily than) `dnl`. Wired to both prefixes; only checking `dnl` missed
        # the dominant style.
        "dead_code": re.compile(r"^[ \t]*(?:dnl[ \t]+|#[ \t]*)(?:m4_define|define|AC_DEFUN|ifelse|AS_IF)\b", re.M),
        # 13. doc (Structured Documentation)
        # Documentation blocks or explicit copyright insertions into the output script.
        # Same comment-style completeness fix as dead_code above.
        "doc": re.compile(r"^[ \t]*(?:dnl[ \t]+|#[ \t]*)@(?:param|return|brief)|AC_COPYRIGHT\b", re.M),
        # 14. test (Testing & Assertions)
        # The GNU Autotest framework.
        "test": re.compile(r"\b(?:AT_SETUP|AT_CHECK|AT_CLEANUP|AT_INIT|AT_DATA)\b"),
        # --- 🔬 PHASE 3: SPECIALIZED SENSORS (Architecture & Complexity) ---
        # 15. concurrency
        "concurrency": None,
        # 16. ui_framework
        "ui_framework": None,
        # 17. closures
        "closures": None,
        # 18. globals (Global / Shared State)
        # Environment variables mapped into the configure script.
        "globals": re.compile(r"\b(?:AC_ARG_VAR|AC_ENV_VAR|m4_divert_text)\b"),
        # 19. decorators
        "decorators": None,
        # 20. generics
        "generics": None,
        # 21. comprehensions (Iterators / Comprehensions)
        # M4 map and foreach iterative constructs.
        "comprehensions": re.compile(r"\b(?:m4_foreach|m4_foreach_w|m4_map|m4_map_sep)\b"),
        # 22. scientific (Numerical / Compute Libraries)
        # M4's native integer arithmetic evaluator.
        "scientific": re.compile(r"\b(?:eval|m4_eval)\b"),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # Advanced string metaprogramming and regex substitutions.
        "reflection_metaprogramming": re.compile(
            r"\b(?:translit|patsubst|regexp|m4_translit|m4_bpatsubst|m4_bregexp|m4_pattern_allow)\b"
        ),
        # 24. import (Dependency Inclusions)
        # File inclusions.
        # #2875 contract C5: the m4 form is `include(`; a path whose first component is
        # a directory named include (`include/Makefile \`) is not one.
        "import": re.compile(r"^[ \t]*(?:m4_)?s?include\(", re.M),
        # BUG FIX (#2652 shape, #2668): the `import` rule above counts the
        # signal but produced no DAG edge, so m4 sat in keyword-rosetta's
        # `no-dependency-capture-languages` ledger entry with popularity,
        # betweenness and producer_ratio structurally 0 and orphan->api
        # conversion unable to fire. Captures the included file out of all
        # four spellings and past m4's own quoting -- `include(b.m4)`,
        # ``include(`b.m4')``, `m4_include([build-aux/foo.m4])`. Both
        # quantifiers are bounded (Engine Rule 14).
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:m4_)?s?include\([ \t]*[\[`'\"]{0,2}([^\s\]`'\")]{1,200})",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # Same comment-style completeness fix as dead_code above (Engine Rule 12).
        # #2882 contract: C2 AC_COPYRIGHT is doc's alone (the intentional dual retired), `Copyright:`/`License:` out; every alternative captures (C3)
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:dnl\b|#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?!(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|(?<=[,;{(])[ \t][ \t]*+(?:\*/|-->)?[ \t]*+$)[ \t]*+[^ \t\n])*+(?:(?<=[,;{(])[ \t])?)(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|@author:?[ \t]+(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$",
            re.I | re.M,
        ),
        # --- 🌌 PHASE 4: EXTENDED DIMENSIONS (Specialized Sub-Equations) ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[[ \t]*(?:SPEC[ \t]*-[ \t]*\d{1,10}|\b(?:spec|audit)\b)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries
        "ssr_boundaries": None,
        # 32. events
        "events": None,
        # 33. dependency_injection
        # M4 dependency chaining to ensure macros execute in the correct order.
        "dependency_injection": re.compile(r"\b(?:AC_REQUIRE|m4_require)\b"),
        # 34. macros (Preprocessor Directives / Macros)
        # M4 is the macro engine, but this tracks configuring C-level preprocessor hooks.
        "macros": re.compile(r"\b(?:AC_DEFINE|AC_DEFINE_UNQUOTED|AH_TEMPLATE)\b"),
        # 35. pointers
        "pointers": None,
        # 36. memory_alloc
        "memory_alloc": None,
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # Logging configure progress securely to stdout and config.log.
        "telemetry": re.compile(r"\b(?:AC_MSG_CHECKING|AC_MSG_RESULT|AC_MSG_WARN|AC_MSG_NOTICE)\b"),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # Raw M4 error printing.
        "debug_prints": re.compile(r"\b(?:errprint|m4_errprint)\b"),
        # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": None,
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # Hard aborts.
        "panics_and_aborts": re.compile(r"\b(?:m4_fatal|AC_MSG_ERROR|AC_MSG_FAILURE|AS_EXIT)\b"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # Raw sleeps in generated scripts.
        "thread_sleeps": re.compile(r"\b(?:sleep)\b"),
        # 43. bitwise_ops (Bitwise Operations)
        # #12600: `eval` / `m4_eval` is the only place m4 has operators (`<<` `>>` `&` `^` `|` `~`); the shell text around it is not m4's. One site per
        # expression holding one, as shell's `((`. `^` is xor in GNU m4 1.4 (some other m4s read it as power). `&&`, `||` and an autoconf
        # `<<...>>` quote (`eval(<<1>>)`) are none.
        "bitwise_ops": re.compile(
            r"(?<!\w)(?:m4_)?eval\((?:[^()]|\((?:[^()]|\([^()]{0,40}\)){0,40}\)){0,100}?(?:\([^()]{0,80}?){0,2}?"
            r"(?:(?<![(,\[<>])(?:<<|>>)(?![ \t]*[),])|\^|~|(?<!&)&(?!&)|(?<!\|)\|(?!\|))"
        ),
        # 44. sync_locks
        "sync_locks": None,
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": None,  # M4 macros are mutable by design.
        # 46. cleanup (Resource Cleanup / Teardown)
        # Macro unloading and Autotest tear-downs.
        "cleanup": re.compile(r"\b(?:m4_popdef|popdef|AT_CLEANUP)\b"),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Forbidding specific patterns from reaching the output script.
        # #2766: contract-level absence. m4_pattern_forbid is an error-generation
        # directive (an assertion shape), not a name-visibility marker; m4 macros are
        # globally visible. See #2872 for the m4/makefile visibility questions.
        "encapsulation": None,
        # 48. listeners
        "listeners": None,
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # Skipping tests in the Autotest framework.
        "test_skip": re.compile(r"\b(?:AT_SKIP_IF)\b"),
    },
}
