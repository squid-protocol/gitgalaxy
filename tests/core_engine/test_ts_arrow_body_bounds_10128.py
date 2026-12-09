"""#10128: a TS/JS arrow's expression body is not cut by a type-argument comma or an anonymous `async` arrow, and
`readonly (` / `extends (` / `is (` / `satisfies (` before a parenthesised type is not a call."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def units(lang: str, code: str) -> dict[str, dict]:
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {fn["name"]: fn for fn in parsed["functions"]}


@pytest.mark.parametrize(
    "src,callees",
    [
        ("const f = <A, B>(a: A) => helperOne<A, B>(a);\n", {"helperOne"}),
        ("const f = (a: number) => outerCall(inner<A, B>(a), tail(a));\n", {"outerCall", "inner", "tail"}),
        ("const f = (a: number) => make<Map<K, V>, B>(a);\n", {"make"}),
        ("const f = (a: number) => build<A, C[]>(a);\n", {"build"}),
    ],
)
def test_type_argument_comma_does_not_end_the_body(src, callees):
    assert set(units("typescript", src)["f"]["calls_out_to"]) == callees


def test_comparison_and_real_comma_still_end_the_body():
    src = "const f = (a: number) => a < b, stray(a);\nconst g = (a: number) => keep(a);\n"
    got = units("typescript", src)
    assert "stray" not in got["f"]["calls_out_to"]
    assert got["g"]["calls_out_to"] == ["keep"]


def test_next_declaration_is_not_absorbed():
    src = "const f = (a: number) => one<A, B>(a)\nconst g = (b: number) => two(b);\n"
    got = units("typescript", src)
    assert got["f"]["calls_out_to"] == ["one"]
    assert got["g"]["calls_out_to"] == ["two"]


ASYNC = (
    "const outer = (x) => wrapIt(\n"
    "  one(x),\n"
    "  async () => { await two(); },\n"
    "  three(x),\n"
    ");\n"
    "const after = () => lastOne();\n"
)


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
def test_anonymous_async_arrow_does_not_cut_the_previous_body(lang):
    got = units(lang, ASYNC)
    assert {"wrapIt", "one", "two", "three"} <= set(got["outer"]["calls_out_to"])
    assert got["after"]["calls_out_to"] == ["lastOne"]


@pytest.mark.parametrize(
    "ann",
    ["readonly (string | number)[]", "readonly  (A | B)[]"],
)
def test_spaced_readonly_type_is_not_a_call(ann):
    got = units("typescript", f"const hold = (o: {ann}) => useIt(o);\n")
    assert got["hold"]["calls_out_to"] == ["useIt"]


def test_spaced_extends_is_satisfies_are_not_calls():
    src = (
        "function f<T>(x: T extends (infer U)[] ? U : never) { return g(x); }\n"
        "function h(v: unknown): v is (A | B) { return k(v); }\n"
        "const s = () => cfg satisfies (A) ? m() : n();\n"
    )
    got = units("typescript", src)
    assert "extends" not in got["f"]["calls_out_to"]
    assert "is" not in got["h"]["calls_out_to"]
    assert "satisfies" not in got["s"]["calls_out_to"]


def test_unspaced_and_member_forms_stay_calls():
    src = "function f(o) { readonly(o); is(o); return o.is (o); }\n"
    assert {"readonly", "is"} <= set(units("typescript", src)["f"]["calls_out_to"])


def test_type_argument_scan_is_linear():
    src = "const f = (a) => x" + "<a, b" * 3000 + "\n"
    assert_cpu_below(lambda: units("typescript", src), 5.0, what="unclosed `<` run in an arrow body")


CURRIED = [
    "export const tv: P<URI> = <F>(F) => <A, B>(f) => <E>(ta): HKT<F, Either<E, B>> => isLeft(ta) ? F.of(f(ta)) : F.map(ta)\n",
    "const tv = <A, B>(f) => <C, D>(x) => isLeft(f) ? F.of(x) : F.map(x)\n",
    "const tv = (f) => <A, B>(x) => isLeft(f) ? F.of(x) : F.map(x)\n",
    "const tv = async <A, B>(f) => isLeft(f) ? F.of(f) : F.map(f)\n",
    "const tv = (f): Map<K, V> => isLeft(f) ? F.of(f) : F.map(f)\n",
    "const tv = (f) =>\n  <A, B>(x) =>\n    isLeft(f) ? F.of(x) : F.map(x);\n",
]


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize("src", CURRIED)
def test_curried_generic_arrow_keeps_its_calls(lang, src):
    if lang == "javascript" and ("<" in src):
        pytest.skip("generic heads are TypeScript syntax")
    got = units(lang, src + "const after = () => lastOne();\n")
    assert {"isLeft", "of", "map"} <= set(got["tv"]["calls_out_to"])
    assert got["after"]["calls_out_to"] == ["lastOne"]


def test_comparison_after_arrow_is_not_a_generic_head():
    got = units("typescript", "const f = (a) => a < b, stray(a);\nconst g = () => keep();\n")
    assert "stray" not in got["f"]["calls_out_to"]
    assert got["g"]["calls_out_to"] == ["keep"]
