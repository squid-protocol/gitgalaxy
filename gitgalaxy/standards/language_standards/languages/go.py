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
from .._tree_and_bytes import ARGS, SETID_BITS, SETID_OCTAL

# an assignment target: `x`, `*p`, `a.b`, `m[k]`, `a.b[i].c` (a blank `_` is an identifier too; callers exclude it)
_LVALUE = (
    r"\**[" + ID_START + r"][" + ID_CONTINUE + r"]*(?:\.[" + ID_START + r"][" + ID_CONTINUE + r"]*|\[[^\]\n]{0,80}\])*"
)

# #11125: a write target holding a call, a cast or a type assertion (`getg().m.x`, `*(*T)(p)`, `v.(*T).f`): at least one
# parenthesised group, nested at most three deep, then more field / index / call tails.
_GROUP = r"\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,80}\)){0,80}\)){0,120}\)"
_FIELD_OR_INDEX = r"(?:\.[" + ID_START + r"][" + ID_CONTINUE + r"]*|\[[^\]\n]{0,80}\])"
_CALL_TARGET = (
    # the lookahead changes no match: it makes `=`, not `(`, the literal the line gate derives
    r"(?=[^=\n]{0,300}=)"
    r"\**(?:["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]*"
    + _FIELD_OR_INDEX
    + r"*\.?)?"
    + _GROUP
    + r"(?:"
    + _FIELD_OR_INDEX
    + r"|\.?"
    + _GROUP
    + r")*"
)

