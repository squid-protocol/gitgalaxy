"""swift strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_valid_match  # noqa: E402 # type: ignore
from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE SWEEP: `@`-PREFIXED LEADING-\b BOUNDARY BUGS
# ==============================================================================
# Found while investigating dart's `test_skip` (`@Ignore` never matched) and
# broadening the earlier find_symbolic_boundary_bugs.py-style sweep to also
# check the START of each \b(...)\b alternative, not just the end. `@` is a
# non-word character, so a shared LEADING \b before a `@`-prefixed
# alternative can only fire when a word character immediately precedes the
# `@` -- never true for how annotations/attributes/decorators are actually
# written (always preceded by whitespace or a line start). This silently
# blinded 10 already-"closed" or partially-fixed languages to nearly all of
# their annotation-based structural signatures. Each language's own
# dedicated closure PR already covers this signature; these are targeted
# regressions for the specific alternatives found broken, bundled together
# the same way the earlier ReDoS (#631) and symbolic-\b (#637) cross-language
# sweeps were.


def test_swift_at_prefixed_attributes_leading_boundary_regression():
    r = LANGUAGE_DEFINITIONS["swift"]["rules"]
    assert r["api"].search("@objc func foo() {}")
    assert r["api"].search("@IBOutlet weak var label: UILabel!")
    assert r["ui_framework"].search("@State private var count = 0")
    assert r["reflection_metaprogramming"].search("@objc dynamic func foo() {}")
    assert r["events"].search("@Published var value = 0")
    assert r["dependency_injection"].search("@Inject var service: FooService")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE SWEEP: LITERAL `()` TRAILING-\b BOUNDARY BUGS
# ==============================================================================
# Found while writing go's time_date_logic test (`time.Now()` never
# matched). Broadened the sweep to check every `\b(...)\b`-wrapped
# alternative ending in a literal empty-parens function call, since `)` is
# non-word and whatever follows a function call (`;`, a newline, another
# `.method()`, end of string) is never a word character -- the shared
# trailing \b can never fire. Affects 8 languages; bundled the same way as
# the earlier ReDoS (#631), symbolic-\b (#637), and @-boundary (#645) sweeps.


def test_swift_empty_parens_calls_boundary_regression():
    r = LANGUAGE_DEFINITIONS["swift"]["rules"]
    assert r["cleanup"].search("ptr.deallocate()")
    assert r["memory_alloc"].search("let p = UnsafeMutablePointer<Int>.allocate(capacity: 1)")
    assert r["time_date_logic"].search("let now = Date()")
    assert r["ipc_rpc_bridges"].search("let p = Process()")


# ==============================================================================
# SWIFT: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #613)
# ==============================================================================
SWIFT_RULES = LANGUAGE_DEFINITIONS["swift"]["rules"]

_SWIFT_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if x { return }", "differentValue = compute()"),
    ("args", "func foo(x: Int) {", "if x { return }"),
    ("structural_boundaries", "var x = 5", "variable = 5"),
    ("func_start", "func foo() {", "if x { return }"),
    ("class_start", "class Foo {", "// class Foo {"),
    ("safety", "guard let x = value else { return }", "let result = compute()"),
    ("safety_bypasses", "unowned let delegate = self", "unownedReference = nil"),
    ("high_risk_execution", 'fatalError("unreachable")', "fatalErrorHandler = customHandler"),
    ("io", "let fm = FileManager.default", "fileManagerHelper = Helper()"),
    ("api", "public func foo() {}", "publicized = true"),
    ("state_mutation", "count = 1", "var count = 0"),  # #2765: a declaration is not a write
    ("dead_code", "// func foo() {}", "// just a note"),
    ("doc", "/// A doc comment", "// regular comment"),
    ("test", "XCTAssertEqual(a, b)", "setup_complete = true"),
    ("concurrency", "Task { await foo() }", "taskList = []"),
    ("ui_framework", "struct ContentView: View {", "viewCount = 5"),
    ("closures", "{ result in print(result) }", "if x { return }"),
    ("globals", "UserDefaults.standard", "defaultValue = 5"),
    ("decorators", "@available(iOS 15, *)", "// see RFC @ https://example.com"),
    ("generics", "func foo<T: Equatable>(x: T) {}", "a < b"),
    ("comprehensions", "arr.map { $0 * 2 }", "dict.mappedValues"),
    ("scientific", "let x = sqrt(4.0)", "single = true"),
    ("reflection_metaprogramming", "let m = Mirror(reflecting: obj)", "dynamically_typed = true"),
    ("import", "import Foundation", "// import legacy, unused"),
    ("ownership", "// Created by: Jane Doe", "// Reviewed by: Jane Doe"),
    ("planned_debt", "// TODO: refactor", "// See our TODOS backlog for details"),
    ("fragile_debt", "// HACK: workaround", "// this approach is a bit hacky"),
    ("spec_exposure", "// [SPEC-123] implements the contract", "options[:spec]"),
    ("ssr_boundaries", 'app.get("/") { req in }', "requestedAt = Date()"),
    ("events", "NotificationCenter.default.post(name: .foo, object: nil)", "notificationBadge = 1"),
    ("dependency_injection", "@Environment(\\.foo) var foo", "containerView = UIView()"),
    ("macros", "#Preview {", "#if DEBUG"),
    ("pointers", "let p: UnsafeMutablePointer<Int>", "pointerValue = 5"),
    ("memory_alloc", "ptr.allocate(capacity: 4)", "freeSpace = 100"),
    ("telemetry", 'Logger().info("message")', "logging_enabled = true"),
    ("debug_prints", 'print("debug")', "printer.log(msg)"),
    ("explicit_casts", "value as? String", "isValid = true"),
    ("panics_and_aborts", 'fatalError("err")', "throwaway_value = 5"),
    ("thread_sleeps", "sleep(1)", "sleepyHead = true"),
    ("bitwise_ops", "a << 2", "a != b"),
    ("sync_locks", "lock.lock()", "let lock = NSLock()"),
    # immutability_locks is None since #2772 (`let` is the ordinary binding -- the
    # rust-vs-swift inversion); pinned in test_immutability_locks_contract_2772.py.
    ("cleanup", "conn.close()", "closeableResource = true"),
    ("encapsulation", "private var x = 5", "privateKeyHash = compute()"),
    ("listeners", "view.onAppear(perform: { })", "view.onDisappear { }"),
    ("test_skip", "XCTSkip", "doubleValue = 5.0"),
    ("serialization_parsing", "JSONDecoder().decode(Foo.self, from: data)", "jsonString = String(data: data)"),
    ("regex_execution", "let re = try Regex(pattern)", "regexPattern = String"),
    ("time_date_logic", "let d = Date()", "dateString = formatter.string(from: date)"),
    (
        "ipc_rpc_bridges",
        "let c = NSXPCConnection(serviceName: n)",
        "URLSession.shared.dataTask(with: url)",
    ),  # ruling 2026-12-29 (#12170): HTTP is io's
    # DEEP ADVERSARIAL CASES
    ("branch", "repeat { x += 1 } while x < 3", "throws(Error)"),  # 2822 corollary 1
    ("branch", "let v = a ? b : c", "try? perform()"),  # #8895: try? is an optional, the ternary is the decision
    ("branch", "for await item in stream {", "formatItem(stream)"),
    ("branch", "guard x > 0 else { return }", "catch let error as NSError {"),  # 2822 corollary 1
    ("branch", "} else {", "defer { cleanup() }"),  # 2822: post-block else is the arm
    ("branch", "guard let x = y else { return }", "let guardValue = 5"),
    ("args", "func foo(a: (((Int) -> Void)?)) {", "let foo = 5"),
    ("args", "{ [weak self, unowned delegate] in", "let inValue = 5"),
    ("args", "{ in", "a = b"),
    ("args", "func complex<T: Collection<Array<Int>>>(a: T) {", "struct Foo {"),
    ("args", "init?(a: @escaping (Int) -> Void) {", "let initializer = 5"),
    ("args", "subscript<T>(index: Int) -> T {", "let subscript_val = 5"),
    ("args", '{ () in print("foo") }', "if let foo = bar {"),
    ("func_start", "nonisolated(unsafe) func qux() {", "let qux = 5"),
    ("func_start", "func complex<T: Collection<Array<Int>>>(a: T) {", "let a = 5"),
    ("func_start", "@available(iOS 15, *) @objc(myFunc) func foo() {", "var foo = 5"),
    ("func_start", "fileprivate final class func doSomething() {", "let classFunc = 5"),
    ("func_start", "mutating func update() {", "let mutate = true"),
    ("func_start", "@_specialize(where T == Int) public func compute<T>() {", "let spec = true"),
    ("class_start", "indirect enum List<T> { case empty }", "func indirectEnum() {}"),
    ("class_start", "@MainActor final class Foo {", "let foo = 5"),
    ("class_start", "public macro stringify<T>", "var stringify = 5"),
    ("class_start", "@objc(MyCustomActor) distributed actor CustomActor {", "let actorVal = 5"),
    ("class_start", "fileprivate final class MyClass<T, U> where T: Equatable {", "func myClass() {}"),
    ("class_start", "@available(*, unavailable) struct Unusable {", "let available = false"),
    ("structural_boundaries", "func foo()", "func_name = 5"),
    ("structural_boundaries", "init()", "initial = 5"),
    ("structural_boundaries", "subscript(index: Int) -> Int", "subscript_val = 5"),
    ("structural_boundaries", "associatedtype Element: Equatable", "let type = 5"),
    ("structural_boundaries", "consume x", "let consume = 5"),
    ("structural_boundaries", "borrow y", "let borrow = 5"),
    ("structural_boundaries", "discard self", "let discard = 5"),
]


@pytest.mark.parametrize("signature,positive,negative", _SWIFT_SIMPLE_CASES)
def test_swift_signature_positive_and_negative(signature, positive, negative):
    pattern = SWIFT_RULES[signature]
    assert pattern is not None, f"swift's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"swift {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"swift {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_swift_safety_try_and_as_optional_boundary_regression():
    """
    Regression test: `try\\?`/`as\\?` both end on `?` (non-word), so the
    shared trailing \\b could never fire -- whatever follows these
    operators (a space, then the expression) is never a word character.
    Neither of Swift's two most common error-softening operators ever
    matched.
    """
    pattern = SWIFT_RULES["safety"]
    assert pattern.search("let x = try? foo()"), "try? still didn't match"
    assert pattern.search("let y = value as? String"), "as? still didn't match"
    assert pattern.search("guard let x = value else { return }")


def test_swift_io_data_and_write_boundary_regression():
    """
    Regression test: `Data\\(contentsOf:`/`write\\(to:` both end on `:`
    (non-word), so the shared trailing \\b could never fire. Neither ever
    matched.
    """
    pattern = SWIFT_RULES["io"]
    assert pattern.search("let d = Data(contentsOf: url)"), "Data(contentsOf: still didn't match"
    assert pattern.search("try data.write(to: fileURL)"), "write(to: still didn't match"
    assert pattern.search("let fm = FileManager.default")


def test_swift_test_skip_is_not_a_test_double():
    """#12170 (owner ruling 2026-12-26): a mock, stub, fake or double is not a skipped test."""
    pattern = SWIFT_RULES["test_skip"]
    assert pattern.search("XCTSkip")
    for double in ("double()", "mock(FooService.self)", "stub()", "fake()"):
        assert not pattern.search(double), double


