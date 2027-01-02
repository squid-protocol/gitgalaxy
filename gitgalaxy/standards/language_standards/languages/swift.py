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
    CALLS_OUT_SWIFT,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    bare_math_call,
    commented_keyword_statement,
)
from .._tree_and_bytes import SETID_CALL, SETID_OCTAL
from .c import _C_MATH_FUNCS, _C_SYNC_CALLS

# #12197: timer calls are both thread_sleeps and concurrency (ruling 2026-12-11), so both rules read this one list.
_TIMER_CALLS = (
    r"\bTimer[ \t]*\([ \t]*(?:timeInterval|fire):|\bCFRunLoopTimerCreate(?:WithHandler)?[ \t]*\("
    r"|\.schedule(?:Repeated)?(?:Async)?Task[ \t]*\("
)

# Switch `case` patterns (`case .doNotRetryWithError(let err):`, `case let .resumeData(d):`)
# bind associated values rather than invoking calls (C3); `where` guard expressions keep their calls.
_SWIFT_CASE_PATTERN = re.compile(
    r"^[ \t]*case\b(?P<pat>(?:(?!\bwhere\b)[^:\n]){1,300})(?=:|\bwhere\b)",
    re.M,
)
# Control-flow & declaration lines ending in `{` (`if let x = a.b {`, `switch req.downloadable {`,
# `for x in map.requests {`, `func f() -> A.B {`, `guard ... else {`): the `{` opens a block,
# never a trailing closure on the preceding dotted property. Replacing only the `{` keeps calls
# inside the condition intact at the exact same length.
_SWIFT_BLOCK_HEADER_BRACE = re.compile(
    r"^([ \t]*(?:\}[ \t]*)?(?:\w+:[ \t]*)?(?:(?:public|private|internal|fileprivate|open|static|class|final|override|mutating|nonmutating|async|convenience|required|indirect|@[\w.]+)[ \t]+){0,6}\b(?:func|init|subscript|if|else[ \t]+if|while|switch|for|guard|catch|class|struct|enum|extension|protocol|actor|precedencegroup)\b[^\n{]{0,400})\{",
    re.M,
)
# #10709: a computed property's type before its `{` (`var body: some View {`, `let id: ID {`) is a declaration, not a
# trailing closure; an initial value (`let v = make {`) has an `=` and keeps its call.
# A return type on a continuation line (`) async throws -> Widget {`) ends a signature, never a call.
_SWIFT_RETURN_TYPE_BRACE = re.compile(r"^([^\n{]*->[^\n{=]{1,200})\{", re.M)
_SWIFT_COMPUTED_PROPERTY_BRACE = re.compile(
    r"^([ \t]*(?:(?:public|private|internal|fileprivate|open|static|class|final|override|lazy|@[\w.]+)[ \t]+){0,6}(?:var|let)\b[^\n{=]{0,300})\{",
    re.M,
)
# Multi-line `if let ..., !cookies.isEmpty {` continuation lines where a `,`-joined condition or
# `!expr.prop {` ends with a block `{` (and does not assign `= a.b {`).
_SWIFT_COND_CONT_BRACE = re.compile(
    r"^([ \t]*(?:let\b[^\n={]{1,200},|!)[^\n{]{0,200})\{",
    re.M,
)


# #12187: `#` forms that are the language's own syntax, not macro expansions (C2): a `#if` condition line (`os(..)`,
# `canImport(..)`), and the built-in expressions with their parentheses (`#selector(f(_:))` names `f`, calls nothing).
_SWIFT_POUND_KEYWORD = re.compile(
    r"^[ \t]*+#(?:if|elseif)\b[^\n]*"
    r"|#(?:available|unavailable|selector|keyPath|colorLiteral|fileLiteral|imageLiteral|sourceLocation|warning|error)"
    r"\b[ \t]*+\((?:[^()]|\((?:[^()]|\([^()]{0,200}\)){0,200}\)){0,400}\)",
    re.M,
)


