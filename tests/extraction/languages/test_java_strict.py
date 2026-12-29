"""java strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore
from _timing import assert_scales_linearly  # noqa: E402 # type: ignore

# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# CROSS-LANGUAGE REDOS SWEEP: "BARE IDENTIFIER BEFORE ARROW" FAMILY
# ==============================================================================
# All found by a systematic ReDoS sweep across every language's compiled
# patterns (not just the ones with an existing historical-bug comment):
# an unbounded identifier/word-run quantifier with no preceding \b anchor,
# immediately followed by a required-but-often-absent literal suffix
# (=>, ->, __c.getInstance, etc.). Because the leading character class has
# no boundary anchor, the engine retries the greedy-then-backtrack match at
# EVERY position in a long run of matching characters -- O(n^2) total, not
# exponential, but still a real DoS risk on a single pathologically long
# line (e.g. minified/obfuscated code). All bounded with numeric clamps
# instead of possessive quantifiers (`*+`), since those aren't available
# until Python 3.11 and this package supports 3.9+.


def test_java_args_lambda_redos_immunity():
    pattern = LANGUAGE_DEFINITIONS["java"]["rules"]["args"]
    assert_redos_immune(pattern, "x" * 40000, timeout_sec=3.0)
    assert pattern.search("x -> x + 1")
    assert pattern.search("public void foo(int x) {")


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


def test_java_at_prefixed_annotations_leading_boundary_regression():
    r = LANGUAGE_DEFINITIONS["java"]["rules"]
    assert r["ui_framework"].search("@ModelAttribute\npublic String foo() {}")
    assert r["ssr_boundaries"].search("@ResponseBody\npublic String foo() {}")
    assert r["ssr_boundaries"].search("@ResponseStatus(HttpStatus.OK)")
    assert r["events"].search("@EventListener\npublic void onEvent() {}")
    assert r["events"].search('@KafkaListener(topics = "x")')
    assert r["dependency_injection"].search("@Autowired\nprivate Foo foo;")
    assert r["dependency_injection"].search("@Component\npublic class Foo {}")
    assert r["listeners"].search('@KafkaListener(topics = "x")')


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


def test_java_and_groovy_printstacktrace_boundary_regression():
    assert LANGUAGE_DEFINITIONS["java"]["rules"]["debug_prints"].search("e.printStackTrace();")
    assert LANGUAGE_DEFINITIONS["groovy"]["rules"]["debug_prints"].search("e.printStackTrace();")


# ==============================================================================
# JAVA: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #588)
# ==============================================================================
JAVA_RULES = LANGUAGE_DEFINITIONS["java"]["rules"]

_JAVA_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("api", "public void foo() {}", "String result = compute();"),
    ("args", "public void foo(int x) {", "foo(x, y);"),
    ("bitwise_ops", "a << 2", "a < 2 && b > 2"),
    ("branch", "if (x) { return; }", "int x = 5;"),
    ("class_start", "public class Foo {", "Foo instance = new Foo();"),
    ("cleanup", "conn.close();", "closeable.markUsed();"),
    ("closures", "list.forEach(x -> print(x));", "int x = list.get(0);"),
    ("comprehensions", "list.stream().map(x -> x);", "list.size();"),
    (
        "concurrency",
        "CompletableFuture.runAsync(task);",
        "Thread t = Thread.currentThread();",
    ),  # #9762: a type mention is not a hand-off; #9945: `new Thread(r)` IS one (a thread constructor, named by the contract), so the negative is a Thread read, not a construction
    ("debug_prints", 'System.out.println("debug");', "System.out.write(bytes);"),
    ("decorators", "@Override", 'final String email = "user@example.com";'),
    ("dependency_injection", "@Autowired\nprivate Foo foo;", "@Deprecated\npublic void foo() {}"),
    ("doc", "/** A doc comment */", "/* A regular block comment */"),
    ("encapsulation", "private int x;", "public int x;"),
    (
        "events",
        "publisher.publishEvent(event);",
        "ApplicationEvent event = new FooEvent();",
    ),  # #9772: the type name is not a publish call
    ("explicit_casts", "(String) obj", "int result = (x + y);"),
    ("fragile_debt", "// HACK: workaround", "// HACKATHON: team building event"),
    ("func_start", "public void foo() {", "public class Foo {"),
    ("generics", "List<String> names;", "a < 5 && b > 3;"),
    ("globals", 'public static final String FOO = "bar";', "private int x = 5;"),
    ("high_risk_execution", "System.exit(1);", "long now = System.currentTimeMillis();"),
    ("immutability_locks", "final int x = 5;", "protected void finalize() {}"),
    ("import", "import java.util.List;", "// import java.util.List;"),
    ("io", "List<String> rows = Files.readAllLines(path);", "File f = new File(path);"),
    ("ipc_rpc_bridges", "ProcessBuilder pb = new ProcessBuilder();", "KafkaConsumer consumer = new KafkaConsumer();"),
    ("listeners", "button.addEventListener(handler);", "button.removeEventListener(handler);"),
    ("memory_alloc", "Arena arena = Arena.ofConfined();", "MemorySegment seg = allocator.allocate(8);"),
    ("ownership", "@author Jane Doe", "// Written by Jane Doe"),
    ("panics_and_aborts", 'throw new RuntimeException("err");', "throwable.printStackTrace();"),
    ("planned_debt", "// TODO: refactor", "// TODONE: already implemented"),
    ("pointers", "MemorySegment segment = arena.allocate(8);", "MemoryMappedFile mmf = open(path);"),
    (
        "reflection_metaprogramming",
        'Class.forName("Foo");',
        "Class<?> clazz = Foo.class;",
    ),  # #9790: `obj.getClass()` is a reflection call
    ("regex_execution", "Pattern.compile(regex);", "Pattern.quote(regex);"),
    ("safety", "try { risky(); } catch (Exception e) {}", "result = compute();"),
    ("safety_bypasses", "Object x = null;", "Object x = getValue();"),
    ("scientific", "Math.sqrt(4);", "double result = compute();"),
    (
        "serialization_parsing",
        "ObjectMapper mapper = new ObjectMapper();",
        "ObjectOutputStream oos = new ObjectOutputStream(fos);",
    ),
    ("spec_exposure", "// [SPEC-123] implements the contract", "// see the spec sheet for details"),
    ("ssr_boundaries", "ModelAndView mav = new ModelAndView();", "HttpServletContext ctx = getContext();"),
    ("state_mutation", "this.count = 5;", "System.out.println(count);"),
    ("structural_boundaries", "import java.util.List;", "importedCount = 5;"),
    ("sync_locks", "synchronized (lock) { }", "unlocked = true;"),
    ("telemetry", 'logger.info("message");', "logger.setLevel(Level.INFO);"),
    ("test", "@Test\npublic void testFoo() {}", "public void testFoo() {}"),
    ("test_skip", "@Disabled", "@Deprecated"),
    ("thread_sleeps", "Thread.sleep(1000);", "Thread.currentThread();"),
    ("time_date_logic", "LocalDate.now();", "Duration timeout = cfg.getTimeout();"),
    ("time_date_logic", "long t0 = System.nanoTime();", "long nanoTimeout = 5;"),
    ("time_date_logic", "TimeUnit.SECONDS.sleep(1);", "long unit = timeUnitCount;"),
    ("ui_framework", "JFrame frame = new JFrame();", "JsonTable table = parse(text);"),
    ("dead_code", "// public void foo() {}", "// just a note"),
]


@pytest.mark.parametrize("signature,positive,negative", _JAVA_SIMPLE_CASES)
def test_java_signature_positive_and_negative(signature, positive, negative):
    pattern = JAVA_RULES[signature]
    assert pattern is not None, f"java's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"java {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"java {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_java_globals_public_static_final_boundary_regression():
    """
    Regression test: the `public static final ... =` alternative ends on
    `=` (non-word), so the shared trailing \\b could never fire --
    whatever follows the `=` in a real declaration is never a word
    character. This extremely common Java constant-declaration idiom
    never matched at all.
    """
    pattern = JAVA_RULES["globals"]
    assert pattern.search('public static final String FOO = "bar";'), (
        "public static final CONSTANT = value still didn't match"
    )
    assert pattern.search("public static int COUNT = 0;")
    assert pattern.search('System.getenv("HOME")')
    assert not pattern.search("private int x = 5;"), "globals incorrectly matched a private field"


def test_java_state_mutation_redos_immunity():
    """
    Regression test for a confirmed real O(n^2) ReDoS: the unanchored
    `(?:\\w+\\.)?` before the method-name keywords greedily consumed a
    long run of plain word characters, failed to find the `.`, and
    backtracked one character at a time -- O(n) work at each of the O(n)
    positions re.search retries this unanchored alternative at. Confirmed
    genuine scaling (0.045s/0.18s/0.71s/2.85s/11.2s at n=5k/10k/20k/40k/
    80k, ~4x per doubling) before being bounded to `\\w{0,100}`.
    """
    pattern = JAVA_RULES["state_mutation"]
    poison = "x" * 80000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)

    # Correctness must survive the bound.
    assert pattern.search("obj.setValue(x);")
    assert pattern.search("list.add(item);")
    assert pattern.search("map.computeIfAbsent(k, f);")
    assert pattern.search("this.count = 5;")


def test_java_ambiguity_sweep_shared_literals_are_not_bugs():
    """
    Documents 5 pairs/collisions the automated ambiguity sweep flagged:
    args<->dead_code ("private"/"protected"/"public"), class_start<->
    dead_code ("class"), class_start<->func_start ("class"/"enum"/
    "interface"/"record"), dead_code<->func_start ("class"/"for"/"if"/
    "return"/"while"), ssr_boundaries<->ui_framework ("ModelAndView").
    All confirmed non-bugs: dead_code's `//` prefix disambiguates it from
    args/class_start/func_start, and ModelAndView is genuinely dual-
    classified (it's both an SSR view-model construct and a UI-adjacent
    MVC class in this schema) -- intentional, not a false collision.
    """
    args = JAVA_RULES["args"]
    dead_code = JAVA_RULES["dead_code"]
    class_start = JAVA_RULES["class_start"]
    func_start = JAVA_RULES["func_start"]
    ssr_boundaries = JAVA_RULES["ssr_boundaries"]
    ui_framework = JAVA_RULES["ui_framework"]

    live_method = "public void foo() {"
    assert args.search(live_method)
    assert not dead_code.search(live_method)

    commented_method = "// public void foo() {"
    assert dead_code.search(commented_method)
    assert not args.search(commented_method)

    live_class = "public class Foo {"
    assert class_start.search(live_class)
    assert not dead_code.search(live_class)
    assert not func_start.search(live_class), "func_start incorrectly matched a class declaration"

    commented_class = "// public class Foo {"
    assert dead_code.search(commented_class)
    assert not class_start.search(commented_class)

    mav = 'ModelAndView mav = new ModelAndView("view");'
    assert ssr_boundaries.search(mav) and ui_framework.search(mav)


def test_java_explicit_casts_and_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (C's cast syntax
    overlapping pointer-asterisk repetition): java's explicit_casts
    (`(String) obj`) and pointers (`MemorySegment`/`MemoryLayout`) don't
    share tokens and fire independently.
    """
    casts = JAVA_RULES["explicit_casts"]
    pointers = JAVA_RULES["pointers"]
    assert casts.search("(String) obj")
    assert not casts.search("MemorySegment segment = arena.allocate(8);"), (
        "explicit_casts incorrectly matched a MemorySegment declaration"
    )
    assert pointers.search("MemorySegment segment = arena.allocate(8);")
    assert not pointers.search("(String) obj"), "pointers incorrectly matched an explicit cast"


