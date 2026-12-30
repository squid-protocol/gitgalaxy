"""#9330: Kotlin keyword-family validity on the pinned crucible: `closures` (a lambda opens at its `{`, with or without a
named parameter) and `doc` (a KDoc block documents the declaration directly below it, not a function further down)."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly  # noqa: E402

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_CLOSURES = LANGUAGE_DEFINITIONS["kotlin"]["rules"]["closures"]


def _fires(src: str) -> bool:
    return bool(_CLOSURES.search(_PRISM.split_streams(src, "kotlin")["code_stream"]))


@pytest.mark.parametrize(
    "src",
    [
        "val a = xs.map { x -> x + 1 }",
        "val a = xs.map { it.call }",
        "val b = runBlocking {\n    work()\n}",
        "xs.also {\n    log(it)\n}",
        "val c by lazy {\n    build()\n}",
        "synchronized(this) {\n    count++\n}",
        'check(ok) { "message" }',
        "with(config) {\n    apply()\n}",
        "fun t() = runBlocking {\n    go()\n}",
        "val ctx = runApplication<Config> {\n    setEnv(e)\n}",
    ],
)
def test_lambda_forms_count(src):
    assert _fires(src), src


@pytest.mark.parametrize(
    "src",
    [
        "fun f(a: Int): Int {\n    return a\n}",
        "fun f(a: Int): Converter.Factory {\n    return g()\n}",
        "fun Type.name(vararg t: KClass<*>): Type.Augmented {\n    return this\n}",
        "class Foo(val a: Int) : Base(a) {\n    val x = 1\n}",
        "class Foo : Bar {\n    val x = 1\n}",
        "val o = object : Runnable {\n    override fun run() {}\n}",
        "if (a > 1) {\n    go()\n}",
        "} else {\n    stop()\n}",
        "try {\n    go()\n} finally {\n    stop()\n}",
        "when (x) {\n    is Foo -> a()\n    else -> b()\n}",
        "for (i in xs) {\n    go(i)\n}",
        "private fun promote(\n    a: Int,\n) {\n    go()\n}",
        "class Holder {\n    init {\n        go()\n    }\n    companion object {\n        const val A = 1\n    }\n}",
    ],
)
def test_declaration_and_control_blocks_do_not_count(src):
    assert not _fires(src), src


def _docs(src: str) -> dict[str, bool]:
    st = _PRISM.split_streams(src, "kotlin")
    out = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(
        code_stream=st["code_stream"],
        comment_stream=st["comment_stream"],
        raw_content=src,
        positional_comment_stream=_PRISM.split_positional_comment_stream(src, "kotlin"),
    )
    return {f["name"]: bool(f.get("is_documented")) for f in out["functions"]}


_CLASS = """
/**
 * The class doc.
 * @author someone
 */
class Foo {

    private var context = Ctx()

    @AfterEach
    fun cleanUp() {
        context.close()
    }

    /** A property doc. */
    private val q = 1

    constructor(e: Int?) : this() {
        this.e = e
    }

    /** Documented. */
    @Synchronized
    fun documented() = 1

    /**
     * Documented, blank line between.
     */

    fun spaced() = 2

    // a line comment
    fun bare() = 3
}
"""


def test_doc_belongs_to_the_declaration_directly_below():
    docs = _docs(_CLASS)
    assert docs["cleanUp"] is False  # the class KDoc is not its doc
    assert docs["constructor"] is False  # nor is the property KDoc above it
    assert docs["documented"] is True  # annotation between doc and fun is fine
    assert docs["spaced"] is True
    assert docs["bare"] is False


def test_file_header_doc_above_an_import_still_documents():
    src = "/** @param a probe */\n// note\nimport a.b\n\nfun entry(a: Int): Int {\n    return a\n}\n"
    assert _docs(src)["entry"] is True


# ---- the five okhttp-measured cells (exploratory; the pinned crucible has no cases for them) ----


def _rule_fires(family: str, src: str) -> bool:
    return bool(
        LANGUAGE_DEFINITIONS["kotlin"]["rules"][family].search(_PRISM.split_streams(src, "kotlin")["code_stream"])
    )


_FAMILY_CASES = {
    "time_date_logic": (
        [
            "val t = System.nanoTime()",
            "val d = Duration.ofSeconds(1)",
            "val m = unit.toMillis(5)",
            "val w = 5.seconds",
            "val c = Calendar.getInstance()",
            "val f = SimpleDateFormat(p)",
            "measureTimeMillis { go() }",
        ],
        ["val s = Thread.currentThread()", "val timeout = 5", "val d = DateUtils.x()", "val n = nanoTimeLabel"],
    ),
    "io": (
        [
            "val f = File(path)",
            "val s = url.openStream()",
            "val r = socket.inputStream",
            "file.appendText(x)",
            "val l = readLine()",
            "Files.readAllBytes(p)",
        ],
        [
            "fun f(file: File): Int",
            "import java.io.File",
            "val c: HttpURLConnection? = null",
            "val s = x.inputStreamName",
        ],
    ),
    "panics_and_aborts": (
        ["throw IllegalStateException()", 'TODO("later")', 'error("bad")', "exitProcess(1)", "System.exit(2)"],
        ["return null", "return -1", 'log.error("x")', "val e = errorCount", "assertEquals(a, b)"],
    ),
    "bitwise_ops": (
        ["val a = x and 0xff", "val b = x or y", "val c = x shl 8", "val d = x.inv()", "val e = a xor b"],
        ["val a = Foo(and = 1)", "// a or b\nval x = 1", "val c = x && y"],
    ),
    "regex_execution": (
        [
            "val r = Regex(p)",
            "val r = s.toRegex()",
            "val m = Pattern.compile(p)",
            "val m = r.matchEntire(s)",
            "val m = p.matcher(s)",
        ],
        ["val m = xs.find { it > 1 }", "val ok = s.matches(p)", "val r = RegexUtils.compile(p)"],
    ),
    # ident_boundary: a keyword embedded in an identifier is not the construct.
    "reflection_metaprogramming": (
        ["val c = obj.javaClass", "val k = Foo::class", "Class.forName(name)"],
        ["@JvmStatic fun f() {}", "val my_javaClass_val = 1", "val javaClassName = 2"],
    ),
    "test_skip": (
        ["@Ignore fun t() {}", "@Disabled fun t() {}"],
        ["val m = mockk<Repo>()", "val s = spyK(x)", "val f = fake(1)"],
    ),
    "ui_framework": (
        ["val m = Modifier.padding(1.dp)", "@Composable fun A() {}"],
        ["val my_Modifier_val = 1", "val ModifierCount = 2"],
    ),
}


@pytest.mark.parametrize("family", sorted(_FAMILY_CASES))
def test_okhttp_family_rules_count_the_named_construct(family):
    yes, no = _FAMILY_CASES[family]
    for src in yes:
        assert _rule_fires(family, src), (family, src)
    for src in no:
        assert not _rule_fires(family, src), (family, src)


def _count(family: str, src: str) -> int:
    code = _PRISM.split_streams(src, "kotlin")["code_stream"]
    return len(LANGUAGE_DEFINITIONS["kotlin"]["rules"][family].findall(code))


def _writes(src: str) -> int:
    """`state_mutation` as the engine counts it, through the language's scope filter (#11125)."""
    code = _PRISM.split_streams(src, "kotlin")["code_stream"]
    detector = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["kotlin"]["rules"]
    name = detector._effective_scope_filters("kotlin", rules)["state_mutation"]
    matches = list(rules["state_mutation"].finditer(code))
    return len(detector._apply_scope_filter(name, "kotlin", "state_mutation", code, matches, {}))