def _blank_swift_patterns(text: str) -> str:
    def _blank(m: "re.Match[str]") -> str:
        raw = m.group(0)
        lo, hi = m.start("pat") - m.start(), m.end("pat") - m.start()
        return raw[:lo] + " " * (hi - lo) + raw[hi:]

    text = _SWIFT_POUND_KEYWORD.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)
    text = _SWIFT_CASE_PATTERN.sub(_blank, text)
    text = _SWIFT_BLOCK_HEADER_BRACE.sub(r"\1 ", text)
    text = _SWIFT_COMPUTED_PROPERTY_BRACE.sub(r"\1 ", text)
    text = _SWIFT_RETURN_TYPE_BRACE.sub(r"\1 ", text)
    return _SWIFT_COND_CONT_BRACE.sub(r"\1 ", text)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Swift 6.2 / iOS 18+ / Strict Concurrency, Macros & Swift Testing",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard sources and module interface declarations.
    "raw_directive_rules": {
        "safety_bypasses": re.compile(
            r"(?P<hit>(?://|/\*)[ \t]*+swiftlint:disable)[^\n]*"
            r"|\"\"\"(?s:.*?)(?:\"\"\"|\Z)|\"(?:\\(?s:.)|[^\"\\\n])*+\"?|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
        )
    },
    "extensions": [".swift", ".swiftinterface"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Tooling configurations that are secretly pure Swift code.
    "exact_matches": ["Package.swift"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions and package manager lockfiles to resolve ambiguous files in mixed Apple environments.
    "discriminators": [".swift", "Package.resolved", "project.pbxproj"],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for Swift-based scripting and automation.
    "shebangs": ["swift", "swift-sh"],
    # UPGRADED: Maps to Family 2 (Nested C)
    # Rationale: Supports nested block comments (/* /* */ */), necessitating depth-aware stripping
    # rather than standard C-style early termination.
    "lexical_family": "recursive_block",
    # #3798: `import struct Mod.Name` names a declaration in SwiftPM target Mod, not a file
    # (network_risk_sensor.py `_resolve_swift_scoped`).
    "imports_may_name_declaration": True,
    # #11127: parameters, locals and properties name `x`'s class in `x.m()` (core/receiver_types.py)
    "calls_out_receiver_types": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            # #9341: `"~!@#$%^&*"` in a fixture string is text, not a shift or xor.
            "bitwise_ops": "outside_literals",
            "args": "outside_literals",  # #9784
        },
        # Epic #3264 / ledger: `@Name(` is an attribute (C1); dotted trailing closures (`q.async { }`) are calls
        "calls_out": CALLS_OUT_SWIFT,
        "_calls_out_rewrite": _blank_swift_patterns,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "case",
                "let",
                "var",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. Includes modern typed throws (throws(Error)).
        # EXCLUDES throw/rethrows (Error Exits).
        # #2859 (branch contract C3, #2822): a switch `default:` is a decision, but
        # the dotted singleton accessor (`FileManager.default`, `.default`) is not --
        # it is io/events' hit. The `(?<!\.)` guard keeps the switch case and drops
        # the accessor, the mirror of the fix #2858 made on the `globals` side.
        # #8895 (contract: a decision, not a type or a label): the ternary `?` needs
        # whitespace on both sides (a postfix optional `T?` / chain `x?.y` / `try?`
        # does not); `for` is a loop, not an argument label (`(for item:`, `, for x`,
        # `f(for: x)`); `case` is a switch arm only when a depth-0 `:` ends its
        # pattern (an enum `case a, b(x: Int)` has none); `default` only before `:`.
        "branch": re.compile(
            r"\b(if|guard|switch|while|repeat)\b"
            r"|\bcase\b(?=(?:[^\n:()]|\([^\n()]*\))*:)"
            r"|(?<![(,])(?<![(,][ \t])(?<![(,]\n)\bfor\b(?![ \t]*:)"
            r"|(?<!\.)\bdefault\b(?=[ \t]*:)|\}\s*else\b|\?\?|(?<=\s)\?(?=\s)"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks. Bounded negation [^)]* and <[^>]*> to prevent ReDoS.
        "args": re.compile(
            # =====================================================================
            # [ THE ESCAPING CLOSURE SHIELD (SWIFT) ]
            # Swift functions often take escaping closures `(Result<Void, Error>) -> Void`
            # as parameters. The inner `()` breaks the `[^)]*` matcher.
            # FIX: Upgraded horizontal spaces to `[ \t\n]+` to allow vertical jumps,
            # and injected the 1-Level Nesting Trick `(?:[^)(]+|\([^)]*\))*` to safely
            # capture the entire parameter block without ReDoS.
            # =====================================================================
            # RULE 11 FIX (epic #813/#824): the generic-parameter step-over was the flat
            # `<[^>]*>`, truncating at the FIRST `>` and breaking any nested generic bound via
            # a primary associated type constraint (`func foo<T: Collection<Int>>(x: T) {`,
            # Swift 5.7+, mainstream). Widened to the established one-level-nesting idiom.
            # #1209: parameter-list span wrapped in its own capture group
            # in both alternatives (was only reachable via group(0), the
            # whole match including the "func"/name prefix, or for
            # trailing-closure syntax the leading "{"/capture-list) so
            # detector.py's counter isolates just the real parameter text
            # -- the whole-match fallback overcounted every zero/one-arg
            # signature by +1 the same way Python's did (#1199). Name
            # group added to the first alternative too, purely so
            # existing extraction tests keep passing.
            r"\b((?:func|init\??|subscript)[ \t\n]*(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)?)(?:[ \t\n]*<(?:[^<>]|<[^<>]*(?:<[^<>]*>[^<>]*)*>)*>)?[ \t\n]*(\((?:[^)(]|\([^)(]*(?:\([^)]*\)[^)(]*)*\))*\))|\{[ \t\n]*(?:\[[^\]]*\][ \t\n]*)?(\([^)]*\)|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[ \t\n]*,[ \t\n]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*){0,50})?[ \t\n]*in\b",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and let (Immutability).
        "structural_boundaries": re.compile(
            r"\b(break|continue|func|init|subscript|var|struct|class|enum|protocol|extension|actor|macro|import|typealias|associatedtype|mutating|nonmutating|isolated|nonisolated|return|yield|await|inout|try|throws|defer|do)\b|(?<!\blet )(?<!\bvar )(?<!\bfunc )(?<!\bclass )(?<!\bstruct )\b(some|any|consume|borrow|discard)\b|~Copyable"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks. EXCLUDES types/classes. Steps over Concurrency modifiers.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL ATTRIBUTE & GENERICS SHIELD ]
            # Swift allows heavy modifier stacking and disconnected generics.
            # FIX: Upgraded horizontal `[ \t]+` spaces to vertical `[ \t\n]+` across
            # decorators and modifiers, and safely detached the generic stepper
            # `(?:[ \t\n]*<[^>]*>)?` from the function name capture.
            # RULE 11 FIX (epic #813/#824): that generic stepper was flat, truncating at the
            # FIRST `>` and breaking any nested generic bound via a primary associated type
            # constraint (`func foo<T: Collection<Int>>(x: T) {`, Swift 5.7+, mainstream) --
            # same gap as args above. Widened to the established one-level-nesting idiom.
            # =====================================================================
            r"^[ \t]*(?:@[" + ID_CONTINUE + r".]+(?:\([^)]*\))?[ \t\n]*){0,5}"
            r"(?:(?:public|private|fileprivate|internal|open|package|override|final|static|class|mutating|nonmutating|isolated|nonisolated(?:\(unsafe\))?|distributed|required|convenience)[ \t\n]+){0,5}"
            r"(?:func[ \t\n]+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|[=/\-+!*%<>&|^?~]+)(?:[ \t\n]*<(?:[^<>]|<[^<>]*(?:<[^<>]*>[^<>]*)*>)*>)?|(init\??)|(subscript))(?=[ \t\n]*\()",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # #1295: name wrapped in a capture group so the named-entity
        # extractor (detector.py's _CLASS_START_NAMED_EXTRACTION_LANGS)
        # can recover real names instead of flooding class_data with one
        # "Anonymous_Class" phantom per match. The optional dotted chain
        # (`\.[a-zA-Z_]\w*`) keeps a nested type (`struct A.B`) whole.
        # #11122 / contract C5: `extension X` is NOT counted -- it adds to a
        # type declared elsewhere (ABAP IMPLEMENTATION #11499, Objective-C
        # @implementation #11564); the import resolver still reads its name.
        "class_start": re.compile(
            r"^[ \t]*(?:@["
            + ID_CONTINUE
            + r".]+(?:\([^)]*\))?[ \t]*){0,5}(?:(?:public|private|fileprivate|internal|open|package|final|distributed|indirect)[ \t]+){0,5}(?:class|struct|enum|protocol|actor|macro)\s+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # BUG FIX: `try\?`/`as\?` both end on `?` (non-word), so the
        # shared trailing \b could never fire -- whatever follows
        # these operators (a space, then the expression) is never a
        # word character. Neither of Swift's two most common
        # error-softening operators ever matched.
        "safety": re.compile(
            r"\b(?:guard\s+let|if\s+let|guard\s+var|if\s+var|catch|is|Sendable|Result|assert|precondition|Mutex)\b"
            r"|try\?|as\?|@MainActor|\?\?"
            # #12186 (keyword depth V4): optional chaining and subscript (not the type `T?.self`), overflow-reporting
            # arithmetic, non-finite checks and the uncaught-exception handler. A `guard` without a binding is a plain
            # branch (the keyword-rosetta control), so it is not counted here.
            r"|(?<=[\w)\]])(?<!\btry)(?<!\bas)\?(?:\.(?!self\b|none\b|some\b)(?=[A-Za-z_0-9])|\[)"
            r"|\.(?:adding|subtracting|multiplied|divided|remainder)ReportingOverflow\b|\.is(?:NaN|Finite|Infinite)\b"
            r"|\bNSSetUncaughtExceptionHandler\b"
        ),
        # 7. safety_bypasses (Unsafe Constructs: forced unwraps, unsafe casts, swallowed errors, linter disables)
        # #12190: a `!` on a value (`x!`, `as!`, `try!`, `f()!`) is this family's alone (owner ruling 2026-12-27);
        # a capitalised head (`UILabel!`) and `init!` are declarations. `swiftlint:disable` is in raw_directive_rules.
        "safety_bypasses": re.compile(
            r"\bunowned(?:\(unsafe\))?\b|\bnonisolated\(unsafe\)|\bunsafeDowncast\b|@unchecked[ \t]+Sendable\b"
            # What follows the `!` keeps an exclamation inside a string ("goodbye!") out.
            r"|\b(?:as|try)!"
            r"|(?:\b(?!init!)[a-z_$]\w*+|(?<=[)\]]))!"
            r"(?=[.)\]},:;\[(]|[ \t]*+(?:(?![^\n])|[-+*/<>&|?{)\]},;:]|==|!=|\.\.|(?:as|is)\b))"
            r"|\bUnmanaged(?:<[^<>\n]{1,60}>)?\.(?:passRetained|passUnretained|fromOpaque)\b"
            r"|\bcatch\b[^{}\n]{0,120}+\{\s{0,200}+\}"
            r"|\bwithUnsafe\w{1,40}|\bunsafeBitCast\b|\bUnsafe(?:Mutable)?(?:Raw)?(?:Buffer)?Pointer(?:<[^<>\n]{1,60}>)?(?:\.allocate)?[ \t]*\(|\.(?:assumingMemoryBound|bindMemory|withMemoryRebound)[ \t]*\(|\.unsafelyUnwrapped\b",
            re.M,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Fatal traps and process killers. EXCLUDES TODO (debt) and print (print_hits).
        # #12170: programs run, libraries and bundles loaded, script text run.
        "high_risk_execution": re.compile(
            r"\b(?:fatalError|preconditionFailure|assertionFailure|abort|exit)\b|\bProcess\(\)|\bProcess\.run[ \t]*\(|\bNSTask\(\)|\.evaluateScript[ \t]*\("
            r"|(?<![\w.])(?<!func )(?:_exit|dlopen|posix_spawnp?|kill|raise|syscall|system|popen|exec[lv][pe]{0,2}|set(?:e|re|res)?[ug]id|chroot)[ \t]*\(|\b(?:mprotect|mmap)[ \t]*\([^;{}]{0,200}?PROT_EXEC|(?<!\w)(?:\w{0,30}[bB]undle)\.(?:load|loadAndReturnError)[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|"
            + SETID_CALL
            + r"|\.posixPermissions[ \t]*:[ \t]*"
            + SETID_OCTAL
            # #12189: a process object run or stopped, the app ended, script text run, a world-writable mode.
            + r"|(?<!\w)(?:process|proc|task|\w{0,30}Process)\??\.(?:launch|run|terminate|interrupt)[ \t]*\(\)"
            r"|\b(?:NSApp|NSApplication\.shared)\.terminate[ \t]*\(|\.(?:evaluateJavaScript|callAsyncJavaScript)[ \t]*\(|\bNSAppleScript[ \t]*\([ \t]*source:"
            r"|(?<![\w.])(?<!func )f?chmod[ \t]*\([^;{}\n]{0,200}?,[ \t]*0o[0-7]{2}[2367]\b|\.posixPermissions[ \t]*:[ \t]*0o[0-7]{2}[2367]\b"
            # #12189: a bundle held under another name, then loaded.
            r"|\b(?:let|var)[ \t]+(?P<bundle>\w{1,40})[ \t]*=[ \t]*Bundle[ \t]*\((?:path|url|identifier):[^\n]{0,120}\n"
            r"(?:[^\n]{0,120}\n){0,3}?[ \t]*(?:(?:(?:let|var)[ \t]+\w{1,40}|_)[ \t]*=[ \t]*)?(?:try[?!]?[ \t]+)?(?!\w{0,30}[bB]undle\b)(?P=bundle)\??\.(?:load|loadAndReturnError)[ \t]*\(",
            re.M,
        ),
        # 9. io (I/O & Network Boundaries)
        # BUG FIX: `Data\(contentsOf:`/`write\(to:` both end on `:`
        # (non-word), so the shared trailing \b could never fire.
        # Neither ever matched.
        "io": re.compile(
            r"\b(?:URLSession|FileManager|FileHandle|UserDefaults|CoreData|SwiftData|NWConnection)\b"
            r"|\b(?:Data|String)\(contentsOf(?:File)?:|write\(to:"
            # #12184: FileHandle, Network.framework, Alamofire, URLSession tasks and stdin, read by their labels. A
            # `URLSession.shared.` task is the one hit of its type name above.
            r"|\.(?:readToEnd|readDataToEndOfFile|readDataToEnd|receiveMessage)\b"
            r"|\.read[ \t]{0,4}\([ \t]{0,4}upToCount:|\.readData[ \t]{0,4}\([ \t]{0,4}ofLength:"
            r"|\.write[ \t]{0,4}\([ \t]{0,4}contentsOf:|\.send[ \t]{0,4}\([ \t\n]{0,40}content:"
            r"|\.receive[ \t]{0,4}\([ \t\n]{0,40}minimumIncompleteLength:"
            r"|(?<![\w.])AF\.(?:request|download|upload|streamRequest)\b"
            r"|(?<!URLSession\.shared)\.(?:dataTask|downloadTask|uploadTask|webSocketTask|dataTaskPublisher)[ \t]{0,4}\("
            r"|(?<![\w.])(?<!func )readLine[ \t]{0,4}\("
            r"|\b(?:InputStream|OutputStream)[ \t]{0,4}\([ \t]{0,4}(?:url|fileAtPath|toFileAtPath):"
            r"|\bNWListener[ \t]{0,4}\("
        ),
        # 10. api (Public / Exported Surface)
        # Exposed surface area. Explicit visibility and Objective-C bridges.
        # BUG FIX: 7 of the 10 alternatives are `@`-prefixed attributes,
        # which start with a non-word char -- the shared leading \b
        # could only fire when a word char immediately preceded the
        # `@`, never true for how attributes are actually written.
        # Never matched at all.
        # BUG FIX (#2544): `open` sat in the same bare
        # `\b(?:public|open|package)\b` alternative as `public`/`package`, so it
        # matched the word anywhere -- string literals, prose, a bare `open(path)`
        # call -- not its one real meaning: an access modifier in front of a
        # declaration. Now its own alternative, requiring a declaration keyword.
        # Two shape decisions worth keeping: NOT line-anchored, because real Swift
        # puts attributes ahead of the modifier (`@_spi(WebSocket) open func foo()`,
        # per Alamofire in the real-world corpus), and a bounded modifier stepper
        # between the two, because Swift allows `open override func`,
        # `open private(set) var`, `open class func`. `class` is in both the
        # modifier and declaration lists on purpose; backtracking resolves it. The
        # stepper is `{0,4}` not `*` -- an unbounded nested quantifier over a
        # `[ \t]+`-separated alternation is a ReDoS shape (see
        # test_swift_api_open_redos_immunity).
        # BUG FIX #2730 (api contract): `public`/`package` were the two
        # alternatives this rule did NOT anchor, so they counted the bare
        # token anywhere -- including `let package = Package(...)` in a
        # SwiftPM manifest and the word inside a diagnostic string. Folded
        # into `open`'s alternative, which was already written to exactly the
        # contract's shape (a modifier followed by the declaration it
        # modifies); `typealias`/`associatedtype`/`case`/`operator`/
        # `precedencegroup` join the declaration set, all of which take an
        # access modifier in Swift.
        "api": re.compile(
            r"\b(?:public|package|open)\b[ \t]+"
            r"(?:(?:final|override|weak|unowned|lazy|static|class|mutating|nonmutating|convenience|required|dynamic|indirect|(?:private|internal|fileprivate|public)\(set\))[ \t]+){0,4}"
            r"(?:class|func|var|let|subscript|init\??|actor|struct|enum|protocol|extension|typealias|associatedtype|case|operator|precedencegroup)\b"
            r"|@usableFromInline|@objc|@objcMembers|@_exported|@IBAction|@IBOutlet|@Published"
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES let (Immutability).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `var`/`inout`/`mutating`/`didSet`/`willSet`/`@State`... declare or annotate
            # mutable state (corollaries 1 and 2); the write is `x = v`, `x += 1`,
            # `.append(`... Named arguments use `:`, so `(` is not a statement start.
            # #11125: `$0` is a closure's `inout` parameter; `_ = f()` discards a result and writes nothing.
            r"(?:^|[;{}])[ \t]*(?!_[ \t]*=)(?:\$[0-9]|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:[?!]?\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|[?!]?\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:&?[-+*]|[/%&|^]|<<|>>)?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
            # #11125: a compound assignment is a write wherever it stands.
            r"|[" + ID_CONTINUE + r")\]!?][ \t]*(?:&?[-+*]|[/%&|^])=(?![=>])"
            r"|\.(?:append|insert|remove|removeAll|removeLast|removeFirst|removeSubrange|popLast|popFirst|toggle"
            r"|updateValue|swapAt|sort|reverse|shuffle|formUnion|formIntersection|subtract)\s*\("
            r"|(?<=[" + ID_CONTINUE + r")\]?!])\.(?:removeAll|sort)[ \t]*\{"
            r"|(?<![.\w])swap[ \t]*\([ \t]*&",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(
            commented_keyword_statement("let|var|func|class|struct|actor|extension|if|guard|return", block=False)
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: `/**`, `///` and the markup tags (`- parameter`,
        # `- returns:`, ...) were independent alternatives, so a `///`
        # comment with a tag on the same line (e.g. `/// - parameter x:`)
        # counted twice. Block form first (bounded 0,15000 chars
        # non-greedy span, the #2658 shape), then the line-marker form so
        # `///` swallows the rest of its line -- tag included -- as one
        # hit; bare tags stay last so a tag outside any doc comment still
        # counts. A run of consecutive `///` lines still counts once per
        # line (unchanged, no corpus signal to fold that further).
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|(?<!/)///(?!/)[^\n]*|-\s*parameter|-\s*returns:|-\s*throws:|-\s*warning:"
        ),
        # 14. test (Testing & Assertions)
        "test": re.compile(
            r"\b(?:XCTest|XCTestCase|XCTAssert[A-Za-z]*|setUp|tearDown)\b|@(?:Test|Suite)\b|#(?:expect|require)\b"
            # #11121: the rest of XCTest's own `XCT...` names and fixtures (`XCTFail`, `XCTUnwrap`, `setUpWithError`), its
            # call words spelled with their label (`wait(for:`, `fulfillment(of:`, `expectation(description:`), and
            # Swift Testing's `Issue.record(` / `withKnownIssue`. Never a bare `wait(` / `measure(` / `expectation(`.
            r"|\bXCT(?:Fail|Unwrap|ExpectFailure|Context|Waiter|Attachment|MeasureOptions|Issue)\b|\bXCTest(?:Suite|Expectation|Observation|ObservationCenter)\b"
            r"|\b(?:setUpWithError|tearDownWithError|waitForExpectations|addTeardownBlock|withKnownIssue)\b"
            r"|\bwait\(for:|\bfulfillment\(of:|\bexpectation\(description:|\bIssue\.record\("
            # #12198: Swift Testing, Quick and Nimble imported, Quick's spec class, and Nimble's matcher chain `expect(x).to(`
            # (the bare `expect(` is an everyday word, C3). `assert` / `precondition` are the language's guard, safety's (C1).
            r"|(?m:^[ \t]*import[ \t]+(?:Testing|Quick|Nimble)\b)|\bQuickSpec\b"
            r"|\bexpect[ \t]*\([^\n]{0,300}?\)[ \t]*\.(?:to|toNot|notTo|toEventually|toEventuallyNot|toNever|toAlways)[ \t]*\("
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #12170: starting, scheduling or awaiting work, not a type in a signature (`Task<T, Error>`, `Sendable`, `MainActor`)
            r"\b(?:async|await)\b|\bTask(?:\.detached|\.immediate)?[ \t]*(?:\([^()\n]{0,100}\)[ \t]*)?\{|\bwith\w{0,20}TaskGroup[ \t]*\("
            r"|\.addTask(?:UnlessCancelled)?\b|\.asyncAfter[ \t]*\(|\bTimer\.(?:scheduledTimer|publish)[ \t]*\(|\.addOperations?\b"
            r"|\bThread\.detachNewThread\b|\bThread[ \t]*(?:\{|\([ \t]*block:)|\.concurrentPerform[ \t]*\(|[gG]roup\w{0,20}\.wait[ \t]*\([ \t]*\)|"
            + _TIMER_CALLS
        ),
        # 16. ui_framework (UI / View Components)
        # BUG FIX: `@State`/`@Binding`/`@Environment` are `@`-prefixed --
        # same leading-\b bug as api above.
        "ui_framework": re.compile(
            r"\b(?:View|Body|ZStack|VStack|HStack|Text|Image|Button|SwiftUI|UIKit|AppKit|UIView|UIViewController|NSView|NSWindow)\b"
            r"|@State|@Binding|@Environment|@ObservedObject|@FocusState"
            # #12170: UIKit and AppKit -- a view or control built or subclassed, the view tree, layout, and navigation.
            r"|(?<![\w.])(?:UI|NS)(?:Label|Button|TextField|TextView|ImageView|ScrollView|StackView|TableView|TableViewCell"
            r"|CollectionView|CollectionViewCell|Switch|Slider|Stepper|SegmentedControl|ProgressView|PickerView|DatePicker"
            r"|SearchBar|NavigationController|TabBarController|TableViewController|CollectionViewController|AlertController"
            r"|AlertAction|HostingController|Window|WindowController|Alert|Menu|MenuItem|Panel|OpenPanel|SavePanel)[ \t]*\("
            r"|:[ \t]*(?:UI|NS)(?:TableView|CollectionView|TabBar|Navigation|Window)(?:Cell|Controller)\b(?=[^\n=]{0,120}\{)"
            r"|\.(?:addSubview|insertSubview|addArrangedSubview|removeFromSuperview|setNeedsLayout|setNeedsDisplay"
            r"|setNeedsUpdateConstraints|layoutIfNeeded|layoutSubviews|reloadData|reloadRows|dequeueReusableCell"
            r"|pushViewController|popViewController|performSegue)[ \t]*\("
            r"|(?<!func )\b(?:present|dismiss)\([^()\n]{0,120}\banimated:|\bNSLayoutConstraint\.activate[ \t]*\("
            r"|(?:[lL]abel|[bB]utton|[tT]extField|[tT]extView|[tT]itleView)\??\.(?:text|attributedText|isHidden|stringValue)"
            r"[ \t]*=(?!=)"
            # #12170: the rest of SwiftUI's common views, and its modifiers.
            r"|(?<![\w.])(?:List|Form|ScrollView|LazyVStack|LazyHStack|LazyVGrid|LazyHGrid|NavigationStack|NavigationView"
            r"|NavigationSplitView|NavigationLink|TabView|TextField|SecureField|TextEditor|Toggle|Picker|Slider|Stepper|Spacer"
            r"|Divider|ProgressView|GeometryReader|WindowGroup|ForEach)[ \t]*[({]"
            r"|\.(?:padding(?!\(toLength)|frame|foregroundColor|foregroundStyle|cornerRadius|clipShape|navigationTitle"
            r"|navigationBarTitle|toolbar|overlay|sheet|fullScreenCover|listStyle|buttonStyle|textFieldStyle|onAppear"
            r"|onDisappear|fixedSize|lineLimit)[ \t]*[({]"
        ),
        # 17. closures (Closures / Anonymous Functions)
        # #8863: also a capture list with no parameters (`{ [self] in`), a declared return type
        # (`{ x -> Int in`) and the anonymous-argument form (`{ $0 + 1 }`, `$N` exists only in a closure).
        "closures": re.compile(
            r"completion:[ \t]*\{|\{\s*(?:\[[^\]]*\]\s*in\b|(?:\[[^\]]*\]\s*)?(?:\([^)]*\)|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[ \t\n]*,[ \t\n]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            # `->` return type: blanks taken possessively; a one-blank "type" before `in` / a newline is the
            # only case the backtracking found, spelled as its own branches, linear (#3641)
            + r"]*){0,50})(?:[ \t]*->(?:[ \t]*+[^\n{}]{1,80}?[ \t\n]+|[ \t]{2,}+(?=in\b)|[ \t]++(?=\n)[ \t\n]+)|[ \t\n]+)in\b)"
            r"|\{[^{}$]{0,200}\$\d"
        ),
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract corollary 3: a singleton/ambient accessor counts in its
            # dotted form (`UserDefaults.standard`, `.shared`, `.default`); the bare
            # word is an ordinary identifier or a `switch` case's `default:`.
            r"\b(?:static[ \t]+(?:let|var)|NotificationCenter\.default|UserDefaults\.standard|FileManager\.default|ProcessInfo\.processInfo|CommandLine\.arguments)\b"
            r"|\.(?:shared|standard|default)\b(?![ \t]*:)|@Environment\b"
        ),
        # 19. decorators (Decorators / Annotations)
        # #8863: `@escaping`, `@autoclosure` and a `@Sendable` after `:` `(` `[` `<` `=` `,` `>` or
        # `@escaping` attribute a TYPE (a parameter, a property type), not the declaration they sit in.
        "decorators": re.compile(
            r"@(?<![:(\[<=,>]@)(?<![:(\[<=,>] @)(?<!@escaping @)(?!(?:escaping|autoclosure)\b)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\([^)]*\))?"
        ),
        # 20. generics (Generics / Type Parameters)
        "generics": re.compile(
            r"<\s*[A-Z][^>]*>|\bwhere\s+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\s*:|\b(?:some|any|each)\s+["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:map|compactMap|flatMap|filter|reduce|forEach|allSatisfy|contains)\s*(?:\(|\{)"
            # #12170: a dictionary's transforms, and the calls that take a predicate
            r"|\.(?:mapValues|compactMapValues|mapKeys)\s*[({]"
            r"|\.(?:first|last|firstIndex|lastIndex|removeAll|count|prefix|drop)\((?:where|while):"
            # #12207: grouping, a sequence's extremes (`Swift.max(a, b)` has arguments), and the trailing-closure
            # searches (`.first` alone is a property, so the closure must show `$0` or `x in`)
            r"|\bDictionary\s*\(\s*grouping:|\.(?:min|max)\(\)|\.(?:min|max)\(by:"
            r"|\.(?:first|last|firstIndex|lastIndex|min|max)[ \t]*\{[ \t]*(?:\$[0-9]|\(?\w{1,40}\)?(?:,[ \t]*\w{1,40})?[ \t]+in\b)"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): `Double` / `Float` / `Float16` / `CGFloat` are machine primitives, not sites.
        # A libm function counts in its call form (c's `_C_MATH_FUNCS`, not `func log(`, not `logger.log(`), as do
        # `.squareRoot()`, `.pi`, `.random(in:)`, the simd and Accelerate types and calls, and Metal.
        "scientific": re.compile(
            r"\b(simd|Accelerate|Decimal|NSDecimalNumber|CoreML|CreateML|vDSP|vForce|BNNS)\b|\bsimd_[a-z]\w{0,30}"
            r"|\bmatrix_(?:float|double)\dx\d\b|\bSIMD(?:2|3|4|8|16|32|64)\b|\bMTL[A-Z]\w{0,40}|\bimport[ \t]+Metal(?:Kit)?\b"
            r"|\.squareRoot[ \t]*\(|\b(?:Double|Float|CGFloat|Float80|Float16)\.pi\b"
            r"|\b(?:U?Int(?:8|16|32|64)?|Double|Float|CGFloat|Bool)\.random[ \t]*\(|\barc4random(?:_uniform|_buf)?[ \t]*\("
            r"|" + bare_math_call(_C_MATH_FUNCS)
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # Reflection and Dynamic Dispatch.
        # BUG FIX: `@objc` is `@`-prefixed -- same leading-\b bug.
        # #12170: raw-memory calls moved to `safety_bypasses` (owner ruling 2026-12-26).
        "reflection_metaprogramming": re.compile(
            r"\bdynamic\b|\bMirror\(|\btype\([ \t]*of:|\.value\([ \t]*forKey(?:Path)?:|\.setValue\([^()\n]{0,80}(?:\([^()\n]{0,80}\)[^()\n]{0,40})?,[ \t]*forKey(?:Path)?:|\.responds\([ \t]*to:"
            r"|\b(?:NSClassFromString|NSSelectorFromString|NSStringFromClass|dlsym|method_exchangeImplementations|method_setImplementation|class_\w{1,40}|object_getClass|objc_(?:get|set)AssociatedObject|objc_getClass)[ \t]*\("
            r"|\.perform\([^()\n]{0,80}(?:#selector\b|[sS]elector\b|\bwith:)|(?<![\w.])macro[ \t]+\w+[ \t]*[(<]|#externalMacro\b"
            r"|\b(?:KeyPath|WritableKeyPath)\b|@objc|\\\.[" + ID_CONTINUE + r".]+"
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(r"^[ \t]*(?:@_exported[ \t]+)?import\s+[" + ID_START + r"][" + ID_CONTINUE + r"]*", re.M),
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:@_exported[ \t]+)?import\s+(?:(?:typealias|struct|class|enum|protocol|let|var|func)\s+)?(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r".]*)",
            re.M,
        ),
        # #3798: the top-level names a file declares, for `import struct Mod.Name`. Unindented
        # only (a member is indented), attributes and modifiers first -- never `private`.
        # Group 1 is the name; an `extension X` counts as a declaration of X.
        "_declaration_capture": re.compile(
            r"^(?:@[\w.]{1,80}(?:\([^)\n]{0,200}\))?[ \t]+"
            r"|(?:public|open|internal|package|final|indirect|nonisolated|distributed)[ \t]+){0,8}"
            r"(?:struct|class|enum|protocol|actor|typealias|extension|func|var|let)[ \t]+"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `Copyright:` out; `- Author:` callouts and Xcode's dated `Created by` in
        # #3641: `(?<![ \t])` -- the lazy name never ends in a blank (the shorter name already matched), so the
        # trailing-blank tail is tried once per blank run; `(?:(?:\*/|-->)[ \t]*)?` reads the blanks once. Linear.
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)(?:[ \t]*-|)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])(?<![^,;{(][ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*//+[ \t]*Created[ \t]+by[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]+on[ \t]+\d[^\n]*$",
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
        "ssr_boundaries": re.compile(
            # #2899: bare `Request`/`Response` matched ordinary identifiers and prose;
            # anchored to the type-annotation (`: Request`) and initializer (`Request(`)
            # forms, the shapes a server handler actually uses.
            r"\b(Vapor|Hummingbird|Route|app\.get|app\.post|EventLoopFuture)\b"
            r"|:\s*(?:Request|Response)\b|\b(?:Request|Response)\("
            # #12170: Vapor's view renderer (Leaf), Stencil's environment, a named template file.
            r"|\bview\.render[ \t]*\(|\.renderTemplate[ \t]*\([ \t]*(?:name|string):"
            r"|\.render[ \t]*\([ \t]*\"[^\"\n]{1,120}\.(?:html?|xhtml|jinja2?|j2|tera|hbs|mustache|ftlh?|kte|jte|stencil|leaf|tmpl|tpl)\""
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # BUG FIX: `@Published` is `@`-prefixed -- same leading-\b bug.
        # (`.sink`/`.assign` are left as-is: a leading `.` is preceded
        # by an identifier in real method-chain usage, e.g.
        # `publisher.sink { ... }`, so that leading \b fires correctly.)
        "events": re.compile(
            r"\b(?:NotificationCenter(?!\.default\.(?:addObserver|removeObserver|publisher|notifications)\b)|Combine|Publisher|Subscriber|CurrentValueSubject|PassthroughSubject|AnyCancellable|ObservableObject|Observation)\b"
            r"|@Published"
            # #12170: the other notification channels, a send into a Combine subject, a connected publisher, an MQTT client;
            # waiting for a descriptor to be ready is events' (ruling 2026-12-26)
            r"|\b(?:DistributedNotificationCenter|NotificationQueue)\b|[sS]ubject\??\.send\(|[pP]ublisher\??\.connect\(\)"
            r"|\bDispatchSource\.make(?:Read|Write)Source\(|\bCocoaMQTT5?\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        # BUG FIX: `@Environment`/`@EnvironmentObject`/`@Inject`/
        # `@Dependency` are all `@`-prefixed -- same leading-\b bug.
        "dependency_injection": re.compile(
            r"\b(?:Swinject|Container|Resolver|Factory)\b|@Environment|@EnvironmentObject|@Inject|@Dependency"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(
            r"#(?:Preview|Predicate|OptionSet|Rule|warning|error)\b|@(?:freestanding|attached)|#["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*"
        ),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # #11125: a bare `&x` is an inout argument (a safe reference), not a site.
        # The unsafe pointer types, the pointer members, and the `with...` calls that lend one.
        "pointers": re.compile(
            r"\b(?:Unsafe(?:Mutable)?(?:Raw)?(?:Buffer)?Pointer|AutoreleasingUnsafeMutablePointer|OpaquePointer"
            r"|CVaListPointer|Unmanaged)\b"
            r"|\.(?:pointee|baseAddress|withMemoryRebound|bindMemory|assumingMemoryBound)\b"
            r"|(?<!func )\bwith(?:Unsafe(?:Mutable)?(?:Pointers?(?:To(?:Elements|Header))?|Bytes|BufferPointer)"
            r"|UnsafeTemporaryAllocation|UnsafeFileSystemRepresentation|CString|UTF8"
            r"|Contiguous(?:Mutable)?StorageIfAvailable)\b"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # BUG FIX: `\.allocate\(capacity:` ends on `:` (non-word), so a
        # shared trailing \b could never fire and it never matched.
        # #10892: requests only; `free` / `.deallocate()` are releases, counted by `cleanup`.
        # #12170: the C allocators, raw and typed pointer allocation, capacity reservation, and sized array / Data construction.
        # #12208: `unsafeUninitializedCapacity:` calls, sized `String` / `Data(repeating:)`, `minimumCapacity:` on a set or
        # dictionary type (an `init(minimumCapacity: Int)` declaration is not one) and the sized `NSMutable*` constructors.
        "memory_alloc": re.compile(
            r"\b(?:malloc|calloc|realloc|posix_memalign|mmap|ManagedBuffer)\b|\.allocate\((?:capacity|byteCount):"
            r"|\.[ \t]*reserveCapacity[ \t]*\(|\bData[ \t]*\([ \t]*(?:capacity|count|repeating):"
            r"|\bString[ \t]*\([ \t]*repeating:|(?<![ \t]init)\([ \t\r\n]{0,40}unsafeUninitializedCapacity:"
            r"|(?:\b(?:Set|Dictionary)(?:<[^()\n]{1,60}>)?|\])[ \t]*\([ \t]*minimumCapacity:"
            r"|\bNSMutableData[ \t]*\([ \t]*(?:capacity|length):"
            r"|\bNSMutable(?:Array|Dictionary|Set|OrderedSet|String)[ \t]*\([ \t]*capacity:"
            r"|\b(?:Array|ContiguousArray)(?:<[^<>\n]{1,40}>)?[ \t]*\([ \t]*repeating:|\][ \t]*\([ \t]*repeating:"
        ),
        # 37. inline_asm
        "inline_asm": None,  # Swift delegates ASM to C-headers.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # #12194: a call, never a declaration (`let l: Logger? = nil` is not a site): os.Logger and swift-log by any logger-named
        # receiver, `os_log`, `os_signpost`, and swift-metrics instruments (library ruling 2026-12-27: swift-log, swift-metrics).
        "telemetry": re.compile(
            r"\bos_log\b|\bos_signpost\b|\bLogger\([^)\n]{0,120}\)\.(?:info|error|warning|debug|trace|notice|critical|fault)\b"
            r"|\b\w{0,30}logger\.(?:info|error|warning|debug|trace|notice|critical|fault|log)[ \t]*\("
            r"|\.[ \t]*(?:beginInterval|endInterval|emitEvent)[ \t]*\("
            # #12194 (ruling 2026-12-27): creating a swift-metrics instrument records nothing. A create-and-record chain counts
            # once; an instrument held in a variable is known by its name (case-sensitive, so `parameter.set` is no meter).
            r"|\b(?:Counter|FloatingPointCounter|Meter|Recorder|Gauge|Timer)[ \t]*\([ \t\r\n]{0,40}label:"
            r"(?:[^()]|\((?:[^()]|\([^()]{0,60}\)){0,80}\)){0,200}\)\s{0,40}\.[ \t]*"
            r"(?:increment|decrement|set|record(?:Nanoseconds|Microseconds|Milliseconds|Seconds)?)[ \t]*\("
            r"|\b(?-i:counter|\w{1,30}Counter|\w{0,30}_counter)\??\.(?:increment|decrement)[ \t]*\("
            r"|\b(?-i:meter|gauge|\w{1,30}(?:Meter|Gauge)|\w{0,30}_(?:meter|gauge))\??\.(?:set|increment|decrement)[ \t]*\("
            # `record()` with no value, or `forDuration:`, is an audio recorder
            r"|\b(?-i:timer|recorder|histogram|gauge|\w{1,30}(?:Timer|Recorder|Histogram|Gauge)|\w{0,30}_(?:timer|recorder|histogram|gauge))"
            r"\??\.record(?:Nanoseconds|Microseconds|Milliseconds|Seconds)?[ \t]*\((?![ \t]*(?:\)|forDuration:|atTime:))",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(
            # #12170: `print(x, to: &text)` writes to that stream, not to the console (unless it is named for stderr)
            r"\b(?:print|debugPrint|dump)\b(?!\([^\n]{1,300}?\bto:[ \t]*&(?![\w.]{0,40}(?:[eE]rr|[sS]td[oO]ut|[sS]tandardOut)))"
            # the Foundation log and C's console calls (ruling 2026-12-27)
            r"|\bNSLog\(|(?<![\w.])(?<!func )perror\(|(?<![\w.])(?:fputs|fputc|putc|fwrite)\([^\n]{1,200},[ \t]*(?:stderr|stdout)\)"
            r"|(?<![\w.])v?fprintf\((?:stderr|stdout)\b|(?<![\w.])(?:puts|printf)\("
            r"|\bFileHandle\.standard(?:Error|Output)\.write\("
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            r"\bas[!?]?\s+[" + CAPITAL + r"][" + ID_CONTINUE + r"]*"
            # #12170 (2026-12-28): a type test (`is`, `case is`) converts nothing; a formatting call is not a cast
            r"|\b(?:(?:U?Int(?:8|16|32|64)?)|Double|Float|Float16|CGFloat|Bool|Character|Substring|Decimal)\s*\("
            r"|\bString\s*\((?![ \t\n]*(?:format|repeating|localized|contentsOf|contentsOfFile):)"
            # #12203: the cast functions, collection conversions and a raw value to its enum (a literal builds a constant)
            r"|\b(?:unsafeBitCast|unsafeDowncast|numericCast)[ \t]*\("
            r"|(?<![\w.])(?:Array|ContiguousArray|Set)[ \t]*(?:<[^()\n]{0,60}>[ \t]*)?\("
            r"[ \t]*(?![ \t\n)]|(?:repeating|arrayLiteral|minimumCapacity|unsafeUninitializedCapacity):)"
            r"|(?<![\w.])Dictionary[ \t]*\([ \t]*uniqueKeysWithValues:"
            r"|\b[A-Z]\w{0,80}\??[ \t]*\([ \t]*rawValue:(?![ \t]*[\d\"])"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\.(?:data|cString)[ \t]*\([ \t]*using[ \t]*:|\b(?:Data|Array|ContiguousArray)[ \t]*\([ \t]*[^()\n]{1,80}(?:\([^()\n]{0,80}\))?\.utf8[ \t]*\)|\[UInt8\]\([ \t]*[^()\n]{1,80}\.utf8[ \t]*\)|\.utf8CString\b"
        ),
        # 41. panics_and_aborts (Error Exits: throw/fatalError/abort/exit/preconditionFailure)
        "panics_and_aborts": re.compile(
            r"\b(throw|fatalError|abort|exit|preconditionFailure)\b"
            # #12185: Foundation raises an NSException by a call: on a constructed one, on the class or a held
            # `..exception`, and a signal by `raise(SIG..)`
            r"|\bNSException[ \t]*\((?:[^()]|\((?:[^()]|\([^()]{0,80}\)){0,120}\)){0,400}\)[ \t\r\n]{0,40}\.raise[ \t]*\("
            r"|\b\w{0,60}[eE]xception[?!]?\.raise[ \t]*\("
            r"|(?<![\w.])(?<!func )raise[ \t]*\([ \t]*SIG[A-Z]{2,12}\b"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(
            # #8863: a call that blocks or defers; `retryResult.delay` is a property, not a sleep.
            r"\b(?:u|nano)?sleep[ \t]*\(|\.asyncAfter\b|\bTimer\.scheduledTimer\b"
            # #12170: a wait with a limit (semaphore, group, condition, XCTest), a run loop run until a date, and the source and
            # selector timers. `semaphore.wait()` waits without a limit.
            r"|\bwait[ \t]*\([ \t]*(?:(?:wallT|t)imeout|until):|\bwait[ \t]*\([ \t]*for:[^\n]{0,120}?\btimeout:"
            r"|\.run[ \t]*\([ \t]*(?:mode:[^\n,]{1,40},[ \t]*before|until):|\.schedule[ \t]*\([ \t]*(?:wallD|d)eadline:"
            r"|\bwaitFor(?:Expectations|Existence|NonExistence)[ \t]*\([ \t]*(?:withTimeout|timeout):|\bafterDelay:"
            # #12197: the other calls with a limit or a delay: XCTest's async wait, SpriteKit, Combine, Foundation's and
            # the C library's timed locks and waits, the run loop
            r"|\bfulfillment[ \t]*\([ \t]*of:[^\n]{0,120}?\btimeout:|\bwait[ \t]*\([ \t]*forDuration:|\bTimer\.publish[ \t]*\("
            r"|\.delay[ \t]*\([ \t]*for:|\.timeout[ \t]*\([ \t]*\.(?:seconds|milliseconds|microseconds|nanoseconds)\("
            r"|\.lock[ \t]*\([ \t]*(?:whenCondition:[^\n,()]{1,40},[ \t]*)?before:|\bCFRunLoopRunInMode[ \t]*\("
            r"|\b(?:pthread_cond_timedwait(?:_relative_np)?|pthread_mutex_timedlock|sem_timedwait)[ \t]*\(|"
            + _TIMER_CALLS
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #12200: a spaced binary `&` / `|` needs one operand that is not a Capitalised name (`Codable & Sendable`
        # composes types). `~=` matches a pattern and `~Copyable` / `~Escapable` suppresses a conformance.
        "bitwise_ops": re.compile(
            r"<<|>>|\^"
            r"|(?<![=!])~(?!=|(?:Bitwise)?Copyable\b|Escapable\b)"
            r"|(?<![&|])[&|]="
            r"|(?:\b[a-z_0-9]\w*|[)\]])[ \t]+[&|](?![&|=+\-*])[ \t]+(?=[\w(~])"
            r"|(?<=\w)[ \t]+[&|](?![&|=+\-*])[ \t]+(?=[a-z0-9_(]|~[a-z0-9_(])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: calls, regions and actor isolation; a lock type and a lock being created are not sites (owner ruling 2026-12-26). `.wait()` is
            # also a DispatchGroup's (`concurrency`), so it needs a semaphore or condition's name; an atomic call names its `ordering:`.
            # A condition lock's calls name their state (`lock(whenValue: 1)`, `unlock(withCondition: 2)`) or a deadline (`lock(before:)`).
            r"\.[ \t]*(?:lock|unlock|signal|broadcast)[ \t]*\([ \t]*\)|\.[ \t]*(?:lock|unlock|tryLock)[ \t]*\([ \t]*(?:when|with|before)\w{0,20}:|\.[ \t]*(?:withLock|withLockUnchecked|withLockIfAvailable)\b|\.sync[ \t]*(?:\{|\([ \t]*(?:execute|flags)\b)"
            + r"|[lL]ock\w{0,20}\.try[ \t]*\(|\bobjc_sync_(?:enter|exit)[ \t]*\(|\bos_unfair_lock_(?:try|un)?lock[ \t]*\(|(?:[sS]em(?:aphore)?|[cC]ond(?:ition)?)\w{0,40}\.[ \t]*wait[ \t]*\("
            + r"|\.[ \t]*(?:load|store|exchange|compareExchange|weakCompareExchange|wrapping\w+|bitwise\w+)[ \t]*\((?:[^();]|\([^();]{0,80}\)){0,200}\b[oO]rdering:"
            + r"|@MainActor\b|\bMainActor\.run\b|\bdistributed[ \t]+actor\b"
            + r"|"
            + _C_SYNC_CALLS
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": None,  # #2772 C1: `let` is swift's ordinary binding declaration (the rust/swift inversion this contract exists to fix); swift has no added data-lock form. Stated absence.
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: `defer {` opens a teardown region (one that only unlocks is sync_locks', one that holds a close is that close's one site, as
            # in Go); file removal; timers and sessions invalidated. `func close()` declares. `.removeAll()` empties a live collection (C5b).
            r"(?<!func )\b(?:deinit|close|closeFile|fclose|free|dispose|shutdown|unlink|rmdir|closedir)\b\s*\(|\.(?:deallocate|deinitialize|removeItem|removeObserver)[ \t]*\("
            r"|\bautoreleasepool[ \t]*\{|\bdefer[ \t\n]*\{(?!(?:[^{}]{0,300}\{)?[^{}]{0,300}(?:\b(?:unlock|signal|close|closeFile|closedir|fclose|free|unlink|rmdir|shutdown|dispose|deallocate|deinitialize|removeItem|removeObserver|removeObject|release|invalidate|invalidateAndCancel|finishTasksAndInvalidate)|(?:imer|ubscription|ancellable)\w{0,40}\??\.cancel)[ \t]*\()"
            r"|\bSecItemDelete[ \t]*\(|\.(?:invalidate|invalidateAndCancel|finishTasksAndInvalidate|release)[ \t]*\([ \t]*\)|\b(?:UserDefaults\.standard|(?:userD|d)efaults)\.remove(?:Object|PersistentDomain)[ \t]*\("
            r"|(?:[tT]imer|[sS]ubscription|[cC]ancellable)\w{0,40}\??\.cancel[ \t]*\("
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(private|fileprivate|internal)\b"),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(
            r"\.onAppear\(|\.onChange\(|\.sink\(|\.assign[ \t]*\([ \t]*to:|addObserver|subscribe"
            + r"|\.sink[ \t]*\{|\.(?:addTarget|observe|addGestureRecognizer|setEventHandler)[ \t]*[({]"
            r"|\.on(?:Receive|TapGesture|LongPressGesture)[ \t]*[({]|(?<![\w.])signal[ \t]*\([ \t]*SIG(?![^()\n]{0,60}\bSIG_(?:IGN|DFL)\b)"
            r"|\bNSSetUncaughtExceptionHandler\b|(?<![\w.])atexit[ \t]*[({]"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX: `mock\(`/`stub\(`/`fake\(`/`double\(` all end on `(`
        # (non-word), so the shared trailing \b only fired when a word
        # char immediately followed the paren -- true for most
        # single-argument calls, but never for the zero-argument form
        # (`double()`), where `)` follows instead.
        "test_skip": re.compile(
            r"\bXCTSkip\b"
            + r"|\bXCTSkip(?:If|Unless)\b|@(?:Test|Suite)[ \t]*\([^\n]{0,200}\.(?:disabled|enabled)\(|(?<![\w.])x(?:it|describe|context)[ \t]*\("
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Swift Specifics) ---
        # auth_middleware (#3004): LocalAuthentication's context and policy
        # evaluation, and Sign in with Apple's controller.
        "auth_middleware": re.compile(
            r"\.evaluatePolicy\("
            r"|\bcanEvaluatePolicy\("
            r"|\bLAContext\("
            r"|\bASAuthorizationController\("
            # #12170: a web sign-on session, Authorization Services, Vapor's session calls and middleware groups, the POSIX privilege calls, and a
            # GRANT / REVOKE statement run from code.
            r"|(?<!class )\bASWebAuthenticationSession\(|\bAuthorization(?:Create|CopyRights)\("
            r"|\.auth\.(?:login|logout|require|has)\(|\.grouped\([^\n]{0,120}?(?:[aA]uthenticator|[gG]uardMiddleware)\("
            r"|(?<![.\w])(?<!func )(?:geteuid|sete?[ug]id)\("
            r"|\b(?:raw|execute|query)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: Foundation's coders and archivers, by either direction, plus Yams (library ruling 2026-12-27).
        "serialization_parsing": re.compile(
            r"\b(JSONDecoder|JSONEncoder|JSONSerialization|PropertyListSerialization|PropertyListDecoder|PropertyListEncoder"
            r"|NSKeyedUnarchiver|NSKeyedArchiver|XMLParser|XMLDocument|YAMLDecoder|YAMLEncoder)\b|\bYams\.(?:load|load_all|dump|compose)\b"
        ),
        # `.range(of:` starts on a non-word char, so behind the leading \b it
        # could only match right after a word char (#4108): own alternative.
        "regex_execution": re.compile(
            r"\b(?:NSRegularExpression|Regex|try\s+Regex)\b"
            r"|\.(?:range|replacingOccurrences)\(of:.*\.regularExpression\b"
            # #12170: NSRegularExpression's evaluating calls (`in:` is their first label), Swift Regex's `of:` / `in:` matches
            r"|\.(?:firstMatch|matches|numberOfMatches|enumerateMatches|stringByReplacingMatches|replaceMatches"
            r"|rangeOfFirstMatch|wholeMatch|prefixMatch)\(in:|\.(?:wholeMatch|prefixMatch|firstMatch|matches)\(of:"
            # and a regex literal, bound to a name or handed to a string call
            r"|\.(?:replacing|replace|split|trimmingPrefix|contains|starts|ranges|firstRange)\((?:\w{1,20}:[ \t]*)?#?/(?![/*])"
            r"|=[ \t]{1,4}#?/(?![ \t/*=])(?:[^/\n\\]|\\.){1,300}/"
        ),
        # BUG FIX: `Date\(\)` ends on `)` (non-word), so the shared
        # trailing \b could never fire. Never matched.
        "time_date_logic": re.compile(
            # #9341: a clock or calendar value, a duration, a formatting or timezone call. A timer
            # (`Timer.scheduledTimer`) is a deferral, thread_sleeps', not time.
            r"\b(?:Calendar\.current|DateFormatter|ISO8601DateFormatter|DateComponents|DateInterval|TimeZone"
            r"|DispatchTime\.now|DispatchWallTime|DispatchTimeInterval|ContinuousClock|SuspendingClock"
            r"|CFAbsoluteTimeGetCurrent|clock_gettime|gettimeofday|mach_absolute_time)\b"
            r"|\bDate(?:\(|\.)|\bDuration\.|\.(?:timeIntervalSince\w*|addingTimeInterval)\b"
        ),
        # BUG FIX: `Process\(\)` ends on `)` -- same bug. Never matched.
        "ipc_rpc_bridges": re.compile(
            # #2898: DispatchQueue removed -- in-process dispatch is concurrency's
            # (its rule already counts it); a bridge crosses a process boundary.
            r"\b(?:NSXPCConnection|NotificationCenter|DistributedNotificationCenter)\b|\bProcess\(\)"
            # #12170: the XPC listener and C messages, a CFMessagePort, a Network.framework or BSD socket, a pipe, gRPC and Flutter's channel.
            r"|(?<!class )\bNSXPCListener[ \t]*[(.]|\bxpc_connection_(?:create\w{0,20}|send_message\w{0,30})[ \t]*\("
            r"|\bCFMessagePort(?:SendRequest|Create(?:Local|Remote))[ \t]*\(|\bNW(?:Connection|Listener)[ \t]*\(|\.send[ \t]*\([ \t]*content:"
            r"|(?<![\w])(?<!func )send(?:to|msg)[ \t]*\(|(?<![.\w])Pipe(?:\.init)?\(\)"
            r"|@_silgen_name\b"  # ruling 2026-12-29: a foreign-function declaration
            r"|\bGRPCChannelPool\.with[ \t]*\(|(?<!class )\bFlutterMethodChannel[ \t]*\(|\b(?:\w{0,40}C|c)hannel\??\.invokeMethod[ \t]*\("
            # processes, loaded libraries, BSD and Mach endpoints
            r"|\b(?:NSTask|Process\.init|NSMachPort)[ \t]*\(|\bProcess\.(?:launchedProcess|run)[ \t]*\("
            r"|(?<!func )\b(?:posix_spawnp?|dlopen|dlsym|mkfifo|shm_open|mach_msg|CFSocketCreate\w{0,30})[ \t]*\("
            r"|(?<!func )\bsocket[ \t]*\([ \t]*(?:AF|PF)_"
            # WebSocket, NIO and grpc-swift, Flutter's other channels, the WebKit and watch bridges
            r"|\.webSocketTask[ \t]*\(|\.send[ \t]*\([ \t]*\.(?:string|data)[ \t]*\("
            r"|\b(?:Client|Server|Datagram)Bootstrap[ \t]*\(|\bGRPC(?:Client|Server)[ \t]*\("
            r"|\b(?:ClientConnection|Server)\.(?:insecure|secure|usingTLS\w{0,30}|usingPlatformAppropriateTLS)[ \t]*\("
            r"|\bFlutter(?:Event|BasicMessage)Channel[ \t]*\(|\.(?:evaluateJavaScript|callAsyncJavaScript)[ \t]*\("
            r"|\b\w{0,30}[Ss]ession(?:\.default)?\??\.sendMessage(?:Data)?[ \t]*\("
        ),
        # system_config_mutation (#3084): contract-level absence. app layer;
        # UserDefaults/plist writes are the app's own state (state_mutation's),
        # not shared infrastructure.
        "system_config_mutation": None,
    },
}
