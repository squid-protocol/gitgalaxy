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

from .._shared_patterns import (
    CALLS_OUT_KOTLIN,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    SIZED_ARG,
    bare_math_call,
    commented_keyword_statement,
    kotlin_calls_out_rewrite,
)
from .._tree_and_bytes import CHARSET
from .java import (
    _JVM_BRIDGE_CALLS,
    _JVM_BYTES_TEXT,
    _JVM_LISTENER_CALLS,
    _JVM_MEMORY_ALLOC,
    _JVM_MORE_COLLECTIONS,
    _JVM_RISK_CALLS,
    _JVM_SCIENTIFIC_LIBS,
    _JVM_SERIALIZATION,
    _JVM_SYNC_CALLS,
    _JVM_TELEMETRY,
    _JVM_TEST_SKIPS,
    _JVM_UNSAFE_CALLS,
    _SWING_WIDGETS,
)

# #12197: timer calls are both thread_sleeps and concurrency (ruling 2026-12-11), so both rules read this one list.
_TIMER_CALLS = (
    r"(?<!fun )\b(?:postDelayed|postAtTime|sendMessageDelayed|sendEmptyMessageDelayed|sendMessageAtTime"
    r"|sendEmptyMessageAtTime)[ \t]*\(|\bobject[ \t]*:[ \t]*CountDownTimer[ \t]*\(|(?<![\w.])(?<!fun )ticker[ \t]*\("
    r"|\.(?:setExact|setExactAndAllowWhileIdle|setAndAllowWhileIdle|setInexactRepeating|setAlarmClock)[ \t]*\("
    r"|\b(?:Observable|Flowable|Single|Maybe|Completable|Flux|Mono)\.(?:timer|interval)[ \t]*\("
)

# An extension function's receiver type and its dot, shared by `args` and
# `func_start`. #3608: the receiver can be generic (`Collection<CodeBlock>.`,
# `Map<K, List<V>>.`) and nullable (`String?.`); the argument list uses the
# one-level-nesting idiom, bounded so an unclosed `<` stays linear.
_RECEIVER = r"(?:`[^`\n]{1,200}`|[\w.]+(?:<(?:[^<>]|<[^<>]{0,200}>){0,300}>)?\??)\."