def test_java_test_vs_regex_execution_no_false_collision():
    """
    Known ambiguity pattern from the issue template (TypeScript's
    `myRegex.test('x')` colliding with its test-framework `.test(`):
    java's `test` signature only matches `@Test`-style annotations,
    `assert*(`, or `verify`/`expect`/`given`/`when` calls -- never a
    bare `.test(`-style method, so it doesn't collide with
    `regex_execution`'s `Pattern.compile`/`.matches(`.
    """
    test_pattern = JAVA_RULES["test"]
    regex_pattern = JAVA_RULES["regex_execution"]
    assert regex_pattern.search("str.matches(regex)")
    assert not test_pattern.search("str.matches(regex)"), "test incorrectly matched a regex method call"


_JAVA_DEEP_CASES = [
    # --- branch ---
    ("branch", "if(x) {", 'String shift = "yes";'),
    ("branch", "for (int i=0;i<10;i++)", "int form = 1;"),
    ("branch", "case 1:", "yield value;"),  # #9796: `yield` ends an arm, it opens no choice
    (
        "branch",
        "case Integer i when i > 3 -> 1;",
        "int e = when(v);",
    ),  # #9796: `when` is the pattern guard only, not a method named `when`
    ("branch", "do {", "catch(Exception e)"),  # 2822 corollary 1
    ("short_circuit", "a && b", "int a = 1 & 2;"),  # 8867
    ("short_circuit", "a || b", "int a = 1 | 2;"),  # 8867
    # --- args ---
    ("args", "public void foo( @NonNull int x, String y) {", "foo(x, y);"),
    ("args", "@Override public <T extends List<String>> void genericMethod(T x) {", "genericMethod(x);"),
    ("args", "private static final void myMethod(int a) {", "myMethod(a);"),
    ("args", "public MyClass() throws Exception {", "new MyClass();"),
    ("args", "(int x, int y) -> x + y", "int x = y - z;"),
    (
        "args",
        "(String s) -> s.trim()",
        "String toLowerCase;",
    ),  # #9786: a method reference `String::toLowerCase` declares nothing
    ("args", "public <T, U extends Comparable<U>> void multiGeneric(T a, U b) {", "return multiGeneric(a, b);"),
    # --- func_start ---
    ("func_start", "public void myFunc(int a) {", "new MyObject();"),
    ("func_start", "public static <T extends Comparable<T>> T genericFunc() {", "return genericFunc();"),
    ("func_start", "Map<String, List<Integer>> getComplexData() {", "return getComplexData();"),
    ("func_start", '@Annotation(value = "x")\npublic void annotatedFunc() {', "return annotatedFunc();"),
    ("func_start", "public java.util.List<String> fullyQualifiedReturn() {", "return fullyQualifiedReturn();"),
    ("func_start", "public <T, U extends Comparable<U>> T multiGeneric(T a, U b) {", "return multiGeneric(a, b);"),
    ("func_start", "public int[] returnArray() {", "return returnArray();"),
    ("func_start", "public Map.Entry<K, V> returnEntry() {", "return returnEntry();"),
    ("func_start", '@SuppressWarnings("unchecked") public void foo() {', "return foo();"),
    ("func_start", "public void\nweirdSpacing() {", "return weirdSpacing();"),
    # --- class_start ---
    ("class_start", "public abstract class AbstractNode {", "AbstractNode node = new AbstractNode();"),
    ("class_start", "public sealed interface Expr permits Add, Mul {", "Expr expr = new Expr();"),
    ("class_start", "record Point(int x, int y) {}", "new Point(1, 2);"),
    (
        "class_start",
        "class Node<T extends Comparable<T>> extends BaseNode<T> implements Cloneable {",
        "Node<String> node;",
    ),
    ("class_start", "enum Color { RED, GREEN }", "Color.RED;"),
    ("class_start", "public class MultiGeneric<T, U extends Comparable<U>> {", "MultiGeneric<String, Integer> mg;"),
    ("class_start", '@Entity @Table(name = "users")\npublic class User {', "User user = new User();"),
    # --- structural_boundaries ---
    ("structural_boundaries", "public sealed interface Foo permits Bar {", "permitted = true;"),
    ("structural_boundaries", "module com.example.foo {", 'module_name = "foo";'),
    ("structural_boundaries", "requires java.base;", "required = true;"),
    ("structural_boundaries", "exports com.example.api;", "exported = true;"),
    ("structural_boundaries", "provides com.example.Service with com.example.ServiceImpl;", "provided = true;"),
]