def _spans(src):
    """Function name -> (start line, end line), through the real splitter (#11125)."""
    streams = _PRISM.split_streams(src, "kotlin")
    out = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"],
        comment_stream=streams["comment_stream"],
        raw_content=src,
        positional_comment_stream=_PRISM.split_positional_comment_stream(src, "kotlin"),
    )
    return {f["name"]: (f["start_line"], f["end_line"]) for f in out["functions"]}


@pytest.mark.parametrize(
    ("src", "lines"),
    [
        ("fun f() = g()\nprivate val cache = Cache()\n", 1),
        ("fun f() =\n    g()\n\nvar count = 0\n", 2),
        ('fun f() = "text"\nprivate var last = 0\n', 1),
        ('fun f() = """\n    a\n    """.trimIndent()\nvar x = 0\n', 3),
        ("fun f() = items\n    .map { it + 1 }\n    ?: emptyList()\nvar x = 0\n", 3),
        ("fun f() = if (a) b\nelse c\nvar x = 0\n", 2),
        ("fun f() = run {\n    n += 1\n    n\n}\nvar x = 0\n", 4),
        ("fun f() = g() // why\n\n/** next */\nprivate data class A(var x: Int)\n", 1),
        ("class C {\n    fun f() = g()\n}\nvar x = 0\n", 1),
        ("fun f(\n    a: Int,\n): String = a.toString()\n@Volatile\nprivate var x = 0\n", 3),
    ],
)
def test_expression_body_ends_with_its_expression(src, lines):
    start, end = _spans(src + "\nfun later() {\n    g()\n}\n")["f"]
    assert end - start + 1 == lines


@pytest.mark.parametrize(
    "src",
    [
        "val r = Foo(\n    a,\n    name = value)",
        "call(\n    name = value\n)",
        "copy(\n    size = items.size)",
        "Config(\n    a,\n    port = parse(text))",
        "Config(\n    port = parse(text),\n)",
        "val r = Foo(\n    name = value,\n    b)",
        "Foo(\n    a = 1, b = 2\n)",
        "f(a = 1, b = g(x), c = 3)",
        "Foo(\n    a = listOf(\n        1),\n    b)",
        "Foo(a = f(g(h(1))), b)",
        '@Deprecated(message = "old (", level = DeprecationLevel.ERROR)',
        "Foo(\n    cb = { x -> x },\n    n = if (a) b else c\n)",
    ],
)
def test_a_named_argument_is_not_a_write(src):
    assert _writes(src) == 0


@pytest.mark.parametrize(
    "src",
    [
        "total = 0",
        "total = f(a)",
        "items[i] = v",
        "run { total = 1 })",
        "size = f(\n)",
        "n = a; g(n)",
        "total += f(a))",
        "f(x = { total = 1 })",
        "f(a, block = {\n    total = 1\n})",
        "f(run {\n    total = 1\n})",
        "if (c) {\n    total = 1\n}",
        'x = "a)"',
        'x = ")"',
        "x = '('",
        "f(total += 1, b)",
        "fun g() {\n    f(\n}\nfun h() {\n    total = 1\n}",
    ],
)
def test_a_plain_or_compound_write_is_still_counted(src):
    assert _writes(src) == 1


def test_named_argument_and_span_scans_are_linear():
    assert_scales_linearly(
        lambda n: _writes("a = f(x)" + "(y) " * n + "\n" + "b = v(w) \n" * n + "f(\n" + "c = 1,\n" * n),
        5000,
        40000,
        what="named argument",
    )
    detector = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS)

    def span(n):
        src = "fun f() = g(\n" + "    h(),\n" * n + ")\n"
        return detector._expression_body_end(src, src, 0, src.index("="), len(src))

    assert_scales_linearly(span, 5000, 40000, what="expression body span")