# #12190: inspection and ktlint suppressions are comments, counted from the raw text; the other arms consume strings
# and comments.
_KOTLIN_RAW_SUPPRESSIONS = (
    r"(?P<hit>(?://|/\*)[ \t]*+(?:noinspection\b|ktlint-disable\b))[^\n]*"
    r"|\"\"\"(?s:.*?)(?:\"\"\"|\Z)"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
)

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_KOTLIN_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "Kotlin 2.3.10 (K2 Compiler / Wasm / Java 25 Support)",
        "last_updated": "2026-03-12",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard sources, Kotlin script files (heavily used in modern Gradle), and module declarations.
    "extensions": [".kt", ".kts", ".ktm"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Kotlin rarely uses extensionless execution scripts.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions and Kotlin-DSL Gradle build files to lock in context.
    "discriminators": [
        ".kt",
        "build.gradle.kts",
        "settings.gradle.kts",
        "gradle.properties",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for Kotlin scripting.
    "shebangs": ["kotlin", "kotlinc", "kscript"],
    # #9423: Kotlin uses // and /* */ and its block comments NEST (/* /* */ */), so it is the
    # recursive_block family (as Rust, Scala and Swift are): standard_block would end the comment
    # at the first `*/` and leak the commented code into every keyword family.
    "lexical_family": "recursive_block",
    # #3600: an import path is never a string literal here, so a `"""` block (a raw
    # string / text block -- test fixtures full of example source) is blanked before
    # `_dependency_capture` runs. Lazy with a fixed terminator: linear per block.
    "import_capture_blank": r'"""[\s\S]*?"""',
    # #3596: a Kotlin import names a declaration by PACKAGE and NAME, and the file need
    # not be named after it. `a.b.Util.X` (an object member, a nested class) is Util's
    # file -- the same member retry as Java -- and `a.b.asName` (a top-level function or
    # property) is the file under a .../a/b/ directory that declares it
    # (network_risk_sensor.py).
    "imports_may_name_member": True,
    "imports_may_name_declaration": True,
    # #10715: the `package` header says where a declaration lives; the directory need not mirror it
    # (`Util/Helper.kt` declaring `package util`). Group 1 is the package.
    "package_header_capture": re.compile(r"^[ \t]*package[ \t]+([\w.`]{1,300})", re.M),
    # #10715: backticks only spell a keyword as a name (``com.`in`.util``): dropped from import tokens,
    # the package header and declared names, so both sides of an import compare as the identifier.
    "import_name_quote": "`",
    # #8161 (PR 5): record each callee's argument counts and argument types at its call sites, and each unit's
    # declared parameter types and the counts it accepts (defaults, `params` / `vararg`), so the call resolver
    # chooses among same-named overloads (call_resolver.OVERLOAD_LANGS, core/overload_types.py)
    "calls_out_arities": True,
    "calls_out_arg_types": True,
    # #8161 (PR 5): receiver types (core/overload_types.receiver_types), read by the resolver only to keep a
    # receiver of a library type (`val s: String`) off same-named repo functions; not yet for its `typed` step
    "calls_out_receiver_types": True,
    # #12436: coroutine, kotlin.time and java.util.concurrent forms (core/scarcity_bounds.py, core/temporal_verbs.py)
    "scarcity_bounds_dialect": "kotlin",
    "temporal_verbs_dialect": "kotlin",
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            # #9330: `and` / `or` in a message string is not an operator
            "bitwise_ops": "outside_literals",
            # #11122: a `class` / `fun` written in a raw string (a test's embedded source) declares nothing
            "class_start": "outside_literals",
            "func_start": "outside_literals",
            "args": "outside_literals",  # #9784: a signature inside a raw string declares nothing
            # #11123 / #9425: a cast in a string is prose; the `as` of an `import .. as ..` line is an alias
            "explicit_casts": "outside_literals+kotlin_import_alias",
            # #11121: `assertX(` / `verify(` of a name the file declares with `fun` is its own helper
            "test": "outside_literals+kotlin_test_declared",
            # #12185: `import org.junit.Assert.fail` names the call, it ends nothing
            "panics_and_aborts": "outside_literals+kotlin_import_alias+imported_ending_call",
            # #11125: a plain `=` directly inside `(` names an argument, over any number of lines
            "state_mutation": "outside_literals+named_argument",
        },
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_KOTLIN,  # #3359 C1 annotation guard; #4124 `X<T>(`; #6266 `x.f { .. }`
        "_calls_out_rewrite": kotlin_calls_out_rewrite,  # #10709: bare `name { .. }` is a call, a declared type is not
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "when",
                "this",
                "val",
                "var",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. Includes modern 'when' and Elvis operator.
        # EXCLUDES throw (Error Exits).
        # #2545: `return` was previously counted here, making every early-return function
        # phantom-count branch mass with no real decision point -- kotlin's own JVM sibling
        # java doesn't count `return` as branch (nor do 10 other checked languages across
        # every relevant family, including rust/csharp which share kotlin's early-return
        # idiom). `return` is already tracked under `structural_boundaries` below, matching
        # java/c/rust/go/csharp's convention -- removing it here is a pure de-duplication,
        # not a signal loss. Corpus impact: kotlin branch 19 (planted 3, +280%) -> exact.
        # #8034: a `.when(` method call (e.g. a mocking DSL) is not the `when` expression.
        "branch": re.compile(r"(?<!\.)\b(if|else|when|for|while|do)\b|\?:"),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # OPTIMIZED: Removed overlapping whitespace quantifiers to fix Regex Sludge.
        "args": re.compile(
            # =====================================================================
            # [ THE LAMBDA PARAMETER SHIELD (KOTLIN) ]
            # Kotlin default arguments `emptyList()` and lambda parameters `(Result<T>) -> Unit`
            # contain parentheses that shatter standard `[^)]*` boundaries.
            # FIX: Implemented the 1-Level Nesting Trick `(?:[^)(]+|\([^)]*\))*` to
            # absorb the inner parentheses. Upgraded spaces to `[ \t\n]*` for vertical layouts.
            # =====================================================================
            # RULE 11 FIX (epic #813/#823): the generic-parameter step-over was the flat
            # `<[^>]{0,100}>`, truncating at the FIRST `>` and breaking any nested generic
            # bound (`fun <T, U : Comparable<U>> foo(x: T, y: U): T {`, a realistic bounded
            # generic function). Widened to the established one-level-nesting idiom.
            # IDENTIFIER-GRAMMAR FIX (epic #813/#899): the name step-over required a plain
            # `[a-zA-Z_]\w*`, so backtick-quoted arbitrary identifiers never matched. Added
            # as an alternative, not a widened class.
            # MULTI-DOT RECEIVER FIX: Upgraded the receiver capture to `[\w.]+` to support
            # fully qualified extension receivers (e.g., `com.example.Foo.ext()`).
            # ANONYMOUS FUNCTION FIX: Made the name capture optional to support `fun(x: Int)`.
            # #1209: parameter-list span wrapped in its own capture group
            # in both alternatives (was only reachable via group(0), the
            # whole match including the "fun"/receiver/name prefix, or for
            # trailing-lambda syntax the leading "{") so detector.py's
            # counter isolates just the real parameter text -- the
            # whole-match fallback overcounted every zero/one-arg
            # signature by +1 the same way Python's did (#1199), including
            # a bare trailing lambda (`list.forEach { item -> ... }`).
            # Name group added to the first alternative too, purely so
            # existing extraction tests keep passing.
            r"\b(?:fun|constructor)\b(?:[ \t\n]*<(?:[^<>]|<[^<>]*>)*>)?[ \t\n]*((?:"
            + _RECEIVER
            + r")?(?:`[^`\n]{1,200}`|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*))?[ \t\n]*(\((?:[^)(]|\([^)]*\))*\))|\{[ \t\n]*(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r" \t\n:<>,.?]{0,150}?)->",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries defining file architecture and control returns.
        "structural_boundaries": re.compile(
            r"\b(package|import|return|break|continue|class|interface|object|fun|typealias|try|catch|finally)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # OPTIMIZED: Bound annotation parenthesis scanning to prevent multi-line bleeding.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL MODIFIER & GENERIC SHIELD (KOTLIN) ]
            # Kotlin allows annotations, modifiers, the 'fun' keyword, generics,
            # and the function name to be split across multiple lines.
            # FIX: Upgraded `[ \t]+` to `[ \t\n]+` across the decorator and modifier
            # stacks. Modified the generic stepper to `(?:<[^>]{0,100}>[ \t\n]*)?`
            # (removing the `\n` restriction) and updated the trailing lookahead
            # to `[ \t\n]*[\(\{]` so it can safely jump vertical gaps to the parameters.
            # =====================================================================
            # RULE 11 FIX (epic #813/#823): same generic-parameter nesting gap as args above
            # -- widened to the established one-level-nesting idiom.
            # IDENTIFIER-GRAMMAR FIX (epic #813/#899): same backtick-identifier gap as `args`
            # above (doc's Rule 16) -- added as an alternative capture group.
            # MULTI-DOT RECEIVER FIX: Upgraded receiver to `[\w.]+` (e.g. `com.example.Foo.ext`).
            r"^[ \t]*(?:@[\w.]+(?:\([^)\{]{0,300}\))?[ \t\n]*){0,10}"
            r"(?:(?:public|private|protected|internal|open|override|abstract|final|suspend|inline|tailrec|infix|operator|external|expect|actual)[ \t\n]+){0,5}"
            r"(?:context\s*\([^)]*\)\s*)?"
            r"(?:(?:\bfun\b)[ \t\n]*(?:<(?:[^<>]|<[^<>]*>)*>[ \t\n]*)?(?:(?:"
            + _RECEIVER
            + r")?(?:`([^`\n]{1,200})`|(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)))?|(init)|(constructor))(?=[ \t\n]*[\(\{])",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # OPTIMIZED: Applied the same 300-char bounds to class annotations.
        # COMPANION OBJECT FIX (epic #813/#823): `companion object { ... }` (almost always
        # anonymous -- a name is rare and optional) never matched at all: "companion" wasn't in
        # the modifier list, and even if it were, the class/interface/object/enum-class branch's
        # name was mandatory. Added a dedicated alternative for it with an OPTIONAL name, kept
        # narrowly scoped to the literal `companion object` shape rather than making the name
        # optional for the general branch -- doing that broadly would have opened a new false
        # positive on object EXPRESSIONS (`object : Base() {`, an anonymous object literal used
        # inline, a different construct from an object DECLARATION).
        # #1295: both name alternatives wrapped in capture groups (group 1
        # for the main class/interface/object/enum-class branch, group 2
        # for companion object's own optional name) so the named-entity
        # extractor (detector.py's _CLASS_START_NAMED_EXTRACTION_LANGS)
        # can recover real names instead of flooding class_data with one
        # "Anonymous_Class" phantom per match -- same alternation shape
        # `_resolve_class_start_match` already handles for Fortran/Lua.
        # #1295: `fun` added to the modifier set for `fun interface Foo {`
        # (SAM/functional-interface declarations, mainstream since Kotlin
        # 1.4) -- previously unrecognized, a real recall gap confirmed
        # against okhttp's `fun interface Factory`.
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)\{]{0,300}\))?[ \t]*){0,10}(?:(?:public|private|protected|internal|open|abstract|final|sealed|data|value|annotation|expect|actual|inner|fun)[ \t]+){0,5}(?:(?:class|interface|object|enum\s+class)\s+(`[^`\n]{1,200}`|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)|companion[ \t\n]+object(?:\s+(`[^`\n]{1,200}`|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*))?)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # #11123: the region openers and `?.` (it matched only at a line end).
        # Owner ruling 2026-12-28 (#12170, C1 in every language, overturning #11123): the stdlib's runtime `assert(` is
        # this family's, as `require` / `check`; kotlin.test's `assertEquals` / `assertTrue` stay `test`'s.
        # A declaration is not the handled-absence call: `fun onFailure(`, or (extension and generic forms) a name whose
        # first parameter is typed (`fun <T> X.onFailure(action: ...`), which a call never writes.
        # C2: error() raises. C1: sealed/Result type-level. C4: bare fold is an ordinary fold.
        "safety": re.compile(
            r"\?\.|\btry(?=[ \t\n]{0,40}\{)|\bcatch(?=[ \t\n]{0,40}\()|\bfinally(?=[ \t\n]{0,40}\{)|as\?|(?:(?<!\bfun )\b(?:require|requireNotNull|check|checkNotNull|assert|onSuccess|onFailure|runCatching)\b(?![ \t]{0,20}\([ \t\r\n]{0,40}"
            r"(?:(?:@\w{1,40}(?:\([^()\n]{0,60}\))?|crossinline|noinline|vararg)[ \t\r\n]{1,40}){0,3}\w{1,60}[ \t]{0,10}:(?!:))"
            r"|\bis|(?<![\w-])!is)\b|\?:"
            # #12186 (keyword depth V4): range clamping, the stdlib's `OrNull` / default / recovery calls, non-finite
            # checks and uncaught-exception handlers. `withTimeoutOrNull` is a watchdog, not listed.
            r"|\.[ \t]{0,20}coerce(?:In|AtLeast|AtMost)(?=[ \t]{0,20}\()"
            r"|\.[ \t]{0,20}(?:get|first|last|single|elementAt|random|max|min|maxBy|minBy|maxOf|minOf|maxWith|minWith|reduce"
            r"|reduceRight|reduceIndexed|removeFirst|removeLast|firstNotNullOf|await|exception"
            r"|to(?:U?(?:Int|Long|Short|Byte)|Float|Double|Boolean(?:Strict)?|BigInteger|BigDecimal))OrNull"
            r"(?=[ \t]{0,20}[({<])"
            r"|\.[ \t]{0,20}(?:getOrElse|getOrDefault|getOrPut|orEmpty|ifEmpty|ifBlank|recover|recoverCatching)"
            r"(?=[ \t]{0,20}[({])"
            r"|\.[ \t]{0,20}is(?:NaN|Finite|Infinite)(?=[ \t]{0,20}\()"
            r"|\bsetDefaultUncaughtExceptionHandler\b|\.uncaughtExceptionHandler(?=[ \t]{0,20}=(?!=))"
            r"|(?<!: )\bCoroutineExceptionHandler(?=[ \t]{0,20}[({])"
        ),
        # 7. safety_bypasses (Unsafe Constructs: !! force unwrap, unsafe casts, lateinit, @Suppress)
        # Force unwrapping, unsafe casts, and suppression.
        "safety_bypasses": re.compile(
            r"!!|\bas(?!\?)\b|\blateinit\s+var\b"
            # #10807: the lint suppression annotations, with a use-site target, `@[...]` or a qualified name
            r"|@(?:(?:file|field|property|get|set|param|setparam|receiver|delegate|all):)?\[?[ \t]{0,8}"
            r"(?:\w{1,60}\.){0,8}Suppress(?:Lint|Warnings|FBWarnings)?\b"
            # #12190: an empty `catch`, an unchecked reinterpretation, and a forced unwrap of a `Result`
            r"|\bcatch[ \t\n]{0,40}\([^()]{0,200}\)[ \t\n]{0,40}\{[ \t\n]{0,200}\}"
            r"|\.reinterpret[ \t]*<|:[ \t]*dynamic\b"
            r"|\bunsafeCast(?=[ \t]*[<(])|\.getOrThrow[ \t]*\([ \t]*\)"
            r"|" + _JVM_UNSAFE_CALLS
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and raw system triggers. EXCLUDES println (Phase 5).
        # #2878 contract C2: bare `Runtime.getRuntime` is every `.availableProcessors()`; the
        # spawn/halt calls are the sites.
        # #12170: the java twin; kotlin builds without `new`.
        "high_risk_execution": re.compile(
            _JVM_RISK_CALLS + r"|\bexitProcess\b|(?<!: )(?<!class )\b(?:ProcessBuilder|URLClassLoader)[ \t]*\("
        ),
        # 9. io (I/O & Network Boundaries)
        # #9330: the contract is an operation that moves data, so the sites are the calls (a
        # file/socket/URL handle, a kotlin.io File extension, a stream accessor, stdin), not a
        # bare type name that only appears in a signature or an import.
        "io": re.compile(
            r"(?<![\w.])(?:File|FileInputStream|FileOutputStream|FileReader|FileWriter|RandomAccessFile|Socket|ServerSocket|URL|HttpURLConnection)\("
            r"|\bFiles\.\w"
            r"|\.(?:readText|readBytes|readLines|writeText|writeBytes|appendText|appendBytes|useLines|bufferedReader|bufferedWriter"
            r"|inputStream|outputStream|listFiles|openConnection|openStream)\b"
            r"|(?<![\w.])(?:readLine|readln|readlnOrNull)\("
            # #12184: the JVM calls java.py counts (HttpClient, OkHttp, JDBC, JPA, RestTemplate, NIO), and more of
            # kotlin.io's File extensions. A bare `.read(` / `.write(` on an unknown receiver stays uncounted.
            r"|(?<![\w.])DatagramSocket\("
            r"|\.(?:readLine|readAllBytes|readAllLines|getInputStream|getOutputStream|sendAsync|forEachLine|printWriter"
            r"|copyRecursively|deleteRecursively|mkdirs|createNewFile)\b[ \t]{0,4}[({]"
            r"|\.[ \t]{0,4}send(?:Async)?[ \t]{0,4}\((?=[^;\n]{0,200}?\bBodyHandlers\.)"
            r"|\.newCall[ \t]{0,4}\((?:[^()\n]|\([^()\n]{0,100}\)){0,200}\)[ \t\n]{0,40}\.[ \t]{0,4}(?:execute|enqueue)[ \t]{0,4}\("
            r"|\.(?:executeQuery|executeUpdate|executeBatch|executeLargeUpdate|createNativeQuery|getForObject|getForEntity"
            r"|postForObject|postForEntity|postForLocation|exchangeToMono|exchangeToFlux)(?:<[^<>()\n]{0,60}>)?[ \t]{0,4}\("
            r"|\.getResultList\b"
            r"|\b(?:DriverManager|dataSource)\.getConnection[ \t]{0,4}\("
            r"|\bSystem\.`?in`?\.read[ \t]{0,4}\("
            r"|\b(?:FileChannel|AsynchronousFileChannel|SocketChannel|ServerSocketChannel|DatagramChannel)\.open\("
        ),
        # 10. api (Public / Exported Surface)
        # Exposed surface. Implicit public/internal defaults + Ktor/Spring routes.
        # BUG FIX #2730 (api contract): a bare `\bpublic|internal\b` counted the
        # access modifier ANYWHERE in the code stream -- inside a string
        # literal, a `switch` case, a dotted name -- not only where it
        # declares something. The alternatives below anchor it to the
        # declaration it modifies, per docs/api_rule_contract.md ("a
        # declaration that makes a named function or type visible outside
        # this file"). Every quantifier is bounded (Rule 5) and the modifier
        # stepper is `{0,5}`, not `*`, so the `[ \t\n]+`-separated
        # alternation cannot nest unboundedly (the ReDoS shape swift's `open`
        # alternative was already written against).
        # Kotlin always spells the declaration out with a keyword, so the
        # anchor is just that keyword set. Measured: 17 crucible matches
        # before, 5 after -- the 12 dropped were all the package segment in
        # `import okhttp3.internal.<name>`, i.e. a reference to another
        # module's internals, the exact opposite of a public declaration.
        "api": re.compile(
            r"\b(?:public|internal)[ \t\n]+"
            r"(?:(?:open|abstract|final|override|suspend|inline|tailrec|infix|operator|external|expect|actual|data|sealed|enum|annotation|inner|companion|lateinit|const|value|vararg|@[\w.]+(?:\([^)\n]{0,200}\))?)[ \t\n]+){0,5}"
            r"(?:class|interface|object|fun|val|var|typealias|constructor)\b"
            r"|@(RestController|Controller|Service|Component|RequestMapping|GetMapping|PostMapping|Route)\b"
            # #10807: public by default (corollary 3): an unmarked top-level declaration, column 0. `private` /
            # `protected` are not in the stepper; `public` / `internal` belong to the first alternative.
            r"|^(?:(?:open|abstract|final|sealed|data|enum|annotation|value|inline|suspend|tailrec|infix|operator"
            r"|external|expect|actual|@[\w.]{1,80}(?:\([^)\n]{0,200}\))?)[ \t\n]{1,40}){0,5}"
            r"(?:fun(?=[ \t]{0,20}<|[ \t]{1,20}(?!interface\b)[`" + ID_START + r"])"
            r"|(?:(?:fun[ \t]{1,20})?interface|class|object)[ \t]{1,20}(?:`[^`\n]{1,100}`|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,200})(?=[ \t]{0,20}(?:[<({:/]|$)|[ \t]{1,20}(?:@|(?:private|internal|protected|public|constructor|where)\b)))",
            re.M,
        ),
        # 11. flux (State Mutation)
        # CRITICAL FIX: Added re.M so it scans every line, not just the first line of the file!
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `var x = v` declares and `Mutable*`/`Atomic*` name mutable state (corollaries
            # 1 and 2); `x = v`, `x++`, `.add(`... are the writes. `=>` never appears in
            # kotlin but `==`/`===` do; a trailing-comma line is a named argument.
            r"(?:^|[;{}])[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|(?:!!)?\[[^\]\n]{0,80}\]|(?:\?|!!)\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*"
            r"[ \t]*(?:[-+*/%])?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            # #11125: a plain `=` after `->`, `else` or a closing paren (`if (a) total = 0`). A lowercase target keeps a
            # function type's default (`(Int) -> Unit = {}`) out.
            r"|(?:->|\)|\belse\b)[ \t]*[a-z_]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|(?:!!)?\[[^\]\n]{0,80}\]|(?:\?|!!)\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*[ \t]*=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            # #11125: a compound assignment is a write wherever it stands (`if (x) total += n`, `-> it += 1`).
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:[-+*/%])=(?![=>])"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[" + ID_START + r"(*]"
            # #11125: the stdlib's in-place mutators; `sorted` / `reversed` return copies and are not listed. A trailing
            # lambda (`list.removeAll { }`) opens the call with `{`, only straight after a receiver.
            r"|\.(?:add|addAll|addFirst|addLast|remove|removeAt|removeAll|removeFirst|removeLast|retainAll|put|putAll|set"
            r"|clear|sort|sortBy|sortByDescending|sortDescending|reverse|shuffle|push|pop|offer|poll|update|getAndSet"
            r"|compareAndSet|incrementAndGet|decrementAndGet|getAndIncrement|getAndAdd|addAndGet)\s*\("
            r"|(?<=[" + ID_CONTINUE + r")\]])\.(?:removeAll|retainAll|sortBy|sortByDescending|update)[ \t]*\{",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(
            commented_keyword_statement("val|var|fun|class|interface|object|if|when|for|return|import", block=False)
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: pair `/**` with its closing `*/` into one bounded
        # (0,15000 chars) non-greedy span so a KDoc block counts once, not
        # once per tag inside it (the #2658 shape). Bare tags stay last so a
        # tag outside any doc block still counts.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@param|@return|@property|@receiver|@constructor|@throws|@see|@since"
        ),
        # 14. test (Testing & Assertions)
        # #10807: framework imports (one hit per import line, C4 / #9623), JUnit 4/5 + Mockito + MockK annotations,
        # and Mockito named outside imports. Backtick test functions (`fun `...`()`) are not matched separately because
        # every JUnit/kotlin.test case already carries `@Test` (51/51 in crucible) and unannotated backtick names are
        # Java-keyword escapes (`fun `is`()`).
        "test": re.compile(
            r"(?m:^[ \t]*import[ \t]+(?:org\.junit|org\.mockito|io\.mockk|io\.kotest|kotlin\.test"
            r"|kotlinx\.coroutines\.test|org\.assertj|com\.google\.common\.truth|org\.hamcrest"
            r"|org\.robolectric|org\.spekframework)\b[^\n]{0,300})"
            r"|@(?:Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate"
            r"|Before|After|BeforeEach|AfterEach|BeforeClass|AfterClass|BeforeAll|AfterAll|BeforeTest|AfterTest"
            r"|Mock|InjectMocks|Spy|Captor|MockK|RelaxedMockK|SpyK|InjectMockKs|MockkBean|SpykBean"
            r"|Nested|DisplayName|ExtendWith|RunWith|TestInstance)\b"
            r"|\bMockito\b"
            # Owner ruling 2026-12-28 (#12170): the bare `assert(` is the stdlib's runtime assertion, safety's (C1); a framework
            # assertion has a longer name (`assertEquals(`, `assertFailsWith<E> {`, `assertIs<T>(`). kotlin.test's `fail(` is a
            # site (not a member `.fail(`), as MockK's `mockk<T>(`, `verify(exactly = 1) {`, mockito-kotlin's bare `verify(mock)`
            # and coroutines-test's `runTest {`.
            r"|\b(?:assert[A-Za-z0-9_]{1,40}|mockk|spyk|mockkObject|mockkStatic)[ \t]*(?:<[^<>\n]{1,80}>[ \t]*)?[({]|\btest[ \t]*\("
            r"|(?<![\w.])(?:fail|verify)[ \t]*\("
            r"|\b(?:shouldBe|shouldNotBe)\b"
            r"|\b(?:every|coEvery|verify|coVerify|runTest)[ \t]*(?:\([^()\n]{0,200}\)[ \t]*)?\{"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #12170: the call that starts, schedules or awaits work. A type (`Flow<T>`, `Deferred<T>`), a dispatcher's name and a
            # `Mutex` (sync_locks') do none of it.
            r"\bsuspend\b|(?<!fun )\b(?:launch|async|runBlocking|withContext|coroutineScope|supervisorScope)\b[ \t]*(?:<[^<>\n]{1,80}>[ \t]*)?[({]"
            r"|\bCoroutineScope[ \t]*\(|\.await[ \t]*\([ \t]*\)|\.?\b(?:awaitAll|joinAll|launchIn)[ \t]*\(|(?<![\w.])yield[ \t]*\([ \t]*\)"
            r"|(?<![\w.])(?<!fun )(?:thread|Thread)[ \t]*[({]|\bThread\.(?:startVirtualThread|ofVirtual|ofPlatform)\b"
            r"|\.(?:submit|execute)[ \t]*\{|(?:[eE]xecutor|[pP]ool)\w{0,20}\.(?:submit|execute)[ \t]*\("
            r"|\.(?:invokeAll|invokeAny|schedule|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\("
            r"|\bCompletableFuture\.(?:(?:run|supply)Async|allOf|anyOf)\b|(?<![\w.])(?:fixedRateTimer|timer)[ \t]*\(|(?<![\w.])select[ \t]*(?:<[^<>\n]{1,80}>[ \t]*)?\{|\.parallelStream[ \t]*\(|"
            + _TIMER_CALLS
            + r"|(?:(?:[tT]hread|[wW]orker|[jJ]ob)\w{0,20}|\b(?:t|th|thr)\d?)\.(?:start|join)[ \t]*\([ \t]*\)"
        ),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(
            r"@Composable|\bModifier\b|\b(Column|Row|Box|Text|Image|Button|Scaffold|LazyColumn|LazyRow|Surface|remember|mutableStateOf|findViewById|View|Activity|Fragment)\b"
            # #12170: Compose's effects and the rest of its common components, as calls.
            r"|(?<!fun )(?<![\w.])(?:LaunchedEffect|DisposableEffect|SideEffect|rememberSaveable|rememberCoroutineScope"
            r"|TextField|OutlinedTextField|BasicTextField|Card|Icon|IconButton|TextButton|OutlinedButton|FloatingActionButton"
            r"|Spacer|HorizontalDivider|Divider|TopAppBar|AlertDialog|Checkbox|RadioButton|LinearProgressIndicator"
            r"|CircularProgressIndicator|LazyVerticalGrid|NavHost)[ \t]*[({]"
            # #12170: Android views.
            r"|(?<!fun )(?<![\w.])setContent(?:View[ \t]*\(|[ \t]*\{)|\.inflate[ \t]*\([ \t]*(?:R\.layout\.|layoutInflater\b)"
            r"|\bLayoutInflater\.from[ \t]*\(|\b(?:Toast\.makeText|Snackbar\.make)[ \t]*\("
            r"|(?:\b[bB]inding\.\w{1,60}|[lL]abel|[bB]utton|[bB]tn|[tT]extView|[tT]itleView|[eE]ditText|\btv\w{0,40})"
            r"\.(?:text|visibility|isVisible|isEnabled|hint)[ \t]*=(?!=)"
            # #12170: Swing on the JVM (no `new` in Kotlin), and the DOM through kotlinx.browser.
            r"|(?<![\w.])(?:JFrame|JPanel|JOptionPane\.show\w{1,40}|" + _SWING_WIDGETS + r")[ \t]*\("
            r"|\bdocument\.(?:getElementById|getElementsBy\w{1,20}|querySelector(?:All)?|createElement)[ \t]*\("
            r"|\.(?:appendChild|insertBefore|removeChild|querySelector(?:All)?)[ \t]*\(|\.(?:innerHTML|textContent)[ \t]*=(?!=)"
            # #12206: Compose's state holders, and the Android view tree, properties, list refresh, fragments and dialogs.
            r"|(?<!fun )(?<![\w.])remember(?:NavController|[A-Z]\w{0,40}State)[ \t]*\("
            r"|\b(?:derivedStateOf|mutableStateListOf|mutableStateMapOf|mutable(?:Int|Long|Float|Double)StateOf|produceState)\b"
            r"|\.collectAsState(?:WithLifecycle)?[ \t]*\("
            r"|\.(?:addView|removeView|removeViewAt|removeAllViews|setImageResource|setImageBitmap)[ \t]*\("
            r"|(?:[lL]abel|[bB]utton|[bB]tn|[tT]extView|[tT]itleView|[eE]ditText|\btv\w{0,40})\.set(?:Text|Hint)[ \t]*\("
            r"|\.notify(?:DataSetChanged|Item\w{0,20})[ \t]*\("
            r"|\b(?:supportFragmentManager|childFragmentManager|parentFragmentManager)\.(?:beginTransaction|popBackStack|commit)\b"
            r"|\b(?:AlertDialog\.Builder|MaterialAlertDialogBuilder)[ \t]*\("
        ),
        # 17. closures (Closures / Anonymous Functions)
        # OPTIMIZED: Removed overlapping whitespace quantifiers to fix ReDoS.
        # #9330: a lambda opens at its `{` whether or not it names a parameter. Three forms, one alternation:
        #   1. `{ x ->` / `{ a, b ->` (explicit parameters). A `when` branch (`{ is T ->`, `{ else ->`) is not a lambda.
        #   2. a trailing lambda handed to a bare callee: `runBlocking {`, `.also {`, `lazy {`, `run<T> {`.
        #   3. a trailing lambda after a call's argument list: `synchronized(this) {`, `check(ok) {`, `with(x) {`.
        #   Forms 2 and 3 apply only on a line that is not a declaration or control-flow header: no `class`, `interface`,
        #   `object`, `if`, `for`, `while`, `when`, `catch`, `try`, `else`, `init`, `constructor` ...; no `fun` whose `{` is its
        #   own body (a `fun f() = run {` keeps its lambda); and not a `)` / `:` line (the tail of a multi-line header).
        # Every quantifier is bounded, so a long line stays linear.
        "closures": re.compile(
            r"\{[ \t\n]*(?!(?:is|in|else)[ \t\n])[" + ID_START + r"][" + ID_CONTINUE + r" \t\n:<>,.?]{0,150}?->"
            r"|^(?![ \t]*[):])"
            r"(?![^\n]{0,300}?\b(?:class|interface|object|enum|init|constructor|catch|when|if|for|while|else|do|try|finally|get|set)\b)"
            r"(?![^\n]{0,300}?\bfun\b[^=\n{]{0,300}\{)"
            r"[^\n{}]{0,300}?(?:(?<!["
            + ID_CONTINUE
            + r":,<>?])["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,100}(?:<[^<>\n{}]{0,100}>)?|\))[ \t]*\{",
            re.MULTILINE,
        ),
        # 18. globals (Global / Shared State)
        # BUG FIX (#2673): The single indented `val` alternative couldn't tell a
        # `companion object { const val LIMIT = 5 }` (a real global) from a
        # function-local `val TIMEOUT = 3000` (a false positive). Kotlin permits
        # `const val` only at top level or on an object/companion object member --
        # a compile error elsewhere -- so `const val` is a global at any
        # indentation, while a bare `val` is a global only at true column-0.
        "globals": re.compile(
            # #2858 contract corollary 3: the NAMED object declaration is the global
            # (a singleton); `object : Runnable {` is an anonymous object expression.
            r"\bobject[ \t]+[" + ID_START + r"`]|\bcompanion[ \t]+object\b"
            r"|^[ \t]*const[ \t]+val\s+[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*="
            r"|^(?![ \t])(?:const[ \t]+)?val\s+[A-Z_0-9]+[ \t]*=",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        # OPTIMIZED: Bounded arguments.
        # #12132: an `@` glued to a word is a label (`return@forEach`, `this@Outer`), not an annotation.
        "decorators": re.compile(
            r"(?<!["
            + ID_CONTINUE
            + r"])@["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*(?:\([^)\{]{0,300}\))?"
        ),
        # 20. generics (Generics / Type Parameters)
        # Prevented catastrophic backtracking across newlines.
        # #3641: possessive blanks around the optional variance word: linear, same matches
        "generics": re.compile(r"<\s*+(?:in|out)?\s*+[A-Z][^>\n]{0,100}>|\breified\b|\bwhere\b"),
        # 21. comprehensions (Iterators / Comprehensions)
        # Functional collection transformations.
        "comprehensions": re.compile(
            r"\.(?:map|mapNotNull|filter|filterNot|reduce|fold|flatMap|zip|associate|groupBy|forEach|any|all|none|find)\b"
            # #12170: their indexed, keyed and accumulating siblings and the aggregates (ruling 2026-12-28), as calls
            r"|\.(?:mapIndexed|mapIndexedNotNull|mapValues|mapKeys|mapTo|mapNotNullTo|filterIndexed|filterNotNull|filterIsInstance"
            r"|filterKeys|filterValues|filterTo|flatMapIndexed|flatMapTo|forEachIndexed|onEach|foldIndexed|foldRight"
            r"|reduceOrNull|reduceIndexed|runningFold|runningReduce|scan|associateBy|associateWith|associateTo|groupingBy|partition"
            r"|sumOf|maxOf|minOf|maxByOrNull|minByOrNull|firstNotNullOf|takeWhile|dropWhile)"
            r"(?:<[^<>\n]{1,60}>)?[ \t]*[({]|\.(?:average|sum)\(\)"
            # #12207: the `To`, indexed, right-hand and `OrNull` siblings
            r"|\.(?:mapKeysTo|mapValuesTo|mapIndexedTo|mapIndexedNotNullTo|filterNotTo|filterNotNullTo|filterIsInstanceTo"
            r"|filterIndexedTo|flatMapIndexedTo|associateByTo|associateWithTo|groupByTo|foldTo|foldRightIndexed|reduceTo"
            r"|reduceRight|reduceRightOrNull|reduceRightIndexed|reduceRightIndexedOrNull|reduceIndexedOrNull|scanIndexed"
            r"|runningFoldIndexed|runningReduceIndexed|onEachIndexed|maxWith|maxWithOrNull|minWith|minWithOrNull|maxOfOrNull"
            r"|minOfOrNull|maxOfWith|minOfWith|maxOfWithOrNull|minOfWithOrNull|firstNotNullOfOrNull|sumBy|sumByDouble|aggregate"
            r"|aggregateTo|zipWithNext|takeLastWhile|dropLastWhile)(?:<[^<>\n]{1,60}>)?[ \t]*[({]"
            r"|\.(?:maxOrNull|minOrNull|eachCount)\(\)"
            # a search or count is a site with a function (`first()` is an element access)
            r"|\.(?:count|first|firstOrNull|last|lastOrNull|single|singleOrNull|indexOfFirst|indexOfLast|findLast|distinctBy"
            r"|maxBy|minBy)(?:[ \t]*\{|\([ \t]*(?:\{|[\w.]{0,60}::))"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): a `kotlin.math` / `Math` / `StrictMath` member but the utilities (abs, round,
        # floor, ceil, truncate, min, max: sites in no language), a bare kotlin.math function in its call form (not `fun log(`,
        # not `logger.log(`), the `.pow(` extension, the number and random types, multik (`mk.`) and the JVM libraries.
        "scientific": re.compile(
            r"(?:\bkotlin\.math\.|\bjava\.lang\.Math\.|(?<![\w.$])(?:Math|StrictMath|FastMath)\.)"
            r"(?!(?:abs|absExact|absoluteValue|round|rint|roundToInt|roundToLong|floor|ceil|truncate|min|max)\b)[A-Za-z_]"
            r"|"
            + bare_math_call(
                r"sqrt|cbrt|exp|expm1|ln|ln1p|log|log2|log10|sin|cos|tan|asin|acos|atan|atan2|sinh|cosh|tanh|asinh|acosh|atanh|hypot"
            )
            + r"|\.pow[ \t]*\(|\b(?:BigDecimal|BigInteger|Random\.|SecureRandom)\b"
            r"|\bmk\.(?:ndarray|zeros|ones|identity|linalg|math|stat|d[1-4n]array|arange|linspace|rand)\b|"
            + _JVM_SCIENTIFIC_LIBS
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Reflection and optimization hooks.
        # #12170: compile-time and interop markers (`inline`, `tailrec`, `@JvmStatic`) are not sites (owner ruling 2026-12-26).
        "reflection_metaprogramming": re.compile(
            r"::class\b|\bjavaClass\b|\bClass\.forName[ \t]*\(|\bProxy\.newProxyInstance[ \t]*\(|\b(?:[mM]ethod|\w{1,30}Method)\.invoke[ \t]*\("
            r"|\.(?:getDeclared\w{1,20}|getMethods?|getFields?|getConstructors?|getAnnotation\w{0,10}|newInstance|setAccessible|callBy|createInstance|findAnnotation\w{0,10}|isSubclassOf|loadClass)[ \t]*(?:<[^<>\n]{1,60}>)?[ \t]*\("
            r"|\.(?:isAccessible|primaryConstructor|declared(?:Member\w{0,20}|Functions|Methods|Fields|Constructors)|member(?:Properties|Functions|ExtensionFunctions)|java(?:Method|Field|Getter|Constructor))\b"
            r"|\b\w{0,30}[cC]lass\.(?:annotations|constructors|members|supertypes|superclasses)\b|(?<!\w)(?:f|field|\w{1,30}(?<![tT]ext)Field)\.[ \t]*(?:set|get)[ \t]*\("
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(r"^[ \t]*import\s+(?:static[ \t]+)?[\w.]+;?", re.M),
        "_dependency_capture": re.compile(
            r"^[ \t]*import[ \t\n]+(?:static[ \t\n]+)?((?:[\w.*]|`[^`\n]{1,200}`)+)", re.M
        ),
        # #3660: the top-level PROPERTIES a file declares, for `import a.b.name` of a
        # property (#3596 indexes functions and classes only). Unindented only (a
        # member is indented), any receiver (`val KmConstructor.isPrimary`,
        # `val KmType?.simpleName`, `val <T> List<T>.head`), annotations and
        # modifiers first -- never `private`, which no other file can import. Group 1
        # is the name. Bounded; the receiver's `[\w.]` run ends at the name's `.`.
        # #10715: also a top-level `fun` whose name is backticked: its unit is not named after it.
        "_declaration_capture": re.compile(
            r"^(?:@[\w.:]{1,120}(?:\([^)\n]{0,200}\))?[ \t]+"
            r"|(?:public|internal|protected|const|inline|expect|actual|lateinit|external|suspend|operator|infix|tailrec)"
            r"[ \t]+){0,8}"
            r"(?:va[lr]|typealias|fun(?=[^(=\n]{0,200}`))[ \t]+(?:<[^>\n]{1,100}>[ \t]*)?"
            r"(?:[" + ID_START + r"][" + ID_CONTINUE + r".]{0,120}(?:<[^\n=:]{0,120}>)?\??\.)?"
            r"`?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,127})`?(?=[ \t]*(?:[:=(]|by\b|get\b|<[^=\n]{1,100}>[ \t]*=|$))",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `@since` is a version tag, `Copyright:` a notice -- neither is ownership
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
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # #12170: Thymeleaf's engine, FreeMarker, and a named template file, as java counts them.
        "ssr_boundaries": re.compile(
            r"\b(ApplicationCall|call\.respond|call\.respondText|call\.respondHtml|ServerResponse|ModelAndView)\b"
            r"|\b\w{0,40}[tT]emplateEngine\.process[ \t]*\(|\.getTemplate[ \t]*\([^()\n]{0,120}\)\.process[ \t]*\("
            r"|\.render[ \t]*\([ \t]*\"[^\"\n]{1,120}\.(?:html?|xhtml|jinja2?|j2|tera|hbs|mustache|ftlh?|kte|jte|stencil|leaf|tmpl|tpl)\""
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # BUG FIX: required a literal `(`, but Kotlin's idiomatic
        # SAM-conversion trailing-lambda form (`flow.collect { value ->
        # ... }`, omitting the parens entirely) is the dominant
        # real-world style for Flow collectors -- more common than the
        # parenthesized form. Widened to accept either `(` or `{`.
        # #12196: publish / emit calls, bus and flow construction, broker clients, readiness waits. A bare type name
        # (`LiveData<T>`, `: Observer`) is no site. `.send(` is read only on a producer / template name: a coroutine
        # channel send is a queue.
        "events": re.compile(
            r"\.onNext\s*[\(\{]"
            r"|\.[ \t]*(?:publish|publishEvent|basicPublish|convertAndSend|dispatchEvent|sendBroadcast|sendOrderedBroadcast|postValue"
            r"|notifyObservers|emit|tryEmit\w{0,20}|emitNext|emitComplete|emitError|fire(?!And)[A-Z]\w{0,60})[ \t]*\("
            r"|(?<![\w.])(?<!\bfun )emit[ \t]*\("
            r"|\b\w{0,40}[Bb]us\.[ \t]*post[ \t]*\(|\bEventBus\.getDefault\(\)\.post(?:Sticky)?[ \t]*\("
            r"|\b(?:\w{0,40}Publisher|publisher)\.[ \t]*(?:submit|offer)[ \t]*\("
            r"|\b(?:\w{0,40}(?:Producer|Template)|producer)\.[ \t]*send[ \t]*\("
            r"|(?<!class )\b(?:SubmissionPublisher|PropertyChangeSupport|VetoableChangeSupport|MutableSharedFlow|BroadcastChannel"
            r"|MutableLiveData|KafkaProducer|KafkaConsumer|MqttClient|MqttAsyncClient|(?:[A-Z]\w{0,60})?(?:EventBus|MessageBus))"
            r"[ \t]*(?:<[^()\n]{0,80}>)?[ \t]{0,4}\("
            r"|\bSinks\.(?:many|one|empty)[ \t]*\(|\bNats\.connect[ \t]*\(|\bPulsarClient\.builder[ \t]*\("
            r"|\b(?:[a-z]\w{0,40}Selector|selector)\.[ \t]*select(?:Now)?[ \t]*\((?![ \t]*\")"
            r"|\.[ \t]*register[ \t]*\([^;{}()\n]{0,80}?(?:\bSelectionKey\.OP_|\b\w{0,40}[sS]elector[ \t]*,)"
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            r"@(?:Inject|Module|Provides|Binds|HiltViewModel|AndroidEntryPoint|Component|Autowired)|(?:koin|get|inject)\(\)"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": None,  # #12095: kotlin has no macro system; `@Suppress` / `@OptIn` are annotations, which `decorators` counts. Stated absence.
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Kotlin/Native cinterop and the JVM FFM / Unsafe address names (as java.py). `CValue` is a struct by value,
        # `alloc` / `memScoped` are memory_alloc's (#11125).
        "pointers": re.compile(
            r"\b(?:CPointer|COpaquePointer|CPointed|CFunction|CValuesRef|CPointerVar(?:Of)?|COpaquePointerVar"
            r"|CArrayPointer|NativePtr|toCPointer|staticCFunction|MemorySegment|MemoryAddress|AddressLayout|SymbolLookup)\b"
            r"|\bValueLayout\.(?:ADDRESS(?:_UNALIGNED)?|OfAddress)\b"
            r"|\b\w{0,30}(?:[Uu]nsafe|UNSAFE)(?:\(\))?\.(?:getAddress|putAddress)[ \t]*\("
            r"|\.(?:ptr|pointed)\b|\.addressOf[ \t]*\("
            # #12170: an address lent or taken: `array.refTo(0)`, `ref.asCPointer()`
            r"|\.(?:refTo|asCPointer|asStableRef|reinterpret<[^()\n]{1,60}>)[ \t]*[(<]"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12170: the Java requests plus Kotlin's sized array constructors (`ByteArray(n)`, `Array(n) { }`, `arrayOfNulls`), sized
        # collections and builders, and `copyOf(n)`.
        # #12208: the platform.posix allocators called by name, `List(n) { }` / `MutableList(n) { }` (a lambda or `::f` is
        # required, and a `:` before it means a declaration), and the cinterop `allocArrayOf` / `allocPointerTo`. `LinkedList`
        # has no capacity constructor; `Vector` counts one literal size only (`Vector(0, 0)` is a user's math type).
        "memory_alloc": re.compile(
            r"\b(?:memScoped|alloc|allocArray|nativeHeap\.alloc)\b|\b(?:allocArrayOf|allocPointerTo)(?=[ \t]*[(<])|"
            r"(?:\bplatform\.posix\.|(?<![\w.])(?<!fun ))"
            r"(?:malloc|calloc|realloc|aligned_alloc|posix_memalign|mmap|strdup|strndup)[ \t]*\(|"
            r"(?<![\w.])(?:Mutable)?List(?:<[^()\n]{1,60}>)?[ \t]*\((?![ \t]*0[ \t]*[,)])"
            r"(?:[^(){}\n:,]|\([^()\n]{0,40}\)){1,80}(?:\)[ \t]*\{|,[ \t]*[\w.]{0,40}::\w)|"
            r"\bVector(?:<[^<>\n]{0,60}>)?[ \t]*\([ \t]*[1-9][\d_]{0,10}[ \t]*\)|"
            + _JVM_MEMORY_ALLOC
            + r"|\b(?:U?(?:Byte|Short|Int|Long)|Float|Double|Boolean|Char)Array[ \t]*\(|\b(?:Array(?:<[^<>\n]{1,60}>)?|arrayOfNulls(?:<[^<>\n]{1,60}>)?)[ \t]*\("
            r"|\b(?:ArrayList|HashMap|HashSet|LinkedHashMap|ArrayDeque|StringBuilder|StringBuffer|PriorityQueue"
            r"|ConcurrentHashMap|ByteArrayOutputStream|"
            + _JVM_MORE_COLLECTIONS
            + r")(?:<[^<>\n]{0,60}>)?[ \t]*\("
            + SIZED_ARG
            + r"|\.[ \t]*copyOf(?:Range)?[ \t]*\("
        ),
        # 37. inline_asm
        "inline_asm": None,  # Usually bridged via C-headers in Native.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            _JVM_TELEMETRY
            + r"|\b(?:Timber|Log|Logger|LoggerFactory)\.(?:i|e|w|d|v|info|error|warn|warning|debug|trace|verbose)\b"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(
            r"\b(?:System\.(?:out|err)\.)?(println|print)\b\s*\("
            # #12170 (ruling 2026-12-27): the console streams' other writers, and the stack dumps, as java
            r"|\bSystem\.(?:out|err)\.(?:printf|format|write|append)\s*\(|\.printStackTrace\((?=[ \t]*(?:\)|System\.))"
            r"|\bThread\.dumpStack\s*\("
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #11123: the match starts at `as`, so a cast written inside a string is dropped by the literal filter (a line-start
            # match began in code). #9425: the `as` of `import a.b.Bar as Baz` is an alias; `_scope_filters` drops it.
            r"\bas\??\s+[" + CAPITAL + r"][" + ID_CONTINUE + r"]*"
            # #12203: the stdlib `to*` conversions, numbers, text and collections (`toByteArray` is below), called or referenced
            r"|(?:\.|(?<=\w)::)to(?:(?:Int|Long|Short|Byte|Double|Float|UInt|ULong|UShort|UByte|BigInteger|BigDecimal)(?:OrNull)?"
            r"|Boolean(?:Strict(?:OrNull)?)?|String|Char|Regex|Pattern|Path|File|Pair|Collection|TypedArray"
            r"|(?:Boolean|Char|Short|Int|Long|Float|Double|UByte|UShort|UInt|ULong)Array"
            r"|(?:Mutable|Hash)?(?:List|Set|Map)|Sorted(?:Set|Map))\b"
            # #12203: text to an enum
            r"|(?<![\w.])enumValueOf[ \t]*(?:<[^<>\n]{0,80}>[ \t]*)?\("
            r"|\b[A-Z]\w{0,80}\.valueOf[ \t]*\("
            # #12203: a collection copy constructor: an argument that is not a capacity or a comparator
            r"|(?<![\w.])(?<!class )(?:ArrayList|LinkedList|ArrayDeque|HashSet|LinkedHashSet|TreeSet|HashMap|LinkedHashMap"
            r"|TreeMap|ConcurrentHashMap|CopyOnWriteArrayList)[ \t]*(?:<[^()\n]{0,80}>[ \t]*)?\([ \t]*(?![ \t\d){\n])"
            r"(?![\w.]{0,60}(?:[sS]ize|[cC]apacity|[cC]ount|[cC]omparator)\b|compare)"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![sS]tream)(?<!\bbaos)(?<!\bbos)(?<!\bout)(?<!\bos)(?<!utput)(?<!uffer)(?<!Writer)(?<!Array)(?<![uU][uU][iI][dD])(?<![cC]hannel)(?<![cC]hannel\(\))(?<!Stream\(\))(?<!\bbody)(?<!\bbody\?)(?<!\bit)(?<!\bthis)\.toByteArray\(\)(?![ \t]*[:={])|\.toByteArray\([ \t]*"
            + CHARSET
            + r"|\.(?:encodeToByteArray|decodeToString)[ \t]*\(|(?<![\w.])String[ \t]*\([ \t]*(?![ \t\")])|"
            + _JVM_BYTES_TEXT
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #9330: `return` is an error return at most, not an abort (#8868); a bare `error(` /
        # `TODO(` call throws, a `.error(` log method does not.
        "panics_and_aborts": re.compile(
            r"\bthrow\b|(?<![\w.])(?:TODO|error|exitProcess)\b[ \t]*[(\"]|\bSystem\.exit\("
            r"|\bRuntime\.getRuntime\(\)\.halt\("
            # #10894 (2026-12-11 ruling): a test framework's unconditional fail (JUnit `Assertions.fail`, `Assert.fail`, `kotlin.test.fail`)
            r"|\b(?:Assert|Assertions)\.fail\b|\bkotlin\.test\.fail\b"
            # #12185: an imported `fail("..")` (a string message: `fail(msg)` may be a local function), the qualified
            # stdlib spellings, and the JVM / Android process exits.
            r"|(?<![\w.])fail[ \t]*(?:<(?:[^<>()\n]|<[^<>()\n]{0,40}>){1,80}>[ \t]*)?\([ \t\n]{0,40}\""
            # #12185: `fail()` / `fail(message)` count only when the file imports `fail` (`imported_ending_call`)
            r"|(?<![\w.])fail[ \t]*(?:<(?:[^<>()\n]|<[^<>()\n]{0,40}>){1,80}>[ \t]*)?\("
            r"|\bkotlin\.(?:system\.exitProcess|error)[ \t]*\("
            r"|\bRuntime\.getRuntime\(\)\.exit\("
            r"|\bProcess\.killProcess[ \t]*\([ \t]*(?:android\.os\.)?Process\.myPid\(\)"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #12170: `delay` is the call, not a name; `yield()` hands the thread over without a delay and is concurrency's (go's Gosched, #9814).
        # The timed forms of java.util.concurrent, as java counts them, and kotlin.concurrent's timers.
        "thread_sleeps": re.compile(
            r"(?<![.\w])(?<!fun )delay[ \t]*\(|\bThread\.sleep\b|\bTimeUnit\.[A-Z_]+\.sleep[ \t]*\("
            r"|\.(?:await|awaitTermination|tryAcquire|tryLock|poll|offer|waitFor|get|delay)[ \t]*\("
            r"(?:[^()\n;]|\([^()\n]{0,80}\)){1,200}?,"
            r"[ \t]*(?:\w+\.)?(?:TimeUnit\.[A-Z_]+|unit|(?:NANO|MICRO|MILLI)?SECONDS|MINUTES|HOURS|DAYS)[ \t]*\)"
            r"|\bLockSupport\.park(?:Nanos|Until)[ \t]*\(|\.(?:join|wait)[ \t]*\([ \t]*(?:\d|\w{0,30}[tT]imeout\w{0,30}[ \t]*\))"
            # #12197: the limit of a coroutine or a block, Android's and Reactor's sleeps and deferrals
            r"|(?<![\w.])(?<!fun )(?:withTimeout|withTimeoutOrNull)[ \t]*(?:<[^<>\n]{1,80}>[ \t]*)?\("
            r"|(?<![\w.])(?<!fun )onTimeout[ \t]*\([ \t]*[\w]|\bSystemClock\.sleep[ \t]*\(|(?<![.\w])(?<!fun )sleep[ \t]*\([ \t]*\d"
            r"|\.(?:awaitNanos|awaitUntil|timedJoin|timedWait)[ \t]*\(|\.delay(?:Element|Elements|Subscription)[ \t]*\("
            r"|\bMono\.delay[ \t]*\(|\.(?:block|blockFirst|blockLast)[ \t]*\([ \t]*Duration\.|"
            + _TIMER_CALLS
            + r"|\.(?:schedule|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\((?!\))"
            r"|(?<![.\w])(?<!fun )(?:fixedRateTimer[ \t]*\(|timer[ \t]*\([^()\n]{0,120}?\bperiod[ \t]*=)"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #9330: Kotlin's bitwise operators are the infix functions `and` / `or` as well.
        "bitwise_ops": re.compile(
            r"\.(?:shl|shr|ushr|and|or|xor|inv)\(|(?<![.\w])(?:shl|shr|ushr|xor|and|or)\b(?![ \t]*[(:,=)])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: calls and lambda regions, not the names `Mutex` / `lock` or a lock being created. `.await()` is also a Deferred's
            # (`concurrency`), so it needs a latch, condition or barrier's name.
            r"\bsynchronized[ \t]*\(|@Synchronized\b|\.[ \t]*(?:withLock|withPermit|withReentrantLock)[ \t]*[({]|(?:[lL]ock|[rR][wW])\w{0,40}\.[ \t]*(?:read|write)[ \t]*\{"
            + r"|(?:[sS]em(?:aphore)?|[pP]ermit|[lL]imiter|[mM]utex)\w{0,40}\.[ \t]*release[ \t]*\(|(?:[lL]atch|[cC]ond(?:ition)?|[bB]arrier)\w{0,40}\.[ \t]*await[ \t]*\("
            + r"|"
            + _JVM_SYNC_CALLS
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            r"\bconst\b(?=[ \t]+val\b)"
        ),  # #2772 C1: `val` is kotlin's ordinary binding; `const val` is the added compile-time lock
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: `use {` / `useLines {` and `finally {` open a teardown region (a trailing lambda has no paren); deleting a file and
            # disconnecting release what they name. `fun close()` declares (contract C1).
            r"(?<!fun )\b(?:close|dispose|shutdown|use|cleanup)\b\s*\(|\bnativeHeap\.free\b|\.[ \t]*(?:use|useLines)[ \t]*\{|\bfinally[ \t\n]*\{"
            r"|\.[ \t]*(?:delete|recycle)[ \t]*\([ \t]*\)|\.[ \t]*(?:deleteRecursively|deleteIfExists|deleteOnExit|disconnect|shutdownNow|shutdownInput|shutdownOutput|useLines)[ \t]*\("
            r"|(?:[iI]n|[dD]e)flater\w{0,40}\.end[ \t]*\(|\bFiles\.delete[ \t]*\(|(?:[tT]imer|[sS]ubscription)\w{0,40}\??\.[ \t]*(?:cancel|unsubscribe)[ \t]*\("
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(private|protected|internal)\b"),
        # 48. listeners (Event Listeners / Observers)
        # BUG FIX: required a literal `(`, but the idiomatic Kotlin
        # SAM-conversion trailing-lambda form (`button.setOnClickListener
        # { ... }`, omitting the parens entirely) is the dominant
        # real-world style for Android/Compose listeners. Widened to
        # accept either `(` or `{`.
        "listeners": re.compile(
            r"\.(?:collect|observe|subscribe|on(?!(?:Success|Failure)\b)["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|set["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*Listener)\s*[\(\{]"
            + _JVM_LISTENER_CALLS
            # #12170: Android and Beans registrations, an event bus, and the listener annotations
            + r"|\.(?:add\w{0,50}Listener|registerOn\w{1,50}Listener|registerReceiver|addObserver|observeForever)[ \t]*[({]"
            r"|\b\w{0,30}[Bb]us(?:\.getDefault\(\))?\.register[ \t]*\(|@(?:Kafka|Rabbit|Event|Jms)Listener\b"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(
            r"@(?:Ignore|Disabled)|test\.skip\("
            + _JVM_TEST_SKIPS
            # #11121's JUnit assumptions, as in Java; Kotest's `x` forms and its `enabled` switch
            + r"|\bassume(?:True|False|That|NotNull|NoException)[ \t]{0,20}\("
            r"|(?<![\w.])x(?:test|it|describe|context|should|feature|scenario|given|expect)[ \t]*\("
            r"|\.config[ \t]*\([^()\n]{0,200}\benabled[ \t]*=[ \t]*false\b"
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Kotlin Specifics) ---
        # auth_middleware (#3004): Spring's method-security annotations, Ktor's
        # Authentication plugin install and authenticate route block (guarded
        # against its own `fun authenticate` definition), and route
        # authorization.
        "auth_middleware": re.compile(
            r"@(?:PreAuthorize|PostAuthorize|Secured|RolesAllowed)\("
            r"|\binstall\(Authentication\)"
            r"|\.authorizeHttpRequests\b"
            r"|(?<!fun )\bauthenticate[ \t]*[({]"
            # #12170: the JVM forms java counts: JAAS, SASL and GSS-API, the permission check, Spring's password check and filter registration,
            # the servlet's login, and a GRANT / REVOKE statement run from code.
            r"|\bLoginContext\(|\.checkPermission\("
            r"|\b(?:\w{0,40}L|l)oginContext\.log(?:in|out)\(|\bSubject\.(?:doAs|doAsPrivileged|callAs)\("
            r"|\.evaluateResponse\(|\.(?:accept|init)SecContext\("
            r"|\b\w{0,40}[eE]ncoder\.matches\("
            r"|\b(?:req|request|httpRequest|httpServletRequest)\.(?:login|logout|isUserInRole)\("
            r"|\.addFilter(?:Before|After|At)?\([^;\n]{0,160}?Auth"
            r"|\b(?:execute|executeUpdate|prepareStatement|update)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # BUG FIX: `Gson\(\)` ends on `)` -- shared trailing \b never
        # fired. Never matched.
        # #12209: the Java forms plus kotlinx.serialization by type or by instance (`json.decodeFromString`). The
        # receiver must be a format (`Json`, `cbor`, `protoBuf`, `format`): `Base64.encodeToString` is not one.
        "serialization_parsing": re.compile(
            _JVM_SERIALIZATION
            + r"|\b\w{0,30}(?:[Jj]son|[Cc]bor|[Pp]roto[Bb]uf|[Yy]aml|[Ff]ormat)\.(?:decodeFrom|encodeTo|parseTo)\w{1,30}\b"
            r"|\bMoshi\b|\bGson\(\)"
        ),
        # BUG FIX: `Regex\(\)` required LITERALLY EMPTY parens, but
        # Kotlin's `Regex` class has no zero-arg constructor -- real
        # usage is always `Regex(pattern)`, which never matched even
        # before the `\)` trailing-\b bug is considered. Widened to
        # `Regex\(` (matching the constructor call regardless of its
        # argument). `\.toRegex\(\)` (the real zero-arg extension
        # function on String) keeps its literal empty parens but still
        # needed the same trailing-\b fix as the rest of this sweep.
        # #9330: `.matches(` / `.find(` are collection and string members, not regex sites.
        "regex_execution": re.compile(
            r"\bRegex[.(]|\.toRegex\(|\bPattern\.(?:compile|matches|quote)\(|\.(?:matcher|matchEntire|containsMatchIn)\("
            # #12170: the members collections and strings share, on a receiver named like a regex, and the infix call
            r"|(?:\b[rR]egex|\bregexp|\bpattern|\bREGEX|\bPATTERN|\w(?:Regex|Regexp|Pattern|_REGEX|_PATTERN|_RE))"
            r"\??\.(?:find|findAll|matches|matchAt|matchesAt|split|splitToSequence|replace(?:First)?(?!\([\"']))\("
            r"|[\w)\"][ \t]{1,4}matches[ \t]{1,4}(?:\w{0,60}[rR]egex\b|\w{0,60}REGEX\b)"
        ),
        "time_date_logic": re.compile(
            r"\b(?:System\.(?:currentTimeMillis|nanoTime)|measureTime(?:Millis|Nanos)?|measureNanoTime)\b"
            r"|\b(?:Clock|Instant|Duration|LocalDate|LocalDateTime|LocalTime|ZonedDateTime|OffsetDateTime|Period|ChronoUnit"
            r"|DateTimeFormatter|TimeSource|Calendar|TimeZone|ZoneId)\.\w"
            r"|\b(?:Date|SimpleDateFormat)\("
            r"|\.(?:toNanos|toMillis|toSeconds|toMinutes|toDuration)\b"
            r"|\b\d[\d_]*\.(?:nanoseconds|microseconds|milliseconds|seconds|minutes|hours|days)\b"
        ),
        # BUG FIX: `Intent\(`/`HttpClient\(` both end on `(` (non-word),
        # so the shared trailing \b only fired when a word char
        # immediately followed the paren -- true for the common
        # `Intent(this, Foo::class.java)` form, but never for the
        # zero-argument form (`HttpClient()`), where `)` follows.
        "ipc_rpc_bridges": re.compile(
            r"\b(?:BroadcastReceiver|ProcessBuilder|bindService)\b|\bIntent\(|\bHttpClient\("
            # #12170: the JVM's socket opens and sends, RMI, native bridges and gRPC, as java counts them; Android's Binder call and Flutter's channel.
            r"|(?<![.\w])(?<!class )(?:Socket|ServerSocket|DatagramSocket|MulticastSocket)[ \t]*\("
            r"|\b(?:SocketChannel|ServerSocketChannel|DatagramChannel)\.open[ \t]*\("
            r"|\b(?:socketChannel|datagramChannel)\.(?:write|send)[ \t]*\(|\b(?:socket|\w{0,30}Socket)\.send[ \t]*\("
            r"|\bLocateRegistry\.(?:create|get)Registry[ \t]*\(|\bNaming\.(?:lookup|bind|rebind)[ \t]*\(|\bUnicastRemoteObject\.exportObject[ \t]*\("
            r"|\.downcallHandle[ \t]*\(|\.upcallStub[ \t]*\(|\bNative\.load(?:Library)?[ \t]*\(|\bSystem\.load(?:Library)?[ \t]*\("
            r"|\b(?:ManagedChannelBuilder|NettyChannelBuilder|OkHttpChannelBuilder)\.for(?:Address|Target)[ \t]*\("
            r"|\b(?:NettyServerBuilder|ServerBuilder)\.for(?:Port|Address)[ \t]*\("
            r"|\b\w{0,30}[bB]inder\.transact[ \t]*\(|(?<!class )\bMethodChannel[ \t]*\(|\b(?:\w{0,40}C|c)hannel\??\.invokeMethod[ \t]*\("
            # #12204: a JNI declaration (ruling 2026-12-29), Ktor's socket builder, a qualified or local socket, a coroutine gRPC stub.
            r"|\bexternal[ \t]+(?:(?:override|suspend|inline|operator|infix)[ \t]+){0,3}fun\b|\baSocket[ \t]*\("
            r"|\bjava\.net\.(?:Socket|ServerSocket|DatagramSocket|MulticastSocket)[ \t]*\("
            r"|(?<![.\w])(?<!class )Local(?:Server)?Socket[ \t]*\(|GrpcKt\.\w{1,60}CoroutineStub[ \t]*\("
            r"|" + _JVM_BRIDGE_CALLS
        ),
        # system_config_mutation (#3084): contract-level absence. JVM app layer;
        # same reasoning as java -- no host-config primitive of its own.
        "system_config_mutation": None,
    },
}