@pytest.mark.parametrize("signature,positive,negative", _JAVA_DEEP_CASES)
def test_java_signature_deep_cases(signature, positive, negative):
    pattern = JAVA_RULES[signature]
    assert pattern is not None, f"java's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"java {signature!r} failed to match deep positive case: {positive!r}"
    if negative is not None:
        assert not pattern.search(negative), (
            f"java {signature!r} incorrectly matched an excluded/negative deep case: {negative!r}"
        )


def test_java_doc_block_counts_once_regression():
    """
    #2672: `/\\*\\*` and its tags (`@param`, `@return`, ...) were independent
    alternatives, so one javadoc block counted doc=2 (one for the opener,
    one per tag inside it) -- the #2658 shape. Pair the block into a single
    bounded (0,15000 chars) non-greedy span so it counts once, regardless of
    how many tags it carries.
    """
    doc = JAVA_RULES["doc"]

    block = "/**\n * @param argv probe input\n * @return nothing\n */\n"
    assert len(doc.findall(block)) == 1, "a single javadoc block must count once, not once per tag"

    two_blocks = "/**\n * @param argv probe input\n */\npublic void f() {}\n/**\n * @return again\n */\n"
    assert len(doc.findall(two_blocks)) == 2, "two separate javadoc blocks must still count as 2"


