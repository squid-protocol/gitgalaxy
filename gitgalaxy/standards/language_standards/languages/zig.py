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

from .._shared_patterns import CALLS_OUT_C_STYLE, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Zig 0.15.2 (Modern Comptime, Explicit Allocators, Error Sets)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # #12095: a declaration without `pub` is private to its file, so unmarked functions count as hidden in API exposure.
    "hidden_by_default": True,
    # COMPREHENSIVE SURFACE AREA: Standard sources and Zig Object Notation (ZON) files which are structurally Zig AST.
    "extensions": [".zig", ".zon"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: The pure-code build scripts that act as the architectural anchors of a Zig project.
    "exact_matches": ["build.zig", "build.zig.zon"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Zig's build system files ensure that ambiguous contexts are locked in perfectly.
    "discriminators": [".zig", "build.zig", "build.zig.zon"],
    # EXECUTION SIGNATURES: Zig is compiled, but `zig run` can be invoked via shebang in scripting scenarios.
    "shebangs": ["zig"],
    # UPGRADED: Maps to Family 8 (Singular/Unique)
    # Rationale: Zig intentionally omits multi-line block comments to keep parsing simple, exclusively using '//'.
    "lexical_family": "line_exclusive",
    # #3553: `@import("x.zig")` is a path relative to the importing file, so the network
    # resolver tries dirname(importer)/x.zig before a name search.
    "imports_resolve_from_importer_dir": True,
    # #10126: receiver types for the call resolver: a receiver written with a `std` type (`var g: std.Io.Group`)
    # is the standard library's, never a repo function (core/receiver_types.py).
    "calls_out_receiver_types": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "and",
                "or",
                "orelse",
                "else",
                "fn",
                "callconv",
                "align",
                "addrspace",
                "linksection",
                "union",
                "enum",
                "struct",
                "volatile",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes unique 'orelse' and 'catch' patterns.
        # #2545: `return` removed -- was phantom-counting every early-return function as a
        # branch with no real decision point. Rust, zig's closest sibling with the exact
        # same error-propagation-via-return idiom, doesn't count it either. Already tracked
        # under `structural_boundaries` below, so this is a pure de-duplication. Corpus
        # impact: zig branch 19 (planted 3, +280%) -> exact.
        "branch": re.compile(r"(?<!@\")\b(if|else|switch|while|for|orelse)\b(?!\")"),
        "short_circuit": re.compile(r"\b(?:and|or)\b"),
        # 2. args (Calls & Signatures With Arguments). Captures parameters in function signatures.
        "args": re.compile(
            r"\bfn[ \t\n]*(?:@\"[^\"]+\"|[a-zA-Z_]\w*[ \t\n]*)?\(((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\([^)(]*\))*\))*\))*\))*)\)"
        ),
        # #1645: group 1 above captures ONLY the bare inner parameter-list
        # text -- never a self-wrapped "(...)" pair of its own (unlike
        # python's args group, this one never shares group(0) with a
        # "fn name(...)" prefix). Tells detector.py's args-counting to
        # depth-count top-level commas directly over the whole captured
        # string instead of either the naive whitespace-split fallback
        # (which miscounts a single typed param like `self: Default` as 2
        # tokens) or `_count_top_level_args`'s default wrapper-detection
        # (which mistakes a param TYPE's own parens -- `ctx: @This()`,
        # function-pointer params -- for the signature's outer wrapper and
        # truncates/zeroes the count). See `_args_bare_body_groups` in
        # detector.py's `_calculate_block_metrics` for the full story.
        "_args_bare_body_groups": {1},
        # 3. structural_boundaries (Structural Keywords). Structural boundaries. EXCLUDES access modifiers and const (Immutability).
        "structural_boundaries": re.compile(
            r"(?<!@\")\b(var|return|break|continue|defer|errdefer|unreachable|resume|suspend|await|nosuspend|usingnamespace)\b(?!\")"
        ),
        # 4. func_start: Executable Logic Anchors. Anchors logic blocks (fn). EXCLUDES struct/enum/union headers.
        # #11125: an `extern fn name(...) T;` is a bodiless prototype (the body is in another object), so it opens no
        # block: `extern` is not an accepted modifier (626 of the crucible's surplus). `export fn` has a body and counts.
        "func_start": re.compile(
            r"^[ \t]*(?:(?:pub|export(?:[ \t]+\"(?:[^\"\\]|\\.)*\")?|inline|noinline|callconv\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\([^)(]*\))*\))*\))*\))*\)|linksection\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\([^)(]*\))*\))*\))*\))*\)|align\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\((?:[^)(]|\([^)(]*\))*\))*\))*\))*\))[ \t\n]+)*fn[ \t\n]+(@\"(?:[^\"\\]|\\.)*\"|[a-zA-Z_]\w*)(?=[ \t\n]*\()",
            re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines structural entities (struct, enum, union, error, opaque).
        # #1295: an optional `\(` and/or `\*` step-over added between `=`
        # and the packed/extern modifier so two real corpus-confirmed
        # idioms aren't missed: a parenthesized-wrapped anonymous struct
        # (`const lenAsc = (struct { ... }).lenAsc;`, common for a
        # struct-as-namespace immediately projecting one declaration out
        # of itself) and a pointer-to-opaque handle type (`const HMONITOR
        # = *opaque {};`, the standard idiom for an opaque OS handle).
        #
        # ReDoS fix: the previous form paired an unbounded `[^=;]{0,150}` gap
        # with a `*`-group that nested `+` over overlapping whitespace/word
        # classes ((?:[A-Za-z0-9_. \t\n]+\|\|...)+). On ordinary `const x = ...`
        # lines that don't terminate in a type keyword the engine backtracked
        # catastrophically (a single 18KB file could take 400s+). It is now
        # structurally linear: the pre-`=` gap is line-local (`\n`-excluded)
        # and lazy, and the step-over is a bounded `{0,8}` of alternatives that
        # each consume >=1 char with non-overlapping classes. Match set is
        # byte-for-byte identical to the old rule on well-formed corpus input.
        "class_start": re.compile(
            r"^[ \t]*(?:pub[ \t\n]+)?(?:const|var)[ \t\n]+(@\"[^\"]+\"|[a-zA-Z_]\w*)(?:(?!\b(?:const|var)\b)[^=;]){0,150}=[ \t\n]*(?:(?:packed|extern|inline)[ \t\n]+|align\([^)]*\)[ \t\n]+|if[ \t]*\([^)]*\)[ \t\n]*|List\([ \t\n]*|\[_\][ \t\n]*|[A-Za-z0-9_.]+[ \t\n]*\|\|[ \t\n]*|[(*][ \t\n]*){0,8}(?:struct|enum|union|error|opaque)(?=[ \t\n]*[{(])",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards). Error handling, payload capturing (|val|), and debug assertions.
        "safety": re.compile(r"\b(try|catch|orelse|errdefer|std\.debug\.assert)\b|\|[ \t]*[a-zA-Z_]\w*[ \t]*\|"),
        # 7. safety_bypasses (Unsafe Constructs: undefined, unreachable, raw pointer casts)
        # BUG FIX: the 6 `@`-prefixed builtins (Zig's cast/truncate
        # operations are all `@builtin` forms) start with a non-word
        # char, so the shared leading \b could only fire when a word
        # char immediately preceded the `@` -- never true for how
        # builtins are actually written. None of the 6 ever matched.
        "safety_bypasses": re.compile(
            r"\b(?:undefined|unreachable)\b"
            r"|@ptrCast|@intCast|@alignCast|@bitCast|@truncate|@enumFromInt"
        ),
        # 8. danger: High-Risk Execution. Forceful panics and process terminations.
        # BUG FIX: `@panic` is `@`-prefixed -- same leading-\b bug.
        # #2878 contract C2: `.panic` enum tags, `panic,` fields and the `pub fn panic(` handler
        # definition are not sites; the call and the builtin are.
        "high_risk_execution": re.compile(
            r"@panic\b|\bstd\.(?:process\.(?:exit|abort)|debug\.panic|os\.abort)\b|(?<!fn )(?<![.\w\"])panic\s*\("
        ),
        # 9. io: I/O & Network Boundaries. Standard library IO, Network, and Filesystem interactions.
        "io": re.compile(r"\b(std\.fs|std\.net|std\.io(?!\.getStdOut)|std\.ChildProcess|std\.posix|std\.os)\b"),
        # 10. api (Public / Exported Surface). Exposed boundaries via 'pub' and 'export' (C ABI).
        "api": re.compile(r"\b(pub|export)\b"),
        # 11. flux: State Mutation. State mutation (var) and pointer dereference assignments (.* =).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `var x = v` declares (corollary 1) and `_ = v` discards (the blank identifier
            # is not state); `x = v`, `x += 1`, `p.* = v` write.
            # #11125: a write starts a statement after `;`/`{`/`}`, `else`/`defer`/`errdefer`, the
            # condition of `if`/`while`/`for`/`switch`, a capture `|x|`, a continue expression `: (`
            # and a switch prong `=>` (whose trailing comma ends the prong, not an enum member). The
            # target may be `@field(..)`, `@"name"`, `.?`, a member of a call's result, or a list.
            # "No trailing comma" ends in `(?![^\n])`, not `$`: CodeQL reads a `$` here as unmatchable.
            r"(?:(?P<prong>=>)|^|[;{}]|:[ \t]*\(|\b(?:else|defer|errdefer)\b"
            r"|\b(?:if|while|for|switch)[ \t]*\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,60}\)){0,80}\)){0,160}\))"
            r"(?:[ \t]*\|[^|\n]{0,60}\|)?[ \t]*(?!_[ \t]*=)"
            r"(?:@field\((?:[^()\n]|\([^()\n]{0,60}\)){1,120}\)|@\"[^\"\n]{1,60}\"|[A-Za-z_]\w*)"
            r"(?:\.[A-Za-z_]\w*|\.@\"[^\"\n]{1,60}\"|\.[*?]|\[(?:[^\[\]\n]|\[[^\[\]\n]{0,60}\]){0,80}\]"
            r"|\((?:[^()\n]|\([^()\n]{0,60}\)){0,80}\)(?=[.\[]))*"
            r"(?:[ \t]*,[ \t]*[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\.\*|\[[^\]\n]{0,80}\])*){0,8}"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>|\+%|-%|\*%|\+\||-\||\*\|)?=(?![=>])(?(prong)|(?![^\n(]{0,300},[ \t]*(?![^\n])))",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code.
        # #7207: a statement's shape (`pub fn f() void {`, `const x = 1;`, `try f();`), not just the keyword:
        # `// for each item in the list` and `// try again later` are prose.
        "dead_code": re.compile(commented_keyword_statement("fn|const|var|pub|if|for|while|try|catch", block=False)),
        # 13. doc: Structured Documentation. Structured documentation (/// and //!).
        "doc": re.compile(r"///|//!"),
        # 14. test: Testing & Assertions. Native test framework blocks.
        # BUG FIX: `test\s+"[^"]*"` ended on `"`, inside the shared
        # trailing `\b` group. The char after a closing quote (space,
        # then `{`) is also non-word, so `\b` between two non-word
        # chars never fired -- the quoted-test-name form (`test "basic"
        # {`), Zig's dominant real-world test declaration shape, never
        # matched at all. Pulled out with no trailing `\b`
        # (self-delimiting on the closing quote).
        "test": re.compile(
            r'test\s+"[^"]*"|\b(?:test\s+[a-zA-Z_]\w*|std\.testing\.expect|std\.testing\.expectEqual)\b'
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Suspend/resume and thread primitives.
        # BUG FIX: `@atomicLoad`/`@atomicStore`/`@atomicRmw` are
        # `@`-prefixed builtins -- same leading-\b bug.
        "concurrency": re.compile(
            r"\b(?:std\.Thread|std\.Thread\.Mutex|std\.Thread\.RwLock|std\.atomic|suspend|resume|await)\b"
            r"|@atomicLoad|@atomicStore|@atomicRmw"
        ),
        # 16. ui_framework: UI / View Components. (Zig lacks native UI; targets common bindings like Mach/zgui).
        "ui_framework": re.compile(r"\b(mach\.|zgui\.|zopengl\.|capy\.|vaxis\.|raylib\.)\b"),
        # 17. closures: Closures / Anonymous Functions. (Zig lacks traditional anonymous closures).
        "closures": None,
        # 18. globals: Global / Shared State. Top-level file-scoped state.
        # BUG FIX (#2651): Anchored to true column-0 (no indentation) to prevent
        # function-local var/const declarations from being incorrectly counted as globals.
        "globals": re.compile(
            r"^(?![ \t])(?:pub[ \t]+)?(?:threadlocal[ \t]+)?(?:comptime[ \t]+)?(?:const|var)\s+[a-zA-Z_]\w*\s*(?::[^=]+)?=",
            re.M,
        ),
        # 19. decorators: Decorators / Annotations. (Zig uses @builtins instead).
        "decorators": None,
        # 20. generics: Generics / Type Parameters. Comptime parameters and 'anytype' duck typing.
        "generics": re.compile(r"\b(anytype|type)\b|\bcomptime\s+[a-zA-Z_]\w*\s*:\s*type\b"),
        # 21. comprehensions: Iterators / Comprehensions. (Not native to Zig).
        "comprehensions": None,
        # 22. scientific: Numerical / Compute Libraries. Math intrinsics and SIMD @Vector support.
        # BUG FIX: `@Vector`/`@sqrt`/`@sin`/`@cos`/`@splat`/`@reduce`
        # are `@`-prefixed builtins -- same leading-\b bug.
        "scientific": re.compile(r"\b(?:std\.math|f16|f32|f64|f80|f128)\b|@Vector|@sqrt|@sin|@cos|@splat|@reduce"),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Comptime metaprogramming and reflection.
        # BUG FIX: `@Type`/`@typeInfo`/`@compileLog`/`@hasDecl`/
        # `@hasField` are `@`-prefixed builtins -- same leading-\b bug.
        "reflection_metaprogramming": re.compile(
            r"\b(?:comptime[ \t]*\{|inline\s+for|inline\s+while)\b|@Type|@typeInfo|@compileLog|@hasDecl|@hasField"
        ),
        # 24. import: Dependency Inclusions. Module and C-header bridges.
        # BUG FIX: all 3 are `@`-prefixed builtins -- same leading-\b
        # bug. None ever matched.
        "import": re.compile(r"@import\b|@cImport\b|@cInclude\b"),
        # import-graph precision (zls recall 94.1%): `@import` is an expression, not
        # only a declaration -- `try @import("features/goto.zig").handler(...)`
        # inside a switch arm is how zls's Server.zig reaches most feature files.
        # The anchor at line start is kept, but what may precede `@import` on the
        # line is now any code without a quote or a comment opener (`//`, `/*`),
        # or a complete string literal (`.@"textDocument/hover" => try
        # @import(...)`). A quote that opens a string never closed before
        # `@import`, a comment, and a backslash (a `\\` multiline-string line
        # such as zls's test fixtures) still reject the line. Each step consumes one char or one whole literal:
        # linear, bounded.
        "_dependency_capture": re.compile(
            r"(?:^(?:[^\"\n/\\]|/(?![/*])|\"(?:[^\"\\\n]|\\.){0,1000}\"){0,400}?(?<![\w@])@import|(?:^[ \t]*(?:const[ \t]+(?:@\"[^\"]+\"|[a-zA-Z_]\w*)[ \t]*=[ \t]*)?@cImport[ \t\n]*\{[ \t\n]*)?@cInclude|[ \t]*@cInclude)[ \t\n]*\([ \t\n]*['\"]([^'\"]+)['\"]",
            re.M,
        ),
        # 25. ownership: Authorship indicators in comments.
        # #2882 contract: C2 `Copyright:` out; `//!` doc lines
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]", re.I),
        # 31. ssr_boundaries: View Horizon. Zap/httpz response handlers.
        "ssr_boundaries": re.compile(r"\b(zap\.Endpoint|zap\.Request|httpz\.Request|std\.http\.Server\.Request)\b"),
        # 32. events: Pub/Sub Network. OS-level event loops.
        "events": re.compile(r"\b(std\.posix\.epoll_wait|std\.posix\.kevent|xev\.Loop)\b"),
        # 33. dependency_injection: Inversion of Control.
        "dependency_injection": None,
        # 34. macros: Preprocessor Hooks. (Zig lacks macros).
        "macros": None,
        # 35. pointers: Memory Map. Explicit pointer tracking.
        # #12132: address-of (`&x`, `&.{}`; zig fmt spaces the binary `a & b`) and a pointer behind `?`, `!` or `[]`.
        # #11125: a `*` glued to its type (`*@This()`, `**T`, `?*?T`, a `|*x|` capture) and `[*]` / `[*:0]` / `[*c]`.
        "pointers": re.compile(
            r"(?<=[=\s,(?!\]*|])\*(?:const\s+|volatile\s+|allowzero[ \t]+)?(?=\*{0,3}[a-zA-Z_@?\[(])(?:[a-zA-Z_]\w*)?"
            r"|\[\*(?:c|:[\w.]{1,64})?\]|\.\*"
            r"|(?<![\w)\]}&?])&(?=[\w@.\[(])"
        ),
        # 36. memory_alloc: Manual Memory Management. Allocators bypassing the GC.
        "memory_alloc": re.compile(
            r"\b(std\.mem\.Allocator|allocator\.alloc|allocator\.free|allocator\.create|ArenaAllocator|c_allocator|page_allocator)\b"
        ),
        # 37. inline_asm: Bare Metal.
        "inline_asm": re.compile(r"\basm\b(?:\s+volatile)?\s*\([^)]+\)"),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics.
        "telemetry": re.compile(r"\b(?:std\.log\.(?:info|err|warn|debug)|std\.log\.scoped)\b"),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        "debug_prints": re.compile(r"\b(std\.debug\.print)\b"),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax. Explicit casting.
        # BUG FIX: all 5 are `@`-prefixed builtins -- same leading-\b
        # bug. None ever matched.
        "explicit_casts": re.compile(r"@ptrCast\b|@intCast\b|@alignCast\b|@bitCast\b|@as\b"),
        # 41. panics_and_aborts (Error Exits: unreachable/@panic) Aborting context.
        # BUG FIX: `@panic` is `@`-prefixed -- same leading-\b bug.
        # #2898: `return` removed -- an unconditional transfer is structural_boundaries'
        # (7538 crucible hits, none of them a panic/abort).
        "panics_and_aborts": re.compile(r"\bunreachable\b|@panic"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) (Forced waits/sleep).
        "thread_sleeps": re.compile(r"\b(std\.time\.sleep)\b"),
        # 43. bitwise_ops (Bitwise Operations)
        # #2898: binary `&`/`|` require the zig-fmt spacing (` a & b `) so the prefix
        # address-of `&x` and payload captures `|err|` no longer count.
        "bitwise_ops": re.compile(r"(?<= )&(?= )|(?<= )\|(?= )|<<|>>|\^|~"),
        # 44. sync_locks (Resource Management & Stability) Coordinated threading.
        "sync_locks": re.compile(r"\b(Mutex|RwLock|Semaphore|lock|unlock)\b"),
        # 45. immutability_locks (Immutability (const/readonly/final)) Immutability.
        "immutability_locks": None,  # #2772 C1: `const` is zig's ordinary binding declaration for locals, imports and containers alike; there is no added lock form. Stated absence.
        # 46. cleanup (Resource Cleanup / Teardown) Resource release.
        "cleanup": re.compile(
            r"\b(?<!fn )(deinit|free|destroy|allocator\.free)\b"
        ),  # #2888 C1: `pub fn deinit(` declares
        # 47. encapsulation Scope hiding (Lack of pub).
        # #2766: contract-level absence. Zig hiding is the UNMARKED default (there is
        # no private keyword and no per-name non-public marker); the old rule counted
        # every non-pub declaration including function locals (15430 crucible hits) --
        # code volume, not information-hiding effort.
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers)
        "listeners": None,
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(std\.testing\.expect|assume|expectError)\b"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Zig Specifics) ---
        # auth_middleware (#3004): the std posix/linux identity switches in call
        # form -- zig has no auth framework, but a call that drops or assumes an
        # identity gates privilege. Path-anchored so std's own `pub fn setuid`
        # definitions never count.
        "auth_middleware": re.compile(r"\bstd\.(?:posix|os\.linux)\.sete?[ug]id\("),
        "serialization_parsing": re.compile(r"\b(std\.json\.parseFrom(?:Slice|TokenSource)|std\.json\.stringify)\b"),
        "regex_execution": None,  # #12095: zig has no regex; `std.mem.indexOf` / `split` / `replace` take literal substrings. Stated absence.
        "time_date_logic": re.compile(r"\b(std\.time\.(?:nanoTimestamp|milliTimestamp|Timer|sleep))\b"),
        "ipc_rpc_bridges": re.compile(
            r"\b(std\.process\.Child|std\.net\.tcpConnectToHost|std\.Thread\.spawn|std\.posix|std\.os\.execve)\b"
        ),
        # system_config_mutation (#3084): contract-level absence. systems
        # language with no dedicated config-mutation primitive -- config writes
        # are ordinary file I/O (io's).
        "system_config_mutation": None,
    },
}
