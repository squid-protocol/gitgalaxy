"""kotlin strict structural-signature coverage.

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

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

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


def test_kotlin_regex_and_gson_boundary_regression():
    """
    Also fixes a distinct, deeper bug: `Regex\\(\\)` required LITERALLY
    empty parens, but Kotlin's `Regex` class has no zero-arg constructor
    -- real usage is always `Regex(pattern)`, which never matched even
    setting the boundary bug aside. Widened to `Regex\\(`.
    """
    r = LANGUAGE_DEFINITIONS["kotlin"]["rules"]
    assert r["serialization_parsing"].search("val gson = Gson()")
    assert r["regex_execution"].search('val r = Regex("[0-9]+")'), (
        "Regex(pattern) -- the only real constructor form -- still didn't match"
    )
    assert r["regex_execution"].search('val r = "abc".toRegex()')


# ==============================================================================
# KOTLIN: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #592)
# ==============================================================================
KOTLIN_RULES = LANGUAGE_DEFINITIONS["kotlin"]["rules"]

_KOTLIN_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "when (x) {", "val whenTime = 5"),
    ("branch", "} else {", "val ifBlock = IfBlock()"),
    ("branch", 'val name = user?.name ?: "Unknown"', "val effort = 5"),
    ("branch", "if (a && b || c) {", "val tryBlock = 1"),
    ("branch", "do { work() } while (x)", "try { doWork() } catch (e: Exception) {"),  # 2822 corollary 1
    ("branch", "do { x++ } while (x < 10)", "fun differentiate()"),
    ("args", "fun foo(x: (Int) -> String) {", "val func = foo(x, y)"),
    ("args", "fun <T : Comparable<T>> sort(list: List<T>) {", "class Foo(val x: Int)"),
    ("args", "constructor(name: String, age: Int) {", "if (a < b && c > d)"),
    ("args", "fun com.example.MyClass.extension(x: Int) {", "{ println(it) }"),
    ("args", "fun `weird name with spaces`(x: Int) {", "val args = arrayOf()"),
    ("args", "{ x: Int, y: Int ->", 'map.get("x")'),
    ("args", "fun foo(a: List<Map<String, Int>>) {", "funCall()"),
    ("args", "val f = fun(x: Int) { }", "val x = y"),
    (
        "func_start",
        "@JvmStatic\n@JvmOverloads\npublic final suspend inline fun <T> `my func`() {",
        "val function = { }",
    ),
    ("func_start", "context(Logger, Env)\nfun doWork() {", "funCall()"),
    ("func_start", 'override fun toString(): String = ""', "class funTime {"),
    ("func_start", "init {", "val x = y"),
    ("func_start", "constructor() : this(0)", 'map.get("x")'),
    ("func_start", "fun <T, U : List<T>> genericFunc() {", "val foo = 1"),
    ("func_start", "internal expect fun platformSpecific(): Int", "val y = 2"),
    ("func_start", "@OptIn(ExperimentalCoroutinesApi::class)\nsuspend fun fetch() {", "val z = 3"),
    ("func_start", "fun com.example.MyClass.extension(x: Int) {", "val a = 4"),
    ("class_start", "public final data class User(val name: String)", "val klass = classOf()"),
    ("class_start", "internal sealed interface ASTNode {", "fun classify() {"),
    ("class_start", "companion object Factory {", "object : Runnable {"),
    ("class_start", "companion object {", "val myObj = object { }"),
    ("class_start", "enum class Color {", "val a = 1"),
    ("class_start", "value class Password(val s: String)", "val b = 2"),
    ("class_start", "@Serializable\nprivate actual inner class `weird class`", "val c = 3"),
    ("structural_boundaries", "package com.example", "val structural = 1"),
    ("structural_boundaries", "import java.util.*", "val pkg = 1"),
    ("structural_boundaries", "return", "val packageId = 5"),
    ("structural_boundaries", "class Foo", "val returnCode = 0"),
    ("structural_boundaries", "interface Bar", "val classType = 1"),
    ("structural_boundaries", "object Baz", 'val importPath = ""'),
    ("structural_boundaries", "fun doWork()", "funCall()"),
    ("structural_boundaries", "typealias Name = String", "val x = 1"),
    ("safety", "val x = require(x > 0)", "val isValid = true"),
    ("safety_bypasses", "val x = value!!", "val x = value?.let { it }"),
    ("high_risk_execution", "exitProcess(1)", "Runtime.version()"),
    ("io", "val f = File(path)", "val hash = FileUtils.hash(path)"),
    ("api", "public fun foo() {}", "private fun foo() {}"),
    ("state_mutation", "count = 1", "var count = 0"),  # #2765: a declaration is not a write
    ("dead_code", "// fun foo() {}", "// this is deprecated, remove later"),
    ("doc", "/** A doc comment */", "/* internal note, not exported */"),
    ("test", "assertEquals(a, b)", "computeTotal(a, b)"),
    ("concurrency", "launch { compute() }", "fun compute() { return result }"),
    ("ui_framework", "@Composable\nfun Foo() {}", "fun calculateTotal(items: List<Item>): Double {"),
    ("closures", "{ x -> x * 2 }", '{ println("hi") }'),
    ("globals", "companion object", 'val userName = "joe"'),
    ("decorators", "@JvmStatic", "// uses JvmStatic annotation"),
    ("generics", "fun <T> foo(x: T) {}", "if (a < b) return"),
    ("comprehensions", "list.map { it * 2 }", "list.sortedBy { it.name }"),
    ("scientific", "kotlin.math.sqrt(4.0)", "val distance = calculateDistance(a, b)"),
    ("reflection_metaprogramming", "Foo::class", "val instance = Foo()"),
    ("import", "import kotlin.collections.List", "// import kotlin.collections.List (removed)"),
    ("ownership", "@author Jane Doe", "// Reviewed by: Jane Doe"),
    ("planned_debt", "// TODO: refactor", "// DONE: refactored, no further action"),
    ("fragile_debt", "// HACK: workaround", "// NOTE: applied a clean, permanent fix"),
    ("spec_exposure", "// [SPEC-123] implements the contract", "// [TICKET-456] fix later"),
    ("ssr_boundaries", "call.respond(HttpStatusCode.OK)", "call.enqueue(callback)"),
    (
        "events",
        "sharedFlow.emit(value)",
        "flow.collect { value -> use(value) }",
    ),  # ruling 2026-12-29 (#12170): a handler hookup is listeners'
    ("dependency_injection", "@Inject\nlateinit var foo: Foo", "val item = repository.getById(id)"),
    ("pointers", "val p: CPointer<IntVar>", "val p: IntArray = IntArray(5)"),
    ("memory_alloc", "memScoped { }", "val list = mutableListOf<Int>()"),
    ("telemetry", 'Log.i("tag", "message")', "Log.getName()"),
    ("debug_prints", 'println("debug")', "printer.printLabel()"),
    ("explicit_casts", "x as String", 'val note = "referred to as legacy code"'),
    ("panics_and_aborts", 'throw RuntimeException("err")', "val result = compute()"),
    ("thread_sleeps", "delay(1000)", "Thread.currentThread().name"),
    ("bitwise_ops", "a xor b", "val valid = a && b"),
    ("sync_locks", "mutex.withLock { n++ }", "val mutex = Mutex()"),
    ("immutability_locks", "const val X = 5", "val x = 5"),  # #2772 C1: `val` is the ordinary binding
    ("cleanup", "conn.close()", "conn.closeQuietly()"),
    ("encapsulation", "private val x = 5", "public val x = 5"),
    ("listeners", "button.setOnClickListener { doThing() }", "button.performClick()"),
    ("test_skip", "@Ignore", "@Test"),
    ("serialization_parsing", "Json.decodeFromString(str)", "val json = Json { prettyPrint = true }"),
    ("regex_execution", "Regex(pattern)", "val regexLibrary = RegexUtils.compile(pattern)"),
    ("time_date_logic", "Instant.now()", "val rate = ClockUtils.tick()"),
    ("ipc_rpc_bridges", "val intent = Intent(this, Foo::class.java)", "val intentFilter = IntentFilter()"),
]


@pytest.mark.parametrize("signature,positive,negative", _KOTLIN_SIMPLE_CASES)
def test_kotlin_signature_positive_and_negative(signature, positive, negative):
    pattern = KOTLIN_RULES[signature]
    assert pattern is not None, f"kotlin's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"kotlin {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"kotlin {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_kotlin_ipc_rpc_bridges_empty_args_boundary_regression():
    """
    Regression test: `Intent\\(`/`HttpClient\\(` both end on `(`
    (non-word), so the shared trailing \\b only fired when a word char
    immediately followed the paren -- true for the common
    `Intent(this, Foo::class.java)` form, but never for the zero-argument
    form (`HttpClient()`).
    """
    pattern = KOTLIN_RULES["ipc_rpc_bridges"]
    assert pattern.search("val client = HttpClient()"), "the zero-argument HttpClient() form still didn't match"
    assert pattern.search("val intent = Intent(this, Foo::class.java)")
    assert pattern.search("BroadcastReceiver receiver;")


def test_kotlin_events_and_listeners_trailing_lambda_regression():
    """
    Regression test: `events` and `listeners` both required a literal
    `(`, but Kotlin's idiomatic SAM-conversion trailing-lambda form
    (`flow.collect { value -> ... }`, `button.setOnClickListener { ... }`,
    omitting the parens entirely) is the dominant real-world style --
    more common than the parenthesized form. Widened both to accept
    either `(` or `{`.
    """
    # ruling 2026-12-29 (#12170): `.collect` hooks up a handler, so only listeners counts it.
    events = KOTLIN_RULES["events"]
    listeners = KOTLIN_RULES["listeners"]
    assert not events.search("flow.collect { value -> use(value) }")
    assert listeners.search("flow.collect { value -> use(value) }"), (
        "the trailing-lambda .collect { } form still didn't match"
    )
    assert listeners.search("flow.collect(collector)")
    assert listeners.search("button.setOnClickListener { doThing() }"), (
        "the trailing-lambda setOnClickListener { } form still didn't match"
    )
    assert listeners.search("button.setOnClickListener(listener)")
    assert not listeners.search("val collection = List(5) { it }"), (
        "listeners incorrectly matched an unrelated List(...) { ... } constructor call"
    )


def test_kotlin_ambiguity_sweep_shared_literals_are_not_bugs():
    """
    Documents 2 pairs the automated ambiguity sweep flagged: args<->
    dead_code (sharing "fun"), class_start<->func_start (sharing
    visibility/inheritance modifiers like "public"/"open"/"abstract").
    Both confirmed non-bugs: class_start/func_start correctly co-firing
    as mutually exclusive on the same declaration (one anchors a class,
    the other a function) is intentional; dead_code's `//` comment-prefix
    requirement disambiguates it from func_start/class_start, but (as
    with several other languages closed earlier in this sweep) `args`
    itself isn't comment-aware and still matches a bareword "fun" inside
    a commented-out line -- an accepted, pre-existing design limit (args
    isn't line-anchored), not a new bug, consistent with the same
    finding already documented for perl/solidity/dart/go/ruby/scala/
    swift's own ambiguity sweeps.
    """
    args = KOTLIN_RULES["args"]
    dead_code = KOTLIN_RULES["dead_code"]
    class_start = KOTLIN_RULES["class_start"]
    func_start = KOTLIN_RULES["func_start"]

    live_fun = "fun foo() {"
    assert args.search(live_fun)
    assert not dead_code.search(live_fun)

    commented_fun = "// fun foo() {"
    assert dead_code.search(commented_fun)
    assert not func_start.search(commented_fun), "func_start incorrectly matched a commented-out fun"

    public_class = "public class Foo {"
    assert class_start.search(public_class) and not func_start.search(public_class)
    public_fun = "public fun foo() {"
    assert func_start.search(public_fun) and not class_start.search(public_fun)


def test_kotlin_test_vs_regex_execution_no_false_collision():
    """
    Known ambiguity pattern from the issue template (TypeScript's
    `myRegex.test('x')` colliding with its test-framework `.test(`):
    kotlin's `test` signature only matches `@Test`-style annotations,
    `assert*(`/`mockk`/`spyk`/`test(` barewords, or `shouldBe`/`every`/
    `verify` calls -- never a bare `.test(`-style regex method, so it
    doesn't collide with `regex_execution`'s `Regex(`/`.matchEntire(`/
    `.toRegex(` forms.
    """
    test_pattern = KOTLIN_RULES["test"]
    regex_pattern = KOTLIN_RULES["regex_execution"]
    snippet = "myRegex.matchEntire(input)"
    assert regex_pattern.search(snippet)
    assert not test_pattern.search(snippet), "test incorrectly matched a regex method call"


def test_kotlin_explicit_casts_and_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (C's cast syntax
    overlapping pointer-asterisk repetition): kotlin's explicit_casts
    (`as Type`/`.toInt()`/etc.) and pointers (`CPointer<T>`/
    `COpaquePointer`) don't share tokens and fire independently.
    """
    casts = KOTLIN_RULES["explicit_casts"]
    pointers = KOTLIN_RULES["pointers"]
    assert casts.search("x as String")
    assert not casts.search("val p: CPointer<IntVar>"), "explicit_casts incorrectly matched a Kotlin/Native pointer"
    assert pointers.search("val p: CPointer<IntVar>")
    assert not pointers.search("x as String"), "pointers incorrectly matched an explicit cast"


def test_kotlin_redos_immunity_sweep():
    """
    Issue #1070: kotlin had zero per-language ReDoS regression coverage.
    `args`/`func_start` both use the 1-level-nesting-trick paren stepper
    plus a generic-parameter stepper `(?:[^<>]|<[^<>]*>)*`, and
    `decorators` has an unbounded dotted-chain repeat -- the "nested
    quantifiers" and "alternation" shapes epic #518 flagged repeatedly.
    Diagnosed clean via `check_redos_scaling` (consistent ~2x-per-doubling
    ratios) before writing these as permanent regression pins.
    """
    assert_redos_immune(KOTLIN_RULES["args"], "fun foo(" + "(" * 100000, timeout_sec=3.0)
    assert_redos_immune(KOTLIN_RULES["args"], "fun foo<" + "<" * 100000, timeout_sec=3.0)
    assert_redos_immune(KOTLIN_RULES["func_start"], "fun foo<" + "<" * 100000, timeout_sec=3.0)
    assert_redos_immune(KOTLIN_RULES["class_start"], "@a(" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(KOTLIN_RULES["decorators"], "@a" + ".a" * 50000, timeout_sec=3.0)


def test_kotlin_return_not_counted_as_branch_regression():
    """#2545: `return` must not phantom-count as a branch -- java, kotlin's own JVM
    sibling, doesn't count it either, and every early-return function was inflating
    branch mass with no real decision point. Still tracked under
    structural_boundaries (unaffected by this change)."""
    branch = KOTLIN_RULES["branch"]
    structural = KOTLIN_RULES["structural_boundaries"]

    assert not branch.search("return x"), "bare return must not count as branch"
    assert not branch.search("fun f(): Int { return 1 }"), "return in a real function must not count as branch"
    assert branch.search("if (x) return 1"), "the real if must still count as branch"
    assert len(branch.findall("if (x) return 1")) == 1, "only the if should match, not the return"
    assert structural.search("return x"), "return must still be tracked via structural_boundaries"


# ==============================================================================
# GLOBALS: `const val` vs bare `val` DISCRIMINATION (#2673)
# ==============================================================================
def test_kotlin_globals_const_val_vs_local_val_regression():
    """#2673: the single indented `val` alternative couldn't tell a
    `companion object { const val LIMIT = 5 }` (a real global) from a
    function-local `val TIMEOUT = 3000` (a false positive). `const val` is
    only legal at top level or on an object/companion object member -- a
    compile error inside a function body or on a regular class property --
    so `const val` is a global at any indentation, while a bare `val` is a
    global only at true column-0.

    Covers all six rows of the issue's verification table.
    """
    globals_rule = KOTLIN_RULES["globals"]

    # 1. top-level `const val` -- counts.
    assert len(globals_rule.findall("const val MAX = 10")) == 1

    # 2. top-level bare `val` (SCREAMING_CASE) -- counts.
    assert len(globals_rule.findall("val REGISTRY = mutableMapOf<String,Int>()")) == 1

    # 3. `const val` inside a nested `companion object` -- still counts (2
    #    hits total: the `companion object` keyword plus the const val).
    nested_companion = "class Foo {\n    companion object {\n        const val LIMIT = 5\n    }\n}"
    assert len(globals_rule.findall(nested_companion)) == 2

    # 4. `const val` inside a nested `object` -- 2 hits (the `object`
    #    keyword plus the const val).
    nested_object = "object Cfg {\n    const val TIMEOUT = 30\n}"
    assert len(globals_rule.findall(nested_object)) == 2

    # 5. function-local bare `val` -- was 1, now 0.
    assert len(globals_rule.findall("fun f() {\n    val TIMEOUT = 3000\n}")) == 0

    # 6. regular class property bare `val` -- was 1, now 0.
    assert len(globals_rule.findall("class Foo {\n    val TIMEOUT = 3000\n}")) == 0


def test_kotlin_globals_const_val_redos_immunity():
    """ReDoS probe on the new quantified `const val` alternative: a 100k-char
    identifier following `const val` (with no terminating `=`, forcing the
    engine to scan the whole run without a match) must resolve quickly."""
    assert_redos_immune(KOTLIN_RULES["globals"], "const val " + "a" * 100000, timeout_sec=3.0)


def test_kotlin_doc_block_counts_once_regression():
    """
    #2672: `/\\*\\*` and its tags (`@param`, `@return`, ...) were independent
    alternatives, so one KDoc block counted doc=2 -- the #2658 shape. Pair
    the block into a single bounded (0,15000 chars) non-greedy span so it
    counts once, regardless of how many tags it carries.
    """
    doc = KOTLIN_RULES["doc"]

    block = "/**\n * @param argv probe input\n */\n"
    assert len(doc.findall(block)) == 1, "a single KDoc block must count once, not once per tag"

    two_blocks = "/**\n * @param argv probe input\n */\nfun f() {}\n/**\n * @since again\n */\n"
    assert len(doc.findall(two_blocks)) == 2, "two separate KDoc blocks must still count as 2"


def test_kotlin_doc_bare_tag_outside_block_still_counts_regression():
    """#2672: a tag outside any KDoc block must still count."""
    doc = KOTLIN_RULES["doc"]
    assert doc.search("@since 1.0 outside any doc block")
    assert doc.search("@constructor outside any doc block")


def test_kotlin_doc_block_redos_immune_regression():
    """#2672 ReDoS probe: an unterminated `/**` must fail closed quickly, not hang."""
    assert_redos_immune(KOTLIN_RULES["doc"], "/**" + "x" * 200000, timeout_sec=3.0)


def test_kotlin_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    A bare `internal` matched the package segment of
    `import okhttp3.internal.<name>` -- a reference to another module's
    internals, the exact opposite of a public declaration.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = KOTLIN_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("public override fun clone(): Call"), "public override fun"
    assert api.search("internal val lock = Any()"), "internal val"

    # Not declarations -- must not match.
    assert not api.search("import okhttp3.internal.CONST_VERSION"), "`internal` inside an import path"

    # ReDoS detonation on a modifier run that never reaches a declaration.
    assert_redos_immune(api, "public " + "open " * 20000 + "@", timeout_sec=3.0)


def test_kotlin_when_method_call_is_not_a_branch_8034():
    """#8034: `.when(` is a method call (mocking DSLs), not the `when` expression."""
    branch = KOTLIN_RULES["branch"]
    for code in ("Mockito.when(repo.find(1))", "stub.when(x)", "a?.when(y)", "val whenTime = 5"):
        assert not branch.search(code), code
    for code in ("when (x) {", "val y = when {", "if (a) b else c"):
        assert branch.search(code), code
    assert len(branch.findall("val r = when (x) { 1 -> Mockito.when(y) }")) == 1


# --- #9423: Kotlin block comments NEST (recursive_block lexical family) ---------------------------------------
def _kotlin_code_stream(src: str, lang: str = "kotlin") -> str:
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    return Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(src, lang)["code_stream"]


def test_kotlin_is_the_recursive_block_family_9423():
    assert LANGUAGE_DEFINITIONS["kotlin"]["lexical_family"] == "recursive_block"


@pytest.mark.parametrize(
    "src",
    [
        "/* a /* b */ public class Hidden */\n",
        "/* a\n/* b */\npublic class Hidden\n*/\n",
        "/* a /* b /* c */ public class Hidden */ public class Hidden2 */\n",
        "// note /* not a block\n/* x */\n// public class Hidden\n",
    ],
    ids=["single_line_nest", "multi_line_nest", "triple_nest", "slash_slash_containing_open"],
)
def test_kotlin_nested_block_comment_is_all_comment_9423(src: str):
    assert "Hidden" not in _kotlin_code_stream(src)


def test_kotlin_code_after_a_closed_nest_still_counts_9423():
    code = _kotlin_code_stream("/* a /* b */ c */\npublic class Real\n")
    assert "public class Real" in code
    assert "Hidden" not in code


def test_kotlin_unterminated_nest_matches_the_rust_family_behaviour_9423():
    """An unclosed nest is left in the code stream (recursive_block's existing behaviour, same as rust); the
    code before it is untouched and the stream is not emptied."""
    src = "public class Before\n/* a /* b */ public class Hidden\n"
    code = _kotlin_code_stream(src)
    assert "public class Before" in code
    assert code == _kotlin_code_stream(src, "rust")


def test_kotlin_block_opener_inside_strings_is_not_a_comment_9423():
    code = _kotlin_code_stream('val a = "/*"\nval b = """/* raw"""\npublic class Real\n')
    assert "public class Real" in code


def test_kotlin_block_comment_with_multiline_backtick_span_keeps_every_line_9423():
    """A ``` fence inside a KDoc is a multi-line masked span: the stripped comment must still leave its newlines,
    or every later function anchors too early (span_anchor_audit)."""
    src = "/**\n * ```java\n * x()\n * ```\n */\nfun a()\nfun b()\n"
    code = _kotlin_code_stream(src)
    assert code.count("\n") == src.count("\n")
    assert code.split("\n")[5] == "fun a()"


@pytest.mark.parametrize("lang", ["kotlin", "rust"])
def test_closer_after_a_line_comment_marker_inside_a_block_still_closes_it_9423(lang):
    """Commented-out code often ends `return true; // back side*/`: the `//` is inside the block comment, so its
    `*/` closes the block. Deleting that line as a line comment left the block open and leaked the code."""
    src = "fun a()\n/*\nint x = 1; // note*/\nfun b()\n"
    code = _kotlin_code_stream(src, lang)
    assert "int x" not in code
    assert "fun b()" in code
    assert code.count("\n") == src.count("\n")


def test_line_comment_with_a_closer_outside_any_block_is_still_a_line_comment_9423():
    code = _kotlin_code_stream("fun a() // see */ here\nfun b()\n")
    assert "see" not in code
    assert "fun b()" in code


# ---- #11121: a `test` call of a name the file declares with `fun` is its own helper, not a framework call ----


def _kotlin_test_hits(code: str) -> list[str]:
    from gitgalaxy.core.detector import _kotlin_test_matches

    matches = list(LANGUAGE_DEFINITIONS["kotlin"]["rules"]["test"].finditer(code))
    return [m.group(0) for m in _kotlin_test_matches(code, matches)]


def test_kotlin_test_scope_filter_is_wired_11121():
    assert "kotlin_test_declared" in LANGUAGE_DEFINITIONS["kotlin"]["rules"]["_scope_filters"]["test"]


def test_kotlin_test_own_helper_and_its_bare_calls_are_not_counted_11121():
    code = 'private fun assertEager(m: String) {}\nfun t() { assertEager("x")\n assertEager("y") }\n'
    assert _kotlin_test_hits(code) == []


@pytest.mark.parametrize(
    "decl", ["fun <T> assertThat2(x: T) {}", "fun Foo.assertSame2(x: Int) {}", "private fun assertOk(x: Int) = x"]
)
def test_kotlin_test_declaration_forms_are_the_files_own_11121(decl):
    name = decl.split("(")[0].split()[-1].split(".")[-1]
    assert _kotlin_test_hits(decl + "\nfun t() { " + name + "(1) }\n") == []


def test_kotlin_test_framework_calls_still_count_11121():
    code = "class A {\n  @Test fun t() { assertEquals(1, 2)\n assertTrue(m) }\n}\n"
    assert _kotlin_test_hits(code) == ["@Test", "assertEquals(", "assertTrue("]


def test_kotlin_test_own_helper_does_not_hide_a_qualified_call_11121():
    code = "fun assertOk(x: Int) {}\nfun t() { mock.assertOk(1)\n assertTrue(b) }\n"
    assert _kotlin_test_hits(code) == ["assertOk(", "assertTrue("]


def test_kotlin_test_newline_after_identifier_is_not_a_declaration_11121():
    code = "fun t() {\n  val x = y\n  assertOk(x)\n}\n"
    assert _kotlin_test_hits(code) == ["assertOk("]


# ---- #10807: Kotlin test framework imports, JUnit/Mockito/MockK annotations, and non-double-counted backtick tests ----


@pytest.mark.parametrize(
    "line,expected",
    [
        ("import org.mockito.Mockito", 1),
        ("import org.mockito.junit.jupiter.MockitoExtension", 1),
        ("import org.junit.jupiter.api.AfterEach", 1),
        ("import org.junit.Assert.assertEquals", 1),
        ("import io.mockk.mockk", 1),
        ("import io.kotest.matchers.shouldBe", 1),
        ("import kotlin.test.assertEquals", 1),
        ("import org.assertj.core.api.Assertions.assertThat", 1),
        ("import com.google.common.truth.Truth.assertThat", 1),
        ("import com.example.MyService", 0),
        ("import com.example.testing.Helper", 0),
    ],
)
def test_kotlin_test_framework_imports_count_once_10807(line, expected):
    """C4 / #9623 / #10807: an import naming a testing framework counts once per import line."""
    assert len(_kotlin_test_hits(line + "\n")) == expected


@pytest.mark.parametrize(
    "code,expected",
    [
        ("@Before fun setUp() {}", 1),
        ("@AfterEach fun tearDown() {}", 1),
        ("@BeforeEach fun init() {}", 1),
        ("@BeforeAll fun initAll() {}", 1),
        ("@Mock lateinit var repo: Repo", 1),
        ("@ExtendWith(MockitoExtension::class)\nclass FooTest {}", 1),
        ("@MockK lateinit var svc: Svc", 1),
        ("val m = Mockito.mock(Foo::class.java)", 1),
        ("coEvery { svc.load() } returns 1\ncoVerify { svc.load() }", 2),
        ("@Test\nfun `should return true when valid`() {}", 1),
        ("fun `is`(x: Int) = x == 1", 0),
        ("@Testing fun f() {}", 0),
        ("@BeforeSave fun hook() {}", 0),
    ],
)
def test_kotlin_test_annotations_and_backtick_functions_10807(code, expected):
    assert len(_kotlin_test_hits(code)) == expected


@pytest.mark.parametrize(
    "src",
    [
        "class MainActivity",
        "class MainActivity : AppCompatActivity() {",
        "class Box<T>(val t: T)",
        "class Foo private constructor(x: Int)",
        "data class P(val a: Int)",
        "sealed interface Shape",
        "fun interface Callback {",
        "enum class Color {",
        "annotation class Marker",
        "object Region {}",
        "fun receiveEnum(arg: MyEnum) {}",
        "fun <T> List<T>.second() = this[1]",
        "suspend fun load()",
        "fun `two words`() {}",
        "@Serializable\ndata class A(val x: Int)",
        "open class Base {",
    ],
)
def test_kotlin_api_public_by_default_10807(src: str):
    """#10807 / api corollary 3: an unmarked declaration that is public by default counts exactly once."""
    assert len(list(KOTLIN_RULES["api"].finditer(src))) == 1


@pytest.mark.parametrize(
    "src",
    [
        "private class Hidden",
        "private fun hidden()",
        "protected fun p()",
        "    fun local() {}",
        "    class Nested",
        "val o = object : Runnable {}",
        "object : Runnable {",
        "val k = Foo::class",
        '@Suppress("x")\nprivate fun f()',
        "class of things in a raw string",
    ],
)
def test_kotlin_api_public_by_default_negatives_10807(src: str):
    """Private, local, anonymous and prose forms publish no name."""
    assert not KOTLIN_RULES["api"].search(src)


def test_kotlin_api_public_by_default_is_redos_immune_10807():
    assert_redos_immune(KOTLIN_RULES["api"], "open " * 20000 + "@", timeout_sec=3.0)