def test_java_doc_bare_tag_outside_block_still_counts_regression():
    """
    #2672: a real annotation like `@Operation`/`@Schema` living in code (not
    inside a `/** */` javadoc block) must still count -- the bare-tag
    alternatives are unchanged and stay last in the alternation.
    """
    doc = JAVA_RULES["doc"]
    assert doc.search('@Operation(summary = "does a thing")')
    assert doc.search('@Schema(description = "x")')


def test_java_doc_block_redos_immune_regression():
    """#2672 ReDoS probe: an unterminated `/**` must fail closed quickly, not hang."""
    assert_redos_immune(JAVA_RULES["doc"], "/**" + "x" * 200000, timeout_sec=3.0)


def test_java_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    A bare `public`/`protected` counted the modifier anywhere in the code
    stream, not only where it declares something.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = JAVA_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("public void setResourceLoader(ResourceLoader r) {"), "public method"
    assert api.search("public @Nullable String getName() {"), "annotated return type"
    assert api.search("protected abstract Long processUptime();"), "abstract method"
    assert api.search("public Binder(Iterable<ConfigurationPropertySource> sources) {"), "constructor"
    assert api.search("public static void main(String[] args) throws Exception {"), "main"

    # Not declarations -- must not match.
    assert not api.search('String mode = "public";'), "keyword in a string literal"
    assert not api.search('case "public":'), "keyword in a switch case"

    # ReDoS detonation on a modifier run that never reaches a declaration.
    assert_redos_immune(api, "public " + "static " * 20000 + "@", timeout_sec=3.0)


