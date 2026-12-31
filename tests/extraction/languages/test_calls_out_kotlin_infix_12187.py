"""#12187 (ruling of 2026-12-28, #12170): a Kotlin named infix call (`key to value`, `0 until n`, `n downTo 0`) is a
call of that name, with the left operand as its receiver. Kotlin's bitwise operator functions written infix (`shl`,
`shr`, `ushr`, `and`, `or`, `xor`) are operators, bitwise_ops' alone. Keywords, soft keywords, modifiers and
annotations that sit between two words are not infix calls."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import kotlin_infix_calls


def _unit(body, name="f", header="fun f(a: Int, n: Int)"):
    out = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(f"{header} {{\n{body}\n}}\n", "")
    unit = next(f for f in out["functions"] if f["name"] == name)
    return unit["calls_out_to"], unit["calls_out_qualifiers"]


@pytest.mark.parametrize(
    "body,calls",
    [
        ('val m = mapOf("k" to a, a to "v")', ["mapOf", "to"]),
        ("for (i in 0 until n) {}", ["until"]),
        ("for (i in n downTo 0 step 2) {}", ["downTo", "step"]),
        ("val z = xs zip ys", ["zip"]),
        ("val u = xs union ys intersect zs", ["union", "intersect"]),
        ("actual shouldBe -1", ["shouldBe"]),
        ("verify(x) wasNot Called", ["verify", "wasNot"]),
        ("x!! mustEqual true", ["mustEqual"]),
        ("this shouldBe null", ["shouldBe"]),
        ("value shouldBe other", ["shouldBe"]),
        ('text matches Regex("a b")', ["matches", "Regex"]),
        ("list[0] plusAll other", ["plusAll"]),
        ("val p = a to if (n > 0) 1 else 2", ["to"]),
    ],
)
def test_named_infix_is_a_call(body, calls):
    assert _unit(body)[0] == calls


@pytest.mark.parametrize(
    "body",
    [
        # bitwise operator functions, chained or not, with their operands
        "val b = a shl 2 and mask or a xor other shr 1 ushr one",
        # modifiers, soft keywords and annotations between two words
        "private const val x = 1",
        "@Volatile private var y: Int? = null",
        "lateinit var late: Foo",
        "val q = x as Int",
        "if (x is Foo) y else z",
        "val v = if (ok) a else b",
        "for (x in xs) total += x",
        "while (x > 0) x--",
        "if (ok) return value",
        "val o = object : Foo by bar",
        "catch@ for (x in ys) {}",
        "val s = list as? Array<out Any>",
        # text in a string, a comment or a backtick name is not code
        'log("key to value")',
        "// a to b",
        "val `a to b` = 1",
    ],
)
def test_words_that_are_no_infix_call(body):
    assert [c for c in _unit(body)[0] if c != "log"] == []


def test_left_operand_is_the_receiver():
    _, qualifiers = _unit('a.b.c onto d\nthis shouldBe 1\n"k" to 2\nsize() plus 1')
    assert qualifiers["onto"] == ["a.b.c"]
    assert qualifiers["shouldBe"] == ["this"]
    assert qualifiers["to"] == ["<expr>"]
    assert qualifiers["plus"] == ["<expr>"]


def test_same_name_through_another_receiver_stays_a_call_and_on_this_is_recursion():
    header = "infix fun combine(o: Node): Node"
    assert _unit("return child combine o", name="combine", header=header)[0] == ["combine"]
    assert _unit("return this combine o", name="combine", header=header)[0] == []


def test_a_call_already_written_with_parentheses_or_a_lambda_is_counted_once():
    out = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(
        'fun f() {\n    x combine (n)\n    "name" should { g() }\n}\n', ""
    )
    assert out["functions"][0]["calls_out_to"] == ["combine", "should", "g"]


def test_infix_reader_scales_linearly():
    assert_scales_linearly(lambda k: kotlin_infix_calls("a to b " * k), 20_000, 160_000)
    assert_scales_linearly(lambda k: kotlin_infix_calls("a" * k + " " * k + "b"), 100_000, 800_000)