def test_swift_ambiguity_sweep_shared_literals_are_not_bugs():
    """
    Documents 5 pairs/collisions the automated ambiguity sweep flagged:
    api<->class_start ("open"/"package"/"public"), class_start<->
    dead_code ("actor"/"class"/"extension"/"struct"), events<->
    ipc_rpc_bridges ("NotificationCenter"), io<->ipc_rpc_bridges
    ("URLSession"), macros<->telemetry ("error"/"warning"). All confirmed
    non-bugs: api/class_start correctly co-firing as BOTH true on the
    same `public class Foo {` line is intentional (public is a visibility
    marker, class Foo is a declaration -- not a collision); dead_code's
    `//` prefix disambiguates it from class_start; NotificationCenter is
    genuinely dual-classified (a pub/sub bridge is also an IPC-like
    mechanism) -- intentional, not a false collision; and
    macros's `#error`/`#warning` (compile-time directives) never collide
    with telemetry's `.error`/`.warning` (log-level method calls) since
    they're structurally distinct tokens, confirmed empirically.
    """
    api = SWIFT_RULES["api"]
    class_start = SWIFT_RULES["class_start"]
    dead_code = SWIFT_RULES["dead_code"]
    events = SWIFT_RULES["events"]
    ipc = SWIFT_RULES["ipc_rpc_bridges"]
    io = SWIFT_RULES["io"]
    macros = SWIFT_RULES["macros"]
    telemetry = SWIFT_RULES["telemetry"]

    live_class = "public class Foo {"
    assert api.search(live_class) and class_start.search(live_class), (
        "both api and class_start should legitimately match the same public class declaration"
    )

    commented_class = "// class Foo {"
    assert dead_code.search(commented_class)
    assert not class_start.search(commented_class)

    nc = "NotificationCenter.default.post(name: .foo, object: nil)"
    assert events.search(nc) and ipc.search(nc)

    us = "URLSession.shared.dataTask(with: url)"
    assert io.search(us) and not ipc.search(us)  # ruling 2026-12-29 (#12170): HTTP is io's

    assert macros.search('#error("compile time error")')
    assert not telemetry.search('#error("compile time error")')
    assert telemetry.search('logger.error("runtime error")')
    assert not macros.search('logger.error("runtime error")')