# The det port's runtime (cobolrt) as Java's I/O, program-control and debt boundary: each positive is a
# line det/gen.py, det/cics.py or det/sql.py writes; each negative is its nearest neighbour that is not
# an operation (a store's wiring, a cleanup call, a runtime guard) or ordinary Java that shares the name.
_JAVA_DET_PORT_CASES = [
    ("io", "CicsTask.FileRead<byte[]> read8 = task.read(n, () -> store(n).find(rec9));", "task.ended();"),
    ("io", "int resp16 = task.startbr(n, key, false, () -> store(n).keys());", "task.eibcalen();"),
    (
        "io",
        'int resp1 = task.write("ABNDFILE".strip(), store("ABNDFILE".strip()).exists(k), () -> s);',
        'e -> task.write("USRSEC", () -> secUserDataRepository.save(e))',
    ),
    ("io", "int resp3 = task.writeqTd(q, data);", "task.aid();"),
    ("io", 'int sc = DetSql.selectOne(SQLCA_AREA, "SELECT 1", () -> q(), CS);', "DetSql.closeAll();"),
    ("io", 'DetSql.open(SQLCA_AREA, "C1", () -> c1(n), CS);', 'DetSql.close(SQLCA_AREA, "C1", CS);'),
    ("io", 'ACCOUNT_FILE.open("I-O");', "ACCOUNT_FILE.close();"),
    ("io", "String st = XREF_FILE.readKey(0, 16);", "VALUE_SCHEMA.write(buffer, struct);"),
    ("io", "String st = TRANSACT_FILE.write(350);", 'int fd = LIBC.open(getFile("as").getAbsolutePath());'),
    ("ipc_rpc_bridges", 'task.link("LGICDB01", commarea);', "task.start(taskConfig);"),
    ("ipc_rpc_bridges", 'task.xctl("COMEN01C", commarea);', "task.transid();"),
    ("ipc_rpc_bridges", "task.returnTransid(WS_TRANID, commarea);", "task.ended();"),
    (
        "planned_debt",
        'if (true) throw new Hole("line 412: ALTER not modelled");',
        'default -> throw new Hole("CICS file " + n + ": no store in the generated project");',
    ),
    ("planned_debt", 'if (true) throw new Hole("why");', 'if (!ok) throw new Hole("MAPSET " + m + ": not COSGN00");'),
]


@pytest.mark.parametrize("signature,positive,negative", _JAVA_DET_PORT_CASES)
def test_java_det_port_runtime_signals(signature, positive, negative):
    pattern = JAVA_RULES[signature]
    assert pattern.search(positive), f"java {signature!r} missed a det-port operation: {positive!r}"
    assert not pattern.search(negative), f"java {signature!r} matched a non-operation: {negative!r}"


