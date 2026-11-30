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
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

from .._shared_patterns import CALLS_OUT_GO, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Go 1.22+ (Generics, Slog, Workspace paradigms)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    "extensions": [".go"],
    # #9429: a `//go:` directive is a column-0 line comment, blanked before the code-stream rules run, so `macros`
    # also counts it on the raw text. The scan skips block comments, strings, rune literals and raw strings (the
    # code stream already counts a column-0 `//go:` inside a raw string) and any `//` that is not at column 0.
    "raw_directive_rules": {
        "macros": re.compile(
            r"(?s:/\*.*?(?:\*/|\Z))|`[^`]*`|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
            r"|(?P<hit>^//go:[a-z]\w*)|//[^\n]*",
            re.M,
        ),
    },
    "exact_matches": [],
    "discriminators": [
        ".go",
        "go.mod",
        "go.sum",
        "go.work",
        "Gopkg.toml",
        "Gopkg.lock",
        "glide.yaml",
        "vendor/modules.txt",
    ],
    "shebangs": ["go", "gorun", "yaegi"],
    "lexical_family": "standard_block",
    # #3798: an import path resolves through go.mod (core/go_modules.py), never the name search.
    "imports_follow_go_modules": True,
    # #6572: a multi-line backtick raw string (a test's embedded program, a template) is data, never
    # code: its `import ( "fmt" )` lines are not imports. The pattern walks the "..." / '.' / one-line
    # literals too, so a backtick inside one never shifts the pairing; only a literal spanning lines is
    # blanked, which keeps a one-line ``import `fmt` ``.
    "import_capture_blank": (r"`[^`]{0,50000}`" + r'|"(?:[^"\\\n]|\\.){0,1000}"' + r"|'(?:[^'\\\n]|\\.){0,8}'"),
    "import_capture_multiline_only": True,
    # #8161 (X3): receiver types for the call resolver's `typed` step: parameters, locals, constructions and
    # struct/class fields name `x`'s class in `x.m()` (core/receiver_types.py).
    "calls_out_receiver_types": True,
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_GO,  # #3645: `(*T)(x)` conversions too
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "func",
                "var",
                "const",
                "type",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Includes select/case and range-based loops. EXCLUDES panic (bailout_hits).
        "branch": re.compile(r"\b(if|else|switch|case|default|for|select)\b"),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks for functions and methods. Bounded generics [^\]]* and params [^)]*.
        # #1209: parameter-list span wrapped in its own capture group (was
        # only reachable via group(0), the whole match including the
        # "func"/receiver/name prefix) so detector.py's counter isolates
        # just "(...)" -- the whole-match fallback overcounted every
        # zero/one-arg signature by +1 the same way Python's did (#1199).
        # Name group added too, purely so existing extraction tests (which
        # check the captured name) keep passing.
        "args": re.compile(
            r"func[ \t\n]+(?:\([^)]*\)[ \t\n]+)?(["
            + ID_CONTINUE
            + r"]*)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t\n]*(\((?:[^()]|\([^()]*\))*\))",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: const/var (freeze_hits) and Capitalization (encapsulation).
        "structural_boundaries": re.compile(
            r"\b(package|import|return|break|continue|fallthrough|type|go|defer|chan|map|interface|struct|goto|range)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks.
        # Bypasses the 'func' keyword, skips optional method receivers (e.g. (s *Server)),
        # and strictly captures the actual identifier name. Ignores anonymous functions.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL RECEIVER SHIELD ]
            # Go developers occasionally format complex struct receivers across multiple lines.
            # FIX: Replaced horizontal spaces `[ \t]+` with `[ \t\n]+` around the `func`
            # keyword, receiver block, and function name to safely leap across vertical gaps.
            # GENERIC FUNCTION FIX (epic #813/#817): a top-level generic function's own
            # type-parameter list (`func Foo[T constraints.Ordered](a, b T) T {`, Go 1.18+,
            # mainstream since 2022) went straight from the captured name to `[ \t\n]*\(` with
            # no allowance for a `[...]` list in between, so the whole function was invisible
            # to the engine. (Generic *methods* with a receiver already matched by accident --
            # the receiver's own `[^)]+` char class doesn't care about brackets -- and
            # class_start/args already had this exact step-over; func_start was the outlier.)
            # Added the same bounded, already-proven-safe `(?:[ \t\n]*\[[^\]]*\])?` step-over.
            # =====================================================================
            r"^[ \t]*func(?:[ \t\n]+\([^)]+\))?[ \t\n]+(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"_$]*)(?:[ \t\n]*\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t\n]*\(",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # =====================================================================
        # [ THE VERTICAL GENERICS SHIELD (GO) ]
        # Go 1.18+ introduces generic type parameters `[T any]` which can be
        # vertically formatted before the `struct` or `interface` keyword.
        # FIX: Injected a capture group `([a-zA-Z_]\w*)` for exact entity name
        # extraction. Upgraded the `\s+` to explicitly bounded `[ \t\n]+` and
        # decoupled the generic stepper `(?:[ \t\n]*\[[^\]]*\])?` to safely
        # leap across vertical boundaries.
        # =====================================================================
        "class_start": re.compile(
            r"^[ \t]*type[ \t\n]+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:[ \t\n]*\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t\n]+(?:struct|interface)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # BUG FIX: `recover\(\)` ends on `)` (non-word), so the shared
        # trailing \b could never fire -- the classic
        # `defer func() { recover() }()` idiom never matched.
        # C2: errors.New constructs. C3: sync.* is concurrency's. C1: context.Context is a type.
        "safety": re.compile(r"err\s*!=\s*nil|\b(?:errors\.(?:Is|As|Join))\b|\brecover\(\)"),
        # 7. safety_neg: safety_bypasses (Unsafe Constructs: the blank-identifier error discard and dot imports)
        # Explicitly ignoring errors via blank identifier.
        # BUG FIX (#2542): the import alternation made the dot OPTIONAL
        # (`import\s+(?:\.[ \t]+)?"`), so EVERY plain quoted import
        # (`import "fmt"`) counted as a safety bypass, not just the
        # namespace-polluting dot-import form (`import . "fmt"`). The dot
        # is now mandatory. Note this alternation only ever matched the
        # single-line form either way: grouped imports (`import (\n...\n)`)
        # have a `(` between `import` and the quoted path, which the
        # pattern never crossed before and still doesn't.
        "safety_bypasses": re.compile(
            r"(?<!["
            + ID_CONTINUE
            + r"])_\s*,\s*err[ \t]*=|(?<!["
            + ID_CONTINUE
            + r"])_[ \t]*=\s*["
            + ID_CONTINUE
            + r']+|\bimport\s+\.[ \t]+"'
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process-killing commands and direct syscalls. EXCLUDES TODO (debt) and fmt.Print (print_hits).
        # #2878 contract C1: `panic(` is go's abort (rust's panic!, zig's @panic), exec.Command
        # runs a program (C1b); both were invisible.
        "high_risk_execution": re.compile(
            r"\b(?:os\.Exit|syscall\.(?:Kill|RawSyscall|Exec)|log\.(?:Fatal|Panic)(?:f|ln)?|exec\.Command)\b|\bpanic\s*\("
        ),
        # 9. io (I/O & Network Boundaries)
        # #8868: the filesystem calls the io contract names (os.OpenFile, WriteFile, ReadDir, the
        # mkdir / remove / rename / stat family, ioutil, filepath.Walk) were missed: `os.Open` had no
        # boundary-safe form for `os.OpenFile`.
        # #8863: an operation, not a mention: `io.Reader` / `*bufio.Writer` as a type and the `net/http` / `database/sql` import
        # path (a string) moved no data (go io 0.60 precision on the pinned crucible); a call or constructor still counts.
        "io": re.compile(
            r"\b(os\.(?:Open(?:File)?|Create|ReadFile|WriteFile|ReadDir|Mkdir(?:All)?|Remove(?:All)?|Rename|Stat|Lstat)"
            r"|ioutil\.|filepath\.Walk(?:Dir)?"
            r"|io\.(?:Copy|ReadAll|ReadFull|WriteString)\b|bufio\.New\w{0,20}|grpc\.|sqlx\.|pgx\."
            # #8868: network calls the contract names (a connection or request leaves the runtime)
            r"|http\.(?:Get|Post|PostForm|Head|ListenAndServe(?:TLS)?)|net\.(?:Listen|Dial)(?:Timeout|TCP|UDP)?)\b"
        ),
        # 10. api (Public Surface Area)
        # Implicit Public Reality: Capitalized top-level identifiers in Go are public.
        # BUG FIX: `^[ \t]*` allowed arbitrary leading whitespace, so
        # the original (no-prefix) form matched ANY indented line
        # starting with a capitalized word -- including a bare call to
        # an exported function inside a function body
        # (`    DoSomething()`), which is not a declaration at all.
        # Column-0-only anchoring alone overcorrects: Go's grouped
        # `var (...)`/`const (...)` blocks legitimately indent their
        # member declarations (e.g. `const (\n\tBurstReplicas = 500\n)`
        # in real k8s source), and those ARE top-level/exported. So:
        # explicit `func`/`type`/`var`/`const` keyword forms stay
        # anchored to column 0 (gofmt never indents these), while the
        # no-prefix fallback (for grouped members) keeps indentation
        # tolerance but requires it (a bare col-0 identifier isn't
        # valid Go outside a group) and excludes anything immediately
        # followed by `(` -- a grouped member is `Name = value` or
        # `Name Type`, never `Name(`, which is what a real function
        # CALL statement looks like. The trailing `\b` before the
        # lookahead is required: without it, greedy `\w+` can
        # backtrack one character short of the real identifier end
        # purely to dodge the `(?!\()` check (matching `DoSomethin`
        # instead of `DoSomething` to sidestep the `(` in
        # `DoSomething(`) -- `\b` forces the lookahead to apply at the
        # true word boundary, where backtracking can't produce a
        # second valid stopping point.
        # BUG FIX #2730 (api contract): the indented alternative only
        # excluded a following `(`, so any line STARTING with an exported
        # identifier counted -- a struct-literal field key (`Protocol:
        # protocol,`), a method call on an exported package var
        # (`DefaultServeMux.register(...)`). Those are references to an
        # exported name, not declarations of one; 176 of the crucible
        # corpus's 614 matches were exactly that. The alternative now
        # requires what a grouped `var (...)`/`const (...)` member or a
        # struct field actually looks like -- `Name = value`, `Name Type`, or
        # a bare embedded type on its own line -- which keeps every real
        # top-level declaration the #2651 fix was written to preserve
        # (`\tBurstReplicas = 500`) and drops the references. The optional
        # `, Name` run needs a literal comma per step, so it cannot backtrack
        # ambiguously.
        "api": re.compile(
            # #4108 probe: an unexported func whose signature takes an HTTP request/response is a registered handler.
            r"^func\s+(?:\([^)]*\)[ \t]+)?\w+[ \t]*\([^)\n]*(?<![\w.])(?:http\.ResponseWriter|gin\.Context|echo\.Context)(?!\w)"
            r"|^func\s+(?:\([^)]*\)[ \t]+)?[A-Z]["
            + ID_CONTINUE
            + r"]+|^(?:type|var|const)\s+[A-Z]["
            + ID_CONTINUE
            + r"]+|"
            r"^[ \t]+[A-Z]["
            + ID_CONTINUE
            + r"]*(?:[ \t]*,[ \t]*[A-Z]["
            + ID_CONTINUE
            + r"]*)*(?:[ \t]*=[^=]|[ \t]+["
            + ID_CONTINUE
            + r"\[\*\.]|[ \t]*$)",
            re.M,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. Reassignment and channel sends.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `x := v` is a declaration; `_ = v` discards (the blank identifier is not
            # state); `s = append(s, x)` is one write, counted at its `=`; a channel SEND
            # writes the channel (`ch <- v`), a receive (`<-ch`) reads it.
            r"(?:^(?![ \t]*_[ \t]*=)|[;{}(),])[ \t]*\**["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>|&\^)?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)"
            r"|[" + ID_CONTINUE + r")\]][ \t]*<-[ \t]*\S"
            r"|\batomic\.(?:Add|Store|Swap|CompareAndSwap)[" + ID_CONTINUE + r"]*\(|\bdelete\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(
            commented_keyword_statement("func|type|var|const|import|if|for|switch|select|return", block=False)
        ),
        # 13. doc (Structured Documentation)
        # GoDoc standard: comments immediately preceding a declaration.
        # #8863: gofmt puts a declaration's doc comment at column 0 (an unexported `// handlePanic ensures ...` too, so no
        # capital-letter test), and `//go:build` / `//nolint` (no space) are directives, not documentation. The regex alone
        # would skip an indented statement note, but the comment stream the engine matches carries each comment without its
        # indentation, so an indented `// note` and a file-header `//` line count as doc too (keyword-rosetta ledger
        # go-doc-counts-every-line-comment, #9345).
        "doc": re.compile(r"^//[ \t]+\S", re.M),
        # 14. test (Testing & Assertions)
        "test": re.compile(
            r"\b(?:Test|Benchmark|Fuzz)["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"])|t\.Run\b|\b(?:assert|require|mock)\.["
            + ID_CONTINUE
            + r"]+\("
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # BUG FIX: `select[ \t]*\{` ends on `{` (non-word), so the
        # shared trailing \b only fired when a word char immediately
        # followed the brace -- never true in real Go, where a `select`
        # block's body always starts on the next line (or at least
        # with whitespace) after the opening brace. This core
        # concurrency primitive never matched at all, spaced or not.
        "concurrency": re.compile(
            r"\b(?:go\s+func|go\s+["
            + ID_CONTINUE
            + r"]+|chan\s+|context\.(?:WithTimeout|WithCancel)|errgroup\.Group)\b"
            r"|select[ \t]*\{"
        ),
        # 16. ui_framework (UI / View Components)
        # Go is primarily backend; targets templates and web handlers.
        "ui_framework": re.compile(
            r"\b(html/template|text/template|http\.HandleFunc|ServeHTTP|gin\.|echo\.|fiber\.)\b"
        ),
        # 17. closures (Closures / Anonymous Functions)
        # BUG FIX (ReDoS): confirmed genuine O(n^2) scaling (0.32s/
        # 1.27s/5.12s/20.6s for n=2k/4k/8k/16k, ~4x per doubling; 68.6s
        # observed at n=30k) against an adversarial payload with two
        # large whitespace runs (`func` + huge ws + `(recv)` + huge ws
        # + unclosed name) that ultimately fails to complete a match --
        # the three unbounded `\s*` occurrences plus the two unbounded
        # `[^)]*`/`[^\]]*` classes force exhaustive backtracking across
        # every combination of how much each could consume. Bounded
        # every quantifier, and replaced the two narrowly-specific
        # optional groups (generics brackets, multi-return parens) with
        # one bounded `[^{]{0,80}` gap -- this also fixes a real,
        # separate gap: a bare (non-parenthesized) single return type
        # (`func(x int) int {`) never matched either shape.
        # #8868: `func (s *S) Name() {` is a method DECLARATION (an identifier follows the receiver list), not a closure;
        # a literal has the parameter list straight after `func`, then at most a result type, then the body.
        "closures": re.compile(
            r"\bfunc[ \t]{0,4}\([^)]{0,300}\)[ \t]{0,4}(?:\([^)]{0,200}\)|[\w.*\[\]]{1,60})?[ \t]{0,4}\{"
        ),
        # 18. globals (Global / Shared State)
        # BUG FIX (#2660): Anchored to true column-0 (no indentation) to prevent
        # function-local var declarations from being incorrectly counted as globals.
        "globals": re.compile(
            # #2858 contract corollary 1: a package-level `var`/`const` (column 0,
            # the #2651 anchor) is a program-lifetime binding with or without an
            # initializer (`var mu sync.Mutex`).
            # #2859: a `var (` / `const (` group's members are indented, so the
            # column-0 anchor cannot see them. The middle arm over-matches every
            # indented declaration-shaped identifier line; the `go_declaration_group`
            # scope filter (detector.py) keeps only those directly inside a column-0
            # var/const group, dropping struct-literal fields and function-body
            # statements. A scope filter can only REMOVE matches, so the column-0 and
            # os.* arms are never touched. `\b(?![\w.(])` pins the identifier to its
            # full extent and rejects a call/selector (`os.Getenv(`, `t.Run(`) so the
            # over-match cannot shadow the mid-line os.* handle on the same line.
            r"^(?![ \t])(?:var|const)[ \t]+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"])|^[ \t]+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"])(?!["
            + ID_CONTINUE
            + r".(])|\bos\.(?:Getenv|Environ|LookupEnv|Setenv|Unsetenv|Args|Getwd)\b",
            re.M,
        ),
        # #2859: see the globals comment above -- a paren/brace walk classifies
        # which indented identifier lines are direct members of a top-level
        # `var (` / `const (` declaration group.
        "_scope_filters": {
            "globals": "go_declaration_group",
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            "encapsulation": "go_package_main",  # #5897: lowercase in `package main` is not a visibility choice
        },
        # #3072: every state_mutation arm requires one of `=`/`++`/`--`/`<-`/
        # `atomic.`/`delete(` on the match's own line; sweep only those lines.
        # See c.py's entry for the safety contract.
        "_line_gates": ("state_mutation",),
        # 19. decorators (Decorators / Annotations)
        # Go lacks @decorators; uses Struct Tags and Build Tags.
        # The `//go:` pragma line above a func is outside the unit text: detector._go_leading_pragmas adds it (#9343).
        "decorators": re.compile(r'`[^`]*?(?:json|xml|yaml|gorm|db|bson):"[^"]*"[^`]*?`|//go:build|//\s*\+build'),
        # 20. generics (Generics / Type Parameters)
        # BUG FIX: `~[a-zA-Z_]\w*` (the Go 1.18+ approximation-element
        # constraint, e.g. `~int`) starts with `~` (non-word), so the
        # shared leading \b could only fire when a word char
        # immediately preceded the `~` -- never true for how this
        # constraint is actually written (always preceded by a space
        # or `|` inside the type-parameter brackets). Never matched.
        "generics": re.compile(
            r"\[(?:[^\[\]]|\[[^\[\]]*\])*(?:\b(?:any|comparable)\b|~["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"]))(?:[^\[\]]|\[[^\[\]]*\])*\]|\bany\b"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        # Functional iteration helpers from the slices/maps packages.
        "comprehensions": re.compile(r"\b(slices\.(?:Delete|Filter|Sort|Compact)|maps\.(?:Keys|Values))\b"),
        # 22. scientific (Numerical / Compute Libraries)
        "scientific": re.compile(r"(?<![\w/.])(math\.|cmplx\.|rand\.|gonum\.)\b"),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Reflection, CGO, and Unsafe triggers.
        "reflection_metaprogramming": re.compile(r'import\s+"C"|\b(reflect\.|unsafe\.|cgo|go:linkname)\b'),
        # 24. import (Dependency Inclusions)
        # #2875 contract C1: the aliased single-line form (`import _ "embed"`,
        # `import f "fmt"`) binds a unit like the bare one; the group counts 1 (C2).
        "import": re.compile(
            r"^[ \t]*import[ \t]*(?:\(|(?:[" + ID_START + r".][" + ID_CONTINUE + r']*[ \t]+)?"[^"\n]+")', re.M
        ),
        # ---> THE FIX: Strictly bounded to valid Go import path characters <---
        # Prevents raw HTTP string literals in test files from being hallucinated as packages.
        #
        # #3554-followup (import-graph precision): the `import` keyword used to be
        # OPTIONAL, so every line that merely STARTED with a quoted string was an
        # import -- a test table's `"--help",`, `return "x"`'s neighbours, a struct
        # literal's keys. cobra's completions_test.go "imported" `--help`, `apple`
        # and `1`, one of which resolved to .github/workflows/test.yml. An import
        # spec is now one of:
        #   - `import [alias] "path"` on its own line,
        #   - `import ( [alias] "path" )` on one line,
        #   - a spec line of an `import ( ... )` block: nothing after the path but
        #     a comment, and every following line up to the block's own `)` line
        #     another spec, a blank or a comment line (a composite literal's
        #     elements carry commas, so they never qualify).
        # The lookahead is bounded ({0,1000} lines, each line class linear).
        "_dependency_capture": re.compile(
            r"^[ \t]*import[ \t]+(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`]([\w.\-/~+]{1,256})["`][ \t]*(?://[^\n]{0,500})?$'
            # #6572: a grouped block may hold `;`-separated specs on one line (`("a"; "b")`): a spec ends at `)`,
            # a `;` or the line end, and a spec after a `;` is read by the lookbehind alternatives.
            r"|^[ \t]*import[ \t]*\([ \t]*(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`]([\w.\-/~+]{1,256})["`](?=[ \t]*[;)])'
            r"|(?<=;)[ \t]*(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`]([\w.\-/~+]{1,256})["`](?=[ \t]*(?:[;)]|(?://[^\n]{0,500})?$))'
            r"|^[ \t]*(?:import[ \t]*\([ \t]*)?(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`]([\w.\-/~+]{1,256})["`][ \t]*(?:;[ \t]*)?(?://[^\n]{0,500})?$'
            r"(?=(?:\n[ \t]*(?:(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`][^"`\n]{1,256}["`][ \t]*(?:;[ \t]*(?:(?:["'
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`][^"`\n]{1,256}["`][ \t]*){0,20})?(?:;[ \t]*)?)?(?://[^\n]{0,500})?){0,1000}\n[ \t]*\))'
            r"|^[ \t]*(?:import[ \t]*\([ \t]*)?(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`]([\w.\-/~+]{1,256})["`](?=[ \t]*;)',
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 colon-optional `Owner` matched `owner as the given ReplicaSet`; a composite-literal `Owner: x,` is a field, not a tag
        "ownership": re.compile(
            r"@author:?[ \t]+(\S[^\n]*?)[ \t]*(?:\*/|-->)?[ \t]*$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)[ \t]*(?:\*/|-->)?[ \t]*$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])[ \t]*(?:\*/|-->)?[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        # #8862: a tag is `[spec` / `[audit` as a whole word; `[SPECIAL_X]`, `[spec, ret]` and `[Spec=%v]` are code or
        # log text the second (code-stream) pass also reads, not a traceability tag.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d{1,10}|(?:spec|audit)(?!\w)(?![ \t]*[,=]))[^\]]{0,300}\]", re.I
        ),
        # 31. ssr_boundaries (Server-Side Rendering)
        "ssr_boundaries": re.compile(r"\b(html/template|ExecuteTemplate|http\.ResponseWriter|Render|gin\.Context)\b"),
        # 32. events (Event Emitters / Pub-Sub)
        "events": re.compile(r"\b(EventBus|Publish|Subscribe|kafka\.|rabbitmq\.|Emit|OnEvent)\b"),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            r"\b(wire\.Build|wire\.NewSet|fx\.New|fx\.Provide|fx\.Invoke|dig\.Provide|do\.Provide)\b"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        # Go lacks a preprocessor; //go: directives act as compile-time hooks.
        "macros": re.compile(r"^//go:[a-z]\w*", re.M),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Explicit pointer addressing and dereferencing.
        "pointers": re.compile(
            r"\b(?:uintptr|unsafe\.Pointer)\b|&["
            + ID_CONTINUE
            + r"]+|\*(?:["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|int\d*|uint\d*|float\d*|byte|rune|string|bool)\b"
        ),
        # 36. memory_alloc (Manual Memory Management)
        "memory_alloc": re.compile(r"\b(make|new)\s*\(|sync\.Pool\b"),
        # 37. inline_asm
        "inline_asm": None,  # Go handles ASM in separate .s files.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(slog|logrus|zap|zerolog|log)\.(?:Info|Warn|Error|Debug|Trace)(?:f|ln)?\b|\btrace\.Span\b"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(r"\b(fmt\.Print|fmt\.Println|fmt\.Printf|println|print)\b"),
        # # 40. explicit_casts (Explicit Type Casting)
        # Type assertions and conversions.
        "explicit_casts": re.compile(
            r"\.\(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\)|\b(?:int|int8|int16|int32|int64|uint|uint8|uint16|uint32|uint64|float32|float64|byte|rune|uintptr|string)\s*\("
        ),
        # 41. panics_and_aborts (Error Exits: panic/os.Exit/log.Fatal)
        "panics_and_aborts": re.compile(r"\b(panic|os\.Exit|log\.Fatal)\b"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #8868: the timer constructors are timed waits too (thread_sleeps: "a sleep, a timed wait, a timeout-driven deferral")
        "thread_sleeps": re.compile(
            r"\b(time\.Sleep|time\.After|time\.AfterFunc|time\.Tick|time\.NewTimer|time\.NewTicker|runtime\.Gosched)\b"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8863: `&` / `|` (and `&=` / `|=`) in operator position: an operand on both sides, spaced (`a & b`) or tight (`a&b`).
        # A unary `&x` / `return &T{}` has no operand before it, and `&&` / `||` are short_circuit's.
        "bitwise_ops": re.compile(
            r"<<|>>|\^|&\^"
            r"|(?<=[\w)\]])[ \t]+[&|](?![&|^])=?[ \t]+(?=[\w(])"
            r"|(?<=[\w)\]])[&|](?![&|^=])(?=[\w(])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(r"\b(Mutex|RWMutex|Lock|Unlock|RLock|RUnlock|atomic\.|sync\.Map|sync\.Pool)\b"),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\bconst\b"),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"\b(defer|Close|Stop|Cleanup)\b\s*\("
        ),  # #2888 C5: Unlock/RUnlock are sync_locks\' tokens (the release half of coordination)
        # 47. encapsulation (Access Modifiers / Encapsulation)
        # Unexported identifiers (lowercase) in Go are private/internal.
        # BUG FIX (two layered issues):
        # 1. `^[ \t]*` allowed arbitrary leading whitespace, so this
        #    matched ANY indented line starting with a lowercase word
        #    -- effectively every statement in Go (`if`, `for`,
        #    `return`, a bare function call, ...), since almost all
        #    keywords and local identifiers are lowercase. gofmt never
        #    indents real package-level declarations (always column
        #    0), so anchored to `^` with no whitespace tolerance,
        #    matching the same fix applied to `api` above.
        # 2. Even after that fix, the `func` prefix in alt 1 was
        #    OPTIONAL, so on a line like `func Foo() {` the engine
        #    could skip matching "func" as the prefix and instead
        #    fall through to matching the literal word "func" itself
        #    via the bare `[a-z]\w+` fallback (since "func" is itself
        #    lowercase) -- misclassifying an exported, PUBLIC function
        #    as private. `type`/`var`/`const` don't have this problem
        #    in alt 2 since consuming the keyword is mandatory there.
        #    Made the `func` prefix mandatory in alt 1 too (Go has no
        #    top-level declaration form other than these 4 keywords,
        #    so there's no real case an optional prefix was needed for).
        # 3. Column-0-only anchoring alone overcorrects: Go's grouped
        #    `var (...)`/`const (...)` blocks legitimately indent their
        #    member declarations, and an unexported member of one of
        #    those groups IS still a private top-level identifier. The
        #    no-prefix fallback keeps indentation tolerance for this
        #    case, but requires it (bare col-0 identifiers aren't valid
        #    Go outside a group) and explicitly excludes Go's
        #    lowercase reserved keywords (which is what let `if`/`for`/
        #    `return`/etc. through in the first place) and anything
        #    immediately followed by `(` (a real function CALL
        #    statement, not a `Name = value`/`Name Type` group member).
        #    The trailing `\b` before the lookahead is required for
        #    the same reason as in `api` above: without it, greedy
        #    `\w+` can backtrack one character short of the real
        #    identifier end purely to dodge the `(?!\()` check.
        # #2766: lowercase names ARE go's per-name non-public marker, but only at
        # package scope -- the old indented arm matched every function-local
        # identifier (4521 crucible hits of `gp :=`-shaped locals). Top-level
        # declaration forms only.
        "encapsulation": re.compile(
            r"^func\s+(?:\([^)]*\)[ \t]+)?[a-z]["
            + ID_CONTINUE
            + r"]+|^(?:type|var|const)\s+[a-z]["
            + ID_CONTINUE
            + r"]+",
            re.M,
        ),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"<-chan\b|\.On\(|\.Subscribe\("),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\bt\.Skip(?:f|Now)?\(|mock\.|gomock\."),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Go Specifics) ---
        # auth_middleware (#3004): bcrypt's credential verification, JWT parsing
        # (which validates the signature), and the BasicAuth middleware
        # constructors (net/http, gin, chi share the method name).
        "auth_middleware": re.compile(
            r"\b(?:bcrypt\.CompareHashAndPassword|jwt\.Parse(?:WithClaims)?)\("
            r"|\.BasicAuth\("
        ),
        "serialization_parsing": re.compile(
            r"\b(json\.Unmarshal|json\.Marshal|xml\.Unmarshal|xml\.Marshal|gob\.NewEncoder)\b"
        ),
        "regex_execution": re.compile(r"\b(?:regexp\.Compile|regexp\.MustCompile)\b|\.MatchString\b"),
        # BUG FIX: `time\.Now\(\)` ends on `)` (non-word), so the
        # shared trailing \b could never fire (whatever follows a
        # function call -- `;`, a newline, another `.method()`, or end
        # of string -- is never a word character). Go's single most
        # common time-related call never matched in any real usage.
        # #8868: the contract names a now/time/date constructor, duration arithmetic, a
        # formatting or timezone call: add time.Date / Unix / Until / ParseDuration / LoadLocation.
        # #8868: time.Sleep is a timed wait (thread_sleeps), not a clock or calendar value
        # #8863: `time.Duration(n)` is duration arithmetic; `d time.Duration` (a field or parameter type) is a mention.
        "time_date_logic": re.compile(
            r"\b(?:time\.Parse|time\.ParseDuration|time\.Since|time\.Until"
            r"|time\.Date|time\.Unix|time\.UnixMilli|time\.LoadLocation)\b|time\.Now\(\)|time\.Duration\("
        ),
        "ipc_rpc_bridges": re.compile(r"\b(net/rpc|grpc\.Dial|grpc\.NewServer|exec\.Command|syscall)\b"),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation primitive -- config writes are ordinary file I/O or
        # exec of external tools (io's / high_risk_execution's).
        "system_config_mutation": None,
    },
}