def test_swift_test_vs_regex_execution_no_false_collision():
    """
    Known ambiguity pattern from the issue template (TypeScript's
    `myRegex.test('x')` colliding with its test-framework `.test(`):
    swift's `test` signature only matches XCTest barewords/`@Test`/
    `#expect`/`#require`, never a `.range(of:...)` regex method call, so
    it doesn't collide with `regex_execution`.
    """
    test_pattern = SWIFT_RULES["test"]
    regex_pattern = SWIFT_RULES["regex_execution"]
    snippet = "s.range(of: pattern, options: .regularExpression)"
    assert regex_pattern.search(snippet)
    assert not test_pattern.search(snippet), "test incorrectly matched a regex method call"


def test_swift_explicit_casts_and_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (C's cast syntax
    overlapping pointer-asterisk repetition): swift's explicit_casts
    (`as? Type`/`Int(...)`/etc.) and pointers (`UnsafeMutablePointer<T>`/
    `.pointee`) don't share tokens and fire independently.
    """
    casts = SWIFT_RULES["explicit_casts"]
    pointers = SWIFT_RULES["pointers"]
    assert casts.search("let x = value as? String")
    assert not casts.search("UnsafeMutablePointer<Int>"), "explicit_casts incorrectly matched an unsafe pointer type"
    assert pointers.search("UnsafeMutablePointer<Int>")
    assert not pointers.search("let x = value as? String"), "pointers incorrectly matched an explicit cast"


def test_swift_redos_immunity_sweep():
    """
    Issue #1070: swift had zero per-language ReDoS regression coverage.
    `args`/`func_start` both use the 1-level-nesting-trick paren stepper
    (the escaping-closure shield) plus a generic-parameter stepper
    `(?:[^<>]|<[^<>]*>)*` -- the "nested quantifiers" shape epic #518
    flagged repeatedly elsewhere. Diagnosed clean via `check_redos_scaling`
    (consistent ~2x-per-doubling ratios) before writing these as permanent
    regression pins.
    """
    assert_redos_immune(SWIFT_RULES["args"], "func foo(" + "(" * 100000, timeout_sec=3.0)
    assert_redos_immune(SWIFT_RULES["args"], "func foo<" + "<" * 100000, timeout_sec=3.0)
    assert_redos_immune(SWIFT_RULES["func_start"], "func foo<" + "<" * 100000, timeout_sec=3.0)
    assert_redos_immune(SWIFT_RULES["class_start"], "@a(" + "a" * 100000, timeout_sec=3.0)


# ==============================================================================
# SWIFT: `api`'s BARE `open` FALSE-POSITIVE REGRESSION (#2544)
# ==============================================================================
# Found by the #1096 control corpus: `open` was bundled into api's bare
# `\b(?:public|open|package)\b` alternative, so it matched the word
# anywhere -- a string literal, ordinary prose, any non-declaration use --
# not only its one real meaning in Swift: an access modifier immediately in
# front of a declaration keyword. Fixed by giving `open` its own
# alternative that requires a declaration keyword after it, with a bounded
# stepper for the other modifiers Swift legally stacks in between (a first
# cut required the keyword *immediately* after `open` and silently scored
# 0 on every stacked-modifier declaration -- see
# test_swift_api_open_stacked_modifiers_valid below). `public`/`package`
# are untouched -- the issue was filed against `open` specifically -- and
# are covered by the existing `api` case in _SWIFT_SIMPLE_CASES above.
_SWIFT_API_OPEN_CASES = {
    "valid": [
        ("open class Foo {}", "open class"),
        ("open func bar() {}", "open func"),
        ("open var x = 5", "open var"),
        ("    open func bar() {}", "open func"),
    ],
    "invalid": [
        'let note = "if eval fails, try open"',
        "openFile(path)",
        "open(path)",
    ],
}

# Legal Swift modifier-stacking combinations between `open` and the
# declaration keyword it modifies -- all real, all silently scored 0 by
# the first (adjacency-only) cut of this fix.
_SWIFT_API_OPEN_STACKED_MODIFIER_CASES = [
    ("open override func viewDidLoad() {}", "open override func"),
    ("open private(set) var count = 0", "open private(set) var"),
    ("open final class Sealed {}", "open final class"),
    ("open weak var delegate: D?", "open weak var"),
    ("open class func factory() {}", "open class func"),
    ("open static let shared = X()", "open static let"),
]


@pytest.mark.parametrize("payload,expected", _SWIFT_API_OPEN_CASES["valid"])
def test_swift_api_open_declaration_position_valid(payload, expected):
    assert_valid_match(SWIFT_RULES["api"], payload, expected, "swift.api.open")


@pytest.mark.parametrize("payload,expected", _SWIFT_API_OPEN_STACKED_MODIFIER_CASES)
def test_swift_api_open_stacked_modifiers_valid(payload, expected):
    assert_valid_match(SWIFT_RULES["api"], payload, expected, "swift.api.open.stacked")


@pytest.mark.parametrize("payload", _SWIFT_API_OPEN_CASES["invalid"])
def test_swift_api_open_non_declaration_position_invalid(payload):
    assert not SWIFT_RULES["api"].search(payload), (
        f"[swift.api.open] incorrectly matched a non-declaration use of 'open': {payload!r}"
    )


def test_swift_api_open_real_world_attribute_prefix_still_matches():
    """
    Real Swift (Alamofire's Session.swift) puts an attribute before `open`
    on the same line: `@_spi(WebSocket) open func webSocketRequest(...)`.
    The fix deliberately does not anchor `open` to column-0/line-start
    (unlike the sketch in #2544), specifically so this common shape still
    counts -- an anchored version would have swapped one false-positive
    class for a false-negative one.
    """
    assert SWIFT_RULES["api"].search("@_spi(WebSocket) open func webSocketRequest(_ url: URL) {")


def test_swift_api_open_redos_immunity():
    """
    The modifier stepper between `open` and the declaration keyword is
    bounded (`{0,4}`), not unbounded (`*`), specifically because an
    unbounded nested quantifier over a `[ \t]+`-separated alternation is a
    classic ReDoS shape. Pins that the bound holds under adversarial
    stacking of the modifier word itself.
    """
    assert_redos_immune(SWIFT_RULES["api"], "open " + "final " * 40000 + "func", timeout_sec=3.0)


def test_swift_doc_block_and_line_marker_count_once_regression():
    """
    #2672: `/\\*\\*`/`///` and the markup tags (`- parameter`, `- returns:`,
    ...) were independent alternatives, so a `///` comment with a tag on
    the same line (e.g. `/// - parameter x:`) counted twice -- the #2658
    shape. Off-corpus only (the rosetta corpus plants one of {marker, tag}
    for swift, so this does not move the corpus). Block form pairs into a
    single bounded (0,15000 chars) non-greedy span; the line-marker form
    (`///`) now swallows the rest of its line -- tag included -- as one
    hit.
    """
    doc = SWIFT_RULES["doc"]

    block = "/**\n * - parameter x: in\n */\n"
    assert len(doc.findall(block)) == 1, "a single /** doc block must count once, not once per tag"

    one_line = "/// - parameter x: in\n"
    assert len(doc.findall(one_line)) == 1, "a single `///` line with a tag must count once, not twice"

    two_lines = "/// - parameter x: in\n/// - returns: out\n"
    assert len(doc.findall(two_lines)) == 2, "two `///` lines still count once per line (explicit non-goal)"


def test_swift_doc_bare_tag_outside_marker_still_counts_regression():
    """#2672: a markup tag outside any `///`/`/**` marker must still count."""
    doc = SWIFT_RULES["doc"]
    assert doc.search("- warning: leftover outside any doc comment")


def test_swift_doc_block_redos_immune_regression():
    """#2672 ReDoS probes: unterminated `/**` and a very long unterminated `///` line must fail closed quickly."""
    assert_redos_immune(SWIFT_RULES["doc"], "/**" + "x" * 200000, timeout_sec=3.0)
    assert_redos_immune(SWIFT_RULES["doc"], "///" + "x" * 200000, timeout_sec=3.0)


def test_swift_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    `public`/`package` were the two alternatives this rule did not anchor,
    so they matched `let package = Package(...)` and the word in a string.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = SWIFT_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("public var description: String {"), "public property"
    assert api.search("package func helper() {}"), "package-level function"
    assert api.search("open class Foo {"), "open class (kept)"

    # Not declarations -- must not match.
    assert not api.search('let package = Package(name: "Alamofire",'), "variable named package"
    assert not api.search('"No public keys were found."'), "keyword in a string literal"


@pytest.mark.parametrize(
    "line",
    [
        'let r = s.range(of: "a+", options: .regularExpression)',
        "if (s).range(of: p, options: .regularExpression) != nil {}",
        "let r = names[0].range(of: p, options: [.regularExpression])",
    ],
)
def test_swift_regex_execution_range_of_fires_after_non_word(line):
    """`.range(of:...regularExpression` fired only right after a word char (#4108)."""
    assert SWIFT_RULES["regex_execution"].search(line)


def test_swift_regex_execution_range_of_needs_regular_expression():
    assert not SWIFT_RULES["regex_execution"].search('let r = s.range(of: "a")')


# #8895: branch counts decisions, not optional types/chains, `for` labels, enum cases
@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("func optionalType(_ x: Int?) -> Int? { return x }", 0),
        ("func chaining(_ s: String?) -> Int { return s?.count ?? 0 }", 1),
        ("func labelFor(for item: Int) -> Int { return item }", 0),
        ("func realIf(_ a: Int) -> Int { if a > 1 { return 1 }; return 0 }", 1),
        ("let v = a ? b : c", 1),
        ("let v = a\n    ? b\n    : c", 1),
        ("let m: [String: Int?] = [:]; let n = x?[0]; let o = y as? Int", 0),
        ("let x = try? f()", 0),
        ("f(for: x)", 0),
        ("g(a, for: x)", 0),
        ("for x in xs { }", 1),
        ("for await x in s { }", 1),
        (
            "switch x {\ncase .a: break\ncase let (p, q) where p > q:\n    break\ndefault: break\n}",
            4,
        ),  # ruling 2026-12-29 (#12170): not the three breaks
        ("case 1: return x", 1),
        ("enum E {\n    case a, b\n    case c(x: Int)\n    case d = 1\n}", 0),
        ("let d = FileManager.default; let default1 = 2", 0),
    ],
)
def test_swift_branch_counts_decisions_not_types_labels_or_enum_cases_8895(src, expected):
    assert len(SWIFT_RULES["branch"].findall(src)) == expected