def test_java_det_port_patterns_redos_immune():
    for signature in ("io", "ipc_rpc_bridges", "planned_debt"):
        pattern = JAVA_RULES[signature]
        assert_redos_immune(pattern, 'task.write("' + "x" * 40000, timeout_sec=3.0)
        assert_redos_immune(pattern, "A" * 40000 + ".open(", timeout_sec=3.0)


# #4191: the java.io classes that open a file are single tokens (`FileInputStream` is not `File`), so a
# program doing all its file I/O through them scanned with io = 0 (SENTINEL IDE's CardDemo port, all 28
# program classes). The hit is the constructor that opens the resource; decorators around it open nothing.
_JAVA_OPENING_CASES = [
    ("in = new FileInputStream(path);", "import java.io.FileInputStream;"),
    ("out = new FileOutputStream(f, true);", "List<FileOutputStream> outs = new ArrayList<>();"),
    ("r = new FileReader(name);", "FileReader reader;"),
    ("w = new FileWriter(out);", "x = newFileWriter(out);"),
    ('raf = new RandomAccessFile(p, "rw");', "RandomAccessFile raf = this.raf;"),
    ('w = new PrintWriter("report.txt");', "w = new PrintWriter(writer);"),
    ('ps = new PrintStream( "log.txt");', "ps = new PrintStream(out, true);"),
    ("ch = FileChannel.open(path, READ);", "long n = ch.size();"),
    ("ch = AsynchronousFileChannel.open(p);", "AsynchronousFileChannel ch = null;"),
]


@pytest.mark.parametrize("positive,negative", _JAVA_OPENING_CASES)
def test_java_io_counts_the_constructor_that_opens_a_file(positive, negative):
    pattern = JAVA_RULES["io"]
    assert pattern.search(positive), f"java io missed a file open: {positive!r}"
    assert not pattern.search(negative), f"java io matched a non-opening use: {negative!r}"


def _java_io(code: str) -> int:
    from gitgalaxy.core.detector import StructuralExtractor

    counts, *_rest = StructuralExtractor("java", LANGUAGE_DEFINITIONS).coding_analysis([("java", code, 0)])
    return counts["io"]


def test_java_io_a_decorated_open_is_one_hit():
    code = (
        "class A {\n  void f() {\n"
        "    r = new BufferedReader(new InputStreamReader(new FileInputStream(tcatbalPath), UTF_8));\n"
        "    w = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(outPath)));\n"
        "  }\n}\n"
    )
    assert _java_io(code) == 2


def test_java_io_decorators_alone_open_nothing():
    assert (
        _java_io("class A {\n  void f() {\n    b = new BufferedReader(reader);\n    p = new PrintWriter(w);\n  }\n}\n")
        == 0
    )


def test_java_io_opening_alternatives_redos_immune():
    pattern = JAVA_RULES["io"]
    assert_redos_immune(pattern, "new " + " " * 40000 + "FileInputStream", timeout_sec=3.0)
    assert_redos_immune(pattern, "new PrintWriter(" + " " * 40000, timeout_sec=3.0)


# #8868: io is an operation (contract: io_rule_contract C1), not a mention of a type that could do I/O.
_JAVA_IO_INVOCATIONS = [
    "byte[] b = Files.readAllBytes(p);",
    "Files.write(p, lines);",
    "Files.copy(a, b, REPLACE_EXISTING);",
    "try (Stream<String> s = Files.lines(p)) {}",
    "InputStream in = Files.newInputStream(p);",
    "Socket s = new Socket(host, 80);",
    "Scanner sc = new Scanner(System.in);",
    "InputStream in = url.openStream();",
    "OutputStream o = sock.getOutputStream();",
    "String line = reader.readLine();",
    "ResultSet rs = stmt.executeQuery(sql);",
    "int n = ps.executeUpdate();",
    "Connection c = DriverManager.getConnection(url);",
    "Foo f = restTemplate.getForObject(u, Foo.class);",
    "int c = System.in.read();",
]
_JAVA_IO_MENTIONS = [
    "private File file;",
    "void f(Path path, Reader in, Writer out) {}",
    "private final Connection connection;",
    "Statement s = null;",
    "interface UserRepository extends Repository<User, Long> {}",
    "private RestTemplate restTemplate;",
    "private Socket socket;",
    "File f = new File(path);",
    "Path p = Path.of(a, b);",
]


