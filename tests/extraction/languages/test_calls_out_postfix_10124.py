"""#10124 (calls_out contract C1): a call written with a postfix operator before its argument list. Where a name
stands before the operator (kotlin `f!!(a)`), the call records the same argument count and types as the plain form.
Where none does (`f()?.()`, `xs[0]!()`), no entry is drawn."""

import pytest
from _timing import assert_cpu_below

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _caller(code: str, lang: str = "kotlin", name: str = "use") -> dict:
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"].endswith(name))


def _kotlin(body: str) -> dict:
    return _caller(f'class K {{\n    fun use(o: K?, n: Long) {{\n        val s = "a"\n        {body}\n    }}\n}}\n')


@pytest.mark.parametrize(
    "body,counts,types",
    [
        ("g!!(n, s)", [2], [["Long", "String"]]),
        ("g!!()", [0], [[]]),
        ("o.g!!(n)", [1], [["Long"]]),
        ("o?.g!!(s)", [1], [["String"]]),
        ("g!! (n)", [1], [["Long"]]),
        ("g!!\n            (n)", [1], [["Long"]]),
        ("g!!(n) { }", [2], [["Long", ""]]),
        ("g!!() { }", [1], [[""]]),
        ("g(n); g!!(s)", [1], [["Long"], ["String"]]),  # plain and operator sites of one callee
        ("g(n); g!!(s, n)", [1, 2], [["Long"], ["String", "Long"]]),
        ('g!!(n, "x, y", h!!(s, n))', [3], None),  # nested, and a comma inside a string
    ],
)
def test_kotlin_not_null_call_records_counts_and_types(body, counts, types):
    func = _kotlin(body)
    assert "g" in func["calls_out_to"]
    assert func["calls_out_arities"]["g"] == counts
    if types is not None:
        assert func["calls_out_arg_types"]["g"] == types


@pytest.mark.parametrize(
    "body",
    [
        'val t = "g!!(n)"',
        "// g!!(n)",
        "val t = !!(n > 0)",
        "return!!(n > 0)",
    ],
)
def test_kotlin_decoys_record_no_call(body):
    func = _kotlin(body)
    assert "g" not in func["calls_out_to"]
    assert "return" not in func["calls_out_to"]
    assert not func.get("calls_out_arities")


def test_a_call_on_a_call_result_moves_no_count_onto_the_inner_name():
    func = _kotlin("g()!!(n, s)")
    assert func["calls_out_to"] == ["g"]
    assert func["calls_out_arities"]["g"] == [0]
    assert func["calls_out_arg_types"]["g"] == [[]]


def test_kotlin_overload_is_chosen_through_the_operator():
    code = (
        "class K {\n"
        "    fun g(a: Int) { }\n"  # 2
        "    fun g(a: Int, b: Int) { }\n"  # 3
        "    fun use() {\n"
        "        g!!(1, 2)\n"
        "    }\n"
        "}\n"
    )
    parsed = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(code, "")
    files = [{"path": "src/K.kt", "lang_id": "kotlin", **{k: parsed[k] for k in ("functions", "classes")}}]
    sites, _ = resolve_calls(files)
    assert [s["dst_line"] for s in sites if s["callee"] == "g"] == [3]


NO_NAME = {
    "typescript": "function use(xs, d, k) {{\n    {body};\n}}\n",
    "javascript": "function use(xs, d, k) {{\n    {body};\n}}\n",
    "dart": "void use(xs, d, k) {{\n    {body};\n}}\n",
    "swift": "func use(xs: [F], d: [K: F], k: K) {{\n    {body}\n}}\n",
    "kotlin": "fun use(xs: List<F>, d: Map<K, F>, k: K) {{\n    {body}\n}}\n",
}


@pytest.mark.parametrize(
    "lang,body,listed",
    [
        ("typescript", "f()?.()", ["f"]),
        ("typescript", "f()!()", ["f"]),
        ("typescript", "f()?.<T>()", ["f"]),
        ("typescript", "xs[0]!()", []),
        ("typescript", "xs?.[0]?.()", []),
        ("typescript", "d[k]!?.(1)", []),
        ("typescript", "run<T>!()", []),
        ("javascript", "f()?.()", ["f"]),
        ("javascript", "xs[0]?.()", []),
        ("javascript", "d[k]?.(1)", []),
        ("dart", "f()!()", ["f"]),
        ("dart", "xs[0]!()", []),
        ("dart", "d['k']!(1)", []),
        ("swift", "f()?()", ["f"]),
        ("swift", "xs[0]!()", []),
        ("swift", "d[k]?(1)", []),
        ("kotlin", "f()!!()", ["f"]),
        ("kotlin", "xs[0]!!()", []),
        ("kotlin", "d[k]!!(1)", []),
    ],
)
def test_no_name_before_the_operator_draws_no_entry(lang, body, listed):
    assert _caller(NO_NAME[lang].format(body=body), lang).get("calls_out_to", []) == listed


@pytest.mark.parametrize("payload", ["a" + "!!" * 20_000, "a!!" + " " * 40_000, "a!! " * 10_000])
def test_the_operator_step_is_linear(payload):
    code = f"class K {{\n    fun use() {{\n        g!!(1)\n        {payload}\n    }}\n}}\n"
    assert_cpu_below(lambda: _kotlin_extract(code), 5.0, what="kotlin `!!` payload")


def _kotlin_extract(code: str) -> None:
    StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS).splice(code, "")