# #9341: keyword families on the pinned-corpus red cells (io, time_date_logic, regex_execution, bitwise_ops)
def _swift_equation(key: str, code: str) -> int:
    from gitgalaxy.core.detector import StructuralExtractor

    return StructuralExtractor("swift", LANGUAGE_DEFINITIONS).splice(code, "")["equations"][key]


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("let m = 1 << 14", 1),
        # #12200: author count error: the line holds two operators (`&>>` and `&`); 1 was what the old rule saw.
        ("let m = (buf &>> n) & mask", 2),
        ("let x = a ^ b", 1),
        ("let x = ~mask", 1),
        ('let s = "~!@#$%^&*()"', 0),
        ('let s = "1 << 2"', 0),
        ('let s = "&;!$\'(),/:=?@~"', 0),
        ("// a ^ b", 0),
    ],
)
def test_swift_bitwise_ops_skips_literals_9341(src, expected):
    assert _swift_equation("bitwise_ops", src) == expected


@pytest.mark.parametrize(
    "line",
    [
        "let d = Date()",
        "let d = Date(timeIntervalSince1970: 0)",
        "let t = Date.now",
        "let e = Int(modifiedAt.timeIntervalSince1970)",
        "let u = d.timeIntervalSinceNow",
        "let n = d.addingTimeInterval(5)",
        "let f = ISO8601DateFormatter()",
        "let c = DateComponents(year: 1)",
        'let z = TimeZone(identifier: "UTC")',
        "let c = ContinuousClock()",
        "let t = Duration.seconds(1)",
    ],
)
def test_swift_time_date_logic_counts_clock_calendar_duration_9341(line):
    assert SWIFT_RULES["time_date_logic"].search(line)