@pytest.mark.parametrize("code", _JAVA_IO_INVOCATIONS)
def test_java_io_counts_the_operation(code):
    assert _java_io("class A {\n  void f() {\n    " + code + "\n  }\n}\n") >= 1, code


@pytest.mark.parametrize("code", _JAVA_IO_MENTIONS)
def test_java_io_ignores_a_mention_of_an_io_type(code):
    assert _java_io("class A {\n  " + code + "\n}\n") == 0, code


def test_java_io_invocation_alternatives_redos_immune():
    pattern = JAVA_RULES["io"]
    assert_redos_immune(pattern, "Files." + "r" * 40000, timeout_sec=3.0)
    assert_redos_immune(pattern, "Files.read" + "a" * 40000, timeout_sec=3.0)
    assert_redos_immune(pattern, ".readLine" + " " * 40000, timeout_sec=3.0)
    assert_redos_immune(pattern, "new Socket" + " " * 40000, timeout_sec=3.0)


@pytest.mark.parametrize(
    "src",
    ["v.indexVersionCreated().onOrAfter(V_8)", "cond.onType(OsInfo.class)", "verify(m).onTextInputKeyEvent(e)"],
)
def test_java_listeners_generic_on_call_is_not_a_registration_10699(src):
    assert not LANGUAGE_DEFINITIONS["java"]["rules"]["listeners"].search(src)


@pytest.mark.parametrize(
    "src", ["b.addActionListener(l);", "v.setOnClickListener(l);", 'emitter.on("evt", h);', "b.setOnAction(h);"]
)
def test_java_listeners_registrations_count_10699(src):
    assert LANGUAGE_DEFINITIONS["java"]["rules"]["listeners"].search(src)


# ---- #11121: a `test` call of a name the file declares as its own method is not a framework call ----


def _java_test_hits(code: str) -> list[str]:
    from gitgalaxy.core.detector import _java_test_matches

    matches = list(LANGUAGE_DEFINITIONS["java"]["rules"]["test"].finditer(code))
    return [m.group(0) for m in _java_test_matches(code, matches)]


def test_java_test_scope_filter_is_wired_11121():
    assert "java_test_declared" in LANGUAGE_DEFINITIONS["java"]["rules"]["_scope_filters"]["test"]


def test_java_test_own_helper_and_its_bare_calls_are_not_counted_11121():
    code = (
        "class A {\n"
        "  private void assertEagerContext(String m) { }\n"
        '  void t() { assertEagerContext("x"); assertEagerContext("y"); }\n'
        "}\n"
    )
    assert _java_test_hits(code) == []


@pytest.mark.parametrize(
    "decl", ["List<String> verify(int x) {", "int[] expect(int x) {", "static boolean assertSame2(int x) {"]
)
def test_java_test_declaration_forms_are_the_files_own_11121(decl):
    name = decl.split("(")[0].split()[-1]
    assert _java_test_hits("class A {\n  " + decl + " return null; }\n  void t() { " + name + "(1); }\n}\n") == []


def test_java_test_framework_calls_still_count_11121():
    code = "class A {\n  void t() { Assert.assertEquals(1, 2); assertEquals(1, 2); verify(m); }\n}\n"
    assert _java_test_hits(code) == ["assertEquals(", "assertEquals(", "verify("]


def test_java_test_own_helper_does_not_hide_a_qualified_framework_call_11121():
    code = "class A {\n  void verify(int x) { }\n  void t() { mock.verify(1); Assert.assertTrue(b); }\n}\n"
    assert _java_test_hits(code) == ["verify(", "assertTrue("]


def test_java_test_a_return_or_throw_is_not_a_declaration_11121():
    code = "class A {\n  Object t() { return verify(1); }\n}\n"
    assert _java_test_hits(code) == ["verify("]


@pytest.mark.parametrize("unit", ['\\"', "\\'", '"\\', "'\\"])
def test_java_import_literal_spans_are_linear_on_unclosed_quotes(unit):
    """#10715: an unclosed quote is read once, not once again from every later quote."""
    spans = re.compile(LANGUAGE_DEFINITIONS["java"]["import_skip_literal_spans"])
    assert_scales_linearly(lambda n: list(spans.finditer(unit * n)), 20_000, 80_000)