# #12190: `golangci-lint` / `staticcheck` suppressions and the directives that turn a compiler check off are comments,
# counted from the raw text; the other arms consume strings and comments.
_GO_RAW_BYPASSES = (
    r"(?P<hit>//[ \t]?(?:nolint\b|lint:(?:file-)?ignore\b)|//go:(?:nocheckptr|linkname|nosplit)\b)[^\n]*"
    r"|/\*(?s:.*?)(?:\*/|\Z)|`[^`]*`|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|//[^\n]*"
)
# #12190: a type assertion (`.(T)`, never the type switch's `.(type)`) and the operand before it.
_GO_ASSERTION = r"\.\((?!type\))(?:[^()\n]|\([^()\n]{0,60}\)){1,80}\)"
_GO_OPERAND = r"(?:[\w.*&]|\((?:[^()\n]|\([^()\n]{0,40}\)){0,80}\)|\[[^\[\]\n]{0,80}\]){1,80}?"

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
        "safety_bypasses": re.compile(_GO_RAW_BYPASSES),
        "macros": re.compile(
            r"(?s:/\*.*?(?:\*/|\Z))|`[^`]*`|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
            r"|(?P<hit>^//go:[a-z]\w*)|//[^\n]*",
            re.M,
        ),
        # #9917: the directive lines Go reads from comments are `//go:x` (any column: `//go:embed` in a `var (` group), the
        # legacy `// +build` constraint, cgo's `//export Name` and the compiler's `//line file:N`; the last three are
        # column-0 lines (a constraint, an export or a line directive indented is prose).
        "decorators": re.compile(
            r"(?s:/\*.*?(?:\*/|\Z))|`[^`]*`|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
            r"|(?P<hit>^[ \t]*//go:[a-z]\w*|^//[ \t]*\+build\b|^//export[ \t]+[A-Za-z_]\w*|^//line[ \t]+\S+:\d+)|//[^\n]*",
            re.M,
        ),
    },
    # #9806: a `//go:` directive line (noinline, nosplit, generate, embed, norace) is Go's attribute syntax: `decorators`
    # reads it on the raw text, one per directive line (indented too: `//go:embed` inside a `var (` group). A trailing
    # `//go:x`, a spaced `// go:x`, a block comment and a string are skipped.
    # #9807 / #9808 / #9809: godoc's doc comment is the comment BLOCK directly above a top-level declaration (`func`,
    # `type`, `var`, `const`, `package`; no blank line between), `//` lines or one `/* */`: one hit per block, read from
    # the raw text so a `//` line inside a raw string is not one. The engine's `doc` rule (`// text` per line) still
    # answers the rule-level tests; the file and function counts come from this scan (detector `_doc_block_end_lines`).
    "doc_block_scan": re.compile(
        r"(?P<hit>^//[^\n]*(?:\n//[^\n]*)*|^/\*(?:(?!\*/).)*?\*/[ \t]*)(?=\n(?:func|type|var|const|package)\b)"
        r"|(?s:/\*.*?(?:\*/|\Z))|`[^`]*`|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|//[^\n]*",
        re.M | re.S,
    ),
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
    "scarcity_bounds_dialect": "go",
    "temporal_verbs_dialect": "go",
    # #3798: an import path resolves through go.mod (core/go_modules.py), never the name search.
    "imports_follow_go_modules": True,
    # #6572: a multi-line backtick raw string (a test's embedded program, a template) is data, never
    # code: its `import ( "fmt" )` lines are not imports. The pattern walks the "..." / '.' / one-line
    # literals too, so a backtick inside one never shifts the pairing; only a literal spanning lines is
    # blanked, which keeps a one-line ``import `fmt` ``.
    "import_capture_blank": (
        r"`[^`]{0,50000}`" + r'|"(?:[^"\\\n]|\\.){0,1000}"' + r"|'(?:[^'\\\n]|\\.){0,8}'" + r'|(?P<open>\\")'
    ),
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
        # Includes select/case and range-based loops. EXCLUDES panic (Error Exits).
        # #12183: a `for` with no condition (`for {`, `for ; ; {`, `for i := 0; ; i++ {`) is not a site.
        "branch": re.compile(r"\b(if|else|switch|case|default|for(?![ \t]*(?:\{|[^;{\n]{0,200};[ \t]*;))|select)\b"),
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
        # Structural boundaries. EXCLUDES: const/var (Immutability) and Capitalization (encapsulation).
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
        # #11123: an error check is `!=` nil on either side of a name ending err / error, or `== nil` there when a condition
        # goes on (`{`, `&&`, `||`, `case ...:`); a bare `err == nil` is pinned as no site by test_go_strict. Comma-ok is two names
        # taking ONE index, type assertion or channel receive, which must end the statement (`a, b = x[0], y` is not one).
        "safety": re.compile(
            r"(?:err|Err|error|Error)\d{0,4}[ \t\n]{0,20}!=[ \t\n]{0,20}nil\b"
            r"|\bnil[ \t]{0,20}!=[ \t]{0,20}(?:\w{1,60}\.){0,5}\w{0,60}(?:err|Err|error|Error)\d{0,4}(?![\w.(\[])"
            r"|(?:err|Err|error|Error)\d{0,4}[ \t\n]{0,20}==[ \t\n]{0,20}nil\b(?=[ \t]{0,20}(?:\{|&&|\|\||:(?!=)))"
            r"|\bnil[ \t]{0,20}==[ \t]{0,20}(?:\w{1,60}\.){0,5}\w{0,60}(?:err|Err|error|Error)\d{0,4}(?=[ \t]{0,20}(?:\{|&&|\|\||:(?!=)))"
            r"|,[ \t]{0,20}[\w.]{1,80}[ \t]{0,20}:?=(?!=)[ \t]{0,20}"
            r"(?:<-[ \t]{0,4}[\w.]{1,80}(?:\([^()\n]{0,80}\))?(?:\[[^\[\]\n]{0,80}\])?"
            r"|[\w.]{1,80}(?:\([^()\n]{0,80}\))?"
            r"(?:\[(?:[^\[\]:\n]|\[[^\[\]\n]{0,40}\]){1,80}\]|\.\w{1,60}(?:\([^()\n]{0,80}\))?){0,6}?"
            r"(?:\[(?:[^\[\]:\n]|\[[^\[\]\n]{0,40}\]){1,80}\]"
            r"|\.\((?!type\))(?:[^()\n]|\([^()\n]{0,60}\)){1,80}\)))"
            r"(?=[ \t\r]{0,20}(?:$|;|\{|//))"
            r"|\b(?:errors\.(?:Is|As|Join))\b|\brecover\(\)"
            # #12186: non-finite checks, the input-size caps and the first-non-zero fallback.
            r"|\bmath\.(?:IsNaN|IsInf)\(|\bhttp\.MaxBytes(?:Reader|Handler)\(|\bio\.LimitReader\("
            r"|\bcmp\.Or(?:\[[^\[\]\n]{0,40}\])?\(",
            re.M,
        ),
        # 7. safety_bypasses (Unsafe Constructs: the blank-identifier error discard and dot imports)
        # Explicitly ignoring errors via blank identifier.
        # BUG FIX (#2542): the import alternation made the dot OPTIONAL
        # (`import\s+(?:\.[ \t]+)?"`), so EVERY plain quoted import
        # (`import "fmt"`) counted as a safety bypass, not just the
        # namespace-polluting dot-import form (`import . "fmt"`). The dot
        # is now mandatory. Note this alternation only ever matched the
        # single-line form either way: grouped imports (`import (\n...\n)`)
        # have a `(` between `import` and the quoted path, which the
        # pattern never crossed before and still doesn't.
        # #12190: also the single-value type assertion (one that goes on, or a one-name assignment or `return`; comma-ok
        # is two names and is not matched), a discarded second result of a call, a deferred function that drops the
        # `recover()` value and
        # an empty error branch.
        "safety_bypasses": re.compile(
            _GO_ASSERTION
            + r"(?=[ \t]{0,20}(?:[.),\]}\[+\-*/<>]|[!=]=|&&|\|\|))"
            + r"|(?<![^\n{;])[ \t]{0,40}(?:(?:if|switch|for)[ \t]{1,8})?(?:return[ \t]{1,8}|(?:var[ \t]{1,8}[\w]{1,80}(?:[ \t]{1,8}[\w.*\[\]]{1,60})?|[\w.]{1,80}(?:\[[^\[\]\n]{0,80}\])?)[ \t]{0,40}:?=(?!=)[ \t]{0,40})"
            + _GO_OPERAND
            + _GO_ASSERTION
            + r"(?=[ \t\r]{0,20}(?:$|;|\{|//))"
            + r"|,[ \t]{0,8}_[ \t]{0,8}:?=(?!=)[ \t]{0,8}[\w.]{1,80}\("
            + r"|\bdefer[ \t]{1,8}func[ \t]{0,8}\(\)[ \t]{0,8}\{\s{0,80}(?:_[ \t]*=[ \t]*)?recover\(\)"
            + r"|\.(?:UnsafePointer|UnsafeAddr)[ \t]*\(\)|\breflect\.NewAt[ \t]*\("
            + r"|\bif[ \t]{1,8}(?:[^{};\n]{0,100};[ \t]{0,8})?[\w.]{0,60}(?:err|Err)\w{0,10}[ \t]{0,8}!=[ \t]{0,8}nil[ \t]{0,8}\{[ \t\r\n]{0,80}\}"
            + r"|(?<!["
            + ID_CONTINUE
            + r"])_\s*,\s*err[ \t]*=|(?<!["
            + ID_CONTINUE
            + r"])_[ \t]*=\s*["
            + ID_CONTINUE
            + r']+|\bimport\s+\.[ \t]+"'
            + r"|\bunsafe\.(?:Pointer|Slice|SliceData|String|StringData|Add)[ \t]*\(",
            re.M,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process-killing commands and direct syscalls. EXCLUDES TODO (debt) and fmt.Print (print_hits).
        # #2878 contract C1: `panic(` is go's abort (rust's panic!, zig's @panic), exec.Command
        # runs a program (C1b); both were invisible.
        # #12170: raw system calls, plugins, process kills and whole-store wipes.
        "high_risk_execution": re.compile(
            # #12189: the call, not the name: `exitFn := os.Exit` ends nothing (C2). A lookahead: the span stays
            # the name, shared with panics_and_aborts / ipc_rpc_bridges (#8010)
            r"\b(?:os\.(?:Exit|StartProcess)|log\.(?:Fatal|Panic)(?:f|ln)?|exec\.Command(?:Context)?|plugin\.Open|runtime\.(?:Goexit|Breakpoint))(?=[ \t]*\()|(?<!func )\bpanic\s*\("
            r"|\b(?:syscall|unix)\.(?:Set(?:e|re|res)?[ug]id|Setgroups|Chroot)[ \t]*\(|\b(?:syscall|unix)\.Umask[ \t]*\([ \t]*0[ \t]*\)"
            r"|\.(?:F|L)?[cC]hmod[ \t]*\([^()\n]{0,120}?(?:\b0o?[0-7]{0,3}[2367]\b|\bModePerm\b)"
            r"|\b(?:syscall|unix|windows)\.(?:Kill|RawSyscall\w{0,10}|Syscall\w{0,4}|Exec|ForkExec|StartProcess|Reboot|LoadLibrary|LoadDLL|NewLazyDLL|TerminateProcess)[ \t]*\("
            r"|\b(?:syscall|unix)\.(?:Mprotect|Mmap)[ \t]*\([^;{}\n]{0,120}PROT_EXEC|\.Process\.(?:Kill|Signal)[ \t]*\(|\.Flush(?:All|DB)(?:Async)?[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<=\w)\.RemoveAll[ \t]*\((?![ \t]*\))"
            r"|\b(?:syscall|unix)\.F?[cC]hmod(?:at)?[ \t]*\(" + ARGS + r"(?:" + SETID_OCTAL + r"|" + SETID_BITS + r")"
            r"|\.[cC]hmod[ \t]*\(" + ARGS + r"(?:os|fs)\.ModeSet[ug]id\b"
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
            r"|http\.(?:Get|Post|PostForm|Head|ListenAndServe(?:TLS)?)|net\.(?:Listen|Dial)(?:Timeout|TCP|UDP|IP|Unix)?"
            r"|net\.(?:ListenPacket|ListenUnixgram|ListenMulticastUDP|Lookup[A-Z]\w{0,12})"
            r"|os\.(?:CreateTemp|MkdirTemp|Symlink|Link|Readlink|Chmod|Chown|Lchown|Truncate|Chtimes))\b"
            # #12184: database/sql's own method names, a dialer's, a server value's and the default HTTP client's. Bare `.Do(` /
            # `.Write(` / `.Query(` stay out: `sync.Once`, a buffer and a URL carry them too.
            r"|\.(?:QueryContext|QueryRowContext|QueryRow|ExecContext|PrepareContext|PingContext|BeginTx|DialContext"
            r"|ListenAndServe(?:TLS)?)[ \t]*\("
            r"|\bhttp\.DefaultClient\.(?:Do|Get|Post|PostForm|Head)[ \t]*\("
        ),
        # 10. api (Public / Exported Surface)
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
            # #9924: a blank-only target list (`_ = v`, `_, _ = k, v`) discards and writes nothing; `x, _ = f()` still writes x.
            # #9925: an assignment (not a `:=` declaration) may open an `if` / `switch` header (`if err = op(); ...`); a `for` header stays
            # as #2765 pinned it (its paren-less init is not a statement start, the `i++` is).
            r"(?:^|[;{}(),])(?![ \t]*_[ \t]*=[^=\n])[ \t]*(?:(?:else[ \t]+)?(?:if|switch)[ \t]+)?"
            + _LVALUE
            + r"[ \t]*(?:[-+*/%&|^]|<<|>>|&\^)?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            r"|(?:^|[;{}])(?=[^\n]*=)[ \t]*(?:(?:else[ \t]+)?(?:if|switch)[ \t]+)?(?:_[ \t]*,[ \t]*)*(?!_(?!["
            + ID_CONTINUE
            + r"]))"
            + _LVALUE
            + r"(?:[ \t]*,[ \t]*"
            + _LVALUE
            + r")*[ \t]*,[ \t]*_[ \t]*=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            r"|(?:^|[;{}])[ \t]*(?:(?:else[ \t]+)?(?:if|switch)[ \t]+)?"
            + _CALL_TARGET
            + r"[ \t]*(?:[-+*/%&|^]|<<|>>|&\^)?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)"
            # #11125: a send, not a receive after a keyword (`case <-done:`) or a channel type (`c <-chan int`)
            r"|[" + ID_CONTINUE + r")\]](?<!\bcase)(?<!\breturn)(?<!\brange)[ \t]*<-(?![ \t]*chan\b)[ \t]*\S"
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
        # #9861: a Test<Upper> name is a test declaration only with a testing parameter (`go test` ignores the rest) or as
        # a suite method (a receiver); a call or a plain helper of that name is not. #9829: a helper that names the
        # framework in its signature (`func newTempDir(tb testing.TB)`) is a hit, one per such function.
        "test": re.compile(
            r"\b(?:Test|Benchmark|Fuzz)["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"])(?=[ \t]*\((?:[^()]|\([^()]*\)){0,300}\btesting\.)"
            r"|(?<=\)[ \t])(?:Test|Benchmark|Fuzz)[" + CAPITAL + r"][" + ID_CONTINUE + r"]*(?=[ \t]*\()"
            r"|^func[ \t]+(?:\([^)\n]{0,200}\)[ \t]+)?(?!(?:Test|Benchmark|Fuzz)["
            + CAPITAL
            + r"])["
            + ID_CONTINUE
            + r"]+[ \t]*(?:\[[^\]\n]{0,200}\][ \t]*)?\((?:[^()]|\([^()]*\)){0,300}?\btesting\.(?:TB|T|B|F|M)\b"
            # #9927 / #9928: the calls on a testing.T / B / F / TB / M value (`t.Errorf`, `t.Fatal`, `t.Run`, `f.Fuzz`, a
            # fixture such as `t.Cleanup`) are read by core/go_bound_calls.py from the receiver's declared type, so
            # `contest.Run()` (any name ending in `t`) is not a test site; a testify call is `assert.X(` / `require.X(` / `mock.X(`
            r"|\b(?:assert|require|mock)\.[" + ID_CONTINUE + r"]+\("
            # #12198: a function literal taking a testing value (a table's `check := func(t *testing.T) {`), as a named helper
            # does (#9829); testify's suite runner and mock verifiers; gomock named (an import path is a string, which the
            # engine blanks before the rules run). A subtest `t.Run("x", func(t *testing.T) {` is one site (C2): the `.Run`
            # arm takes the literal with the call, and go_bound_calls' own `t.Run` hit overlaps it. Runner controls
            # (`t.Parallel`, `t.Helper`, `t.Log`, `b.ResetTimer`) are not sites (owner ruling 2026-12-28): go_bound_calls'
            # testing vocabulary leaves them out.
            r"|\.Run[ \t]*\([^\n]{0,300}?\bfunc\([^()\n]{0,200}?\btesting\.(?:TB|T|B|F)\b"
            r"|\bfunc\((?=[^()\n]{0,200}?\btesting\.(?:TB|T|B|F)\b)"
            r"|\bsuite\.Run[ \t]*\(|\.(?:AssertExpectations|AssertCalled|AssertNotCalled|AssertNumberOfCalls)[ \t]*\("
            r"|\bgomock\.[" + ID_CONTINUE + r"]+",
            re.M,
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
            # #9922: a `chan T` or `errgroup.Group` TYPE (a signature, `make(chan T)`) starts, schedules, awaits and hands off
            # nothing: only the `go` statement and the context timers are sites here; awaiting (`wg.Wait()` on a
            # sync.WaitGroup / errgroup.Group) is read by core/go_bound_calls.py from the receiver's declared type (#9921)
            r"\b(?:go\s+[" + ID_CONTINUE + r"]+|context\.(?:WithTimeout|WithCancel))\b"
            r"|select[ \t]*\{"
            # #9816: `g.Go(func() error {...})` hands work to another goroutine (errgroup, WaitGroup.Go, pools); TryGo too
            r"|(?<=[\w)\]])\.(?:Go|TryGo)[ \t]*\("
            # #12170: a timer hands its work to the runtime. A plain channel send or receive is not a site (ruling 2026-12-26).
            + r"|\btime\.(?:AfterFunc|NewTicker|NewTimer|Tick|After)[ \t]*\(|\bcontext\.AfterFunc[ \t]*\(|\.DoChan[ \t]*\("
        ),
        # 16. ui_framework (UI / View Components)
        # Go is primarily backend; targets templates and web handlers.
        "ui_framework": re.compile(
            r"\b(html/template|text/template|http\.HandleFunc|ServeHTTP|gin\.|echo\.|fiber\.)\b"
            # #12170: the document tree through syscall/js, and Fyne's widgets, containers and dialogs.
            r"|\.Call\([ \t]*\"(?:getElementById|getElementsBy\w{1,20}|querySelector(?:All)?|createElement(?:NS)?|createTextNode"
            r"|appendChild|removeChild|replaceChild(?:ren)?|insertBefore|insertAdjacentHTML|setAttribute|removeAttribute)\""
            r"|\.Set\([ \t]*\"(?:innerHTML|outerHTML|innerText|textContent|className)\""
            r"|\bwidget\.New[A-Z]\w{0,60}\(|\bcontainer\.New(?:VBox|HBox|Border|GridWith\w{1,20}|GridWrap|AdaptiveGrid|Stack|Max"
            r"|Center|Padded|AppTabs|DocTabs|TabItem\w{0,20}|(?:[VH])?Scroll|[VH]Split|WithoutLayout)\("
            r"|\bcanvas\.New(?:Text|Rectangle|Circle|Line|Image\w{1,30}|Raster\w{0,30})\("
            r"|\bdialog\.(?:Show|New)(?:Information|Error|Confirm|Custom\w{0,20}|Form|File\w{1,20}|Folder\w{1,20})\("
            # #12206: GTK (gotk3 `gtk.ButtonNew`, gotk4 `gtk.NewButton`), Fyne's windows and properties, Gio and giu.
            r"|\bgtk\.(?:New[A-Z]\w{0,60}|\w{1,60}New(?:[A-Z]\w{0,60})?|Init|Main(?:Quit)?)\("
            r"|\.(?:PackStart|PackEnd|ShowAll|ShowAndRun|SetPlaceHolder)\("
            r"|(?:\ba|\b\w{0,40}[aA]pp|\bCurrentApp\(\))\.NewWindow\("
            r"|(?:\bw|\bwin|[wW]indow|Win|[pP]op[uU]p|[dD]ialog)\.SetContent\("
            r"|(?:[lL]abel|[bB]utton|[bB]tn|[lL]bl|[eE]ntry|[sS]tatus[bB]ar)\.(?:SetText|SetMarkup|SetLabel)\("
            r"|\bmaterial\.(?:Button|IconButton|ButtonLayout|Clickable|Label|H[1-6]|Body[12]|Caption|Subtitle[12]|Overline|Editor"
            r"|CheckBox|RadioButton|Slider|Switch|List|Loader|ProgressBar|ProgressCircle)\("
            r"|\blayout\.(?:Rigid|Flexed|Stacked|Expanded|UniformInset)\(|\blayout\.(?:Flex|Stack|Inset)\{"
            r"|\bgiu\.[A-Z]\w{0,60}\("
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
        # #9805: a func TYPE is not a literal: a result type after a signature's `)` (`func f() func(int) int {`) and an
        # element type after `]` (`map[string]func(int) int{`, `[]func(){...}`) are followed by a brace too, but a literal
        # opens an expression (after `=`, `:`, `,`, `(`, `{`, `return`, `go`, `defer`), never directly after `)` or `]`.
        # #9916: the result type may itself be a func type (`func(a int) func(int) int {`, up to three signatures deep): the
        # literal is still the one that opens the brace; the inner `func(int) int` follows `)` and is never a literal start.
        "closures": re.compile(
            r"(?<![\])][ \t])(?<![\])])\bfunc[ \t]{0,4}\([^)]{0,300}\)[ \t]{0,4}"
            r"(?:func[ \t]{0,4}\([^)]{0,200}\)[ \t]{0,4}){0,2}(?:\([^)]{0,200}\)|[\w.*\[\]]{1,60})?[ \t]{0,4}\{"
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
            # #9830: a `func name(...)` written inside a string literal (interpreted or raw) declares nothing.
            "args": "outside_literals",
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
        # #9822: a declaration's type-parameter list counts whatever its constraint (`func Sum[N Number](`,
        # `type Pair[K comparable, V any] struct`). #9823: so does an instantiation, an identifier glued to a bracketed
        # list of TYPES (`Stack[int]{}`, `Map[int, string](..)`, `Pair[K, V]`, a receiver `(c *Cache[K, V])`): every
        # element is a builtin type name or a capitalised (possibly qualified) type; an index expression carries a
        # variable, a number or a string. #9824: the plain type `any` is `interface{}`, not a parameter list.
        "generics": re.compile(
            r"\b(?:func[ \t]+(?:\([^)\n]{0,200}\)[ \t]+)?|type[ \t]+)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\[[ \t\n]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[ \t\n]*,[ \t\n]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*[ \t\n]+[\w~\[\(.]"
            r"(?:[^\[\]]|\[[^\[\]]*\]){0,300}\]"
            r"|\[(?:[^\[\]]|\[[^\[\]]*\])*(?:\b(?:any|comparable)\b|~["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"]))(?:[^\[\]]|\[[^\[\]]*\])*\]"
            r"|(?<![\w.])(?!(?:map|chan|func)\b)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\[(?:[ \t]*(?:\*|\[\])*(?:(?:u?int(?:8|16|32|64)?|uintptr|float(?:32|64)|complex(?:64|128)|string|bool|byte|rune|error|any)|[A-Z]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)?)[ \t]*(?:,|(?=\])))+\]"
            # #11123: a package-qualified instantiation. `pkg.x[i]` is an index, so it counts only where no index can read:
            # builtin type elements (`sets.Set[string]`), two or more elements (`iter.Seq2[K, V]`), `atomic.Pointer[x]`.
            r"|\.[" + ID_START + r"][" + ID_CONTINUE + r"]*+\[(?:"
            r"[ \t]*+(?:\*|\[\])*+(?:u?int(?:8|16|32|64)?|uintptr|float(?:32|64)|complex(?:64|128)|string|bool|byte|rune|error|any)"
            r"[ \t]*+\]"
            r"|[ \t]*+[*\[\]]*+[\w.]++(?:[ \t]*+,[ \t]*+[*\[\]]*+[\w.]++)++[ \t]*+\])"
            r"|\batomic\.Pointer\[[^\[\]\n]{1,100}\]"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        # Functional iteration helpers from the slices/maps packages.
        "comprehensions": re.compile(
            r"\b(slices\.(?:Delete|Filter|Sort|Compact)|maps\.(?:Keys|Values))\b"
            # #12170: the calls that take the function to apply, `sync.Map`'s and `ring.Ring`'s for-each, and samber/lo
            r"|\b(?:slices\.(?:DeleteFunc|CompactFunc|SortFunc|SortStableFunc|ContainsFunc|IndexFunc)|maps\.DeleteFunc"
            r"|(?:strings|bytes)\.Map)\("
            r"|\.Range\(func\(|\.Do\(func\(\w{0,30}[ \t]*(?:any|interface[ \t]*\{\})\)"
            r"|\blo\.(?:Map|Filter|FilterMap|FlatMap|Reduce|ForEach|GroupBy|KeyBy|Uniq|UniqBy|Reject|Times|MapValues|MapKeys"
            r"|MapToSlice|Associate|PartitionBy|SumBy)(?:\[[^\[\]\n]{1,60}\])?\("
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): a `math` member but the utilities (Abs, Floor, Ceil, Round, RoundToEven, Trunc,
        # Max, Min: sites in no language; `math.MaxInt64` stays), `cmplx`, `rand`, the `math/big` types and gonum (mat,
        # stat, floats, blas / lapack, plot); and the import of `math`, `math/cmplx`, `math/big`, `math/rand` or gonum
        # (not `math/bits`: bit manipulation is not scientific). `stat` and `big` are common variable names, so only
        # their own functions count.
        "scientific": re.compile(
            r"(?<![\w/.])(?:(?:math\.(?!(?:Abs|Floor|Ceil|Round|RoundToEven|Trunc|Max|Min)\b)|cmplx\.|rand\.|gonum\.|floats\."
            r"|blas(?:32|64)?\.|lapack(?:64)?\.|plotter\.)[A-Za-z_]|plot\.(?:New|Align)\b"
            r"|big\.(?:NewInt|NewFloat|NewRat|ParseFloat|Int|Float|Rat|Jacobi)\b"
            r"|mat\.(?:New[A-Z]|(?:[A-Z]\w{0,12})?Dense\b|Matrix\b|Vector\b|LU\b|QR\b|SVD\b|Cholesky\b|Eigen(?:Sym)?\b"
            r"|Formatted\b|Det\b|Inverse\b|Dot\b|Norm\b|Trace\b|Sum\b)"
            r"|stat\.(?:Mean|StdDev|StdErr|Variance|MeanVariance|MeanStdDev|LinearRegression|Correlation|Covariance|Quantile"
            r"|Mode|Entropy|Histogram|CDF|ChiSquare|GeometricMean|HarmonicMean|Moment|Skew|ExKurtosis|RSquared)\b)"
            r"|^[ \t]*(?:import[ \t]+)?(?:[\w.]{1,30}[ \t]+)?\"(?:math(?:/(?:cmplx|big|rand(?:/v2)?))?"
            r"|gonum\.org/v1/(?:gonum|plot)(?:/[\w.-]{1,40}){0,4})\"",
            re.M,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Reflection and `go:linkname`.
        # #9820: a reflect.* CALL (`reflect.TypeOf(x)`, `reflect.MakeSlice(..)`, `reflect.TypeFor[T]()`) is the site; the type
        # names `reflect.Type` / `reflect.Value` / `reflect.Kind` in a signature or a `case reflect.Int:` are not. #9821: the
        # calls on a reflect value (`v.NumField()`, `f.SetInt(7)`) are read by core/go_bound_calls.py.
        # #12170: `unsafe.` moved to `safety_bypasses` (owner ruling 2026-12-26); a `reflect.Value`'s own calls count.
        # #11125: `import "C"` and the `cgo` package are interop, not reflection; a `C.x()` call counts in `ipc_rpc_bridges`.
        "reflection_metaprogramming": re.compile(
            r"\bgo:linkname\b|\breflect\.[A-Z]\w*[ \t]*[(\[]"
            r"|\.(?:FieldByName(?:Func)?|FieldByIndex|MethodByName|Implements|NumField|NumMethod|CallSlice|SetMapIndex)[ \t]*\(|(?<!\w)(?:v|fn|rv|rf|\w{1,30}Val(?:ue)?)\.Call[ \t]*\("
            r"|(?<!\w)(?:v|rv|fv|elem|field|\w{1,30}(?:Val|Value|Field|Elem))\.Set(?:String|Int|Uint|Float|Bool|Bytes)?[ \t]*\(|\.Elem\(\)\.Set\w{0,8}[ \t]*\("
        ),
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
        # #3641: each block line is matched atomically up to its own newline (one parse per line), so the {0,1000} line
        # loop cannot go exponential; same matches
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
            r"(?=(?:\n(?>[ \t]*(?:(?:["
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`][^"`\n]{1,256}["`][ \t]*(?:;[ \t]*(?:(?:["'
            + ID_START
            + r".]["
            + ID_CONTINUE
            + r'.]{0,63}[ \t]+)?["`][^"`\n]{1,256}["`][ \t]*){0,20})?(?:;[ \t]*)?)?(?://[^\n]{0,500})?(?=\n))){0,1000}\n[ \t]*\))'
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
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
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
        # #12170: a template's Execute with its writer and data (cobra's `cmd.Execute()` takes neither) and Gin's `c.HTML`.
        "ssr_boundaries": re.compile(
            r"\b(?:ExecuteTemplate|Render)[ \t]*\("
            r"|\b(?:\w{0,40}(?:[tT]mpl|[tT]pl|[tT]emplate)|t)\.Execute[ \t]*\([^,\n]{1,80},"
            r"|\btemplate\.Must[ \t]*\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,80}\)){0,120}\)){0,200}\)\.Execute[ \t]*\("
            r"|\.HTML[ \t]*\([ \t]*(?:http\.Status\w{1,40}|\d{3})[ \t]*,"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        "events": re.compile(
            # #10698: `Publish`/`Emit` only called on a bus or broker receiver (`expvar.Publish`, `enc.Emit` are not events);
            # kafka./rabbitmq. only as a client constructor or type, not any identifier of the package.
            r"\b(?:EventBus|OnEvent)\b"
            # #12196: waiting or registering for descriptor readiness is `events` (#12170).
            r"|\b(?:syscall|unix)\.(?:EpollCtl|EpollWait|EpollPwait|Select|Pselect|Poll|Ppoll|Kevent)\s*\("
            # #12196: broker clients and publish calls of the AMQP, NATS, Kafka and MQTT libraries.
            r"|\b(?:nats|amqp)\.(?:Connect|Dial\w{0,10})\s*\(|\b(?:mqtt\.NewClient|sarama\.New\w{0,30})\s*\("
            r"|\b(?:ch|channel|amqpChannel)\s*\.\s*Publish(?:WithContext)?\s*\(|\.WriteMessages\s*\("
            r"|(?i:producer)\w{0,30}\s*\.\s*(?:Produce|SendMessages?)\s*\("
            r"|(?i:bus|broker|event|emitter|dispatcher|pubsub|topic|publisher|hub|nats|stream)\w{0,30}\s*\.\s*(?:Publish|Emit)\w{0,10}\s*\("
            r"|\b(?:nc|js|ps)\s*\.\s*Publish\w{0,10}\s*\("
            r"|\b(?:kafka|rabbitmq)\.(?:New\w{0,30}|Dial\w{0,10}|Writer|Reader|Producer|Consumer|Connection|Channel)\b"
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            r"\b(wire\.Build|wire\.NewSet|fx\.New|fx\.Provide|fx\.Invoke|dig\.Provide|do\.Provide)\b"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        # Go lacks a preprocessor; //go: directives act as compile-time hooks.
        "macros": re.compile(r"^//go:[a-z]\w*", re.M),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Explicit pointer addressing and dereferencing.
        # #11125: the construct, not a list of pointee names. A unary / type `*` or `&` has no operand
        # before it and touches what follows (gofmt writes the binary ones `a * b`, `a*b`, `a&mask`).
        "pointers": re.compile(
            r"\b(?:uintptr|unsafe\.Pointer)\b"
            r"|(?<![" + ID_CONTINUE + r")\]}./\\%\"'`])\*(?=[" + ID_START + r"(\[*])"
            r"|(?<![" + ID_CONTINUE + r")\]}&])&(?=[" + ID_START + r"(\[])"
            # element types: `[]*T`, `[8]*T`, `map[K]*V` (never the product `a[i]*x`)
            r"|(?<=\[\])\*(?=[" + ID_START + r"(\[*])"
            r"|(?<![" + ID_CONTINUE + r")\]])\[[\w.]{1,60}\]\*(?=[" + ID_START + r"(\[*])"
            r"|\bmap\[[\w.]{1,60}\]\*(?=[" + ID_START + r"(\[*])"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12170 (ruling 2026-12-27): `make` counts when it is sized (`make([]T, n)`, `make(chan T, n)`); `new(T)` and `make(map[K]V)` are no
        # requests. Plus slices.Grow / Buffer.Grow, reflective slices, sized bufio buffers and mmap.
        "memory_alloc": re.compile(
            r"\bmake[ \t]*\([ \t]*(?:\[\][^,()\n]{1,80}|chan[ \t]+[^,()\n]{1,60}|map\[[^\]\n]{1,60}\][^,()\n]{1,60}),"
            r"|\bsync\.Pool\b|\.[ \t]*Grow[ \t]*\(|\bslices\.Grow\b|\breflect\.MakeSlice\b|\bbufio\.New(?:Reader|Writer)Size\b"
            r"|\b(?:syscall|unix)\.Mmap\b"
            # #12208: cgo's C heap requests, and reflective sized maps and buffered channels.
            r"|\bC\.(?:malloc|calloc|realloc|CString|CBytes)[ \t]*\(|\breflect\.MakeMapWithSize\b"
            r"|\breflect\.MakeChan[ \t]*\([^,\n]{1,80},(?![ \t]*0[ \t]*\))"
        ),
        # 37. inline_asm
        "inline_asm": None,  # Go handles ASM in separate .s files.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # #9826: the standard `log` package's real call forms are Print / Printf / Println. #9828: a metric
        # (`counter.Inc()`, `gauge.Dec()`, `hist.Observe(x)`) and a trace call (`tracer.Start(ctx, ..)`, `span.End()`,
        # `span.SetAttributes(..)`). #9827: calls on a logger VALUE (`s.logger.Errorf`, `l.Info` on a `*zap.Logger`,
        # `zap.L().Info`) are read by core/go_bound_calls.py.
        # #3641: the tracer word is checked by a lookahead, then read once possessively: linear, same matches
        "telemetry": re.compile(
            # #9926: `zap.Error(err)` / `zap.String(..)` are FIELD constructors, not log calls, and zap has no package-level
            # level function (its calls are on a Logger value, read by go_bound_calls); slog's complete package set is
            # Debug/Info/Warn/Error (+ Context) and Log/LogAttrs.
            r"\b(?:logrus|zerolog|log)\.(?:Info|Warn|Warning|Error|Debug|Trace)(?:f|ln)?\b|\btrace\.Span\b"
            r"|\bslog\.(?:(?:Debug|Info|Warn|Error)(?:Context)?|Log(?:Attrs)?)\b"
            r"|\blog\.(?:Print|Fatal|Panic)(?:f|ln)?\b"
            r"|\.(?:Inc|Dec)[ \t]*\([ \t]*\)|\.Observe[ \t]*\("
            r"|\b(?=\w*?[Tt]racer)\w*+\.Start[ \t]*\("
            r"|\b[sS]pan\w*\.(?:End|SetAttributes|SetStatus|RecordError|AddEvent|SetName)[ \t]*\("
            # #12194: runtime/trace user annotations and OpenTelemetry instruments. Ruling 2026-12-27: an expvar variable or a
            # Prometheus label child counts where it is recorded to, not where it is made or looked up (`.Inc` / `.Observe`
            # above already read theirs).
            r"|\btrace\.(?:Log|Logf|NewTask|WithRegion|StartRegion)\b"
            r"|\bexpvar\.(?:Get|New(?:Int|Float|Map|String))[ \t]*\([^()\n]{0,80}\)(?:\.\(\*expvar\.\w{1,12}\))?"
            r"\.(?:Add|AddFloat|Set)[ \t]*\("
            r"|\.WithLabelValues[ \t]*\((?:[^()]|\([^()]{0,60}\)){0,200}\)\.\s{0,40}"
            r"(?:Inc|Dec|Add|Sub|Set|SetToCurrentTime|Observe|AddWithExemplar|ObserveWithExemplar)[ \t]*\("
            r"|\.SetToCurrentTime[ \t]*\([ \t]*\)"
            r"|\.(?:Add|Record)[ \t]*\([ \t]*ctx\b"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # #9811: `func println(...)` declares a function named like the builtin; it prints nothing
        "debug_prints": re.compile(
            r"(?<!func )\b(fmt\.Print|fmt\.Println|fmt\.Printf|println|print)\b"
            # #12170 (ruling 2026-12-27): a writer that names the console, a stack dump, and go-spew
            r"|\bfmt\.Fprint(?:ln|f)?\([ \t]*os\.Std(?:out|err)\b|\bio\.WriteString\([ \t]*os\.Std(?:out|err)\b"
            r"|\bos\.Std(?:out|err)\.Write(?:String)?\(|\bdebug\.PrintStack\(|\bspew\.(?:Dump|Print(?:ln|f)?)\("
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        # Type assertions and conversions.
        "explicit_casts": re.compile(
            r"\.\((?!type\))["  # #12170: a type switch `.(type)` tests a type, it converts nothing
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\)|\b(?:int|int8|int16|int32|int64|uint|uint8|uint16|uint32|uint64|float32|float64|byte|rune|uintptr|string)\s*\("
            # #9825: a conversion to a well-known qualified type (a package function of the same capitalised shape cannot be
            # told from a type by name alone, so the named types the standard library defines as conversions)
            # #9923: a conversion to a type that must be parenthesised (`(*T)(p)`, `([]byte)(s)`, `(<-chan T)(c)`)
            r"|\((?:\*|\[\d*\]|<-chan\b|chan\b|map\[)[^()\n]{0,80}\)[ \t]*\("
            r"|\b(?:time\.(?:Duration|Month|Weekday)|net\.(?:IP|IPMask|HardwareAddr)|unsafe\.Pointer|os\.FileMode|fs\.FileMode"
            r"|reflect\.Kind|json\.RawMessage|sort\.(?:IntSlice|StringSlice|Float64Slice)|http\.HandlerFunc|template\.(?:HTML|JS|URL))\s*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\bunsafe\.String[ \t]*\("
            # #12203: parse and conversion calls (rulings 2026-12-27 / 2026-12-28): strconv, time and the address parsers
            r"|\bstrconv\.(?:Atoi|Itoa|(?:Parse|Format|Append)(?:Bool|Complex|Float|Int|Uint))[ \t]*\("
            r"|\btime\.(?:Parse|ParseInLocation|ParseDuration)[ \t]*\("
            r"|\bnet\.(?:ParseIP|ParseCIDR|ParseMAC)[ \t]*\("
            r"|\bnetip\.(?:Must)?Parse(?:Addr|AddrPort|Prefix)[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: panic/os.Exit/log.Fatal)
        # #9812: the formatted and line forms of log.Fatal, and log.Panic*, which logs and then panics
        # #10894: testify's calls that stop the test unconditionally (a check, `require.NoError`, stops only when it
        # fails). `t.Fatal` / `t.FailNow` and a logger's Fatal need the receiver's type: core/go_bound_calls.py
        "panics_and_aborts": re.compile(
            r"\b(panic|os\.Exit|log\.(?:Fatal|Panic)(?:f|ln)?|require\.Fail(?:Now)?f?|assert\.FailNowf?"
            # #12185: syscall.Exit, and the package-level ending calls of logrus, klog and glog
            r"|syscall\.Exit|logrus\.(?:Exit|(?:Fatal|Panic)(?:f|ln)?)|(?:klog|glog)\.(?:Fatal|Exit)(?:f|ln|Depth)?"
            # #12185: the testing package's calls that stop the running test (owner 2026-12-11, #8863)
            r"|(?:(?:[tbf]|tb)|T\(\))\.(?:Fatalf?|FailNow))\b"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #9814: runtime.Gosched() yields the processor, it neither blocks nor delays
        # #8868: the timer constructors are timed waits too (thread_sleeps: "a sleep, a timed wait, a timeout-driven deferral")
        "thread_sleeps": re.compile(
            r"\b(time\.Sleep|time\.After|time\.AfterFunc|time\.Tick|time\.NewTimer|time\.NewTicker)\b"
            # #12170: re-arming a timer schedules the delay again; `buf.Reset()` is not one.
            r"|[tT](?:imer|icker)\.Reset[ \t]*\("
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8863: `&` / `|` (and `&=` / `|=`) in operator position: an operand on both sides, spaced (`a & b`) or tight (`a&b`).
        # A unary `&x` / `return &T{}` has no operand before it, and `&&` / `||` are short_circuit's.
        "bitwise_ops": re.compile(
            r"<<|>>|\^|&\^"
            # #9804: the right operand may open with the unary complement (`x &= ^m`, `x & ^m`): that `^` counts too
            r"|(?<=[\w)\]])[ \t]+[&|](?![&|^])=?[ \t]+(?=[\w(^])"
            r"|(?<=[\w)\]])[&|](?![&|^=])(?=[\w(])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        # #9819: TryLock / TryRLock acquire too. #9811: the DECLARATION of a method named like the construct
        # (`func (g *Gate) Lock()`) is not a site: the name follows `func ` or a receiver's `) `.
        "sync_locks": re.compile(
            # Owner ruling Q2 (2026-12-02) and #9929: only calls are sites. A lock TYPE (`mu *sync.Mutex`, a struct field, an
            # `atomic.Int64` declaration) is not; the call forms are `x.Lock()` / `Unlock` / `RLock` / `RUnlock` / `TryLock` /
            # `TryRLock` on any receiver (sync.Locker is an interface, so the method name is the construct) and the
            # sync/atomic package functions (`atomic.AddInt64(..)`, every one). The methods of the typed atomics
            # (`c.hits.Add(1)`) are read by core/go_bound_calls.py from the receiver's declared type.
            # #12132: `sync.Pool` is an object cache, not a lock.
            r"\.(?:Lock|Unlock|RLock|RUnlock|TryLock|TryRLock)[ \t]*\(|\batomic\.[A-Z]\w*[ \t]*\(|\bsync\.Map\b"
            # #12170 (owner ruling 2026-12-26): run-once, condition and semaphore calls. `Do` / `Wait` / `Release` have other
            # meanings (http.Client, WaitGroup), so they need the primitive's name.
            r"|\b(?:syscall|unix)\.Flock[ \t]*\(|[oO]nce\w{0,40}\.Do[ \t]*\(|[cC]ond\w{0,40}\.Wait[ \t]*\(|\.(?:Broadcast|Signal)[ \t]*\([ \t]*\)(?![ \t]*(?:[=!]=|[,)]))"
            r"|[sS]em(?:aphore)?\w{0,40}\.(?:Acquire|TryAcquire|Release)[ \t]*\("
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\bconst\b"),
        # 46. cleanup (Resource Cleanup / Teardown)
        # #9817: the `defer` statement opens a guaranteed-teardown region: one hit per defer, and `defer f.Close()` is
        # ONE site (the match takes the deferred Close/Stop/Cleanup with it). #9818: the builtins `close(ch)` and
        # `clear(m)`. #9811: a method DECLARED as Close/Stop/Cleanup is not a site (`func (c *Conn) Close()`).
        # #2888 C5: Unlock/RUnlock are sync_locks' tokens, so `defer mu.Unlock()` is not a cleanup opener (the release half of coordination)
        # Owner ruling Q22 (2026-12-02): a Close/Stop/Cleanup inside a deferred closure (`defer func() { _ = f.Close() }()`)
        # is ONE site, as the direct `defer f.Close()` is: the closure's defer opener is absorbed by the release it holds
        # (the lookahead walks the closure body, braces nested up to two deep). Owner ruling Q4 (2026-12-02): `delete(m, k)`
        # is state_mutation's, not cleanup's. #9920: removal of external state the program owns is os.Remove / os.RemoveAll
        # (the whole removal vocabulary of package os) and the raw syscalls Unlink / Unlinkat / Rmdir.
        "cleanup": re.compile(
            r"\bdefer\b(?![ \t]+[\w.]*\.R?Unlock\b)"
            r"(?![ \t]+func[ \t]*\([^()\n]{0,100}\)[ \t]*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\}){0,3000}?"
            r"(?<![\w])(?:Close(?:Write|Read|Send|IdleConnections|WithError)?|Stop|GracefulStop|Cleanup|Shutdown|Munmap|Destroy|Free|Unmap|Unsubscribe|Disconnect)[ \t\n]*\()"
            r"(?:[ \t]+[\w.]*\.(?:Close(?:Write|Read|Send|IdleConnections|WithError)?|Stop|GracefulStop|Cleanup|Shutdown|Munmap"
            r"|Destroy|Free|Unmap|Unsubscribe|Disconnect|Release|Put|Delete)[ \t]*\()?"
            r"|(?<!func )(?<!\) )\b(?:Close|Stop|Cleanup)\b[ \t\n]*\("
            r"|(?<![\w.])(?<!func )(?:close|clear)[ \t]*\("
            r"|\bos\.Remove(?:All)?\b|\bsyscall\.(?:Unlink|Unlinkat|Rmdir)\b|\bC\.free[ \t]*\(|\.(?:Shutdown|Close(?:Write|Read|Send|IdleConnections))[ \t]*\(|\b(?:syscall|unix)\.Munmap[ \t]*\("
            # #12188: the collector, raw and Windows release calls, wrapper Destroy / Free / Unmap, C6 unsubscribe and
            # disconnect; `Release` / `Put` / `Delete` only on a named resource, pool or handle (a semaphore's is sync_locks')
            r"|\bruntime\.GC[ \t]*\(|\bdebug\.FreeOSMemory[ \t]*\(|\bunix\.(?:Unlink|Unlinkat|Rmdir)\b"
            r"|\bC\.\w{0,40}(?:close|destroy|finalize)\w{0,20}[ \t]*\("
            r"|\b(?:syscall|windows|mmap)\.(?:CloseHandle|FreeLibrary|LocalFree|VirtualFree|UnmapViewOfFile)\b"
            r"|\.(?:Destroy|Free|Unmap|CloseWithError|GracefulStop|Unsubscribe|Disconnect)[ \t]*\("
            r"|(?:[cC]onn|\bdll|DLL|\bproc|Proc|[rR]esource)\w{0,20}\.Release[ \t]*\(|[pP]ool\w{0,20}\.Put[ \t]*\("
            r"|[hH]andle\w{0,20}\)?\.Delete[ \t]*\([ \t]*\)"
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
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
        # #10699: a `<-chan T` is a receive-only channel TYPE (parameter / return type), not a registration.
        # Registrations: `.On(`, `.Subscribe(`, `.SubscribeAsync(`, `signal.Notify(`, `http.HandleFunc(`.
        "listeners": re.compile(
            r"\.On\(|\.Subscribe(?:Async)?\(|\bsignal\.Notify\(|\bhttp\.HandleFunc\("
            + r"|\bsignal\.NotifyContext\(|\bcontext\.AfterFunc\(|\.HandleFunc\(|\.(?:QueueSubscribe|ChanSubscribe|SubscribeSync|[PS]Subscribe)\("
            r"|\.(?:AddEventHandler|OnConfigChange|RegisterOnShutdown)\(|\.Consume(?:WithContext)?\([^()\n]{1,200},[^()\n]{1,200},"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(
            r"\bt\.Skip(?:f|Now)?\("
            # #12170: benchmarks, fuzz targets and testify suites skip too; Ginkgo's pending forms. `func (d *Dec) Skip(n int)` declares
            + r"|\b(?:b|f|tb)\.Skip(?:f|Now)?\(|\.T\(\)\.Skip(?:f|Now)?\(|(?<![\w.])(?<!func )(?<!\) )Skip\("
            r"|(?<![\w.])(?<!func )[XP](?:It|Describe|Context|When|Specify|Entry|DescribeTable)\(|,[ \t]*Pending[ \t]*[,)]"
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Go Specifics) ---
        # auth_middleware (#3004): bcrypt's credential verification, JWT parsing
        # (which validates the signature), and the BasicAuth middleware
        # constructors (net/http, gin, chi share the method name).
        "auth_middleware": re.compile(
            r"\b(?:bcrypt\.CompareHashAndPassword|jwt\.Parse(?:WithClaims)?)\("
            r"|\.BasicAuth\("
            # #12170: an ID token's verification, a casbin policy query, the jwtauth middleware, an OAuth2 code exchange, an LDAP bind, the
            # privilege switches, and a GRANT / REVOKE statement run from code.
            r"|\b\w{0,30}[vV]erifier\.Verify\(|\b\w{0,30}[eE]nforcer\.Enforce\(|\bjwtauth\.(?:Authenticator|Verifier)\("
            r"|\b\w{0,30}(?:[cC]onfig|[cC]onf|[oO]auth2?)\.Exchange\(|\b\w{0,30}(?:[lL]dap|LDAP)\w{0,20}\.(?:Simple)?Bind\("
            r"|\b(?:syscall|unix)\.Set(?:e|res|re)?[ug]id\(|\bos\.Geteuid\("
            r"|\b(?:Exec|ExecContext|MustExec)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: calls that read or write a structured format, at the invocation. Out (owner ruling): base64 / hex /
        # URL encoding, fixed binary packing, and building a decoder or encoder without calling it. A decoder's,
        # encoder's, CSV reader's / writer's or HTML tokenizer's own calls are read by core/go_bound_calls.py from the
        # value's declared type or constructor.
        "serialization_parsing": re.compile(
            r"\b(?:(?:json|xml|yaml|toml|msgpack|cbor|bson|asn1|jsoniter|proto|protojson|prototext|jsonpb)\."
            r"(?:Marshal|Unmarshal)(?:Indent|Strict|WithOptions|ToString|FromString)?"
            r"|toml\.Decode(?:File|FS)?"
            r"|html\.Parse(?:Fragment)?(?:WithOptions)?"
            r"|goquery\.NewDocumentFromReader"
            r")\("
            # a type's own codec method, or a web framework's request binder; `.` keeps the definition out
            r"|\.(?:(?:Unm|M)arshal(?:JSON|YAML|XML)|(?:ShouldBind|Bind)(?:JSON|XML|YAML|TOML))\("
            # a decoder, encoder, CSV reader or writer held in a field named for its format and role (`s.jsonDecoder.Decode(&v)`,
            # `csvReader.ReadAll()`). The role is required, so `jsonBase64.Encode` and `csvFile.Write` stay out.
            r"|\b\w{0,30}(?:[Jj]son|[Xx]ml|[Yy]aml|[Gg]ob)(?:Dec|Enc)(?:oder)?\.(?:Decode|Encode)[ \t]*\("
            r"|\b\w{0,30}[Cc]sv(?:Reader|Writer)\.(?:ReadAll|Read|Write|WriteAll)[ \t]*\("
        ),
        # #9813: the evaluating methods of a compiled expression. The names that only *regexp.Regexp has count on any
        # receiver; `Split` (strings.Split / bytes.Split share the name) only on a receiver named like an expression
        # (`re`, `rx`, `reWord`, `wordRe`, ...) or straight after a Compile call.
        "regex_execution": re.compile(
            # #9919: the package's complete constructor set (Compile, MustCompile, CompilePOSIX, MustCompilePOSIX) and its
            # package-level evaluators (Match, MatchString, MatchReader), and every method only a *regexp.Regexp has. The
            # names other types share (Match, Find, FindAll, FindIndex, ReplaceAll, Split) are read from the receiver's
            # declared type by core/go_bound_calls.py (`re.Match(b)`, `re.FindIndex(b)`).
            r"\b(?:regexp\.(?:Must)?Compile(?:POSIX)?|regexp\.Match(?:Reader)?)\b|\.MatchString\b"
            r"|\.(?:Find(?:All)?(?:String)?(?:Submatch)?Index|Find(?:All)?String(?:Submatch)?|Find(?:All)?(?:String)?Submatch"
            r"|FindReader(?:Submatch)?Index|MatchReader|ReplaceAll(?:Literal(?:String)?|String(?:Func)?|Func))[ \t]*\("
            r"|(?<![\w.])(?:re|rx|regex|regexp|pattern|(?:re|rx|regex|regexp)[A-Z_\d]\w*|\w*(?:Re|RE|Rx|Regexp?|Pattern))\.Split[ \t]*\("
            r"|\b(?:regexp\.(?:Must)?Compile)\([^()\n]{0,200}\)\.Split[ \t]*\("
        ),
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
            # #9815: the package's constructors and zone makers, complete (Parse, ParseInLocation, ParseDuration, Date, Unix,
            # UnixMilli, UnixMicro, Since, Until, LoadLocation, FixedZone, Now); the methods of a time value (`t.In(loc)`,
            # `d.UTC()`, `e.Created.Format(..)`) are read by core/go_bound_calls.py from the receiver's declared type
            r"\b(?:time\.(?:Parse(?:InLocation|Duration)?|Since|Until|Date|Unix(?:Milli|Micro)?|LoadLocation|FixedZone))\b"
            r"|time\.Now\(\)|time\.Duration\("
            # #12205: where the receiver's type is not declared, the call that only a time or duration value takes
            r"|\.(?:AddDate|AppendFormat)[ \t]*\("
            r"|\.(?:Format[ \t]*\([ \t]*|Add[ \t]*\([^()\n]{0,40}?\b)time\.(?:RFC\w{1,12}|ANSIC|UnixDate|Kitchen|Stamp\w{0,5}"
            r"|DateTime|DateOnly|TimeOnly|Layout|Nanosecond|Microsecond|Millisecond|Second|Minute|Hour)\b"
            r"|\.Format[ \t]*\([ \t]*\"[^\"\n]{0,40}(?:2006|15:04)"
        ),
        # #12170: net/rpc and its JSON codec, an RPC client's `Call("Service.Method", ...)`, the net package's sockets, a datagram send, gRPC's
        # `NewClient`, and a cgo call (`C.int(x)` converts and `C.CString` / `C.free` manage memory: none of them is the call).
        "ipc_rpc_bridges": re.compile(
            r"\b(net/rpc|grpc\.Dial|grpc\.DialContext|grpc\.NewClient|grpc\.NewServer|exec\.Command)\b"
            # #12204: the syscalls that cross a boundary, not the bare package name (`package syscall`, `syscall.SIGTERM`)
            r"|\bsyscall\.(?:Socket(?:pair)?|Connect|Bind|Listen|Accept4?|Sendto|Sendmsg(?:N)?|Recvfrom|Recvmsg|Pipe2?|Mkfifo|Exec|ForkExec"
            r"|StartProcess|(?:Raw)?Syscall\w{0,4}|NewLazyDLL|LoadLibrary|(?:Must)?LoadDLL)[ \t]*\("
            r"|\b(?:jsonrpc|rpc)\.(?:Dial(?:HTTP(?:Path)?)?|NewServer|NewClient(?:WithCodec)?|ServeConn|Register(?:Name)?)[ \t]*\("
            r"|\.Call\([ \t]*\"\w{1,60}\.\w{1,60}\"[ \t]*,"
            r"|\bnet\.(?:Dial(?:TCP|UDP|Unix|IP|Timeout)?|Listen(?:TCP|UDP|Unix|IP|Packet|Unixgram|MulticastUDP)?)[ \t]*\("
            r"|\.WriteTo(?:UDP|UDPAddrPort|Unix|IP)[ \t]*\(|\.WriteMsg(?:UDP|Unix|IP)[ \t]*\("
            r"|(?<![\w.])C\.(?!(?:u?(?:int|char|short|long|longlong)|schar|float|double|size_t|ssize_t|\w{1,40}_t|bool|_Bool|free|malloc|calloc)\()"
            r"(?:[a-z_]\w{0,60}|[A-Z]\w{0,60}(?<!CString)(?<!CBytes)(?<!GoString)(?<!GoStringN)(?<!GoBytes))\("
            # A pipe or process, a context-bound command, TLS and dialer sockets, a plugin or library load, a generated gRPC client or server.
            r"|\bos\.(?:Pipe|StartProcess)[ \t]*\(|\bexec\.CommandContext[ \t]*\(|\btls\.(?:Dial(?:WithDialer)?|Listen)[ \t]*\("
            r"|\.DialContext[ \t]*\(|\b(?:lc|listenCfg|listenConfig)\.Listen(?:Packet)?[ \t]*\(|\bplugin\.Open[ \t]*\("
            r"|\b\w{0,30}pb\.(?:New\w{1,60}Client|Register\w{1,60}Server)[ \t]*\("
            r"|\bwindows\.NewLazy(?:System)?DLL[ \t]*\(|\bpurego\.(?:Dlopen|RegisterLibFunc)[ \t]*\("
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation primitive -- config writes are ordinary file I/O or
        # exec of external tools (io's / high_risk_execution's).
        "system_config_mutation": None,
        # #9890: a function literal (`f := func(n int) bool {`, `go func(x int) {`, `defer func() {`) is no unit, so its
        # parameters are in no `functions[].args`; detector.py lists each as `anonymous_literals`. The lookahead demands
        # what a literal has and the other `func` forms lack: an optional single result, then `{`. That drops a method
        # (`func (s *S) run() {`: the receiver is followed by a NAME and a `(`) and a function type (`func(int) int)`).
        "_anonymous_literals": {
            "pattern": re.compile(
                r"\bfunc[ \t]*\(((?:[^()]|\([^()]*\))*)\)(?=[ \t]*(?:(?:\*|\[\])*[\w.]+(?:\[[^\]\n]*\])?"
                r"|\((?:[^()]|\([^()]*\))*\))?[ \t]*\{)"
            ),
            "reject_before": None,
        },
    },
}