@pytest.mark.parametrize(
    "line",
    [
        "Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in }",
        "let update = x.updateDate",
        "let s = candidate.name",
    ],
)
def test_swift_time_date_logic_skips_timers_and_lookalikes_9341(line):
    assert not SWIFT_RULES["time_date_logic"].search(line)


@pytest.mark.parametrize(
    "line",
    [
        "let d = try Data(contentsOf: url)",
        "let t = try String(contentsOfFile: path)",
        "let t = try String(contentsOf: url)",
        "try d.write(to: url)",
    ],
)
def test_swift_io_reads_data_and_string_from_contents_9341(line):
    assert SWIFT_RULES["io"].search(line)


@pytest.mark.parametrize("line", ["let t = String(repeating: x, count: 2)", "let d = Data(count: 4)"])
def test_swift_io_skips_in_memory_constructors_9341(line):
    assert not SWIFT_RULES["io"].search(line)


def test_swift_regex_execution_replacing_occurrences_regular_expression_9341():
    assert SWIFT_RULES["regex_execution"].search(
        's.replacingOccurrences(of: "a+", with: "", options: .regularExpression)'
    )
    assert not SWIFT_RULES["regex_execution"].search('s.replacingOccurrences(of: "a", with: "b")')


# ---- #11121: the rest of the XCTest and Swift Testing vocabulary, as the parser oracle reads it ----


@pytest.mark.parametrize(
    "src",
    [
        'XCTFail("x")',
        "let v = try XCTUnwrap(opt)",
        "override func setUpWithError() throws {",
        "override func tearDownWithError() throws {",
        "wait(for: [exp], timeout: 1)",
        "await fulfillment(of: [exp])",
        'let e = expectation(description: "done")',
        "waitForExpectations(timeout: 1)",
        "addTeardownBlock { }",
        'Issue.record("bad")',
        "withKnownIssue { try f() }",
        "let s = XCTestSuite(name: n)",
    ],
)
def test_swift_test_counts_the_rest_of_the_framework_vocabulary_11121(src):
    assert SWIFT_RULES["test"].search(src)


@pytest.mark.parametrize(
    "src",
    [
        "wait(timeout)",
        "measure(x)",
        "expectation(of: x)",
        "let waiter = XCTVaporRequest()",
        "fulfillment = 3",
        "recordIssue(x)",
    ],
)
def test_swift_test_bare_everyday_words_still_do_not_count_11121(src):
    assert not SWIFT_RULES["test"].search(src)
